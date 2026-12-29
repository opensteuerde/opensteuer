# Public site and hosted instance

Two parts, kept apart on purpose:

| | Address | Content |
|---|---|---|
| Site | `opensteuer.de` | Landing page with "Bald online", imprint, privacy notice. Static HTML, no API, no form, no cookies, no analytics. |
| App | `app.opensteuer.de` | The normal container image. Every request passes a sign-in (Keycloak) first; accounts are created by the operator, there is no registration. |

## Building the site

```
OPENSTEUER_OPERATOR=/path/to/operator.json pnpm --dir web build:site   # web/dist-site
```

The operator file (example: `web/site/operator.example.json`) fills the imprint and the privacy notice. It stays outside
the repository, so that a fork never publishes under somebody else's name; the build stops without it.

The pages are written as HTML at build time (`web/src/site/pages.tsx`). Only the start page also loads a script.
`LandingPage` with `soon` leaves out every way into the app and the installation steps.

## What the privacy notice relies on

The notice in `web/src/site/legal.tsx` describes this and has to change with it:

- no cookies, no storage in the browser, no analytics, no request to other hosts
- access logs of the reverse proxy: rotated weekly, gone after five weeks; error logs after eleven weeks
- CrowdSec on the reverse proxy reports detected attacks to CrowdSec SAS
