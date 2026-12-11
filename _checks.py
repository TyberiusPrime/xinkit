"""Checks shared by xinkit's helpers: the user's arguments, checked in Python before Nix sees
them, with errors that name the argument and point at the user's line.

Every function here (and every public entry point that calls them) sets `__tracebackhide__`:
the errors are about the caller's arguments, so xin's traceback stops at the caller's line.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from string.templatelib import Template
from typing import Any

import xin


class XinkitError(xin.XinError):
    """A mistake in the arguments of a xinkit helper."""


_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
# By hand: the program can't import datetime (xin keeps the clock out of graph programs).
_DAYS = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
_NIX_ATTR = re.compile(r"[A-Za-z_][A-Za-z0-9_'-]*")


def date(d: object, what: str) -> str:
    """A calendar day, `YYYY-MM-DD`."""
    __tracebackhide__ = True
    m = _DATE.fullmatch(d) if isinstance(d, str) else None
    if m is None:
        raise XinkitError(f"{what}: {d!r}: want a date, YYYY-MM-DD")
    y, mo, day = (int(x) for x in m.groups())
    leap = y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
    if not 1 <= mo <= 12 or not 1 <= day <= _DAYS[mo - 1] or (mo == 2 and day == 29 and not leap):
        raise XinkitError(f"{what}: {d!r}: no such day")
    return m.group(0)


def node(v: object, what: str) -> xin.Node:
    """A node (a source: `xin.fetch`, `xin.ingest`, a netbuild, …)."""
    __tracebackhide__ = True
    if not isinstance(v, xin.Node):
        raise XinkitError(f"{what}: want a node (xin.fetch, xin.ingest, …), not {type(v).__name__}")
    return v


def script(v: object, what: str) -> str | Template:
    """A shell script: a str as written, or a t-string."""
    __tracebackhide__ = True
    if not isinstance(v, (str, Template)):
        raise XinkitError(f"{what}: want a shell script (a str or t-string), not {type(v).__name__}")
    return v


def names(v: object, what: str, check: Callable[[str, str], str] = lambda s, _: s) -> list[str]:
    """A list of names; one may be given as a str. `check` checks (and normalizes) each one.
    Duplicates (after `check`) are an error."""
    __tracebackhide__ = True
    items = [v] if isinstance(v, str) else v
    if not isinstance(items, Sequence):
        raise XinkitError(f"{what}: want a list of names (or one, as a str), not {type(v).__name__}")
    out: list[str] = []
    for x in items:  # pyright: ignore[reportUnknownVariableType]
        if not isinstance(x, str):
            raise XinkitError(f"{what}: want names (str), not {type(x).__name__}")  # pyright: ignore[reportUnknownArgumentType]
        out.append(check(x, what))
    if dups := sorted({n for n in out if out.count(n) > 1}):
        raise XinkitError(f"{what}: listed twice: {', '.join(dups)}")
    return out


def nix_attrs(v: object, what: str) -> dict[str, xin.NixValue]:
    """Derivation attributes: Nix attribute names to values (data, or Nix code as t-strings)."""
    __tracebackhide__ = True
    if not isinstance(v, Mapping):
        raise XinkitError(f"{what}: want a dict of Nix attribute names to values, not {type(v).__name__}")
    for k in v:  # pyright: ignore[reportUnknownVariableType]
        if not isinstance(k, str) or not _NIX_ATTR.fullmatch(k):
            raise XinkitError(f"{what}: {k!r} is not a Nix attribute name")
    return dict(v)  # pyright: ignore[reportUnknownArgumentType]  # a copy: the caller's dict stays theirs


def record(v: object, what: str, fields: Mapping[str, Callable[[Any, str], object]]) -> dict[str, Any]:
    """A dict of the user's, checked: only `fields`' keys, each value through its checker
    (which may normalize it). A new dict: the caller's stays theirs."""
    __tracebackhide__ = True
    if not isinstance(v, Mapping):
        raise XinkitError(f"{what}: want a dict with {', '.join(fields)}, not {type(v).__name__}")
    if bad := [k for k in v if k not in fields]:  # pyright: ignore[reportUnknownVariableType]
        raise XinkitError(f"{what}: unknown {', '.join(map(repr, bad))}; it takes {', '.join(fields)}")  # pyright: ignore[reportUnknownArgumentType]
    return {k: fields[k](x, f"{what}[{k!r}]") for k, x in v.items()}  # pyright: ignore[reportUnknownVariableType]
