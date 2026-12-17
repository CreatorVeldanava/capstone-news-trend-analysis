# Progress Pengembangan Capstone NewsScope

Dokumen ini mencatat perkembangan implementasi Data Engineering, NLP, Event Tracking, Trend Analysis, Dashboard, serta pekerjaan integrasi sistem.

Judul proyek:

**Rancang Bangun Sistem Deteksi Tren dan Analisis Evolusi Topik Berita Berskala Besar Berbasis Big Data dan Natural Language Processing**

## 1. Ringkasan Status

| Komponen | Status pengembangan |
|---|---|
| Pengumpulan berita RSS | Telah dikembangkan |
| Penyimpanan SQLite | Telah dikembangkan |
| Preprocessing teks | Telah dikembangkan |
| BERTopic V2.1 Final | Telah dijalankan dan menghasilkan model |
| Topic Tracking V2.1 | Telah dijalankan |
| Event Tracking V8 | Telah dijalankan |
| Integrasi Topic dan Event | Telah dijalankan |
| Trend Analysis V2 | Telah dijalankan |
| Dashboard NewsScope | Frontend dan backend telah dikembangkan |
| Validasi integrasi data ke dashboard | Perlu pemeriksaan menggunakan data hasil NLP |
| Pembaruan end-to-end otomatis | Belum boleh diklaim sebelum pengujian menyeluruh |

## 2. Pembagian Peran Tim

| Anggota | Tanggung jawab |
|---|---|
| Ilham Manziz | Data Engineering dan Big Data |
| M. Fatih Hadziq | NLP dan Trend Analysis |
| Ariyandi Maulana Putra | Dashboard dan Integrasi |

Pengembangan dilakukan berdasarkan pembagian peran tersebut. Hasil setiap bagian kemudian disiapkan untuk proses integrasi sistem.

## 3. Data Engineering

### 3.1 Pengumpulan Berita

Pipeline pengumpulan berita dikembangkan menggunakan RSS dari lima sumber:

1. ANTARA
2. detikNews
3. CNN Indonesia
4. Tempo Nasional
5. CNA Indonesia

Komponen pengumpulan mencakup validasi URL sumber, penggunaan request dengan User-Agent, mekanisme retry, pemeriksaan tanggal publikasi, dan pencegahan duplikasi artikel berdasarkan URL.

Tanggal publikasi hanya digunakan apabila tanggal berhasil dibaca dan divalidasi dari feed.

### 3.2 Penyimpanan Data

Data berita disimpan menggunakan SQLite pada database proyek.

Pemeriksaan database yang tercatat pada 25 November 2026 menunjukkan:

- Total 2.935 artikel.
- ANTARA: 562 artikel.
- CNA Indonesia: 136 artikel.
- CNN Indonesia: 1.079 artikel.
- Tempo Nasional: 70 artikel.
- detikNews: 1.088 artikel.

Pemeriksaan integritas SQLite dinyatakan OK pada audit tersebut. Kolom penting seperti judul, URL, tanggal, cleaned_text, dan processed_text tidak ditemukan kosong pada pemeriksaan yang dicatat. Duplikasi URL juga tidak ditemukan.

Angka ini merupakan snapshot audit pada tanggal tersebut dan tidak boleh dianggap sebagai jumlah database terbaru tanpa pemeriksaan ulang.

### 3.3 Hasil Pengambilan Data

Pada salah satu proses produksi tanggal 25 November 2026:

- Empat sumber berhasil diproses.
- ANTARA mengalami ConnectTimeout.
- Sebanyak 216 artikel baru berhasil dimasukkan.
- Sebanyak 54 artikel terdeteksi sebagai duplikat.
- Proses preprocessing memeriksa 2.935 artikel.
- Sebanyak 478 artikel diperbarui pada proses tersebut.
- Tidak ditemukan teks hasil preprocessing yang kosong pada pemeriksaan terkait.

Proses tersebut merupakan keberhasilan parsial karena satu sumber mengalami kegagalan koneksi. Exit code proses tercatat 1.

Pengujian terpisah pada database uji melalui Task Scheduler tercatat selesai dengan exit code 0.

### 3.4 Penjadwalan

Pengambilan berita dijadwalkan melalui Windows Task Scheduler dengan nama:

`News Trend Daily Fetch`

Pengaturan yang tercatat meliputi:

- StartWhenAvailable: True
- WakeToRun: False
- DisallowStartIfOnBatteries: True
- StopIfGoingOnBatteries: True

Log proses pengambilan data disimpan melalui `logs/fetch_news.log`.

### 3.5 Preprocessing

Preprocessing teks bahasa Indonesia menggunakan Sastrawi.

Tahapan yang dikembangkan meliputi:

1. Pembersihan HTML.
2. Normalisasi teks.
3. Tokenisasi.
4. Penghapusan stopword.
5. Stemming.

Sejumlah istilah dilindungi agar tidak hilang pada proses preprocessing:

- pemerintah
- asian
- tersangka
- pelaku

Pemeriksaan juga pernah dilakukan untuk memastikan istilah tersebut tetap dipertahankan dan proses preprocessing bersifat idempotent pada database pengujian.

## 4. Eksperimen Topic Modeling

### 4.1 Eksperimen Awal

Eksperimen awal dilakukan pada 774 artikel untuk membandingkan konfigurasi preprocessing.

Hasil yang tercatat:

| Konfigurasi | Jumlah topik | Outlier | C_v |
|---|---:|---:|---:|
| Main | 31 | 186 | 0.5309 |
| Protected Terms | 34 | 216 | 0.5511 |

Nilai C_v digunakan sebagai salah satu indikator koherensi topik pada eksperimen tersebut. Nilai ini bukan bukti langsung bahwa seluruh topik sudah akurat.

Pemeriksaan manual juga menunjukkan bahwa beberapa topik masih memiliki campuran kategori atau beberapa peristiwa yang berbeda. Karena itu, evaluasi tidak hanya mengandalkan nilai koherensi.

### 4.2 Pengujian Artikel Baru

Pengujian transformasi pada 270 artikel menghasilkan:

- 244 artikel berhasil memperoleh penetapan topik.
- 26 artikel menjadi outlier.
- Coverage tercatat 90,37%.

Artikel yang berhasil diproses tersebar pada 33 topik yang telah tersedia.

Coverage menunjukkan proporsi artikel yang memperoleh penetapan topik pada pengujian tersebut, bukan ukuran akurasi klasifikasi.

## 5. BERTopic V2.1 Final

Model final dikembangkan dan dijalankan pada lingkungan NLP Fatih.

Snapshot hasil yang tercatat:

| Metrik | Hasil |
|---|---:|
| Total artikel database | 5.745 |
| Dokumen unik yang digunakan | 5.740 |
| Jumlah topik | 89 |
| Artikel terklasifikasi | 3.896 |
| Outlier | 1.849 |
| Persentase artikel terklasifikasi | 67,82% |
| Persentase outlier | 32,18% |

Lokasi model:

`models/bertopic_v21_final_20261208_103353`

Lokasi output:

`outputs/bertopic_v21_final_20261208_103353`

Snapshot tersebut merupakan hasil pemodelan pada data yang tersedia ketika proses dijalankan. Model dan hasil tersebut tidak otomatis berubah ketika artikel baru masuk ke database.

## 6. Topic Tracking V2.1

Topic Tracking digunakan untuk mengamati perubahan jumlah artikel pada masing-masing topik berdasarkan tanggal.

Hasil yang tercatat:

- 3.896 artikel terklasifikasi.
- 89 topik.
- 48 tanggal pengamatan.
- 1.466 baris data harian.
- Periode 23 Agustus sampai 7 Desember 2026.

Lokasi output:

`outputs/topic_tracking_v21_20261208_103944`

File utama:

- `topic_daily_tracking.csv`
- `topic_tracking_summary.csv`

## 7. Event Tracking

### 7.1 Pengembangan Versi

Event Tracking dikembangkan melalui beberapa versi eksperimen, mulai dari V1 hingga V8.

Versi-versi tersebut digunakan untuk mengevaluasi pengelompokan artikel berdasarkan keterkaitan peristiwa dan subperistiwa.

### 7.2 Hasil Eksperimen V5

Hasil V5 yang tercatat:

- 1.398 artikel kandidat.
- 28.382 pasangan kandidat.
- 146 keluarga peristiwa.
- 100 subperistiwa.
- 500 artikel anggota keluarga.
- 272 artikel dengan subperistiwa.
- 228 anggota keluarga tanpa subperistiwa.
- 898 artikel belum terklasifikasi ke keluarga peristiwa.

### 7.3 Hasil Final V8

Event Tracking V8 menghasilkan:

| Metrik | Hasil |
|---|---:|
| Artikel kandidat | 1.398 |
| ID artikel unik | 1.398 |
| Anggota keluarga peristiwa | 500 |
| Artikel dengan subperistiwa | 378 |
| Artikel tanpa subperistiwa | 1.020 |
| Keluarga peristiwa | 117 |
| Subperistiwa | 121 |

Status artikel pada hasil V8:

| Status | Jumlah |
|---|---:|
| assigned_to_subevent | 378 |
| family_member_unclustered | 122 |
| unclassified | 898 |

Tiga subperistiwa singleton dipertahankan pada hasil final.

Lokasi output:

`outputs/event_tracking_v8_20261214_101115`

## 8. Integrasi Topic dan Event

Integrasi dilakukan menggunakan script:

`nlp/integrate_topic_event_v1.py`

Lokasi hasil:

`outputs/integration_v1_20261214_102239`

Ringkasan pemeriksaan integrasi:

| Metrik | Hasil |
|---|---:|
| Total baris | 5.745 |
| ID artikel unik | 5.745 |
| Kandidat Event Tracking | 1.398 |
| Anggota keluarga peristiwa | 500 |
| Artikel dengan subperistiwa | 378 |
| Artikel terklasifikasi topik | 3.896 |
| Artikel outlier | 1.849 |
| Ketidaksesuaian topic_id yang ditemukan | 0 |

File keluaran utama:

- `integrated_article_assignments.csv`
- `topic_event_summary.csv`
- `event_daily_summary.csv`
- `event_family_summary.csv`
- `event_subevent_summary.csv`
- `integration_metadata.json`

Sebanyak 4.347 artikel berada di luar cakupan kandidat Event Tracking pada proses tersebut. Kondisi ini tidak berarti seluruh artikel tersebut dipastikan bukan merupakan berita tentang peristiwa.

## 9. Trend Analysis V2

Trend Analysis V2 digunakan sebagai versi analisis tren yang menjadi acuan hasil terbaru yang tercatat. Script lama `trend_analysis.py` merupakan versi legacy.

Script:

`nlp/trend_analysis_v2.py`

Lokasi output:

`outputs/trend_analysis_v2_20261214_102740`

Ringkasan hasil:

| Metrik | Hasil |
|---|---:|
| Jumlah topik | 89 |
| Hari kalender | 107 |
| Baris data harian | 9.523 |
| Artikel terklasifikasi | 3.896 |
| Tanggal pengamatan | 48 |
| Periode | 23 Agustus–7 Desember 2026 |

Pemeriksaan yang tercatat menunjukkan tidak ada kombinasi tanggal dan topik yang duplikat, serta kolom rolling average tidak memiliki nilai null.

File utama:

- `topic_trend_daily.csv`
- `topic_trend_summary.csv`

## 10. Serah Terima Hasil NLP

Paket serah terima hasil NLP disiapkan untuk mendukung integrasi dengan dashboard.

Informasi handoff yang tercatat:

- Database snapshot berisi 5.745 artikel.
- 5.745 ID artikel unik.
- 1.398 kandidat Event Tracking.
- 0 event ID yang hilang pada pemeriksaan metadata terkait.
- 1.849 artikel outlier topik.
- 3.896 artikel terklasifikasi topik.
- 500 anggota keluarga peristiwa.
- 378 artikel dengan subperistiwa.
- 117 keluarga peristiwa.
- 121 subperistiwa.

Paket:

`transfer/fatih_handoff_20261215.zip`

Paket tersebut tercatat berisi 21 file.

Metadata handoff menyatakan database, model, dan output sebelumnya tidak diubah oleh proses penyiapan paket.

Database snapshot dari proses dan lingkungan yang berbeda harus diperiksa asal-usul, skema, ID, URL, tanggal, dan riwayatnya sebelum dipakai untuk menggantikan database utama. Snapshot tidak boleh langsung menimpa database utama tanpa pemeriksaan.

## 11. Dashboard NewsScope

### 11.1 Implementasi

Dashboard dikembangkan oleh Ariyandi Maulana Putra pada branch:

`feature/ariyandi-dashboard`

Commit implementasi dashboard:

`8d76559 feat(dashboard): add NewsScope dashboard and API backend`

Perubahan dashboard telah digabungkan ke `main` melalui Pull Request #7.

File utama:

- `dashboard-backend/app/main.py`
- `dashboard-backend/requirements.txt`
- `dashboard-frontend/index.html`
- `dashboard-frontend/style.css`
- `dashboard-frontend/app.js`

### 11.2 Backend API

Endpoint yang dikembangkan:

| Endpoint | Fungsi |
|---|---|
| `/api/health` | Pemeriksaan kesehatan backend |
| `/api/status` | Status ketersediaan data |
| `/api/summary` | Ringkasan data |
| `/api/topics` | Data topik |
| `/api/topic-evolution` | Evolusi topik |
| `/api/events` | Data peristiwa |
| `/api/trends` | Data tren |
| `/api/news` | Daftar berita |

### 11.3 Pemeriksaan Dashboard

Pemeriksaan yang tercatat pada laptop pengembangan mencakup:

- Pemeriksaan sintaks Python.
- Pemeriksaan sintaks JavaScript.
- Pemeriksaan respons endpoint.
- Pemeriksaan navigasi frontend.
- Pemeriksaan penyajian halaman melalui FastAPI.
- Pemeriksaan kondisi ketika database atau file output belum tersedia.
- Pemeriksaan respons HTTP untuk halaman dan aset frontend.

Pada pemeriksaan kondisi data kosong, backend melaporkan database dan sejumlah file output belum tersedia, status belum siap, ringkasan bernilai nol, dan tanggal terbaru bernilai null.

Hal tersebut merupakan pengujian kondisi data kosong, bukan bukti bahwa seluruh keluaran NLP telah berhasil ditampilkan melalui dashboard.

### 11.4 Status Peran Dashboard

Implementasi frontend dan backend dashboard telah dikembangkan dan pemeriksaan dasar sebelumnya telah dilakukan.

Dengan demikian, pekerjaan pengembangan dashboard pada pembagian peran Ariyandi telah diselesaikan pada tingkat implementasi yang tercatat.

Namun, validasi dashboard menggunakan database dan seluruh keluaran NLP hasil final tetap perlu dilakukan pada proses integrasi akhir.

## 12. Integrasi dan Pembaruan Data

Penting untuk membedakan tiga hal berikut:

1. **Pengambilan berita berkala:** sistem mengambil artikel baru dari RSS sesuai jadwal atau ketika pipeline dijalankan.
2. **Pembaruan hasil analisis:** artikel baru perlu diproses dan hasil Topic Tracking, Event Tracking, serta Trend Analysis perlu diperbarui.
3. **Pembaruan dashboard:** dashboard perlu membaca keluaran terbaru agar berita dan hasil analisis yang ditampilkan sesuai dengan kondisi data.

Pengambilan RSS saja tidak otomatis memperbarui semua hasil NLP dan dashboard.

Model BERTopic final yang sudah disimpan dapat digunakan untuk inferensi artikel baru apabila pipeline inferensi dan pembaruan output telah disiapkan. Pelatihan ulang model merupakan proses terpisah dan tidak perlu dilakukan setiap kali ada artikel baru.

Karena itu, sistem belum boleh disebut realtime end-to-end sebelum alur pengambilan berita, preprocessing, penyimpanan, inferensi, pembaruan analisis, backend, dan dashboard diuji secara menyeluruh.

## 13. Checklist Validasi Akhir

Pemeriksaan berikut perlu dipastikan sebelum demonstrasi final:

- [ ] Memastikan database yang digunakan merupakan database yang benar.
- [ ] Memastikan keluaran BERTopic dan NLP tersedia.
- [ ] Memastikan file Topic Tracking tersedia.
- [ ] Memastikan file Event Tracking tersedia.
- [ ] Memastikan file integrasi Topic-Event tersedia.
- [ ] Memastikan file Trend Analysis V2 tersedia.
- [ ] Memastikan backend membaca lokasi file yang benar.
- [ ] Memastikan endpoint mengembalikan data yang sesuai.
- [ ] Memastikan dashboard menampilkan data, bukan hanya kondisi kosong.
- [ ] Memastikan informasi tanggal data ditampilkan dengan benar.
- [ ] Menguji alur pembaruan artikel baru jika fitur tersebut akan didemonstrasikan.
- [ ] Memastikan tidak ada proses yang mengubah atau menimpa database dan model utama tanpa backup.

Pengujian yang sebelumnya sudah berhasil tidak perlu diulang tanpa alasan. Pengujian ulang dilakukan apabila ada perubahan kode, konfigurasi, data, atau integrasi yang memang memerlukannya.

## 14. Kesimpulan Progress

Pengembangan proyek telah mencakup pipeline Data Engineering, preprocessing, BERTopic, Topic Tracking, Event Tracking, integrasi Topic-Event, Trend Analysis V2, serta dashboard NewsScope.

Pembagian peran Data Engineering, NLP, dan Dashboard telah menghasilkan komponen utama yang dapat dilanjutkan ke tahap integrasi.

Fokus pekerjaan berikutnya adalah memastikan dashboard membaca database dan keluaran NLP yang benar, memvalidasi hasil pada tampilan web, serta menguji pembaruan data secara terkontrol.

Status realtime end-to-end hanya dapat dinyatakan setelah seluruh alur pembaruan tersebut berhasil diuji.

---

**Dokumen progress proyek NewsScope**

## 15. Integrasi Lanjutan pada Main Laptop — 18 Desember 2026

### 15.1 Konsolidasi Git

Pekerjaan integrasi dilanjutkan pada branch `main`.

Pada awal proses konsolidasi:
- `main` disinkronkan dengan `origin/main` pada commit `a13ebcc`.
- Hasil kerja Fatih dan Ariyandi yang telah digabungkan sebelumnya sudah tersedia pada `main`.
- Perubahan lokal Ilham dikonsolidasikan dalam commit `9b04b7e`.
- Commit tersebut diunggah melalui branch `feature/ilham-main-integration-20261218`.
- Pull Request #9 berhasil digabungkan ke `main` pada merge commit `73e17d5`.
- Branch `main` lokal telah disinkronkan dengan `origin/main`; keduanya memiliki hash commit yang sama.

README dan dokumen progress diperbarui hanya pada branch `main`.

### 15.2 Pembaruan Pipeline Data Engineering

Script baru `data-engineering/preprocess_news_incremental.py` digunakan untuk memproses artikel baru setelah RSS fetch.

Perilaku yang diterapkan:
1. Membuat backup database sebelum perubahan.
2. Memilih artikel yang belum memiliki hasil preprocessing lengkap.
3. Memperbarui `cleaned_text` dan `processed_text` untuk artikel yang diproses.
4. Tidak menjalankan preprocessing ulang terhadap seluruh database.

`run_daily_fetch.bat` diarahkan untuk menjalankan preprocessing incremental setelah RSS fetch.

Hasil pemeriksaan 18 Desember 2026:
- Database: 8.959 artikel.
- Artikel baru dari RSS: 151.
- Duplikat: 169.
- Kegagalan sumber: 0.
- Artikel yang diperbarui melalui preprocessing incremental: 151.
- `cleaned_text` kosong: 0.
- `processed_text` kosong: 0.

Backup yang tercatat:
- `backups/news_before_incremental_fetch_20261218_035101.db`
- `outputs/preprocess_backups/news_before_incremental_20261218_035142.db`

### 15.3 Classifier V2 Eksperimental

Classifier V2 temporal calibrated digunakan untuk inferensi artikel baru tanpa mengubah penetapan topik historis.

Hasil pemeriksaan:
- Inferensi incremental: 151 artikel.
- Prediksi diterima berdasarkan threshold: 100.
- Di bawah threshold: 51.
- Memerlukan review: 53.
- Teks terlalu pendek: 3.
- Database tidak diubah oleh proses inferensi.

CSV inferensi incremental digabungkan dengan hasil inferensi sebelumnya menjadi staging CSV sebanyak 3.117 baris unik.

Validasi memastikan ID unik, tidak ada tumpang tindih ID antara hasil lama dan incremental, serta prediksi topik berada pada rentang kelas model.

Backend membaca CSV classifier secara terpisah. Nilai `predicted_topic_id` tidak ditulis ke `articles.topic_id`.

Classifier masih berstatus eksperimental dan belum menggantikan BERTopic sebagai sumber penetapan topik historis.

### 15.4 Integrasi Backend dan Dashboard

Backend diperbarui untuk:
- Membaca database utama menggunakan koneksi SQLite read-only.
- Membaca keluaran handoff Topic, Event, dan Trend.
- Membaca prediksi classifier dari CSV.
- Memisahkan topik historis dari prediksi classifier.
- Mengizinkan lokasi CSV classifier dikonfigurasi melalui `NEWS_CLASSIFIER_PATH`.

Pemeriksaan konfigurasi menunjukkan path default dan path yang diberikan melalui environment variable dapat ditemukan.

Pemeriksaan sintaks backend dan frontend telah dilakukan. Endpoint integrasi yang diperiksa sebelumnya merespons HTTP 200.

Ringkasan API pada pemeriksaan integrasi:
- Database: 8.959 artikel.
- Snapshot analisis historis: 5.745 artikel.
- Prediksi classifier: 3.117 baris.
- Baris review classifier: 1.124.
- Topik historis: 89.
- Keluarga peristiwa: 117.
- Subperistiwa: 121.
- Tanggal data terbaru: 18 Desember 2026.
- Tanggal analisis historis terbaru: 7 Desember 2026.

### 15.5 Batasan dan Pekerjaan Berikutnya

- Data RSS yang baru masuk belum otomatis memiliki hasil BERTopic historis.
- Prediksi classifier merupakan keluaran eksperimental dan tidak otomatis memperbarui grafik tren historis.
- Topic Tracking, Event Tracking, dan Trend Analysis tetap merujuk pada snapshot analisis yang tercatat.
- Pembaruan end-to-end dari RSS sampai seluruh hasil analisis dan dashboard belum boleh disebut realtime.
- Validasi tampilan dashboard dengan seluruh data integrasi tetap menjadi bagian pemeriksaan akhir.
- Konsolidasi kode ke `main` telah selesai melalui Pull Request #9 dan diverifikasi pada 18 Desember 2026.
- Stash Git dan file backup lokal tetap dipertahankan untuk pemulihan; belum dihapus.
- Validasi visual dashboard dan pemeriksaan akhir operasional tetap menjadi pekerjaan lanjutan.
