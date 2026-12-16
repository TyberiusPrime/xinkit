"""What `UV2Nix.env` and `NixR.env` return: the environment's node, which also knows how it was
made, so a variant is one call away:

    env = await py.env("2025-10-30", ["pandas", "scipy>=1.14"])
    plots = await env.adjust(add=["plotnine"], remove=["scipy"], name="py/plots")

It is a `xin.Node` (an input, `{env}` in a script, `env.builder("bin/python3")`, …) with the
date, the packages and the builder as read-only attributes. Another builder for the same
packages: `await env.maker.override({…}).env(env.date, list(env.packages), name=…)`.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Self

import xin

from . import _checks


class Env(xin.Node):
    """An environment's node, with what made it. Subclasses say how a package is named
    (`_key`), check what is added (`_check`), and remake one (`_remake`)."""

    __slots__ = ("date", "packages")
    date: str
    """The date the packages are as of."""
    packages: tuple[str, ...] | str
    """What `env` was given, checked: package names (Python: requirements, `scipy>=1.14`), or
    the name of a whole repository (`"cran"`)."""

    def __init__(self, id: str, date: str, packages: tuple[str, ...] | str) -> None:
        object.__setattr__(self, "id", id)  # (Node.__init__ would assign it: read-only here)
        object.__setattr__(self, "date", date)
        object.__setattr__(self, "packages", packages)

    def __setattr__(self, name: str, value: object) -> None:
        # Its recipe is fixed: changed attributes would describe an environment never built.
        raise AttributeError(f"{self!r} is read-only: adjust(…) makes another environment")

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.id!r})"

    def _key(self, package: str) -> str:
        """The package's name, as two spellings of it compare (Python: `Foo_Bar` is `foo-bar`)."""
        return package

    def _check(self, packages: object, what: str) -> list[str]:
        raise NotImplementedError

    async def _remake(self, packages: list[str], removed: set[str], name: str) -> Self:
        raise NotImplementedError

    async def adjust(self, *, add: str | Sequence[str] = (), remove: str | Sequence[str] = (), name: str) -> Self:
        """Another environment of the same date and builder: these packages added (one already
        there is replaced: `add=["scipy>=1.15"]` changes its requirement) and these removed (by
        name; each must be there). `name`: its job name, as in `env` (required: the default
        would be this one's)."""
        __tracebackhide__ = True
        if isinstance(self.packages, str):
            raise _checks.XinkitError(f"adjust: {self.id} is all of {self.packages}: there is nothing to add or remove")
        if not isinstance(name, str) or not name:  # pyright: ignore[reportUnnecessaryIsInstance]
            raise _checks.XinkitError(f"adjust: name is the new environment's job name, not {name!r}")
        added = self._check(add, "adjust: add")
        removed = {self._key(p) for p in _checks.names(remove, "adjust: remove", lambda s, _: s)}
        have = {self._key(p) for p in self.packages}
        if both := sorted(removed & {self._key(p) for p in added}):
            raise _checks.XinkitError(f"adjust: {', '.join(both)} both added and removed")
        if missing := sorted(removed - have):
            raise _checks.XinkitError(
                f"adjust: remove {', '.join(missing)}: not in {self.id}, which has {', '.join(self.packages) or 'none'}"
            )
        replaced = {self._key(p) for p in added} | removed
        kept = [p for p in self.packages if self._key(p) not in replaced]
        if not kept and not added:
            raise _checks.XinkitError(f"adjust: that removes every package of {self.id}")
        return await self._remake(kept + added, removed, name)
