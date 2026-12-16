---
title: How a Python environment is made
weight: 10
---

# How a Python environment is made

`UV2Nix.env` makes two things: a lock, then an environment from it.

## The lock: uv, as of a date

uv resolves the requirements with `uv lock --exclude-newer <date>`: it sees only the releases
PyPI had up to that day. That gives the versions PyPI would have given then, and a way to say
which ones a project uses without listing them all.

Resolving needs the network, and PyPI may change: a release can be yanked, a file replaced.
So the lock is a [netbuild](https://tyberiusprime.github.io/xin/how-to/network-jobs/): its
output is pinned in `xin.lock` on first run, and later builds use the pin. Anyone with your
`xin.lock` gets the same lock, without asking PyPI. `xin lock update` asks again.

The lock depends only on what uv sees: the date, the requirements, the Python version, the
sources and their patches, `newer` and `lock_env`. Its job id carries a hash of those, under
`/uv2nix/lock/` at the top of the graph: two environments that agree on them share one lock,
in one project or across projects on a shared store. How the packages are built (`attrs`,
`build_systems`) is not part of it: fixing a build doesn't resolve again.

## The environment: uv2nix, in Nix

[uv2nix](https://github.com/pyproject-nix/uv2nix) turns the lock into a Nix expression: each
package a derivation, built with your nixpkgs' Python, the virtualenv their union. The
expression is pure: everything it reads is an input, so the same lock, nixpkgs and overrides
give the same environment.

Packages that need more than their metadata says get it from overlays, applied in order:
build systems from build-system-pkgs, the lock, the
[uv2nix_hammer_overrides](https://github.com/TyberiusPrime/uv2nix_hammer_overrides)
collection of known fixes, then your overrides. Yours come last, so they win.

Wheels are preferred: they need no compiler and rarely any help. `prefer="sdist"` builds every
package from source instead.

## The hash seed

Python salts the hash of strings with a random seed per process. A set of strings, iterated,
comes out in another order each run, and so does anything written in that order. That is a
result that differs between two runs of the same job, which xin would see as
[irreproducible](https://tyberiusprime.github.io/xin/explanation/reproducibility/).

So every environment's `python` (each name of it in `bin/`) is a small script that sets
`PYTHONHASHSEED` to the builder's `hash_seed` and starts the real interpreter. xinkit asks for
the seed rather than choosing one: it is part of the recipe, and a default would hide that.
