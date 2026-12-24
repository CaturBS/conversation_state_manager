// Custom bootstrap: izinkan build WebAssembly (dart2wasm) di browser
// selain Chrome/Edge (Blink). Secara default Flutter 3.50 hanya
// mengaktifkan WASM di Blink; Firefox (Gecko) dan Safari (WebKit)
// jatuh ke build JavaScript (dart2js + CanvasKit).
//
// Syarat minimum: Firefox 147+ atau Safari 26.2+ (butuh WasmGC,
// JS String Builtins, dan exception handling baru). Browser yang
// lebih lama otomatis tetap memakai build JavaScript, jadi aman.
//
// File ini ditaruh di web/flutter_bootstrap.js. Saat
// `flutter build web --wasm`, token di bawah diganti oleh tool
// dengan loader dan konfigurasi build yang sebenarnya.
{{flutter_js}}
{{flutter_build_config}}
_flutter.loader.load({
  config: {
    wasmAllowList: { blink: true, webkit: true, gecko: true },
  },
});
