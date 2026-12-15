# Dokumen Serah-Terima NLP dan Trend Analysis

**Pembaruan:** 15 Desember 2026
**Pemilik implementasi:** M. Fatih Hadziq
**Penerima pekerjaan lanjutan:** Tim Dashboard dan Integrasi

## 1. Tujuan Dokumen

Dokumen ini menjelaskan hasil implementasi NLP yang telah diaudit, lokasi keluaran analisis, serta file yang perlu digunakan oleh pengembang dashboard.

Dokumen ini tidak menggantikan file hasil analisis. CSV dan metadata tetap perlu disertakan dalam paket serah-terima.

## 2. Snapshot Data

- Database: `data/news.db`
- Jumlah artikel snapshot: 5.745.
- Cakupan tanggal data sampai 7 Desember 2026.
- Model embedding: `paraphrase-multilingual-MiniLM-L12-v2`.
- Dimensi embedding: 384.

Database dan model merupakan aset lokal. Keduanya tidak perlu dimasukkan ke paket dashboard apabila dashboard hanya membutuhkan hasil CSV yang sudah diproses.

## 3. Hasil BERTopic

Lokasi model:

`models/bertopic_v21_final_20261208_103353`

Lokasi output:

`outputs/bertopic_v21_final_20261208_103353`

Ringkasan:

- 5.740 dokumen unik.
- 89 topik.
- 3.896 artikel terklasifikasi.
- 1.849 outlier.

## 4. Hasil Topic Tracking

Lokasi:

`outputs/topic_tracking_v21_20261208_103944`

File utama:

- `topic_daily_tracking.csv`
- `topic_tracking_summary.csv`

Ringkasan:

- 89 topik.
- 48 tanggal teramati.
- 1.466 baris harian.
- Rentang data 23 Agustus 2026 sampai 7 Desember 2026.

## 5. Hasil Event Tracking V8

Lokasi:

`outputs/event_tracking_v8_20261214_101115`

File utama:

- `event_article_assignments_v8.csv`
- `event_families_v8.csv`
- `event_subevents_v8.csv`
- `event_family_edges_v8.csv`
- `event_subevent_edges_v8.csv`
- `event_related_edges_v8.csv`
- `event_pair_audit_v8.csv`

Ringkasan:

- 1.398 artikel kandidat.
- 117 event family.
- 121 sub-event.
- 500 artikel anggota family.
- 378 artikel dengan sub-event.
- 122 artikel anggota family tanpa sub-event.
- 898 artikel di luar family.

## 6. Integrasi Topic dan Event

Lokasi:

`outputs/integration_v1_20261214_102239`

File utama:

- `integrated_article_assignments.csv`
- `topic_event_summary.csv`
- `event_daily_summary.csv`
- `event_family_summary.csv`
- `event_subevent_summary.csv`
- `integration_metadata.json`

**File yang paling penting untuk dashboard tingkat artikel adalah `integrated_article_assignments.csv`.**

File ini menggabungkan informasi artikel, hasil klasifikasi topik, dan assignment Event Tracking.

## 7. Trend Analysis V2

Lokasi:

`outputs/trend_analysis_v2_20261214_102740`

File utama:

- `topic_trend_daily.csv`
- `topic_trend_summary.csv`
- `trend_analysis_metadata.json`

Gunakan hasil V2 sebagai sumber tren final yang didokumentasikan. Jangan menggunakan hasil pipeline lama sebagai pengganti tanpa pemeriksaan.

## 8. Rekomendasi File untuk Dashboard

Prioritas transfer:

| Prioritas | File | Kegunaan |
|---|---|---|
| Wajib | `integrated_article_assignments.csv` | Data utama artikel |
| Wajib | `topic_trend_daily.csv` | Grafik tren topik harian |
| Wajib | `topic_trend_summary.csv` | Ringkasan tren topik |
| Disarankan | `topic_event_summary.csv` | Ringkasan hubungan topik dan event |
| Disarankan | `event_daily_summary.csv` | Statistik event harian |
| Disarankan | `event_family_summary.csv` | Ringkasan event family |
| Disarankan | `event_subevent_summary.csv` | Ringkasan sub-event |
| Tambahan | `topic_daily_tracking.csv` | Statistik harian topik |
| Tambahan | `topic_tracking_summary.csv` | Ringkasan topic tracking |
| Tambahan | `event_article_assignments_v8.csv` | Detail assignment event |

Sertakan metadata yang tersedia, yaitu integration_metadata.json dan trend_analysis_metadata.json. Metadata khusus Event Tracking V8 tidak tersedia pada folder output yang diperiksa.

## 9. Catatan Penting untuk Dashboard

1. Tampilkan tanggal terakhir data, yaitu 7 Desember 2026 untuk snapshot ini.
2. Jangan memberi label real-time pada snapshot tersebut.
3. Bedakan artikel yang tidak dievaluasi Event Tracking dari artikel yang dipastikan bukan peristiwa.
4. Outlier BERTopic tidak sama dengan artikel tidak valid.
5. `topic_id` dan `event_family_id` merupakan identitas hasil analisis yang berbeda.
6. Jumlah artikel kandidat Event Tracking bukan jumlah seluruh artikel database.
7. Data tren harian memiliki tanggal kosong yang sudah diisi nol pada keluaran Trend Analysis V2.

## 10. Batasan Serah-Terima

Folder `outputs/`, `models/`, database, dan backup tidak seluruhnya disimpan di GitHub.

Karena itu, clone repository saja belum cukup untuk memperoleh semua keluaran eksperimen. Paket serah-terima perlu membawa file CSV dan metadata yang disebutkan pada dokumen ini.

Jangan memindahkan seluruh folder `transfer/`, backup database, atau model embedding ke repository Git hanya untuk kebutuhan dashboard. Gunakan paket keluaran terpilih.

## 11. Status

Implementasi BERTopic V2.1, Topic Tracking, Event Tracking V8, integrasi Topic-Event, dan Trend Analysis V2 telah melalui pemeriksaan konsistensi yang didokumentasikan dalam `docs/progress.md`.

Tahap berikutnya adalah memastikan file keluaran terpilih tersedia di lingkungan Ariyandi dan mengintegrasikannya ke dashboard.
