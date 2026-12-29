# Security

opensteuer handles tax data, so please report problems privately first.

**How:** on GitHub, "Security", then "Report a vulnerability". Do not open a public issue. If that does not work for you, use the
address in the imprint of the project's website. Never send real tax data; invented data is enough to show a problem.

**What to expect:** this is a small project without a paid team. We answer as soon as we can, tell you what we make of it and name
you in the release notes if you like. There is no bounty.

**Supported:** only the latest version.

## What we care about most

- Tax data leaving the device without a yes, or reaching a language model unmasked
- Reading or changing somebody else's data, getting around the password
- Files that do harm when opened: PDF, photo, calendar, crypto export, saved case
- Rule packages accepted without a valid signature
- Content that runs as a script in the page

## Known limits

- The database is not encrypted. Whoever can read the files of your computer can read your case. Use disk encryption.
- `docker compose` opens the program on your own computer only. Without https in front, a password crosses the network in clear text.
- A server for several people needs a sign-in in front and `OPENSTEUER_ASSISTANT_USER_CONFIG=0`.
