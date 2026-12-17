import csv
import json
import sqlite3
from pathlib import Path

from gensim.corpora import Dictionary
from gensim.models import CoherenceModel
from sklearn.feature_extraction.text import CountVectorizer

BASE_DIR = Path(__file__).resolve().parents[2]
DB_PATH = BASE_DIR / "data" / "news.db"

BASE_OUTPUT = BASE_DIR / "outputs" / "preprocessing_experiments"

PROTECTED_FILE = (
    BASE_OUTPUT / "protected_terms_model" / "assignments.csv"
)

TITLE_FILE = (
    BASE_OUTPUT / "title_plus_protected_terms" / "assignments.csv"
)

# Folder baru agar hasil evaluasi sebelumnya tidak tertimpa.
OUTPUT_DIR = BASE_OUTPUT / "coherence_comparison_774"

TOP_N_WORDS = 10


def load_reference_documents(article_ids):
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute("""
            SELECT id, processed_text
            FROM articles
            WHERE processed_text IS NOT NULL
              AND TRIM(processed_text) != ''
            ORDER BY id
        """).fetchall()

    documents = {
        str(article_id): text.split()
        for article_id, text in rows
        if text and text.split()
    }

    return {
        article_id: documents[article_id]
        for article_id in sorted(article_ids)
        if article_id in documents
    }


def load_main_assignments():
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute("""
            SELECT id, topic_id
            FROM articles
            WHERE topic_id IS NOT NULL
            ORDER BY id
        """).fetchall()

    return {
        str(article_id): int(topic_id)
        for article_id, topic_id in rows
    }


def load_experiment(file_path, text_column):
    assignments = {}
    documents = {}

    with file_path.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:
        for row in csv.DictReader(file):
            article_id = str(row["id"])

            if article_id in assignments:
                raise ValueError(
                    f"ID duplikat {article_id} pada {file_path.name}"
                )

            text = (row[text_column] or "").strip()

            assignments[article_id] = int(row["topic_id"])
            documents[article_id] = text.lower().split()

    return assignments, documents


def evaluate_model(
    name,
    assignments,
    model_documents,
    reference_documents,
    vectorizer,
    feature_names,
    dictionary,
):
    grouped = {}

    for article_id, topic_id in assignments.items():
        if topic_id == -1:
            continue

        if article_id not in model_documents:
            continue

        grouped.setdefault(topic_id, []).append(article_id)

    topic_word_lists = []
    topic_counts = []
    topic_results = []

    for topic_id in sorted(grouped):
        article_ids = grouped[topic_id]

        topic_texts = [
            " ".join(model_documents[article_id])
            for article_id in article_ids
        ]

        topic_matrix = vectorizer.transform(topic_texts)
        counts = topic_matrix.sum(axis=0).A1
        ranked_indices = counts.argsort()[::-1]

        words = [
            feature_names[index]
            for index in ranked_indices
            if counts[index] > 0
            and feature_names[index] in dictionary.token2id
        ][:TOP_N_WORDS]

        if not words:
            continue

        topic_word_lists.append(words)
        topic_counts.append(len(article_ids))

        topic_results.append({
            "model": name,
            "topic_id": topic_id,
            "article_count": len(article_ids),
            "keywords": ", ".join(words),
        })

    if not topic_word_lists:
        raise ValueError(f"Tidak ada topik valid: {name}")

    coherence = CoherenceModel(
        topics=topic_word_lists,
        texts=list(reference_documents.values()),
        dictionary=dictionary,
        coherence="c_v",
        processes=1,
    )

    scores = coherence.get_coherence_per_topic()
    overall = coherence.get_coherence()

    for result, score in zip(topic_results, scores):
        result["coherence_cv"] = round(float(score), 4)

    return {
        "model": name,
        "document_count": len(assignments),
        "topic_count": len(topic_word_lists),
        "outlier_count": sum(
            1 for topic_id in assignments.values()
            if topic_id == -1
        ),
        "evaluated_articles": sum(topic_counts),
        "overall_coherence_cv": round(float(overall), 4),
        "topic_results": topic_results,
    }


def main():
    if not DB_PATH.exists():
        raise FileNotFoundError(DB_PATH)

    for path in (PROTECTED_FILE, TITLE_FILE):
        if not path.exists():
            raise FileNotFoundError(path)

    # Memuat assignment ketiga model terlebih dahulu.
    main_assignments = load_main_assignments()

    protected_assignments, protected_documents = load_experiment(
        PROTECTED_FILE,
        "processed_text",
    )

    title_assignments, title_documents = load_experiment(
        TITLE_FILE,
        "document",
    )

    models = [
        (
            "main_model",
            main_assignments,
            None,
        ),
        (
            "protected_terms",
            protected_assignments,
            protected_documents,
        ),
        (
            "title_plus_protected_terms",
            title_assignments,
            title_documents,
        ),
    ]

    # Memastikan ketiga model menggunakan ID yang identik.
    common_ids = set(main_assignments)

    for name, assignments, documents in models:
        if set(assignments) != common_ids:
            raise ValueError(
                f"ID assignment {name} berbeda dari main_model."
            )

        if documents is not None and set(documents) != common_ids:
            raise ValueError(
                f"ID dokumen {name} berbeda dari main_model."
            )

    # Mengambil korpus referensi hanya untuk 774 artikel tersebut.
    reference_documents = load_reference_documents(common_ids)

    if set(reference_documents) != common_ids:
        missing_ids = common_ids - set(reference_documents)

        raise ValueError(
            "Dokumen referensi tidak lengkap. "
            f"Jumlah ID yang hilang: {len(missing_ids)}. "
            f"Contoh: {list(sorted(missing_ids))[:10]}"
        )

    # Main model menggunakan processed_text dari database.
    models[0] = (
        "main_model",
        main_assignments,
        reference_documents,
    )

    dictionary = Dictionary(
        list(reference_documents.values())
    )

    dictionary.filter_extremes(
        no_below=2,
        no_above=0.95,
        keep_n=10000,
    )

    if len(dictionary) == 0:
        raise ValueError("Dictionary referensi kosong.")

    reference_texts = [
        " ".join(words)
        for words in reference_documents.values()
    ]

    vectorizer = CountVectorizer(
        tokenizer=str.split,
        token_pattern=None,
        lowercase=False,
        min_df=2,
        max_df=0.95,
        max_features=10000,
    )

    matrix = vectorizer.fit_transform(reference_texts)
    feature_names = vectorizer.get_feature_names_out()

    results = []
    all_topics = []

    print("=" * 65)
    print("EVALUASI C_V: PERBANDINGAN TIGA MODEL")
    print("=" * 65)
    print("Dokumen referensi :", len(reference_documents))
    print("Ukuran dictionary :", len(dictionary))
    print("Jumlah fitur      :", len(feature_names))
    print("Kesamaan ID       : VALID")

    for name, assignments, documents in models:
        print(f"\nMengevaluasi: {name}")

        result = evaluate_model(
            name,
            assignments,
            documents,
            reference_documents,
            vectorizer,
            feature_names,
            dictionary,
        )

        results.append({
            key: value
            for key, value in result.items()
            if key != "topic_results"
        })

        all_topics.extend(result["topic_results"])

        print("Dokumen            :", result["document_count"])
        print("Jumlah topik       :", result["topic_count"])
        print("Jumlah outlier     :", result["outlier_count"])
        print("Artikel dievaluasi :", result["evaluated_articles"])
        print(
            "Overall C_v        : "
            f"{result['overall_coherence_cv']:.4f}"
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    summary_path = OUTPUT_DIR / "three_model_coherence_summary.json"
    topics_path = OUTPUT_DIR / "three_model_topic_details.csv"

    with summary_path.open("w", encoding="utf-8") as file:
        json.dump(
            results,
            file,
            indent=2,
            ensure_ascii=False,
        )

    with topics_path.open(
        "w", encoding="utf-8-sig", newline=""
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "model",
                "topic_id",
                "article_count",
                "keywords",
                "coherence_cv",
            ],
        )

        writer.writeheader()
        writer.writerows(all_topics)

    print("\n" + "=" * 65)
    print("RINGKASAN PERBANDINGAN")
    print("=" * 65)

    for item in results:
        print(
            f"{item['model']:30} | "
            f"Topik: {item['topic_count']:2} | "
            f"Outlier: {item['outlier_count']:3} | "
            f"C_v: {item['overall_coherence_cv']:.4f}"
        )

    print("\nRingkasan:", summary_path)
    print("Detail   :", topics_path)
    print("\nDatabase dan model utama tidak diubah.")


if __name__ == "__main__":
    main()
