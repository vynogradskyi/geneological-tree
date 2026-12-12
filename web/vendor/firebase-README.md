# Firebase Web SDK (kopia dla logowania rodziny, STORY-027)

- Pakiet: firebase 12.19.0 (moduły app i auth), licencja Apache-2.0 (https://github.com/firebase/firebase-js-sdk); zbudowano esbuild 0.28.2.
- Plik: web/vendor/firebase-auth.js (IIFE; eksponuje tylko window.GenealogyFirebase). Sam plik nie ma zewnętrznych adresów do pobrania kodu, ale SDK przy logowaniu i przy odtwarzaniu sesji dociąga skrypty i ramki z domen Google (apis.google.com, ReCAPTCHA, adres autoryzacji projektu) oraz łączy się z usługami Firebase Auth.
- SHA-256: 372ebf5cd09a852e9c1b6d9c8d98606787f18730c17ec98ca42f61a7de41c817
- Budowa i sprawdzenie odtwarzalności: sh scripts/build_vendor_firebase.sh [--check] (wejście: scripts/vendor/firebase-auth-entry.js). SHA-256 jest zapisany tutaj, nie w manifeście Hostingu; test sprawdza zgodność pliku z tym wpisem, a rzetelność kopii sprawdza przegląd przy każdej aktualizacji SDK.
- Gość nie pobiera tego pliku: strona ładuje go dopiero po kliknięciu „Zaloguj się” lub gdy w tej przeglądarce ktoś był zalogowany.
