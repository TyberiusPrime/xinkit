---
title: Fix a Python package that doesn't lock or build
weight: 20
---

# Fix a Python package that doesn't lock or build

Most packages build as they are: uv2nix and the
[uv2nix_hammer_overrides](https://github.com/TyberiusPrime/uv2nix_hammer_overrides) collection
know what many of them need. For the rest, everything a package needs goes in one place, its
*override*:

```python
py = UV2Nix(nixpkgs, hash_seed=0, overrides={
    "dppd": {
        "source": xin.fetch("src/dppd", git="https://github.com/TyberiusPrime/dppd", rev="<commit>"),
        "patch": "rm t.txt",                 # before uv locks it
        "build_systems": ["setuptools"],
        "attrs": {"doCheck": False},         # when Nix builds it
    },
})
```

Package names may be spelled any way: `Python_DateUtil` is `python-dateutil`.

Find which job failed and why with `xin job log <id>`: the lock (`/uv2nix/lock/…/lock`) is uv
reading the packages' metadata; the environment (`…/env`) is Nix building them.

## It needs a build system its metadata doesn't name

A source distribution that builds with setuptools but doesn't say so fails in Nix with
`No module named 'setuptools'`, or similar:

```python
py = py.override({"dppd": {"build_systems": ["setuptools"]}})
```

## It needs a library, or its tests fail

`attrs` sets the package's derivation attributes, as Nix's `overrideAttrs` does: data, or Nix
code as a t-string. `old` is the attributes before; `final`, `prev`, `pkgs` and `lib` are in
scope too:

```python
py = py.override({
    "h5py": {"attrs": {"buildInputs": t"old.buildInputs ++ [ pkgs.hdf5 ]"}},
    "pandas": {"attrs": {"doCheck": False}},
})
```

## Its source needs a change before it locks

`patch` is a shell script run in a writable copy of `source` before uv reads it, in a job of
its own (`/uv2nix/lock/…/vendor/<package>`). The environment is built from the same patched
copy. Typical: a version versioneer can't find without git tags.

```python
py = py.override({
    "dppd": {
        "source": xin.fetch("src/dppd", git="https://github.com/TyberiusPrime/dppd", rev="<commit>"),
        "patch": "echo '__version__ = \"0.23\"' > src/dppd/_version.py",
    },
})
```

A patch needs a `source`: packages from PyPI are fixed with `attrs`.

## Its metadata wants an environment variable

```python
py = py.lock_env(SKLEARN_ALLOW_DEPRECATED_SKLEARN_PACKAGE_INSTALL="True")
```

## The collection's fix gets in the way

`hammer=None` leaves the uv2nix_hammer_overrides collection out:

```python
py = py.with_(hammer=None)
```

## Change one package's override

`py.override(dict)` replaces the named packages' overrides. To change one part of one, read it
first: `py.override("dppd")` is a copy of its override (`{}` if none):

```python
py = py.override({"dppd": py.override("dppd") | {"source": fetch_pypi("dppd", "0.31")}})
```

## What rebuilds

The lock depends on the date, the requirements, the Python, the sources and patches,
`newer` and `lock_env`: not on `build_systems` or `attrs`. A fix to how a package is built
rebuilds the environment, not the lock.
