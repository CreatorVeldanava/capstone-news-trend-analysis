import csv
import json
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np
from bertopic import BERTopic
from hdbscan import HDBSCAN
from sentence_transformers import SentenceTransformer
from umap import UMAP


BASE_DIR = Path(__file__).resolve().parents[2]
DB_PATH = BASE_DIR / "data" / "news.db"
OLD_EXPERIMENT_DIR = BASE_DIR / "outputs" / "parameter_experiments"

EMBEDDING_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"
EXPECTED_DOCUMENTS = 774
RANDOM_STATE = 42

# Setiap eksperimen mengubah parameter tertentu.
# Parameter lain dipertahankan agar perbandingan lebih terkontrol.
EXPERIMENTS = [
    {
        "name": "baseline_like",
        "n_neighbors": 15,
        "min_cluster_size": 5,
        "min_samples": 5,
    },
    {
        "name": "umap_neighbors_10",
        "n_neighbors": 10,
        "min_cluster_size": 5,
        "min_samples": 5,
    },
    {
        "name": "umap_neighbors_30",
        "n_neighbors": 30,
        "min_cluster_size": 5,
        "min_samples": 5,
    },
    {
        "name": "cluster_size_10",
        "n_neighbors": 15,
        "min_cluster_size": 10,
        "min_samples": 5,
    },
    {
        "name": "cluster_size_15",
        "n_neighbors": 15,
        "min_cluster_size": 15,
        "min_samples": 5,
    },
    {
        "name": "min_samples_3",
        "n_neighbors": 15,
        "min_cluster_size": 10,
        "min_samples": 3,
    },
    {
        "name": "min_samples_10",
        "n_neighbors": 15,
        "min_cluster_size": 10,
        "min_samples": 10,
    },
]


def load_reference_data():
    with sqlite3.connect(DB_PATH) as connection:
        rows = connection.execute("""
            SELECT id, source, title, published_at, processed_text
            FROM articles
            WHERE topic_id IS NOT NULL
              AND processed_text IS NOT NULL
              AND TRIM(processed_text) != ''
            ORDER BY id
        """).fetchall()

    if len(rows) != EXPECTED_DOCUMENTS:
        raise ValueError(
            f"Jumlah artikel baseline bukan {EXPECTED_DOCUMENTS}: "
            f"{len(rows)}. Eksperimen dibatalkan."
        )

    ids = [int(row[0]) for row in rows]
    documents = [row[4].strip() for row in rows]

    metadata = {
        int(row[0]): {
            "source": row[1] or "",
            "title": row[2] or "",
            "published_at": row[3] or "",
        }
        for row in rows
    }

    if len(set(ids)) != EXPECTED_DOCUMENTS:
        raise ValueError("Ditemukan ID artikel duplikat.")

    return ids, documents, metadata


def validate_old_experiment_ids(reference_ids):
    expected = set(reference_ids)

    for name in ["experiment_A", "experiment_B", "experiment_C"]:
        path = OLD_EXPERIMENT_DIR / name / "assignments.csv"

        if not path.exists():
            raise FileNotFoundError(
                f"File pembanding tidak ditemukan: {path}"
            )

        with path.open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.DictReader(file))

        found_ids = [int(row["id"]) for row in rows]

        if len(found_ids) != EXPECTED_DOCUMENTS:
            raise ValueError(
                f"{name}: jumlah assignment bukan 774."
            )

        if len(set(found_ids)) != EXPECTED_DOCUMENTS:
            raise ValueError(
                f"{name}: terdapat ID duplikat."
            )

        if set(found_ids) != expected:
            raise ValueError(
                f"{name}: ID tidak sama dengan baseline."
            )

        print(f"Validasi ID {name}: OK (774 artikel)")


def write_csv(path, headers, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)


def main():
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_root = (
        BASE_DIR
        / "outputs"
        / "topic_quality_experiments"
        / f"experiment_v2_{timestamp}"
    )

    if output_root.exists():
        raise FileExistsError(
            f"Folder output sudah ada: {output_root}"
        )

    ids, documents, metadata = load_reference_data()

    print("=" * 65)
    print("EKSPERIMEN PERBAIKAN KUALITAS TOPIK V2")
    print("=" * 65)
    print(f"Jumlah artikel: {len(documents)}")

    validate_old_experiment_ids(ids)

    print("\nMemuat embedding model...")
    embedding_model = SentenceTransformer(EMBEDDING_MODEL)

    print("\nMenghitung embeddings satu kali...")
    embeddings = embedding_model.encode(
        documents,
        batch_size=32,
        show_progress_bar=True,
        convert_to_numpy=True,
    )

    output_root.mkdir(parents=True, exist_ok=False)
    all_summaries = []

    for config in EXPERIMENTS:
        name = config["name"]

        print("\n" + "=" * 65)
        print(f"EKSPERIMEN: {name}")
        print(json.dumps(config, indent=2))

        umap_model = UMAP(
            n_neighbors=config["n_neighbors"],
            n_components=5,
            min_dist=0.0,
            metric="cosine",
            random_state=RANDOM_STATE,
        )

        hdbscan_model = HDBSCAN(
            min_cluster_size=config["min_cluster_size"],
            min_samples=config["min_samples"],
            metric="euclidean",
            cluster_selection_method="eom",
            prediction_data=True,
        )

        topic_model = BERTopic(
            language="multilingual",
            min_topic_size=config["min_cluster_size"],
            umap_model=umap_model,
            hdbscan_model=hdbscan_model,
            calculate_probabilities=False,
            verbose=True,
        )

        topics, _ = topic_model.fit_transform(
            documents,
            embeddings,
        )

        counts = Counter(int(topic) for topic in topics)
        outliers = counts.get(-1, 0)
        normal_topics = sorted(
            topic for topic in counts if topic != -1
        )
        assigned = len(documents) - outliers

        experiment_dir = output_root / name
        experiment_dir.mkdir(parents=True, exist_ok=False)

        # Simpan penugasan artikel.
        assignment_rows = [
            {"id": article_id, "topic_id": int(topic_id)}
            for article_id, topic_id in zip(ids, topics)
        ]

        write_csv(
            experiment_dir / "assignments.csv",
            ["id", "topic_id"],
            assignment_rows,
        )

        # Simpan kata kunci dan distribusi setiap topik.
        topic_rows = []

        for topic_id in normal_topics:
            keywords = topic_model.get_topic(topic_id) or []

            topic_rows.append({
                "topic_id": topic_id,
                "article_count": counts[topic_id],
                "keywords": ", ".join(
                    word for word, _ in keywords[:15]
                ),
            })

        write_csv(
            experiment_dir / "topic_summary.csv",
            ["topic_id", "article_count", "keywords"],
            topic_rows,
        )

        # Ambil hingga 10 judul yang tersebar pada setiap topik.
        audit_rows = []

        for topic_id in normal_topics:
            member_ids = [
                article_id
                for article_id, assigned_topic in zip(ids, topics)
                if int(assigned_topic) == topic_id
            ]

            member_ids.sort(
                key=lambda article_id: (
                    metadata[article_id]["published_at"],
                    metadata[article_id]["title"],
                )
            )

            sample_indices = np.linspace(
                0,
                len(member_ids) - 1,
                num=min(10, len(member_ids)),
                dtype=int,
            )

            for index in sample_indices:
                article_id = member_ids[int(index)]
                item = metadata[article_id]

                audit_rows.append({
                    "topic_id": topic_id,
                    "article_id": article_id,
                    "source": item["source"],
                    "published_at": item["published_at"],
                    "title": item["title"],
                })

        write_csv(
            experiment_dir / "topic_audit_sample.csv",
            [
                "topic_id",
                "article_id",
                "source",
                "published_at",
                "title",
            ],
            audit_rows,
        )

        summary = {
            "experiment": name,
            "documents": len(documents),
            "normal_topics": len(normal_topics),
            "outliers": outliers,
            "outlier_percentage": round(
                outliers / len(documents) * 100, 2
            ),
            "coverage_percentage": round(
                assigned / len(documents) * 100, 2
            ),
            "embedding_model": EMBEDDING_MODEL,
            "random_state": RANDOM_STATE,
            **config,
        }

        (experiment_dir / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        all_summaries.append(summary)

        print(f"Jumlah topik : {len(normal_topics)}")
        print(f"Outlier      : {outliers}")
        print(f"Cakupan      : {summary['coverage_percentage']}%")
        print(f"Output       : {experiment_dir}")

    (output_root / "experiment_comparison.json").write_text(
        json.dumps(all_summaries, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\n" + "=" * 65)
    print("SEMUA EKSPERIMEN V2 SELESAI")
    print("=" * 65)

    for item in all_summaries:
        print(
            f"{item['experiment']} | "
            f"Topik: {item['normal_topics']} | "
            f"Outlier: {item['outliers']} | "
            f"Cakupan: {item['coverage_percentage']}%"
        )

    print(f"\nFolder hasil: {output_root}")


if __name__ == "__main__":
    main()
