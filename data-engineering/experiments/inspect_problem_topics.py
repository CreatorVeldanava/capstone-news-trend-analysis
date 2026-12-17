import sqlite3
from pathlib import Path
from datetime import datetime
import pandas as pd

BASE = Path.cwd()
DB_PATH = BASE / "data" / "news.db"

TARGETS = [
    {
        "model": "experiment_A",
        "path": BASE / "outputs/parameter_experiments/experiment_A/assignments.csv",
        "topic_id": 0,
        "expected": 84,
    },
    {
        "model": "umap_neighbors_30",
        "path": BASE / "outputs/topic_quality_experiments/experiment_v2_20261113_104049/umap_neighbors_30/assignments.csv",
        "topic_id": 1,
        "expected": 56,
    },
    {
        "model": "experiment_B",
        "path": BASE / "outputs/parameter_experiments/experiment_B/assignments.csv",
        "topic_id": 1,
        "expected": 70,
    },
    {
        "model": "experiment_C",
        "path": BASE / "outputs/parameter_experiments/experiment_C/assignments.csv",
        "topic_id": 0,
        "expected": 98,
    },
]

OUTPUT_BASE = BASE / "outputs" / "topic_quality_experiments"
TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
OUTPUT_DIR = OUTPUT_BASE / f"full_topic_audit_{TIMESTAMP}"

def main():
    print("=" * 90)
    print("AUDIT SELURUH ANGGOTA TOPIK BERMASALAH")
    print("=" * 90)

    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database tidak ditemukan: {DB_PATH}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=False)

    # Database dibuka dalam mode READ ONLY.
    db_uri = f"file:{DB_PATH.as_posix()}?mode=ro"
    db = sqlite3.connect(db_uri, uri=True)
    db.row_factory = sqlite3.Row

    try:
        articles = pd.read_sql_query(
            """
            SELECT
                id,
                source,
                title,
                url,
                published_at,
                summary,
                cleaned_text,
                processed_text,
                topic_id,
                topic_name
            FROM articles
            WHERE topic_id IS NOT NULL
              AND processed_text IS NOT NULL
              AND TRIM(processed_text) <> ''
            ORDER BY id
            """,
            db
        )
    finally:
        db.close()

    articles["id"] = pd.to_numeric(
        articles["id"], errors="raise"
    ).astype(int)

    reference_ids = set(articles["id"])

    print(f"\nArtikel referensi database: {len(articles)}")
    print("Database: READ ONLY")

    if len(reference_ids) != 774:
        raise ValueError(
            f"Jumlah artikel referensi bukan 774: {len(reference_ids)}"
        )

    all_results = []
    summary_results = []

    for target in TARGETS:
        model = target["model"]
        path = target["path"]
        topic_id = target["topic_id"]

        print("\n" + "-" * 90)
        print(f"MODEL: {model}")
        print(f"FILE : {path}")
        print(f"TOPIK: {topic_id}")

        if not path.exists():
            raise FileNotFoundError(f"Assignment tidak ditemukan: {path}")

        assignments = pd.read_csv(path)

        required_columns = {"id", "topic_id"}
        if not required_columns.issubset(assignments.columns):
            raise ValueError(
                f"Kolom assignment tidak sesuai: {assignments.columns.tolist()}"
            )

        assignments = assignments[["id", "topic_id"]].copy()
        assignments["id"] = pd.to_numeric(
            assignments["id"], errors="raise"
        ).astype(int)
        assignments["topic_id"] = pd.to_numeric(
            assignments["topic_id"], errors="raise"
        ).astype(int)

        if assignments["id"].duplicated().any():
            raise ValueError(f"Ada ID duplikat pada {model}")

        assignment_ids = set(assignments["id"])

        if assignment_ids != reference_ids:
            missing = sorted(reference_ids - assignment_ids)
            extra = sorted(assignment_ids - reference_ids)

            raise ValueError(
                f"ID tidak sama pada {model}. "
                f"Missing={missing[:10]}, Extra={extra[:10]}"
            )

        selected = assignments[
            assignments["topic_id"] == topic_id
        ].copy()

        result = selected.merge(
            articles,
            on="id",
            how="left",
            validate="one_to_one"
        )

        result.insert(0, "model", model)
        result.insert(1, "selected_topic_id", topic_id)

        expected = target["expected"]
        actual = len(result)

        if actual != expected:
            print(
                f"PERINGATAN: jumlah aktual {actual}, "
                f"jumlah pembanding sebelumnya {expected}"
            )

        output_file = OUTPUT_DIR / f"{model}_topic_{topic_id}.csv"
        result.to_csv(
            output_file,
            index=False,
            encoding="utf-8-sig"
        )

        all_results.append(result)

        summary_results.append({
            "model": model,
            "topic_id": topic_id,
            "article_count": actual,
            "expected_count": expected,
            "unique_article_ids": result["id"].nunique(),
            "empty_title": int(
                result["title"].fillna("").str.strip().eq("").sum()
            ),
            "empty_processed_text": int(
                result["processed_text"].fillna("").str.strip().eq("").sum()
            ),
            "output_file": output_file.name,
        })

        print(f"Jumlah anggota: {actual}")
        print(f"ID unik       : {result['id'].nunique()}")
        print(f"File          : {output_file.name}")

    combined = pd.concat(all_results, ignore_index=True)

    combined_file = OUTPUT_DIR / "all_problem_topic_members.csv"
    combined.to_csv(
        combined_file,
        index=False,
        encoding="utf-8-sig"
    )

    summary = pd.DataFrame(summary_results)
    summary_file = OUTPUT_DIR / "topic_audit_summary.csv"
    summary.to_csv(
        summary_file,
        index=False,
        encoding="utf-8-sig"
    )

    # Ringkasan artikel yang muncul pada beberapa model.
    frequency = (
        combined.groupby("id")
        .agg(
            model_count=("model", "nunique"),
            models=("model", lambda x: "; ".join(sorted(set(x)))),
            title=("title", "first"),
            source=("source", "first"),
        )
        .reset_index()
        .sort_values(
            ["model_count", "id"],
            ascending=[False, True]
        )
    )

    frequency_file = OUTPUT_DIR / "cross_model_article_frequency.csv"
    frequency.to_csv(
        frequency_file,
        index=False,
        encoding="utf-8-sig"
    )

    print("\n" + "=" * 90)
    print("RINGKASAN AUDIT")
    print("=" * 90)
    print(summary.to_string(index=False))

    print(f"\nTotal keanggotaan: {len(combined)}")
    print(f"Artikel unik lintas model: {combined['id'].nunique()}")
    print(
        "Artikel yang muncul pada lebih dari satu model:",
        int((frequency["model_count"] > 1).sum())
    )

    print("\nFILE HASIL:")
    print(OUTPUT_DIR)
    print("\nDatabase tidak diubah.")
    print("Model dan hasil eksperimen lama tidak diubah.")

if __name__ == "__main__":
    main()
