# E6 Native app for iPhone, iPad and Mac

One Xcode project in `native/`: a thin window around the browser edition ([e5e](e5e-browser-edition.md)) that lies in the
bundle, a file for the data, and text recognition on the device. No packages from others, no server, no account.

## Build

```sh
scripts/native-build.sh page                 # any system: browser edition into native/Page
scripts/native-build.sh ios                  # Mac with Xcode and xcodegen
scripts/native-build.sh test-mac
scripts/native-build.sh test-ios UDID
scripts/native-build.sh ui-test UDID PHOTO   # first screen, photo of an invented certificate, result, app ended and reopened
```

`native/project.yml` is the project; the `.xcodeproj`, `Page`, `Generated` and `build` are not checked in. iOS 18 and
macOS 15 are the oldest systems. Builds are signed "to run locally" only. `scripts/native-icons.py` draws the icons.

## How it works

- **Page.** `PageFiles.swift` serves the bundle as `opensteuer://app/`. That address is a secure context: module scripts,
  workers, WebAssembly and `crypto.subtle` work, and the content security policies of the page and of `sender.html` hold
  (`PageTests` asks the real web view). There is no service worker. Links to other addresses open in the system browser.
- **Data.** `Vault.swift` keeps two records as files in Application Support: written next to the old one, flushed to the
  disk, then renamed. On iOS they are readable only while the device is unlocked. The page gets its answer after that, so
  "saved" means saved. A file that cannot be read is an error, never an empty device. The files are part of the backup of
  the device, and so is the key of a language model if somebody entered one.
- **Page's side.** `web/src/browser/native.ts` finds the app; without it nothing of the page changes. The worker with Python
  cannot reach the app, so the page passes its vault messages on (`vault-native.ts`). Words that differ from the browser
  stand in `texts-app.ts`.

## Bridge: adding a feature

The page asks with `native.call(name, request)` (pieces, may be cancelled) or `native.ask(name, request)` (one answer).
On the Swift side:

1. a file in `native/App/Features/` with a type that conforms to `Feature` (`name`, `largestRequest`, `handle`). It returns a
   stream; when the page cancels, `onTermination` is called. Refuse with `Refusal("code")`;
2. one entry in the list in `Shell.init`;
3. if the page has to know beforehand: a field in `Available.Answer` and in `Available` of `native.ts`. `model` and `speech`
   are examples.

"Frag Batzi" is such a feature: `DeviceModel.swift` registers the package `native/OnDeviceModel` under `device-model`
([e6b](e6b-on-device-model.md)), and the page connects it before the program starts.

`Bridge.swift` accepts only the main frame of our own page and only messages that look exactly as expected, eight at a time.

## Photos

The document camera (iPhone and iPad), the photo library or a file, also HEIC and scanned PDFs. `TextReader.swift` reads every
page twice: the picture as it is in six parts, and an evened, smaller copy in five strips. The two readings go as words
with positions to the same code that reads scans on a server (`POST /documents/wage-certificate/words`). Only what both
readings agree on is proposed, and the person confirms it. Two passes over the same picture are not enough: they repeat
their mistakes, and `RecognizeDocumentsRequest` finds the same words as `RecognizeTextRequest`.

Measured with `scripts/native-compare.py` on 40 invented certificates (374 amounts):

| picture     | right | refused | wrong |
| ----------- | ----: | ------: | ----: |
| straight    |    47 |       0 |     0 |
| tilted      |    43 |       1 |     0 |
| shadow      |    45 |       0 |     0 |
| perspective |    47 |       2 |     0 |
| small       |    38 |       7 |     0 |
| phone       |    36 |      11 |     0 |
| blurred     |     0 |      47 |     0 |
| poor        |     4 |      46 |     0 |
| all         |   260 |     114 |     0 |

The parts were chosen with these same pictures, and they are computed, not photographed. Other cuts tried on the way did
agree on a wrong amount now and then, so zero here is no promise.

The comparison with tesseract on the server (`check FOLDER --server`) is still open: the machine was too busy for it to finish.

## Start

Measured before the faster start of the browser edition (picture of the memory) came in. Release build in the simulator on
a busy Mac: about 4 seconds from the tap to the first screen after installing, about
2.5 seconds later on. No real device was measured.

## Before a release

- A team and a signature of the owner; the project has none.
- Encryption: `ITSAppUsesNonExemptEncryption` is false, because the only encryption is that of the system (https, and
  AES-GCM with PBKDF2 in the web view for a backup with a password). Whoever adds a library of their own has to look again.
- `PrivacyInfo.xcprivacy` says that nothing is collected.
- Compare with real photos of printed, invented certificates, and with the server edition.
- Talk with Batzi in German on a device ([e5h](e5h-voice.md)); no simulator can recognise speech.
- Try the document camera and the share sheet on a device; the simulator has no camera.

## Not there yet

Scanned bank certificates (only PDFs with text), and a check that every provider of
language models answers requests from the address `opensteuer://app`.
