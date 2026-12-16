---
title: Your first environments
weight: 10
---

# Your first environments

You'll add a Python environment and an R environment to a xin project, each with its packages
as they were on 30 October 2025, run a script in each, and make a variant of one.

Start in a xin project with a `data/penguins.csv` (any CSV file with a few numeric columns
does) and this `xinfile.py`:

```python
import xin

nixpkgs = xin.flake("nixpkgs", "github:NixOS/nixpkgs/6aee2eedcd705cc9d95d35c676d38b533ef8ac0b")
sh = xin.with_base(nixpkgs.expr("/tools/base", 'pkgs: pkgs.buildEnv { name = "base"; paths = with pkgs; [ bash coreutils ]; }'))
penguins = xin.ingest("data/penguins.csv")
```


## 1. Load xinkit

xinkit is a xin library: xin fetches it like data and loads it with `xin.use`. Add, below
`import xin`:

```python
xin.use(xin.fetch("xinkit", git="https://github.com/TyberiusPrime/xinkit", rev="main"))
from xinkit import NixR, UV2Nix
```

Run `xin build`. The first build says which commit `main` was frozen at:

```console
fetched   xinkit  fe2209ade5a6  (downloaded, pinned in xin.lock; fa5eb1d67ae3)
          git without a commit: pinned to fa5eb1d67ae3, what main names now; "xin lock update 'xinkit'" takes the newest
```

From now on, every build uses that commit, until you ask for another.


## 2. A Python environment

An environment needs to know its Python before it can be locked, so it is made in
`async def main()`, the part of a xin program that may wait for results. Add:

```python
async def main() -> None:
    py_env = await UV2Nix(nixpkgs, hash_seed=0).env("2025-10-30", ["pandas", "scipy>=1.14"])
    python = sh.builder(py_env, "bin/python3")
    python.build(
        "summary",
        script=t"import pandas; pandas.read_csv({penguins}).describe().to_csv('summary.csv')",
        export=True,
    )
```

- `UV2Nix(nixpkgs, hash_seed=0)` is a *builder*: it says how environments are made, here on
  your nixpkgs' Python. `hash_seed` is the `PYTHONHASHSEED` the environment's Python runs
  with: any number does, but there must be one, so that a set of strings comes out in the same
  order every run.
- `.env(date, packages)` is the environment: packages as requirements, the way pip takes them.
- `sh.builder(py_env, "bin/python3")` runs scripts with the environment's Python, as in
  [xin's guide](https://tyberiusprime.github.io/xin/how-to/other-languages/).

Run `xin build`. Two jobs do the work:

- `/uv2nix/lock/2025-10-30/python3-…/lock` asks uv which versions PyPI had on that day. It
  needs the network, so xin pins its result in `xin.lock`: the next build, and anyone else's
  with your `xin.lock`, gets the same versions without asking PyPI again.
- `uv2nix/2025-10-30/env` builds the environment from that lock, in Nix.

Then `summary` runs, and `xin-results/summary/summary.csv` holds the table. Run `xin build`
again: nothing is rebuilt.


## 3. An R environment

Add to `main`:

```python
    r_env = await NixR().env("2025-10-30", ["jsonlite", "dplyr"])
    r = sh.builder(r_env, "bin/Rscript")
    r.build(
        "means",
        script=t"library(dplyr); read.csv({penguins}) |> summarise(across(where(is.numeric), mean)) |> write.csv('means.csv')",
        export=True,
    )
```

`NixR()` takes R and the packages from [nixR](https://github.com/TyberiusPrime/nixR), which
has CRAN and Bioconductor as they were on each day. `jsonlite` is how R scripts find their
inputs in xin: keep it in every R environment you run scripts with.

Run `xin build`: the environment is the job `nixR/2025-10-30`, and `xin-results/means/`
holds the result.


## 4. A variant

An environment remembers its date, its packages and its builder. Another one with a package
more and one less:

```python
    plots_env = await py_env.adjust(add=["plotnine"], remove=["scipy"], name="py/plots")
```

It has the same date and builder as `py_env`, its own name (`py/plots/env`) and its own lock.
`py_env` is unchanged, and so is everything built with it.


## 5. A year later

Change nothing and build again in a year: the lock is pinned, the environment is in the
store, nothing changes. Clone the project on another machine, with its `xin.lock`: the same
versions, the same environment.

To move on, change the date. A new date is a new lock and a new environment, and what uses it
rebuilds; xin's [history](https://tyberiusprime.github.io/xin/how-to/history/) still has the
old results.


## Where next

- [Another version of one package](../../how-to/other-versions/) than the date gives.
- [When a Python package doesn't build](../../how-to/fix-python-package/), and
  [when an R package doesn't](../../how-to/fix-r-package/).
- [How a Python environment is made](../../explanation/python/).
