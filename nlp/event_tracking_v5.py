import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from sentence_transformers import SentenceTransformer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


# ============================================================
# KONFIGURASI
# ============================================================

BASE = Path(__file__).resolve().parents[1]

DB_PATH = BASE / "data" / "news.db"

V1_DIR = (
    BASE / "outputs"
    / "event_tracking_v1_20261208_104333"
)

EMBEDDING_DIR = (
    BASE / "models"
    / "embedding_model"
    / "paraphrase-multilingual-MiniLM-L12-v2"
)

OUTPUT_DIR = (
    BASE / "outputs"
    / (
        "event_tracking_v5_"
        + datetime.now().strftime("%Y%m%d_%H%M%S")
    )
)

# Kandidat hubungan antarartikel.
# Angka ini adalah aturan awal konservatif untuk membentuk
# graf kandidat, bukan klaim akurasi hasil akhir.

FAMILY_SEMANTIC_MIN = 0.72
FAMILY_HYBRID_MIN = 0.58
FAMILY_GAP_DAYS = 21

STRONG_SEMANTIC_MIN = 0.84
STRONG_HYBRID_MIN = 0.58
STRONG_GAP_DAYS = 10

SUBEVENT_SEMANTIC_MIN = 0.70
SUBEVENT_HYBRID_MIN = 0.66
SUBEVENT_GAP_DAYS = 7

MIN_FAMILY_ARTICLES = 2
MIN_SUBEVENT_ARTICLES = 2

# Bobot kemiripan.
WEIGHTS = {
    "semantic": 0.50,
    "word": 0.20,
    "char": 0.10,
    "entity": 0.20,
}

GENERIC_TERMS = {
    "indonesia", "jakarta", "pemerintah", "presiden",
    "menteri", "kementerian", "nasional", "daerah",
    "masyarakat", "warga", "sejumlah", "orang",
    "tim", "kabupaten", "provinsi", "kota",
    "polisi", "kepolisian", "polri", "tni",
    "kejaksaan", "pengadilan", "menurut", "terkait",
    "dalam", "hingga", "setelah", "sebelum",
    "karena", "untuk", "dengan", "yang", "dan",
    "dari", "pada", "kepala", "wakil", "anggota",
    "komisi", "badan", "direktur", "jenderal",
    "gubernur", "bupati", "wali", "walikota",
    "camat", "kabarnya", "diketahui", "tersebut",
    "mengatakan", "ungkap", "sebut", "jelaskan",
    "hari", "ini", "kemarin", "besok",
}

CAPITALIZED_PATTERN = re.compile(
    r"\b[A-Z][a-zA-ZÀ-ÿ]+"
    r"(?:\s+[A-Z][a-zA-ZÀ-ÿ]+){0,3}\b"
)

ACRONYM_PATTERN = re.compile(r"\b[A-Z]{2,8}\b")

TOKEN_PATTERN = re.compile(r"[a-zA-ZÀ-ÿ]{3,}")


# ============================================================
# UTILITAS
# ============================================================

def log(message):
    print(message, flush=True)


def safe_text(value):
    if pd.isna(value):
        return ""
    return str(value).strip()


def extract_entities(title, summary):
    """
    Ekstraksi entitas berbasis pola nama dan akronim.

    Ini bukan NER model. Hasilnya digunakan sebagai sinyal
    pencocokan, bukan sebagai identitas yang dianggap pasti.
    """

    text = safe_text(title) + " " + safe_text(summary)

    entities = set()

    for phrase in CAPITALIZED_PATTERN.findall(text):
        for token in phrase.split():
            clean = token.strip(".,:;()[]{}")
            lower = clean.lower()

            if (
                len(clean) >= 3
                and lower not in GENERIC_TERMS
            ):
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


def overlap_similarity(left, right):
    """
    Overlap coefficient membantu mendeteksi pasangan berita
    yang berbagi beberapa entitas penting.
    """

    if not left or not right:
        return 0.0

    denominator = min(len(left), len(right))

    if denominator == 0:
        return 0.0

    return len(left & right) / denominator


def parse_dates(data):
    if "published_at" in data.columns:
        dates = pd.to_datetime(
            data["published_at"],
            errors="coerce",
            utc=True
        )

        dates = (
            dates.dt.tz_convert("Asia/Jakarta")
            .dt.tz_localize(None)
        )
    else:
        dates = pd.Series(
            pd.NaT,
            index=data.index
        )

    if "tanggal" in data.columns:
        fallback = pd.to_datetime(
            data["tanggal"],
            errors="coerce"
        )

        dates = dates.fillna(fallback)

    return dates


# ============================================================
# MEMUAT ARTIKEL
# ============================================================

def load_articles():
    source_path = (
        V1_DIR / "event_candidate_articles.csv"
    )

    if not source_path.exists():
        raise FileNotFoundError(source_path)

    source = pd.read_csv(source_path)

    required = {
        "event_id",
        "id",
        "topic_id",
        "topic_name",
        "title",
    }

    missing = required - set(source.columns)

    if missing:
        raise ValueError(
            f"Kolom V1 tidak tersedia: {sorted(missing)}"
        )

    source["id"] = pd.to_numeric(
        source["id"],
        errors="coerce"
    )

    source = source.dropna(subset=["id"]).copy()
    source["id"] = source["id"].astype(int)

    if source["id"].duplicated().any():
        duplicates = int(
            source["id"].duplicated().sum()
        )

        raise ValueError(
            f"Ditemukan {duplicates} ID artikel duplikat. "
            "Proses dihentikan agar tidak terjadi "
            "penggandaan data."
        )

    ids = source["id"].tolist()

    if not ids:
        raise ValueError("Tidak ada artikel untuk diproses.")

    placeholders = ",".join("?" for _ in ids)

    connection = sqlite3.connect(
        f"file:{DB_PATH.resolve()}?mode=ro",
        uri=True
    )

    try:
        database = pd.read_sql_query(
            f"""
            SELECT id, summary
            FROM articles
            WHERE id IN ({placeholders})
            """,
            connection,
            params=ids
        )
    finally:
        connection.close()

    result = source.merge(
        database,
        on="id",
        how="left",
        validate="one_to_one"
    )

    result["title"] = result["title"].apply(safe_text)
    result["summary"] = result["summary"].apply(safe_text)

    result["combined_text"] = (
        result["title"] + ". " + result["summary"]
    ).str.strip()

    missing_summary = int(
        result["summary"].eq("").sum()
    )

    log(f"Artikel tanpa summary: {missing_summary}")

    if result["combined_text"].str.strip().eq("").any():
        raise ValueError(
            "Ada artikel tanpa judul dan summary."
        )

    result["date_parsed"] = parse_dates(result)

    return result.reset_index(drop=True)


# ============================================================
# PEMBENTUKAN MATRIKS KEMIRIPAN GLOBAL
# ============================================================

def build_similarity_matrices(data, embeddings):
    texts = data["combined_text"].tolist()

    log("Menghitung kemiripan semantic...")

    semantic = cosine_similarity(embeddings)
    semantic = np.clip(semantic, 0.0, 1.0)

    log("Menghitung TF-IDF word n-gram...")

    word_vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        min_df=1,
        max_features=12000,
        sublinear_tf=True
    )

    word_matrix = word_vectorizer.fit_transform(texts)
    word = cosine_similarity(word_matrix)

    log("Menghitung TF-IDF character n-gram...")

    char_vectorizer = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(3, 5),
        min_df=1,
        max_features=16000,
        sublinear_tf=True
    )

    char_matrix = char_vectorizer.fit_transform(texts)
    char = cosine_similarity(char_matrix)

    log("Mengekstraksi entitas...")

    entities = [
        extract_entities(row["title"], row["summary"])
        for _, row in data.iterrows()
    ]

    n = len(data)
    entity = np.zeros((n, n), dtype=np.float32)

    for i in range(n):
        for j in range(i, n):
            jac = jaccard_similarity(
                entities[i], entities[j]
            )

            overlap = overlap_similarity(
                entities[i], entities[j]
            )

            score = (0.5 * jac) + (0.5 * overlap)

            entity[i, j] = score
            entity[j, i] = score

    log("Menggabungkan seluruh skor...")

    combined = (
        WEIGHTS["semantic"] * semantic
        + WEIGHTS["word"] * word
        + WEIGHTS["char"] * char
        + WEIGHTS["entity"] * entity
    )

    combined = np.clip(combined, 0.0, 1.0)

    return {
        "semantic": semantic,
        "word": word,
        "char": char,
        "entity": entity,
        "combined": combined,
        "entities": entities,
    }


# ============================================================
# PEMBENTUKAN GRAF GLOBAL
# ============================================================

class UnionFind:

    def __init__(self, size):
        self.parent = list(range(size))
        self.size = [1] * size

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[
                self.parent[x]
            ]
            x = self.parent[x]

        return x

    def union(self, a, b):
        root_a = self.find(a)
        root_b = self.find(b)

        if root_a == root_b:
            return False

        if self.size[root_a] < self.size[root_b]:
            root_a, root_b = root_b, root_a

        self.parent[root_b] = root_a
        self.size[root_a] += self.size[root_b]

        return True


def date_gap_days(dates, i, j):
    left = dates.iloc[i]
    right = dates.iloc[j]

    if pd.isna(left) or pd.isna(right):
        return None

    return abs((left - right).days)


def generate_pair_candidates(data, matrices):
    """
    Membentuk pasangan kandidat dari seluruh artikel.

    Tidak lagi menggunakan event_id V1 sebagai batas
    pencarian pasangan.
    """

    semantic = matrices["semantic"]
    combined = matrices["combined"]
    word = matrices["word"]
    entity = matrices["entity"]

    dates = data["date_parsed"]

    n = len(data)
    pairs = {}

    TOP_K = 25

    log("Mencari tetangga semantic dan hybrid...")

    for i in range(n):
        semantic_order = np.argsort(
            semantic[i]
        )[::-1]

        hybrid_order = np.argsort(
            combined[i]
        )[::-1]

        neighbors = set(
            semantic_order[1:TOP_K + 1].tolist()
        )

        neighbors.update(
            hybrid_order[1:TOP_K + 1].tolist()
        )

        for j in neighbors:
            if i == j:
                continue

            a, b = sorted((i, j))

            if (a, b) in pairs:
                continue

            gap = date_gap_days(dates, a, b)

            sem = float(semantic[a, b])
            hybrid = float(combined[a, b])
            lexical = float(word[a, b])
            ent = float(entity[a, b])

            pairs[(a, b)] = {
                "i": a,
                "j": b,
                "date_gap_days": gap,
                "semantic_similarity": sem,
                "word_similarity": lexical,
                "char_similarity": float(
                    matrices["char"][a, b]
                ),
                "entity_similarity": ent,
                "hybrid_similarity": hybrid,
            }

    return list(pairs.values())


# ============================================================
# ATURAN HUBUNGAN EVENT FAMILY
# ============================================================

def family_edge(pair):
    gap = pair["date_gap_days"]

    # Jika tanggal tidak tersedia, jangan otomatis menolak.
    # Namun, gunakan aturan kemiripan yang lebih kuat.
    if gap is None:
        return (
            pair["semantic_similarity"] >= 0.88
            and pair["hybrid_similarity"] >= 0.68
        )

    normal_match = (
        pair["semantic_similarity"]
        >= FAMILY_SEMANTIC_MIN
        and pair["hybrid_similarity"]
        >= FAMILY_HYBRID_MIN
        and gap <= FAMILY_GAP_DAYS
        and (
            pair["word_similarity"] >= 0.08
            or pair["entity_similarity"] >= 0.08
        )
    )

    strong_match = (
        pair["semantic_similarity"]
        >= STRONG_SEMANTIC_MIN
        and pair["hybrid_similarity"]
        >= STRONG_HYBRID_MIN
        and gap <= STRONG_GAP_DAYS
    )

    return normal_match or strong_match


def subevent_edge(pair):
    gap = pair["date_gap_days"]

    if gap is None:
        return (
            pair["semantic_similarity"] >= 0.90
            and pair["hybrid_similarity"] >= 0.72
        )

    return (
        pair["semantic_similarity"]
        >= SUBEVENT_SEMANTIC_MIN
        and pair["hybrid_similarity"]
        >= SUBEVENT_HYBRID_MIN
        and gap <= SUBEVENT_GAP_DAYS
    )


# ============================================================
# MEMBENTUK EVENT FAMILY
# ============================================================

def build_families(data, pairs):
    uf = UnionFind(len(data))

    accepted = []

    # Pasangan dengan bukti terkuat diproses lebih dahulu.
    ordered = sorted(
        pairs,
        key=lambda x: (
            x["hybrid_similarity"],
            x["semantic_similarity"],
        ),
        reverse=True
    )

    for pair in ordered:
        if family_edge(pair):
            merged = uf.union(
                pair["i"],
                pair["j"]
            )

            if merged:
                accepted.append(pair)

    components = {}

    for index in range(len(data)):
        root = uf.find(index)
        components.setdefault(root, []).append(index)

    families = [
        indices
        for indices in components.values()
        if len(indices) >= MIN_FAMILY_ARTICLES
    ]

    families.sort(
        key=lambda x: (
            len(x),
            -min(x)
        ),
        reverse=True
    )

    return families, accepted


# ============================================================
# MEMBENTUK SUB-EVENT DI DALAM FAMILY
# ============================================================

def build_subevents(family_indices, pairs):
    uf = UnionFind(len(family_indices))

    local_position = {
        global_index: local_index
        for local_index, global_index
        in enumerate(family_indices)
    }

    accepted = []

    for pair in pairs:
        i = pair["i"]
        j = pair["j"]

        if i not in local_position or j not in local_position:
            continue

        if subevent_edge(pair):
            a = local_position[i]
            b = local_position[j]

            if uf.union(a, b):
                accepted.append(pair)

    components = {}

    for local_index in range(len(family_indices)):
        root = uf.find(local_index)
        components.setdefault(root, []).append(
            family_indices[local_index]
        )

    subevents = [
        indices
        for indices in components.values()
        if len(indices) >= MIN_SUBEVENT_ARTICLES
    ]

    subevents.sort(
        key=lambda x: (
            len(x),
            -min(x)
        ),
        reverse=True
    )

    return subevents, accepted


# ============================================================
# RINGKASAN KELOMPOK
# ============================================================

def group_date_range(data, indices):
    dates = data.iloc[indices]["date_parsed"].dropna()

    if dates.empty:
        return "", ""

    return (
        dates.min().strftime("%Y-%m-%d"),
        dates.max().strftime("%Y-%m-%d")
    )


def group_similarity(indices, matrices):
    if len(indices) < 2:
        return 1.0, 1.0

    hybrid = matrices["combined"][
        np.ix_(indices, indices)
    ]

    semantic = matrices["semantic"][
        np.ix_(indices, indices)
    ]

    upper = np.triu_indices(len(indices), k=1)

    return (
        float(hybrid[upper].mean()),
        float(semantic[upper].mean())
    )


def group_sources(data, indices):
    subset = data.iloc[indices]

    if "source" not in subset.columns:
        return []

    return sorted(
        subset["source"]
        .dropna()
        .astype(str)
        .unique()
        .tolist()
    )


def group_titles(data, indices, limit=8):
    subset = data.iloc[indices]

    return " || ".join(
        subset["title"].astype(str).head(limit).tolist()
    )


# ============================================================
# OUTPUT
# ============================================================

def main():
    log("=" * 78)
    log("EVENT TRACKING V5 - HIERARCHICAL GLOBAL EVENT DETECTION")
    log("=" * 78)

    for path in [DB_PATH, V1_DIR, EMBEDDING_DIR]:
        if not path.exists():
            raise FileNotFoundError(
                f"Lokasi tidak ditemukan: {path}"
            )

    data = load_articles()

    log(f"\nTotal artikel             : {len(data)}")
    log(f"ID artikel unik           : {data['id'].nunique()}")
    log(f"Kandidat V1               : {data['event_id'].nunique()}")
    log(f"Topik BERTopic            : {data['topic_id'].nunique()}")

    log("\nMemuat embedding model lokal...")

    encoder = SentenceTransformer(
        str(EMBEDDING_DIR),
        local_files_only=True
    )

    log("Model berhasil dimuat.")

    log("\nMenghitung embedding artikel...")

    embeddings = encoder.encode(
        data["combined_text"].tolist(),
        batch_size=64,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True
    )

    log(f"Ukuran embedding: {embeddings.shape}")

    matrices = build_similarity_matrices(
        data,
        embeddings
    )

    log("\nMembentuk pasangan kandidat global...")

    pairs = generate_pair_candidates(
        data,
        matrices
    )

    log(f"Pasangan kandidat: {len(pairs)}")

    log("\nMembentuk event family...")

    families, family_edges = build_families(
        data,
        pairs
    )

    log(f"Event family ditemukan: {len(families)}")

    family_id_by_index = {}
    subevent_id_by_index = {}

    family_rows = []
    subevent_rows = []
    assignment_rows = []

    family_pair_rows = []
    subevent_pair_rows = []

    all_family_articles = set()

    for family_number, indices in enumerate(
        families, start=1
    ):
        family_id = f"FAM-{family_number:04d}"

        all_family_articles.update(indices)

        for index in indices:
            family_id_by_index[index] = family_id

        start_date, end_date = group_date_range(
            data, indices
        )

        hybrid_mean, semantic_mean = group_similarity(
            indices, matrices
        )

        sources = group_sources(data, indices)

        family_rows.append({
            "event_family_id": family_id,
            "start_date": start_date,
            "end_date": end_date,
            "total_articles": len(indices),
            "sources_count": len(sources),
            "sources": " | ".join(sources),
            "mean_hybrid_similarity": round(
                hybrid_mean, 4
            ),
            "mean_semantic_similarity": round(
                semantic_mean, 4
            ),
            "topic_ids": " | ".join(
                sorted(
                    data.iloc[indices]["topic_id"]
                    .dropna()
                    .astype(str)
                    .unique()
                )
            ),
            "topic_names": " | ".join(
                sorted(
                    data.iloc[indices]["topic_name"]
                    .dropna()
                    .astype(str)
                    .unique()
                )
            ),
            "sample_titles": group_titles(
                data, indices
            ),
        })

        subevents, subevent_edges = build_subevents(
            indices,
            pairs
        )

        for subevent_number, sub_indices in enumerate(
            subevents, start=1
        ):
            subevent_id = (
                f"{family_id}-SE{subevent_number:03d}"
            )

            for index in sub_indices:
                subevent_id_by_index[index] = subevent_id

            se_start, se_end = group_date_range(
                data, sub_indices
            )

            se_hybrid, se_semantic = group_similarity(
                sub_indices, matrices
            )

            se_sources = group_sources(
                data, sub_indices
            )

            subevent_rows.append({
                "event_family_id": family_id,
                "subevent_id": subevent_id,
                "start_date": se_start,
                "end_date": se_end,
                "total_articles": len(sub_indices),
                "sources_count": len(se_sources),
                "sources": " | ".join(se_sources),
                "mean_hybrid_similarity": round(
                    se_hybrid, 4
                ),
                "mean_semantic_similarity": round(
                    se_semantic, 4
                ),
                "sample_titles": group_titles(
                    data, sub_indices
                ),
            })

    # Semua artikel dipertahankan.
    for index, row in data.iterrows():
        family_id = family_id_by_index.get(index, "")
        subevent_id = subevent_id_by_index.get(index, "")

        if subevent_id:
            status = "assigned_to_subevent"
        elif family_id:
            status = "family_member_unclustered"
        else:
            status = "unclassified"

        assignment_rows.append({
            "id": int(row["id"]),
            "title": row["title"],
            "summary": row["summary"],
            "published_at": row.get("published_at", ""),
            "tanggal": row.get("tanggal", ""),
            "source": row.get("source", ""),
            "original_v1_event_id": row["event_id"],
            "topic_id": row["topic_id"],
            "topic_name": row["topic_name"],
            "event_family_id": family_id,
            "subevent_id": subevent_id,
            "assignment_status": status,
        })

    # Simpan pasangan yang membentuk family.
    for pair in family_edges:
        family_id = family_id_by_index.get(
            pair["i"], ""
        )

        family_pair_rows.append({
            "event_family_id": family_id,
            "article_id_1": int(
                data.iloc[pair["i"]]["id"]
            ),
            "article_id_2": int(
                data.iloc[pair["j"]]["id"]
            ),
            **{
                key: round(value, 4)
                if isinstance(value, float)
                else value
                for key, value in pair.items()
                if key not in {"i", "j"}
            }
        })

    # Simpan pasangan yang membentuk sub-event.
    for family_number, indices in enumerate(
        families, start=1
    ):
        family_id = f"FAM-{family_number:04d}"

        _, accepted = build_subevents(
            indices,
            pairs
        )

        for pair in accepted:
            subevent_pair_rows.append({
                "event_family_id": family_id,
                "subevent_id": subevent_id_by_index.get(
                    pair["i"], ""
                ),
                "article_id_1": int(
                    data.iloc[pair["i"]]["id"]
                ),
                "article_id_2": int(
                    data.iloc[pair["j"]]["id"]
                ),
                **{
                    key: round(value, 4)
                    if isinstance(value, float)
                    else value
                    for key, value in pair.items()
                    if key not in {"i", "j"}
                }
            })

    # Audit pasangan kandidat.
    pair_audit_rows = []

    for pair in pairs:
        i = pair["i"]
        j = pair["j"]

        family_match = family_id_by_index.get(i, "")
        same_family = (
            bool(family_match)
            and family_match == family_id_by_index.get(j, "")
        )

        subevent_match = subevent_id_by_index.get(i, "")
        same_subevent = (
            bool(subevent_match)
            and subevent_match == subevent_id_by_index.get(j, "")
        )

        pair_audit_rows.append({
            "article_id_1": int(data.iloc[i]["id"]),
            "title_1": data.iloc[i]["title"],
            "article_id_2": int(data.iloc[j]["id"]),
            "title_2": data.iloc[j]["title"],
            "date_gap_days": pair["date_gap_days"],
            "semantic_similarity": round(
                pair["semantic_similarity"], 4
            ),
            "word_similarity": round(
                pair["word_similarity"], 4
            ),
            "char_similarity": round(
                pair["char_similarity"], 4
            ),
            "entity_similarity": round(
                pair["entity_similarity"], 4
            ),
            "hybrid_similarity": round(
                pair["hybrid_similarity"], 4
            ),
            "same_event_family": same_family,
            "same_subevent": same_subevent,
        })

    # Buat output baru tanpa menimpa eksperimen lama.
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=False
    )

    families_df = pd.DataFrame(family_rows)
    subevents_df = pd.DataFrame(subevent_rows)
    assignments_df = pd.DataFrame(assignment_rows)

    unclassified_df = assignments_df[
        assignments_df["assignment_status"].eq(
            "unclassified"
        )
    ].copy()

    family_pairs_df = pd.DataFrame(
        family_pair_rows
    )

    subevent_pairs_df = pd.DataFrame(
        subevent_pair_rows
    )

    pair_audit_df = pd.DataFrame(
        pair_audit_rows
    )

    # Simpan seluruh hasil.
    families_df.to_csv(
        OUTPUT_DIR / "event_families_v5.csv",
        index=False,
        encoding="utf-8-sig"
    )

    subevents_df.to_csv(
        OUTPUT_DIR / "event_subevents_v5.csv",
        index=False,
        encoding="utf-8-sig"
    )

    assignments_df.to_csv(
        OUTPUT_DIR / "event_article_assignments_v5.csv",
        index=False,
        encoding="utf-8-sig"
    )

    unclassified_df.to_csv(
        OUTPUT_DIR / "event_unclassified_articles_v5.csv",
        index=False,
        encoding="utf-8-sig"
    )

    family_pairs_df.to_csv(
        OUTPUT_DIR / "event_family_edges_v5.csv",
        index=False,
        encoding="utf-8-sig"
    )

    subevent_pairs_df.to_csv(
        OUTPUT_DIR / "event_subevent_edges_v5.csv",
        index=False,
        encoding="utf-8-sig"
    )

    pair_audit_df.to_csv(
        OUTPUT_DIR / "event_pair_audit_v5.csv",
        index=False,
        encoding="utf-8-sig"
    )

    # Metadata.
    assigned_family_count = len(
        assignments_df[
            assignments_df["event_family_id"].ne("")
        ]
    )

    assigned_subevent_count = len(
        assignments_df[
            assignments_df["subevent_id"].ne("")
        ]
    )

    unclassified_count = len(unclassified_df)
    total_articles = len(assignments_df)

    metadata = {
        "method": "Hierarchical Global Event Detection",
        "version": "V5",
        "input": str(V1_DIR),
        "database": str(DB_PATH),
        "database_mode": "read-only",
        "embedding_model": str(EMBEDDING_DIR),
        "input_articles": int(total_articles),
        "input_v1_candidates": int(
            data["event_id"].nunique()
        ),
        "global_candidate_pairs": int(len(pairs)),
        "event_family_count": int(len(families_df)),
        "subevent_count": int(len(subevents_df)),
        "articles_assigned_to_family": int(
            assigned_family_count
        ),
        "articles_assigned_to_subevent": int(
            assigned_subevent_count
        ),
        "articles_unclassified": int(
            unclassified_count
        ),
        "family_coverage_percentage": round(
            assigned_family_count / total_articles * 100,
            2
        ) if total_articles else 0,
        "subevent_coverage_percentage": round(
            assigned_subevent_count / total_articles * 100,
            2
        ) if total_articles else 0,
        "unclassified_percentage": round(
            unclassified_count / total_articles * 100,
            2
        ) if total_articles else 0,
        "parameters": {
            "family_semantic_min": FAMILY_SEMANTIC_MIN,
            "family_hybrid_min": FAMILY_HYBRID_MIN,
            "family_gap_days": FAMILY_GAP_DAYS,
            "strong_semantic_min": STRONG_SEMANTIC_MIN,
            "strong_hybrid_min": STRONG_HYBRID_MIN,
            "strong_gap_days": STRONG_GAP_DAYS,
            "subevent_semantic_min": SUBEVENT_SEMANTIC_MIN,
            "subevent_hybrid_min": SUBEVENT_HYBRID_MIN,
            "subevent_gap_days": SUBEVENT_GAP_DAYS,
            "min_family_articles": MIN_FAMILY_ARTICLES,
            "min_subevent_articles": MIN_SUBEVENT_ARTICLES,
            "weights": WEIGHTS,
        },
        "output_directory": str(OUTPUT_DIR),
        "database_modified": False,
    }

    with open(
        OUTPUT_DIR / "event_tracking_v5_metadata.json",
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            metadata,
            file,
            indent=4,
            ensure_ascii=False
        )

    # Ringkasan terminal.
    log("\n" + "=" * 78)
    log("HASIL EVENT TRACKING V5")
    log("=" * 78)

    log(f"Artikel input                 : {total_articles}")
    log(f"Pasangan kandidat global      : {len(pairs)}")
    log(f"Event family                  : {len(families_df)}")
    log(f"Sub-event                     : {len(subevents_df)}")
    log(f"Artikel masuk family          : {assigned_family_count}")
    log(f"Artikel masuk sub-event       : {assigned_subevent_count}")
    log(f"Artikel belum terklasifikasi  : {unclassified_count}")

    log(
        "Cakupan family                : "
        f"{metadata['family_coverage_percentage']}%"
    )

    log(
        "Cakupan sub-event             : "
        f"{metadata['subevent_coverage_percentage']}%"
    )

    log(
        "Belum terklasifikasi          : "
        f"{metadata['unclassified_percentage']}%"
    )

    log("\n10 EVENT FAMILY TERBESAR:")

    if not families_df.empty:
        top = families_df.sort_values(
            "total_articles",
            ascending=False
        ).head(10)

        for _, row in top.iterrows():
            log(
                f"\n{row['event_family_id']} | "
                f"{row['total_articles']} artikel | "
                f"{row['start_date']} - {row['end_date']}"
            )

            log("Topik : " + str(row["topic_names"][:250]))
            log("Judul : " + str(row["sample_titles"][:350]))

    log("\nFile output:")
    for path in sorted(OUTPUT_DIR.iterdir()):
        log(f"- {path.name}")

    log("\nDatabase tidak diubah.")
    log("Model BERTopic tidak diubah.")
    log("Eksperimen V1-V4 tetap dipertahankan.")
    log(f"\nFolder output: {OUTPUT_DIR}")

    log("\nEVENT TRACKING V5 SELESAI")


if __name__ == "__main__":
    main()
