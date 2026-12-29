#!/usr/bin/env bash
# The native app (docs/app/e6-native-app.md). Signed for simulators and this Mac only, nothing is uploaded.
#
#   scripts/native-build.sh page              builds the browser edition and puts it into native/Page (any system)
#   scripts/native-build.sh project           writes native/opensteuer.xcodeproj (needs xcodegen)
#   scripts/native-build.sh mac|ios|tool      builds; the results lie in native/build/Build/Products
#   scripts/native-build.sh test-mac          unit tests on this Mac
#   scripts/native-build.sh test-ios UDID     unit tests in a simulator
#   scripts/native-build.sh ui-test UDID PHOTO  from the first screen to the values of a photo, in a simulator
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
    build test opensteuer-ios-uitests "id=$2" -resultBundlePath native/build/ui-test.xcresult
    ;;
  *)
    sed -n '2,13p' "$0"
    exit 2
    ;;
esac
