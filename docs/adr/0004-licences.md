# ADR-0004: Licence of each part

Accepted, December 2026.

| Part | Licence |
|---|---|
| App, kernel, user interface | AGPL-3.0-or-later with an additional permission for ERiC (`ERIC-AUSNAHME.md`) |
| Rule files `regeln/**` | CC0-1.0: figures from laws |
| Tips `tipps/**` | CC-BY-SA-4.0 |
| Contributions | CLA for code (a simple right of use, no transfer), DCO for rules and tips |

## Why

- People must be able to check how their tax is calculated, so the source is open.
- Whoever runs a changed version for others has to publish the changes. That is what the AGPL adds to the GPL.
- ERiC, the library of the tax administration, is proprietary. Linking it needs an explicit additional permission
  (section 7 of the AGPL). ERiC itself is not part of this repository.
- The CLA lets QAD Soft give the same code a second licence. That is needed for the App Store, whose terms do not fit
  the AGPL, and for other products of QAD Soft.

The licence of each file is stated in `REUSE.toml` and checked by `reuse lint`. A register of the field numbers from the
yearly documentation of ERiC is not published as long as the tax administration has not said that it may be.
