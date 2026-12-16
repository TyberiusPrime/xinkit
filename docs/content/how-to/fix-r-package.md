---
title: Fix an R package, or add one the date lacks
weight: 21
---

# Fix an R package, or add one the date lacks

Changes to an R package go in its *override*; packages the date's snapshot doesn't have go in
`extra`. Both are checked in Python before Nix sees them: a misspelled key or a malformed
version is an error at your line.

## Its dependencies are wrong

nixR takes each package's R dependencies from the snapshot. Edit them, by name:

```python
r = NixR(overrides={
    "ggplot2": {"add_deps": ["Matrix"], "drop_deps": ["MASS"]},
})
```

or replace them all with `deps`. Not both.

## It needs a flag, or its checks fail

`attrs` sets derivation attributes: data, or Nix code as a t-string, with `old` (the
attributes before) in scope:

```python
r = NixR(overrides={
    "Rcpp": {"attrs": {"doCheck": False, "NIX_CFLAGS_COMPILE": t'(old.NIX_CFLAGS_COMPILE or "") + " -Wno-error"'}},
})
```

## Another version

See [Use another version of a package](../other-versions/#r-another-version-from-cran-or-bioconductor).

## Add a package the date lacks

A package removed from CRAN before the date, or never on it. nixR doesn't read
`DESCRIPTION`: name its R dependencies. They resolve to the versions of the date.

```python
r = NixR(extra={
    "kedd": {"version": "1.0.3", "source": fetch_cran("kedd", "1.0.3")},
    "kerdiest": {"version": "1.2", "source": fetch_cran("kerdiest", "1.2"), "deps": ["date", "chron", "evir"]},
})
R = await r.env("2023-10-24", ["jsonlite", "kerdiest"], name="R/kerdiest")
```

An extra package is installed only if `env`'s packages list it.

## A package from GitHub

Any node is a source: a git commit, a local checkout. Make the version up, in digits:

```python
r = NixR(extra={
    "harmony": {
        "version": "0.0.0.9000",
        "source": xin.fetch("src/harmony", git="https://github.com/immunogenomics/harmony", rev="<commit>"),
        "deps": ["dplyr", "cowplot", "ggplot2", "Matrix", "Rcpp", "RcppArmadillo"],
        "attrs": {"preConfigure": "patchShebangs configure"},
    },
})
```

## Change one package's override

`r.override(dict)` replaces the named packages' overrides; `r.override("Rcpp")` is a copy of
one (`{}` if none):

```python
r = r.override({"Rcpp": r.override("Rcpp") | {"attrs": {"doCheck": True}}})
```

For `extra`, use `with_`: `r = r.with_(extra=r.extra | {"kedd": {…}})`.
