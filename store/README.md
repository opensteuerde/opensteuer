# App Store

Everything App Store Connect asks for, except for what only the owner knows. App and build: `docs/app/e6-native-app.md`.

| | |
|---|---|
| `ios/de-DE`, `macos/de-DE` | texts, one file per field, in the layout of `fastlane deliver` |
| `review-notes.txt` | notes for App Review, with a way through an invented case |
| `make_case.py` | the invented person, as data of the app and as a backup to attach for App Review |
| `shots.sh`, `frame.mjs`, `headlines.json` | pictures |
| `check.py` | lengths of the texts, sizes of the pictures |

## Fields

- Primary language German, category Finance (`FINANCE`), no second one. Free, no purchases inside the app. Where it is
  offered is up to the owner; it only covers income tax in Germany.
- Version 1.0.0, copyright: year and name of the owner.
- Encryption: none that needs papers (`ITSAppUsesNonExemptEncryption` is false).
- Content rights: no content of others that needs a licence.

## Privacy

Answer **Data Not Collected**. Why it is true:

- There is no server of ours, no analytics, no crash reports, no package of others with a network of its own.
  `connect-src 'self'` keeps the page on the device, and `PageTests` checks that in the real web view.
- Calendar, photos, speech and answers are processed on the device only.
- A language model or speech service of a provider: the person brings their own account, chooses the provider and agrees
  before the first message. The text goes straight to that provider. We get nothing of it and have no contract with them.
  Apple's page does not mention this case. Its definition asks whether we or our partners can access the data. Whoever
  ships a key or a service of ours in the app has to answer anew ("User Content", "Other Financial Info").

The privacy notice at https://opensteuer.de/datenschutz/ has to describe the app as well, the provider included.

## Age rating

"None" or "No" everywhere. No unrestricted web access: links open in the browser of the system. Batzi is not "Messaging and
Chat", which means other people. Expected: 4+.

## Accessibility Nutrition Labels

Voluntary for now. Claim only what was tried on a device with all common tasks.

| Feature | |
|---|---|
| Dark Interface | yes, follows the system |
| Differentiate Without Color Alone | yes, the area always has its name, a choice has a tick |
| Sufficient Contrast | yes, axe checks it in light and dark |
| Reduced Motion | yes |
| VoiceOver, Voice Control | labels and roles are checked by axe; go through a whole case on a device before claiming it |
| Larger Text | no: the page grows to 160 percent, Apple asks for 200 |
| Captions, Audio Descriptions | do not apply |

## Pictures

Six for each device, made with the real app. Run them again when the pages have changed:

```sh
scripts/native-build.sh page
uv run python store/make_case.py native/build/shots
uv run python scripts/sample-certificate.py native/build/shots/certificate.pdf
store/shots.sh iphone UDID        # on a Mac: iPhone 17 Pro Max, language German
store/shots.sh ipad UDID          # iPad Pro 13
store/shots.sh mac                # the screen of the Mac must be unlocked: the app keeps its files locked with it
node store/frame.mjs native/build/shots
uv run python store/check.py native/build/shots/store
```
