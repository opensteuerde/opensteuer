#!/usr/bin/env bash
# The native app (docs/app/e6-native-app.md). Signed for simulators and this Mac only, except for a release; nothing is uploaded.
#
#   scripts/native-build.sh page              builds the browser edition and puts it into native/Page (any system)
#   scripts/native-build.sh project           writes native/opensteuer.xcodeproj (needs xcodegen)
#   scripts/native-build.sh mac|ios|tool      builds; the results lie in native/build/Build/Products
#   scripts/native-build.sh test-mac          unit tests on this Mac
#   scripts/native-build.sh test-ios UDID     unit tests in a simulator
#   scripts/native-build.sh ui-test UDID PHOTO  from the first screen to the values of a photo, in a simulator
#   scripts/native-build.sh system-test UDID  turning, shortcuts, sheets, actions on the icon; the app needs a case (ui-test); ONLY names one test
#   scripts/native-build.sh archive ios|mac   a release, signed by TEAM; lies in native/build/opensteuer-ios.xcarchive
#   scripts/native-build.sh export ios|mac    the file for App Store Connect out of it, in native/build/export-ios
#
# For a release, from the environment and never from the repository:
#   DESTINATION   `upload` sends the export to App Store Connect instead of leaving a file
#   TEAM          the ten characters of the team; `none` makes an archive without a certificate: to see whether it builds,
#                 or where the keychain is locked (over SSH). The export then signs with the certificate Apple keeps for TEAM
#   BUILD_NUMBER  higher than that of the last upload, 1 if unset; the version stands in native/project.yml
#   ASC_KEY_PATH, ASC_KEY_ID, ASC_ISSUER_ID  a key of App Store Connect; without it the account in Xcode is used
#
# CONFIGURATION=Release for the variant without the web inspector. JOBS limits how much of the machine it takes.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

page() {
  pnpm --dir web build:browser
  # The app serves its files itself: no service worker, no manifest for a home screen. It reads photos itself, too.
  rsync -a --delete --exclude sw.js --exclude manifest.webmanifest --exclude 'reading-*' web/dist-browser/ native/Page/
}

project() {
  (cd native && xcodegen generate --quiet)
}

build() {
  local action="$1" scheme="$2" destination="$3"
  shift 3
  project
  nice -n 10 xcodebuild "$action" -project native/opensteuer.xcodeproj -scheme "$scheme" -destination "$destination" \
    -configuration "${CONFIGURATION:-Debug}" -derivedDataPath native/build -jobs "${JOBS:-4}" -quiet "$@"
}

# The key that lets Xcode fetch certificates and profiles by itself.
credentials() {
  if [ -n "${ASC_KEY_PATH:-}" ]; then
    printf '%s\n' -authenticationKeyPath "$ASC_KEY_PATH" -authenticationKeyID "${ASC_KEY_ID:?}" -authenticationKeyIssuerID "${ASC_ISSUER_ID:?}"
  fi
}

platform() {
  case "${1:-}" in
    ios) echo 'generic/platform=iOS' ;;
    mac) echo 'generic/platform=macOS' ;;
    *) echo "ios or mac?" >&2; exit 2 ;;
  esac
}

# Runs before the lines below need it, because a failure inside of <( ) would go unseen.
release_needs() {
  : "${TEAM:?the team that signs}"
  if [ -n "${ASC_KEY_PATH:-}" ]; then : "${ASC_KEY_ID:?}" "${ASC_ISSUER_ID:?}"; fi
}

archive() {
  local destination signing=() line
  destination="$(platform "${1:-}")"
  release_needs
  if [ "$TEAM" = none ]; then
    # The Mac app keeps its ad hoc signature: the export takes the entitlements (sandbox) from it.
    if [ "$1" = ios ]; then signing=(CODE_SIGNING_ALLOWED=NO); fi
  else
    signing=(-allowProvisioningUpdates "DEVELOPMENT_TEAM=$TEAM" CODE_SIGN_STYLE=Automatic "CODE_SIGN_IDENTITY=Apple Development")
    while IFS= read -r line; do signing+=("$line"); done < <(credentials)
  fi
  rm -rf "native/build/opensteuer-$1.xcarchive"
  CONFIGURATION=Release build archive "opensteuer-$1" "$destination" \
    -archivePath "native/build/opensteuer-$1.xcarchive" "CURRENT_PROJECT_VERSION=${BUILD_NUMBER:-1}" ${signing[@]+"${signing[@]}"}
}

export_release() {
  local options=native/build/export.plist more=() line
  platform "${1:-}" > /dev/null
  release_needs
  plutil -create xml1 "$options"
  plutil -insert method -string app-store-connect "$options"
  plutil -insert destination -string "${DESTINATION:-export}" "$options"
  plutil -insert signingStyle -string automatic "$options"
  plutil -insert teamID -string "$TEAM" "$options"
  plutil -insert manageAppVersionAndBuildNumber -bool NO "$options"
  while IFS= read -r line; do more+=("$line"); done < <(credentials)
  rm -rf "native/build/export-$1"
  xcodebuild -exportArchive -archivePath "native/build/opensteuer-$1.xcarchive" -exportPath "native/build/export-$1" \
    -exportOptionsPlist "$options" -allowProvisioningUpdates ${more[@]+"${more[@]}"}
}

case "${1:-}" in
  page) page ;;
  project) project ;;
  mac) build build opensteuer-mac 'platform=macOS' ;;
  ios) build build opensteuer-ios 'generic/platform=iOS Simulator' ;;
  tool) build build read-words 'platform=macOS' ;;
  test-mac) build test opensteuer-mac 'platform=macOS' ;;
  test-ios)
    xcrun simctl bootstatus "${2:?UDID of a simulator}" -b
    # A test puts invented events into the calendar of the simulator and reads them again.
    xcrun simctl privacy "$2" grant calendar de.opensteuer.app
    build test opensteuer-ios "id=$2"
    ;;
  ui-test)
    xcrun simctl bootstatus "${2:?UDID of a simulator}" -b
    xcrun simctl addmedia "${2:?UDID of a simulator}" "${3:?photo of an invented certificate}"
    # The test begins at the first screen: the app goes, with the case an earlier run left in this simulator.
    xcrun simctl uninstall "$2" de.opensteuer.app
    # The pictures of the screens: xcrun xcresulttool export attachments --path native/build/ui-test.xcresult
    rm -rf native/build/ui-test.xcresult
    build test opensteuer-ios-uitests "id=$2" -only-testing:opensteuer-ios-uitests/FirstCaseTests -resultBundlePath native/build/ui-test.xcresult
    ;;
  system-test)
    xcrun simctl bootstatus "${2:?UDID of a simulator}" -b
    rm -rf native/build/system-test.xcresult
    build test opensteuer-ios-uitests "id=$2" "-only-testing:opensteuer-ios-uitests/SystemTests${ONLY:+/$ONLY}" -resultBundlePath native/build/system-test.xcresult
    ;;
  archive) archive "${2:-}" ;;
  export) export_release "${2:-}" ;;
  *)
    sed -n '2,25p' "$0"
    exit 2
    ;;
esac
