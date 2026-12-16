---
title: Download from a server that only answers wget
weight: 30
---

# Download from a server that only answers wget

Some servers refuse curl, and so `xin.fetch`, even with another `user_agent` (a 403, or no
answer at all), but document wget and answer it. `fetch_wget` downloads with nixpkgs' wget, in a
[netbuild](https://tyberiusprime.github.io/xin/how-to/network-jobs/):

```python
from xinkit import fetch_wget

genome = fetch_wget(nixpkgs, "ref/genome", "https://example.org/files/genome.fa.gz")
sh.build("index", script=t"bwa index -p idx {genome.path('genome.fa.gz')}")
```

The output is a directory holding the file, named after the URL (or `filename=`). It takes
what `xin.fetch` takes for a URL: mirrors as a list, `unpack="tar"` or `"zip"` and `strip=1`,
`user_agent=` (default wget's own) and `headers=`, and also `wget_args=` (`["--timeout=600"]`).
Everything you pass is in the recipe, the graph and the job log: no tokens.

It takes turns at its server with the fetches there: one download at a time, unless
`xin.configure_fetch` allows more. A server that turns away one request right after another
wants a pause: `xin.configure_fetch("example.org", delay="2s")`.

The first download is pinned in `xin.lock`, and later builds use the pin without asking the
server again; `xin lock update ref/genome` asks again, and fails if the content changed. To put
the pin into the program, pass `oh=` with the output hash `xin lock list` shows.

Unlike a fetch, it is identified by its recipe until it is pinned: another URL or another
nixpkgs downloads again (the same bytes keep the pin, and nothing downstream rebuilds). Use
`xin.fetch` where it works.
