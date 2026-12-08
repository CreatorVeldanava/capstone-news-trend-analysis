import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer
from sklearn.cluster import AgglomerativeClustering
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


BASE = Path(__file__).resolve().parents[1]
DB_PATH = BASE / "data" / "news.db"
V1_DIR = BASE / "outputs" / "event_tracking_v1_20261208_104333"
EMBEDDING_DIR = (
    BASE / "models" / "embedding_model"
    / "paraphrase-multilingual-MiniLM-L12-v2"
)

OUTPUT_DIR = BASE / "outputs" / (
    "event_tracking_v4_" + datetime.now().strftime("%Y%m%d_%H%M%S")
)

# Parameter awal untuk eksperimen hybrid.
MAX_DATE_GAP_DAYS = 7
DISTANCE_THRESHOLD = 0.48
MIN_EVENT_ARTICLES = 2

WEIGHTS = {
    "semantic": 0.55,
    "word": 0.20,
    "char": 0.10,
    "entity": 0.15,
}

GENERIC_ENTITIES = {
    "indonesia", "jakarta", "pemerintah", "presiden",
    "menteri", "kementerian", "nasional", "daerah",
    "masyarakat", "warga", "masyarakat", "sejumlah",
    "orang", "tim", "nasional", "kabupaten", "provinsi",
    "kota", "polisi", "kepolisian", "polri", "tni",
    "kejaksaan", "pengadilan", "menurut", "terkait",
    "dalam", "hingga", "setelah", "sebelum", "karena",
    "untuk", "dengan", "yang", "dan", "dari", "pada",
    "kepala", "wakil", "menteri", "anggota", "komisi",
    "badan", "direktur", "jenderal", "gubernur",
    "bupati", "wali", "walikota", "camat",
}

CAPITALIZED_PATTERN = re.compile(
    r"\b[A-Z][a-zA-ZÀ-ÿ]+(?:\s+[A-Z][a-zA-ZÀ-ÿ]+){0,3}\b"
)
ACRONYM_PATTERN = re.compile(r"\b[A-Z]{2,8}\b")
TOKEN_PATTERN = re.compile(r"[a-zA-ZÀ-ÿ]{3,}")


def load_articles():
    source_path = V1_DIR / "event_candidate_articles.csv"

    if not source_path.exists():
        raise FileNotFoundError(
            f"File input tidak ditemukan: {source_path}"
        )

    source = pd.read_csv(source_path)
    required = {"event_id", "id", "topic_id", "topic_name", "title"}

    missing = required - set(source.columns)
    if missing:
        raise ValueError(f"Kolom V1 tidak tersedia: {sorted(missing)}")

    source["id"] = pd.to_numeric(source["id"], errors="coerce")
    source = source.dropna(subset=["id"]).copy()
    source["id"] = source["id"].astype(int)

    ids = source["id"].unique().tolist()
    placeholders = ",".join("?" for _ in ids)

    con = sqlite3.connect(
        f"file:{DB_PATH.resolve()}?mode=ro",
        uri=True
    )
    try:
        db = pd.read_sql_query(
            f"""
            SELECT id, summary
            FROM articles
            WHERE id IN ({placeholders})
            """,
            con,
            params=ids
        )
    finally:
        con.close()

    result = source.merge(db, on="id", how="left")
    result["summary"] = result["summary"].fillna("")
    result["title"] = result["title"].fillna("")

    result["combined_text"] = (
        result["title"].astype(str).str.strip()
        + ". "
        + result["summary"].astype(str).str.strip()
    )

    if result["summary"].eq("").any():
        print(
            "PERINGATAN: Ada artikel tanpa summary:",
            int(result["summary"].eq("").sum())
        )

    return result


def extract_entities(title, summary):
    entities = set()

    # Judul: lewati kata pertama karena sering hanya awal kalimat.
    title_words = str(title).split()
    title_for_entities = " ".join(title_words[1:])

    # Summary: lewati kata pertama dengan alasan yang sama.
    summary_words = str(summary).split()
    summary_for_entities = " ".join(summary_words[1:])

    text = title_for_entities + " " + summary_for_entities

    for phrase in CAPITALIZED_PATTERN.findall(text):
        for token in phrase.split():
            clean = token.strip(".,:;()[]{}")
            lower = clean.lower()

            if len(clean) >= 3 and lower not in GENERIC_ENTITIES:
                entities.add(lower)

    for acronym in ACRONYM_PATTERN.findall(text):
        entities.add(acronym.lower())

    return entities


def jaccard_similarity(left, right):
    if not left or not right:
        return 0.0

    union = left | right
    if not union:
        return 0.0

    return len(left & right) / len(union)


def build_similarity_matrix(group, embeddings):
    texts = group["combined_text"].tolist()

    semantic = cosine_similarity(embeddings)
    semantic = np.clip(semantic, 0.0, 1.0)

    word_vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        min_df=1,
        max_features=12000,
        sublinear_tf=True
    )

    char_vectorizer = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(3, 5),
        min_df=1,
        max_features=16000,
        sublinear_tf=True
    )

    word_matrix = word_vectorizer.fit_transform(texts)
    char_matrix = char_vectorizer.fit_transform(texts)

    word_sim = cosine_similarity(word_matrix)
    char_sim = cosine_similarity(char_matrix)

    entities = [
        extract_entities(row["title"], row["summary"])
        for _, row in group.iterrows()
    ]

    n = len(group)
    entity_sim = np.zeros((n, n), dtype=float)

    for i in range(n):
        for j in range(i, n):
            score = jaccard_similarity(entities[i], entities[j])
            entity_sim[i, j] = score
            entity_sim[j, i] = score

    combined = (
        WEIGHTS["semantic"] * semantic
        + WEIGHTS["word"] * word_sim
        + WEIGHTS["char"] * char_sim
        + WEIGHTS["entity"] * entity_sim
    )

    combined = np.clip(combined, 0.0, 1.0)

    return combined, semantic, word_sim, char_sim, entity_sim


def parse_dates(group):
    if "published_at" in group.columns:
        dates = pd.to_datetime(
            group["published_at"],
            errors="coerce",
            utc=True
        ).dt.tz_convert("Asia/Jakarta").dt.tz_localize(None)
    else:
        dates = pd.Series(pd.NaT, index=group.index)

    if "tanggal" in group.columns:
        fallback = pd.to_datetime(
            group["tanggal"],
            errors="coerce"
        )
        dates = dates.fillna(fallback)

    return dates


def cluster_family(family, embeddings):
    family = family.reset_index(drop=True)
    n = len(family)

    if n < MIN_EVENT_ARTICLES:
        return [], list(range(n)), None

    combined, semantic, word, char, entity = (
        build_similarity_matrix(family, embeddings)
    )

    dates = parse_dates(family)

    # Artikel yang terlalu berjauhan tidak boleh langsung dipasangkan.
    distance = 1.0 - combined

    for i in range(n):
        for j in range(i + 1, n):
            if pd.notna(dates.iloc[i]) and pd.notna(dates.iloc[j]):
                gap = abs((dates.iloc[i] - dates.iloc[j]).days)

                if gap > MAX_DATE_GAP_DAYS:
                    distance[i, j] = 1.0
                    distance[j, i] = 1.0

    np.fill_diagonal(distance, 0.0)

    model = AgglomerativeClustering(
        n_clusters=None,
        metric="precomputed",
        linkage="average",
        distance_threshold=DISTANCE_THRESHOLD
    )

    labels = model.fit_predict(distance)

    clusters = []
    noise = []

    for label in sorted(set(labels)):
        indices = np.where(labels == label)[0].tolist()

        if len(indices) >= MIN_EVENT_ARTICLES:
            clusters.append(indices)
        else:
            noise.extend(indices)

    metrics = {
        "combined": combined,
        "semantic": semantic,
        "word": word,
        "char": char,
        "entity": entity,
        "distance": distance,
    }

    return clusters, noise, metrics


def main():
    print("=" * 75)
    print("EVENT TRACKING V4 - HYBRID EVENT MATCHING")
    print("=" * 75)

    for path in [DB_PATH, V1_DIR, EMBEDDING_DIR]:
        if not path.exists():
            raise FileNotFoundError(f"Lokasi tidak ditemukan: {path}")

    data = load_articles()

    print("\nJumlah kandidat V1 :", data["event_id"].nunique())
    print("Jumlah artikel     :", len(data))
    print("Artikel unik       :", data["id"].nunique())

    print("\nMemuat embedding model lokal...")
    encoder = SentenceTransformer(
        str(EMBEDDING_DIR),
        local_files_only=True
    )
    print("Model berhasil dimuat.")

    print("\nMenghitung embedding judul + summary...")
    all_embeddings = encoder.encode(
        data["combined_text"].tolist(),
        batch_size=64,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True
    )

    print("Ukuran embedding:", all_embeddings.shape)

    embedding_by_id = {
        int(article_id): all_embeddings[i]
        for i, article_id in enumerate(data["id"].tolist())
    }

    candidate_rows = []
    article_rows = []
    noise_rows = []
    pair_rows = []

    family_counter = 0
    event_counter = 0

    families = data.groupby("event_id", sort=False)

    print("\nMemproses kandidat V1...")

    for family_id, family in families:
        family = family.reset_index(drop=True)
        family_counter += 1

        family_embeddings = np.vstack([
            embedding_by_id[int(article_id)]
            for article_id in family["id"]
        ])

        clusters, noise, metrics = cluster_family(
            family,
            family_embeddings
        )

        topic_id = family["topic_id"].iloc[0]
        topic_name = family["topic_name"].iloc[0]

        for cluster_indices in clusters:
            event_counter += 1

            event_id = (
                f"EVT4-T{topic_id}-F{family_counter:03d}"
                f"-E{event_counter:03d}"
            )

            subset = family.iloc[cluster_indices].copy()
            subset_dates = parse_dates(subset)

            valid_dates = subset_dates.dropna()
            start_date = (
                valid_dates.min().strftime("%Y-%m-%d")
                if len(valid_dates) else ""
            )
            end_date = (
                valid_dates.max().strftime("%Y-%m-%d")
                if len(valid_dates) else ""
            )

            matrix = metrics["combined"][np.ix_(
                cluster_indices, cluster_indices
            )]

            upper = matrix[np.triu_indices(len(cluster_indices), k=1)]
            mean_similarity = (
                float(upper.mean()) if len(upper) else 1.0
            )

            semantic_matrix = metrics["semantic"][np.ix_(
                cluster_indices, cluster_indices
            )]
            semantic_upper = semantic_matrix[
                np.triu_indices(len(cluster_indices), k=1)
            ]
            mean_semantic = (
                float(semantic_upper.mean())
                if len(semantic_upper) else 1.0
            )

            sources = sorted(
                subset["source"].dropna().astype(str).unique().tolist()
            ) if "source" in subset.columns else []

            titles = subset["title"].astype(str).tolist()

            candidate_rows.append({
                "event_id": event_id,
                "event_family_id": str(family_id),
                "topic_id": topic_id,
                "topic_name": topic_name,
                "start_date": start_date,
                "end_date": end_date,
                "total_articles": len(subset),
                "sources_count": len(sources),
                "sources": " | ".join(sources),
                "mean_hybrid_similarity": round(mean_similarity, 4),
                "mean_semantic_similarity": round(mean_semantic, 4),
                "sample_titles": " || ".join(titles[:5]),
            })

            for _, row in subset.iterrows():
                article_rows.append({
                    "event_id": event_id,
                    "event_family_id": str(family_id),
                    "id": row["id"],
                    "tanggal": row.get("tanggal", ""),
                    "published_at": row.get("published_at", ""),
                    "source": row.get("source", ""),
                    "title": row["title"],
                    "summary": row["summary"],
                    "topic_id": row["topic_id"],
                    "topic_name": row["topic_name"],
                })

            # Catat kemiripan pasangan untuk audit, bukan untuk mengubah DB.
            for a in range(len(cluster_indices)):
                for b in range(a + 1, len(cluster_indices)):
                    i = cluster_indices[a]
                    j = cluster_indices[b]

                    pair_rows.append({
                        "event_id": event_id,
                        "article_id_1": int(family.iloc[i]["id"]),
                        "article_id_2": int(family.iloc[j]["id"]),
                        "hybrid_similarity": round(
                            float(metrics["combined"][i, j]), 4
                        ),
                        "semantic_similarity": round(
                            float(metrics["semantic"][i, j]), 4
                        ),
                        "word_similarity": round(
                            float(metrics["word"][i, j]), 4
                        ),
                        "char_similarity": round(
                            float(metrics["char"][i, j]), 4
                        ),
                        "entity_similarity": round(
                            float(metrics["entity"][i, j]), 4
                        ),
                    })

        for index in noise:
            row = family.iloc[index]

            noise_rows.append({
                "event_family_id": str(family_id),
                "id": row["id"],
                "tanggal": row.get("tanggal", ""),
                "published_at": row.get("published_at", ""),
                "source": row.get("source", ""),
                "title": row["title"],
                "summary": row["summary"],
                "topic_id": row["topic_id"],
                "topic_name": row["topic_name"],
            })

    OUTPUT_DIR.mkdir(parents=True, exist_ok=False)

    candidates = pd.DataFrame(candidate_rows)
    articles = pd.DataFrame(article_rows)
    noise = pd.DataFrame(noise_rows)
    pairs = pd.DataFrame(pair_rows)

    candidates.to_csv(
        OUTPUT_DIR / "event_candidates_v4.csv",
        index=False,
        encoding="utf-8-sig"
    )
    articles.to_csv(
        OUTPUT_DIR / "event_candidate_articles_v4.csv",
        index=False,
        encoding="utf-8-sig"
    )
    noise.to_csv(
        OUTPUT_DIR / "event_noise_articles_v4.csv",
        index=False,
        encoding="utf-8-sig"
    )
    pairs.to_csv(
        OUTPUT_DIR / "event_pair_similarity_v4.csv",
        index=False,
        encoding="utf-8-sig"
    )

    assigned_count = len(articles)
    noise_count = len(noise)
    total = assigned_count + noise_count

    metadata = {
        "method": "Hybrid event matching",
        "input": str(V1_DIR),
        "database": str(DB_PATH),
        "database_mode": "read-only",
        "embedding_model": str(EMBEDDING_DIR),
        "input_articles": int(total),
        "input_families": int(family_counter),
        "event_count": int(len(candidates)),
        "assigned_articles": int(assigned_count),
        "noise_articles": int(noise_count),
        "assigned_percentage": round(
            assigned_count / total * 100, 2
        ) if total else 0,
        "noise_percentage": round(
            noise_count / total * 100, 2
        ) if total else 0,
        "max_date_gap_days": MAX_DATE_GAP_DAYS,
        "distance_threshold": DISTANCE_THRESHOLD,
        "min_event_articles": MIN_EVENT_ARTICLES,
        "weights": WEIGHTS,
        "output_directory": str(OUTPUT_DIR),
    }

    with open(
        OUTPUT_DIR / "event_tracking_v4_metadata.json",
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(metadata, file, indent=4, ensure_ascii=False)

    print("\n" + "=" * 75)
    print("HASIL EVENT TRACKING V4")
    print("=" * 75)
    print("Kandidat V1       :", family_counter)
    print("Jumlah event V4   :", len(candidates))
    print("Artikel input     :", total)
    print("Artikel dalam event:", assigned_count)
    print("Artikel noise     :", noise_count)
    print(
        "Persentase event  :",
        metadata["assigned_percentage"], "%"
    )
    print(
        "Persentase noise  :",
        metadata["noise_percentage"], "%"
    )

    print("\n10 EVENT TERBESAR:")
    if not candidates.empty:
        top = candidates.sort_values(
            "total_articles",
            ascending=False
        ).head(10)

        for _, row in top.iterrows():
            print(
                f"\n{row['event_id']} | "
                f"{row['total_articles']} artikel | "
                f"{row['start_date']} - {row['end_date']}"
            )
            print("Family :", row["event_family_id"])
            print("Topik  :", row["topic_name"])
            print("Judul  :", row["sample_titles"][:300])

    print("\nFolder output:", OUTPUT_DIR)
    print("Database tidak diubah.")
    print("Model BERTopic tidak diubah.")
    print("Eksperimen V1, V2, dan V3 tetap dipertahankan.")
    print("\nEVENT TRACKING V4 SELESAI")


if __name__ == "__main__":
    main()
