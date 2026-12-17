import sqlite3
from pathlib import Path
from datetime import datetime

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

BASE = Path.cwd()
DB_PATH = BASE / "data" / "news.db"
OUTPUT_BASE = BASE / "outputs" / "topic_quality_experiments"

# Cari hasil audit terbaru.
audit_files = list(
    OUTPUT_BASE.glob(
        "full_topic_audit_*/all_problem_topic_members.csv"
    )
)

if not audit_files:
    raise FileNotFoundError(
        "File all_problem_topic_members.csv tidak ditemukan."
    )

AUDIT_FILE = max(audit_files, key=lambda p: p.stat().st_mtime)

print("File audit:", AUDIT_FILE)

# Baca database secara READ ONLY.
db_uri = f"file:{DB_PATH.as_posix()}?mode=ro"
db = sqlite3.connect(db_uri, uri=True)

try:
    reference = pd.read_sql_query(
        """
        SELECT id, processed_text
        FROM articles
        WHERE topic_id IS NOT NULL
          AND processed_text IS NOT NULL
          AND TRIM(processed_text) <> ''
        ORDER BY id
        """,
        db
    )
finally:
    db.close()

reference["id"] = pd.to_numeric(
    reference["id"], errors="raise"
).astype(int)

if len(reference) != 774:
    raise ValueError(
        f"Referensi harus 774 artikel, ditemukan {len(reference)}"
    )

audit = pd.read_csv(AUDIT_FILE)

required = {"model", "selected_topic_id", "id"}
if not required.issubset(audit.columns):
    raise ValueError(
        f"Kolom audit tidak lengkap: {audit.columns.tolist()}"
    )

audit["id"] = pd.to_numeric(
    audit["id"], errors="raise"
).astype(int)

# Urutan dokumen menjadi dasar pemetaan matriks.
reference_ids = reference["id"].tolist()
id_to_index = {
    article_id: index
    for index, article_id in enumerate(reference_ids)
}

# Fit pada seluruh 774 artikel, bukan hanya empat topik.
vectorizer = TfidfVectorizer(
    ngram_range=(1, 2),
    min_df=2,
    max_df=0.90,
    max_features=50000,
    sublinear_tf=True,
    token_pattern=r"(?u)\b\w\w+\b"
)

X = vectorizer.fit_transform(
    reference["processed_text"].fillna("").astype(str)
)

terms = np.array(vectorizer.get_feature_names_out())

print("Artikel referensi:", X.shape[0])
print("Jumlah istilah:", X.shape[1])

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
output_dir = OUTPUT_BASE / f"term_diagnostics_{timestamp}"
output_dir.mkdir(parents=True, exist_ok=False)

all_results = []

for (model, topic_id), group in audit.groupby(
    ["model", "selected_topic_id"]
):
    selected_ids = group["id"].tolist()

    missing_ids = [
        article_id
        for article_id in selected_ids
        if article_id not in id_to_index
    ]

    if missing_ids:
        raise ValueError(
            f"ID tidak ditemukan untuk {model}: {missing_ids[:10]}"
        )

    topic_indices = np.array(
        [id_to_index[x] for x in selected_ids]
    )

    other_mask = np.ones(X.shape[0], dtype=bool)
    other_mask[topic_indices] = False
    other_indices = np.where(other_mask)[0]

    topic_matrix = X[topic_indices]
    other_matrix = X[other_indices]

    topic_prevalence = np.asarray(
        (topic_matrix > 0).mean(axis=0)
    ).ravel()

    other_prevalence = np.asarray(
        (other_matrix > 0).mean(axis=0)
    ).ravel()

    topic_mean_tfidf = np.asarray(
        topic_matrix.mean(axis=0)
    ).ravel()

    # Prevalensi istilah di dalam topik dibandingkan
    # dengan artikel lain di luar topik.
    lift = (
        (topic_prevalence + 0.01) /
        (other_prevalence + 0.01)
    )

    score = (
        topic_prevalence *
        np.log2(lift)
    )

    topic_frequency = (
        topic_prevalence * len(topic_indices)
    )

    valid = (
        (topic_frequency >= 2) &
        (topic_prevalence <= 0.90) &
        (score > 0)
    )

    indices = np.where(valid)[0]

    ranked = indices[
        np.argsort(score[indices])[::-1]
    ][:40]

    result = pd.DataFrame({
        "model": model,
        "topic_id": topic_id,
        "topic_article_count": len(topic_indices),
        "term": terms[ranked],
        "topic_document_frequency": topic_frequency[ranked],
        "topic_prevalence": topic_prevalence[ranked],
        "other_prevalence": other_prevalence[ranked],
        "prevalence_lift": lift[ranked],
        "mean_tfidf": topic_mean_tfidf[ranked],
        "diagnostic_score": score[ranked],
    })

    all_results.append(result)

    print("\n" + "=" * 90)
    print(f"MODEL: {model} | TOPIK: {topic_id}")
    print(f"Jumlah artikel: {len(topic_indices)}")
    print("=" * 90)

    print(
        result.head(20)[
            [
                "term",
                "topic_document_frequency",
                "topic_prevalence",
                "other_prevalence",
                "prevalence_lift",
            ]
        ].to_string(index=False)
    )

combined = pd.concat(all_results, ignore_index=True)

output_file = output_dir / "topic_term_diagnostics.csv"
combined.to_csv(
    output_file,
    index=False,
    encoding="utf-8-sig"
)

print("\n" + "=" * 90)
print("DIAGNOSIS SELESAI")
print("=" * 90)
print("File:", output_file)
print("Database tidak diubah.")
print("Model tidak dilatih ulang.")
