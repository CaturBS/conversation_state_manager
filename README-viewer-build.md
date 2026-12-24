# Membangun Flutter Viewer

Hasil build viewer tidak disimpan di repo
(`src/conversation_state_manager/static/viewer/` ada di
`.gitignore`). Bangun dan salin manual:

```bash
cd state-machine-viewer/viewer
flutter build web --wasm --base-href /viewer/
```

Lalu salin isi `build/web/` ke
`src/conversation_state_manager/static/viewer/`:

```bash
mkdir -p ../../src/conversation_state_manager/static/viewer
cp -r build/web/* ../../src/conversation_state_manager/static/viewer/
```

Catatan:

- Viewer memakai `package:material_ui/material_ui.dart`,
  bukan `package:flutter/material.dart`.
- WASM di Firefox butuh Firefox 147+; browser lebih lama
  otomatis jatuh ke build JS.
- Untuk debug Flutter terpisah, arahkan ke state manager:

```bash
flutter run -d chrome \
  --dart-define=API_BASE_URL=http://localhost:8000
```
