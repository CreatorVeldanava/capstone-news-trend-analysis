import csv
import json
import sqlite3
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from gensim.corpora import Dictionary
from gensim.models import CoherenceModel
from sklearn.feature_extraction.text import CountVectorizer


BASE_DIR = Path(__file__).resolve().parents[2]
DB_PATH = BASE_DIR / "data" / "news.db"
EXPERIMENT_DIR = BASE_DIR / "outputs" / "parameter_experiments"

EXPERIMENTS = {
    "experiment_A": EXPERIMENT_DIR / "experiment_A" / "assignments.csv",
    "experiment_B": EXPERIMENT_DIR / "experiment_B" / "assignments.csv",
    "experiment_C": EXPERIMENT_DIR / "experiment_C" / "assignments.csv",
}

TOP_N_WORDS = 10
SAMPLE_PER_TOPIC = 10


def load_database():
    with sqlite3.connect(DB_PATH) as connection:
        rows = connection.execute("""
            SELECT id, source, title, published_at,
                   processed_text, topic_id
            FROM articles
            WHERE topic_id IS NOT NULL
              AND processed_text IS NOT NULL
              AND TRIM(processed_text) != ''
            ORDER BY id
        """).fetchall()

    data = {}

    for article_id, source, title, published_at, text, topic_id in rows:
        data[str(article_id)] = {
            "source": source or "",
            "title": title or "",
            "published_at": published_at or "",
            "text": text.strip(),
            "topic_id": int(topic_id),
        }

    return data


def load_assignments(path):
    assignments = {}

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            article_id = str(row["id"])
            topic_id = int(row["topic_id"])

            if article_id in assignments:
                raise ValueError(
                    f"ID duplikat {article_id} pada {path}"
                )

            assignments[article_id] = topic_id

    return assignments


def evenly_spaced(items, limit):
    items = sorted(
        items,
        key=lambda item: (
            item["published_at"],
            item["title"],
        )
    )

    if len(items) <= limit:
        return items

    if limit <= 1:
        return [items[-1]]

    indices = [
        round(i * (len(items) - 1) / (limit - 1))
        for i in range(limit)
    ]

    return [items[index] for index in indices]


def main():
    print("=" * 70)
    print("EVALUASI PARAMETER BERTOPIC - KORPUS BERSAMA 774 ARTIKEL")
    print("=" * 70)

    database = load_database()
    main_assignments = {
        article_id: item["topic_id"]
        for article_id, item in database.items()
    }

    all_assignments = {
        "main_model": main_assignments,
    }

    for name, path in EXPERIMENTS.items():
        if not path.exists():
            raise FileNotFoundError(
                f"Assignments tidak ditemukan: {path}"
            )

        all_assignments[name] = load_assignments(path)

    reference_ids = set(main_assignments)

    print(f"\nArtikel main_model di database: {len(reference_ids)}")

    for name, assignments in all_assignments.items():
        ids = set(assignments)

        print(
            f"{name:16} | "
            f"Artikel: {len(ids)} | "
            f"ID unik: {len(ids)}"
        )

        if ids != reference_ids:
            missing = reference_ids - ids
            extra = ids - reference_ids

            raise ValueError(
                f"ID artikel tidak identik pada {name}. "
                f"Missing={len(missing)}, Extra={len(extra)}. "
                "Evaluasi dihentikan agar hasil tidak bias."
            )

    print("\nVALIDASI ID: SEMUA MODEL MENGGUNAKAN ID YANG SAMA.")

    documents = {
        article_id: database[article_id]["text"].split()
        for article_id in sorted(reference_ids)
    }

    if len(documents) != 774:
        raise ValueError(
            f"Jumlah korpus bukan 774, melainkan {len(documents)}. "
            "Periksa kesesuaian data sebelum melanjutkan."
        )

    texts = list(documents.values())

    dictionary = Dictionary(texts)
    dictionary.filter_extremes(
        no_below=2,
        no_above=0.95,
        keep_n=10000,
    )

    vectorizer = CountVectorizer(
        tokenizer=str.split,
        token_pattern=None,
        lowercase=False,
        min_df=2,
        max_df=0.95,
        max_features=10000,
    )

    matrix = vectorizer.fit_transform([
        " ".join(words) for words in texts
    ])

    feature_names = vectorizer.get_feature_names_out()

    id_to_index = {
        article_id: index
        for index, article_id in enumerate(documents)
    }

    summaries = []
    topic_results = []
    audit_results = []

    for model_name, assignments in all_assignments.items():
        print(f"\n{'=' * 60}")
        print(f"MENGEVALUASI: {model_name}")
        print("=" * 60)

        grouped = defaultdict(list)

        for article_id, topic_id in assignments.items():
            if topic_id != -1:
                grouped[topic_id].append(article_id)

        topic_word_lists = []
        topic_metadata = []
        model_topic_results = []
        all_topic_words = []

        for topic_id in sorted(grouped):
            article_ids = grouped[topic_id]
            indices = [
                id_to_index[article_id]
                for article_id in article_ids
            ]

            counts = matrix[indices].sum(axis=0).A1
            ranked = counts.argsort()[::-1]

            words = [
                feature_names[index]
                for index in ranked
                if counts[index] > 0
                and feature_names[index] in dictionary.token2id
            ][:TOP_N_WORDS]

            if len(words) < 2:
                continue

            topic_word_lists.append(words)
            topic_metadata.append((topic_id, article_ids, words))
            all_topic_words.extend(words)

        if not topic_word_lists:
            raise ValueError(
                f"Tidak ada daftar kata valid pada {model_name}"
            )

        coherence = CoherenceModel(
            topics=topic_word_lists,
            texts=texts,
            dictionary=dictionary,
            coherence="c_v",
            processes=1,
        )

        per_topic_scores = coherence.get_coherence_per_topic()
        overall_coherence = coherence.get_coherence()

        for (topic_id, article_ids, words), score in zip(
            topic_metadata, per_topic_scores
        ):
            score = float(score)

            model_topic_results.append({
                "model": model_name,
                "topic_id": topic_id,
                "article_count": len(article_ids),
                "coherence_cv": round(score, 4),
                "keywords": ", ".join(words),
            })

            topic_results.append(model_topic_results[-1])

            articles = [
                database[article_id]
                for article_id in article_ids
            ]

            for item in evenly_spaced(articles, SAMPLE_PER_TOPIC):
                audit_results.append({
                    "model": model_name,
                    "topic_id": topic_id,
                    "topic_article_count": len(article_ids),
                    "source": item["source"],
                    "published_at": item["published_at"],
                    "title": item["title"],
                    "keywords": ", ".join(words),
                    "coherence_cv": round(score, 4),
                })

        outliers = sum(
            1 for topic_id in assignments.values()
            if topic_id == -1
        )

        assigned_articles = len(assignments) - outliers
        total_keyword_slots = len(all_topic_words)
        diversity = (
            len(set(all_topic_words)) / total_keyword_slots
            if total_keyword_slots else 0
        )

        topic_scores = [
            item["coherence_cv"] for item in model_topic_results
        ]

        summary = {
            "model": model_name,
            "documents": len(assignments),
            "normal_topics": len(grouped),
            "outliers": outliers,
            "outlier_percentage": round(
                outliers / len(assignments) * 100, 2
            ),
            "assigned_articles": assigned_articles,
            "coverage_percentage": round(
                assigned_articles / len(assignments) * 100, 2
            ),
            "overall_coherence_cv": round(
                float(overall_coherence), 4
            ),
            "mean_topic_coherence_cv": round(
                sum(topic_scores) / len(topic_scores), 4
            ),
            "minimum_topic_coherence_cv": round(
                min(topic_scores), 4
            ),
            "maximum_topic_coherence_cv": round(
                max(topic_scores), 4
            ),
            "topic_diversity": round(diversity, 4),
            "evaluated_topics": len(model_topic_results),
        }

        summaries.append(summary)

        print(f"Jumlah topik       : {summary['normal_topics']}")
        print(f"Artikel terkelompok: {assigned_articles}")
        print(f"Outlier            : {outliers}")
        print(f"Coverage           : {summary['coverage_percentage']}%")
        print(f"Coherence C_v      : {summary['overall_coherence_cv']}")
        print(f"Rata-rata C_v topik: {summary['mean_topic_coherence_cv']}")
        print(f"Topic diversity    : {summary['topic_diversity']}")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = (
        EXPERIMENT_DIR
        / f"coherence_comparison_774_{timestamp}"
    )
    output_dir.mkdir(parents=True, exist_ok=False)

    summary_path = output_dir / "summary.json"
    topics_path = output_dir / "topic_quality.csv"
    audit_path = output_dir / "topic_audit_sample.csv"

    summary_path.write_text(
        json.dumps(summaries, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    with topics_path.open(
        "w", newline="", encoding="utf-8-sig"
    ) as file:
        fields = [
            "model",
            "topic_id",
            "article_count",
            "coherence_cv",
            "keywords",
        ]
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(topic_results)

    with audit_path.open(
        "w", newline="", encoding="utf-8-sig"
    ) as file:
        fields = [
            "model",
            "topic_id",
            "topic_article_count",
            "source",
            "published_at",
            "title",
            "keywords",
            "coherence_cv",
        ]
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(audit_results)

    print("\n" + "=" * 70)
    print("EVALUASI SELESAI")
    print("=" * 70)

    print(
        f"{'MODEL':16} | {'TOPIK':>5} | {'OUTLIER':>7} | "
        f"{'C_V':>7} | {'DIVERSITY':>9}"
    )

    for result in summaries:
        print(
            f"{result['model']:16} | "
            f"{result['normal_topics']:5} | "
            f"{result['outliers']:7} | "
            f"{result['overall_coherence_cv']:7.4f} | "
            f"{result['topic_diversity']:9.4f}"
        )

    print(f"\nFolder hasil: {output_dir}")
    print(f"Ringkasan   : {summary_path}")
    print(f"Kualitas    : {topics_path}")
    print(f"Audit judul : {audit_path}")


if __name__ == "__main__":
    main()
