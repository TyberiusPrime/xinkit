---
title: Use other revisions of uv2nix, nixR and the fixes
weight: 23
---

# Use other revisions of uv2nix, nixR and the fixes

xinkit pins the libraries it builds with. Each can be moved, or replaced by a fork or a local
checkout.

## Python: uv2nix, pyproject.nix, build-system-pkgs, the hammer collection

Each is a revision of its GitHub repository, or a node holding its source:

```python
py = UV2Nix(
    nixpkgs,
    hash_seed=0,
    uv2nix="<commit of pyproject-nix/uv2nix>",
    hammer=xin.ingest(id="src/hammer", path="../uv2nix_hammer_overrides/"),
)
```

| Setting | Repository |
|---|---|
| `uv2nix` | [pyproject-nix/uv2nix](https://github.com/pyproject-nix/uv2nix) |
| `pyproject_nix` | [pyproject-nix/pyproject.nix](https://github.com/pyproject-nix/pyproject.nix) |
| `build_system_pkgs` | [pyproject-nix/build-system-pkgs](https://github.com/pyproject-nix/build-system-pkgs) |
| `hammer` | [TyberiusPrime/uv2nix_hammer_overrides](https://github.com/TyberiusPrime/uv2nix_hammer_overrides); `None` leaves it out |

A revision is downloaded once and pinned in `xin.lock` (job `/src/<repository>/<revision>`).

## R: nixR

nixR is a flake, pinned in `xin.lock`. Move it for the whole project, libraries included:

```python
xin.follow("nixR", "github:tyberiusprime/nixR/<commit>")
```

or for one builder: `NixR(flake=xin.flake("nixR", "github:tyberiusprime/nixR/<commit>"))`.
