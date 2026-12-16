---
title: How an R environment is made
weight: 20
---

# How an R environment is made

[nixR](https://github.com/TyberiusPrime/nixR) is a Nix flake with CRAN and Bioconductor as they
were on each day: for each date, the packages and their versions, their dependencies and
their source hashes, and the nixpkgs release to build them on. `NixR.env` asks it for R and a
list of packages as of a date; the result is one Nix node, the job `nixR/<date>`.

So there is no lock to resolve, and no network job: the snapshot already says what each
package was on that day. The flake itself is pinned in `xin.lock`, like any flake, and
`xin.follow("nixR", …)` moves it.

## Changes, checked first

Overrides and extra packages become arguments of nixR's function: derivation attributes,
dependency edits, additional packages with their sources as inputs. xinkit checks them in
Python before Nix sees them (dates, package names, versions, keys), so a mistake is an error at
your line rather than a Nix trace.

Sources are xin nodes (`fetch_cran`, `fetch_bioc`, `xin.fetch`), downloaded by xin and pinned
in `xin.lock`: nixR gets them as inputs, and never downloads on its own.
