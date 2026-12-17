import csv
import json
import math
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path

from gensim.corpora import Dictionary
from gensim.models import CoherenceModel


BASE = Path.cwd()
DB_PATH = BASE / "data" / "news.db"
OUTPUT_ROOT = BASE / "outputs" / "topic_quality_experiments"

EXPECTED_DOCS = 774
TOP_N_WORDS = 10
MAX_SAMPLE_PER_TOPIC = 10

V2_ROOT = (
    BASE / "outputs"
    / "topic_quality_experiments"
    / "experiment_v2_20261113_104049"
)

MODEL_FILES = {
    "experiment_A": (
        BASE / "outputs" / "parameter_experiments"
        / "experiment_A" / "assignments.csv"
    ),
    "experiment_B": (
        BASE / "outputs" / "parameter_experiments"
        / "experiment_B" / "assignments.csv"
    ),
    "experiment_C": (
        BASE / "outputs" / "parameter_experiments"
        / "experiment_C" / "assignments.csv"
    ),
    "baseline_like": V2_ROOT / "baseline_like" / "assignments.csv",
    "umap_neighbors_10": (
        V2_ROOT / "umap_neighbors_10" / "assignments.csv"
    ),
    "umap_neighbors_30": (
        V2_ROOT / "umap_neighbors_30" / "assignments.csv"
    ),
    "cluster_size_10": (
        V2_ROOT / "cluster_size_10" / "assignments.csv"
    ),
    "cluster_size_15": (
        V2_ROOT / "cluster_size_15" / "assignments.csv"
    ),
    "min_samples_3": V2_ROOT / "min_samples_3" / "assignments.csv",
    "min_samples_10": V2_ROOT / "min_samples_10" / "assignments.csv",
}


def load_reference_data():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database tidak ditemukan: {DB_PATH}")

    connection = sqlite3.connect(
        f"file:{DB_PATH.as_posix()}?mode=ro",
        uri=True
    )

    try:
        rows = connection.execute("""
            SELECT
                id,
                source,
                title,
                published_at,
                processed_text,
                topic_id
            FROM articles
            WHERE topic_id IS NOT NULL
              AND processed_text IS NOT NULL
              AND TRIM(processed_text) != ''
            ORDER BY id
        """).fetchall()
    finally:
        connection.close()

    if len(rows) != EXPECTED_DOCS:
        raise ValueError(
            f"Jumlah artikel referensi {len(rows)}, "
            f"seharusnya {EXPECTED_DOCS}. Evaluasi dihentikan."
        )

    articles = {}

    for row in rows:
        article_id, source, title, published_at, processed_text, topic_id = row

        articles[int(article_id)] = {
            "id": int(article_id),
            "source": source or "",
            "title": title or "",
            "published_at": published_at or "",
            "processed_text": processed_text.strip(),
        }

    return articles, rows


def load_assignments(path):
    if not path.exists():
        raise FileNotFoundError(f"File eksperimen tidak ditemukan: {path}")

    assignments = {}

    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)

        required = {"id", "topic_id"}
        if not required.issubset(set(reader.fieldnames or [])):
            raise ValueError(
                f"Kolom CSV tidak sesuai pada {path}. "
                f"Kolom ditemukan: {reader.fieldnames}"
            )

        for row in reader:
            article_id = int(row["id"])
            topic_id = int(row["topic_id"])

            if article_id in assignments:
                raise ValueError(
                    f"ID artikel duplikat {article_id} pada {path}"
                )

            assignments[article_id] = topic_id

    return assignments


def build_tokenized_corpus(articles):
    ordered_ids = sorted(articles)

    tokenized_docs = [
        articles[article_id]["processed_text"].lower().split()
        for article_id in ordered_ids
    ]

    dictionary = Dictionary(tokenized_docs)

    return ordered_ids, tokenized_docs, dictionary


def calculate_topic_keywords(topic_ids, assignments, articles):
    keywords_by_topic = {}

    for topic_id in topic_ids:
        if topic_id == -1:
            continue

        counter = Counter()

        for article_id, assigned_topic in assignments.items():
            if assigned_topic != topic_id:
                continue

            tokens = articles[article_id]["processed_text"].lower().split()
            counter.update(tokens)

        keywords = [
            word for word, count in counter.most_common(TOP_N_WORDS)
        ]

        keywords_by_topic[topic_id] = keywords

    return keywords_by_topic


def calculate_coherence(keywords_by_topic, tokenized_docs, dictionary):
    valid_topics = []
    valid_topic_ids = []

    for topic_id, words in keywords_by_topic.items():
        words = [word for word in words if word in dictionary.token2id]

        if len(words) >= 2:
            valid_topics.append(words)
            valid_topic_ids.append(topic_id)

    scores = {topic_id: None for topic_id in keywords_by_topic}
    error = None

    if not valid_topics:
        return scores, error

    try:
        model = CoherenceModel(
            topics=valid_topics,
            texts=tokenized_docs,
            dictionary=dictionary,
            coherence="c_v",
            processes=1
        )

        values = model.get_coherence_per_topic()

        for topic_id, value in zip(valid_topic_ids, values):
            value = float(value)
            scores[topic_id] = value if math.isfinite(value) else None

    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"

    return scores, error


def select_even_samples(rows, limit):
    if len(rows) <= limit:
        return rows

    if limit <= 1:
        return [rows[0]]

    indexes = [
        round(i * (len(rows) - 1) / (limit - 1))
        for i in range(limit)
    ]

    return [rows[index] for index in indexes]


def write_csv(path, fieldnames, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main():
    print("=" * 65)
    print("EVALUASI GABUNGAN 11 MODEL TOPIC MODELING")
    print("=" * 65)

    articles, db_rows = load_reference_data()

    reference_ids = set(articles)
    ordered_ids, tokenized_docs, dictionary = build_tokenized_corpus(articles)

    print(f"Artikel referensi : {len(articles)}")
    print(f"Ukuran dictionary : {len(dictionary)}")
    print("Database          : READ ONLY")

    assignments_by_model = {}

    # Model utama dibaca langsung dari database.
    assignments_by_model["main_model"] = {
        int(row[0]): int(row[5])
        for row in db_rows
    }

    # Muat sepuluh hasil eksperimen.
    for model_name, path in MODEL_FILES.items():
        print(f"\nMemeriksa {model_name} ...")

        assignments = load_assignments(path)

        if len(assignments) != EXPECTED_DOCS:
            raise ValueError(
                f"{model_name}: jumlah baris {len(assignments)}, "
                f"seharusnya {EXPECTED_DOCS}."
            )

        if set(assignments) != reference_ids:
            missing = sorted(reference_ids - set(assignments))
            extra = sorted(set(assignments) - reference_ids)

            raise ValueError(
                f"ID artikel tidak cocok pada {model_name}.\n"
                f"ID hilang: {missing[:10]}\n"
                f"ID tambahan: {extra[:10]}"
            )

        assignments_by_model[model_name] = assignments
        print(f"  Valid: {len(assignments)} ID cocok.")

    # Validasi main_model.
    if set(assignments_by_model["main_model"]) != reference_ids:
        raise ValueError("ID main_model tidak cocok dengan referensi.")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    output_dir = OUTPUT_ROOT / f"final_comparison_774_{timestamp}"
    output_dir.mkdir(parents=True, exist_ok=False)

    summary_rows = []
    topic_quality_rows = []
    audit_rows = []

    print("\n" + "=" * 65)
    print("MENGHITUNG METRIK SETIAP MODEL")
    print("=" * 65)

    for model_name, assignments in assignments_by_model.items():
        print(f"\nMemproses: {model_name}")

        topic_ids = sorted({
            topic_id
            for topic_id in assignments.values()
            if topic_id != -1
        })

        outlier_count = sum(
            1 for topic_id in assignments.values()
            if topic_id == -1
        )

        assigned_count = EXPECTED_DOCS - outlier_count
        coverage = assigned_count / EXPECTED_DOCS * 100

        keywords_by_topic = calculate_topic_keywords(
            topic_ids,
            assignments,
            articles
        )

        coherence_scores, coherence_error = calculate_coherence(
            keywords_by_topic,
            tokenized_docs,
            dictionary
        )

        all_keywords = []
        for words in keywords_by_topic.values():
            all_keywords.extend(words)

        topic_diversity = (
            len(set(all_keywords)) / len(all_keywords)
            if all_keywords else 0.0
        )

        valid_coherence = [
            score for score in coherence_scores.values()
            if score is not None
        ]

        mean_coherence = (
            sum(valid_coherence) / len(valid_coherence)
            if valid_coherence else None
        )

        for topic_id in topic_ids:
            member_ids = [
                article_id
                for article_id, assigned_topic in assignments.items()
                if assigned_topic == topic_id
            ]

            member_rows = [
                (
                    articles[article_id]["published_at"],
                    article_id,
                    articles[article_id]["source"],
                    articles[article_id]["title"]
                )
                for article_id in member_ids
            ]

            member_rows.sort(key=lambda item: (item[0], item[1]))

            keywords = keywords_by_topic.get(topic_id, [])
            coherence = coherence_scores.get(topic_id)

            topic_quality_rows.append({
                "model": model_name,
                "topic_id": topic_id,
                "article_count": len(member_ids),
                "coherence_cv": coherence,
                "top_keywords": ", ".join(keywords),
            })

            samples = select_even_samples(
                member_rows,
                MAX_SAMPLE_PER_TOPIC
            )

            for sample_number, sample in enumerate(samples, start=1):
                published_at, article_id, source, title = sample

                audit_rows.append({
                    "model": model_name,
                    "topic_id": topic_id,
                    "topic_article_count": len(member_ids),
                    "coherence_cv": coherence,
                    "top_keywords": ", ".join(keywords),
                    "sample_number": sample_number,
                    "article_id": article_id,
                    "source": source,
                    "published_at": published_at,
                    "title": title,
                })

        summary_rows.append({
            "model": model_name,
            "document_count": EXPECTED_DOCS,
            "topic_count": len(topic_ids),
            "assigned_articles": assigned_count,
            "outlier_count": outlier_count,
            "coverage_percent": round(coverage, 4),
            "mean_topic_coherence_cv": (
                round(mean_coherence, 6)
                if mean_coherence is not None else None
            ),
            "evaluated_topics_cv": len(valid_coherence),
            "topic_diversity_top10": round(topic_diversity, 6),
            "coherence_error": coherence_error or "",
        })

        print(f"  Jumlah topik     : {len(topic_ids)}")
        print(f"  Artikel terklasifikasi: {assigned_count}")
        print(f"  Outlier          : {outlier_count}")
        print(f"  Coverage         : {coverage:.2f}%")
        print(
            "  Mean C_v         : "
            + (
                f"{mean_coherence:.6f}"
                if mean_coherence is not None else "Tidak tersedia"
            )
        )
        print(f"  Topic diversity  : {topic_diversity:.6f}")

    # Urutkan ringkasan agar mudah dibandingkan.
    summary_rows.sort(key=lambda row: row["model"])

    write_csv(
        output_dir / "model_comparison.csv",
        [
            "model",
            "document_count",
            "topic_count",
            "assigned_articles",
            "outlier_count",
            "coverage_percent",
            "mean_topic_coherence_cv",
            "evaluated_topics_cv",
            "topic_diversity_top10",
            "coherence_error",
        ],
        summary_rows
    )

    write_csv(
        output_dir / "topic_quality.csv",
        [
            "model",
            "topic_id",
            "article_count",
            "coherence_cv",
            "top_keywords",
        ],
        topic_quality_rows
    )

    write_csv(
        output_dir / "topic_audit_sample.csv",
        [
            "model",
            "topic_id",
            "topic_article_count",
            "coherence_cv",
            "top_keywords",
            "sample_number",
            "article_id",
            "source",
            "published_at",
            "title",
        ],
        audit_rows
    )

    metadata = {
        "created_at": datetime.now().isoformat(),
        "reference_documents": EXPECTED_DOCS,
        "models_evaluated": len(assignments_by_model),
        "reference_database": "data/news.db",
        "database_access": "read_only",
        "reference_text": "articles.processed_text",
        "tokenization": "lowercase whitespace split",
        "coherence_metric": "C_v",
        "top_keywords_per_topic": TOP_N_WORDS,
        "audit_samples_per_topic": MAX_SAMPLE_PER_TOPIC,
        "models": [row["model"] for row in summary_rows],
        "limitations": [
            "C_v mengukur koherensi berdasarkan ko-kemunculan kata, "
            "bukan kemurnian semantik setiap dokumen.",
            "Topic diversity mengukur keunikan kata kunci top-10 "
            "antar topik, bukan kualitas pengelompokan dokumen.",
            "Audit sampel judul perlu diperiksa untuk menemukan "
            "topik campuran atau tidak relevan.",
            "main_model menggunakan topic_id yang tersimpan di database."
        ]
    }

    with (output_dir / "evaluation_metadata.json").open(
        "w", encoding="utf-8"
    ) as file:
        json.dump(metadata, file, indent=4, ensure_ascii=False)

    print("\n" + "=" * 65)
    print("EVALUASI SELESAI")
    print("=" * 65)
    print(f"Jumlah model : {len(summary_rows)}")
    print(f"Folder hasil : {output_dir}")
    print("\nFile yang dibuat:")
    print("- model_comparison.csv")
    print("- topic_quality.csv")
    print("- topic_audit_sample.csv")
    print("- evaluation_metadata.json")

    print("\nRINGKASAN PERBANDINGAN")
    print(
        f"{'MODEL':<23} {'TOPIK':>7} {'OUTLIER':>9} "
        f"{'COVERAGE':>10} {'C_v':>10}"
    )

    for row in summary_rows:
        cv = row["mean_topic_coherence_cv"]
        cv_text = f"{cv:.4f}" if cv is not None else "N/A"

        print(
            f"{row['model']:<23} "
            f"{row['topic_count']:>7} "
            f"{row['outlier_count']:>9} "
            f"{row['coverage_percent']:>9.2f}% "
            f"{cv_text:>10}"
        )


if __name__ == "__main__":
    main()
