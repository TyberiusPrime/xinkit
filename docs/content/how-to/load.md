---
title: Load xinkit into a xin program
weight: 1
---

# Load xinkit into a xin program

xinkit is fetched like data, pinned in `xin.lock` on first use, and loaded with `xin.use`:

```python
import xin

xin.use(xin.fetch("xinkit", git="https://github.com/TyberiusPrime/xinkit", rev="main"))
from xinkit import NixR, UV2Nix, fetch_cran
```

The first build says which commit `main` was frozen at:

```console
fetched   xinkit  fe2209ade5a6  (downloaded, pinned in xin.lock; fa5eb1d67ae3)
          git without a commit: pinned to fa5eb1d67ae3, what main names now; "xin lock update 'xinkit'" takes the newest
```

## Take a newer xinkit

```console
$ xin lock update xinkit
```

The next build uses what `main` names now. An environment whose recipe xinkit changed is
rebuilt; one whose recipe is the same is not.

## Pin a commit in the program

Give a commit as `rev`: the program then says which xinkit it uses, whatever its `xin.lock`
holds.

```python
xin.use(xin.fetch("xinkit", git="https://github.com/TyberiusPrime/xinkit", rev="<commit>"))
```

## Use a checkout of your own

To work on xinkit, or try a change, load a local copy instead:

```python
xin.use(xin.ingest(id="xinkit", path="../xinkit/"))
```

## Completion in the editor

`xin.use` puts xinkit where editors find it (`.xin/py/`): `UV2Nix`, `NixR` and the rest
complete, with their documentation, after the first build.
