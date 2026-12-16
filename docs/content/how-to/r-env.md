---
title: Make an R environment
weight: 11
---

# Make an R environment

```python
async def main() -> None:
    r_env = await NixR().env("2025-10-30", ["jsonlite", "dplyr", "ggplot2", "DESeq2"])
    r = sh.builder(r_env, "bin/Rscript")
    r.build("plots", script=xin.ingest("plots.R"))
```

R and the packages come from [nixR](https://github.com/TyberiusPrime/nixR), which has CRAN and
Bioconductor as they were on each day; CRAN and Bioconductor packages are named alike. The
environment is the job `nixR/<date>`, with `bin/R` and `bin/Rscript`.

Keep `jsonlite` in an environment you run scripts with: that's how R scripts find their
inputs in xin.

## All of CRAN, or all of Bioconductor

```python
    everything = await NixR().env("2025-10-30", "cran")             # or "bioc_software"
```

That is many thousands of packages: big, and slow to build the first time.

## Two environments of the same date

```python
    deseq = await NixR().env("2025-10-30", ["jsonlite", "DESeq2"], name="R/deseq")
    plots = await NixR().env("2025-10-30", ["jsonlite", "ggplot2"], name="R/plots")
```

## Another nixpkgs than the date's

nixR builds each date on the nixpkgs release of its time. To build on another of its releases,
for example to match the glibc of a Python that loads this R through rpy2:

```python
r = NixR(nixpkgs="23.05")
```

## A newer nixR

nixR is pinned in `xin.lock` like any flake. To move it, in your program:

```python
xin.follow("nixR", "github:tyberiusprime/nixR/<commit>")
```

or give the flake: `NixR(flake=xin.flake("nixR", "github:tyberiusprime/nixR/<commit>"))`.
