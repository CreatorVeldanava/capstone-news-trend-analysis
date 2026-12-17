# NewsScope
## Sistem Deteksi Tren dan Analisis Evolusi Topik Berita

**Judul Capstone:**

Rancang Bangun Sistem Deteksi Tren dan Analisis Evolusi Topik Berita Berskala Besar Berbasis Big Data dan Natural Language Processing

## Deskripsi Proyek

NewsScope merupakan sistem untuk mengumpulkan, mengolah, mengelompokkan, dan menganalisis perkembangan topik serta peristiwa dari berita daring berbahasa Indonesia.

Sistem ini menggabungkan pipeline Data Engineering, pemodelan topik menggunakan BERTopic, Topic Tracking, Event Tracking, analisis tren, serta dashboard untuk menyajikan hasil pengolahan data.

Pengumpulan berita menggunakan RSS dari beberapa sumber berita. Data disimpan dalam database SQLite dan diproses melalui tahapan preprocessing serta analisis NLP.

## Tim dan Pembagian Peran

| Anggota | Peran |
|---|---|
| Ilham Manziz | Data Engineering dan Big Data |
| M. Fatih Hadziq | NLP dan Trend Analysis |
| Ariyandi Maulana Putra | Dashboard dan Integrasi |

## Sumber Data

Pipeline pengumpulan berita dikembangkan untuk menggunakan sumber RSS berikut:

- ANTARA
- detikNews
- CNN Indonesia
- Tempo Nasional
- CNA Indonesia

Artikel yang dikumpulkan memiliki informasi seperti judul, isi berita, tanggal publikasi, sumber, dan URL, bergantung pada kelengkapan data dari masing-masing RSS.

## Arsitektur dan Alur Sistem

Alur pengembangan sistem mencakup:

1. Mengambil berita dari sumber RSS.
2. Memvalidasi data artikel dan tanggal publikasi.
3. Menghindari duplikasi berdasarkan URL.
4. Menyimpan data ke database SQLite.
5. Melakukan preprocessing teks bahasa Indonesia.
6. Menghasilkan representasi dan pengelompokan topik menggunakan BERTopic.
7. Melakukan Topic Tracking untuk mengamati perkembangan topik.
8. Melakukan Event Tracking untuk mengelompokkan artikel yang berkaitan dengan peristiwa.
9. Mengintegrasikan hasil topik dan peristiwa.
10. Menghasilkan ringkasan analisis tren.
11. Menyajikan hasil melalui backend API dan dashboard NewsScope.

## Implementasi Data Engineering

Komponen Data Engineering mencakup:

- Pengambilan berita melalui RSS.
- Validasi sumber dan tanggal publikasi.
- Penanganan kegagalan koneksi dan percobaan ulang permintaan.
- Pencegahan artikel duplikat berdasarkan URL.
- Penyimpanan data menggunakan SQLite.
- Preprocessing teks menggunakan Sastrawi.
- Pencatatan aktivitas pengambilan data melalui log.
- Penjadwalan pengambilan berita menggunakan Windows Task Scheduler.

Preprocessing mencakup pembersihan HTML, normalisasi teks, tokenisasi, penghapusan stopword, dan stemming.

## Implementasi NLP dan Analisis Tren

Komponen NLP yang telah dikembangkan meliputi:

### BERTopic V2.1 Final

Model BERTopic final dilatih menggunakan snapshot data yang tersedia pada 8 Desember 2026.

Ringkasan hasil:
- 5.745 artikel pada database.
- 5.740 dokumen unik yang digunakan.
- 89 topik yang terbentuk.
- 3.896 artikel masuk ke topik.
- 1.849 artikel menjadi outlier.

Hasil tersebut merupakan hasil eksperimen pada snapshot data, bukan jumlah berita terkini.

### Topic Tracking V2.1

Topic Tracking digunakan untuk mengamati perkembangan jumlah artikel pada masing-masing topik berdasarkan tanggal.

Hasil yang tercatat:
- 3.896 artikel terklasifikasi.
- 89 topik.
- 48 tanggal pengamatan.
- 1.466 baris data harian.
- Periode data 23 Agustus sampai 7 Desember 2026.

### Event Tracking V8

Event Tracking dikembangkan untuk mengidentifikasi artikel yang berkaitan dengan keluarga peristiwa dan subperistiwa.

Ringkasan hasil:
- 1.398 artikel kandidat.
- 1.398 ID artikel unik.
- 500 artikel menjadi anggota keluarga peristiwa.
- 378 artikel terhubung dengan subperistiwa.
- 117 keluarga peristiwa.
- 121 subperistiwa.

### Integrasi Topic dan Event

Hasil Topic Tracking dan Event Tracking digabungkan dalam satu keluaran integrasi.

Ringkasan hasil:
- 5.745 baris artikel.
- 5.745 ID artikel unik.
- 3.896 artikel terklasifikasi topik.
- 1.849 artikel outlier.
- 500 anggota keluarga peristiwa.
- 378 artikel dengan subperistiwa.
- Tidak ditemukan ketidaksesuaian topic_id pada pemeriksaan integrasi yang tercatat.

### Trend Analysis V2

Trend Analysis V2 menghasilkan ringkasan tren topik berdasarkan data harian.

Ringkasan hasil:
- 89 topik.
- 107 hari kalender.
- 9.523 baris data harian.
- 3.896 artikel terklasifikasi.
- Periode data 23 Agustus sampai 7 Desember 2026.

## Dashboard NewsScope

Dashboard dikembangkan menggunakan frontend web dan backend FastAPI.

Fitur dan endpoint backend yang disediakan:

| Endpoint | Fungsi |
|---|---|
| `/api/health` | Pemeriksaan kesehatan backend |
| `/api/status` | Status ketersediaan data |
| `/api/summary` | Ringkasan data |
| `/api/topics` | Informasi topik |
| `/api/topic-evolution` | Perkembangan topik |
| `/api/events` | Informasi peristiwa |
| `/api/trends` | Data tren |
| `/api/news` | Daftar berita |

Dashboard memiliki tampilan navigasi untuk menyajikan ringkasan, topik, evolusi topik, peristiwa, tren, dan berita.

### Menjalankan Dashboard

Jalankan perintah berikut dari direktori utama proyek:

    & ".\.venv\Scripts\python.exe" -m uvicorn app.main:app --app-dir ".\dashboard-backend" --host 127.0.0.1 --port 8000

Kemudian buka browser:

    http://127.0.0.1:8000

Pastikan environment backend dan dependensinya sudah tersedia sebelum menjalankan perintah tersebut.


## Integrasi dan Status Data Terbaru (18 Desember 2026)

### Database dan Pengambilan Berita

Pemeriksaan integrasi pada 18 Desember 2026 mencatat:

- 8.959 artikel pada database utama.
- Tanggal publikasi terbaru yang tercatat: 18 Desember 2026.
- Proses RSS menambahkan 151 artikel baru.
- Sebanyak 169 artikel terdeteksi sebagai duplikat.
- Tidak ada kegagalan sumber pada proses tersebut.
- Preprocessing incremental memperbarui 151 artikel baru.
- Pemeriksaan setelah preprocessing menunjukkan tidak ada `cleaned_text` atau `processed_text` kosong.

Pipeline harian menggunakan `data-engineering/preprocess_news_incremental.py` setelah proses pengambilan berita. Script membuat backup database sebelum memperbarui teks artikel baru. Proses ini tidak menjalankan ulang preprocessing seluruh database.

### Prediksi Topik Artikel Baru

Classifier V2 temporal calibrated telah digunakan untuk inferensi artikel baru secara eksperimental.

Keluaran staging gabungan berisi 3.117 prediksi, terdiri dari 2.966 hasil inferensi sebelumnya dan 151 hasil inferensi incremental terbaru.

Prediksi tersebut dibaca backend melalui CSV dan ditampilkan sebagai informasi classifier yang terpisah dari penetapan topik historis BERTopic.

**Batasan penting:**
- Classifier berstatus eksperimental, bukan pengganti hasil BERTopic historis.
- Prediksi classifier tidak ditulis ke kolom `topic_id` database.
- Artikel yang belum memiliki analisis historis tetap ditandai belum dianalisis pada bagian topik historis.
- Prediksi yang memerlukan review tidak boleh diperlakukan sebagai hasil klasifikasi final.
- Hasil prediksi classifier tidak otomatis memperbarui Topic Tracking atau Trend Analysis historis.

Lokasi CSV default classifier:
`outputs/topic_classifier_v2_merged_staging_20261218_041447/new_article_predictions.csv`

Lokasi tersebut dapat dioverride melalui environment variable `NEWS_CLASSIFIER_PATH`.

### Status Integrasi Dashboard

Backend NewsScope telah diintegrasikan dengan database utama dan keluaran handoff NLP.

Pemeriksaan API pada integrasi 18 Desember 2026 mencatat:
- 8.959 artikel pada database.
- 5.745 artikel pada snapshot analisis historis.
- 3.117 baris prediksi classifier.
- 1.124 baris yang memerlukan review pada keluaran classifier.
- 89 topik historis.
- 117 keluarga peristiwa.
- 121 subperistiwa.
- Tanggal data terbaru 18 Desember 2026.
- Tanggal analisis historis terbaru 7 Desember 2026.

Backend menggunakan koneksi SQLite read-only untuk membaca database. Hasil classifier juga dibaca dari CSV, bukan digunakan untuk mengubah database.

Angka tersebut merupakan hasil pemeriksaan integrasi pada tanggal yang disebutkan, bukan jaminan bahwa data akan selalu sama setelah proses pengambilan berita berikutnya.

## Struktur Direktori

Struktur utama proyek:

    capstone-news-trend-analysis/
    ├── config/
    ├── data/
    ├── backups/
    ├── logs/
    ├── models/
    ├── outputs/
    ├── data-engineering/
    │   ├── fetch_news.py
    │   └── preprocess_news_incremental.py
    ├── nlp/
    ├── dashboard-backend/
    ├── dashboard-frontend/
    ├── docs/
    └── README.md

Isi folder dapat berkembang mengikuti hasil integrasi dan pengembangan.

## Status Pengembangan

Komponen Data Engineering, NLP, Trend Analysis, Event Tracking, dan Dashboard telah dikembangkan oleh anggota tim sesuai pembagian peran.

Dashboard telah melalui pemeriksaan sintaks Python dan JavaScript, pemeriksaan endpoint, navigasi frontend, serta kondisi ketika data belum tersedia.

Pemeriksaan tersebut tidak dengan sendirinya membuktikan bahwa seluruh pipeline telah berjalan secara otomatis dari pengambilan berita sampai pembaruan dashboard.

## Catatan dan Batasan

- Pengambilan berita menggunakan RSS secara berkala, bukan streaming instan.
- Keberhasilan mengambil berita baru belum otomatis berarti seluruh hasil NLP, Event Tracking, dan tren telah diperbarui.
- Pembaruan end-to-end dari pengambilan berita sampai dashboard masih perlu diuji dan dipastikan sebelum sistem dinyatakan realtime sepenuhnya.
- Hasil BERTopic, Topic Tracking, Event Tracking, dan Trend Analysis yang dicantumkan merupakan hasil dari snapshot data dan eksperimen yang telah tercatat.
- Jumlah outlier bukan berarti artikel tersebut tidak penting; artikel tersebut belum masuk ke salah satu topik hasil pemodelan.
- AI Summary atau RAG dapat dikembangkan sebagai fitur tambahan dan bukan komponen inti yang wajib untuk pipeline utama.

## Dokumentasi

Dokumentasi perkembangan dan hasil pengujian proyek tersedia pada:

- `docs/progress.md`

---

**NewsScope — Capstone Project**
