---
title: Jobs
weight: 20
---

# Jobs

The jobs xinkit declares, by id. An id without a leading `/` is relative: it goes under the
`xin.under` prefix where you call xinkit. Ids with a leading `/` are the same in every project
and library, so environments that agree share them.

## Python (`UV2Nix`)

| Job | What |
|---|---|
| `uv2nix/<date>/env`, or `<name>/env` | The environment: a Nix node, the virtualenv. |
| `/uv2nix/lock/<date>/<python>-<key>/lock` | `uv lock` as of the date: a netbuild, pinned in `xin.lock`. `<key>` is a hash of the requirements, sources and patches, `newer` and `lock_env`: environments that agree on them share the lock. |
| `/uv2nix/lock/<date>/<python>-<key>/vendor/<package>` | A source with a `patch`, patched. |
| `/uv2nix/tools/<python>`, `/uv2nix/tools/uv`, `/uv2nix/tools/base` | The tools the lock runs with, from your nixpkgs. |
| `/src/uv2nix/<rev>`, `/src/pyproject.nix/<rev>`, `/src/build-system-pkgs/<rev>`, `/src/uv2nix_hammer_overrides/<rev>` | The libraries, by the first 12 characters of their revision. |
| `/src/pypi/<package>/<version>` | `fetch_pypi`'s download. |

## R (`NixR`)

| Job | What |
|---|---|
| `nixR/<date>`, or `<name>` | The environment: a Nix node with `bin/R` and `bin/Rscript`. |
| `/src/cran/<package>/<version>` | `fetch_cran`'s download. |
| `/src/bioc/<package>/<version>` | `fetch_bioc`'s download. |

## Downloads (`fetch_wget`)

| Job | What |
|---|---|
| the `id` you give | The download: a netbuild, pinned in `xin.lock`. |
| `/fetch_wget/tools`, `/fetch_wget/tools-zip` | wget and the unpackers, from your nixpkgs. |
