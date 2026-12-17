import csv
import json
import re
from collections import Counter
from pathlib import Path

from bertopic import BERTopic
from sentence_transformers import SentenceTransformer

BASE_DIR = Path(__file__).resolve().parents[2]

INPUT_FILE = (
    BASE_DIR
    / "outputs"
    / "preprocessing_experiments"
    / "protected_terms.csv"
)

OUTPUT_DIR = (
    BASE_DIR
    / "outputs"
    / "preprocessing_experiments"
    / "title_plus_protected_terms"
)

MODEL_DIR = OUTPUT_DIR / "model"

EMBEDDING_MODEL = "paraphrase-multilingual-MiniLM-L12-v2"
MIN_TOPIC_SIZE = 5

PREFIX_PATTERN = re.compile(
    r"^\s*(?:VIDEO|FOTO|INFOGRAFIS|GRAFIS)\s*:\s*",
    re.IGNORECASE,
)


def clean_title(title):
    title = title or ""
    return PREFIX_PATTERN.sub("", title, count=1).strip()


def load_documents():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"File tidak ditemukan: {INPUT_FILE}"
        )

    with INPUT_FILE.open(
        "r", newline="", encoding="utf-8-sig"
    ) as file:
        rows = list(csv.DictReader(file))

    ids = []
    titles = []
    documents = []
    removed_prefix_count = 0

    for row in rows:
        article_id = int(row["id"])
        original_title = row["title"] or ""
        processed_text = (row["processed_text"] or "").strip()

        cleaned_title = clean_title(original_title)

        if PREFIX_PATTERN.match(original_title):
            removed_prefix_count += 1

        # Judul dan isi harus sama-sama tersedia.
        if not cleaned_title or not processed_text:
            continue

        document = f"{cleaned_title}. {processed_text}"

        ids.append(article_id)
        titles.append(cleaned_title)
        documents.append(document)

    if len(ids) != len(set(ids)):
        raise ValueError("Ditemukan ID artikel duplikat.")

    if not documents:
        raise ValueError("Tidak ada dokumen untuk diproses.")

    return ids, titles, documents, removed_prefix_count, len(rows)


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    ids, titles, documents, removed_count, total_rows = load_documents()

    print("=" * 65)
    print("EKSPERIMEN BERTOPIC: TITLE + PROTECTED TERMS")
    print("=" * 65)
    print(f"Total baris CSV       : {total_rows}")
    print(f"Dokumen digunakan     : {len(documents)}")
    print(f"Prefix judul dihapus  : {removed_count}")
    print(f"Embedding             : {EMBEDDING_MODEL}")
    print(f"Min topic size        : {MIN_TOPIC_SIZE}")
    print("Database              : Tidak digunakan")
    print("Model utama           : Tidak diubah")

    print("\nContoh dokumen:")
    print(documents[0][:300])

    print("\nMemuat model embedding...")
    embedding_model = SentenceTransformer(EMBEDDING_MODEL)

    print("\nMenghitung embeddings...")
    embeddings = embedding_model.encode(
        documents,
        show_progress_bar=True,
        convert_to_numpy=True,
    )

    topic_model = BERTopic(
        language="multilingual",
        min_topic_size=MIN_TOPIC_SIZE,
        calculate_probabilities=False,
        verbose=True,
    )

    print("\nMelatih BERTopic...")
    topics, _ = topic_model.fit_transform(
        documents,
        embeddings,
    )

    if len(topics) != len(ids):
        raise RuntimeError(
            "Jumlah prediksi tidak sama dengan jumlah dokumen."
        )

    counts = Counter(int(topic) for topic in topics)

    topic_names = {}

    for _, row in topic_model.get_topic_info().iterrows():
        topic_id = int(row["Topic"])

        if topic_id == -1:
            topic_names[topic_id] = "Outlier"
        else:
            keywords = topic_model.get_topic(topic_id) or []
            topic_names[topic_id] = ", ".join(
                word for word, _ in keywords[:5]
            )

    assignments_path = OUTPUT_DIR / "assignments.csv"

    with assignments_path.open(
        "w", newline="", encoding="utf-8-sig"
    ) as file:
        writer = csv.writer(file)
        writer.writerow([
            "id",
            "title",
            "topic_id",
            "topic_name",
            "document",
        ])

        for article_id, title, topic_id, document in zip(
            ids, titles, topics, documents
        ):
            topic_id = int(topic_id)

            writer.writerow([
                article_id,
                title,
                topic_id,
                topic_names.get(topic_id, "Topik belum bernama"),
                document,
            ])

    print("\nMenyimpan model eksperimen...")
    topic_model.save(
        str(MODEL_DIR),
        serialization="safetensors",
        save_ctfidf=True,
        save_embedding_model=EMBEDDING_MODEL,
    )

    outliers = counts.get(-1, 0)
    normal_topics = sum(
        1 for topic_id in counts if topic_id != -1
    )

    summary = {
        "experiment": "title_plus_protected_terms",
        "preprocessing": "cleaned_title_plus_protected_terms",
        "embedding_model": EMBEDDING_MODEL,
        "min_topic_size": MIN_TOPIC_SIZE,
        "documents": len(documents),
        "removed_title_prefix_count": removed_count,
        "normal_topics": normal_topics,
        "outliers": outliers,
        "outlier_percentage": round(
            outliers / len(documents) * 100, 2
        ),
        "topic_distribution": [
            {
                "topic_id": int(topic_id),
                "article_count": int(count),
                "topic_name": topic_names.get(
                    int(topic_id), "Topik belum bernama"
                ),
            }
            for topic_id, count in sorted(counts.items())
        ],
    }

    summary_path = OUTPUT_DIR / "summary.json"

    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\n" + "=" * 65)
    print("HASIL EKSPERIMEN")
    print("=" * 65)
    print(f"Dokumen              : {len(documents)}")
    print(f"Prefix judul dihapus: {removed_count}")
    print(f"Jumlah topik         : {normal_topics}")
    print(f"Jumlah outlier       : {outliers}")
    print(f"Persentase outlier   : {summary['outlier_percentage']}%")
    print(f"Assignments          : {assignments_path}")
    print(f"Model                : {MODEL_DIR}")
    print(f"Ringkasan            : {summary_path}")
    print("\nDatabase dan model utama tidak diubah.")


if __name__ == "__main__":
    main()
