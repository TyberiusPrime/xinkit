"""Downloads with wget, for servers that turn xin's own fetch away.

    data = fetch_wget(nixpkgs, "ref/genome", "https://example.org/files/genome.fa.gz")

Some servers refuse curl (a 403, or no answer at all) but document wget, and answer it. A
`fetch_wget` is a netbuild: wget from your nixpkgs, run in the sandbox with the network,
its output pinned in xin.lock on first download. Later builds use the pin without asking the
server again; `xin lock update <id>` asks again, and fails if the content changed.

Try `xin.fetch` first (with `user_agent=` and `headers=`, if the server wants those): it is
identified by its content alone, so a mirror or another tool with the same bytes is the same
fetch. A `fetch_wget` is identified by its recipe until it is pinned: changing the URL, the
headers or nixpkgs asks again (same bytes, same pin, nothing downstream rebuilds).
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Mapping, Sequence
import functools
from typing import Literal

import xin

from . import _checks

_HEADER_NAME = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")


def _line(v: object, what: str) -> str:
    """A str of one line: it becomes one argument of wget, a header value at most."""
    __tracebackhide__ = True
    if not isinstance(v, str):
        raise _checks.XinkitError(f"{what}: want a str, not {type(v).__name__}")
    if "\n" in v or "\r" in v or "\0" in v:
        raise _checks.XinkitError(f"{what}: {v!r}: one line, please")
    return v


def _urls(v: object) -> list[str]:
    __tracebackhide__ = True
    urls = [v] if isinstance(v, str) else v
    if not isinstance(urls, Sequence) or not urls:
        raise _checks.XinkitError(f"fetch_wget: url is a URL, or a list of mirrors, not {v!r}")
    for u in urls:  # pyright: ignore[reportUnknownVariableType]
        u = _line(u, "fetch_wget: url")
        if not re.match(r"(https?|ftp)://[^/]", u):
            raise _checks.XinkitError(f"fetch_wget: url {u!r}: want http(s):// or ftp://")
    return list(urls)  # pyright: ignore[reportUnknownArgumentType]


def _filename(urls: list[str], filename: object) -> str:
    __tracebackhide__ = True
    if filename is None:
        filename = re.split(r"[?#]", urls[0], maxsplit=1)[0].rstrip("/").rsplit("/", 1)[-1]
        if "://" in urls[0] and urls[0].split("://", 1)[1].split("/", 1)[0] == filename:
            filename = ""  # the host: no path to name the file after
    f = _line(filename, "fetch_wget: filename")
    if not f or "/" in f or f in (".", ".."):
        raise _checks.XinkitError(
            f"fetch_wget: {urls[0]!r} names no file{'' if filename is None else f' ({f!r})'}: give filename="
        )
    return f


def fetch_wget(
    nixpkgs: xin.Flake | xin.Packages,
    id: str,
    url: str | list[str],
    *,
    filename: str | None = None,
    user_agent: str | None = None,
    headers: Mapping[str, str] | None = None,
    unpack: Literal["none", "tar", "zip"] = "none",
    strip: int = 0,
    wget_args: Sequence[str] = (),
    oh: str | None = None,
    hosts: str | None = None
) -> xin.Node:
    """A download with nixpkgs' wget: the job `id`, a netbuild pinned in xin.lock on first run.

    `url`: one URL, or mirrors tried in order until one downloads. The output is a directory
    holding the file, named `filename` (default: the first URL's last path segment); in a script,
    `{data.path("genome.fa.gz")}`.

    `unpack`, as `xin.fetch`'s: `"none"` (the default) keeps the file as downloaded; `"tar"`
    (any compression: gzip, xz, bzip2, zstd) and `"zip"` put the archive's contents in the
    directory instead, with `strip` leading directories removed (`strip=1` for the usual
    `tool-1.2/` top directory of a release archive).

    `user_agent` (default wget's own, `Wget/<version>`) and `headers` (`{"Referer": …}`) are
    sent to every mirror. `wget_args`: more of wget's options, as a list of arguments
    (`["--timeout=600"]`). All of these are in the recipe, the graph and the job log: no tokens.
    `oh`: the expected output (`xin lock list`), to put the pin into the program."""
    __tracebackhide__ = True
    if not isinstance(nixpkgs, (xin.Flake, xin.Packages)):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise _checks.XinkitError(
            f"fetch_wget: nixpkgs is a flake (xin.flake(\"nixpkgs\", …)) or its .with_(…), not {type(nixpkgs).__name__}"
        )
    urls = _urls(url)
    name = _filename(urls, filename)
    if unpack not in ("none", "tar", "zip"):
        raise _checks.XinkitError(f"fetch_wget: unpack is 'none', 'tar' or 'zip', not {unpack!r}")
    if isinstance(strip, bool) or not isinstance(strip, int) or strip < 0:  # pyright: ignore[reportUnnecessaryIsInstance]
        raise _checks.XinkitError(f"fetch_wget: strip is a number of directories (0, 1, …), not {strip!r}")
    if strip and unpack == "none":
        raise _checks.XinkitError("fetch_wget: strip is for unpack=\"tar\" or \"zip\"")
    if isinstance(wget_args, str) or not isinstance(wget_args, Sequence):  # pyright: ignore[reportUnnecessaryIsInstance]
        raise _checks.XinkitError(f"fetch_wget: wget_args is a list of arguments, not {wget_args!r}")

    args = ["--no-verbose", "--ca-certificate=/etc/ssl/certs/ca-certificates.crt"]
    if user_agent is not None:
        args.append(f"--user-agent={_line(user_agent, 'fetch_wget: user_agent')}")
    if not isinstance(headers or {}, Mapping):
        raise _checks.XinkitError(f"fetch_wget: headers is a dict of header name to value, not {type(headers).__name__}")
    for k, v in (headers or {}).items():
        if not isinstance(k, str) or not _HEADER_NAME.fullmatch(k):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise _checks.XinkitError(f"fetch_wget: headers: {k!r} is not a header name")
        if k.lower() == "user-agent":
            raise _checks.XinkitError("fetch_wget: headers: give the User-Agent as user_agent=")
        args.append(f"--header={k}: {_line(v, f'fetch_wget: headers[{k!r}]')}")
    args += [_line(a, "fetch_wget: wget_args") for a in wget_args]

    # One environment for everything the script runs (tar unpacks by what it finds on PATH).
    # bsdtar (libarchive) only for zip: the others keep the recipe, and with it their pins.
    base = _get_wget_tools(nixpkgs, unpack)
    q = shlex.quote
    tries = "".join(f"wget {' '.join(map(q, args))} -O /tmp/dl/{q(name)} {q(u)} && exit 0\n" for u in urls)
    if unpack == "tar":
        place = f"tar -xf /tmp/dl/{q(name)} --strip-components={strip} --no-same-owner --no-same-permissions\n"
    elif unpack == "zip":
        # bsdtar reads zip, and refuses entries outside the directory (absolute, ..).
        place = f"bsdtar -xf /tmp/dl/{q(name)} --strip-components={strip} --no-same-owner\n"
    else:
        place = f"mv /tmp/dl/{q(name)} {q(name)}\n"
    script = (
        "mkdir -p /tmp/dl\n"
        # Each mirror in a subshell of its own: the first that downloads ends the loop.
        + f"if ! (\n{tries}exit 1\n); then\n"
        + f"  echo 'fetch_wget: no URL downloaded ({len(urls)} tried; wget says why above)' >&2\n  exit 1\nfi\n"
        + place
    )
    return xin.with_base(base).netbuild(id, script=script, oh=oh, hosts=hosts)

@functools.cache
def _get_wget_tools(nixpkgs, unpack):
    flake = nixpkgs.flake if isinstance(nixpkgs, xin.Packages) else nixpkgs
    tools = "bash coreutils wget gnutar gzip xz bzip2 zstd" + (" libarchive" if unpack == "zip" else "")
    base = flake.expr(
        "/fetch_wget/tools" + ("-zip" if unpack == "zip" else ""),
        f'pkgs: pkgs.buildEnv {{ name = "fetch-wget"; paths = with pkgs; [ {tools} ]; }}',
    )
    return base
