# Panduan mengubah angka dan isi aplikasi

Semua angka asumsi ada di **satu berkas**: `backend/data/config.json`. Buka dengan Notepad atau VS Code,
ubah angkanya, simpan, lalu **muat ulang halaman (F5)**. Tanpa Node.js, tanpa build, tanpa menjalankan ulang aplikasi.

Aturan menulis JSON: desimal pakai **titik** (`0.8`, bukan `0,8`), jangan hapus tanda koma, kutip, dan kurung.
Kalau salah ketik, aplikasi menampilkan pesan yang menyebut kunci atau baris yang salah. Kembalikan ke nilai semula dan coba lagi.

## "Dosen minta ubah ..." → edit di mana

| Permintaan | Berkas | Kunci / bagian |
| --- | --- | --- |
| Faktor kehilangan cahaya (LLF) | `backend/data/config.json` | `params` → `llf` |
| Koefisien pemanfaatan (CU) | `backend/data/config.json` | `params` → `cu` |
| Faktor pantulan, daya minimum redup, sudut sebar, faktor daya bawaan, jarak titik heatmap | `backend/data/config.json` | `params` → `reflection_k`, `dim_min_power_f`, `default_beam_deg`, `default_power_factor`, `grid_m` |
| Batas drop tegangan (%) | `backend/data/config.json` | `params` → `max_drop_percent` |
| Resistansi kabel (Ω/km) | `backend/data/config.json` | `cable` → `r_ohm_per_km` |
| Tambah/hapus ukuran kabel | `backend/data/config.json` | `cable` → `r_ohm_per_km`: satu baris `"penampang_mm2": resistansi`. Pilihan di layar ikut berubah, diameter dihitung otomatis |
| Reaktansi kabel (Ω/km) | `backend/data/config.json` | `cable` → `x_ohm_per_km` |
| Jam pakai per hari / hari per bulan awal | `backend/data/config.json` | `cost` → `hours_per_day`, `days_per_month` |
| Tarif listrik (Rp/kWh) | `backend/data/tariffs.json` | `tariffs` → `rp_per_kwh` |
| Target lux, batas daya per luas, CRI minimum ruangan | `backend/data/standards.json` | `rooms` → ruangan yang dimaksud → `lux_min`, `lpd_max_w_m2`, `cri_min` |
| Tambah lampu | `backend/data/lamps.csv` atau tombol **Impor katalog CSV** di layar | format ada di bawah tombol impor |

Catatan:

- Desain lama yang dibuka dari folder `designs` memakai angka `config.json` yang sekarang, bukan angka yang pernah tersimpan di berkasnya.
- Tes `pytest` (T1–T10) membandingkan dengan angka acuan PRD. Kalau `config.json` diubah, sebagian tes bisa gagal. Itu wajar; kembalikan nilai bawaan sebelum menjalankan tes.
- Nilai bawaan: LLF 0.8, CU 0.6, k 0.1, f 0.1, grid 0.25, sudut 120, faktor daya 0.9, batas drop 5, kabel 1.5/2.5/4/6/10 mm².

## Yang butuh build ulang antarmuka

Teks di layar (judul, label, penjelasan) ada di `frontend/src/` dan `frontend/index.html`. Mengubahnya butuh Node.js 20+.
Setelah mengedit, jalankan `python run.py`; antarmuka dibangun ulang otomatis bila sumbernya berubah.
Nama aplikasi juga muncul di `backend/app/main.py`, `backend/app/pdf.py`, `run.py`, dan `README.md`.
