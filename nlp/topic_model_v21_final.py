import json
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd
from bertopic import BERTopic
from sentence_transformers import SentenceTransformer
from umap import UMAP
from hdbscan import HDBSCAN


# ============================================================
# KONFIGURASI
# ============================================================

BASE = Path(__file__).resolve().parents[1]

DB_PATH = BASE / "data" / "news.db"

EMBEDDING_PATH = (
    BASE / "models" / "embedding_model"
    / "paraphrase-multilingual-MiniLM-L12-v2"
)

TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")

MODEL_DIR = BASE / "models" / f"bertopic_v21_final_{TIMESTAMP}"
OUTPUT_DIR = BASE / "outputs" / f"bertopic_v21_final_{TIMESTAMP}"

MIN_CLUSTER_SIZE = 15
MIN_SAMPLES = 5

print("=" * 75)
print("PELATIHAN FINAL BERTopic V2.1")
print("=" * 75)

# Pastikan sumber dan lokasi penyimpanan tersedia.
if not DB_PATH.exists():
    raise FileNotFoundError(f"Database tidak ditemukan: {DB_PATH}")

if not EMBEDDING_PATH.exists():
    raise FileNotFoundError(
        f"Embedding lokal tidak ditemukan: {EMBEDDING_PATH}"
    )

if MODEL_DIR.exists() or OUTPUT_DIR.exists():
    raise FileExistsError(
        "Folder tujuan sudah ada. Pelatihan dibatalkan "
        "untuk mencegah penimpaan hasil."
    )

OUTPUT_DIR.mkdir(parents=True, exist_ok=False)

# ============================================================
# 1. MEMBACA DATABASE SECARA READ-ONLY
# ============================================================

print("\n[1/6] Membaca database secara read-only...")

connection = sqlite3.connect(
    f"file:{DB_PATH.as_posix()}?mode=ro",
    uri=True,
)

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

print(f"Total artikel       : {len(df):,}")

# ============================================================
# 2. DEDUPLIKASI
# ============================================================

print("\n[2/6] Menyiapkan dokumen unik...")

unique_df = df.drop_duplicates(
    subset=["processed_text"],
    keep="first",
).copy()

documents = unique_df["processed_text"].astype(str).tolist()

print(f"Dokumen unik        : {len(documents):,}")
print(f"Duplikasi           : {len(df) - len(unique_df):,}")

# ============================================================
# 3. MENGHITUNG EMBEDDING
# ============================================================

print("\n[3/6] Memuat embedding lokal...")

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

print(f"Ukuran embedding    : {embeddings.shape}")

del embedding_model

# ============================================================
# 4. MEMBANGUN DAN MELATIH BERTopic
# ============================================================

print("\n[4/6] Melatih BERTopic dengan min_samples=5...")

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
    min_samples=MIN_SAMPLES,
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

# Kembalikan hasil klasifikasi ke seluruh artikel,
# termasuk artikel yang teksnya terduplikasi.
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

# ============================================================
# 5. MENYIMPAN MODEL DAN HASIL
# ============================================================

print("\n[5/6] Menyimpan model final...")

topic_model.save(
    str(MODEL_DIR),
    serialization="safetensors",
    save_ctfidf=True,
    save_embedding_model=False,
)

print(f"Model tersimpan    : {MODEL_DIR}")

assignment_path = OUTPUT_DIR / "topic_assignments.csv"
topic_info_path = OUTPUT_DIR / "topic_info.csv"
summary_path = OUTPUT_DIR / "topic_model_summary.json"

assignment.to_csv(
    assignment_path,
    index=False,
    encoding="utf-8-sig",
)

topic_info.to_csv(
    topic_info_path,
    index=False,
    encoding="utf-8-sig",
)

top_words = []

for topic_id in sorted(topic_counts.index):
    words = topic_model.get_topic(int(topic_id)) or []

    top_words.append({
        "topic_id": int(topic_id),
        "article_count": int(topic_counts[topic_id]),
        "keywords": [word for word, _ in words[:10]],
        "sample_titles": assignment.loc[
            assignment["topic_id"] == topic_id,
            "title",
        ].head(5).tolist(),
    })

metrics = {
    "model_version": "BERTopic V2.1 Final",
    "created_at": TIMESTAMP,
    "database": str(DB_PATH),
    "embedding_model": str(EMBEDDING_PATH),
    "embedding_dimension": int(embeddings.shape[1]),
    "total_articles": len(df),
    "unique_documents": len(unique_df),
    "duplicate_documents": len(df) - len(unique_df),
    "umap": {
        "n_neighbors": 15,
        "n_components": 5,
        "min_dist": 0.0,
        "metric": "cosine",
        "random_state": 42,
    },
    "hdbscan": {
        "min_cluster_size": MIN_CLUSTER_SIZE,
        "min_samples": MIN_SAMPLES,
        "metric": "euclidean",
        "cluster_selection_method": "eom",
    },
    "topic_count": topic_count,
    "outlier_count": outlier_count,
    "outlier_percentage": round(outlier_pct, 2),
    "assigned_articles": len(df) - outlier_count,
    "smallest_topic": (
        int(topic_counts.min()) if topic_count else 0
    ),
    "largest_topic": (
        int(topic_counts.max()) if topic_count else 0
    ),
    "median_topic_size": (
        float(topic_counts.median()) if topic_count else 0
    ),
    "topics": top_words,
}

with open(summary_path, "w", encoding="utf-8") as file:
    json.dump(metrics, file, ensure_ascii=False, indent=2)

# ============================================================
# 6. RINGKASAN
# ============================================================

print("\n[6/6] Pelatihan final selesai.")

print("\n" + "=" * 75)
print("RINGKASAN MODEL FINAL")
print("=" * 75)

print(f"Total artikel       : {len(df):,}")
print(f"Dokumen unik        : {len(unique_df):,}")
print(f"Jumlah topik        : {topic_count}")
print(f"Artikel terklasifikasi: {len(df) - outlier_count:,}")
print(f"Outlier             : {outlier_count:,} ({outlier_pct:.2f}%)")

print(f"\nFolder model        : {MODEL_DIR}")
print(f"Folder output       : {OUTPUT_DIR}")

print("\nFile hasil:")
print(f"- {assignment_path}")
print(f"- {topic_info_path}")
print(f"- {summary_path}")

print("\nDatabase tidak diubah.")
print("Model V1 dan V2 tidak ditimpa.")
print("Hasil eksperimen V2.1 tetap dipertahankan.")
print("=" * 75)
