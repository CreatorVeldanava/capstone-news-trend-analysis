from pathlib import Path
from datetime import datetime
import json
import pandas as pd


# ============================================================
# EVENT TRACKING V8 - MANUAL SUBEVENT REFINEMENT
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_V7_ROOT = PROJECT_ROOT / "outputs" / "event_tracking_v7_20261214_094907"
V7_ROOT = Path(__import__("os").environ.get("EVENT_V7_ROOT", str(DEFAULT_V7_ROOT)))

OUTPUT_BASE = PROJECT_ROOT / "outputs"

TARGET_GROUPS = {
    "EV-0002": [
        ("papua_kendari_trigger_and_chronology", [8760, 9111, 9376]),
        ("papua_kendari_fatalities_and_official_response",
         [8928, 8958, 8961, 9036, 9074, 9273]),
        ("papua_kendari_displacement_and_evacuation", [8951, 9044, 9118]),
        ("papua_kendari_hoax_spreader_enforcement", [9263, 9586, 9618]),
    ],
    "EV-0004": [
        ("pongkor_initial_collapse_and_trapped_miners",
         [6091, 6098, 6103, 6261, 6274, 6467, 6472, 6486, 6674]),
        ("pongkor_rescue_constraints_and_operations", [6418]),
        ("pongkor_evacuation_and_casualty_updates", [6506, 6543, 6739]),
        ("pongkor_victim_identification", [6598, 6802, 6926]),
        ("pongkor_sar_closure_and_missing_persons", [7075, 7192, 7452, 7468]),
        ("pongkor_illegal_mining_investigation", [6422, 7116, 7121, 7217]),
    ],
    "EV-0029": [
        ("alleged_coup_suspect_designation_and_case_construction",
         [5825, 5831, 5887, 5943, 5963]),
        ("alleged_coup_searches_and_locations", [5882, 5962, 8700]),
        ("alleged_coup_interrogation_and_investigation_updates",
         [7989, 8108, 8393, 8776]),
    ],
}


def read_csv(name):
    path = V7_ROOT / name
    if not path.exists():
        raise FileNotFoundError(f"File V7 tidak ditemukan: {path}")
    return pd.read_csv(path, low_memory=False)


def unique_join(series, separator=", "):
    values = []
    for value in series.dropna().astype(str):
        value = value.strip()
        if value and value not in values:
            values.append(value)
    return separator.join(values)


def sample_titles(series, limit=5):
    values = []
    for value in series.dropna().astype(str):
        value = value.strip()
        if value and value not in values:
            values.append(value)
        if len(values) >= limit:
            break
    return " | ".join(values)


def append_records(original, records):
    if not records:
        return original
    extra = pd.DataFrame(records)
    return pd.concat([original, extra], ignore_index=True, sort=False)


def main():
    print("=" * 88)
    print("EVENT TRACKING V8 - MANUAL SUBEVENT REFINEMENT")
    print("=" * 88)
    print(f"Input V7 : {V7_ROOT}")

    if not V7_ROOT.exists():
        raise FileNotFoundError(f"Folder V7 tidak ditemukan: {V7_ROOT}")

    # --------------------------------------------------------
    # 1. Load seluruh artefak V7
    # --------------------------------------------------------
    assignments = read_csv("event_article_assignments_v7.csv")
    families_v7 = read_csv("event_families_v7.csv")
    subevents_v7 = read_csv("event_subevents_v7.csv")
    family_edges = read_csv("event_family_edges_v7.csv")
    subevent_edges_v7 = read_csv("event_subevent_edges_v7.csv")
    pair_audit = read_csv("event_pair_audit_v7.csv")
    related_edges = read_csv("event_related_edges_v7.csv")
    curation_log = read_csv("event_curation_log_v7.csv")
    article_curation = read_csv("event_article_curation_v7.csv")
    unclassified_v7 = read_csv("event_unclassified_articles_v7.csv")

    metadata_path = V7_ROOT / "event_tracking_v7_metadata.json"
    with metadata_path.open("r", encoding="utf-8") as f:
        metadata = json.load(f)

    required_assignment_columns = {
        "id", "event_family_id", "subevent_id", "assignment_status",
        "title", "published_at", "source"
    }
    missing = required_assignment_columns - set(assignments.columns)
    if missing:
        raise ValueError(f"Kolom assignment wajib tidak ditemukan: {sorted(missing)}")

    assignments["id"] = pd.to_numeric(assignments["id"], errors="raise").astype(int)

    if assignments["id"].duplicated().any():
        raise ValueError("ID artikel duplikat ditemukan pada assignment V7.")

    # --------------------------------------------------------
    # 2. Validasi daftar artikel target sebelum perubahan
    # --------------------------------------------------------
    target_article_ids = []
    target_article_to_group = {}

    for family_id, groups in TARGET_GROUPS.items():
        for group_name, ids in groups:
            for article_id in ids:
                if article_id in target_article_to_group:
                    raise ValueError(
                        f"Artikel {article_id} muncul lebih dari sekali dalam kurasi."
                    )
                target_article_to_group[article_id] = (family_id, group_name)
                target_article_ids.append(article_id)

    assignment_ids = set(assignments["id"])
    missing_ids = sorted(set(target_article_ids) - assignment_ids)

    if missing_ids:
        raise ValueError(f"Artikel target tidak ditemukan di V7: {missing_ids}")

    for family_id, groups in TARGET_GROUPS.items():
        expected_ids = {
            article_id
            for _, ids in groups
            for article_id in ids
        }

        actual_ids = set(
            assignments.loc[
                assignments["event_family_id"] == family_id, "id"
            ].astype(int)
        )

        if actual_ids != expected_ids:
            missing_from_groups = sorted(actual_ids - expected_ids)
            missing_from_family = sorted(expected_ids - actual_ids)
            raise ValueError(
                f"Validasi anggota {family_id} gagal.\n"
                f"Anggota keluarga yang belum masuk kelompok: {missing_from_groups}\n"
                f"Artikel kelompok yang bukan anggota keluarga: {missing_from_family}"
            )

        print(
            f"[VALID] {family_id}: {len(actual_ids)} artikel, "
            f"{len(groups)} kelompok subevent."
        )

    # --------------------------------------------------------
    # 3. Salin assignment, pertahankan seluruh keluarga V7
    # --------------------------------------------------------
    result = assignments.copy()

    if "curation_status" not in result.columns:
        result["curation_status"] = "preserved_from_v7"

    target_mask = result["id"].isin(target_article_ids)
    result.loc[target_mask, "subevent_id"] = pd.NA
    result.loc[target_mask, "curation_status"] = "recurated_subevent_v8"

    # --------------------------------------------------------
    # 4. Buat ID subevent V8 untuk tiga keluarga target
    # --------------------------------------------------------
    new_subevent_names = {}
    v8_curation_records = []
    v8_article_records = []

    for family_id, groups in TARGET_GROUPS.items():
        for index, (group_name, ids) in enumerate(groups, start=1):
            subevent_id = f"{family_id}-SE{index:03d}"
            new_subevent_names[subevent_id] = group_name

            mask = result["id"].isin(ids)
            if int(mask.sum()) != len(ids):
                raise ValueError(
                    f"Jumlah artikel tidak sesuai untuk {subevent_id}."
                )

            result.loc[mask, "subevent_id"] = subevent_id
            result.loc[mask, "assignment_status"] = "assigned_to_subevent"
            result.loc[mask, "curation_status"] = "manual_subevent_refinement_v8"

            v8_curation_records.append({
                "version": "v8",
                "event_family_id": family_id,
                "subevent_id": subevent_id,
                "action": "rebuild_manual_subevent",
                "group_name": group_name,
                "article_count": len(ids),
                "article_ids": ",".join(map(str, ids)),
            })

            for article_id in ids:
                v8_article_records.append({
                    "version": "v8",
                    "article_id": article_id,
                    "event_family_id": family_id,
                    "subevent_id": subevent_id,
                    "curation_action": "manual_subevent_refinement_v8",
                    "group_name": group_name,
                })

    # --------------------------------------------------------
    # 5. Validasi assignment V8
    # --------------------------------------------------------
    if result["id"].duplicated().any():
        raise ValueError("Ditemukan ID artikel duplikat setelah kurasi V8.")

    has_subevent = result["subevent_id"].notna()
    no_family = result["event_family_id"].isna()

    if (has_subevent & no_family).any():
        raise ValueError("Ada subevent tanpa event family.")

    invalid_prefix = result.loc[has_subevent].apply(
        lambda row: not str(row["subevent_id"]).startswith(
            str(row["event_family_id"]) + "-SE"
        ),
        axis=1,
    )

    if invalid_prefix.any():
        raise ValueError("Ditemukan ketidaksesuaian prefix family/subevent.")

    for family_id, groups in TARGET_GROUPS.items():
        family_rows = result[result["event_family_id"] == family_id]
        if family_rows["subevent_id"].isna().any():
            raise ValueError(f"Masih ada anggota {family_id} tanpa subevent.")

        expected_count = sum(len(ids) for _, ids in groups)
        if len(family_rows) != expected_count:
            raise ValueError(f"Jumlah anggota {family_id} berubah.")

    # --------------------------------------------------------
    # 6. Bangun ulang tabel ringkasan family
    # --------------------------------------------------------
    family_records = []

    for family_id, group in result.dropna(
        subset=["event_family_id"]
    ).groupby("event_family_id", sort=True):

        family_records.append({
            "event_family_id": family_id,
            "source_family_ids": unique_join(
                group["source_event_family_id"]
            ) if "source_event_family_id" in group.columns else "",
            "total_articles": len(group),
            "subevent_articles": int(group["subevent_id"].notna().sum()),
            "family_member_unclustered": int(group["subevent_id"].isna().sum()),
            "start_date": group["published_at"].dropna().astype(str).min(),
            "end_date": group["published_at"].dropna().astype(str).max(),
            "sources_count": group["source"].nunique(dropna=True),
            "sources": unique_join(group["source"]),
            "topic_ids": unique_join(
                group["topic_id"]
            ) if "topic_id" in group.columns else "",
            "topic_names": unique_join(
                group["topic_name"]
            ) if "topic_name" in group.columns else "",
            "sample_titles": sample_titles(group["title"]),
            "curation_group": (
                "manual_refinement_v8"
                if family_id in TARGET_GROUPS else "preserved_from_v7"
            ),
        })

    families_v8 = pd.DataFrame(family_records)

    # --------------------------------------------------------
    # 7. Bangun ulang ringkasan subevent
    # --------------------------------------------------------
    pair_audit_v8 = pair_audit.copy()

    id_to_family = result.set_index("id")["event_family_id"].to_dict()
    id_to_subevent = result.set_index("id")["subevent_id"].to_dict()

    pair_audit_v8["family_v8_1"] = pair_audit_v8["article_id_1"].map(id_to_family)
    pair_audit_v8["family_v8_2"] = pair_audit_v8["article_id_2"].map(id_to_family)
    pair_audit_v8["subevent_v8_1"] = pair_audit_v8["article_id_1"].map(id_to_subevent)
    pair_audit_v8["subevent_v8_2"] = pair_audit_v8["article_id_2"].map(id_to_subevent)

    pair_audit_v8["same_event_family_v8"] = (
        pair_audit_v8["family_v8_1"].notna()
        & pair_audit_v8["family_v8_2"].notna()
        & (pair_audit_v8["family_v8_1"] == pair_audit_v8["family_v8_2"])
    )

    pair_audit_v8["same_subevent_v8"] = (
        pair_audit_v8["same_event_family_v8"]
        & pair_audit_v8["subevent_v8_1"].notna()
        & pair_audit_v8["subevent_v8_2"].notna()
        & (pair_audit_v8["subevent_v8_1"] == pair_audit_v8["subevent_v8_2"])
    )

    pair_same = pair_audit_v8[pair_audit_v8["same_subevent_v8"]].copy()

    metric_records = []
    for subevent_id, group in pair_same.groupby("subevent_v8_1"):
        metric_records.append({
            "subevent_id": subevent_id,
            "edge_pairs_count": len(group),
            "mean_hybrid_similarity": group["hybrid_similarity"].mean(),
            "min_hybrid_similarity": group["hybrid_similarity"].min(),
            "max_hybrid_similarity": group["hybrid_similarity"].max(),
            "mean_semantic_similarity": group["semantic_similarity"].mean(),
            "min_semantic_similarity": group["semantic_similarity"].min(),
            "max_semantic_similarity": group["semantic_similarity"].max(),
        })

    metrics = pd.DataFrame(metric_records)
    metric_lookup = (
        metrics.set_index("subevent_id").to_dict("index")
        if not metrics.empty else {}
    )

    subevent_records = []

    for (family_id, subevent_id), group in result.dropna(
        subset=["event_family_id", "subevent_id"]
    ).groupby(["event_family_id", "subevent_id"], sort=True):

        metric = metric_lookup.get(subevent_id, {})

        source_subevents = (
            unique_join(group["source_subevent_id"])
            if "source_subevent_id" in group.columns else ""
        )

        subevent_records.append({
            "event_family_id": family_id,
            "subevent_id": subevent_id,
            "source_family_ids": unique_join(
                group["source_event_family_id"]
            ) if "source_event_family_id" in group.columns else "",
            "source_subevent_ids": source_subevents,
            "start_date": group["published_at"].dropna().astype(str).min(),
            "end_date": group["published_at"].dropna().astype(str).max(),
            "total_articles": len(group),
            "sources_count": group["source"].nunique(dropna=True),
            "sources": unique_join(group["source"]),
            "sample_titles": sample_titles(group["title"]),
            "mean_hybrid_similarity": metric.get("mean_hybrid_similarity"),
            "mean_semantic_similarity": metric.get("mean_semantic_similarity"),
            "edge_pairs_count": metric.get("edge_pairs_count", 0),
            "min_hybrid_similarity": metric.get("min_hybrid_similarity"),
            "max_hybrid_similarity": metric.get("max_hybrid_similarity"),
            "min_semantic_similarity": metric.get("min_semantic_similarity"),
            "max_semantic_similarity": metric.get("max_semantic_similarity"),
            "curation_group": new_subevent_names.get(
                subevent_id, "preserved_from_v7"
            ),
        })

    subevents_v8 = pd.DataFrame(subevent_records)

    # --------------------------------------------------------
    # 8. Bangun ulang subevent edges dari pasangan artikel
    #    yang masih satu subevent pada V8
    # --------------------------------------------------------
    subevent_edges_v8 = pair_same.copy()

    subevent_edges_v8["event_family_id"] = subevent_edges_v8["family_v8_1"]
    subevent_edges_v8["subevent_id"] = subevent_edges_v8["subevent_v8_1"]
    subevent_edges_v8["source_event_family_id"] = (
        subevent_edges_v8["article_id_1"].map(
            result.set_index("id")["source_event_family_id"]
        ) if "source_event_family_id" in result.columns else pd.NA
    )
    subevent_edges_v8["source_subevent_id"] = (
        subevent_edges_v8["article_id_1"].map(
            result.set_index("id")["source_subevent_id"]
        ) if "source_subevent_id" in result.columns else pd.NA
    )

    edge_columns = [
        "event_family_id", "subevent_id", "article_id_1", "article_id_2",
        "date_gap_days", "semantic_similarity", "word_similarity",
        "char_similarity", "entity_similarity", "hybrid_similarity",
        "source_event_family_id", "source_subevent_id",
    ]
    subevent_edges_v8 = subevent_edges_v8.reindex(columns=edge_columns)

    # --------------------------------------------------------
    # 9. Pertahankan log lama, tambahkan catatan V8
    # --------------------------------------------------------
    curation_log_v8 = append_records(curation_log, v8_curation_records)
    article_curation_v8 = append_records(article_curation, v8_article_records)

    unclassified_v8 = result[result["subevent_id"].isna()].copy()

    # --------------------------------------------------------
    # 10. Validasi konsistensi tabel
    # --------------------------------------------------------
    assignment_counts = (
        result.dropna(subset=["subevent_id"])
        .groupby(["event_family_id", "subevent_id"])
        .size()
        .to_dict()
    )

    summary_counts = {
        (row["event_family_id"], row["subevent_id"]): int(row["total_articles"])
        for _, row in subevents_v8.iterrows()
    }

    if assignment_counts != summary_counts:
        raise ValueError("Jumlah artikel assignment dan ringkasan subevent berbeda.")

    if int(pair_audit_v8["same_subevent_v8"].sum()) != len(subevent_edges_v8):
        raise ValueError("Jumlah pasangan pair audit dan subevent edges berbeda.")

    if set(result["id"]) != assignment_ids:
        raise ValueError("Daftar ID artikel berubah dari V7.")

    # --------------------------------------------------------
    # 11. Simpan ke folder baru
    # --------------------------------------------------------
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_root = OUTPUT_BASE / f"event_tracking_v8_{timestamp}"
    output_root.mkdir(parents=True, exist_ok=False)

    outputs = {
        "event_article_assignments_v8.csv": result,
        "event_unclassified_articles_v8.csv": unclassified_v8,
        "event_families_v8.csv": families_v8,
        "event_subevents_v8.csv": subevents_v8,
        "event_family_edges_v8.csv": family_edges,
        "event_subevent_edges_v8.csv": subevent_edges_v8,
        "event_pair_audit_v8.csv": pair_audit_v8,
        "event_related_edges_v8.csv": related_edges,
        "event_curation_log_v8.csv": curation_log_v8,
        "event_article_curation_v8.csv": article_curation_v8,
    }

    for filename, dataframe in outputs.items():
        dataframe.to_csv(output_root / filename, index=False, encoding="utf-8-sig")

    metadata_v8 = dict(metadata)
    metadata_v8.update({
        "version": "v8",
        "input_version": "v7",
        "input_path": str(V7_ROOT),
        "output_path": str(output_root),
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "curation_method": "manual_subevent_refinement",
        "target_families": list(TARGET_GROUPS.keys()),
        "target_subevent_counts": {
            family_id: len(groups)
            for family_id, groups in TARGET_GROUPS.items()
        },
        "total_articles": int(len(result)),
        "total_families": int(families_v8["event_family_id"].nunique()),
        "total_subevents": int(subevents_v8["subevent_id"].nunique()),
        "classified_articles": int(result["subevent_id"].notna().sum()),
        "unclassified_articles": int(result["subevent_id"].isna().sum()),
        "articles_with_subevent": int(result["subevent_id"].notna().sum()),
        "articles_without_subevent": int(result["subevent_id"].isna().sum()),
        "same_subevent_pairs": int(pair_audit_v8["same_subevent_v8"].sum()),
        "embedding_recomputed": False,
        "bertopic_retrained": False,
        "database_modified": False,
        "model_modified": False,
        "v7_artifacts_modified": False,
        "validation": {
            "unique_article_ids": True,
            "article_ids_preserved": True,
            "target_family_membership_valid": True,
            "no_subevent_without_family": True,
            "family_subevent_prefix_valid": True,
            "subevent_summary_counts_match": True,
            "pair_audit_and_subevent_edges_match": True,
        },
    })

    with (output_root / "event_tracking_v8_metadata.json").open(
        "w", encoding="utf-8"
    ) as f:
        json.dump(metadata_v8, f, ensure_ascii=False, indent=2)

    summary_lines = [
        "EVENT TRACKING V8 - SUMMARY",
        "=" * 70,
        f"Input V7                 : {V7_ROOT}",
        f"Output                   : {output_root}",
        f"Total articles           : {len(result)}",
        f"Total families           : {families_v8['event_family_id'].nunique()}",
        f"Total subevents          : {subevents_v8['subevent_id'].nunique()}",
        f"Classified articles      : {result['subevent_id'].notna().sum()}",
        f"Unclassified articles    : {result['subevent_id'].isna().sum()}",
        f"Same-subevent pairs      : {pair_audit_v8['same_subevent_v8'].sum()}",
        "",
        "TARGET FAMILY REFINEMENT",
    ]

    for family_id, groups in TARGET_GROUPS.items():
        family_rows = result[result["event_family_id"] == family_id]
        summary_lines.append(
            f"{family_id}: {len(family_rows)} articles, {len(groups)} subevents"
        )
        for index, (group_name, ids) in enumerate(groups, start=1):
            summary_lines.append(
                f"  {family_id}-SE{index:03d}: {group_name} ({len(ids)} articles)"
            )

    summary_lines += [
        "",
        "VALIDATION: PASSED",
        "Database modified      : NO",
        "Model modified         : NO",
        "V7 artifacts modified  : NO",
    ]

    (output_root / "event_tracking_v8_summary.txt").write_text(
        "\n".join(summary_lines), encoding="utf-8"
    )

    print("\n" + "=" * 88)
    print("EVENT TRACKING V8 BERHASIL DIBUAT")
    print("=" * 88)
    print(f"Output folder       : {output_root}")
    print(f"Total artikel       : {len(result)}")
    print(f"Total family        : {families_v8['event_family_id'].nunique()}")
    print(f"Total subevent      : {subevents_v8['subevent_id'].nunique()}")
    print(f"Artikel classified  : {result['subevent_id'].notna().sum()}")
    print(f"Artikel unclassified: {result['subevent_id'].isna().sum()}")
    print(f"Same-subevent pairs : {pair_audit_v8['same_subevent_v8'].sum()}")
    print("Validasi            : PASSED")
    print("Database            : TIDAK DIUBAH")
    print("Model               : TIDAK DIUBAH")
    print("Artefak V7          : TIDAK DIUBAH")


if __name__ == "__main__":
    main()
