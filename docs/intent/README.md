# Contoh latih intent tambahan (perbaikan kelemahan 4)

Tes 50 percakapan (24-25 Desember 2026) menunjukkan classifier
intent salah membaca input pendek, kasual Medan, typo, dan
Bahasa Inggris, misalnya "warung di jl karya gimana bang?"
terbaca OUT_OF_SCOPE dan "bangun hotel" terbaca SMALL_TALK.
Data latih yang ada didominasi kalimat formal lengkap, jadi
bentuk-bentuk itu yang ditambahkan di sini. Service intent
(18101) tidak ada di repo ini, jadi perbaikan ini berupa data
yang siap diimpor, bukan perubahan kode state manager.

## Isi

- `contoh-tambahan-intent-2.csv` — 74 contoh tambahan
  (LAND_USE_CHECK 30, REQUIREMENTS_INFO 12, ZONE_INFO 8,
  ROAD_CLASS_CHECK 8, OUT_OF_SCOPE 8, SMALL_TALK 8), format
  sama dengan ekspor sebelumnya: `text;code`. Bentuknya:
  kasual Medan ("gimana bang", "boleh gak kak"), fragmen
  kegiatan ("bangun gudang"), typo ringan, dan pertanyaan
  perizinan Bahasa Inggris, plus contoh penyeimbang di label
  tetangga (zona/kelas jalan Inggris, sapaan kasual) supaya
  batas antarlabel ikut belajar.
- `holdout-intent-kelemahan-4.csv` — 5 kalimat persis dari
  laporan tes yang dulu gagal. JANGAN dimasukkan sebagai
  data latih/APPROVED; file ini hanya untuk menguji sesudah
  retrain. Melatih kalimat tes hanya membuktikan hafalan.

Catatan: fragmen lokasi polos seperti "jl. gatot subroto"
sengaja tidak dilatih ke label mana pun — tanpa kata kegiatan
atau pertanyaan, intent-nya memang ambigu. Giliran seperti
itu ditangani jalur klarifikasi/jawaban slot, bukan classifier.

## Cara memakai

1. Impor `contoh-tambahan-intent-2.csv` ke data latih dengan
   status APPROVED (cek tidak ada duplikat teks berlabel
   berbeda sebelum retrain).
2. Retrain model intent.
3. Restart service intent classification (18101).
4. Uji 5 kalimat holdout di percakapan baru; confidence yang
   identik sampai banyak desimal berarti model lama yang
   menjawab (impor/retrain/restart ada yang terlewat).
5. Uji juga kalimat formal lama supaya tidak ada regresi.
