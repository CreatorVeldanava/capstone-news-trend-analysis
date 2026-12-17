import csv
import sqlite3
from pathlib import Path
from datetime import datetime
from collections import Counter

BASE = Path.cwd()
DB_PATH = BASE / "data" / "news.db"

PARAM_DIR = BASE / "outputs" / "parameter_experiments"
V2_DIR = BASE / "outputs" / "topic_quality_experiments" / "experiment_v2_20261113_104049"

TARGETS = [
    ("main_model", None, 6),
    ("umap_neighbors_10", V2_DIR / "umap_neighbors_10" / "assignments.csv", 12),
    ("umap_neighbors_30", V2_DIR / "umap_neighbors_30" / "assignments.csv", 5),
    ("min_samples_3", V2_DIR / "min_samples_3" / "assignments.csv", 8),
    ("cluster_size_15", V2_DIR / "cluster_size_15" / "assignments.csv", 10),
]

OUTPUT_DIR = (
    BASE / "outputs" / "topic_quality_experiments" /
    f"full_topic_membership_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
)
OUTPUT_DIR.mkdir(parents=True, exist_ok=False)

def read_assignments(path):
    result = {}

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            article_id = int(row["id"])
            topic_id = int(row["topic_id"])
            result[article_id] = topic_id

    return result

db = sqlite3.connect(
    f"file:{DB_PATH.as_posix()}?mode=ro",
    uri=True
)

db.row_factory = sqlite3.Row

articles = {
    row["id"]: dict(row)
    for row in db.execute("""
        SELECT id, source, title, published_at, processed_text
        FROM articles
        WHERE topic_id IS NOT NULL
          AND processed_text IS NOT NULL
          AND TRIM(processed_text) != ''
    """)
}

print("=" * 70)
print("PEMERIKSAAN SELURUH ANGGOTA TOPIK PANGAN / MBG")
print("=" * 70)
print("Artikel referensi:", len(articles))
print("Database: READ ONLY")
print("Folder output:", OUTPUT_DIR)

combined = []

for model, assignment_path, target_topic in TARGETS:
    if model == "main_model":
        assignments = {
            article_id: int(
                db.execute(
                    "SELECT topic_id FROM articles WHERE id = ?",
                    (article_id,)
                ).fetchone()["topic_id"]
            )
            for article_id in articles
        }
    else:
        if not assignment_path.exists():
            raise FileNotFoundError(assignment_path)

        assignments = read_assignments(assignment_path)

    if set(assignments) != set(articles):
        raise ValueError(
            f"ID artikel tidak cocok untuk {model}: "
            f"{len(assignments)} assignment, "
            f"{len(articles)} referensi"
        )

    members = []

    for article_id, topic_id in assignments.items():
        if topic_id == target_topic:
            article = articles[article_id]
            record = {
                "model": model,
                "topic_id": topic_id,
                "topic_article_count": 0,
                "article_id": article_id,
                "source": article["source"],
                "published_at": article["published_at"],
                "title": article["title"],
                "processed_text": article["processed_text"],
            }
            members.append(record)

    count = len(members)

    for record in members:
        record["topic_article_count"] = count

    members.sort(key=lambda x: x["article_id"])
    combined.extend(members)

    output_file = OUTPUT_DIR / f"{model}_topic_{target_topic}.csv"

    if members:
        with output_file.open(
            "w", encoding="utf-8-sig", newline=""
        ) as f:
            writer = csv.DictWriter(
                f, fieldnames=list(members[0].keys())
            )
            writer.writeheader()
            writer.writerows(members)

    print(
        f"{model:20} | topic {target_topic:>2} | "
        f"{count:>3} artikel | {output_file.name}"
    )

combined_file = OUTPUT_DIR / "all_target_topic_members.csv"

if combined:
    with combined_file.open(
        "w", encoding="utf-8-sig", newline=""
    ) as f:
        writer = csv.DictWriter(
            f, fieldnames=list(combined[0].keys())
        )
        writer.writeheader()
        writer.writerows(combined)

summary_file = OUTPUT_DIR / "topic_membership_summary.csv"

with summary_file.open(
    "w", encoding="utf-8-sig", newline=""
) as f:
    writer = csv.writer(f)
    writer.writerow(["model", "topic_id", "article_count"])

    for model, assignment_path, target_topic in TARGETS:
        count = sum(
            1 for row in combined
            if row["model"] == model
            and row["topic_id"] == target_topic
        )
        writer.writerow([model, target_topic, count])

db.close()

print("\n" + "=" * 70)
print("PEMERIKSAAN SELESAI")
print("=" * 70)
print("Total baris gabungan:", len(combined))
print("Folder hasil:", OUTPUT_DIR)
print("Database tidak diubah.")
