---
title: Use another version of a package than the date gives
weight: 13
---

# Use another version of a package than the date gives

The date picks every version. Sometimes one package needs another: a fix released later, or
an older version a method was published with.

## Python: a later release from PyPI

`newer` gives a package a date of its own. Pin the version in the requirement as usual;
`newer` only lets uv see it:

```python
    py_env = await py.env("2024-06-01", ["pandas==2.2.3", "scipy"], newer={"pandas": "2024-10-01"})
```

It is still a wheel from PyPI. Its dependencies keep the environment's date.

A version uv can't see fails the lock with "no version of …" and a note saying so
(`xin job log /uv2nix/lock/…/lock`).

## Python: an exact source distribution

Give the package a `source`: `fetch_pypi` downloads its sdist from PyPI, any version:

```python
from xinkit import fetch_pypi

py = UV2Nix(nixpkgs, hash_seed=0, overrides={"dppd": {"source": fetch_pypi("dppd", "0.23")}})
```

Newer sdists spell the file name normalized (`Foo.Bar` as `foo_bar-1.0.tar.gz`): if the
download is missing, give `filename=` as PyPI's file list for that version shows it.

A source from anywhere else works the same way: a git commit, a local checkout:

```python
py = UV2Nix(nixpkgs, hash_seed=0, overrides={
    "dppd": {"source": xin.fetch("src/dppd", git="https://github.com/TyberiusPrime/dppd", rev="<commit>")},
})
```

A package with a source joins the environment even if the requirements don't name it.

## R: another version from CRAN or Bioconductor

Give the package a `version` and its `source`. Another version may depend on other packages
than the snapshot's: `deps` replaces its dependencies, by name:

```python
from xinkit import fetch_bioc, fetch_cran

r = NixR(overrides={
    "AsyK": {"version": "1.5.3", "source": fetch_cran("AsyK", "1.5.3"), "deps": ["ks", "locfit"]},
    "limma": {"version": "3.58.1", "source": fetch_bioc("limma", "3.58.1", "3.18")},
})
```

`fetch_cran` finds any version: CRAN keeps the newest in `src/contrib/` and the rest in its
archive, and both are tried. `fetch_bioc` takes the Bioconductor release, and `repo=` for data
packages (`"annotation"`, `"experiment"`).

The dependencies resolve to the versions of the environment's date.

## R: a package the date doesn't have

See [Add a package the date lacks](../fix-r-package/#add-a-package-the-date-lacks).
