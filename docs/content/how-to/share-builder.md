---
title: Share a configured builder between projects
weight: 22
---

# Share a configured builder between projects

A builder (`UV2Nix`, `NixR`) is a value: its settings and overrides, never changed. Each method
returns a new one. So the fixes your packages need can live in one
[xin library](https://tyberiusprime.github.io/xin/how-to/library/), and each project takes them
and refines them.

In the library, `labenv/__init__.py`:

```python
import xin

xin.use(xin.fetch("xinkit", git="https://github.com/TyberiusPrime/xinkit", rev="<commit>"))
from xinkit import NixR, UV2Nix, fetch_cran

R = NixR(overrides={
    "Rcpp": {"attrs": {"doCheck": False}},
}, extra={
    "kedd": {"version": "1.0.3", "source": fetch_cran("kedd", "1.0.3")},
})


def python(nixpkgs: xin.Flake) -> UV2Nix:
    return UV2Nix(nixpkgs, hash_seed=0, overrides={
        "dppd": {"build_systems": ["setuptools"]},
    })
```

In a project:

```python
xin.use(xin.fetch("labenv", git="https://example.org/lab/labenv", rev="main"))
import labenv


async def main() -> None:
    py = labenv.python(nixpkgs).override({"pandas": {"attrs": {"doCheck": False}}})
    py_env = await py.env("2025-10-30", ["pandas", "dppd"])
    r_env = await labenv.R.env("2025-10-30", ["jsonlite", "kedd"])
```

The project's override adds to the library's builder; the library's is unchanged, and so are
other projects that use it.

## Change a setting

`with_` returns a copy with other settings:

```python
py312 = py.with_(python="python312")
r_old = labenv.R.with_(nixpkgs="23.05")
```
