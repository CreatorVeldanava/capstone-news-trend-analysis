import csv
import json
import sqlite3
from datetime import datetime
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer
from bertopic import BERTopic
from umap import UMAP
from hdbscan import HDBSCAN


BASE_DIR = Path(__file__).resolve().parents[1]

DB_PATH = BASE_DIR / "data" / "news.db"

MODEL_DIR = BASE_DIR / "models" / "bertopic_v2"

EMBEDDING_DIR = (
    BASE_DIR
    / "models"
    / "embedding_model"
    / "paraphrase-multilingual-MiniLM-L12-v2"
)

OUTPUT_BASE = BASE_DIR / "outputs"

MIN_TOPIC_SIZE = 15
BATCH_SIZE = 32


def load_articles():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database tidak ditemukan: {DB_PATH}")

    uri = f"file:{DB_PATH.as_posix()}?mode=ro"

    conn = sqlite3.connect(uri, uri=True)

    try:
        rows = conn.execute("""
            SELECT
                id,
                title,
                published_at,
                source,
                processed_text
            FROM articles
            WHERE processed_text IS NOT NULL
              AND TRIM(processed_text) != ''
            ORDER BY id
        """).fetchall()
    finally:
        conn.close()

    if not rows:
        raise RuntimeError("Tidak ada artikel yang bisa diproses.")

    articles = []

    for row in rows:
        article_id, title, published_at, source, processed_text = row

        articles.append({
            "id": article_id,
            "title": title or "",
            "published_at": published_at or "",
            "source": source or "",
            "text": processed_text.strip()
        })

    return articles


def prepare_unique_documents(articles):
    unique_documents = []
    document_to_index = {}

    for article in articles:
        document = article["text"]

        if document not in document_to_index:
            document_to_index[document] = len(unique_documents)
            unique_documents.append(document)

    return unique_documents, document_to_index


def main():
    print("=" * 70)
    print("PELATIHAN BERTopic V2")
    print("=" * 70)

    # Jangan menimpa model sebelumnya.
    if MODEL_DIR.exists():
        raise FileExistsError(
            f"Folder model sudah ada: {MODEL_DIR}\n"
            "Pelatihan dihentikan agar model sebelumnya tidak tertimpa."
        )

    if not EMBEDDING_DIR.exists():
        raise FileNotFoundError(
            f"Embedding lokal tidak ditemukan: {EMBEDDING_DIR}"
        )

    OUTPUT_BASE.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    run_dir = OUTPUT_BASE / f"bertopic_v2_{timestamp}"

    if run_dir.exists():
        raise FileExistsError(f"Folder output sudah ada: {run_dir}")

    run_dir.mkdir(parents=True)

    print("\n[1/7] Membaca database secara read-only...")

    articles = load_articles()

    print(f"Total artikel tersedia: {len(articles):,}")

    print("\n[2/7] Menghapus duplikasi hanya untuk pelatihan...")

    documents, document_to_index = prepare_unique_documents(articles)

    print(f"Dokumen unik: {len(documents):,}")
    print(f"Duplikasi: {len(articles) - len(documents):,}")

    if len(documents) < 100:
        raise RuntimeError("Jumlah dokumen unik terlalu sedikit.")

    print("\n[3/7] Memuat embedding lokal...")

    embedding_model = SentenceTransformer(
        str(EMBEDDING_DIR),
        device="cpu",
        local_files_only=True
    )

    print("Dimensi embedding:", embedding_model.get_sentence_embedding_dimension())

    print("\n[4/7] Membuat embedding seluruh dokumen unik...")

    embeddings = embedding_model.encode(
        documents,
        batch_size=BATCH_SIZE,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=False
    )

    embeddings = np.asarray(embeddings, dtype=np.float32)

    print("Ukuran embedding:", embeddings.shape)

    print("\n[5/7] Melatih BERTopic V2...")

    umap_model = UMAP(
        n_neighbors=15,
        n_components=5,
        min_dist=0.0,
        metric="cosine",
        random_state=42,
        low_memory=True
    )

    hdbscan_model = HDBSCAN(
        min_cluster_size=MIN_TOPIC_SIZE,
        min_samples=5,
        metric="euclidean",
        cluster_selection_method="eom",
        prediction_data=True
    )

    topic_model = BERTopic(
        embedding_model=embedding_model,
        umap_model=umap_model,
        hdbscan_model=hdbscan_model,
        min_topic_size=MIN_TOPIC_SIZE,
        n_gram_range=(1, 2),
        top_n_words=10,
        calculate_probabilities=False,
        verbose=True
    )

    unique_topics, _ = topic_model.fit_transform(
        documents,
        embeddings=embeddings
    )

    unique_topics = [int(topic) for topic in unique_topics]

    topic_mapping = {
        document: unique_topics[index]
        for document, index in document_to_index.items()
    }

    print("\n[6/7] Menyimpan model versi baru...")

    topic_model.save(
        str(MODEL_DIR),
        serialization="pickle",
        save_ctfidf=True,
        save_embedding_model=False
    )

    print("Model tersimpan:", MODEL_DIR)

    print("\nMenyusun hasil penetapan topik seluruh artikel...")

    topic_info = topic_model.get_topic_info()

    topic_names = {}

    for _, row in topic_info.iterrows():
        topic_names[int(row["Topic"])] = str(row["Name"])

    result_rows = []

    for article in articles:
        topic_id = topic_mapping[article["text"]]

        result_rows.append({
            "id": article["id"],
            "title": article["title"],
            "published_at": article["published_at"],
            "source": article["source"],
            "topic_id": topic_id,
            "topic_name": topic_names.get(
                topic_id,
                "Outlier / belum terkelompok"
            )
        })

    csv_path = run_dir / "topic_assignments_v2.csv"

    with csv_path.open(
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "id",
                "title",
                "published_at",
                "source",
                "topic_id",
                "topic_name"
            ]
        )

        writer.writeheader()
        writer.writerows(result_rows)

    print("\n[7/7] Membuat ringkasan hasil...")

    distribution = {}

    for row in result_rows:
        topic_id = row["topic_id"]
        distribution[topic_id] = distribution.get(topic_id, 0) + 1

    summary = {
        "model_version": "bertopic_v2",
        "created_at": datetime.now().isoformat(),
        "database": str(DB_PATH),
        "total_articles": len(articles),
        "unique_training_documents": len(documents),
        "duplicate_documents": len(articles) - len(documents),
        "embedding_model": str(EMBEDDING_DIR),
        "embedding_dimension": int(embeddings.shape[1]),
        "min_topic_size": MIN_TOPIC_SIZE,
        "number_of_topics": len([
            topic for topic in distribution if topic != -1
        ]),
        "outlier_count": distribution.get(-1, 0),
        "topic_distribution": {
            str(topic): count
            for topic, count in sorted(distribution.items())
        },
        "model_path": str(MODEL_DIR),
        "assignment_csv": str(csv_path)
    }

    summary_path = run_dir / "topic_model_summary_v2.json"

    with summary_path.open("w", encoding="utf-8") as file:
        json.dump(summary, file, ensure_ascii=False, indent=4)

    print("\n" + "=" * 70)
    print("PELATIHAN BERTopic V2 SELESAI")
    print("=" * 70)

    print(f"Total artikel       : {len(articles):,}")
    print(f"Dokumen unik        : {len(documents):,}")
    print(f"Jumlah topik        : {summary['number_of_topics']}")
    print(f"Jumlah outlier      : {summary['outlier_count']}")

    print("\nDistribusi topik:")

    for topic_id, count in sorted(distribution.items()):
        name = topic_names.get(
            topic_id,
            "Outlier / belum terkelompok"
        )
        print(f"{topic_id:>4} | {count:>5} | {name}")

    print("\nFile model:", MODEL_DIR)
    print("File CSV:", csv_path)
    print("File ringkasan:", summary_path)

    print("\nDatabase tidak diubah.")
    print("Model BERTopic lama tidak ditimpa.")


if __name__ == "__main__":
    main()
