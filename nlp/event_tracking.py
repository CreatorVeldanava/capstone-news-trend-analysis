import json
import math
from datetime import datetime
from pathlib import Path

import pandas as pd


# ============================================================
# KONFIGURASI
# ============================================================

BASE = Path(__file__).resolve().parents[1]

ASSIGNMENT_DIR = (
    BASE / "outputs"
    / "bertopic_v21_final_20261208_103353"
)

TRACKING_DIR = (
    BASE / "outputs"
    / "topic_tracking_v21_20261208_103944"
)

ASSIGNMENT_PATH = ASSIGNMENT_DIR / "topic_assignments.csv"
DAILY_PATH = TRACKING_DIR / "topic_daily_tracking.csv"

TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT_DIR = BASE / "outputs" / f"event_tracking_v1_{TIMESTAMP}"

print("=" * 75)
print("EVENT TRACKING V1 - TOPIC BURST DETECTION")
print("=" * 75)

for path in [ASSIGNMENT_PATH, DAILY_PATH]:
    if not path.exists():
        raise FileNotFoundError(f"File tidak ditemukan: {path}")

if OUTPUT_DIR.exists():
    raise FileExistsError(f"Folder output sudah ada: {OUTPUT_DIR}")


# ============================================================
# 1. MEMBACA DATA
# ============================================================

print("\n[1/6] Membaca hasil Topic Tracking...")

articles = pd.read_csv(ASSIGNMENT_PATH)
daily = pd.read_csv(DAILY_PATH)

required = {
    "id", "title", "published_at", "source",
    "topic_id", "topic_name"
}

missing = required - set(articles.columns)

if missing:
    raise ValueError(f"Kolom assignment tidak lengkap: {sorted(missing)}")

required_daily = {
    "tanggal", "topic_id", "topic_name", "article_count",
    "total_classified_articles"
}

missing_daily = required_daily - set(daily.columns)

if missing_daily:
    raise ValueError(f"Kolom daily tidak lengkap: {sorted(missing_daily)}")

articles["topic_id"] = pd.to_numeric(
    articles["topic_id"], errors="coerce"
)

articles = articles.dropna(subset=["topic_id"]).copy()
articles["topic_id"] = articles["topic_id"].astype(int)

articles = articles[articles["topic_id"] != -1].copy()

articles["published_at"] = pd.to_datetime(
    articles["published_at"],
    errors="coerce",
    utc=True,
)

articles = articles.dropna(subset=["published_at"]).copy()

articles["tanggal"] = (
    articles["published_at"]
    .dt.tz_convert("Asia/Jakarta")
    .dt.strftime("%Y-%m-%d")
)

daily["tanggal"] = pd.to_datetime(
    daily["tanggal"], errors="raise"
).dt.strftime("%Y-%m-%d")

daily["topic_id"] = daily["topic_id"].astype(int)

observed_dates = sorted(daily["tanggal"].unique())
topic_ids = sorted(daily["topic_id"].unique())

if not observed_dates or not topic_ids:
    raise RuntimeError("Data tanggal atau topik kosong.")

print(f"Artikel terklasifikasi : {len(articles):,}")
print(f"Topik                  : {len(topic_ids)}")
print(f"Tanggal pengumpulan    : {len(observed_dates)}")


# ============================================================
# 2. MENYIAPKAN DATA HARIAN
# ============================================================

print("\n[2/6] Menyiapkan aktivitas harian setiap topik...")

date_index = pd.Index(observed_dates, name="tanggal")

daily_counts = (
    daily.pivot_table(
        index="tanggal",
        columns="topic_id",
        values="article_count",
        aggfunc="sum",
        fill_value=0,
    )
    .reindex(index=date_index, columns=topic_ids, fill_value=0)
)

# Hanya tanggal yang benar-benar memiliki artikel terklasifikasi
# yang masuk ke baseline. Hari tanpa data tidak dibuat sebagai nol.

print(f"Matriks aktivitas: {daily_counts.shape[0]} x {daily_counts.shape[1]}")


# ============================================================
# 3. MENGHITUNG AMBANG LONJAKAN
# ============================================================

print("\n[3/6] Menghitung ambang lonjakan per topik...")

threshold_records = []
spike_records = []

for topic_id in topic_ids:
    values = daily_counts[topic_id].astype(float)

    median_value = float(values.median())
    mad = float((values - median_value).abs().median())
    q90 = float(values.quantile(0.90))

    robust_threshold = median_value + (3 * 1.4826 * mad)

    threshold = max(
        5,
        math.ceil(q90),
        math.ceil(robust_threshold),
    )

    topic_name = (
        daily.loc[daily["topic_id"] == topic_id, "topic_name"]
        .iloc[0]
    )

    threshold_records.append({
        "topic_id": int(topic_id),
        "topic_name": str(topic_name),
        "median_daily": round(median_value, 2),
        "mad": round(mad, 2),
        "percentile_90": round(q90, 2),
        "burst_threshold": threshold,
    })

    for date, count in values.items():
        is_spike = int(count) >= threshold

        spike_records.append({
            "tanggal": date,
            "topic_id": int(topic_id),
            "topic_name": str(topic_name),
            "article_count": int(count),
            "burst_threshold": threshold,
            "is_spike": bool(is_spike),
        })

threshold_df = pd.DataFrame(threshold_records)
detection_daily = pd.DataFrame(spike_records)

spike_days = detection_daily[
    detection_daily["is_spike"]
].copy()

print(f"Ambang topik dihitung : {len(threshold_df)}")
print(f"Hari lonjakan ditemukan: {len(spike_days)}")


# ============================================================
# 4. MENGGABUNGKAN HARI LONJAKAN MENJADI KANDIDAT EVENT
# ============================================================

print("\n[4/6] Mengelompokkan kandidat event...")

event_records = []
event_article_records = []

for topic_id in topic_ids:
    topic_spikes = (
        spike_days[spike_days["topic_id"] == topic_id]
        .sort_values("tanggal")
        .copy()
    )

    if topic_spikes.empty:
        continue

    topic_spikes["date_obj"] = pd.to_datetime(
        topic_spikes["tanggal"]
    )

    groups = []
    current_group = []

    for row in topic_spikes.itertuples(index=False):
        if not current_group:
            current_group.append(row)
            continue

        previous_date = pd.to_datetime(
            current_group[-1].tanggal
        )

        current_date = pd.to_datetime(row.tanggal)

        gap = (current_date - previous_date).days

        # Lonjakan dipisah jika berjarak lebih dari 2 hari.
        if gap <= 2:
            current_group.append(row)
        else:
            groups.append(current_group)
            current_group = [row]

    if current_group:
        groups.append(current_group)

    for sequence, group in enumerate(groups, start=1):
        start_date = min(row.tanggal for row in group)
        end_date = max(row.tanggal for row in group)

        event_articles = articles[
            (articles["topic_id"] == topic_id)
            & (articles["tanggal"] >= start_date)
            & (articles["tanggal"] <= end_date)
        ].copy()

        if event_articles.empty:
            continue

        peak_row = max(
            group,
            key=lambda row: row.article_count
        )

        event_id = f"EVT-T{topic_id}-{sequence:03d}"

        sources = sorted(
            event_articles["source"]
            .dropna()
            .astype(str)
            .unique()
            .tolist()
        )

        titles = (
            event_articles["title"]
            .dropna()
            .astype(str)
            .head(10)
            .tolist()
        )

        event_records.append({
            "event_id": event_id,
            "topic_id": int(topic_id),
            "topic_name": str(group[0].topic_name),
            "start_date": start_date,
            "end_date": end_date,
            "spike_days": len(group),
            "total_articles": len(event_articles),
            "peak_date": peak_row.tanggal,
            "peak_article_count": int(peak_row.article_count),
            "sources_count": len(sources),
            "sources": " | ".join(sources),
            "sample_titles": " || ".join(titles),
            "verification_status": "needs_manual_review",
        })

        event_articles["event_id"] = event_id

        event_article_records.append(
            event_articles[
                [
                    "event_id",
                    "id",
                    "tanggal",
                    "published_at",
                    "source",
                    "title",
                    "topic_id",
                    "topic_name",
                ]
            ]
        )

events = pd.DataFrame(event_records)

if event_article_records:
    event_articles_df = pd.concat(
        event_article_records,
        ignore_index=True,
    )
else:
    event_articles_df = pd.DataFrame(
        columns=[
            "event_id", "id", "tanggal", "published_at",
            "source", "title", "topic_id", "topic_name"
        ]
    )

if not events.empty:
    events = events.sort_values(
        ["peak_article_count", "total_articles"],
        ascending=False,
    ).reset_index(drop=True)


# ============================================================
# 5. MENYIMPAN HASIL
# ============================================================

print("\n[5/6] Menyimpan hasil Event Tracking...")

OUTPUT_DIR.mkdir(parents=True, exist_ok=False)

threshold_df.to_csv(
    OUTPUT_DIR / "event_thresholds.csv",
    index=False,
    encoding="utf-8-sig",
)

detection_daily.to_csv(
    OUTPUT_DIR / "event_daily_detection.csv",
    index=False,
    encoding="utf-8-sig",
)

events.to_csv(
    OUTPUT_DIR / "event_candidates.csv",
    index=False,
    encoding="utf-8-sig",
)

event_articles_df.to_csv(
    OUTPUT_DIR / "event_candidate_articles.csv",
    index=False,
    encoding="utf-8-sig",
)

metadata = {
    "process": "Event Tracking V1",
    "method": "Topic daily burst detection",
    "model": "BERTopic V2.1 Final",
    "created_at": TIMESTAMP,
    "timezone": "Asia/Jakarta",
    "threshold_method": (
        "max(5, ceil(P90), "
        "ceil(median + 3 * 1.4826 * MAD))"
    ),
    "event_grouping": (
        "Spike dates on the same topic separated by "
        "at most 2 calendar days are grouped"
    ),
    "total_classified_articles": int(len(articles)),
    "tracked_topics": int(len(topic_ids)),
    "observed_dates": int(len(observed_dates)),
    "spike_days": int(len(spike_days)),
    "candidate_events": int(len(events)),
    "articles_in_candidates": int(len(event_articles_df)),
    "candidate_status": "Needs manual verification",
    "database_modified": False,
    "model_modified": False,
}

with open(
    OUTPUT_DIR / "event_tracking_metadata.json",
    "w",
    encoding="utf-8",
) as file:
    json.dump(metadata, file, ensure_ascii=False, indent=2)


# ============================================================
# 6. RINGKASAN
# ============================================================

print("\n[6/6] Ringkasan hasil...")

print("\n" + "=" * 75)
print("HASIL EVENT TRACKING V1")
print("=" * 75)

print(f"Topik dianalisis       : {len(topic_ids)}")
print(f"Tanggal teramati       : {len(observed_dates)}")
print(f"Hari lonjakan          : {len(spike_days)}")
print(f"Kandidat event         : {len(events)}")
print(f"Artikel dalam kandidat : {len(event_articles_df)}")

if not events.empty:
    print("\n10 KANDIDAT EVENT TERATAS:")

    print(
        events[
            [
                "event_id",
                "topic_id",
                "start_date",
                "end_date",
                "total_articles",
                "peak_date",
                "peak_article_count",
                "sources_count",
            ]
        ].head(10).to_string(index=False)
    )
else:
    print("\nBelum ditemukan kandidat event berdasarkan ambang.")

print("\nFolder output:")
print(OUTPUT_DIR)

print("\nDatabase tidak diubah.")
print("Model BERTopic tidak diubah.")
print("Seluruh kandidat perlu pemeriksaan isi berita.")

print("=" * 75)
print("EVENT TRACKING V1 SELESAI")
print("=" * 75)
