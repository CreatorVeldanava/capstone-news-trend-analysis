import json
from datetime import datetime
from pathlib import Path

import pandas as pd


# ============================================================
# KONFIGURASI
# ============================================================

BASE = Path(__file__).resolve().parents[1]

INPUT_DIR = (
    BASE / "outputs"
    / "bertopic_v21_final_20261208_103353"
)

ASSIGNMENT_PATH = INPUT_DIR / "topic_assignments.csv"

TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")

OUTPUT_DIR = BASE / "outputs" / f"topic_tracking_v21_{TIMESTAMP}"

print("=" * 75)
print("TOPIC TRACKING - BERTopic V2.1 FINAL")
print("=" * 75)

if not ASSIGNMENT_PATH.exists():
    raise FileNotFoundError(
        f"File klasifikasi tidak ditemukan: {ASSIGNMENT_PATH}"
    )

if OUTPUT_DIR.exists():
    raise FileExistsError(
        f"Folder output sudah ada: {OUTPUT_DIR}"
    )

# ============================================================
# 1. MEMBACA HASIL KLASIFIKASI
# ============================================================

print("\n[1/5] Membaca hasil klasifikasi...")

df = pd.read_csv(ASSIGNMENT_PATH)

required_columns = {
    "id",
    "title",
    "published_at",
    "source",
    "topic_id",
    "topic_name",
}

missing = required_columns - set(df.columns)

if missing:
    raise ValueError(f"Kolom tidak ditemukan: {sorted(missing)}")

print(f"Total artikel       : {len(df):,}")
print(f"ID unik             : {df['id'].nunique():,}")

# ============================================================
# 2. NORMALISASI TANGGAL WIB
# ============================================================

print("\n[2/5] Mengolah tanggal publikasi ke WIB...")

df["published_at"] = pd.to_datetime(
    df["published_at"],
    errors="coerce",
    utc=True,
)

invalid_dates = int(df["published_at"].isna().sum())

df = df.dropna(subset=["published_at"]).copy()

df["tanggal"] = (
    df["published_at"]
    .dt.tz_convert("Asia/Jakarta")
    .dt.strftime("%Y-%m-%d")
)

df["topic_id"] = pd.to_numeric(
    df["topic_id"],
    errors="coerce",
)

df = df.dropna(subset=["topic_id"]).copy()
df["topic_id"] = df["topic_id"].astype(int)

# Outlier tidak dihitung sebagai topik.
outlier_count = int((df["topic_id"] == -1).sum())

tracked = df[df["topic_id"] != -1].copy()

if tracked.empty:
    raise RuntimeError("Tidak ada artikel dengan topik valid.")

print(f"Tanggal tidak valid  : {invalid_dates}")
print(f"Artikel outlier      : {outlier_count:,}")
print(f"Artikel dilacak      : {len(tracked):,}")
print(f"Tanggal publikasi    : {tracked['tanggal'].nunique()}")

# ============================================================
# 3. AGREGASI TOPIK PER HARI
# ============================================================

print("\n[3/5] Menghitung aktivitas setiap topik per hari...")

daily = (
    tracked
    .groupby(
        ["tanggal", "topic_id", "topic_name"],
        dropna=False,
    )
    .agg(
        article_count=("id", "count"),
        unique_sources=("source", "nunique"),
        sources=(
            "source",
            lambda x: " | ".join(
                sorted(x.dropna().astype(str).unique())
            ),
        ),
    )
    .reset_index()
)

daily_totals = (
    tracked
    .groupby("tanggal")
    .agg(total_classified_articles=("id", "count"))
    .reset_index()
)

daily = daily.merge(
    daily_totals,
    on="tanggal",
    how="left",
    validate="many_to_one",
)

daily["topic_share_pct"] = (
    daily["article_count"]
    / daily["total_classified_articles"]
    * 100
).round(2)

daily = daily.sort_values(
    ["tanggal", "topic_id"]
).reset_index(drop=True)

# ============================================================
# 4. RINGKASAN EVOLUSI TOPIK
# ============================================================

print("\n[4/5] Membuat ringkasan setiap topik...")

peak = (
    daily
    .sort_values(
        ["article_count", "tanggal"],
        ascending=[False, True],
    )
    .groupby("topic_id")
    .head(1)
    [
        ["topic_id", "tanggal", "article_count"]
    ]
    .rename(
        columns={
            "tanggal": "peak_date",
            "article_count": "peak_article_count",
        }
    )
)

summary = (
    daily
    .groupby(["topic_id", "topic_name"])
    .agg(
        total_articles=("article_count", "sum"),
        active_days=("tanggal", "nunique"),
        first_seen=("tanggal", "min"),
        last_seen=("tanggal", "max"),
        average_articles_per_active_day=(
            "article_count", "mean"
        ),
        unique_sources=("sources", "nunique"),
    )
    .reset_index()
)

# Hitung jumlah sumber unik sebenarnya dari data artikel.
source_summary = (
    tracked
    .groupby("topic_id")["source"]
    .nunique()
    .rename("source_count")
    .reset_index()
)

summary = summary.drop(columns=["unique_sources"]).merge(
    source_summary,
    on="topic_id",
    how="left",
)

summary = summary.merge(
    peak,
    on="topic_id",
    how="left",
)

summary["average_articles_per_active_day"] = (
    summary["average_articles_per_active_day"].round(2)
)

summary = summary.sort_values(
    "total_articles",
    ascending=False,
).reset_index(drop=True)

# ============================================================
# 5. MENYIMPAN HASIL
# ============================================================

print("\n[5/5] Menyimpan hasil Topic Tracking...")

OUTPUT_DIR.mkdir(parents=True, exist_ok=False)

daily_path = OUTPUT_DIR / "topic_daily_tracking.csv"
summary_path = OUTPUT_DIR / "topic_tracking_summary.csv"
metadata_path = OUTPUT_DIR / "topic_tracking_metadata.json"

daily.to_csv(
    daily_path,
    index=False,
    encoding="utf-8-sig",
)

summary.to_csv(
    summary_path,
    index=False,
    encoding="utf-8-sig",
)

metadata = {
    "process": "Topic Tracking",
    "model": "BERTopic V2.1 Final",
    "created_at": TIMESTAMP,
    "timezone": "Asia/Jakarta",
    "input_file": str(ASSIGNMENT_PATH),
    "total_input_articles": int(len(df)),
    "unique_article_ids": int(df["id"].nunique()),
    "invalid_publication_dates": invalid_dates,
    "outlier_articles": outlier_count,
    "tracked_articles": int(len(tracked)),
    "tracked_topics": int(tracked["topic_id"].nunique()),
    "observed_publication_dates": int(
        tracked["tanggal"].nunique()
    ),
    "daily_records": int(len(daily)),
    "date_start": str(tracked["tanggal"].min()),
    "date_end": str(tracked["tanggal"].max()),
    "database_modified": False,
    "model_modified": False,
}

with open(metadata_path, "w", encoding="utf-8") as file:
    json.dump(metadata, file, ensure_ascii=False, indent=2)

# ============================================================
# RINGKASAN TERMINAL
# ============================================================

print("\n" + "=" * 75)
print("HASIL TOPIC TRACKING")
print("=" * 75)

print(f"Artikel dilacak       : {len(tracked):,}")
print(f"Topik dilacak         : {tracked['topic_id'].nunique()}")
print(f"Tanggal teramati      : {tracked['tanggal'].nunique()}")
print(f"Jumlah baris harian   : {len(daily):,}")

print("\n5 TOPIK DENGAN ARTIKEL TERBANYAK:")

print(
    summary[
        [
            "topic_id",
            "topic_name",
            "total_articles",
            "active_days",
            "first_seen",
            "last_seen",
            "peak_date",
            "peak_article_count",
        ]
    ].head(5).to_string(index=False)
)

print("\nFolder output:")
print(OUTPUT_DIR)

print("\nFile yang dibuat:")
print(daily_path)
print(summary_path)
print(metadata_path)

print("\nDatabase tidak diubah.")
print("Model BERTopic tidak diubah.")

print("=" * 75)
print("TOPIC TRACKING SELESAI")
print("=" * 75)
