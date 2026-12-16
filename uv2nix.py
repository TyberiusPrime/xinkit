"""Python environments from a package list and a date, via uv and uv2nix.

    py = UV2Nix(NIXPKGS, hash_seed=0)
    env = await py.env("2025-10-30", ["pandas", "scipy>=1.14"])
    python = sh.builder(env, "bin/python3")

uv resolves the packages as of `date` (`uv lock --exclude-newer`, a netbuild pinned in
xin.lock by its output); uv2nix turns the lock into a virtualenv in a pure Nix expression,
with nixpkgs' Python. Same date and packages: same lock, same environment.

`hash_seed` is required: the environment's `python` runs with PYTHONHASHSEED set to it.
Python otherwise picks a random seed per process, and the order of a set of strings (or
anything iterated in hash order) changes from run to run, and so would a result written in that
order. Any number from 0 to 4294967295 does; it is part of the recipe, so another seed is
another environment and rebuilds what uses it.

A `UV2Nix` says how environments are made; each method returns a new one, so a configured
builder can be shared and refined. What a package needs is said in one place, its override:

    py = UV2Nix(NIXPKGS, hash_seed=0, python="python312", overrides={
        "dppd": {
            "source": xin.fetch("src/dppd", git="https://github.com/TyberiusPrime/dppd", rev="d16b…"),
            "patch": "rm t.txt",                 # before uv locks it
            "build_systems": ["setuptools"],
            "attrs": {"doCheck": False},         # when Nix builds it
        },
    })
    tuned = py.override({"plotnine": {"attrs": {"postInstall": "touch $out/marker"}}})

`py.override(dict)` sets the named packages' overrides (replacing what they had) and returns a
new builder; `py.override("dppd")` is a copy of dppd's (`{}` if none). Changing one package of
a larger collection:

    py = py.override({"dppd": py.override("dppd") | {"source": fetch_pypi("dppd", "0.31")}})

A newer (or older) version than the date gives is the environment's choice, not a fix:

    env = await py.env("2024-06-01", ["pandas==2.2.3"], newer={"pandas": "2024-10-01"})

`newer` gives a package a date of its own: still a wheel from PyPI. Pin the version in the
requirement as usual; `newer` only lets uv see it. Its dependencies keep the environment's date.
For an exact sdist instead, give the package a `source`: `fetch_pypi("dppd", "0.23")`. A version uv can't see fails the lock with
"no version of …" and a note saying so (`xin job log <…>/lock`).

Lock-time environment variables, for packages whose metadata wants them:
`py.lock_env(SKLEARN_ALLOW_DEPRECATED_SKLEARN_PACKAGE_INSTALL="True")`.

The libraries (uv2nix, pyproject.nix, build-system-pkgs and the uv2nix_hammer_overrides
collection) come at pinned revisions; give another revision, or a node of your own (a fork, a
local checkout via xin.ingest), to use something else. `hammer=None` leaves the collection out.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from string.templatelib import Interpolation, Template
from typing import Self, TypedDict, overload

import xin

from . import _checks
from ._env import Env

# The libraries' default revisions on GitHub, fetched once (pinned in xin.lock).
UV2NIX = "c361746c7d630d98b972378290547c8d35542a7a"  # pyproject-nix/uv2nix
PYPROJECT_NIX = "d43f0e74444c1f266c640fc49ce6ce6fb69d33c3"  # pyproject-nix/pyproject.nix
BUILD_SYSTEM_PKGS = "bdbc5f8dd2ad6136bb2ccecb14f6ec343965b194"  # pyproject-nix/build-system-pkgs
HAMMER = "8aa81000fc9d9b6b49845f2acc44a943edc7ae77"  # TyberiusPrime/uv2nix_hammer_overrides

type Source = str | xin.Node
"""A library: a revision of its GitHub repository, or a node holding its source."""

type Script = str | Template
"""A shell script: a str as written, or a t-string as `script=` takes it."""


class PythonOverride(TypedDict, total=False):
    """Everything about one package, in one place (all optional).

    - `source`: a node holding the package's source (`fetch_pypi(name, version)` for an sdist,
      `xin.fetch(git=…, rev=…)`, a netbuild for other version control, `xin.ingest` of a
      checkout), instead of PyPI's index. It joins the
      dependencies unless a requirement names it already.
    - `patch`: a shell script run in a writable copy of `source` before uv locks it, in a job of
      its own: a version versioneer can't find without git tags, a file that trips xin's
      checks. The environment is built from the same patched copy.
    - `build_systems`: what building it needs that its metadata doesn't say (`["setuptools"]`).
    - `attrs`: derivation attributes (`overrideAttrs`), when Nix builds it: data, or Nix code as
      a t-string, with `old` (the attributes before), `final`, `prev`, `pkgs` and `lib` in
      scope: `{"postInstall": "touch $out/x", "buildInputs": t"old.buildInputs ++ [ pkgs.hdf5 ]"}`.
    """

    source: xin.Node
    patch: Script
    build_systems: str | Sequence[str]
    attrs: Mapping[str, xin.NixValue]




def fetch_pypi(name: str, version: str, *, filename: str | None = None) -> xin.Node:
    """A package's source distribution from PyPI, unpacked: another version than the date gives
    you, as an override's source: `{"dppd": {"source": fetch_pypi("dppd", "0.23")}}`.
    Pinned in xin.lock on first download (job `/src/pypi/<name>/<version>`).

    The file is `<name>-<version>.tar.gz`, `name` as given. Newer sdists spell the name
    normalized (`Foo.Bar` as `foo_bar`): if the download is missing, give `filename=` as
    PyPI's file list for that version shows it."""
    __tracebackhide__ = True
    filename = filename or f"{name}-{version}.tar.gz"
    if not filename.endswith((".tar.gz", ".tgz", ".tar.bz2", ".tar.xz")):
        raise _checks.XinkitError(f"fetch_pypi({name!r}, {version!r}): {filename} isn't a tar archive (zip sdists aren't supported yet)")
    if "/" in filename:
        raise _checks.XinkitError(f"fetch_pypi({name!r}, {version!r}): filename is a file name, not {filename!r}")
    url = f"https://files.pythonhosted.org/packages/source/{name[0]}/{name}/{filename}"
    return xin.fetch(f"/src/pypi/{_normalize(name)}/{version}", url=url, unpack="tar", strip=1)


def _override(package: str, o: Mapping[str, object]) -> PythonOverride:
    """`o` checked and copied, with `build_systems` as normalized names."""
    __tracebackhide__ = True
    what = f"overrides[{package!r}]"
    out = _checks.record(o, what, {
        "source": _checks.node,
        "patch": _checks.script,
        "build_systems": lambda v, w: _checks.names(v, w, lambda s, _: _normalize(s)),
        "attrs": _checks.nix_attrs,
    })
    if "patch" in out and "source" not in out:
        raise _checks.XinkitError(f"{what}: a patch is for a source; packages from PyPI are fixed with attrs")
    return out  # pyright: ignore[reportReturnType]


# The environment: uv2nix's workspace over the lock, on pyproject.nix's package set for
# nixpkgs' Python, with the overlays in the order anysnake2 uses: build systems, the lock,
# the hammer collection, then this builder's own (`overlays pkgs`: build systems, overrides).
ENV_EXPR = """
{ pkgs, pyproject_nix, uv2nix, build_system_pkgs, workspace, hammer ? null,
  python, source, overlays, hash_seed }:
let
  inherit (pkgs) lib;
  pyproject = import pyproject_nix { inherit lib; };
  uv = { lib = import "${uv2nix}/lib" { inherit lib; pyproject-nix = pyproject; }; };
  build-systems = import build_system_pkgs { uv2nix = uv; pyproject-nix = pyproject; inherit lib; };
  ws = uv.lib.workspace.loadWorkspace { workspaceRoot = "${workspace}"; };
  # The collection is a flake that needs nothing but nixpkgs' lib.
  hammered =
    if hammer == null then [ ]
    else [ (((import "${hammer}/flake.nix").outputs { nixpkgs = { inherit lib; }; systems = null; treefmt-nix = null; }).overrides pkgs) ];
  pythonSet = (pkgs.callPackage pyproject.build.packages { python = pkgs.${python}; }).overrideScope
    (lib.composeManyExtensions (
      [ build-systems.overlays.${source} (ws.mkPyprojectOverlay { sourcePreference = source; }) ]
      ++ hammered ++ overlays pkgs));
in
# Every name of the interpreter (python, python3, python3.X) becomes a script that sets the
# hash seed: the venv's own scripts start it by its path, and so does sys.executable. The binary
# itself, if the venv has a copy, moves aside. `exec -a` keeps the name as argv[0], so Python
# still finds pyvenv.cfg next to it.
(pythonSet.mkVirtualEnv "python-env" ws.deps.default).overrideAttrs (old: {
  postInstall = (old.postInstall or "") + ''
    real=$(readlink -f $out/bin/python)
    names=""
    for f in $out/bin/*; do
      if [ "$(readlink -f "$f")" = "$real" ]; then names="$names $(basename "$f")"; fi
    done
    target=$real
    case "$real" in
      $out/*) target=$out/bin/.$(basename "$real")-wrapped; mv "$real" "$target" ;;
    esac
    for n in $names; do
      rm -f "$out/bin/$n"
      printf '#!%s\\nexport PYTHONHASHSEED=%s\\nexec -a "$0" %s "$@"\\n' ${pkgs.runtimeShell} ${toString hash_seed} "$target" > "$out/bin/$n"
      chmod +x "$out/bin/$n"
    done
  '';
})
"""

_REPOS = {
    "uv2nix": "pyproject-nix/uv2nix",
    "pyproject_nix": "pyproject-nix/pyproject.nix",
    "build_system_pkgs": "pyproject-nix/build-system-pkgs",
    "hammer": "TyberiusPrime/uv2nix_hammer_overrides",
}


def _requirement(r: str, what: str) -> str:
    """A requirement string (PEP 508), roughly: a package name first."""
    __tracebackhide__ = True
    if not re.match(r"\s*[A-Za-z0-9]", r):
        raise _checks.XinkitError(f"{what}: {r!r} is not a requirement (`pandas`, `scipy>=1.14`, `dppd==0.23`)")
    return r


def _normalize(package: str) -> str:
    """The name uv2nix knows a package by (PEP 503): `Foo_Bar` is `foo-bar`."""
    return re.sub(r"[-_.]+", "-", package).lower()


def _name(requirement: str) -> str:
    """The package a requirement is for, normalized: `SciPy>=1.14` is `scipy`."""
    m = re.match(r"[A-Za-z0-9._-]+", requirement.strip())
    assert m  # (`_requirement` checked it)
    return _normalize(m.group(0))


class PyEnv(Env):
    """A Python environment from `UV2Nix.env`: its node, with the date, the requirements,
    `newer` and the builder. `await env.adjust(add=[…], remove=[…], name=…)` for a variant."""

    __slots__ = ("maker", "newer")
    maker: UV2Nix
    """The builder that made it."""
    newer: Mapping[str, str]
    """`env`'s `newer`: package → its own date."""

    def __init__(self, id: str, date: str, packages: tuple[str, ...], newer: Mapping[str, str], maker: UV2Nix) -> None:
        super().__init__(id, date, packages)
        object.__setattr__(self, "newer", dict(newer))
        object.__setattr__(self, "maker", maker)

    def _key(self, package: str) -> str:
        return _name(package)

    def _check(self, packages: object, what: str) -> list[str]:
        __tracebackhide__ = True
        return _checks.names(packages, what, _requirement)

    async def _remake(self, packages: list[str], removed: set[str], name: str) -> Self:
        __tracebackhide__ = True
        newer = {p: d for p, d in self.newer.items() if p not in removed}
        return await self.maker.env(self.date, packages, newer=newer, name=name)  # pyright: ignore[reportReturnType]


def _join(parts: list[str | Template]) -> Template:
    """One t-string from text (as written) and t-strings (whose values stay values)."""
    out: list[str | Interpolation] = []
    for p in parts:
        out.extend([p] if isinstance(p, str) else list(p))
    return Template(*out)


@dataclasses.dataclass(frozen=True)
class UV2Nix:
    """How environments are made: nixpkgs, its Python attribute ("python3", "python312", …),
    wheels or sdists, the libraries, and per-package fixes. Methods return a new builder."""

    nixpkgs: xin.Flake | xin.Packages
    """The package set: a flake (`xin.flake("nixpkgs", …)`), or one configured with its
    `with_` (config, overlays): the environment is built on it."""
    python: str = "python3"
    prefer: str = "wheel"
    """"wheel" (prebuilt where there is one) or "sdist" (built from source)."""
    uv2nix: Source = UV2NIX
    pyproject_nix: Source = PYPROJECT_NIX
    build_system_pkgs: Source = BUILD_SYSTEM_PKGS
    hammer: Source | None = HAMMER
    """The uv2nix_hammer_overrides collection of per-package fixes; None: without it."""
    overrides: Mapping[str, PythonOverride] = dataclasses.field(default_factory=dict[str, PythonOverride])
    """Per package (any spelling: `Python_DateUtil` is `python-dateutil`): `PythonOverride`.
    Read one with `override("dppd")`; the builder keeps a checked copy."""
    lock_vars: tuple[tuple[str, str], ...] = ()
    """Environment variables for `uv lock`: `lock_env`."""
    hash_seed: int | None = dataclasses.field(default=None, kw_only=True)
    """PYTHONHASHSEED for the environment's `python` (0 to 4294967295; required): without one,
    Python picks a random seed per process, and anything in hash order changes between runs."""

    def __post_init__(self) -> None:
        __tracebackhide__ = True
        if not isinstance(self.nixpkgs, (xin.Flake, xin.Packages)):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise _checks.XinkitError(
                f"UV2Nix: nixpkgs is a flake (xin.flake(\"nixpkgs\", …)) or its .with_(…), not {type(self.nixpkgs).__name__}"
            )
        if self.prefer not in ("wheel", "sdist"):
            raise _checks.XinkitError(f"UV2Nix: prefer is 'wheel' or 'sdist', not {self.prefer!r}")
        if self.hash_seed is None:
            raise _checks.XinkitError(
                "UV2Nix: give a hash_seed (UV2Nix(…, hash_seed=0)): the environment's python runs with "
                + "PYTHONHASHSEED set to it. Without one Python picks a random seed per process, and "
                + "results that depend on the order of a set or dict of strings change from run to run"
            )
        if isinstance(self.hash_seed, bool) or not isinstance(self.hash_seed, int) or not 0 <= self.hash_seed <= 4294967295:  # pyright: ignore[reportUnnecessaryIsInstance]
            raise _checks.XinkitError(
                "UV2Nix: hash_seed is a number from 0 to 4294967295 (PYTHONHASHSEED; any one, it just "
                + f"has to stay the same), not {self.hash_seed!r}"
            )
        if not re.fullmatch(r"python3\d*|pypy3\d*", self.python):
            raise _checks.XinkitError(f"UV2Nix: python is a nixpkgs attribute (python3, python312, …), not {self.python!r}")
        # Checked, names normalized, copied: the caller's dicts stay theirs.
        object.__setattr__(self, "overrides", {_normalize(k): _override(k, v) for k, v in self.overrides.items()})

    def with_(self, **changes: object) -> UV2Nix:
        """A copy with other settings: `.with_(python="python312", hammer=None)`."""
        return dataclasses.replace(self, **changes)  # pyright: ignore[reportArgumentType]

    @overload
    def override(self, package: str, /) -> PythonOverride: ...
    @overload
    def override(self, overrides: Mapping[str, PythonOverride], /) -> UV2Nix: ...
    def override(self, arg: str | Mapping[str, PythonOverride], /) -> PythonOverride | UV2Nix:
        """With a dict: a new builder with these packages' overrides set (replacing what they
        had; see `PythonOverride`). With a package name: a copy of its override, `{}` if none.
        Together, to change one package: `py.override({"dppd": py.override("dppd") | {…}})`."""
        __tracebackhide__ = True
        if isinstance(arg, str):
            o = self.overrides.get(_normalize(arg), {})
            return _override(arg, o)  # a copy (attrs and build_systems too)
        if not isinstance(arg, Mapping):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise _checks.XinkitError(f"override: a package name, or a dict of package name to its override, not {type(arg).__name__}")
        return dataclasses.replace(self, overrides={**self.overrides, **{_normalize(k): v for k, v in arg.items()}})

    def lock_env(self, **variables: str) -> UV2Nix:
        """Environment variables for `uv lock`, for packages whose metadata wants them:
        `.lock_env(SKLEARN_ALLOW_DEPRECATED_SKLEARN_PACKAGE_INSTALL="True")`."""
        return dataclasses.replace(self, lock_vars=self.lock_vars + tuple((k, str(v)) for k, v in variables.items()))

    def _lock_key(self, packages: list[str], newer: Mapping[str, str]) -> str:
        """What the lock depends on besides date and Python, hashed: environments that agree
        on it share their lock."""

        def script(s: Script | None) -> object:
            if s is None or isinstance(s, str):
                return s
            return [x if isinstance(x, str) else [x.expression, repr(x.value)] for x in s]

        sources = [[p, o["source"].id, script(o.get("patch"))] for p, o in sorted(self.sources().items())]
        what = [packages, sorted(dict(self.lock_vars).items()), sources, sorted(newer.items())]
        return hashlib.sha256(json.dumps(what).encode()).hexdigest()[:8]

    def sources(self) -> dict[str, PythonOverride]:
        """The overrides that give a source."""
        return {p: o for p, o in self.overrides.items() if "source" in o}

    def _source(self, field: str) -> xin.Node:
        s: Source = getattr(self, field)
        if isinstance(s, xin.Node):
            return s
        repo = _REPOS[field]
        name = repo.rsplit("/", 1)[1]
        return xin.fetch(
            f"/src/{name}/{s[:12]}", url=f"https://github.com/{repo}/archive/{s}.tar.gz", unpack="tar", strip=1
        )

    def _overlays(self) -> Template:
        """`pkgs: [ overlay ]`: per package, its build systems, then its attrs (whose `old`
        has the build systems)."""
        parts: list[str | Template] = ["pkgs: let inherit (pkgs) lib; in [ (final: prev: { "]
        for p, o in sorted(self.overrides.items()):
            if not o.get("build_systems") and not o.get("attrs"):
                continue
            pkg: str | Template = t"prev.${{{p}}}"
            if systems := o.get("build_systems"):
                spec = " ".join(f"{x} = [ ];" for x in systems)
                pkg = _join([
                    "(", pkg, ".overrideAttrs (old: { nativeBuildInputs = ",
                    f"(old.nativeBuildInputs or [ ]) ++ final.resolveBuildSystem {{ {spec} }}; }}))",
                ])
            if attrs := o.get("attrs"):
                pkg = _join(["(", pkg, t".overrideAttrs (old: {dict(attrs)}))"])
            parts += [t"{p} = ", pkg, "; "]
        parts.append("}) ]")
        return _join(parts)

    async def env(
        self,
        date: str,
        packages: str | list[str],
        *,
        newer: Mapping[str, str] | None = None,
        name: str | None = None,
    ) -> PyEnv:
        """A virtualenv with `packages` (requirement strings; one may be given as a str) as uv
        resolves them on `date` (YYYY-MM-DD).

        `newer`: dates of their own for some packages, `{"pandas": "2024-10-01"}`, to get a
        release after `date` (still a wheel from PyPI; uv's `exclude-newer-package`). Their
        dependencies keep `date`.

        The environment is the job `<name>/env` (default `uv2nix/<date>/env`): give a name for
        a second environment of the same date. The lock it is made from is shared by every
        environment with the same date, packages, newer, Python, sources and lock_env."""
        __tracebackhide__ = True
        _checks.date(date, "env: date")
        packages = _checks.names(packages, "env: packages", _requirement)
        if not isinstance(newer or {}, Mapping):
            raise _checks.XinkitError(f"env: newer is a dict of package name to date, not {type(newer).__name__}")
        newer = {_normalize(p): _checks.date(d, f"env: newer[{p!r}]") for p, d in (newer or {}).items()}
        # Tools that don't depend on the date: shared by every environment, whatever the set's
        # config (the lock needs only a Python of the version; the environment gets the set's).
        flake = self.nixpkgs.flake if isinstance(self.nixpkgs, xin.Packages) else self.nixpkgs
        interpreter = flake.pkg(self.python, id=f"/uv2nix/tools/{self.python}")
        uv = flake.pkg("uv", id="/uv2nix/tools/uv")
        base = flake.expr("/uv2nix/tools/base", 'pkgs: pkgs.buildEnv { name = "base"; paths = [ pkgs.bash pkgs.coreutils ]; }')
        sh = xin.with_base(base)
        # The lock depends on the date, the packages, the Python and the lock's own settings, not
        # on the fixes: environments that differ only in fixes share it.
        with xin.under(f"/uv2nix/lock/{date}/{self.python}-{self._lock_key(packages, newer)}"):
            version = await interpreter.version
            major_minor = ".".join(version.split(".")[:2])
            named = {_name(r) for r in packages}
            sources = self.sources()
            deps = packages + [p for p in sources if p not in named]
            uv_sources = "".join(f'"{p}" = {{ path = "vendor/{p}" }}\n' for p in sources)
            dates = ", ".join(f'"{p}" = "{d}"' for p, d in sorted(newer.items()))
            pyproject = xin.literal(
                "pyproject.toml",
                t"""
                [project]
                name = "env"
                version = "0"
                requires-python = ">={major_minor}"
                dependencies = {deps!r}

                [tool.uv]
                exclude-newer-package = {{ {dates} }}

                [tool.uv.sources]
                {uv_sources}
                """,
            )
            # Sources, patched in jobs of their own: the lock carries them (vendor/<package>),
            # and uv2nix builds them from there.
            vendored: dict[str, xin.Node] = {}
            for p, o in sorted(sources.items()):
                src, patch = o["source"], o.get("patch")
                if patch is None:
                    vendored[p] = src
                    continue
                body = patch if isinstance(patch, Template) else Template(patch)
                vendored[p] = sh.build(
                    f"vendor/{p}",
                    script=Template("cp -r $in_src/. .\nchmod -R u+w .\n") + body,
                    inputs={"src": src},
                )
            # uv may write into the sources while reading their metadata (egg-info): it locks in a
            # scratch copy, and the output gets clean ones.
            copies: list[str | Template] = []
            for p, v in vendored.items():
                copies.append(t"mkdir -p /tmp/ws/vendor/{p} vendor/{p}\ncp -r {v}/. /tmp/ws/vendor/{p}/\ncp -r {v}/. vendor/{p}/\n")
            script = _join([
                t"mkdir -p /tmp/ws\ncp {pyproject} /tmp/ws/pyproject.toml\ncp {pyproject} pyproject.toml\n",
                *copies,
                t"chmod -R u+w /tmp/ws\ncd /tmp/ws\n",
                t"UV_PYTHON_DOWNLOADS=never UV_CACHE_DIR=/tmp/uv uv lock --exclude-newer {date} --python {interpreter}/bin/python3 || {{\n",
                # uv says a release after the date doesn't exist: say why.
                t"  echo 'note: uv only sees releases up to {date} (--exclude-newer). For a newer version of one package: "
                + t"env(…, newer={{\"<package>\": \"YYYY-MM-DD\"}}) (still a wheel), or the override {{\"source\": fetch_pypi(\"<package>\", \"<version>\")}} (the sdist)' >&2\n",
                "  exit 1\n}\n",
                'cp uv.lock "$OLDPWD/uv.lock"\n',
            ])
            lock = sh.netbuild(
                "lock", script=script, env=dict(self.lock_vars) or None, path=[uv, interpreter]
            )
        with xin.under(name or f"uv2nix/{date}"):
            inputs = {
                **{f: self._source(f) for f in ("pyproject_nix", "uv2nix", "build_system_pkgs")},
                "workspace": lock,
            }
            if self.hammer is not None:
                inputs["hammer"] = self._source("hammer")
            # ENV_EXPR is Nix code (a t-string value goes in as written), over the package set;
            # the settings are passed next to the inputs.
            settings = t"{{ python = {self.python}; source = {self.prefer}; overlays = {self._overlays()}; hash_seed = {self.hash_seed}; }}"
            node = self.nixpkgs.expr("env", t"pkgs: {Template(ENV_EXPR)} (inputs // {{ inherit pkgs; }} // {settings})", inputs=inputs)
            return PyEnv(node.id, date, tuple(packages), newer, self)

