# ADR-0001: The calculation is a library of its own

Accepted, December 2026.

## Context

Everything in the program depends on figures being right: the refund, the effect of a tip, the comparison with the tax
notice. German income tax needs more than one formula per year. There are several people and sources of income in one case,
side calculations that are compared with each other (child allowance or child benefit, progression, one-fifth rule), and
amounts carried over between years.

## Decision

1. **`pakete/steuerkern` calculates and does nothing else.** No network, no database, no user interface; the only input
   from outside are the rule files. Dependencies: `pydantic`, `pyyaml`, `jsonschema`.
2. **Money is `Decimal`.** No `float`, no `round()`. Rounding is stated at the node together with the section of the law
   that asks for it.
3. **A graph of small functions.** Each node (`@node`) belongs to one entity (assessment, person, child, source of
   income), names its section of the law and reads its inputs only through the context `Calc`. The graph records what was
   read, so every value can show its derivation.
4. **Variants of a calculation are contexts**, for example the tax with and without child allowances. A comparison is a
   node of its own whose derivation contains both sides.
5. **Figures from the law live in `regeln/<year>/*.yaml`** with source and review state. A year without a folder is
   not calculated. The year before never stands in silently.
6. **A result is complete, a marked placeholder or incomplete.** A missing answer is never a silent zero. Cases the
   kernel cannot calculate raise `NotSupported` with a reason.
7. **Form lines are separate from the calculation.** The mapping to forms and lines is in the catalogue of the app.

## Consequences

- The kernel can be used without the app.
- Every new tax year needs its rule files, checked against the official text.
- Tests use the recorded answers of the BMF calculator for the tariff, invented cases for each node and official examples.
