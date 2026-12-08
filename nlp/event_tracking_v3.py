import json
import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer
from sklearn.cluster import AgglomerativeClustering
from sklearn.metrics.pairwise import cosine_similarity


# ============================================================
# EVENT TRACKING V3
# Semantic Similarity + Temporal Constraint
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]

V1_DIR = BASE_DIR / "outputs" / "event_tracking_v1_20261208_104333"

CANDIDATE_FILE = V1_DIR / "event_candidates.csv"
ARTICLE_FILE = V1_DIR / "event_candidate_articles.csv"

EMBEDDING_DIR = (
    BASE_DIR
    / "models"
    / "embedding_model"
    / "paraphrase-multilingual-MiniLM-L12-v2"
)

# Parameter awal V3
MAX_DATE_GAP_DAYS = 7
DISTANCE_THRESHOLD = 0.45
MIN_CLUSTER_SIZE = 2
BATCH_SIZE = 64

MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"


def clean_title(value):
    if pd.isna(value):
        return ""

    text = str(value).lower()
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    return text


def read_inputs():
    for path in [CANDIDATE_FILE, ARTICLE_FILE, EMBEDDING_DIR]:
        if not path.exists():
            raise FileNotFoundError(f"Tidak ditemukan: {path}")

    candidates = pd.read_csv(CANDIDATE_FILE)
    articles = pd.read_csv(ARTICLE_FILE)

    required = {
        "event_id", "id", "tanggal",
        "published_at", "source", "title",
        "topic_id", "topic_name"
    }

    missing = required - set(articles.columns)

    if missing:
        raise ValueError(
            f"Kolom artikel tidak lengkap: {sorted(missing)}"
        )

    return candidates, articles


def load_embedding_model():
    print("\nMemuat embedding model lokal...")

    model = SentenceTransformer(
        str(EMBEDDING_DIR),
        local_files_only=True,
    )

    print("Model berhasil dimuat.")
    return model


def calculate_embeddings(model, articles):
    titles = articles["clean_title"].tolist()

    print("\nMenghitung embedding judul...")
    print(f"Total judul: {len(titles):,}")

    embeddings = model.encode(
        titles,
        batch_size=BATCH_SIZE,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )

    if embeddings.shape[0] != len(articles):
        raise ValueError("Jumlah embedding tidak sesuai jumlah artikel.")

    if not np.isfinite(embeddings).all():
        raise ValueError("Embedding mengandung nilai tidak valid.")

    print("Ukuran embedding:", embeddings.shape)

    return embeddings


def cluster_candidate(group, all_embeddings):
    group = group.copy().reset_index(drop=True)

    # Posisi artikel dalam embedding global.
    positions = group["_embedding_position"].to_numpy()
    embeddings = all_embeddings[positions]

    if len(group) < MIN_CLUSTER_SIZE:
        group["noise_reason"] = "Artikel tidak cukup untuk clustering"
        return [], group

    similarity = cosine_similarity(embeddings)
    distance = np.clip(1.0 - similarity, 0.0, 1.0)

    dates = pd.to_datetime(
        group["tanggal"], errors="coerce"
    )

    # Pembatasan waktu untuk mencegah penggabungan berita
    # yang terlalu berjauhan dalam satu kandidat.
    for i in range(len(group)):
        for j in range(i + 1, len(group)):
            if pd.isna(dates.iloc[i]) or pd.isna(dates.iloc[j]):
                distance[i, j] = 1.0
                distance[j, i] = 1.0
                continue

            gap = abs((dates.iloc[i] - dates.iloc[j]).days)

            if gap > MAX_DATE_GAP_DAYS:
                distance[i, j] = 1.0
                distance[j, i] = 1.0

    np.fill_diagonal(distance, 0.0)

    clustering = AgglomerativeClustering(
        n_clusters=None,
        metric="precomputed",
        linkage="average",
        distance_threshold=DISTANCE_THRESHOLD,
    )

    labels = clustering.fit_predict(distance)

    group["cluster_label"] = labels

    clusters = []
    noise_parts = []

    for label in sorted(group["cluster_label"].unique()):
        selected = group[
            group["cluster_label"] == label
        ].copy()

        if len(selected) < MIN_CLUSTER_SIZE:
            selected["noise_reason"] = (
                "Cluster belum memenuhi jumlah minimum artikel"
            )
            noise_parts.append(selected)
            continue

        indexes = selected.index.to_numpy()
        sub_similarity = similarity[np.ix_(indexes, indexes)]

        pair_values = sub_similarity[
            np.triu_indices(len(selected), k=1)
        ]

        clusters.append({
            "articles": selected,
            "mean_similarity": float(pair_values.mean()),
            "min_similarity": float(pair_values.min()),
        })

    noise = (
        pd.concat(noise_parts, ignore_index=True)
        if noise_parts
        else pd.DataFrame()
    )

    return clusters, noise


def summarize_event(cluster, event_id, original_event_id):
    articles = cluster["articles"].copy()

    dates = pd.to_datetime(
        articles["tanggal"], errors="coerce"
    ).dropna()

    date_counts = (
        articles.assign(
            tanggal=pd.to_datetime(
                articles["tanggal"], errors="coerce"
            ).dt.strftime("%Y-%m-%d")
        )
        .groupby("tanggal")
        .size()
    )

    peak_date = (
        str(date_counts.idxmax())
        if not date_counts.empty else None
    )

    peak_count = (
        int(date_counts.max())
        if not date_counts.empty else 0
    )

    sources = sorted(
        articles["source"]
        .dropna()
        .astype(str)
        .unique()
        .tolist()
    )

    titles = articles["title"].dropna().head(10).tolist()

    return {
        "event_id": event_id,
        "original_event_id": original_event_id,
        "topic_id": int(articles["topic_id"].iloc[0]),
        "topic_name": articles["topic_name"].iloc[0],
        "start_date": (
            dates.min().strftime("%Y-%m-%d")
            if not dates.empty else None
        ),
        "end_date": (
            dates.max().strftime("%Y-%m-%d")
            if not dates.empty else None
        ),
        "observed_days": int(dates.dt.date.nunique()),
        "total_articles": len(articles),
        "peak_date": peak_date,
        "peak_article_count": peak_count,
        "sources_count": len(sources),
        "sources": " | ".join(sources),
        "mean_semantic_similarity": round(
            cluster["mean_similarity"], 4
        ),
        "min_semantic_similarity": round(
            cluster["min_similarity"], 4
        ),
        "sample_titles": " || ".join(
            str(title) for title in titles
        ),
        "verification_status": "needs_manual_review",
    }


def main():
    print("=" * 75)
    print("EVENT TRACKING V3 - SEMANTIC EVENT REFINEMENT")
    print("=" * 75)

    candidates, articles = read_inputs()

    print("\nKandidat V1:", len(candidates))
    print("Artikel V1 :", len(articles))

    articles["id"] = pd.to_numeric(
        articles["id"], errors="coerce"
    )

    articles["topic_id"] = pd.to_numeric(
        articles["topic_id"], errors="coerce"
    )

    articles["tanggal"] = pd.to_datetime(
        articles["tanggal"], errors="coerce"
    ).dt.strftime("%Y-%m-%d")

    articles = articles.dropna(
        subset=["id", "topic_id", "tanggal", "title"]
    ).copy()

    articles["id"] = articles["id"].astype(int)
    articles["topic_id"] = articles["topic_id"].astype(int)

    articles["clean_title"] = articles["title"].apply(
        clean_title
    )

    articles = articles[
        articles["clean_title"].str.len() >= 8
    ].copy()

    articles = articles.reset_index(drop=True)
    articles["_embedding_position"] = np.arange(len(articles))

    model = load_embedding_model()
    embeddings = calculate_embeddings(model, articles)

    del model

    output_events = []
    output_articles = []
    output_noise = []

    topic_counters = {}

    total_candidates = articles["event_id"].nunique()

    print("\nMemproses kandidat event V1...")

    for number, (original_id, group) in enumerate(
        articles.groupby("event_id", sort=False), start=1
    ):
        clusters, noise = cluster_candidate(
            group,
            embeddings,
        )

        topic_id = int(group["topic_id"].iloc[0])
        topic_counters.setdefault(topic_id, 0)

        for cluster in clusters:
            topic_counters[topic_id] += 1

            event_id = (
                f"EVT3-T{topic_id}-"
                f"{topic_counters[topic_id]:03d}"
            )

            output_events.append(
                summarize_event(
                    cluster,
                    event_id,
                    original_id,
                )
            )

            selected_articles = cluster["articles"].copy()
            selected_articles["event_id"] = event_id
            selected_articles["original_event_id"] = original_id

            output_articles.append(
                selected_articles.drop(
                    columns=[
                        "clean_title",
                        "_embedding_position",
                        "cluster_label",
                    ],
                    errors="ignore",
                )
            )

        if not noise.empty:
            noise = noise.copy()

            noise["original_event_id"] = original_id

            output_noise.append(
                noise.drop(
                    columns=[
                        "clean_title",
                        "_embedding_position",
                        "cluster_label",
                    ],
                    errors="ignore",
                )
            )

        if number % 20 == 0:
            print(
                f"  Diproses {number}/{total_candidates} kandidat"
            )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    output_dir = (
        BASE_DIR / "outputs" /
        f"event_tracking_v3_{timestamp}"
    )

    output_dir.mkdir(parents=True, exist_ok=False)

    events_df = pd.DataFrame(output_events)

    articles_df = (
        pd.concat(output_articles, ignore_index=True)
        if output_articles else pd.DataFrame()
    )

    noise_df = (
        pd.concat(output_noise, ignore_index=True)
        if output_noise else pd.DataFrame()
    )

    events_df.to_csv(
        output_dir / "event_candidates_v3.csv",
        index=False,
        encoding="utf-8-sig",
    )

    articles_df.to_csv(
        output_dir / "event_candidate_articles_v3.csv",
        index=False,
        encoding="utf-8-sig",
    )

    noise_df.to_csv(
        output_dir / "event_noise_articles_v3.csv",
        index=False,
        encoding="utf-8-sig",
    )

    metadata = {
        "process": "Event Tracking V3",
        "method": "Multilingual Sentence Transformer + cosine similarity + average linkage",
        "embedding_model": MODEL_NAME,
        "input_candidates": len(candidates),
        "input_articles": len(articles),
        "output_events": len(events_df),
        "articles_in_events": len(articles_df),
        "noise_articles": len(noise_df),
        "max_date_gap_days": MAX_DATE_GAP_DAYS,
        "distance_threshold": DISTANCE_THRESHOLD,
        "minimum_cluster_size": MIN_CLUSTER_SIZE,
        "database_modified": False,
        "bertopic_model_modified": False,
        "topic_tracking_modified": False,
        "source": "event_tracking_v1_20261208_104333",
        "generated_at": datetime.now().astimezone().isoformat(),
    }

    (output_dir / "event_tracking_v3_metadata.json").write_text(
        json.dumps(metadata, indent=4, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\n" + "=" * 75)
    print("EVENT TRACKING V3 SELESAI")
    print("=" * 75)

    print("Kandidat V1         :", len(candidates))
    print("Artikel input       :", len(articles))
    print("Event V3            :", len(events_df))
    print("Artikel dalam event :", len(articles_df))
    print("Artikel noise       :", len(noise_df))

    print("\nOUTPUT:", output_dir)

    if not events_df.empty:
        print("\n10 EVENT TERBESAR:")

        columns = [
            "event_id",
            "original_event_id",
            "start_date",
            "end_date",
            "total_articles",
            "sources_count",
            "mean_semantic_similarity",
        ]

        print(
            events_df
            .sort_values("total_articles", ascending=False)
            [columns]
            .head(10)
            .to_string(index=False)
        )

    print("\nDatabase, model BERTopic, dan Topic Tracking tidak diubah.")


if __name__ == "__main__":
    main()
