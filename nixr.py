"""R with the CRAN and Bioconductor of a given date, from nixR (github:tyberiusprime/nixR).

The simple case, R and some packages as they were on a date:

    import xin
    xin.use("nixr.py")
    from nixr import Cran, GitHub, Override, Package, Url, nixR

    R = nixR("2025-10-30", ["dplyr", "ggplot2", "DESeq2"])   # job id tools/R/2025-10-30

    sh.build(  # sh = xin.with_base(base)
        "plots",
        script=t"{R}/bin/Rscript {xin.ingest('plots.R')}",
    )

Everything the snapshot of that date doesn't give you as you need it:

    R = nixR(
        "2023-10-24",
        ["AsyK", "harmony", "dplyr"],
        id="tools/R/asyk",  # one id per package set (the default is per date)
        overrides={
            # Another version of a snapshot package, from CRAN's archive. Its dependencies
            # differ from the snapshot's version: `deps` replaces them.
            "AsyK": Override(
                version="1.5.3",
                src=Cran("AsyK", "1.5.3", sha256="0pa8j757kvb82n1hn2npvv3yam0s1l3mgd7130kz7pas2gkwwy5n"),
                deps=["ICV", "KernSmooth", "OSCV", "decon", "kedd", "kerdiest", "ks", "locfit", "sm"],
            ),
            # Or edit them (a missing system library, a dependency R CMD check wants, ...),
            # and set derivation attributes: data, or Nix code as a t-string.
            "ggplot2": Override(add_deps=["Matrix"], drop_deps=["MASS"]),
            # `old` is the package's attributes before the override.
            "Rcpp": Override(attrs={
                "doCheck": False,
                "NIX_CFLAGS_COMPILE": t'(old.NIX_CFLAGS_COMPILE or "") + " -Wno-error"',
            }),
        },
        extra=[
            # Packages the snapshot lacks (removed from CRAN before the date, or never there).
            # nixR doesn't read DESCRIPTION: name the R dependencies; they resolve to the
            # versions of the date. Not installed unless listed in the packages above:
            # these two are only AsyK's dependencies.
            Package("kedd", "1.0.3", Cran("kedd", "1.0.3", "38760abd8c8e8f69ad85ca7992803060acc44ce68358de1763bd2415fdf83c9f")),
            Package("kerdiest", "1.2", Cran("kerdiest", "1.2", "16xj2br520ls8vw5qksxq9hqlpxlwmxccfk5balwgk5n2yhjs6r3"),
                    deps=["date", "chron", "evir"]),
            # From GitHub (sha256 of the unpacked tree, as for fetchFromGitHub), with an
            # attribute for its derivation. Make the version up; it must be digits.
            Package(
                "harmony",
                "0.0.0.9000",
                GitHub("immunogenomics", "harmony", "c8f4901ef92d6e9b4e1373c52de3b67ff052db3e",
                       "sha256-D6VxskDJE9AaN3lhtz6At3sRZG6gsfCc7ulV2bQrta0="),
                deps=["dplyr", "cowplot", "ggplot2", "Matrix", "Rcpp", "RcppArmadillo", "RcppProgress",
                      "RhpcBLASctl", "SingleCellExperiment", "irlba", "methods", "rlang", "tibble", "tidyr"],
                attrs={"preConfigure": "patchShebangs configure"},
            ),
            # Any tarball by URL (sha256 of the file).
            Package("mypkg", "0.1", Url("https://example.org/mypkg_0.1.tar.gz", "0" * 64)),
        ],
        # Build against another of nixR's nixpkgs than the date's, e.g. to match the glibc of
        # the Python that loads this R through rpy2.
        nixpkgs="23.05",
    )

Don't know a hash? Put in a wrong one (64 zeros): Nix's error names the right one.

Everything is checked here, in Python, before Nix sees it: dates, package names, versions,
hashes, URLs, one version per extra package. Errors point at your call, not into this module.
The node is pinned in xin.lock like any nix node; a project moves nixR with
`xin.follow("nixR", "github:tyberiusprime/nixR/<rev>")`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from string.templatelib import Template
from typing import Literal

import xin

# The functions that check arguments set `__tracebackhide__`: their errors are about the
# caller's arguments, so tracebacks show the caller's line, not this module. 

NIXR = xin.flake("nixR", "github:tyberiusprime/nixR/94fda5e19eb5dc63d6feed815946029ea187c847")


class NixRError(ValueError):
    pass


# ---------------------------------------------------------------- checks

_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_DAYS = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
# R: letters, digits and dots, starting with a letter, at least two characters (no `_`:
# nixR keys packages by `<name>_<version>`).
_PKG = re.compile(r"[A-Za-z][A-Za-z0-9.]*[A-Za-z0-9]")
_VERSION = re.compile(r"[0-9]+(?:[.-][0-9]+)*")
_NIXPKGS = re.compile(r"(\d{2})\.(\d{1,2})")
_SHA256 = re.compile(
    r"(?:sha256:)?(?:[0-9a-f]{64}|[0-9abcdfghijklmnpqrsvwxyz]{52})"  # hex, Nix base32
    + r"|sha256-[A-Za-z0-9+/]{43}="  # SRI
)


def _date(d: str) -> str:
    __tracebackhide__ = True
    m = _DATE.fullmatch(d)
    if not m:
        raise NixRError(f"date {d!r}: want YYYY-MM-DD")
    y, mo, day = (int(x) for x in m.groups())
    if not 1 <= mo <= 12 or not 1 <= day <= _DAYS[mo - 1] or (mo == 2 and day == 29 and (y % 4 or (y % 100 == 0 and y % 400))):
        raise NixRError(f"date {d!r}: no such day")
    return d


def _pkg(name: str, what: str = "package") -> str:
    __tracebackhide__ = True
    if not isinstance(name, str) or not _PKG.fullmatch(name):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise NixRError(f"{what} {name!r}: not an R package name (letters, digits and dots, starting with a letter)")
    return name


def _pkgs(names: Sequence[str], what: str) -> list[str]:
    __tracebackhide__ = True
    if isinstance(names, str):
        raise NixRError(f"{what}: give a list of package names, not the string {names!r}")
    out = [_pkg(n, what) for n in names]
    if dups := sorted({n for n in out if out.count(n) > 1}):
        raise NixRError(f"{what}: listed twice: {', '.join(dups)}")
    return out


def _version(v: str, what: str) -> str:
    __tracebackhide__ = True
    if not isinstance(v, str) or not _VERSION.fullmatch(v):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise NixRError(f"{what}: version {v!r}: want digits separated by . or - (1.0-3, 0.0.0.9000)")
    return v


def _sha256(h: str, what: str) -> str:
    __tracebackhide__ = True
    if not isinstance(h, str) or not _SHA256.fullmatch(h):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise NixRError(
            f"{what}: sha256 {h!r}: want 64 hex digits, 52 Nix base32 characters or sha256-…= "
            + "(put in a wrong one, e.g. 64 zeros: Nix's error names the right one)"
        )
    return h


# ---------------------------------------------------------------- sources


@dataclass(frozen=True)
class Url:
    """A tarball by URL; `sha256` of the file itself."""

    url: str
    sha256: str

    def nix(self, what: str) -> Template:
        __tracebackhide__ = True
        if not re.match(r"https?://", self.url):
            raise NixRError(f"{what}: url {self.url!r}: want http(s)://")
        return t"builtins.fetchurl {{ url = {self.url}; sha256 = {_sha256(self.sha256, what)}; }}"


@dataclass(frozen=True)
class Cran:
    """A version from the CRAN archive (`Cran("AsyK", "1.5.3", sha256=…)`)."""

    name: str
    version: str
    sha256: str

    def nix(self, what: str) -> Template:
        __tracebackhide__ = True
        n, v = _pkg(self.name, what), _version(self.version, what)
        return Url(f"https://cran.r-project.org/src/contrib/Archive/{n}/{n}_{v}.tar.gz", self.sha256).nix(what)


@dataclass(frozen=True)
class GitHub:
    """A commit of a GitHub repository. `sha256` is of the unpacked tree, as for nixpkgs'
    fetchFromGitHub (the same hashes work)."""

    owner: str
    repo: str
    rev: str
    sha256: str

    def nix(self, what: str) -> Template:
        __tracebackhide__ = True
        for part, v in (("owner", self.owner), ("repo", self.repo), ("rev", self.rev)):
            if not re.fullmatch(r"[A-Za-z0-9._-]+", v):
                raise NixRError(f"{what}: GitHub {part} {v!r}: letters, digits, . _ - only")
        url = f"https://github.com/{self.owner}/{self.repo}/archive/{self.rev}.tar.gz"
        return t"builtins.fetchTarball {{ url = {url}; sha256 = {_sha256(self.sha256, what)}; }}"


type Source = Url | Cran | GitHub


def _src(s: Source, what: str) -> Template:
    __tracebackhide__ = True
    if not isinstance(s, (Url, Cran, GitHub)):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise NixRError(f"{what}: src must be Url, Cran or GitHub, not {type(s).__name__}")
    return s.nix(what)


# ---------------------------------------------------------------- packages


@dataclass(frozen=True)
class Package:
    """A package nixR's snapshot doesn't have (or a version of it that wins over the snapshot's):
    `additional_packages`. Its R dependencies by name (from its DESCRIPTION; nixR doesn't read
    it), resolved to the versions of the date. `attrs` go into the derivation (`d`), e.g.
    `{"preConfigure": "patchShebangs configure"}`. Not installed unless listed in `packages`.
    """

    name: str
    version: str
    src: Source
    deps: Sequence[str] = ()
    attrs: Mapping[str, xin.NixValue] = field(default_factory=dict[str, xin.NixValue])

    def nix(self) -> tuple[str, dict[str, xin.NixValue]]:
        __tracebackhide__ = True
        what = f"Package {self.name!r}"
        key = f"{_pkg(self.name, what)}_{_version(self.version, what)}"
        entry: dict[str, xin.NixValue] = {"src": _src(self.src, what), "r": _pkgs(self.deps, f"{what}: deps")}
        if self.attrs:
            entry["d"] = dict(self.attrs)
        return key, entry


@dataclass(frozen=True)
class Override:
    """Changes to a package of the snapshot.

    `version` and `src`: another version (`Cran(name, version, sha256)` for CRAN's archive).
    Its dependencies may differ from the snapshot's version: `deps` replaces them,
    `add_deps` / `drop_deps` edit them. `attrs`: other derivation attributes
    (`packageOverrideAttrs`), as data or Nix code (t-strings).
    """

    version: str | None = None
    src: Source | None = None
    deps: Sequence[str] | None = None
    add_deps: Sequence[str] = ()
    drop_deps: Sequence[str] = ()
    attrs: Mapping[str, xin.NixValue] = field(default_factory=dict[str, xin.NixValue])

    def attrs_nix(self, name: str) -> Template | None:
        __tracebackhide__ = True
        what = f"override of {name!r}"
        a: dict[str, xin.NixValue] = dict(self.attrs)
        if self.version is not None:
            a["version"] = _version(self.version, what)
            a["name"] = f"r-{name}-{self.version}"  # (nixR's name was made from the old version)
        if self.src is not None:
            a["src"] = _src(self.src, what)
        return t"old: {a}" if a else None

    def deps_nix(self, name: str) -> Template | None:
        __tracebackhide__ = True
        what = f"override of {name!r}"
        if self.deps is not None and (self.add_deps or self.drop_deps):
            raise NixRError(f"{what}: deps replaces the dependencies; add_deps and drop_deps edit them: not both")
        if self.deps is not None:
            return t"old: {_pkgs(self.deps, what + ': deps')}"
        add, drop = _pkgs(self.add_deps, what + ": add_deps"), _pkgs(self.drop_deps, what + ": drop_deps")
        if both := sorted(set(add) & set(drop)):
            raise NixRError(f"{what}: added and dropped: {', '.join(both)}")
        if not add and not drop:
            return None
        return t"old: (builtins.filter (d: !(builtins.elem d {drop})) old) ++ {add}"


# ---------------------------------------------------------------- the node


def nixR(
    date: str,
    packages: Sequence[str] | Literal["cran", "bioc_software"],
    *,
    id: str | None = None,
    overrides: Mapping[str, Override] | None = None,
    extra: Sequence[Package] = (),
    nixpkgs: str | None = None,
) -> xin.Node:
    """R and `packages` as CRAN and Bioconductor had them on `date`: a nix node (its `bin/R`,
    `bin/Rscript`). `"cran"` / `"bioc_software"` for all of the repository (big).

    - `overrides`: package name → `Override` (another version, dependencies, attributes).
    - `extra`: `Package`s the snapshot lacks; list them in `packages` to install them.
    - `nixpkgs`: build with another of nixR's nixpkgs (`"25.05"`), e.g. to match the glibc of
      a Python using rpy2; the date's own by default.
    - `id`: the job id, `tools/R/<date>` by default (give one per package set).
    """
    __tracebackhide__ = True
    _date(date)
    if packages in ("cran", "bioc_software"):
        names: str | list[str] = packages  # pyright: ignore[reportAssignmentType]
    else:
        names = _pkgs(packages, "packages")  # pyright: ignore[reportArgumentType]
    args: dict[str, xin.NixValue] = {"date": date, "r_pkg_names": names}

    attrs: dict[str, xin.NixValue] = {}
    deps: dict[str, xin.NixValue] = {}
    for name, o in (overrides or {}).items():
        _pkg(name, "overrides")
        if not isinstance(o, Override):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise NixRError(f"overrides[{name!r}]: want an Override, not {type(o).__name__}")
        if (a := o.attrs_nix(name)) is not None:
            attrs[name] = a
        if (d := o.deps_nix(name)) is not None:
            deps[name] = d
        if a is None and d is None:
            raise NixRError(f"overrides[{name!r}]: changes nothing")
    if attrs:
        args["packageOverrideAttrs"] = attrs
    if deps:
        args["r_dependency_overrides"] = deps

    if extra:
        added: dict[str, xin.NixValue] = {}
        seen: dict[str, str] = {}
        for p in extra:
            if not isinstance(p, Package):  # pyright: ignore[reportUnnecessaryIsInstance]
                raise NixRError(f"extra: want Packages, not {type(p).__name__}")
            key, entry = p.nix()
            if p.name in seen:
                raise NixRError(f"extra: {p.name} twice ({seen[p.name]} and {p.version}): nixR takes one version per package")
            seen[p.name] = p.version
            added[key] = entry
        args["additional_packages"] = added

    if nixpkgs is not None:
        m = _NIXPKGS.fullmatch(nixpkgs)
        if not m:
            raise NixRError(f"nixpkgs {nixpkgs!r}: want a release like 25.05")
        key = f"{int(m[1])}.{int(m[2])}"  # nixR's keys: "25.5", "21.11"
        args["nix_pkgs_pkgs"] = t"f.nix-pkgs.{key}"

    return xin.nix(id or f"tools/R/{date}", flake=NIXR, expr=t"_: f.R_by_date {args}")
