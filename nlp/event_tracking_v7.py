# -*- coding: utf-8 -*-
r"""
EVENT TRACKING V7 - CURATION LAYER
Membaca artefak V5, menerapkan penggabungan family yang sudah diaudit,
mempertahankan subevent V5 tanpa pemaksaan, dan membuat artefak V7 baru.

PENTING:
- Tidak menjalankan BERTopic atau embedding.
- Tidak mengubah database, model, maupun artefak V5.
- Artikel yang belum memiliki subevent tetap unclustered.
- Jalankan dari root project:
  .\.venv\Scripts\python.exe .\nlp\event_tracking_v7.py
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import pandas as pd


# ---------------------------------------------------------------------
# 1. PATH
# ---------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_V5_ROOT = PROJECT_ROOT / "outputs" / "event_tracking_v5_20261208_112620"
V5_ROOT = Path(__env := __import__("os").environ.get("EVENT_V5_ROOT", str(DEFAULT_V5_ROOT)))
if not V5_ROOT.is_absolute():
    V5_ROOT = (PROJECT_ROOT / V5_ROOT).resolve()

OUTPUT_ROOT = PROJECT_ROOT / "outputs"


# ---------------------------------------------------------------------
# 2. KEPUTUSAN PENGGABUNGAN FAMILY HASIL AUDIT MANUAL
#    Satu kelompok = satu event family V7.
#    Family yang tidak tercantum tetap dipertahankan masing-masing.
# ---------------------------------------------------------------------

MERGE_GROUPS = {
    "EV_CIKANDE_FACTORY_FIRE": [1, 39, 40, 41, 90, 91],
    "EV_PONGKOR_ILLEGAL_MINE": [4, 42, 56, 127, 128],
    "EV_LISTYO_ETHICS_HEARING": [3, 121],
    "EV_AMRAN_SUGIONO_VP_PROCESS": [8, 57, 82, 129, 130],
    "EV_GIBRAN_RESIGNATION": [27, 79, 80, 81, 104, 105, 106],
    "EV_SILVA_MALANG_CASE": [19, 86, 88, 89],
    "EV_PANCORAN_TRUCK_INCIDENT": [83, 84],
    "EV_SILMY_KARIM_CASE": [11, 141],
    "EV_SERPONG_MURDER_CASE": [143, 144],
    "EV_ALLEGED_COUP_INVESTIGATION": [29, 60, 61, 131],
}

# Catatan:
# - FAM-0006 dan FAM-0009 tidak digabung: Portugal dan Valencia berbeda.
# - FAM-0014, FAM-0049, FAM-0118 tidak digabung: hubungan jaringan belum terbukti.
# - FAM-0054 (Tedjo) dan FAM-0055 (Iman) tetap terpisah dari sidang etik Listyo.
# - FAM-0024 (Sorong) dan FAM-0025 (kasus Olla Kambuway) tetap terpisah dari
#   FAM-0002 (kerusuhan Kendari/Papua).
# - FAM-0013 dan FAM-0109 tidak digabung: keterkaitan proses politik Israel
#   belum cukup kuat untuk dinyatakan sebagai satu family.

# Artikel yang sudah diperiksa manual dan dapat ditempatkan ke subevent.
# Format: (family sumber sebagai anchor, label subevent, [article IDs]).
# Hanya ID yang masih tanpa subevent di V5 yang dimasukkan di sini.
MANUAL_NEW_SUBEVENT_GROUPS = [
    (1, "cikande_investigation", [5823, 5824, 6189]),
    (127, "pongkor_rescue_constraints_and_investigation", [6418, 6422]),
    (128, "pongkor_fatalities_and_identification", [6543, 6739]),
    (57, "vp_mpr_document_verification", [5884, 5897, 5918]),
    (129, "vp_candidate_credential_verification", [5886, 6020]),
    (130, "vp_candidate_health_tests", [6454, 6575]),
    (8, "vp_voting_or_deliberation_mechanism", [8125, 8285]),
    (27, "gibran_resignation_and_political_context", [3426, 3436, 3484, 3604, 3403, 4311]),
    (80, "gibran_replacement_process", [3429, 3529, 4422, 4636]),
    (105, "gibran_farewell_and_departure", [3479, 3514]),
    (106, "prabowo_acceptance_of_gibran_resignation", [3501, 3672]),
    (9, "motogp_valencia_broadcast_schedule", [7519]),
    (13, "israel_government_negotiation_stage", [7954]),
    (14, "russian_recruitment_investigation_and_scale", [3108, 4452]),
    (19, "silva_case_incident_chronology", [6783, 6788]),
    (19, "silva_case_investigation_and_legal_process", [7069, 7084, 7124, 7146, 7188, 7240, 7563]),
    (19, "silva_case_community_response", [7055, 7172]),
    (143, "serpong_murder_incident_and_motive", [9001, 9266, 9299, 9335]),
    (73, "papua_hoax_enforcement_case", [8941, 9721]),
    (60, "alleged_coup_suspects_and_case_background", [5825, 5831, 5963]),
    (61, "alleged_coup_searches_and_locations", [8700]),
]

# Artikel yang dapat ditambahkan ke subevent V5 yang sudah ada.
# Format: article_id: (source family, source subevent).
MANUAL_ATTACH_TO_EXISTING_SUBEVENT = {
    5272: (1, 1), 5566: (1, 1), 6000: (1, 1),
    5316: (1, 2), 5356: (1, 2), 5388: (1, 2),
    5407: (1, 3), 5692: (1, 3), 6221: (1, 3),
    5849: (41, 1), 5862: (39, 1),
    6091: (4, 1), 6261: (4, 1), 6274: (4, 1), 6467: (4, 1),
    6472: (4, 1), 6674: (4, 1),
    6506: (4, 2), 7075: (4, 2), 7452: (4, 2),
    7116: (56, 1),
    5827: (8, 1), 5860: (8, 1), 6462: (8, 1),
    3470: (104, 1), 3611: (104, 1),
    5392: (6, 1), 5684: (6, 1), 7195: (6, 2),
    7472: (9, 1),
    9550: (13, 1), 9663: (13, 1), 9700: (13, 1),
    6436: (3, 1), 6536: (3, 1), 6551: (3, 1), 7740: (3, 1),
    6522: (3, 2),
    6153: (54, 1),
    1843: (11, 1), 1898: (11, 1),
}


# ---------------------------------------------------------------------
# 3. RELASI ANTAR-EVENT (RELATED, BUKAN MERGE)
#    Relasi ini tidak mengubah family_id artikel.
# ---------------------------------------------------------------------

RELATED_EVENT_RULES = [
    (2, 24, "related_regional_unrest", "Kerusuhan Sorong berkaitan secara konteks dengan isu kerusuhan Papua/Kendari, tetapi insidennya dipertahankan terpisah."),
    (2, 25, "related_law_enforcement", "Kasus Olla Kambuway berkaitan dengan isu hoaks/kerusuhan, tetapi merupakan proses penegakan hukum tersendiri."),
    (2, 71, "related_response", "Kunjungan/penanganan mahasiswa Papua di Kendari sebagai perkembangan respons."),
    (2, 72, "related_security_response", "Pengiriman personel Polri sebagai respons keamanan."),
    (2, 78, "related_political_response", "Pertemuan partai membahas hoaks dan kerusuhan sebagai respons politik."),
    (2, 73, "related_hoax_enforcement", "Penindakan penyebar hoaks terkait kabar mahasiswa Papua meninggal; tidak digabung dengan insiden kerusuhan."),
    (2, 74, "related_damage_report", "Laporan kerusakan akibat kerusuhan; lokasi/lingkup kejadian tetap perlu dibaca sesuai artikel."),
    (2, 75, "related_regional_impact", "Laporan korban warga Sulawesi Selatan di Wamena; dipertahankan sebagai kejadian tersendiri."),
    (2, 76, "related_humanitarian_response", "Bantuan lintas wilayah bagi korban; tidak otomatis menjadi satu subevent."),
    (2, 77, "related_security_incident", "Insiden penyerangan satpam di Nabire; hubungan langsung belum terbukti."),
    (14, 49, "thematic_relation_unverified", "Sama-sama terkait WNI yang menjadi tentara bayaran Rusia; kasus/jaringan belum terbukti sama."),
    (14, 118, "thematic_relation_unverified", "Sama-sama terkait perekrutan WNI ke Rusia; jaringan atau perkara yang sama belum terverifikasi."),
    (29, 133, "thematic_relation_unverified", "Pernyataan terkait dugaan makar/penyadapan; hubungan perkara belum cukup terbukti."),
    (63, 145, "related_political_endorsement", "Sama-sama terkait dukungan politik terhadap Dasco, tetapi gelombang/isu pemberitaan dipertahankan terpisah."),
    (16, 134, "thematic_policy_relation", "Sama-sama membahas tata ruang laut/ekonomi biru; kesamaan acara atau peristiwa belum dipastikan."),
    (16, 135, "thematic_policy_relation", "Berkaitan secara tema dengan agenda tata ruang laut, tetapi tidak otomatis satu peristiwa."),
    (134, 135, "thematic_policy_relation", "Pernyataan kebijakan tata ruang laut; hubungan sebagai satu acara belum diverifikasi."),
]

# Baris terkait FAM-0002 yang bukan FAM-0002 itu sendiri di atas dipilih
# berdasarkan audit sebelumnya. Nomor 7 di atas tidak dimasukkan sebagai
# relasi jika family tersebut tidak tersedia di file input.


# ---------------------------------------------------------------------
# 4. UTILITAS
# ---------------------------------------------------------------------

def log(message: str) -> None:
    print(message, flush=True)


def require_file(path: Path) -> None:
    if not path.exists():
        raise FileNotFoundError(f"File wajib tidak ditemukan: {path}")


def fam_number(value) -> int | None:
    if pd.isna(value):
        return None
    match = re.search(r"FAM-(\d{4})", str(value))
    return int(match.group(1)) if match else None


def old_fam_id(number: int | None) -> str | None:
    return None if number is None else f"FAM-{number:04d}"


def normalize_blank(series: pd.Series) -> pd.Series:
    return series.replace(r"^\s*$", pd.NA, regex=True)


def safe_mean(series: pd.Series):
    values = pd.to_numeric(series, errors="coerce").dropna()
    return None if values.empty else float(values.mean())


def join_unique(series: pd.Series, separator: str = "; "):
    values = []
    for value in series.dropna().astype(str):
        value = value.strip()
        if value and value not in values:
            values.append(value)
    return separator.join(values)


def make_family_map(source_family_ids: list[str]):
    groups_by_number = {}
    for group_name, numbers in MERGE_GROUPS.items():
        for number in numbers:
            if number in groups_by_number:
                raise ValueError(f"FAM-{number:04d} terdaftar pada lebih dari satu merge group.")
            groups_by_number[number] = group_name

    all_numbers = sorted({n for value in source_family_ids if (n := fam_number(value)) is not None})
    buckets = defaultdict(list)
    for number in all_numbers:
        key = groups_by_number.get(number, f"SINGLE_FAM_{number:04d}")
        buckets[key].append(number)

    # ID final stabil berdasarkan nomor family V5 terkecil dalam kelompok.
    ordered = sorted(buckets.items(), key=lambda item: min(item[1]))
    result = {}
    family_group_names = {}
    for index, (key, numbers) in enumerate(ordered, start=1):
        new_id = f"EV-{index:04d}"
        family_group_names[new_id] = key
        for number in numbers:
            result[f"FAM-{number:04d}"] = new_id
    return result, family_group_names


# ---------------------------------------------------------------------
# 5. LOAD DAN VALIDASI INPUT V5
# ---------------------------------------------------------------------

def main():
    log("=" * 88)
    log("EVENT TRACKING V7 - CURATION LAYER")
    log("=" * 88)
    log(f"Project root : {PROJECT_ROOT}")
    log(f"V5 input     : {V5_ROOT}")

    assignments_path = V5_ROOT / "event_article_assignments_v5.csv"
    unclassified_path = V5_ROOT / "event_unclassified_articles_v5.csv"
    families_path = V5_ROOT / "event_families_v5.csv"
    subevents_path = V5_ROOT / "event_subevents_v5.csv"
    family_edges_path = V5_ROOT / "event_family_edges_v5.csv"
    subevent_edges_path = V5_ROOT / "event_subevent_edges_v5.csv"
    pair_audit_path = V5_ROOT / "event_pair_audit_v5.csv"
    metadata_path = V5_ROOT / "event_tracking_v5_metadata.json"

    for path in [
        assignments_path, unclassified_path, families_path, subevents_path,
        family_edges_path, subevent_edges_path, pair_audit_path, metadata_path
    ]:
        require_file(path)

    log("\n[1/7] Membaca artefak V5...")
    assignments = pd.read_csv(assignments_path, low_memory=False)
    unclassified_v5 = pd.read_csv(unclassified_path, low_memory=False)
    families_v5 = pd.read_csv(families_path, low_memory=False)
    subevents_v5 = pd.read_csv(subevents_path, low_memory=False)
    family_edges_v5 = pd.read_csv(family_edges_path, low_memory=False)
    subevent_edges_v5 = pd.read_csv(subevent_edges_path, low_memory=False)
    pair_audit_v5 = pd.read_csv(pair_audit_path, low_memory=False)
    with metadata_path.open("r", encoding="utf-8") as file:
        metadata_v5 = json.load(file)

    required_assignment_columns = {
        "id", "title", "published_at", "source", "event_family_id",
        "subevent_id", "assignment_status"
    }
    missing = required_assignment_columns - set(assignments.columns)
    if missing:
        raise ValueError(f"Kolom assignment V5 tidak lengkap: {sorted(missing)}")

    assignments["id"] = pd.to_numeric(assignments["id"], errors="raise").astype("int64")
    if assignments["id"].duplicated().any():
        duplicates = assignments.loc[assignments["id"].duplicated(False), "id"].tolist()[:20]
        raise ValueError(f"ID artikel duplikat pada assignment V5: {duplicates}")

    if "id" not in unclassified_v5.columns:
        raise ValueError("Kolom id tidak ditemukan pada event_unclassified_articles_v5.csv")
    unclassified_v5["id"] = pd.to_numeric(unclassified_v5["id"], errors="raise").astype("int64")

    if unclassified_v5["id"].duplicated().any():
        raise ValueError("Ada ID duplikat pada file unclassified V5.")

    assignment_ids = set(assignments["id"])
    unclassified_ids = set(unclassified_v5["id"])
    if not unclassified_ids.issubset(assignment_ids):
        missing_ids = sorted(unclassified_ids - assignment_ids)[:20]
        raise ValueError(f"Unclassified V5 memiliki ID di luar assignment: {missing_ids}")

    status_unclassified_ids = set(
        assignments.loc[
            assignments["assignment_status"].astype(str).eq("unclassified"), "id"
        ].astype(int)
    )
    if status_unclassified_ids != unclassified_ids:
        raise ValueError(
            "Daftar unclassified V5 tidak sama dengan assignment_status. "
            "Hentikan proses agar tidak mengubah klasifikasi yang belum tervalidasi."
        )

    log(f"Assignment rows       : {len(assignments):,}")
    log(f"Unique assignment IDs : {assignments['id'].nunique():,}")
    log(f"Unclassified V5 rows  : {len(unclassified_v5):,}")

    # -----------------------------------------------------------------
    # 6. PEMETAAN FAMILY DAN SUBEVENT
    # -----------------------------------------------------------------

    log("\n[2/7] Membuat pemetaan family V7...")
    assignments["source_event_family_id"] = assignments["event_family_id"]
    assignments["source_subevent_id"] = assignments["subevent_id"]

    source_family_ids = sorted(
        assignments["event_family_id"].dropna().astype(str).unique(),
        key=lambda value: fam_number(value) or 999999
    )
    family_map, family_group_names = make_family_map(source_family_ids)

    assignments["event_family_id"] = assignments["source_event_family_id"].map(family_map)

    # Setiap subevent lama dipertahankan sebagai unit terpisah agar tidak
    # terjadi penggabungan subevent hanya karena family induknya digabung.
    old_subevent_pairs = (
        assignments.loc[
            assignments["source_event_family_id"].notna()
            & assignments["source_subevent_id"].notna(),
            ["source_event_family_id", "source_subevent_id"]
        ]
        .drop_duplicates()
        .copy()
    )

    subevent_map = {}
    next_subevent_number = defaultdict(int)

    def subevent_sort(value):
        match = re.search(r"SE(\d+)", value)
        return int(match.group(1)) if match else 999999

    # Nomor subevent harus unik dalam setiap family V7.
    # Jangan mengulang SE001 untuk family V5 yang digabung.
    for old_family in sorted(
        old_subevent_pairs["source_event_family_id"].astype(str).unique(),
        key=lambda value: fam_number(value) or 999999
    ):
        new_family = family_map.get(old_family)
        if not new_family:
            continue

        old_ids = old_subevent_pairs.loc[
            old_subevent_pairs["source_event_family_id"].astype(str) == old_family,
            "source_subevent_id"
        ].astype(str).unique().tolist()

        for old_sub in sorted(old_ids, key=subevent_sort):
            next_subevent_number[new_family] += 1
            subevent_map[(old_family, old_sub)] = (
                f"{new_family}-SE{next_subevent_number[new_family]:03d}"
            )

    def map_subevent(row):
        old_family = row["source_event_family_id"]
        old_sub = row["source_subevent_id"]
        if pd.isna(old_family) or pd.isna(old_sub):
            return pd.NA
        return subevent_map.get((str(old_family), str(old_sub)), pd.NA)

    assignments["subevent_id"] = assignments.apply(map_subevent, axis=1)
    assignments["curation_status"] = "preserved_from_v5"

    # Terapkan penempatan manual yang sudah didukung audit artikel.
    manual_article_log = []
    id_to_index = {int(article_id): index for index, article_id in assignments["id"].items()}

    # Tempelkan artikel ke subevent lama yang sesuai.
    for article_id, (source_family_number, source_subevent_number) in MANUAL_ATTACH_TO_EXISTING_SUBEVENT.items():
        if article_id not in id_to_index:
            raise ValueError(f"ID manual {article_id} tidak ditemukan di assignment V5.")
        index = id_to_index[article_id]
        expected_family = f"FAM-{source_family_number:04d}"
        expected_subevent = f"FAM-{source_family_number:04d}-SE{source_subevent_number:03d}"
        actual_family = assignments.at[index, "source_event_family_id"]
        if str(actual_family) != expected_family:
            raise ValueError(
                f"ID {article_id}: family sumber tidak sesuai. "
                f"Diharapkan {expected_family}, ditemukan {actual_family}."
            )
        target_subevent = subevent_map.get((expected_family, expected_subevent))
        if not target_subevent:
            raise ValueError(f"Subevent sumber tidak ditemukan untuk artikel {article_id}: {expected_subevent}")
        if pd.isna(assignments.at[index, "subevent_id"]):
            assignments.at[index, "subevent_id"] = target_subevent
            assignments.at[index, "assignment_status"] = "assigned_to_subevent"
            assignments.at[index, "curation_status"] = "manual_attach_to_existing_subevent_v7"
            manual_article_log.append({
                "article_id": article_id, "action": "attach_to_existing_subevent",
                "source_family_id": expected_family, "target_subevent_id": target_subevent
            })

    # Buat subevent baru hanya untuk kelompok artikel yang sudah diaudit eksplisit.
    next_subevent_number = defaultdict(int)
    for sub_id in subevent_map.values():
        match = re.match(r"(EV-\d+)-SE(\d+)$", str(sub_id))
        if match:
            event_id, number = match.group(1), int(match.group(2))
            next_subevent_number[event_id] = max(next_subevent_number[event_id], number)

    for anchor_number, label, article_ids in MANUAL_NEW_SUBEVENT_GROUPS:
        anchor_old = f"FAM-{anchor_number:04d}"
        target_family = family_map.get(anchor_old)
        if not target_family:
            raise ValueError(f"Family anchor tidak ditemukan: {anchor_old}")
        next_subevent_number[target_family] += 1
        new_subevent_id = f"{target_family}-SE{next_subevent_number[target_family]:03d}"
        for article_id in article_ids:
            if article_id not in id_to_index:
                raise ValueError(f"ID manual {article_id} tidak ditemukan di assignment V5.")
            index = id_to_index[article_id]
            actual_family = assignments.at[index, "event_family_id"]
            if str(actual_family) != target_family:
                raise ValueError(
                    f"ID {article_id}: family final tidak sesuai untuk grup {label}. "
                    f"Ditemukan {actual_family}, target {target_family}."
                )
            if pd.notna(assignments.at[index, "subevent_id"]):
                raise ValueError(
                    f"ID {article_id} sudah memiliki subevent V5; tidak akan ditimpa otomatis."
                )
            assignments.at[index, "subevent_id"] = new_subevent_id
            assignments.at[index, "assignment_status"] = "assigned_to_subevent"
            assignments.at[index, "curation_status"] = f"manual_new_subevent_v7:{label}"
            manual_article_log.append({
                "article_id": article_id, "action": "create_manual_subevent",
                "source_family_id": assignments.at[index, "source_event_family_id"],
                "target_subevent_id": new_subevent_id, "subevent_label": label
            })

    # Status assignment tidak dinaikkan secara otomatis. Family-member yang
    # belum punya subevent tetap family_member_unclustered.
    merged_source_ids = [f"FAM-{n:04d}" for numbers in MERGE_GROUPS.values() for n in numbers]
    preserve_mask = assignments["curation_status"].eq("preserved_from_v5")
    assignments.loc[
        preserve_mask & assignments["source_event_family_id"].astype(str).isin(merged_source_ids),
        "curation_status"
    ] = "family_curated_from_v5"

    # Simpan catatan perubahan family per artikel.
    assignments["family_changed"] = (
        assignments["source_event_family_id"].fillna("").astype(str)
        != assignments["event_family_id"].fillna("").astype(str)
    )

    # Pastikan tidak ada family yang hilang akibat mapping.
    old_family_nonnull = assignments["source_event_family_id"].notna().sum()
    new_family_nonnull = assignments["event_family_id"].notna().sum()
    if old_family_nonnull != new_family_nonnull:
        raise RuntimeError("Jumlah artikel dengan family berubah setelah mapping.")

    log(f"Family V5             : {len(source_family_ids):,}")
    log(f"Family V7             : {assignments['event_family_id'].nunique(dropna=True):,}")
    log(f"Subevent V5           : {len(subevent_map):,}")
    log(f"Artikel family berubah: {int(assignments['family_changed'].sum()):,}")

    # -----------------------------------------------------------------
    # 7. OUTPUT ASSIGNMENT, UNCLASSIFIED, FAMILY, SUBEVENT
    # -----------------------------------------------------------------

    log("\n[3/7] Menyusun tabel assignment dan ringkasan...")

    # Urutan kolom informatif, kolom asli tetap dipertahankan.
    preferred = [
        "id", "title", "summary", "published_at", "tanggal", "source",
        "original_v1_event_id", "topic_id", "topic_name",
        "source_event_family_id", "source_subevent_id",
        "event_family_id", "subevent_id", "assignment_status",
        "curation_status", "family_changed"
    ]
    assignment_columns = [c for c in preferred if c in assignments.columns]
    assignment_columns += [c for c in assignments.columns if c not in assignment_columns]
    assignments = assignments[assignment_columns].sort_values("id").reset_index(drop=True)

    # Unclassified V7 mencakup artikel yang belum memiliki subevent.
    # Ini termasuk anggota family yang statusnya family_member_unclustered.
    unclassified_v7 = assignments.loc[
        assignments["subevent_id"].isna()
    ].copy()

    family_rows = []
    for event_id, group in assignments.loc[assignments["event_family_id"].notna()].groupby("event_family_id"):
        family_rows.append({
            "event_family_id": event_id,
            "source_family_ids": join_unique(group["source_event_family_id"].astype("string")),
            "total_articles": int(group["id"].nunique()),
            "subevent_articles": int(group["subevent_id"].notna().sum()),
            "family_member_unclustered": int(group["subevent_id"].isna().sum()),
            "start_date": (
                pd.to_datetime(group["published_at"], errors="coerce").min().date().isoformat()
                if pd.to_datetime(group["published_at"], errors="coerce").notna().any() else ""
            ),
            "end_date": (
                pd.to_datetime(group["published_at"], errors="coerce").max().date().isoformat()
                if pd.to_datetime(group["published_at"], errors="coerce").notna().any() else ""
            ),
            "sources_count": int(group["source"].dropna().astype(str).nunique()) if "source" in group else 0,
            "sources": join_unique(group["source"]) if "source" in group else "",
            "topic_ids": join_unique(group["topic_id"]) if "topic_id" in group else "",
            "topic_names": join_unique(group["topic_name"]) if "topic_name" in group else "",
            "sample_titles": " || ".join(group["title"].dropna().astype(str).head(5).tolist()),
            "curation_group": family_group_names.get(event_id, "")
        })
    families_v7 = pd.DataFrame(family_rows).sort_values("event_family_id")

    subevent_rows = []
    subevent_assignments = assignments.loc[
        assignments["event_family_id"].notna() & assignments["subevent_id"].notna()
    ]
    for (event_id, sub_id), group in subevent_assignments.groupby(["event_family_id", "subevent_id"]):
        dates = pd.to_datetime(group["published_at"], errors="coerce")
        subevent_rows.append({
            "event_family_id": event_id,
            "subevent_id": sub_id,
            "source_family_ids": join_unique(group["source_event_family_id"].astype("string")),
            "source_subevent_ids": join_unique(group["source_subevent_id"].astype("string")),
            "start_date": dates.min().date().isoformat() if dates.notna().any() else "",
            "end_date": dates.max().date().isoformat() if dates.notna().any() else "",
            "total_articles": int(group["id"].nunique()),
            "sources_count": int(group["source"].dropna().astype(str).nunique()) if "source" in group else 0,
            "sources": join_unique(group["source"]) if "source" in group else "",
            "mean_hybrid_similarity": None,
            "mean_semantic_similarity": None,
            "sample_titles": " || ".join(group["title"].dropna().astype(str).head(5).tolist())
        })
    subevents_v7 = pd.DataFrame(subevent_rows).sort_values(["event_family_id", "subevent_id"])

    # -----------------------------------------------------------------
    # 8. EDGE FILES DAN RELATED EVENTS
    # -----------------------------------------------------------------

    log("\n[4/7] Memetakan edge V5 ke ID V7...")

    family_edges_v7 = family_edges_v5.copy()
    if "event_family_id" in family_edges_v7.columns:
        family_edges_v7["source_event_family_id"] = family_edges_v7["event_family_id"]
        family_edges_v7["event_family_id"] = family_edges_v7["source_event_family_id"].map(family_map)

    subevent_edges_v7 = subevent_edges_v5.copy()
    if "event_family_id" in subevent_edges_v7.columns:
        subevent_edges_v7["source_event_family_id"] = subevent_edges_v7["event_family_id"]
        subevent_edges_v7["event_family_id"] = subevent_edges_v7["source_event_family_id"].map(family_map)
    if "subevent_id" in subevent_edges_v7.columns:
        subevent_edges_v7["source_subevent_id"] = subevent_edges_v7["subevent_id"]
        subevent_edges_v7["subevent_id"] = subevent_edges_v7.apply(
            lambda row: subevent_map.get(
                (str(row["source_event_family_id"]), str(row["source_subevent_id"])),
                pd.NA
            ),
            axis=1
        )

    # Audit pasangan: hitung ulang indikator same-family dan same-subevent
    # berdasarkan hasil V7, tanpa menghitung ulang similarity.
    pair_audit_v7 = pair_audit_v5.copy()
    article_lookup = assignments.set_index("id")[["event_family_id", "subevent_id"]]
    for col in ["article_id_1", "article_id_2"]:
        pair_audit_v7[col] = pd.to_numeric(pair_audit_v7[col], errors="raise").astype("int64")

    pair_audit_v7["family_v7_1"] = pair_audit_v7["article_id_1"].map(article_lookup["event_family_id"])
    pair_audit_v7["family_v7_2"] = pair_audit_v7["article_id_2"].map(article_lookup["event_family_id"])
    pair_audit_v7["subevent_v7_1"] = pair_audit_v7["article_id_1"].map(article_lookup["subevent_id"])
    pair_audit_v7["subevent_v7_2"] = pair_audit_v7["article_id_2"].map(article_lookup["subevent_id"])
    pair_audit_v7["same_event_family_v7"] = (
        pair_audit_v7["family_v7_1"].notna()
        & pair_audit_v7["family_v7_1"].eq(pair_audit_v7["family_v7_2"])
    )
    pair_audit_v7["same_subevent_v7"] = (
        pair_audit_v7["same_event_family_v7"]
        & pair_audit_v7["subevent_v7_1"].notna()
        & pair_audit_v7["subevent_v7_1"].eq(pair_audit_v7["subevent_v7_2"])
    )


    # -----------------------------------------------------------------
    # METRIK SIMILARITY PER SUBEVENT V7
    # -----------------------------------------------------------------

    same_subevent_pairs_v7 = pair_audit_v7.loc[
        pair_audit_v7["same_subevent_v7"].eq(True)
    ].copy()

    same_subevent_pairs_v7["semantic_similarity"] = pd.to_numeric(
        same_subevent_pairs_v7["semantic_similarity"],
        errors="coerce"
    )
    same_subevent_pairs_v7["hybrid_similarity"] = pd.to_numeric(
        same_subevent_pairs_v7["hybrid_similarity"],
        errors="coerce"
    )

    subevent_metrics_v7 = (
        same_subevent_pairs_v7
        .groupby(
            ["family_v7_1", "subevent_v7_1"],
            dropna=False
        )
        .agg(
            edge_pairs_count=("article_id_1", "size"),
            mean_hybrid_similarity=("hybrid_similarity", "mean"),
            min_hybrid_similarity=("hybrid_similarity", "min"),
            max_hybrid_similarity=("hybrid_similarity", "max"),
            mean_semantic_similarity=("semantic_similarity", "mean"),
            min_semantic_similarity=("semantic_similarity", "min"),
            max_semantic_similarity=("semantic_similarity", "max"),
        )
        .reset_index()
    )

    subevents_v7 = subevents_v7.drop(
        columns=[
            "mean_hybrid_similarity",
            "mean_semantic_similarity"
        ],
        errors="ignore"
    )

    subevents_v7 = subevents_v7.merge(
        subevent_metrics_v7,
        left_on=["event_family_id", "subevent_id"],
        right_on=["family_v7_1", "subevent_v7_1"],
        how="left",
        validate="one_to_one"
    ).drop(
        columns=["family_v7_1", "subevent_v7_1"]
    )

    subevents_v7["edge_pairs_count"] = (
        subevents_v7["edge_pairs_count"]
        .fillna(0)
        .astype("int64")
    )

    if int(subevents_v7["edge_pairs_count"].sum()) != len(
        same_subevent_pairs_v7
    ):
        raise RuntimeError(
            "Jumlah pasangan similarity tidak cocok dengan rekap subevent."
        )

    log(
        f"Pasangan artikel dalam subevent: "
        f"{len(same_subevent_pairs_v7):,}"
    )
    log(
        f"Subevent dengan metrik pasangan: "
        f"{int((subevents_v7['edge_pairs_count'] > 0).sum()):,}"
    )

    # Relasi antarfamily dibuat hanya jika kedua family tersedia dan tidak
    # menjadi satu family yang sama setelah kurasi.
    related_rows = []
    for left_num, right_num, relation_type, note in RELATED_EVENT_RULES:
        left_old = f"FAM-{left_num:04d}"
        right_old = f"FAM-{right_num:04d}"
        left_new = family_map.get(left_old)
        right_new = family_map.get(right_old)
        if not left_new or not right_new or left_new == right_new:
            continue
        related_rows.append({
            "event_family_id_1": left_new,
            "event_family_id_2": right_new,
            "source_family_id_1": left_old,
            "source_family_id_2": right_old,
            "relation_type": relation_type,
            "curation_note": note
        })
    related_edges_v7 = pd.DataFrame(related_rows).drop_duplicates()

    # -----------------------------------------------------------------
    # 9. LOG KURASI DAN METADATA
    # -----------------------------------------------------------------

    log("\n[5/7] Membuat log kurasi dan metadata...")

    curation_log_rows = []
    for new_id, group in assignments.loc[assignments["event_family_id"].notna()].groupby("event_family_id"):
        source_ids = sorted(
            group["source_event_family_id"].dropna().astype(str).unique(),
            key=lambda value: fam_number(value) or 999999
        )
        changed = len(source_ids) > 1
        curation_log_rows.append({
            "event_family_id": new_id,
            "source_family_ids": ";".join(source_ids),
            "action": "merge_families" if changed else "preserve_family",
            "article_count": int(group["id"].nunique()),
            "note": (
                "Digabung berdasarkan audit manual; subevent asal tetap dipertahankan terpisah."
                if changed else
                "Family dipertahankan karena tidak ada keputusan penggabungan eksplisit."
            )
        })
    curation_log_v7 = pd.DataFrame(curation_log_rows)

    # Catatan tambahan untuk keputusan yang sengaja tidak digabung.
    safeguards = [
        ("FAM-0006", "FAM-0009", "not_merged", "MotoGP Portugal dan Valencia adalah kejadian berbeda."),
        ("FAM-0014", "FAM-0049", "not_merged", "Kasus WNI Kebumen belum terbukti satu jaringan dengan perkara perekrutan FAM-0014."),
        ("FAM-0014", "FAM-0118", "not_merged", "Hubungan jaringan perekrutan belum terverifikasi."),
        ("FAM-0054", "FAM-0055", "not_merged", "Perkara etik Tedjo dan Iman dipertahankan terpisah."),
        ("FAM-0024", "FAM-0002", "not_merged", "Kerusuhan Sorong tidak otomatis sama dengan kerusuhan Kendari/Papua."),
        ("FAM-0025", "FAM-0002", "not_merged", "Kasus Olla Kambuway adalah proses penegakan hukum tersendiri."),
        ("FAM-0013", "FAM-0109", "not_merged", "Keterkaitan proses politik Israel belum cukup untuk penggabungan."),
    ]
    safeguards_df = pd.DataFrame(
        safeguards,
        columns=["source_family_id_1", "source_family_id_2", "action", "note"]
    )
    safeguards_df["event_family_id_1"] = safeguards_df["source_family_id_1"].map(family_map)
    safeguards_df["event_family_id_2"] = safeguards_df["source_family_id_2"].map(family_map)
    curation_log_v7 = pd.concat([curation_log_v7, safeguards_df], ignore_index=True, sort=False)

    # Output folder unik; tidak pernah menimpa folder V5 atau output V7 terdahulu.
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = OUTPUT_ROOT / f"event_tracking_v7_{timestamp}"
    suffix = 1
    while output_dir.exists():
        output_dir = OUTPUT_ROOT / f"event_tracking_v7_{timestamp}_{suffix:02d}"
        suffix += 1
    output_dir.mkdir(parents=True, exist_ok=False)

    # -----------------------------------------------------------------
    # 10. VALIDASI SEBELUM SIMPAN
    # -----------------------------------------------------------------

    log("\n[6/7] Validasi hasil V7...")
    if len(assignments) != len(pd.read_csv(assignments_path, usecols=["id"])):
        raise RuntimeError("Jumlah baris assignment berubah.")
    if assignments["id"].nunique() != len(assignments):
        raise RuntimeError("ID artikel tidak unik.")

    if assignments["id"].duplicated().any():
        raise RuntimeError("Ditemukan ID artikel duplikat pada V7.")

    if set(assignments["id"]) != assignment_ids:
        raise RuntimeError("Himpunan ID artikel V7 tidak sama dengan V5.")

    # Semua artikel di file unclassified V5 harus tetap ada di assignment V7.
    if not unclassified_ids.issubset(set(assignments["id"])):
        raise RuntimeError("Ada artikel unclassified V5 yang hilang.")

    # Tidak boleh ada subevent tanpa family.
    invalid_subevents = assignments["subevent_id"].notna() & assignments["event_family_id"].isna()
    if invalid_subevents.any():
        raise RuntimeError("Ada artikel memiliki subevent tanpa event family.")

    # Subevent harus memiliki prefix family induk yang sesuai.
    invalid_prefix = assignments.loc[
        assignments["subevent_id"].notna()
        & ~assignments.apply(
            lambda row: str(row["subevent_id"]).startswith(str(row["event_family_id"]) + "-SE"),
            axis=1
        )
    ]
    if not invalid_prefix.empty:
        raise RuntimeError("Ada ID subevent yang tidak cocok dengan family induknya.")

    # Unclassified hasil V7 disusun berdasarkan assignment tanpa subevent.
    expected_unclustered = set(
        assignments.loc[assignments["subevent_id"].isna(), "id"].astype(int)
    )
    actual_unclustered = set(unclassified_v7["id"].astype(int))
    if expected_unclustered != actual_unclustered:
        raise RuntimeError("Validasi unclassified V7 tidak cocok.")

    # -----------------------------------------------------------------
    # 11. SAVE
    # -----------------------------------------------------------------

    log("\n[7/7] Menyimpan artefak V7...")
    assignments.to_csv(output_dir / "event_article_assignments_v7.csv", index=False, encoding="utf-8-sig")
    unclassified_v7.to_csv(output_dir / "event_unclassified_articles_v7.csv", index=False, encoding="utf-8-sig")
    families_v7.to_csv(output_dir / "event_families_v7.csv", index=False, encoding="utf-8-sig")
    subevents_v7.to_csv(output_dir / "event_subevents_v7.csv", index=False, encoding="utf-8-sig")
    family_edges_v7.to_csv(output_dir / "event_family_edges_v7.csv", index=False, encoding="utf-8-sig")
    subevent_edges_v7.to_csv(output_dir / "event_subevent_edges_v7.csv", index=False, encoding="utf-8-sig")
    pair_audit_v7.to_csv(output_dir / "event_pair_audit_v7.csv", index=False, encoding="utf-8-sig")
    related_edges_v7.to_csv(output_dir / "event_related_edges_v7.csv", index=False, encoding="utf-8-sig")
    curation_log_v7.to_csv(output_dir / "event_curation_log_v7.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(manual_article_log).to_csv(
        output_dir / "event_article_curation_v7.csv", index=False, encoding="utf-8-sig"
    )

    metadata_v7 = {
        "method": "Manual Event Family Curation Layer",
        "version": "V7",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "input_version": "V5",
        "input_directory": str(V5_ROOT),
        "output_directory": str(output_dir),
        "embedding_recomputed": False,
        "bertopic_retrained": False,
        "database_modified": False,
        "v5_artifacts_modified": False,
        "total_articles": int(len(assignments)),
        "unique_article_ids": int(assignments["id"].nunique()),
        "source_family_count": int(len(source_family_ids)),
        "final_family_count": int(assignments["event_family_id"].nunique(dropna=True)),
        "final_subevent_count": int(assignments["subevent_id"].nunique(dropna=True)),
        "articles_with_family": int(assignments["event_family_id"].notna().sum()),
        "articles_with_subevent": int(assignments["subevent_id"].notna().sum()),
        "articles_without_subevent": int(assignments["subevent_id"].isna().sum()),
        "unclassified_v5_rows": int(len(unclassified_v5)),
        "unclassified_v7_rows": int(len(unclassified_v7)),
        "family_merge_groups": {
            key: [f"FAM-{number:04d}" for number in numbers]
            for key, numbers in MERGE_GROUPS.items()
        },
        "subevent_policy": (
            "Subevent V5 dipertahankan sebagai unit terpisah setelah family digabung. "
            "Artikel tanpa subevent tidak dipaksa masuk ke subevent baru."
        ),
        "related_event_edges": int(len(related_edges_v7)),
        "manual_article_reassignments": int(len(manual_article_log)),
        "manual_new_subevent_groups": int(len(MANUAL_NEW_SUBEVENT_GROUPS)),
        "validation": {
            "assignment_ids_unique": True,
            "assignment_id_set_preserved": True,
            "no_article_lost": True,
            "no_duplicate_article_id": True,
            "no_subevent_without_family": True,
            "unclassified_v7_matches_missing_subevent": True
        }
    }
    with (output_dir / "event_tracking_v7_metadata.json").open("w", encoding="utf-8") as file:
        json.dump(metadata_v7, file, ensure_ascii=False, indent=2)

    # Simpan ringkasan teks yang mudah diperiksa tanpa membuka semua CSV.
    summary_lines = [
        "EVENT TRACKING V7 - SUMMARY",
        "=" * 60,
        f"Output directory             : {output_dir}",
        f"Total articles               : {len(assignments):,}",
        f"Unique article IDs           : {assignments['id'].nunique():,}",
        f"Source families V5           : {len(source_family_ids):,}",
        f"Final families V7             : {assignments['event_family_id'].nunique(dropna=True):,}",
        f"Final subevents V7            : {assignments['subevent_id'].nunique(dropna=True):,}",
        f"Articles with family          : {assignments['event_family_id'].notna().sum():,}",
        f"Articles with subevent        : {assignments['subevent_id'].notna().sum():,}",
        f"Articles without subevent     : {assignments['subevent_id'].isna().sum():,}",
        f"Related event edges           : {len(related_edges_v7):,}",
        "",
        "VALIDATION: PASSED",
        "V5 files/database/models were not modified."
    ]
    (output_dir / "event_tracking_v7_summary.txt").write_text(
        "\n".join(summary_lines), encoding="utf-8"
    )

    log("\n" + "=" * 88)
    log("EVENT TRACKING V7 SELESAI")
    log("=" * 88)
    log(f"Output       : {output_dir}")
    log(f"Artikel      : {len(assignments):,}")
    log(f"Family V7    : {assignments['event_family_id'].nunique(dropna=True):,}")
    log(f"Subevent V7  : {assignments['subevent_id'].nunique(dropna=True):,}")
    log(f"Tanpa subevent: {assignments['subevent_id'].isna().sum():,}")
    log("Validasi     : PASSED")
    log("Database     : TIDAK DIUBAH")
    log("Model        : TIDAK DIUBAH")
    log("Output V5    : TIDAK DIUBAH")
    log("=" * 88)


if __name__ == "__main__":
    main()
