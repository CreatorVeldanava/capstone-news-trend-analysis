# Progres Pengembangan

Dokumen ini mencatat perkembangan implementasi, eksperimen, hasil pengujian, dan pekerjaan lanjutan pada proyek Capstone.

**Judul Penelitian:**

Rancang Bangun Sistem Deteksi Tren dan Analisis Evolusi Topik Berita Berskala Besar Berbasis Big Data dan Natural Language Processing

**Status:** In Development — tahap implementasi, evaluasi, dan integrasi sistem.

## 1. Ringkasan Proyek

Proyek ini bertujuan membangun sistem analisis berita berbahasa Indonesia untuk mengelompokkan artikel berdasarkan kesamaan topik, mengikuti evolusi topik, mengidentifikasi perkembangan peristiwa, dan mendeteksi tren berita berdasarkan data temporal.

Pengembangan dilakukan melalui pengumpulan berita RSS, penyimpanan data, preprocessing, pemodelan topik, evaluasi, serta pengembangan komponen analisis lanjutan.

## 2. Progres yang Telah Dilakukan

### 2.1 Persiapan dan Struktur Proyek

- Repository GitHub dan lingkungan pengembangan lokal telah disiapkan.
- Struktur kode dipisahkan menjadi direktori `data-engineering/`, `nlp/`, dan `dashboard-frontend/`.
- Konfigurasi sumber berita disimpan di `config/sources.json`.
- Dependensi Python dicatat dalam `requirements.txt`.
- Aturan `.gitignore` digunakan untuk mengecualikan database lokal, model hasil pelatihan, backup, log, dan virtual environment.
- Pengembangan Data Engineering dilakukan pada branch `feature/ilham-data-engineering`.

### 2.2 Pengumpulan dan Penyimpanan Data

- Pengumpulan berita RSS dikonfigurasi untuk lima sumber: ANTARA, detikNews, CNN Indonesia, Tempo Nasional, dan CNA Indonesia.
- Data artikel disimpan menggunakan SQLite.
- Duplikasi artikel dicegah berdasarkan URL.
- Validasi dilakukan terhadap konfigurasi sumber, judul, URL, dan tanggal publikasi.
- Penanganan kesalahan koneksi dan kegagalan sumber diterapkan agar proses dapat mencatat sumber bermasalah dan melanjutkan pemrosesan sumber lainnya.
- Pengambilan berita harian telah dikonfigurasi melalui Windows Task Scheduler.
- Pengujian terisolasi terhadap pipeline telah berhasil dijalankan melalui Task Scheduler setelah pengguna logout dari Windows.
- Pengujian tersebut menunjukkan pengambilan berita dan preprocessing pada database pengujian dapat selesai dengan exit code 0.

**Audit database produksi pada 25 November 2026:**

| Keterangan | Jumlah |
|---|---:|
| Total artikel | 2.935 |
| ANTARA | 562 |
| CNA Indonesia | 136 |
| CNN Indonesia | 1.079 |
| Tempo Nasional | 70 |
| detikNews | 1.088 |

Hasil pemeriksaan kualitas database:

| Pemeriksaan | Hasil |
|---|---:|
| Integritas SQLite | OK |
| Judul kosong | 0 |
| URL kosong | 0 |
| Tanggal kosong | 0 |
| `cleaned_text` kosong | 0 |
| `processed_text` kosong | 0 |
| URL duplikat | 0 |

Seluruh pemeriksaan tersebut dilakukan secara read-only sehingga tidak mengubah database.

**Hasil eksekusi otomatisasi produksi pada 25 November 2026:**

- Task Scheduler menjalankan tugas yang terlewat setelah komputer kembali aktif dengan `StartWhenAvailable=True`.
- Empat sumber RSS berhasil diproses.
- ANTARA mengalami `ConnectTimeout` ketika mencoba menghubungi server RSS.
- Sebanyak 216 artikel baru berhasil ditambahkan dari sumber yang berhasil diproses.
- Sebanyak 54 artikel dikenali sebagai duplikat.
- Preprocessing berhasil memeriksa 2.935 artikel.
- Sebanyak 478 artikel diperbarui pada tahap preprocessing.
- Tidak ditemukan teks kosong setelah preprocessing.
- Exit code akhir pipeline adalah 1 karena terdapat satu sumber RSS yang gagal.

Dengan demikian, eksekusi produksi tersebut dikategorikan sebagai keberhasilan parsial. Pengambilan berita dari empat sumber dan preprocessing berhasil, tetapi pengambilan dari ANTARA masih memerlukan penanganan koneksi lebih lanjut.

**Batasan data:** Data RSS yang dikumpulkan umumnya berisi judul dan ringkasan, bukan selalu isi artikel lengkap. Distribusi tanggal juga belum merata sehingga analisis tren jangka panjang masih membutuhkan validasi data lebih lanjut.

### 2.3 Preprocessing Teks

- Preprocessing teks bahasa Indonesia menggunakan Sastrawi telah dibuat.
- Pembersihan teks mencakup penghapusan elemen HTML, normalisasi, tokenisasi, stopword removal, dan stemming.
- Penambahan stopword dilakukan untuk mengurangi kata umum yang kurang memberikan informasi.
- Eksperimen Protected Terms dilakukan untuk mempertahankan kata penting yang dapat berubah makna akibat stemming.
- Kata yang dilindungi dalam eksperimen meliputi `pemerintah`, `asian`, `tersangka`, dan `pelaku`.
- Hasil pemeriksaan menunjukkan kata-kata tersebut berhasil dipertahankan dalam teks hasil preprocessing.
- Pengujian preprocessing pada salinan database menunjukkan hasil yang konsisten dan idempotent.
- Audit produksi terakhir menunjukkan seluruh 2.935 artikel memiliki `cleaned_text` dan `processed_text` yang terisi.

Eksperimen Protected Terms masih menjadi kandidat preprocessing yang perlu dievaluasi lebih lanjut melalui stabilitas dan kualitas pengelompokan topik.

### 2.4 Pemodelan Topik BERTopic

Model menggunakan embedding `paraphrase-multilingual-MiniLM-L12-v2` dan BERTopic dengan `min_topic_size=5`.

Hasil eksperimen utama pada 774 artikel:

| Pengujian | Topik | Outlier | C_v |
|---|---:|---:|---:|
| Model utama | 31 | 186 | 0,5309 |
| Protected Terms | 34 | 216 | 0,5511 |

Nilai C_v merupakan hasil evaluasi eksploratif dan belum menjadi bukti tunggal bahwa suatu model lebih baik. Perbandingan lanjutan juga telah dilakukan menggunakan evaluasi silang pada dua versi preprocessing.

Hasil evaluasi silang:

- Model utama pada teks standar: 0,5352.
- Protected Terms pada teks standar: 0,5504.
- Model utama pada teks Protected Terms: 0,5267.
- Protected Terms pada teks Protected Terms: 0,5555.

Protected Terms memperoleh nilai koherensi lebih tinggi dalam pengujian tersebut. Namun, hasilnya masih perlu diperiksa melalui evaluasi kualitas kelompok topik dan pengujian stabilitas model.

### 2.5 Pengujian Artikel Baru

Sebanyak 270 artikel baru telah diproses menggunakan preprocessing Protected Terms dan diuji menggunakan model yang telah dilatih sebelumnya melalui `transform()`.

Hasil pengujian:

| Keterangan | Jumlah |
|---|---:|
| Artikel diuji | 270 |
| Mendapat penempatan topik | 244 |
| Outlier | 26 |
| Assignment coverage | 90,37% |

Artikel baru berhasil ditempatkan pada 33 topik yang telah tersedia dalam model.

Assignment coverage menunjukkan cakupan penempatan artikel, bukan akurasi atau ketepatan klasifikasi topik. Oleh karena itu, pemeriksaan manual terhadap kelompok artikel tetap diperlukan.

### 2.6 Audit Kualitas Topik

Pemeriksaan manual terhadap hasil pengelompokan menemukan beberapa kelompok yang masih bercampur, sementara kelompok lainnya menunjukkan kesamaan tema atau peristiwa yang cukup jelas.

Beberapa temuan:

- Topic 0 dan Topic 1 masih menunjukkan pencampuran tema.
- Topic 5 cenderung mengelompokkan berbagai jenis berita olahraga.
- Topic 9 memiliki kelompok berita kecelakaan dan kriminal dengan beberapa peristiwa berbeda.
- Topic 15 menunjukkan indikasi pengelompokan berdasarkan format berita karena sebagian besar judul diawali `VIDEO`.
- Topic 17 relatif konsisten pada tema bencana dan cuaca.
- Topic 22 relatif konsisten pada tema ekonomi.

Audit ini menjadi dasar perbaikan dan evaluasi model berikutnya. Pengelompokan berdasarkan tema luas tidak selalu berarti seluruh artikel membahas peristiwa yang sama.

### 2.7 Eksperimen Prefix Judul

Pemeriksaan prefix pada hasil prediksi 244 artikel menemukan:

- 15 judul dengan prefix `VIDEO`.
- 4 judul dengan prefix `FOTO`.

Eksperimen BERTopic Protected Terms tanpa prefix kemudian dijalankan pada 774 artikel dengan konfigurasi yang sama.

Hasil eksperimen:

| Keterangan | Hasil |
|---|---:|
| Dokumen | 774 |
| Prefix dihapus | 0 |
| Topik | 29 |
| Outlier | 174 |
| Persentase outlier | 22,48% |

Tidak ditemukan prefix yang dapat dihapus pada `processed_text`. Dengan demikian, eksperimen ini belum dapat digunakan untuk menyimpulkan bahwa penghapusan prefix meningkatkan kualitas topik.

Pemeriksaan lanjutan diperlukan untuk mengetahui apakah prefix hanya terdapat pada judul dan apakah judul ikut diproses dalam teks yang digunakan model.

## 3. Pekerjaan yang Sedang Berlangsung

- Menuntaskan evaluasi kualitas dan pencampuran kelompok topik.
- Memeriksa perbedaan teks judul, ringkasan, dan `processed_text`.
- Menentukan pendekatan preprocessing yang paling sesuai berdasarkan hasil evaluasi.
- Mengevaluasi konsistensi dan stabilitas hasil BERTopic.
- Menangani dan mengevaluasi kegagalan koneksi sementara pada sumber RSS.
- Merapikan dokumentasi implementasi dan hasil pengujian Data Engineering.
- Mengevaluasi hasil Topic Tracking dan menuntaskan Event Tracking serta Trend Detection.

## 4. Rencana Pengembangan Berikutnya

### Kualitas Data dan Preprocessing

- Memperbaiki kualitas dan pemerataan data historis.
- Memvalidasi tanggal publikasi dan kelengkapan teks.
- Meninjau penggunaan judul dan ringkasan dalam preprocessing.
- Menentukan perlakuan terhadap prefix dan format berita.
- Memastikan proses pengambilan berita dan preprocessing berjalan konsisten.

### Analisis Topik dan Peristiwa

- Mengevaluasi dan menyempurnakan Topic Tracking yang telah diimplementasikan.
- Mengembangkan Event Tracking untuk membedakan peristiwa tertentu dalam kelompok topik yang lebih luas.
- Mengembangkan Trend Detection berdasarkan indikator temporal yang terdefinisi.
- Melakukan evaluasi hasil analisis menggunakan data yang telah divalidasi.

### Integrasi Sistem

- Mengembangkan dashboard web.
- Mengintegrasikan pengumpulan data, preprocessing, pemodelan topik, dan analisis tren.
- Mengevaluasi kebutuhan Apache Spark untuk pemrosesan data berskala besar.
- Mempertimbangkan AI Summary/RAG sebagai komponen pendukung setelah fondasi analisis selesai.

## 5. Batasan dan Catatan Evaluasi

- Dataset saat ini terutama memanfaatkan judul dan ringkasan RSS, bukan selalu isi artikel lengkap.
- Distribusi tanggal publikasi belum merata.
- Ketersediaan sumber RSS bergantung pada jaringan dan layanan masing-masing portal berita.
- Nilai coherence tidak secara langsung menunjukkan akurasi pengelompokan.
- Assignment coverage bukan ukuran ketepatan prediksi.
- Beberapa kelompok topik masih memerlukan perbaikan.
- Topic Tracking telah diimplementasikan. Event Tracking masih dalam tahap audit kualitas, sedangkan Trend Detection masih perlu dikembangkan.
- Dashboard web dan integrasi Apache Spark masih dalam tahap pengembangan atau evaluasi kebutuhan.
- Pengujian otomatisasi pada database pengujian berhasil, sedangkan eksekusi produksi terakhir masih mengalami kegagalan koneksi pada satu sumber RSS.

## 6. Status Keseluruhan

Proyek telah memiliki fondasi pengumpulan data, penyimpanan, preprocessing, pemodelan BERTopic, serta eksperimen dan evaluasi awal.

Pada sisi Data Engineering, pengambilan berita dari lima sumber RSS, penyimpanan SQLite, preprocessing, validasi data, dan penjadwalan otomatis telah diimplementasikan. Audit terakhir menunjukkan database produksi memiliki 2.935 artikel dengan integritas SQLite baik, tanpa data teks kosong dan tanpa URL duplikat.

Walaupun fondasi tersebut telah berjalan, penanganan kegagalan koneksi sumber RSS, evaluasi model, Topic Tracking, Event Tracking, Trend Detection, dan integrasi dashboard masih memerlukan penyelesaian.

Hasil yang diperoleh saat ini belum dinyatakan sebagai hasil final penelitian. Setiap permasalahan kualitas data, preprocessing, pemodelan, dan integrasi akan ditinjau serta diselesaikan sebelum sistem dinyatakan selesai.

Dokumen ini diperbarui mengikuti perkembangan implementasi dan hasil pengujian berikutnya.


## 7. Perkembangan NLP per 8 Desember 2026

### 7.1 Pemodelan Topik BERTopic V2.1 Final

- Pemodelan dilakukan menggunakan 5.740 dokumen unik dari dataset terbaru.
- Menghasilkan 89 topik.
- Sebanyak 3.896 artikel memperoleh penempatan topik (67,82%), sedangkan 1.849 artikel menjadi outlier (32,18%).
- Model disimpan di `models/bertopic_v21_final_20261208_103353`.
- Hasil eksperimen disimpan di `outputs/bertopic_v21_final_20261208_103353`.
- Database produksi tidak diperbarui oleh proses pelatihan ini.
- Hasil BERTopic V1, V2, dan eksperimen V2.1 sebelumnya tetap dipertahankan sebagai riwayat eksperimen.

### 7.2 Topic Tracking

- Topic Tracking telah diimplementasikan menggunakan hasil klasifikasi BERTopic V2.1 Final.
- Menghasilkan 1.466 baris data harian yang mencakup 89 topik dan 48 tanggal.
- Periode data: 23 Agustus hingga 7 Desember 2026.
- Sebanyak 3.896 artikel terklasifikasi digunakan dalam analisis.
- Validasi jumlah artikel, tanggal, dan konsistensi data telah dilakukan.
- Hasil disimpan di `outputs/topic_tracking_v21_20261208_103944`.

### 7.3 Event Tracking

- Eksperimen Event Tracking V1 hingga V5 telah dilakukan untuk mengevaluasi pengelompokan artikel berdasarkan peristiwa.
- Eksperimen mencakup pendekatan berbasis kemunculan tren topik, kemiripan teks, embedding semantik, dan kombinasi beberapa fitur kemiripan.
- V5 menggunakan 1.398 artikel sebagai kumpulan kandidat global dan menghasilkan 28.382 pasangan kandidat.
- Hasil V5 terdiri atas 146 event family dan 100 sub-event.
- Sebanyak 500 artikel masuk ke dalam event family, dengan 272 artikel di antaranya ditempatkan pada sub-event.
- Sebanyak 228 artikel merupakan anggota family yang belum masuk ke sub-event, sedangkan 898 artikel belum terklasifikasi.
- Hasil disimpan di `outputs/event_tracking_v5_20261208_112620`.
- Audit manual masih diperlukan untuk memeriksa penggabungan peristiwa yang berbeda, pemisahan peristiwa yang sebenarnya berkaitan, dan artikel yang belum terklasifikasi.
- V5 belum ditetapkan sebagai metode final penelitian.

### 7.4 Keamanan dan Konsistensi Data

- Eksperimen NLP menggunakan database sebagai sumber data dan tidak mengubah isi database.
- Model BERTopic sebelumnya dan seluruh hasil eksperimen V1 hingga V5 tetap dipertahankan.
- Hasil eksperimen disimpan dalam direktori output terpisah agar dapat ditinjau dan dibandingkan.
- Dataset NLP terbaru mencatat 5.745 artikel dalam database, dengan 5.740 dokumen unik yang digunakan dalam pemodelan. Angka ini merupakan snapshot yang berbeda dan lebih baru daripada audit Data Engineering pada 25 November 2026 yang dicatat pada bagian sebelumnya.

### 7.5 Pekerjaan Lanjutan NLP

- Menuntaskan audit kualitas Event Tracking dan menentukan metode final berdasarkan hasil evaluasi.
- Memperbaiki pemisahan event family dan sub-event agar peristiwa berbeda tidak tergabung secara keliru.
- Mengembangkan Trend Detection berdasarkan hasil Topic Tracking dan Event Tracking.
- Menyiapkan integrasi hasil NLP dengan dashboard.
- Mempertahankan AI Summary/RAG sebagai komponen tambahan, bukan bagian inti yang menggantikan fondasi Data Engineering dan NLP.


---

## 8. Finalisasi NLP, Integrasi Topic-Event, dan Serah-Terima

**Pembaruan: 15 Desember 2026**

Bagian ini melanjutkan riwayat progres sebelumnya. Catatan historis pada bagian terdahulu tetap dipertahankan.

### 8.1 BERTopic V2.1 Final

- Database snapshot yang digunakan berisi 5.745 artikel.
- Dokumen unik yang digunakan dalam pemodelan: 5.740.
- Jumlah topik yang terbentuk: 89.
- Artikel terklasifikasi: 3.896.
- Artikel outlier: 1.849.
- Persentase artikel terklasifikasi: 67,82%.
- Persentase outlier: 32,18%.
- Model tersimpan di `models/bertopic_v21_final_20261208_103353`.
- Keluaran tersimpan di `outputs/bertopic_v21_final_20261208_103353`.
- Database sumber tidak diperbarui oleh proses pemodelan ini.

### 8.2 Topic Tracking

Keluaran Topic Tracking V2.1 berada di:

`outputs/topic_tracking_v21_20261208_103944`

Hasil audit:

- 3.896 artikel terklasifikasi.
- 89 topik.
- 48 tanggal publikasi teramati.
- 1.466 baris pencatatan harian.
- Rentang tanggal 23 Agustus 2026 sampai 7 Desember 2026.
- Tidak ditemukan tanggal publikasi tidak valid pada data yang diperiksa.

File utama:

- `topic_daily_tracking.csv`
- `topic_tracking_summary.csv`

### 8.3 Event Tracking V5 sampai V8

Pengembangan Event Tracking dilakukan bertahap melalui V5, V6, V7, dan V8.

Keluaran final yang digunakan adalah:

`outputs/event_tracking_v8_20261214_101115`

Hasil audit V8:

| Keterangan | Jumlah |
|---|---:|
| Artikel kandidat | 1.398 |
| ID artikel unik | 1.398 |
| Artikel anggota family | 500 |
| Artikel dengan sub-event | 378 |
| Artikel tanpa sub-event | 1.020 |
| Event family | 117 |
| Sub-event | 121 |

Status assignment:

- `assigned_to_subevent`: 378 artikel.
- `family_member_unclustered`: 122 artikel.
- `unclassified`: 898 artikel.

Audit memastikan ID artikel unik, konsistensi hubungan family dan sub-event, kesesuaian ringkasan jumlah artikel, serta konsistensi metadata V8 dengan CSV hasil.

Tiga sub-event singleton masih dipertahankan sebagai hasil proses. Keberadaannya tidak otomatis berarti kesalahan.

### 8.4 Integrasi Topic Tracking dan Event Tracking

Script:

`nlp/integrate_topic_event_v1.py`

Keluaran:

`outputs/integration_v1_20261214_102239`

Hasil integrasi:

- 5.745 baris artikel.
- 5.745 ID artikel unik.
- 1.398 artikel masuk cakupan kandidat Event Tracking.
- 500 artikel memiliki event family.
- 378 artikel memiliki sub-event.
- 3.896 artikel terklasifikasi topik.
- 1.849 artikel merupakan outlier BERTopic.
- Tidak ditemukan ketidaksesuaian `topic_id` pada pencocokan data Event Tracking dengan data topik.

File utama:

- `integrated_article_assignments.csv`
- `topic_event_summary.csv`
- `event_daily_summary.csv`
- `event_family_summary.csv`
- `event_subevent_summary.csv`
- `integration_metadata.json`

**Catatan:** 4.347 artikel di luar cakupan kandidat Event Tracking tidak boleh ditafsirkan sebagai artikel yang dipastikan bukan peristiwa.

### 8.5 Trend Analysis V2

Script:

`nlp/trend_analysis_v2.py`

Keluaran:

`outputs/trend_analysis_v2_20261214_102740`

Trend Analysis V2 menggunakan Topic Tracking V2.1 sebagai sumber data utama.

Hasil audit:

- 89 topik.
- 107 hari kalender.
- 9.523 baris harian setelah tanggal yang tidak memiliki artikel diisi dengan nilai nol.
- 3.896 artikel terklasifikasi.
- 48 tanggal dengan data teramati.
- Rentang 23 Agustus 2026 sampai 7 Desember 2026.
- Tidak ditemukan duplikasi kombinasi tanggal dan topik.
- Nilai rolling average tidak memiliki nilai kosong pada hasil yang diperiksa.

File utama:

- `topic_trend_daily.csv`
- `topic_trend_summary.csv`

Script `nlp/trend_analysis.py` merupakan pipeline lama. Untuk hasil tren final yang didokumentasikan di bagian ini, gunakan `trend_analysis_v2.py`.

### 8.6 File Utama untuk Dashboard

Dataset utama tingkat artikel:

`outputs/integration_v1_20261214_102239/integrated_article_assignments.csv`

Ringkasan topik dan peristiwa:

- `topic_event_summary.csv`
- `event_daily_summary.csv`
- `event_family_summary.csv`
- `event_subevent_summary.csv`

Data tren:

- `outputs/trend_analysis_v2_20261214_102740/topic_trend_daily.csv`
- `outputs/trend_analysis_v2_20261214_102740/topic_trend_summary.csv`

Data Topic Tracking:

- `outputs/topic_tracking_v21_20261208_103944/topic_daily_tracking.csv`
- `outputs/topic_tracking_v21_20261208_103944/topic_tracking_summary.csv`

Keluaran Event Tracking V8:

- `outputs/event_tracking_v8_20261214_101115/event_article_assignments_v8.csv`
- `outputs/event_tracking_v8_20261214_101115/event_families_v8.csv`
- `outputs/event_tracking_v8_20261214_101115/event_subevents_v8.csv`

### 8.7 Status Data dan Batasan Demonstrasi

Snapshot NLP terakhir menggunakan data sampai **7 Desember 2026**.

Dashboard harus menampilkan tanggal terakhir data dan waktu pembaruan proses. Hasil snapshot tidak boleh ditampilkan seolah-olah merupakan berita real-time.

Pengambilan berita baru tidak otomatis memperbarui hasil BERTopic, Topic Tracking, Event Tracking, dan Trend Analysis. Pembaruan analisis memerlukan proses pipeline yang sesuai.

Database, model, backup, dan keluaran eksperimen tetap dipertahankan. Tidak ada kebutuhan untuk mengulang eksperimen yang sudah lolos audit hanya untuk memperbarui dokumentasi.

### 8.8 Status Pekerjaan

Implementasi inti NLP dan integrasi analisis telah selesai pada tingkat keluaran yang diaudit.

Pekerjaan yang masih diperlukan:

1. Menyelesaikan pemeriksaan dokumentasi dan perubahan Git.
2. Menyiapkan paket keluaran terpilih untuk serah-terima.
3. Memastikan paket dapat digunakan oleh anggota tim dashboard.
4. Melanjutkan pekerjaan dashboard dan integrasi oleh Ariyandi.

Bagian ini mencatat status implementasi dan hasil audit, bukan klaim bahwa seluruh sistem Capstone telah selesai.
