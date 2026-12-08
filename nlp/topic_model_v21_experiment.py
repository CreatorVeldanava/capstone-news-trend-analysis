import json
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd
from bertopic import BERTopic
from sentence_transformers import SentenceTransformer
from umap import UMAP
from hdbscan import HDBSCAN


BASE = Path(__file__).resolve().parents[1]
DB_PATH = BASE / "data" / "news.db"
EMBEDDING_PATH = (
    BASE / "models" / "embedding_model"
    / "paraphrase-multilingual-MiniLM-L12-v2"
)

TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT_DIR = BASE / "outputs" / f"bertopic_v21_{TIMESTAMP}"

CONFIGS = [1, 3, 5]
MIN_CLUSTER_SIZE = 15

print("=" * 75)
print("EKSPERIMEN BERTopic V2.1 - HDBSCAN")
print("=" * 75)

if not DB_PATH.exists():
    raise FileNotFoundError(f"Database tidak ditemukan: {DB_PATH}")

if not EMBEDDING_PATH.exists():
    raise FileNotFoundError(
        f"Embedding lokal tidak ditemukan: {EMBEDDING_PATH}"
    )

OUTPUT_DIR.mkdir(parents=True, exist_ok=False)

print("\n[1/5] Membaca database secara read-only...")

connection = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)

try:
    df = pd.read_sql_query(
        """
        SELECT id, title, published_at, source, processed_text
        FROM articles
        WHERE processed_text IS NOT NULL
          AND TRIM(processed_text) != ''
        ORDER BY id
        """,
        connection,
    )
finally:
    connection.close()

if df.empty:
    raise RuntimeError("Tidak ada artikel dengan processed_text.")

print(f"Artikel tersedia: {len(df):,}")

print("\n[2/5] Menghapus duplikasi untuk pelatihan...")

unique_df = df.drop_duplicates(
    subset=["processed_text"],
    keep="first"
).copy()

documents = unique_df["processed_text"].astype(str).tolist()

print(f"Dokumen unik : {len(documents):,}")
print(f"Duplikasi    : {len(df) - len(unique_df):,}")

print("\n[3/5] Memuat embedding lokal dan menghitung embedding...")

embedding_model = SentenceTransformer(
    str(EMBEDDING_PATH),
    device="cpu",
    local_files_only=True,
)

embeddings = embedding_model.encode(
    documents,
    batch_size=32,
    show_progress_bar=True,
    convert_to_numpy=True,
)

print(f"Ukuran embedding: {embeddings.shape}")

del embedding_model

all_summaries = []

print("\n[4/5] Menjalankan eksperimen HDBSCAN...")

for min_samples in CONFIGS:
    print("\n" + "=" * 75)
    print(f"EKSPERIMEN min_samples={min_samples}")
    print("=" * 75)

    umap_model = UMAP(
        n_neighbors=15,
        n_components=5,
        min_dist=0.0,
        metric="cosine",
        random_state=42,
        low_memory=True,
    )

    hdbscan_model = HDBSCAN(
        min_cluster_size=MIN_CLUSTER_SIZE,
        min_samples=min_samples,
        metric="euclidean",
        cluster_selection_method="eom",
        prediction_data=True,
    )

    topic_model = BERTopic(
        embedding_model=None,
        umap_model=umap_model,
        hdbscan_model=hdbscan_model,
        min_topic_size=MIN_CLUSTER_SIZE,
        n_gram_range=(1, 2),
        top_n_words=10,
        calculate_probabilities=False,
        verbose=True,
    )

    topics, _ = topic_model.fit_transform(
        documents,
        embeddings=embeddings,
    )

    topic_info = topic_model.get_topic_info()
    topic_names = dict(
        zip(topic_info["Topic"], topic_info["Name"])
    )

    unique_df["topic_id"] = topics
    unique_df["topic_name"] = [
        topic_names.get(topic, str(topic))
        for topic in topics
    ]

    assignment = df[
        ["id", "title", "published_at", "source", "processed_text"]
    ].merge(
        unique_df[
            ["processed_text", "topic_id", "topic_name"]
        ],
        on="processed_text",
        how="left",
        validate="many_to_one",
    )

    assignment = assignment.drop(columns=["processed_text"])

    topic_counts = (
        assignment[assignment["topic_id"] != -1]
        .groupby("topic_id")
        .size()
    )

    topic_count = len(topic_counts)
    outlier_count = int((assignment["topic_id"] == -1).sum())
    outlier_pct = outlier_count / len(assignment) * 100

    top_words = []
    for topic_id in sorted(topic_counts.index):
        words = topic_model.get_topic(int(topic_id)) or []
        top_words.append({
            "topic_id": int(topic_id),
            "article_count": int(topic_counts[topic_id]),
            "keywords": [word for word, _ in words[:10]],
            "sample_titles": assignment.loc[
                assignment["topic_id"] == topic_id,
                "title"
            ].head(5).tolist(),
        })

    result_prefix = OUTPUT_DIR / f"min_samples_{min_samples}"

    assignment.to_csv(
        f"{result_prefix}_assignments.csv",
        index=False,
        encoding="utf-8-sig",
    )

    topic_info.to_csv(
        f"{result_prefix}_topic_info.csv",
        index=False,
        encoding="utf-8-sig",
    )

    metrics = {
        "min_samples": min_samples,
        "min_cluster_size": MIN_CLUSTER_SIZE,
        "total_articles": len(df),
        "unique_documents": len(unique_df),
        "topic_count": topic_count,
        "outlier_count": outlier_count,
        "outlier_percentage": round(outlier_pct, 2),
        "assigned_articles": len(df) - outlier_count,
        "smallest_topic": int(topic_counts.min()) if topic_count else 0,
        "largest_topic": int(topic_counts.max()) if topic_count else 0,
        "median_topic_size": (
            float(topic_counts.median()) if topic_count else 0
        ),
        "topics": top_words,
    }

    with open(
        f"{result_prefix}_summary.json",
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(metrics, file, ensure_ascii=False, indent=2)

    all_summaries.append({
        key: value
        for key, value in metrics.items()
        if key != "topics"
    })

    print(f"\nJumlah topik : {topic_count}")
    print(f"Outlier      : {outlier_count:,} ({outlier_pct:.2f}%)")
    print(f"Artikel masuk topik: {len(df) - outlier_count:,}")
    print(f"Ukuran topik terbesar: {metrics['largest_topic']}")
    print(f"Hasil tersimpan: {result_prefix}")

    del topic_model
    del umap_model
    del hdbscan_model

print("\n[5/5] Membuat perbandingan eksperimen...")

comparison = pd.DataFrame(all_summaries)
comparison.to_csv(
    OUTPUT_DIR / "comparison.csv",
    index=False,
    encoding="utf-8-sig",
)

print("\n" + "=" * 75)
print("PERBANDINGAN V2.1")
print("=" * 75)
print(comparison.to_string(index=False))

print("\n" + "=" * 75)
print("EKSPERIMEN SELESAI")
print("=" * 75)
print(f"Folder hasil: {OUTPUT_DIR}")
print("Database tidak diubah.")
print("Model V1 dan V2 tidak ditimpa.")
print("Tidak ada model baru yang disimpan sebelum evaluasi.")
