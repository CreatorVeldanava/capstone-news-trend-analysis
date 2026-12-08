import json
import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import AgglomerativeClustering
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


# ============================================================
# EVENT TRACKING V2
# Refinement kandidat event dari Event Tracking V1
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]

V1_DIR = BASE_DIR / "outputs" / "event_tracking_v1_20261208_104333"

CANDIDATE_FILE = V1_DIR / "event_candidates.csv"
ARTICLE_FILE = V1_DIR / "event_candidate_articles.csv"

# Parameter refinement
MAX_DATE_GAP_DAYS = 3
DISTANCE_THRESHOLD = 0.78
MIN_CLUSTER_SIZE = 3

WORD_WEIGHT = 0.65
CHAR_WEIGHT = 0.35

TIMEZONE = "Asia/Jakarta"


def clean_title(value):
    if pd.isna(value):
        return ""

    text = str(value).lower()
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    return text


def read_inputs():
    if not CANDIDATE_FILE.exists():
        raise FileNotFoundError(CANDIDATE_FILE)

    if not ARTICLE_FILE.exists():
        raise FileNotFoundError(ARTICLE_FILE)

    candidates = pd.read_csv(CANDIDATE_FILE)
    articles = pd.read_csv(ARTICLE_FILE)

    required_candidates = {
        "event_id", "topic_id", "topic_name",
        "start_date", "end_date", "total_articles"
    }

    required_articles = {
        "event_id", "id", "tanggal",
        "published_at", "source", "title",
        "topic_id", "topic_name"
    }

    missing_candidates = required_candidates - set(candidates.columns)
    missing_articles = required_articles - set(articles.columns)

    if missing_candidates:
        raise ValueError(
            f"Kolom kandidat tidak lengkap: {sorted(missing_candidates)}"
        )

    if missing_articles:
        raise ValueError(
            f"Kolom artikel tidak lengkap: {sorted(missing_articles)}"
        )

    return candidates, articles


def build_similarity_matrix(titles):
    word_vectorizer = TfidfVectorizer(
        analyzer="word",
        ngram_range=(1, 2),
        min_df=1,
        sublinear_tf=True,
    )

    char_vectorizer = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(3, 5),
        min_df=1,
        sublinear_tf=True,
    )

    word_matrix = word_vectorizer.fit_transform(titles)
    char_matrix = char_vectorizer.fit_transform(titles)

    word_similarity = cosine_similarity(word_matrix)
    char_similarity = cosine_similarity(char_matrix)

    similarity = (
        WORD_WEIGHT * word_similarity
        + CHAR_WEIGHT * char_similarity
    )

    similarity = np.clip(similarity, 0.0, 1.0)
    np.fill_diagonal(similarity, 1.0)

    return similarity


def cluster_event_articles(group):
    group = group.copy().reset_index(drop=True)

    group["clean_title"] = group["title"].apply(clean_title)
    group["tanggal"] = pd.to_datetime(
        group["tanggal"], errors="coerce"
    ).dt.normalize()

    # Judul kosong tidak digunakan untuk clustering.
    valid_mask = group["clean_title"].str.len() >= 8
    valid = group.loc[valid_mask].copy().reset_index(drop=True)
    invalid = group.loc[~valid_mask].copy()

    if valid.empty:
        return [], group

    if len(valid) == 1:
        valid["cluster_label"] = -1
        noise = pd.concat([valid, invalid], ignore_index=True)
        return [], noise

    similarity = build_similarity_matrix(
        valid["clean_title"].tolist()
    )

    # Jarak berdasarkan kemiripan judul.
    distance = 1.0 - similarity

    # Artikel dengan jarak tanggal terlalu jauh tidak boleh
    # berada dalam cluster yang sama.
    dates = valid["tanggal"]

    for i in range(len(valid)):
        for j in range(i + 1, len(valid)):
            if pd.isna(dates.iloc[i]) or pd.isna(dates.iloc[j]):
                distance[i, j] = 1.0
                distance[j, i] = 1.0
                continue

            date_gap = abs(
                (dates.iloc[i] - dates.iloc[j]).days
            )

            if date_gap > MAX_DATE_GAP_DAYS:
                distance[i, j] = 1.0
                distance[j, i] = 1.0

    distance = np.clip(distance, 0.0, 1.0)
    np.fill_diagonal(distance, 0.0)

    model = AgglomerativeClustering(
        n_clusters=None,
        metric="precomputed",
        linkage="complete",
        distance_threshold=DISTANCE_THRESHOLD,
    )

    labels = model.fit_predict(distance)
    valid["cluster_label"] = labels

    clusters = []
    noise_parts = []

    for label in sorted(valid["cluster_label"].unique()):
        cluster = valid[
            valid["cluster_label"] == label
        ].copy()

        if len(cluster) < MIN_CLUSTER_SIZE:
            cluster["noise_reason"] = (
                "Ukuran cluster di bawah batas minimum"
            )
            noise_parts.append(cluster)
            continue

        indexes = cluster.index.tolist()
        cluster_similarity = similarity[
            np.ix_(indexes, indexes)
        ]

        upper = cluster_similarity[
            np.triu_indices(len(cluster), k=1)
        ]

        min_similarity = (
            float(upper.min()) if len(upper) else 1.0
        )

        mean_similarity = (
            float(upper.mean()) if len(upper) else 1.0
        )

        cluster["min_pair_similarity"] = min_similarity
        cluster["mean_pair_similarity"] = mean_similarity

        clusters.append({
            "articles": cluster.drop(
                columns=["clean_title", "cluster_label"],
                errors="ignore"
            ),
            "min_similarity": min_similarity,
            "mean_similarity": mean_similarity,
        })

    if not invalid.empty:
        invalid["noise_reason"] = "Judul kosong atau terlalu pendek"
        noise_parts.append(invalid)

    if noise_parts:
        noise = pd.concat(noise_parts, ignore_index=True)
    else:
        noise = pd.DataFrame()

    return clusters, noise


def summarize_cluster(cluster, event_id, original_event_id):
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

    if not date_counts.empty:
        peak_date = str(date_counts.idxmax())
        peak_count = int(date_counts.max())
    else:
        peak_date = None
        peak_count = 0

    sources = sorted(
        articles["source"]
        .dropna()
        .astype(str)
        .unique()
        .tolist()
    )

    sample_titles = articles["title"].dropna().head(10).tolist()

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
        "min_pair_similarity": round(
            cluster["min_similarity"], 4
        ),
        "mean_pair_similarity": round(
            cluster["mean_similarity"], 4
        ),
        "sample_titles": " || ".join(
            str(x) for x in sample_titles
        ),
        "verification_status": "needs_manual_review",
    }


def main():
    print("=" * 75)
    print("EVENT TRACKING V2 - TITLE SIMILARITY REFINEMENT")
    print("=" * 75)

    candidates, articles = read_inputs()

    print(f"\nKandidat V1       : {len(candidates):,}")
    print(f"Artikel V1        : {len(articles):,}")

    # Pastikan ID artikel tersedia dan tanggal dapat dibaca.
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

    output_candidates = []
    output_articles = []
    output_noise = []

    topic_event_counters = {}

    print("\nMemisahkan kandidat berdasarkan kemiripan judul...")

    for position, (original_event_id, group) in enumerate(
        articles.groupby("event_id", sort=False), start=1
    ):
        clusters, noise = cluster_event_articles(group)

        topic_id = int(group["topic_id"].iloc[0])
        topic_event_counters.setdefault(topic_id, 0)

        for cluster in clusters:
            topic_event_counters[topic_id] += 1

            new_event_id = (
                f"EVT2-T{topic_id}-"
                f"{topic_event_counters[topic_id]:03d}"
            )

            summary = summarize_cluster(
                cluster,
                new_event_id,
                original_event_id,
            )

            output_candidates.append(summary)

            cluster_articles = cluster["articles"].copy()
            cluster_articles["event_id"] = new_event_id
            cluster_articles["original_event_id"] = original_event_id

            output_articles.append(cluster_articles)

        if not noise.empty:
            noise = noise.copy()
            noise["original_event_id"] = original_event_id
            output_noise.append(noise)

        if position % 20 == 0:
            print(
                f"  Diproses {position}/{articles['event_id'].nunique()} "
                "kandidat V1"
            )

    # Buat folder output baru.
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = BASE_DIR / "outputs" / f"event_tracking_v2_{timestamp}"
    output_dir.mkdir(parents=True, exist_ok=False)

    candidates_v2 = pd.DataFrame(output_candidates)

    if output_articles:
        articles_v2 = pd.concat(
            output_articles, ignore_index=True
        )
    else:
        articles_v2 = pd.DataFrame()

    if output_noise:
        noise_v2 = pd.concat(
            output_noise, ignore_index=True
        )
    else:
        noise_v2 = pd.DataFrame()

    candidates_path = output_dir / "event_candidates_v2.csv"
    articles_path = output_dir / "event_candidate_articles_v2.csv"
    noise_path = output_dir / "event_noise_articles_v2.csv"
    metadata_path = output_dir / "event_tracking_v2_metadata.json"

    candidates_v2.to_csv(
        candidates_path, index=False, encoding="utf-8-sig"
    )

    articles_v2.to_csv(
        articles_path, index=False, encoding="utf-8-sig"
    )

    noise_v2.to_csv(
        noise_path, index=False, encoding="utf-8-sig"
    )

    metadata = {
        "process": "Event Tracking V2",
        "method": "TF-IDF word and character n-grams + cosine similarity + complete-linkage clustering",
        "input_event_candidates": len(candidates),
        "input_candidate_articles": len(articles),
        "output_events": len(candidates_v2),
        "output_event_articles": len(articles_v2),
        "output_noise_articles": len(noise_v2),
        "max_date_gap_days": MAX_DATE_GAP_DAYS,
        "distance_threshold": DISTANCE_THRESHOLD,
        "minimum_cluster_size": MIN_CLUSTER_SIZE,
        "word_weight": WORD_WEIGHT,
        "character_weight": CHAR_WEIGHT,
        "database_modified": False,
        "bertopic_model_modified": False,
        "topic_tracking_modified": False,
        "source_event_tracking": "event_tracking_v1_20261208_104333",
        "output_directory": str(output_dir),
        "generated_at": datetime.now().astimezone().isoformat(),
    }

    metadata_path.write_text(
        json.dumps(metadata, indent=4, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\n" + "=" * 75)
    print("EVENT TRACKING V2 SELESAI")
    print("=" * 75)

    print(f"Kandidat V1          : {len(candidates):,}")
    print(f"Artikel input        : {len(articles):,}")
    print(f"Event V2             : {len(candidates_v2):,}")
    print(f"Artikel dalam event  : {len(articles_v2):,}")
    print(f"Artikel noise        : {len(noise_v2):,}")
    print(f"\nOutput: {output_dir}")

    print("\nFILE OUTPUT:")
    print(f"- {candidates_path.name}")
    print(f"- {articles_path.name}")
    print(f"- {noise_path.name}")
    print(f"- {metadata_path.name}")

    if not candidates_v2.empty:
        print("\n10 KANDIDAT EVENT TERBESAR:")
        display_columns = [
            "event_id",
            "original_event_id",
            "topic_id",
            "start_date",
            "end_date",
            "total_articles",
            "sources_count",
            "mean_pair_similarity",
        ]

        print(
            candidates_v2
            .sort_values("total_articles", ascending=False)
            [display_columns]
            .head(10)
            .to_string(index=False)
        )

    print("\nDatabase dan model tidak diubah.")


if __name__ == "__main__":
    main()
