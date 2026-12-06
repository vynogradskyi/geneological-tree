#!/bin/sh
# Rebuilds web/vendor/firebase-auth.js, the copy of the Firebase Web SDK the site loads only after the user chooses
# to sign in (STORY-027, decision Q9). Needs the npm packages of ../platform (firebase 12.19.0, esbuild); the site
# itself needs no npm. The result is committed; its SHA-256 is recorded in web/vendor/firebase-README.md (not in the
# Hosting manifest, which lists data files only). A test compares the two files, which proves they agree with each
# other, not that the copy is the genuine SDK: that is what the review of every SDK update is for.
#   sh scripts/build_vendor_firebase.sh           rebuild the copy and its README
#   sh scripts/build_vendor_firebase.sh --check   rebuild into a temporary file and fail if it differs from the committed copy
set -eu
cd "$(dirname "$0")/.."
PLATFORM="${PLATFORM_DIR:-../platform}"
VERSION=$(sed -n 's/.*"version": "\(.*\)".*/\1/p' "$PLATFORM/node_modules/firebase/package.json" | head -1)
[ "$VERSION" = "12.19.0" ] || { echo "Oczekiwano firebase 12.19.0, jest: $VERSION" >&2; exit 1; }
ESBUILD="$PLATFORM/node_modules/.bin/esbuild"
ESBUILD_VERSION=$("$ESBUILD" --version)
build() {
  NODE_PATH="$PLATFORM/node_modules" "$ESBUILD" scripts/vendor/firebase-auth-entry.js \
    --bundle --minify --format=iife --target=es2020 --legal-comments=none --outfile="$1" --log-level=warning
}
if [ "${1:-}" = "--check" ]; then
  TEMP=$(mktemp)
  trap 'rm -f "$TEMP"' EXIT
  build "$TEMP"
  cmp -s "$TEMP" web/vendor/firebase-auth.js || { echo "web/vendor/firebase-auth.js nie jest odtwarzalny z firebase $VERSION (esbuild $ESBUILD_VERSION)" >&2; exit 1; }
  grep -q "SHA-256: $(shasum -a 256 web/vendor/firebase-auth.js | cut -d' ' -f1)" web/vendor/firebase-README.md || { echo "SHA-256 w firebase-README.md nie zgadza się z plikiem" >&2; exit 1; }
  echo "firebase-auth.js: odtwarzalny (firebase $VERSION, esbuild $ESBUILD_VERSION), SHA-256 zgodny z README"
  exit 0
fi
build web/vendor/firebase-auth.js
SHA=$(shasum -a 256 web/vendor/firebase-auth.js | cut -d' ' -f1)
cat > web/vendor/firebase-README.md <<EOF
# Firebase Web SDK (kopia dla logowania rodziny, STORY-027)

- Pakiet: firebase $VERSION (moduły app i auth), licencja Apache-2.0 (https://github.com/firebase/firebase-js-sdk); zbudowano esbuild $ESBUILD_VERSION.
- Plik: web/vendor/firebase-auth.js (IIFE; eksponuje tylko window.GenealogyFirebase). Sam plik nie ma zewnętrznych adresów do pobrania kodu, ale SDK przy logowaniu i przy odtwarzaniu sesji dociąga skrypty i ramki z domen Google (apis.google.com, ReCAPTCHA, adres autoryzacji projektu) oraz łączy się z usługami Firebase Auth.
- SHA-256: $SHA
- Budowa i sprawdzenie odtwarzalności: sh scripts/build_vendor_firebase.sh [--check] (wejście: scripts/vendor/firebase-auth-entry.js). SHA-256 jest zapisany tutaj, nie w manifeście Hostingu; test sprawdza zgodność pliku z tym wpisem, a rzetelność kopii sprawdza przegląd przy każdej aktualizacji SDK.
- Gość nie pobiera tego pliku: strona ładuje go dopiero po kliknięciu „Zaloguj się” lub gdy w tej przeglądarce ktoś był zalogowany.
EOF
echo "firebase-auth.js $VERSION esbuild $ESBUILD_VERSION sha256 $SHA"
