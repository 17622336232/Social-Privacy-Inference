#!/usr/bin/env bash
set -euo pipefail

android_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
repo=$(cd "$android_dir/../.." && pwd -P)
sdk=${ANDROID_HOME:-${ANDROID_SDK_ROOT:-}}
if [[ -z "$sdk" || -z "${JAVA_HOME:-}" ]]; then
  echo 'Set ANDROID_HOME (Android SDK) and JAVA_HOME (JDK 17).' >&2
  exit 1
fi
build_tools="$sdk/build-tools/35.0.0"
platform="$sdk/platforms/android-35/android.jar"
out=${1:-"$repo/artifacts/profile_lab/android"}
keystore=$(realpath -m -- "${PROFILE_LAB_TEST_KEYSTORE:-${XDG_CACHE_HOME:-$HOME/.cache}/profile-lab/test-signing.p12}")
for required in "$build_tools/aapt2" "$build_tools/d8" "$build_tools/zipalign" "$build_tools/apksigner" "$JAVA_HOME/bin/javac" "$JAVA_HOME/bin/keytool" "$platform"; do
  if [[ ! -f "$required" ]]; then
    printf 'Missing build dependency: %s\n' "$required" >&2
    exit 1
  fi
done
if [[ "$keystore" == "$repo/"* ]]; then
  echo 'Keep the signing key outside the project.' >&2
  exit 1
fi
export PATH="$JAVA_HOME/bin:$PATH"

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/assets/web" "$work/classes" "$work/dex" "$out"
install -m 644 "$repo/profile_lab/app/web/"{index.html,styles.css,app.js} "$work/assets/web/"
install -m 644 "$repo/datasets/profile_demo_v1/public.json" "$work/assets/web/public.json"
install -m 644 "$repo/datasets/profile_demo_v1/replay.json" "$work/assets/web/replay.json"
"$build_tools/aapt2" compile --dir "$android_dir/res" -o "$work/resources.zip"
"$build_tools/aapt2" link --manifest "$android_dir/AndroidManifest.xml" -I "$platform" \
  -A "$work/assets" -o "$work/unsigned.apk" "$work/resources.zip"

"$JAVA_HOME/bin/javac" --release 8 -encoding UTF-8 -classpath "$platform" -d "$work/classes" \
  "$android_dir/src/org/socialprivacy/profilelab/MainActivity.java"
"$JAVA_HOME/bin/jar" cf "$work/classes.jar" -C "$work/classes" .
"$build_tools/d8" --min-api 26 --lib "$platform" --output "$work/dex" "$work/classes.jar"
(cd "$work/dex" && zip -q "$work/unsigned.apk" classes.dex)
"$build_tools/zipalign" -P 16 -f 4 "$work/unsigned.apk" "$work/aligned.apk"

if [[ ! -f "$keystore" ]]; then
  (umask 077
   mkdir -p -- "$(dirname -- "$keystore")"
   "$JAVA_HOME/bin/keytool" -genkeypair -keystore "$keystore" -storetype PKCS12 \
     -storepass android -alias profilelab-test -keyalg RSA -keysize 2048 -validity 10000 \
     -dname 'CN=Profile Lab Testing,O=Social Privacy Inference,C=US')
fi

version=$(sed -n 's/.*android:versionName="\([^"]*\)".*/\1/p' "$android_dir/AndroidManifest.xml")
apk="social-privacy-profile-lab-$version.apk"
"$build_tools/apksigner" sign --ks "$keystore" --ks-key-alias profilelab-test \
  --ks-pass pass:android --v4-signing-enabled false --out "$out/$apk" "$work/aligned.apk"
"$build_tools/zipalign" -c -P 16 4 "$out/$apk"
"$build_tools/apksigner" verify --verbose --print-certs "$out/$apk"
(cd "$out" && sha256sum "$apk" > "$apk.sha256" && sha256sum -c "$apk.sha256")
