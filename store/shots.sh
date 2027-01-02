#!/usr/bin/env bash
# Pictures of the real app for the App Store, with the invented person of store/make_case.py. On a Mac with Xcode:
#
#   scripts/native-build.sh page                       (any system) the page that is shown
#   uv run python store/make_case.py native/build/shots  (any system) the person
#   uv run python scripts/sample-certificate.py native/build/shots/certificate.pdf
#   store/shots.sh iphone|ipad UDID                    an iPhone with 6.9 inches, an iPad with 13
#   store/shots.sh mac                                 opens the app in a window for about a minute
#
# They land in native/build/shots/raw/<device>. `store/frame.mjs` puts them on their ground with a headline.
# The app on the Mac runs under a name of its own, so the data of the person at this Mac stay out of it.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

from=native/build/shots
device="${1:-}"
raw="$from/raw/$device"
app=de.opensteuer.app

run() {
  (cd native && xcodegen generate --quiet)
  nice -n 10 xcodebuild test -project native/opensteuer.xcodeproj -scheme "$1" -destination "$2" -configuration Release \
    -derivedDataPath native/build -jobs "${JOBS:-4}" -quiet ENABLE_TESTABILITY=YES "${@:3}"
}

fill() {
  mkdir -p "$1/Library/Application Support/vault"
  cp "$from/state" "$from/backup" "$1/Library/Application Support/vault/"
}

case "$device" in
  iphone | ipad)
    udid="${2:?UDID of a simulator}"
    xcrun simctl bootstatus "$udid" -b > /dev/null
    xcrun simctl status_bar "$udid" override --time 09:41 --batteryState discharging --batteryLevel 100 --wifiBars 3 --cellularBars 4 --operatorName ''
    xcrun simctl ui "$udid" appearance light
    (cd native && xcodegen generate --quiet)
    nice -n 10 xcodebuild build -project native/opensteuer.xcodeproj -scheme opensteuer-ios -destination "id=$udid" -configuration Release \
      -derivedDataPath native/build -jobs "${JOBS:-4}" -quiet ENABLE_TESTABILITY=YES
    xcrun simctl uninstall "$udid" "$app"
    xcrun simctl install "$udid" native/build/Build/Products/Release-iphonesimulator/opensteuer.app
    fill "$(xcrun simctl get_app_container "$udid" "$app" data)"
    rm -rf "$raw" && mkdir -p "$raw"
    run opensteuer-ios-shots "id=$udid" -parallel-testing-enabled NO &
    running=$!
    while kill -0 "$running" 2> /dev/null; do
      folder="$(xcrun simctl get_app_container "$udid" "$app" data 2> /dev/null || true)/tmp/shots"
      for wanted in "$folder"/*.wanted; do
        [ -e "$wanted" ] || continue
        xcrun simctl io "$udid" screenshot --mask ignored "$raw/$(basename "$wanted" .wanted).png" 2> /dev/null
        rm "$wanted"
      done
      sleep 0.5
    done
    wait "$running"
    ;;
  mac)
    container="$HOME/Library/Containers/$app.shots/Data"
    # The sandbox makes the container when the app starts for the first time.
    (cd native && xcodegen generate --quiet)
    fill "$container"
    rm -rf "$raw" && mkdir -p "$raw"
    run opensteuer-mac-shots 'platform=macOS' SHOTS=.shots ENABLE_HARDENED_RUNTIME=NO
    cp "$container/tmp/shots/"*.png "$raw/"
    ;;
  *)
    sed -n '2,13p' "$0"
    exit 2
    ;;
esac
ls "$raw"
