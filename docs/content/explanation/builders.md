---
title: Builders are values
weight: 30
---

# Builders are values

`UV2Nix` and `NixR` are *builders*: they say how environments are made. A builder is never
changed. `override`, `with_` and `lock_env` return a new one, and the old one stays as it was.

That makes the fixes your packages need a value you can pass around. A library defines a
builder with them; each project that uses it refines it, and no project's change reaches
another. Two environments made with the same builder are made the same way.

## Everything about a package in one place

A package that needs help gets one override: its source, its patch, its build systems, its
derivation attributes. Reading a builder tells you everything that is done to a package, and
`override("name")` returns it, to change one part.

Overrides are checked and copied when the builder is made: a dict you change afterwards
doesn't change the builder.

## Environments remember their builder

An environment is a xin node that also keeps its date, its packages and its builder
(`env.date`, `env.packages`, `env.maker`). That's what `adjust` uses: a variant is the same
builder and date, other packages. It is read-only, like the builder: changing its packages
would describe an environment that was never built.
