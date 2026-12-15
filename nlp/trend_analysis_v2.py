from pathlib import Path
from datetime import datetime
import json
import pandas as pd

ROOT = Path("outputs")
SOURCE = ROOT / "topic_tracking_v21_20261208_103944"

def main():
    print("=" * 90)
    print("TREND ANALYSIS V2 - BERBASIS TOPIC TRACKING V2.1")
    print("=" * 90)

    daily_path = SOURCE / "topic_daily_tracking.csv"
    summary_path = SOURCE / "topic_tracking_summary.csv"

    for path in [daily_path, summary_path]:
        if not path.exists():
            raise FileNotFoundError(f"File tidak ditemukan: {path}")

    daily = pd.read_csv(daily_path)
    summary = pd.read_csv(summary_path)

    required_daily = [
        "tanggal", "topic_id", "topic_name", "article_count"
    ]
    required_summary = [
        "topic_id", "topic_name", "total_articles",
        "active_days", "first_seen", "last_seen",
        "average_articles_per_active_day", "source_count",
        "peak_date", "peak_article_count"
    ]

    for column in required_daily:
        if column not in daily.columns:
            raise ValueError(f"Kolom daily tidak ditemukan: {column}")

    for column in required_summary:
        if column not in summary.columns:
            raise ValueError(f"Kolom summary tidak ditemukan: {column}")

    daily["tanggal"] = pd.to_datetime(
        daily["tanggal"], errors="coerce"
    )
    daily["topic_id"] = pd.to_numeric(
        daily["topic_id"], errors="raise"
    ).astype(int)
    daily["article_count"] = pd.to_numeric(
        daily["article_count"], errors="raise"
    ).astype(int)

    summary["topic_id"] = pd.to_numeric(
        summary["topic_id"], errors="raise"
    ).astype(int)

    if daily["tanggal"].isna().any():
        raise ValueError("Ada tanggal tidak valid pada Topic Tracking.")

    if daily.duplicated(["tanggal", "topic_id"]).any():
        raise ValueError("Ada kombinasi tanggal dan topic_id duplikat.")

    if daily["topic_id"].eq(-1).any():
        raise ValueError(
            "Topic Tracking sumber seharusnya tidak berisi outlier -1."
        )

    if summary["topic_id"].duplicated().any():
        raise ValueError("Ada topic_id duplikat pada summary.")

    topic_ids = sorted(summary["topic_id"].unique())
    topic_names = (
        summary.drop_duplicates("topic_id")
        .set_index("topic_id")["topic_name"]
        .to_dict()
    )

    date_start = daily["tanggal"].min().normalize()
    date_end = daily["tanggal"].max().normalize()
    all_dates = pd.date_range(date_start, date_end, freq="D")

    # Buat kalender lengkap untuk setiap topik.
    full_index = pd.MultiIndex.from_product(
        [all_dates, topic_ids],
        names=["tanggal", "topic_id"]
    )

    complete = (
        daily.set_index(["tanggal", "topic_id"])["article_count"]
        .reindex(full_index, fill_value=0)
        .rename("article_count")
        .reset_index()
    )

    complete["topic_name"] = complete["topic_id"].map(topic_names)
    complete["total_classified_articles"] = (
        complete.groupby("tanggal")["article_count"].transform("sum")
    )

    complete["topic_share_pct"] = 0.0
    valid_total = complete["total_classified_articles"].gt(0)
    complete.loc[valid_total, "topic_share_pct"] = (
        complete.loc[valid_total, "article_count"]
        / complete.loc[valid_total, "total_classified_articles"]
        * 100
    )

    complete = complete.sort_values(
        ["topic_id", "tanggal"]
    ).reset_index(drop=True)

    complete["rolling_7d_average"] = (
        complete.groupby("topic_id")["article_count"]
        .transform(lambda values: values.rolling(7, min_periods=1).mean())
    )

    # Bandingkan dua periode kalender 7 hari terakhir.
    recent_start = date_end - pd.Timedelta(days=6)
    previous_start = date_end - pd.Timedelta(days=13)
    previous_end = date_end - pd.Timedelta(days=7)

    recent = (
        complete.loc[complete["tanggal"].between(recent_start, date_end)]
        .groupby("topic_id")["article_count"]
        .sum()
        .rename("articles_last_7_days")
    )

    previous = (
        complete.loc[complete["tanggal"].between(previous_start, previous_end)]
        .groupby("topic_id")["article_count"]
        .sum()
        .rename("articles_previous_7_days")
    )

    trend_summary = summary.copy()
    trend_summary = trend_summary.merge(
        recent, on="topic_id", how="left", validate="one_to_one"
    )
    trend_summary = trend_summary.merge(
        previous, on="topic_id", how="left", validate="one_to_one"
    )

    trend_summary["articles_last_7_days"] = (
        trend_summary["articles_last_7_days"].fillna(0).astype(int)
    )
    trend_summary["articles_previous_7_days"] = (
        trend_summary["articles_previous_7_days"].fillna(0).astype(int)
    )

    trend_summary["change_last_7_days_pct"] = pd.NA
    has_previous = trend_summary["articles_previous_7_days"].gt(0)

    trend_summary.loc[has_previous, "change_last_7_days_pct"] = (
        (
            trend_summary.loc[has_previous, "articles_last_7_days"]
            - trend_summary.loc[has_previous, "articles_previous_7_days"]
        )
        / trend_summary.loc[has_previous, "articles_previous_7_days"]
        * 100
    ).round(2)

    trend_summary["trend_window_start"] = recent_start.strftime("%Y-%m-%d")
    trend_summary["trend_window_end"] = date_end.strftime("%Y-%m-%d")

    # Validasi agregasi terhadap hasil Topic Tracking asli.
    source_total = int(daily["article_count"].sum())
    complete_total = int(complete["article_count"].sum())
    summary_total = int(summary["total_articles"].sum())

    if source_total != complete_total:
        raise ValueError("Total artikel berubah saat kalender dilengkapi.")

    if source_total != summary_total:
        raise ValueError("Total daily dan summary Topic Tracking berbeda.")

    if len(topic_ids) != 89:
        raise ValueError(
            f"Jumlah topik tidak sesuai hasil V2.1: {len(topic_ids)}."
        )

    if complete["topic_id"].nunique() != len(topic_ids):
        raise ValueError("Ada topik yang hilang pada kalender lengkap.")

    if complete.duplicated(["tanggal", "topic_id"]).any():
        raise ValueError("Hasil kalender memiliki kombinasi duplikat.")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = ROOT / f"trend_analysis_v2_{timestamp}"
    output_dir.mkdir(parents=True, exist_ok=False)

    complete["tanggal"] = complete["tanggal"].dt.strftime("%Y-%m-%d")

    complete.to_csv(
        output_dir / "topic_trend_daily.csv",
        index=False,
        encoding="utf-8-sig"
    )

    trend_summary.to_csv(
        output_dir / "topic_trend_summary.csv",
        index=False,
        encoding="utf-8-sig"
    )

    metadata = {
        "version": "2.0",
        "source": str(SOURCE),
        "total_classified_articles": source_total,
        "topics": len(topic_ids),
        "observed_dates": int(daily["tanggal"].nunique()),
        "calendar_days": len(all_dates),
        "daily_rows_original": len(daily),
        "daily_rows_complete": len(complete),
        "date_start": date_start.strftime("%Y-%m-%d"),
        "date_end": date_end.strftime("%Y-%m-%d"),
        "recent_window_start": recent_start.strftime("%Y-%m-%d"),
        "recent_window_end": date_end.strftime("%Y-%m-%d"),
        "previous_window_start": previous_start.strftime("%Y-%m-%d"),
        "previous_window_end": previous_end.strftime("%Y-%m-%d"),
        "outliers_included": False,
        "database_modified": False,
        "models_modified": False,
        "previous_outputs_modified": False
    }

    (output_dir / "trend_analysis_metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    print("\nTREND ANALYSIS V2 BERHASIL")
    print("-" * 90)
    print("Folder:", output_dir)
    print("Artikel classified:", source_total)
    print("Topik:", len(topic_ids))
    print("Tanggal pengamatan:", daily["tanggal"].nunique())
    print("Hari kalender lengkap:", len(all_dates))
    print("Baris daily baru:", len(complete))
    print("Periode:", date_start.date(), "sampai", date_end.date())
    print("Periode perbandingan:", previous_start.date(), "sampai", date_end.date())

    print("\nFile dibuat:")
    for path in sorted(output_dir.iterdir()):
        print(f"- {path.name} ({path.stat().st_size:,} bytes)")

    print("\nVALIDASI BERHASIL - DATABASE DAN MODEL TIDAK DIUBAH")

if __name__ == "__main__":
    main()
