"""R with the CRAN and Bioconductor of a given date, from nixR (github:tyberiusprime/nixR).

The simple case, R and some packages as they were on a date:

    r = NixR()
    R = await r.env("2025-10-30", ["dplyr", "ggplot2", "DESeq2"])   # job nixR/2025-10-30

    sh.build("plots", script=t"{R}/bin/Rscript {xin.ingest('plots.R')}")

A `NixR` says how environments are made; each method returns a new one, so a configured
builder can be shared and refined. What a package needs is said in one place, a dict:

    r = NixR(
        overrides={
            # Another version of a snapshot package, from CRAN's archive. Its dependencies
            # differ from the snapshot's version: `deps` replaces them.
            "AsyK": {
                "version": "1.5.3",
                "source": fetch_cran("AsyK", "1.5.3"),
                "deps": ["ICV", "KernSmooth", "OSCV", "decon", "kedd", "kerdiest", "ks", "locfit", "sm"],
            },
            # Or edit them (a missing system library, a dependency R CMD check wants, ...),
            # and set derivation attributes: data, or Nix code as a t-string (`old` is the
            # package's attributes before).
            "ggplot2": {"add_deps": ["Matrix"], "drop_deps": ["MASS"]},
            "Rcpp": {"attrs": {"doCheck": False, "NIX_CFLAGS_COMPILE": t'(old.NIX_CFLAGS_COMPILE or "") + " -Wno-error"'}},
        },
        extra={
            # Packages the snapshot lacks (removed from CRAN before the date, or never there).
            # nixR doesn't read DESCRIPTION: name the R dependencies; they resolve to the
            # versions of the date. Not installed unless listed in env's packages.
            "kedd": {"version": "1.0.3", "source": fetch_cran("kedd", "1.0.3")},
            "kerdiest": {"version": "1.2", "source": fetch_cran("kerdiest", "1.2"), "deps": ["date", "chron", "evir"]},
            # From GitHub, with an attribute for its derivation. Make the version up; digits.
            "harmony": {
                "version": "0.0.0.9000",
                "source": xin.fetch("src/harmony", git="https://github.com/immunogenomics/harmony", rev="c8f4901e…"),
                "deps": ["dplyr", "cowplot", "ggplot2", "Matrix", "Rcpp", "RcppArmadillo"],
                "attrs": {"preConfigure": "patchShebangs configure"},
            },
        },
        # Build against another of nixR's nixpkgs than the date's, e.g. to match the glibc of
        # the Python that loads this R through rpy2.
        nixpkgs="23.05",
    )
    R = await r.env("2023-10-24", ["AsyK", "harmony", "dplyr"], name="R/asyk")

    r = r.override({"Rcpp": r.override("Rcpp") | {"attrs": {"doCheck": True}}})  # one package

Sources are nodes, fetched by xin and pinned in xin.lock on first download: `fetch_cran`,
`fetch_bioc`, or any `xin.fetch` (a URL, a git commit). Everything else is checked here, in Python, before Nix
sees it: dates, package names, versions. Errors point at your call.
The flake is pinned like any; a project moves nixR with
`xin.follow("nixR", "github:tyberiusprime/nixR/<rev>")`, or gives `NixR(flake=…)`.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Mapping, Sequence
from string.templatelib import Template
from typing import Any, Literal, Self, TypedDict, overload

import xin

from . import _checks
from ._env import Env

NIXR = xin.flake("nixR", "github:tyberiusprime/nixR/94fda5e19eb5dc63d6feed815946029ea187c847")

# R: letters, digits and dots, starting with a letter, at least two characters (no `_`:
# nixR keys packages by `<name>_<version>`).
_PKG = re.compile(r"[A-Za-z][A-Za-z0-9.]*[A-Za-z0-9]")
_VERSION = re.compile(r"[0-9]+(?:[.-][0-9]+)*")
_NIXPKGS = re.compile(r"(\d{2})\.(\d{1,2})")


def _pkg(name: object, what: str) -> str:
    __tracebackhide__ = True
    if not isinstance(name, str) or not _PKG.fullmatch(name):
        raise _checks.XinkitError(f"{what}: {name!r}: not an R package name (letters, digits and dots, starting with a letter)")
    return name


def _version(v: object, what: str) -> str:
    __tracebackhide__ = True
    if not isinstance(v, str) or not _VERSION.fullmatch(v):
        raise _checks.XinkitError(f"{what}: {v!r}: want digits separated by . or - (1.0-3, 0.0.0.9000)")
    return v


def _pkgs(v: object, what: str) -> list[str]:
    __tracebackhide__ = True
    return _checks.names(v, what, _pkg)


def fetch_cran(name: str, version: str) -> xin.Node:
    """A package's source from CRAN, unpacked: `fetch_cran("AsyK", "1.5.3")`, pinned in xin.lock
    on first download (job `/src/cran/<name>/<version>`). Any version: CRAN keeps the newest in
    `src/contrib/` and the rest (and, after the next release, this one) in its archive; both
    are tried."""
    __tracebackhide__ = True
    n, v = _pkg(name, "fetch_cran"), _version(version, f"fetch_cran({name!r})")
    base = "https://cran.r-project.org/src/contrib"
    return _fetch(f"/src/cran/{n}/{v}", [f"{base}/{n}_{v}.tar.gz", f"{base}/Archive/{n}/{n}_{v}.tar.gz"])


_BIOC_REPOS = {"software": "bioc", "annotation": "data/annotation", "experiment": "data/experiment"}
_BIOC = re.compile(r"\d+\.\d+")


def fetch_bioc(
    name: str, version: str, bioc: str, *, repo: Literal["software", "annotation", "experiment"] = "software"
) -> xin.Node:
    """A package's source from Bioconductor release `bioc` (`"3.18"`), unpacked:
    `fetch_bioc("limma", "3.58.1", "3.18")`. `repo` for data packages: `"annotation"`
    (org.Hs.eg.db, …) or `"experiment"` (airway, …). Pinned in xin.lock on first download (job
    `/src/bioc/<name>/<version>`). Software packages superseded within the release are in its
    archive; both places are tried."""
    __tracebackhide__ = True
    n, v = _pkg(name, "fetch_bioc"), _version(version, f"fetch_bioc({name!r})")
    if not isinstance(bioc, str) or not _BIOC.fullmatch(bioc):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise _checks.XinkitError(f"fetch_bioc({name!r}): bioc {bioc!r}: want a Bioconductor release like 3.18")
    if repo not in _BIOC_REPOS:
        raise _checks.XinkitError(f"fetch_bioc({name!r}): repo {repo!r}: one of {', '.join(_BIOC_REPOS)}")
    base = f"https://bioconductor.org/packages/{bioc}/{_BIOC_REPOS[repo]}/src/contrib"
    urls = [f"{base}/{n}_{v}.tar.gz"]
    if repo == "software":
        urls += [f"{base}/Archive/{n}/{n}_{v}.tar.gz", f"{base}/Archive/{n}_{v}.tar.gz"]
    return _fetch(f"/src/bioc/{n}/{v}", urls)


def _fetch(id: str, urls: list[str]) -> xin.Node:
    # Unpacked: a directory needs no unpacking in Nix (a file reaches it named `source`, and
    # stdenv unpacks by extension).
    return xin.fetch(id, url=urls, unpack="tar", strip=1)


class ROverride(TypedDict, total=False):
    """Changes to a package of the date's snapshot (all optional).

    - `version` and `source`: another version (`fetch_cran(name, version)`, any node).
    - `deps` replaces its R dependencies (another version's may differ); `add_deps` and
      `drop_deps` edit them instead.
    - `attrs`: derivation attributes: data, or Nix code as a t-string, with `old` (the
      attributes before) in scope.
    """

    version: str
    source: xin.Node
    deps: str | Sequence[str]
    add_deps: str | Sequence[str]
    drop_deps: str | Sequence[str]
    attrs: Mapping[str, xin.NixValue]


class RPackage(TypedDict, total=False):
    """A package the snapshot lacks: `version` and `source` (required), its R dependencies by
    name (`deps`: nixR doesn't read DESCRIPTION), derivation `attrs`."""

    version: str
    source: xin.Node
    deps: str | Sequence[str]
    attrs: Mapping[str, xin.NixValue]


def _override(name: str, o: object) -> dict[str, Any]:
    __tracebackhide__ = True
    what = f"overrides[{name!r}]"
    _pkg(name, what)
    out = _checks.record(o, what, {
        "version": _version,
        "source": _checks.node,
        "deps": _pkgs,
        "add_deps": _pkgs,
        "drop_deps": _pkgs,
        "attrs": _checks.nix_attrs,
    })
    if not out:
        raise _checks.XinkitError(f"{what}: changes nothing")
    if ("version" in out) != ("source" in out):
        raise _checks.XinkitError(f"{what}: version and source go together (another version is another source: fetch_cran({name!r}, version))")
    if "deps" in out and ("add_deps" in out or "drop_deps" in out):
        raise _checks.XinkitError(f"{what}: deps replaces the dependencies; add_deps and drop_deps edit them: not both")
    if both := sorted(set(out.get("add_deps", ())) & set(out.get("drop_deps", ()))):
        raise _checks.XinkitError(f"{what}: added and dropped: {', '.join(both)}")
    return out


def _extra(name: str, p: object) -> dict[str, Any]:
    __tracebackhide__ = True
    what = f"extra[{name!r}]"
    _pkg(name, what)
    out = _checks.record(p, what, {"version": _version, "source": _checks.node, "deps": _pkgs, "attrs": _checks.nix_attrs})
    if missing := [k for k in ("version", "source") if k not in out]:
        raise _checks.XinkitError(f"{what}: needs {' and '.join(missing)}")
    return out


def _input(name: str) -> str:
    """The input name of a package's source: R names have dots (and never `_`)."""
    return "src_" + name.replace(".", "_")


class REnv(Env):
    """An R environment from `NixR.env`: its node, with the date, the packages (or `"cran"`,
    `"bioc_software"`) and the builder. `await env.adjust(add=[…], remove=[…], name=…)` for a
    variant."""

    __slots__ = ("maker",)
    maker: NixR
    """The builder that made it."""

    def __init__(self, id: str, date: str, packages: tuple[str, ...] | str, maker: NixR) -> None:
        super().__init__(id, date, packages)
        object.__setattr__(self, "maker", maker)

    def _check(self, packages: object, what: str) -> list[str]:
        __tracebackhide__ = True
        return _pkgs(packages, what)

    async def _remake(self, packages: list[str], removed: set[str], name: str) -> Self:
        __tracebackhide__ = True
        return await self.maker.env(self.date, packages, name=name)  # pyright: ignore[reportReturnType]


@dataclasses.dataclass(frozen=True)
class NixR:
    """How R environments are made: nixR's flake, its nixpkgs, and per-package changes and
    additions. Methods return a new builder."""

    flake: xin.Flake | str = NIXR
    nixpkgs: str | None = None
    """Another of nixR's nixpkgs than the date's (`"23.05"`), e.g. to match the glibc of a
    Python using rpy2."""
    overrides: Mapping[str, ROverride] = dataclasses.field(default_factory=dict[str, ROverride])
    """Package name → `ROverride`. Read one with `override(name)`."""
    extra: Mapping[str, RPackage] = dataclasses.field(default_factory=dict[str, RPackage])
    """Package name → `RPackage`: packages the snapshot lacks (one version each)."""

    def __post_init__(self) -> None:
        __tracebackhide__ = True
        if self.nixpkgs is not None and not (isinstance(self.nixpkgs, str) and _NIXPKGS.fullmatch(self.nixpkgs)):
            raise _checks.XinkitError(f"NixR: nixpkgs {self.nixpkgs!r}: want a release like 25.05")
        for field, check in (("overrides", _override), ("extra", _extra)):
            v = getattr(self, field)
            if not isinstance(v, Mapping):
                raise _checks.XinkitError(f"NixR: {field} is a dict of package name to its settings, not {type(v).__name__}")
            object.__setattr__(self, field, {k: check(k, x) for k, x in v.items()})  # checked copies

    def with_(self, **changes: object) -> NixR:
        """A copy with other settings: `.with_(nixpkgs="23.05")`, `.with_(extra=r.extra | {…})`."""
        __tracebackhide__ = True
        return dataclasses.replace(self, **changes)  # pyright: ignore[reportArgumentType]

    @overload
    def override(self, package: str, /) -> ROverride: ...
    @overload
    def override(self, overrides: Mapping[str, ROverride], /) -> NixR: ...
    def override(self, arg: str | Mapping[str, ROverride], /) -> ROverride | NixR:
        """With a dict: a new builder with these packages' overrides set (replacing what they
        had). With a package name: a copy of its override, `{}` if none. Together, to change
        one package: `r.override({"Rcpp": r.override("Rcpp") | {…}})`."""
        __tracebackhide__ = True
        if isinstance(arg, str):
            o = self.overrides.get(arg)
            return _override(arg, o) if o else {}  # pyright: ignore[reportReturnType]  # a checked copy
        if not isinstance(arg, Mapping):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise _checks.XinkitError(f"override: a package name, or a dict of package name to its override, not {type(arg).__name__}")
        return dataclasses.replace(self, overrides={**self.overrides, **arg})

    async def env(
        self, date: str, packages: str | Sequence[str] | Literal["cran", "bioc_software"], *, name: str | None = None
    ) -> REnv:
        """R and `packages` as CRAN and Bioconductor had them on `date`: a nix node (its `bin/R`,
        `bin/Rscript`), the job `name` (default `nixR/<date>`). `"cran"` / `"bioc_software"`
        for all of the repository (big).

        The node is an `REnv`: it keeps the date, the packages and this builder, and
        `await env.adjust(add=[…], remove=[…], name=…)` makes a variant."""
        __tracebackhide__ = True
        _checks.date(date, "env: date")
        names: str | list[str] = packages if packages in ("cran", "bioc_software") else _pkgs(packages, "env: packages")  # pyright: ignore[reportAssignmentType]
        args: dict[str, xin.NixValue] = {"date": date, "r_pkg_names": names}
        inputs: dict[str, xin.Node] = {}

        attrs: dict[str, xin.NixValue] = {}
        deps: dict[str, xin.NixValue] = {}
        for n, o in self.overrides.items():
            a: dict[str, xin.NixValue] = dict(o.get("attrs", {}))
            if "version" in o:
                a["version"] = o["version"]
                a["name"] = f"r-{n}-{o['version']}"  # (nixR's name was made from the old version)
            if "source" in o:
                inputs[_input(n)] = o["source"]
                a["src"] = Template(f"inputs.{_input(n)}")  # Nix code: the input
            if a:
                attrs[n] = t"old: {a}"
            if "deps" in o:
                deps[n] = t"old: {o['deps']}"
            elif "add_deps" in o or "drop_deps" in o:
                add, drop = o.get("add_deps", []), o.get("drop_deps", [])
                deps[n] = t"old: (builtins.filter (d: !(builtins.elem d {drop})) old) ++ {add}"
        if attrs:
            args["packageOverrideAttrs"] = attrs
        if deps:
            args["r_dependency_overrides"] = deps

        if self.extra:
            added: dict[str, xin.NixValue] = {}
            for n, p in self.extra.items():
                inputs[_input(n)] = p["source"]
                entry: dict[str, xin.NixValue] = {"src": Template(f"inputs.{_input(n)}"), "r": p.get("deps", [])}
                if "attrs" in p:
                    entry["d"] = dict(p["attrs"])
                added[f"{n}_{p['version']}"] = entry
            args["additional_packages"] = added

        if self.nixpkgs is not None:
            m = _NIXPKGS.fullmatch(self.nixpkgs)
            assert m
            args["nix_pkgs_pkgs"] = t"f.nix-pkgs.{f'{int(m[1])}.{int(m[2])}'}"  # nixR's keys: "25.5", "21.11"

        node = xin.nix(name or f"nixR/{date}", flake=self.flake, expr=t"_: f.R_by_date {args}", inputs=inputs or None)
        return REnv(node.id, date, names if isinstance(names, str) else tuple(names), self)
