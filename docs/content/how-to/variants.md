---
title: Make a variant of an environment
weight: 12
---

# Make a variant of an environment

An environment remembers its date, its packages and the builder that made it
(`env.date`, `env.packages`, `env.maker`). `adjust` makes another one from them, with packages
added or removed. Give the new one its own name:

```python
    plots = await py_env.adjust(add=["plotnine"], remove=["scipy"], name="py/plots")
    lean = await r_env.adjust(remove=["DESeq2"], name="R/lean")
```

- A package added that is there already is replaced: `add=["scipy>=1.15"]` changes its
  requirement.
- `remove` takes names, and each must be there.
- The original is unchanged, and so is everything built with it.

Both still use the same builder, with its overrides. For a Python environment, `newer` (see
[Another version of a package](../other-versions/)) is kept too, without the packages removed.

## With another builder

`adjust` keeps the builder. To make the same packages with another one, use the builder's
`env` directly:

```python
    no_checks = await py_env.maker.override({"pandas": {"attrs": {"doCheck": False}}}).env(
        py_env.date, list(py_env.packages), name="py/no-checks"
    )
```

## A whole repository

An R environment made with `"cran"` or `"bioc_software"` has nothing to add or remove:
`adjust` refuses it.
