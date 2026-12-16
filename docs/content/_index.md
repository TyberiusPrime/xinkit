---
title: xinkit
type: docs
---

# xinkit

xinkit is a library for [xin](https://tyberiusprime.github.io/xin/) programs: Python and R
environments with the packages as PyPI, CRAN and Bioconductor had them on a given day, built
reproducibly through Nix.

nixpkgs has one version of each package, and the set that fits a pinned nixpkgs commit is
rarely the set an analysis needs. xinkit asks for a date and a list of packages instead:

- `UV2Nix`: Python packages from PyPI, resolved by uv as of the date, built with uv2nix on
  your nixpkgs' Python;
- `NixR`: R with CRAN and Bioconductor as of the date, from
  [nixR](https://github.com/TyberiusPrime/nixR);
- `fetch_wget`: downloads from servers that turn xin's own fetch away.

Same date and packages, same environment: on your machine, on a colleague's, in a year.


## An example

```python
import xin

xin.use(xin.fetch("xinkit", git="https://github.com/TyberiusPrime/xinkit", rev="main"))
from xinkit import NixR, UV2Nix

nixpkgs = xin.flake("nixpkgs", "github:NixOS/nixpkgs/6aee2eedcd705cc9d95d35c676d38b533ef8ac0b")
sh = xin.with_base(nixpkgs.expr("/tools/base", 'pkgs: pkgs.buildEnv { name = "base"; paths = with pkgs; [ bash coreutils ]; }'))
penguins = xin.ingest("data/penguins.csv")


async def main() -> None:
    py_env = await UV2Nix(nixpkgs, hash_seed=0).env("2025-10-30", ["pandas", "scipy>=1.14"])
    python = sh.builder(py_env, "bin/python3")
    python.build("table", script=t"import pandas; pandas.read_csv({penguins}).describe().to_csv('table.csv')", export=True)

    r_env = await NixR().env("2025-10-30", ["jsonlite", "dplyr", "ggplot2"])  # jsonlite: how R scripts find their inputs
    r = sh.builder(r_env, "bin/Rscript")
    r.build("plots", script=xin.ingest("plots.R"), inputs={"penguins": penguins}, export=True)
```

Each environment is a node of the graph like any other: built once, kept in the store by its
content, and rebuilt only when its date, its packages or its builder change.


## How these docs are organised

The docs follow [Diátaxis](https://diataxis.fr/), as xin's do.

| | |
|---|---|
| [**Tutorials**](tutorials/) | Your first environments, step by step. Start here. |
| [**How-to guides**](how-to/) | Recipes: load xinkit, another version of a package, a package that doesn't build, a variant of an environment. |
| [**Reference**](reference/) | The facts: every class and function, the jobs xinkit makes. |
| [**Explanation**](explanation/) | How an environment is made, and why builders are values. |

xinkit assumes you know xin's basics: projects, nodes, builders, `async def main()`. xin's
[tutorials](https://tyberiusprime.github.io/xin/tutorials/) teach them.

The source is at [github.com/TyberiusPrime/xinkit](https://github.com/TyberiusPrime/xinkit).
