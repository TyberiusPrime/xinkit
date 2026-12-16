---
title: Make a Python environment
weight: 10
---

# Make a Python environment

```python
nixpkgs = xin.flake("nixpkgs", "github:NixOS/nixpkgs/<commit>")
sh = xin.with_base(base)


async def main() -> None:
    py_env = await UV2Nix(nixpkgs, hash_seed=0).env("2025-10-30", ["pandas", "scipy>=1.14"])
    python = sh.builder(py_env, "bin/python3")
    python.build("table", script=t"import pandas; pandas.read_csv({penguins}).describe().to_csv('table.csv')")
```

- The packages are requirements as pip takes them: `"pandas"`, `"scipy>=1.14"`,
  `"dppd==0.23"`, extras (`"xarray[io]"`). One package may be given as a string.
- The date is a day, `YYYY-MM-DD`: uv sees the releases PyPI had up to then.
- `env` is awaited: it reads the Python's version first. Call it in `async def main()`.

The environment is the job `uv2nix/<date>/env`. Its lock (which versions, from uv) is a
[netbuild](https://tyberiusprime.github.io/xin/how-to/network-jobs/), pinned in `xin.lock`:
the same date gives the same versions, even if PyPI changes.

## Two environments of the same date

The second needs a name of its own, or both would be `uv2nix/<date>/env`:

```python
    stats = await py.env("2025-10-30", ["pandas", "statsmodels"], name="py/stats")   # job py/stats/env
    plots = await py.env("2025-10-30", ["pandas", "plotnine"], name="py/plots")
```

## The hash seed

`hash_seed` is required: the environment's Python runs with `PYTHONHASHSEED` set to it.
Without one, Python picks a random seed per process, and anything iterated in hash order (a set
of strings) comes out in another order each run, and so would a result written in that order.
Any number from 0 to 4294967295 does. Another one is another environment: what uses it
rebuilds.

## Another Python

`python` is the nixpkgs attribute of the interpreter:

```python
py = UV2Nix(nixpkgs, python="python312", hash_seed=0)
```

## Built from source

Wheels are used where PyPI has them. `prefer="sdist"` builds every package from its source
distribution instead (slower, and more packages need help):

```python
py = UV2Nix(nixpkgs, hash_seed=0, prefer="sdist")
```

## A configured nixpkgs

A package set with its own config or overlays works as well as the flake:

```python
py = UV2Nix(nixpkgs.with_(allow_unfree=True), hash_seed=0)
```

## Completion in the editor

For completion of the environment's packages in your scripts:

```python
    xin.editor(py_env, root="scripts")
```

See xin's [Get completion for your scripts' packages in the
editor](https://tyberiusprime.github.io/xin/how-to/editor-completion/).

## When it fails

`xin job log <id>` shows why. A lock that fails (`/uv2nix/lock/…/lock`) is uv: a version that
doesn't exist on that date, or requirements that conflict. An environment that fails
(`…/env`) is a package that doesn't build in Nix: see
[Fix a Python package](../fix-python-package/).
