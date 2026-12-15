from pathlib import Path
from datetime import datetime
import json
import pandas as pd

ROOT = Path(".")
OUTPUTS = ROOT / "outputs"

TOPIC_PATH = OUTPUTS / "bertopic_v21_final_20261208_103353" / "topic_assignments.csv"
EVENT_PATH = OUTPUTS / "event_tracking_v8_20261214_101115" / "event_article_assignments_v8.csv"
TRACKING_PATH = OUTPUTS / "topic_tracking_v21_20261208_103944"

def require_columns(df, columns, label):
    missing = [column for column in columns if column not in df.columns]
    if missing:
        raise ValueError(f"Kolom {label} tidak ditemukan: {missing}")

def main():
    print("=" * 90)
    print("INTEGRASI TOPIC V2.1 + EVENT TRACKING V8")
    print("=" * 90)

    for path in [TOPIC_PATH, EVENT_PATH,
                 TRACKING_PATH / "topic_daily_tracking.csv",
                 TRACKING_PATH / "topic_tracking_summary.csv"]:
        if not path.exists():
            raise FileNotFoundError(f"File tidak ditemukan: {path}")

    topic = pd.read_csv(TOPIC_PATH, low_memory=False)
    event = pd.read_csv(EVENT_PATH, low_memory=False)
    topic_daily = pd.read_csv(
        TRACKING_PATH / "topic_daily_tracking.csv",
        low_memory=False
    )
    topic_summary = pd.read_csv(
        TRACKING_PATH / "topic_tracking_summary.csv",
        low_memory=False
    )

    require_columns(
        topic,
        ["id", "title", "published_at", "source", "topic_id", "topic_name"],
        "Topic V2.1"
    )
    require_columns(
        event,
        ["id", "event_family_id", "subevent_id", "assignment_status"],
        "Event V8"
    )
    require_columns(
        topic_daily,
        ["tanggal", "topic_id", "topic_name", "article_count"],
        "Topic Tracking harian"
    )

    topic["id"] = pd.to_numeric(topic["id"], errors="raise").astype("int64")
    event["id"] = pd.to_numeric(event["id"], errors="raise").astype("int64")

    if topic["id"].duplicated().any():
        raise ValueError("ID duplikat ditemukan pada Topic V2.1.")
    if event["id"].duplicated().any():
        raise ValueError("ID duplikat ditemukan pada Event V8.")

    topic["topic_id"] = pd.to_numeric(topic["topic_id"], errors="coerce")

    event_columns = [
        "id",
        "original_v1_event_id",
        "source_event_family_id",
        "source_subevent_id",
        "event_family_id",
        "subevent_id",
        "assignment_status",
        "curation_status",
        "family_changed",
    ]
    event_columns = [c for c in event_columns if c in event.columns]

    if "topic_id" in event.columns:
        event_columns.append("topic_id")

    event_data = event[event_columns].copy()
    event_data = event_data.rename(columns={"topic_id": "event_topic_id"})

    topic_ids = set(topic["id"])
    event_ids = set(event["id"])
    missing_event_ids = event_ids - topic_ids

    if missing_event_ids:
        raise ValueError(
            f"Ada {len(missing_event_ids)} ID Event yang tidak ditemukan di Topic."
        )

    merged = topic.merge(
        event_data,
        on="id",
        how="left",
        validate="one_to_one",
        indicator=True
    )

    matched = merged["_merge"].eq("both")
    merged["event_tracking_evaluated"] = matched

    if "event_topic_id" in merged.columns:
        mismatch = (
            matched
            & merged["event_topic_id"].notna()
            & merged["topic_id"].notna()
            & (merged["event_topic_id"] != merged["topic_id"])
        )
        mismatch_count = int(mismatch.sum())
        if mismatch_count:
            raise ValueError(
                f"Ditemukan {mismatch_count} ketidaksesuaian topic_id antara Topic dan Event."
            )
        merged = merged.drop(columns=["event_topic_id"])

    merged["topic_status"] = "classified"
    merged.loc[merged["topic_id"].eq(-1), "topic_status"] = "outlier"
    merged.loc[merged["topic_id"].isna(), "topic_status"] = "missing_topic"

    merged["event_status"] = "not_evaluated_by_event_tracking"
    evaluated = merged["event_tracking_evaluated"]

    has_family = merged["event_family_id"].notna()
    has_subevent = merged["subevent_id"].notna()

    merged.loc[
        evaluated & ~has_family,
        "event_status"
    ] = "candidate_without_family"

    merged.loc[
        evaluated & has_family & ~has_subevent,
        "event_status"
    ] = "family_member_without_subevent"

    merged.loc[
        evaluated & has_subevent,
        "event_status"
    ] = "assigned_to_subevent"

    merged = merged.drop(columns=["_merge"])

    # Tanggal agregasi mengikuti zona waktu WIB.
    published = pd.to_datetime(
        merged["published_at"],
        errors="coerce",
        utc=True
    )
    merged["published_at_wib"] = published.dt.tz_convert("Asia/Jakarta")
    merged["tanggal_wib"] = merged["published_at_wib"].dt.strftime("%Y-%m-%d")

    # Ringkasan hubungan topic dan event untuk seluruh artikel.
    topic_event_summary = (
        merged.groupby(["topic_id", "topic_name"], dropna=False)
        .agg(
            total_articles=("id", "nunique"),
            event_tracking_evaluated=("event_tracking_evaluated", "sum"),
            family_articles=("event_family_id", "count"),
            subevent_articles=("subevent_id", "count"),
        )
        .reset_index()
        .sort_values("total_articles", ascending=False)
    )

    # Ringkasan jumlah artikel kandidat, family, dan subevent per hari.
    event_daily_source = merged.loc[matched].copy()
    event_daily_summary = (
        event_daily_source.groupby("tanggal_wib", dropna=False)
        .agg(
            event_candidate_articles=("id", "nunique"),
            family_articles=("event_family_id", "count"),
            subevent_articles=("subevent_id", "count"),
            active_families=("event_family_id", "nunique"),
            active_subevents=("subevent_id", "nunique"),
        )
        .reset_index()
        .rename(columns={"tanggal_wib": "tanggal"})
        .sort_values("tanggal")
    )

    family_summary = (
        merged.loc[merged["event_family_id"].notna()]
        .groupby("event_family_id")
        .agg(
            article_count=("id", "nunique"),
            subevent_count=("subevent_id", "nunique"),
            first_date=("tanggal_wib", "min"),
            last_date=("tanggal_wib", "max"),
            topic_count=("topic_id", "nunique"),
            sources=("source", "nunique"),
        )
        .reset_index()
        .sort_values("article_count", ascending=False)
    )

    subevent_summary = (
        merged.loc[merged["subevent_id"].notna()]
        .groupby(["event_family_id", "subevent_id"])
        .agg(
            article_count=("id", "nunique"),
            first_date=("tanggal_wib", "min"),
            last_date=("tanggal_wib", "max"),
            topic_count=("topic_id", "nunique"),
            sources=("source", "nunique"),
        )
        .reset_index()
        .sort_values(
            ["event_family_id", "article_count"],
            ascending=[True, False]
        )
    )

    # Validasi sebelum menyimpan.
    if len(merged) != len(topic):
        raise ValueError("Jumlah baris hasil integrasi berubah.")
    if merged["id"].nunique() != len(topic):
        raise ValueError("ID artikel hasil integrasi tidak unik.")
    if int(merged["event_tracking_evaluated"].sum()) != len(event):
        raise ValueError("Jumlah artikel Event yang cocok tidak sesuai.")
    if int(merged["event_family_id"].notna().sum()) != 500:
        raise ValueError("Jumlah artikel dengan family tidak sesuai audit V8.")
    if int(merged["subevent_id"].notna().sum()) != 378:
        raise ValueError("Jumlah artikel dengan subevent tidak sesuai audit V8.")
    if int(merged["topic_id"].eq(-1).sum()) != 1849:
        raise ValueError("Jumlah outlier tidak sesuai Topic V2.1.")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = OUTPUTS / f"integration_v1_{timestamp}"
    output_dir.mkdir(parents=True, exist_ok=False)

    merged.to_csv(
        output_dir / "integrated_article_assignments.csv",
        index=False,
        encoding="utf-8-sig"
    )
    topic_event_summary.to_csv(
        output_dir / "topic_event_summary.csv",
        index=False,
        encoding="utf-8-sig"
    )
    event_daily_summary.to_csv(
        output_dir / "event_daily_summary.csv",
        index=False,
        encoding="utf-8-sig"
    )
    family_summary.to_csv(
        output_dir / "event_family_summary.csv",
        index=False,
        encoding="utf-8-sig"
    )
    subevent_summary.to_csv(
        output_dir / "event_subevent_summary.csv",
        index=False,
        encoding="utf-8-sig"
    )

    status_counts = {
        str(key): int(value)
        for key, value in merged["event_status"].value_counts(dropna=False).items()
    }

    metadata = {
        "integration_version": "1.0",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "topic_source": str(TOPIC_PATH),
        "event_source": str(EVENT_PATH),
        "topic_tracking_source": str(TRACKING_PATH),
        "total_articles": int(len(merged)),
        "unique_article_ids": int(merged["id"].nunique()),
        "event_tracking_evaluated": int(matched.sum()),
        "event_ids_missing_from_topic": int(len(missing_event_ids)),
        "topic_outliers": int(merged["topic_id"].eq(-1).sum()),
        "topic_classified": int(merged["topic_id"].ne(-1).sum()),
        "articles_with_family": int(merged["event_family_id"].notna().sum()),
        "articles_with_subevent": int(merged["subevent_id"].notna().sum()),
        "event_families": int(merged["event_family_id"].nunique()),
        "event_subevents": int(merged["subevent_id"].nunique()),
        "event_status_distribution": status_counts,
        "topic_daily_rows_source": int(len(topic_daily)),
        "topic_daily_articles_source": int(topic_daily["article_count"].sum()),
        "topic_summary_articles_source": int(topic_summary["total_articles"].sum()),
        "database_modified": False,
        "models_modified": False,
        "previous_outputs_modified": False,
    }

    (output_dir / "integration_metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    print("\nINTEGRASI BERHASIL")
    print("-" * 90)
    print("Folder output:", output_dir)
    print("Total artikel:", len(merged))
    print("ID unik:", merged["id"].nunique())
    print("Topic outlier:", int(merged["topic_id"].eq(-1).sum()))
    print("Topic classified:", int(merged["topic_id"].ne(-1).sum()))
    print("Dievaluasi Event Tracking:", int(matched.sum()))
    print("Artikel memiliki family:", int(merged["event_family_id"].notna().sum()))
    print("Artikel memiliki subevent:", int(merged["subevent_id"].notna().sum()))
    print("Jumlah family:", merged["event_family_id"].nunique())
    print("Jumlah subevent:", merged["subevent_id"].nunique())

    print("\nDistribusi status event:")
    print(merged["event_status"].value_counts(dropna=False).to_string())

    print("\nFile yang dibuat:")
    for path in sorted(output_dir.iterdir()):
        print(f"- {path.name} ({path.stat().st_size:,} bytes)")

    print("\nVALIDASI SELESAI - DATABASE DAN MODEL TIDAK DIUBAH")

if __name__ == "__main__":
    main()
