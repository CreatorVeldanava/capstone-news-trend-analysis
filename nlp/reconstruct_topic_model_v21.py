import json
import sqlite3
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer
from umap import UMAP
from hdbscan import HDBSCAN
from bertopic import BERTopic

BASE = Path(__file__).resolve().parents[1]
CSV = BASE / "transfer/transfer/fatih_handoff_20261215/Integration/integrated_article_assignments.csv"
DB = BASE / "data/news.db"
EMBEDDING = BASE / "transfer/capstone_artifacts_20261207_160615/embedding_model/paraphrase-multilingual-MiniLM-L12-v2"

STAMP = datetime.now().strftime("%Y%m%d_%H%M%S")
MODEL_DIR = BASE / "models" / f"bertopic_reconstruction_v21_{STAMP}"
OUTPUT_DIR = BASE / "outputs" / f"bertopic_reconstruction_v21_{STAMP}"

print("1. Membaca handoff dan database...")
handoff = pd.read_csv(CSV)
ids = sorted(handoff["id"].dropna().astype(int).unique().tolist())

with sqlite3.connect(f"file:{DB}?mode=ro", uri=True) as con:
    placeholders = ",".join("?" for _ in ids)
    articles = pd.read_sql_query(
        f"""SELECT id, title, published_at, source, processed_text
            FROM articles WHERE id IN ({placeholders}) ORDER BY id""",
        con, params=ids
    )

if len(articles) != len(ids):
    raise RuntimeError(f"Jumlah artikel tidak cocok: {len(articles)} dari {len(ids)}")

articles["processed_text"] = articles["processed_text"].fillna("").astype(str).str.strip()
if (articles["processed_text"] == "").any():
    raise RuntimeError("Ada processed_text kosong. Pelatihan dibatalkan.")

unique = articles.drop_duplicates("processed_text", keep="first").copy()
documents = unique["processed_text"].tolist()

print(f"2. Artikel historis: {len(articles)} | Teks unik: {len(documents)}")
print("3. Memuat embedding lokal...")
embedding_model = SentenceTransformer(
    str(EMBEDDING), device="cpu", local_files_only=True
)

print("4. Membuat embedding...")
embeddings = embedding_model.encode(
    documents, batch_size=32, show_progress_bar=True,
    convert_to_numpy=True
)
if not np.isfinite(embeddings).all():
    raise RuntimeError("Embedding mengandung nilai tidak valid.")

print("5. Melatih BERTopic V2.1...")
umap_model = UMAP(
    n_neighbors=15, n_components=5, min_dist=0,
    metric="cosine", random_state=42, low_memory=True
)
hdbscan_model = HDBSCAN(
    min_cluster_size=15, min_samples=5, metric="euclidean",
    cluster_selection_method="eom", prediction_data=True
)
topic_model = BERTopic(
    embedding_model=None, umap_model=umap_model,
    hdbscan_model=hdbscan_model, min_topic_size=15,
    n_gram_range=(1, 2), top_n_words=10,
    calculate_probabilities=False, verbose=True
)

topics, _ = topic_model.fit_transform(documents, embeddings=embeddings)

MODEL_DIR.mkdir(parents=True, exist_ok=False)
OUTPUT_DIR.mkdir(parents=True, exist_ok=False)

print("6. Menyimpan model dan hasil...")
topic_model.save(
    str(MODEL_DIR), serialization="safetensors",
    save_ctfidf=True, save_embedding_model=False
)

unique["topic_id_reconstructed"] = topics
topic_info = topic_model.get_topic_info()
name_map = dict(zip(topic_info["Topic"], topic_info["Name"]))
unique["topic_name_reconstructed"] = unique["topic_id_reconstructed"].map(name_map)

# Kembalikan label ke seluruh artikel, termasuk teks duplikat.
text_map = unique.set_index("processed_text")[
    ["topic_id_reconstructed", "topic_name_reconstructed"]
]
all_results = articles.merge(text_map, left_on="processed_text", right_index=True)
all_results = all_results.merge(
    handoff[["id", "topic_id", "topic_name"]].drop_duplicates("id"),
    on="id", how="left"
)
all_results.to_csv(OUTPUT_DIR / "reconstruction_article_assignments.csv", index=False)
topic_info.to_csv(OUTPUT_DIR / "reconstruction_topic_info.csv", index=False)

metadata = {
    "version": "V2.1 reconstruction",
    "created_at": STAMP,
    "historical_articles": len(articles),
    "unique_documents": len(documents),
    "reconstructed_topics_excluding_outlier": int(
        sum(topic_info["Topic"] != -1)
    ),
    "outlier_documents": int(sum(np.array(topics) == -1)),
    "embedding_model": str(EMBEDDING),
    "parameters": {
        "min_cluster_size": 15, "min_samples": 5,
        "n_neighbors": 15, "n_components": 5,
        "random_state": 42, "n_gram_range": [1, 2]
    },
    "database_modified": False
}
(OUTPUT_DIR / "reconstruction_metadata.json").write_text(
    json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8"
)

print("\n=== SELESAI ===")
print("Model:", MODEL_DIR)
print("Output:", OUTPUT_DIR)
print("Artikel:", len(all_results))
print("Topik baru:", metadata["reconstructed_topics_excluding_outlier"])
print("Outlier:", metadata["outlier_documents"])
print("Database tidak diubah.")
