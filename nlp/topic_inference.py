import argparse
import csv
import sqlite3
from datetime import datetime
from pathlib import Path

from bertopic import BERTopic
from sentence_transformers import SentenceTransformer


BASE_DIR = Path(__file__).resolve().parents[1]
DB_PATH = BASE_DIR / "data" / "news.db"
MODEL_DIR = BASE_DIR / "models" / "bertopic"

EMBEDDING_DIR = (
    BASE_DIR
    / "models"
    / "embedding_model"
    / "paraphrase-multilingual-MiniLM-L12-v2"
)

OUTPUT_DIR = BASE_DIR / "outputs"
BACKUP_DIR = BASE_DIR / "backups"

BATCH_SIZE = 32


def load_model():
    print("Memuat embedding lokal...")

    embedding_model = SentenceTransformer(
        str(EMBEDDING_DIR),
        device="cpu",
        local_files_only=True,
    )

    print("Memuat model BERTopic...")

    topic_model = BERTopic.load(
        str(MODEL_DIR),
        embedding_model=embedding_model,
    )

    return embedding_model, topic_model


def get_topic_names(topic_model):
    names = {}

    for _, row in topic_model.get_topic_info().iterrows():
        topic_id = int(row["Topic"])

        if topic_id == -1:
            names[topic_id] = "Outlier / belum terkelompok"
        else:
            keywords = topic_model.get_topic(topic_id) or []
            names[topic_id] = ", ".join(
                word for word, _ in keywords[:4]
            ) or "Topik belum bernama"

    return names


def read_articles(limit=None):
    if not DB_PATH.exists():
        raise FileNotFoundError(DB_PATH)

    query = """
        SELECT id, title, published_at, processed_text
        FROM articles
        WHERE topic_id IS NULL
          AND processed_text IS NOT NULL
          AND TRIM(processed_text) != ''
        ORDER BY id
    """

    if limit is not None:
        query += " LIMIT ?"

    with sqlite3.connect(
        f"file:{DB_PATH.as_posix()}?mode=ro",
        uri=True,
    ) as connection:

        if limit is None:
            rows = connection.execute(query).fetchall()
        else:
            rows = connection.execute(query, (limit,)).fetchall()

    return rows


def predict_articles(rows, embedding_model, topic_model):
    predictions = []

    total = len(rows)

    for start in range(0, total, BATCH_SIZE):
        batch = rows[start:start + BATCH_SIZE]

        documents = [
            row[3].strip()
            for row in batch
        ]

        embeddings = embedding_model.encode(
            documents,
            show_progress_bar=False,
            convert_to_numpy=True,
        )

        topics, _ = topic_model.transform(
            documents,
            embeddings,
        )

        for row, topic_id in zip(batch, topics):
            predictions.append({
                "id": row[0],
                "title": row[1],
                "published_at": row[2],
                "topic_id": int(topic_id),
            })

        print(
            f"Prediksi: {min(start + len(batch), total)}/{total}"
        )

    return predictions


def save_preview(predictions, topic_names):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    output_path = (
        OUTPUT_DIR
        / f"topic_inference_preview_{timestamp}.csv"
    )

    with open(
        output_path,
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=[
                "id",
                "title",
                "published_at",
                "topic_id",
                "topic_name",
            ],
        )

        writer.writeheader()

        for item in predictions:
            writer.writerow({
                **item,
                "topic_name": topic_names.get(
                    item["topic_id"],
                    "Tidak diketahui",
                ),
            })

    return output_path


def backup_database():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    backup_path = (
        BACKUP_DIR
        / f"news_before_topic_inference_{timestamp}.db"
    )

    with sqlite3.connect(DB_PATH) as source:
        with sqlite3.connect(backup_path) as destination:
            source.backup(destination)

    with sqlite3.connect(backup_path) as check:
        result = check.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if result != "ok":
            backup_path.unlink(missing_ok=True)
            raise RuntimeError(
                f"Backup tidak valid: {result}"
            )

    print("Backup database:", backup_path)

    return backup_path


def apply_predictions(predictions, topic_names):
    if not predictions:
        print("Tidak ada prediksi untuk disimpan.")
        return

    backup_database()

    assignments = [
        (
            item["topic_id"],
            topic_names.get(
                item["topic_id"],
                "Tidak diketahui",
            ),
            item["id"],
        )
        for item in predictions
    ]

    with sqlite3.connect(DB_PATH) as connection:
        connection.execute("BEGIN IMMEDIATE")

        cursor = connection.executemany(
            """
            UPDATE articles
            SET topic_id = ?, topic_name = ?
            WHERE id = ?
              AND topic_id IS NULL
            """,
            assignments,
        )

        updated = cursor.rowcount
        connection.commit()

        remaining = connection.execute(
            """
            SELECT COUNT(*)
            FROM articles
            WHERE topic_id IS NULL
              AND processed_text IS NOT NULL
              AND TRIM(processed_text) != ''
            """
        ).fetchone()[0]

    print("Artikel berhasil diperbarui:", updated)
    print("Artikel tanpa topik tersisa:", remaining)


def main():
    parser = argparse.ArgumentParser(
        description="Inference topik berita menggunakan model BERTopic tersimpan."
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=100,
        help="Jumlah artikel maksimum. Default 100.",
    )

    parser.add_argument(
        "--all",
        action="store_true",
        help="Proses seluruh artikel yang belum memiliki topik.",
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Simpan hasil prediksi ke database setelah membuat backup.",
    )

    args = parser.parse_args()

    if args.limit < 1:
        parser.error("--limit harus lebih besar dari 0.")

    if args.all:
        limit = None
    else:
        limit = args.limit

    print("=" * 60)
    print("TOPIC INFERENCE - BERTopic")
    print("=" * 60)

    rows = read_articles(limit)

    if not rows:
        print("Tidak ada artikel yang perlu diprediksi.")
        return

    print("Artikel yang akan diproses:", len(rows))
    print("Mode:", "APPLY" if args.apply else "SIMULASI")

    embedding_model, topic_model = load_model()
    topic_names = get_topic_names(topic_model)

    predictions = predict_articles(
        rows,
        embedding_model,
        topic_model,
    )

    output_path = save_preview(
        predictions,
        topic_names,
    )

    print("\nFile hasil prediksi:", output_path)

    counts = {}

    for item in predictions:
        topic_id = item["topic_id"]
        counts[topic_id] = counts.get(topic_id, 0) + 1

    print("\nDistribusi hasil prediksi:")

    for topic_id, count in sorted(
        counts.items(),
        key=lambda item: item[1],
        reverse=True,
    ):
        print(
            f"[{topic_id}] "
            f"{topic_names.get(topic_id, 'Tidak diketahui')}: "
            f"{count}"
        )

    if args.apply:
        apply_predictions(predictions, topic_names)
    else:
        print("\nMODE SIMULASI.")
        print("Database tidak diubah.")
        print("Gunakan --apply jika hasil sudah dievaluasi.")


if __name__ == "__main__":
    main()
