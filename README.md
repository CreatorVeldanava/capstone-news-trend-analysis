# Rancang Bangun Sistem Deteksi Tren dan Analisis Evolusi Topik Berita Berskala Besar Berbasis Big Data dan Natural Language Processing

**Status Proyek:** Implementasi Data Engineering dan NLP telah dikembangkan. Tahap berikutnya adalah dashboard web dan integrasi antarkomponen.

## Deskripsi Proyek

Proyek Capstone Teknik Informatika ini bertujuan membangun sistem untuk mendeteksi tren dan menganalisis evolusi topik berita berbahasa Indonesia menggunakan pendekatan Big Data dan Natural Language Processing (NLP).

Sistem mengumpulkan berita dari berbagai sumber RSS, menyimpan data artikel, melakukan preprocessing teks, mengelompokkan berita berdasarkan kesamaan topik, serta menganalisis perkembangan topik dan peristiwa dari waktu ke waktu. Hasil analisis direncanakan disajikan melalui dashboard web.

## Tujuan

- Mengumpulkan berita berbahasa Indonesia dari berbagai sumber.
- Menyimpan data berita beserta sumber, URL, tanggal publikasi, dan teks yang tersedia.
- Melakukan preprocessing teks untuk mendukung analisis NLP.
- Mengelompokkan artikel berdasarkan kesamaan topik.
- Menganalisis perkembangan topik dan mendeteksi tren pemberitaan.
- Mengidentifikasi perkembangan peristiwa dalam kelompok artikel.
- Menyajikan hasil analisis melalui dashboard web.

## Tim Pengembang

| Nama | Peran |
|---|---|
| Ilham Manziz | Data Engineering / Big Data |
| M. Fatih Hadziq | NLP dan Trend Analysis |
| Ariyandi Maulana Putra | Dashboard dan Integrasi |

## Teknologi

| Teknologi | Penggunaan |
|---|---|
| Python | Bahasa pemrograman utama |
| RSS, Requests, dan Feedparser | Pengambilan dan pembacaan feed berita |
| SQLite | Penyimpanan data berita secara lokal |
| Sastrawi | Preprocessing teks bahasa Indonesia |
| Sentence Transformers | Representasi vektor teks |
| BERTopic | Pemodelan dan pengelompokan topik |
| Pandas dan Scikit-learn | Pengolahan data dan fitur analisis |
| Git dan GitHub | Pengelolaan versi dan kolaborasi |
| Apache Spark | Kandidat teknologi pemrosesan skala besar; belum diintegrasikan |

## Status Implementasi

### 1. Data Engineering

- Pengambilan berita dari lima sumber RSS:
  - ANTARA
  - detikNews
  - CNN Indonesia
  - Tempo Nasional
  - CNA Indonesia
- Penyimpanan artikel ke database SQLite.
- Pencegahan duplikasi berdasarkan URL.
- Validasi sumber, artikel, dan tanggal publikasi.
- Penanganan kesalahan pengambilan RSS dan pencatatan hasil sumber.
- Preprocessing teks menggunakan Sastrawi.
- Otomatisasi pengambilan berita harian melalui Windows Task Scheduler.

### 2. NLP dan Analisis

- Pemodelan topik BERTopic V2.1 Final.
- Topic Tracking berdasarkan hasil klasifikasi topik.
- Event Tracking sampai tahap kurasi V8.
- Integrasi hasil Topic Tracking dan Event Tracking.
- Trend Analysis V2 menggunakan data temporal Topic Tracking.
- Audit konsistensi hasil dan metadata pada keluaran utama.

## Snapshot Dataset dan Hasil NLP

Snapshot yang digunakan dalam rangkaian pemodelan NLP terakhir mencatat **5.745 artikel** dengan cakupan data sampai **7 Desember 2026**.

| Komponen | Hasil |
|---|---:|
| Artikel dalam database snapshot | 5.745 |
| Dokumen unik yang digunakan BERTopic | 5.740 |
| Topik BERTopic V2.1 | 89 |
| Artikel terklasifikasi topik | 3.896 |
| Outlier BERTopic | 1.849 |
| Topic Tracking: tanggal teramati | 48 |
| Topic Tracking: baris harian | 1.466 |
| Trend Analysis V2: baris harian lengkap | 9.523 |
| Trend Analysis V2: topik | 89 |
| Trend Analysis V2: rentang kalender | 107 hari |

### Ringkasan Event Tracking V8

Angka berikut berasal dari kumpulan kandidat yang dievaluasi oleh Event Tracking.

| Keterangan | Hasil |
|---|---:|
| Artikel kandidat Event Tracking | 1.398 |
| Event family | 117 |
| Sub-event | 121 |
| Artikel anggota family | 500 |
| Artikel yang ditempatkan pada sub-event | 378 |
| Anggota family tanpa sub-event | 122 |
| Kandidat di luar family | 898 |

**Catatan interpretasi:** 1.398 artikel merupakan cakupan kandidat Event Tracking, bukan seluruh dataset. Dalam integrasi keseluruhan, 4.347 artikel berada di luar cakupan evaluasi Event Tracking. Artikel tersebut tidak boleh langsung dianggap bukan peristiwa. Assignment coverage juga bukan ukuran akurasi prediksi.

## Pekerjaan Berikutnya

- Pengembangan dashboard web dan integrasi antarkomponen.
- Penentuan cara penyegaran data dan analisis untuk demonstrasi lokal.
- Apache Spark belum diintegrasikan; penggunaannya perlu ditentukan berdasarkan kebutuhan dan kemampuan perangkat.
- AI Summary/RAG tetap merupakan komponen tambahan yang dapat dipertimbangkan setelah fondasi analisis selesai.

## Sumber Data dan Batasan

- Data dikumpulkan dari feed RSS beberapa portal berita. Daftar sumber dan alamat feed dikelola melalui `config/sources.json`.
- Feed RSS umumnya menyediakan judul, URL, tanggal publikasi, dan ringkasan.
- Teks yang diproses dapat berupa gabungan judul dan ringkasan, bukan selalu isi artikel lengkap.
- Distribusi tanggal antarartikel belum merata.
- Ketersediaan feed bergantung pada jaringan dan layanan masing-masing portal berita.
- Snapshot NLP terakhir mencakup data sampai 7 Desember 2026. Hasil analisis tidak boleh ditampilkan sebagai kondisi berita terkini tanpa proses pengambilan dan pemrosesan data baru.
- Dashboard perlu menampilkan tanggal data terakhir dan waktu pembaruan pipeline agar pengguna mengetahui konteks hasil analisis.
- Nilai coherence tidak secara langsung menunjukkan akurasi pengelompokan.
- Hasil Event Tracking masih memiliki artikel yang tidak masuk ke family atau sub-event dan perlu ditafsirkan sesuai cakupan kandidat serta aturan kurasi.

## Struktur Proyek

```text
capstone-news-trend-analysis/
├── config/                 # Konfigurasi sumber berita
├── data-engineering/       # Pengambilan data dan preprocessing
├── nlp/                    # Pemodelan topik dan analisis
├── docs/                   # Dokumentasi proyek
├── data/                   # Database lokal
├── models/                 # Model hasil pemodelan lokal
├── outputs/                # Hasil proses dan analisis
├── README.md
├── requirements.txt
├── run_daily_fetch.bat
└── .gitignore
```

`dashboard-frontend/` merupakan direktori yang direncanakan untuk pekerjaan dashboard Ariyandi dan belum tersedia di repository.

## Dokumentasi

- [Progress Pengembangan Proyek](docs/progress.md)
- [Dokumentasi Serah-Terima NLP dan Trend Analysis](docs/nlp_handoff_fatih.md)

## Catatan Pengembangan

- Hasil eksperimen, database, model, backup, dan keluaran analisis berukuran besar disimpan secara lokal dan tidak seluruhnya dimasukkan ke GitHub.
- Untuk menjalankan ulang pipeline NLP dari clone GitHub, hasil proses sebelumnya dan model yang diperlukan harus tersedia terlebih dahulu.
- Jangan menganggap seluruh keluaran eksperimen tersedia hanya dengan melakukan clone repository.
- Paket serah-terima hasil NLP untuk dashboard disiapkan secara terpisah dari repository.
