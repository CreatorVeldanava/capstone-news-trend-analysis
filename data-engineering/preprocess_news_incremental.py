import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from preprocess_news import clean_text, process_text

BASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DB = BASE_DIR / "data" / "news.db"
BACKUP_DIR = BASE_DIR / "outputs" / "preprocess_backups"


def create_backup(db_path):
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = BACKUP_DIR / f"news_before_incremental_{timestamp}.db"

    if backup_path.exists():
        raise FileExistsError(backup_path)

    with sqlite3.connect(db_path) as source:
        with sqlite3.connect(backup_path) as destination:
            source.backup(destination)

    return backup_path


def preprocess_incremental(db_path):
    if not db_path.exists():
        raise FileNotFoundError(f"Database tidak ditemukan: {db_path}")

    print("Database:", db_path)

    with sqlite3.connect(db_path, timeout=30) as con:
        con.execute("PRAGMA busy_timeout = 30000")

        columns = {
            row[1] for row in con.execute("PRAGMA table_info(articles)")
        }

        required = {"id", "title", "summary", "cleaned_text", "processed_text"}

        if not required.issubset(columns):
            raise RuntimeError(
                f"Kolom database tidak lengkap: {required - columns}"
            )

        rows = con.execute("""
            SELECT id, title, summary
            FROM articles
            WHERE cleaned_text IS NULL
               OR TRIM(cleaned_text) = ''
               OR processed_text IS NULL
               OR TRIM(processed_text) = ''
            ORDER BY id
        """).fetchall()

    print("Artikel perlu diproses:", len(rows))

    if not rows:
        print("Tidak ada artikel baru yang perlu diproses.")
        return 0

    backup_path = create_backup(db_path)
    print("Backup:", backup_path)

    updated = 0

    try:
        with sqlite3.connect(db_path, timeout=30) as con:
            con.execute("PRAGMA busy_timeout = 30000")
            con.execute("BEGIN IMMEDIATE")

            for article_id, title, summary in rows:
                cleaned = clean_text(f"{title or ''} {summary or ''}")
                processed = process_text(cleaned)

                if not cleaned or not processed:
                    raise RuntimeError(
                        f"Teks hasil preprocessing kosong pada ID {article_id}"
                    )

                cursor = con.execute("""
                    UPDATE articles
                    SET cleaned_text = ?, processed_text = ?
                    WHERE id = ?
                """, (cleaned, processed, article_id))

                if cursor.rowcount != 1:
                    raise RuntimeError(
                        f"Update gagal atau ID tidak ditemukan: {article_id}"
                    )

                updated += 1

            remaining = con.execute("""
                SELECT COUNT(*)
                FROM articles
                WHERE cleaned_text IS NULL
                   OR TRIM(cleaned_text) = ''
                   OR processed_text IS NULL
                   OR TRIM(processed_text) = ''
            """).fetchone()[0]

            if remaining:
                raise RuntimeError(
                    f"Masih ada {remaining} artikel tanpa preprocessing."
                )

            con.commit()

    except Exception:
        print("ERROR: transaksi dibatalkan; perubahan tidak disimpan.")
        raise

    with sqlite3.connect(db_path) as con:
        total = con.execute(
            "SELECT COUNT(*) FROM articles"
        ).fetchone()[0]

    print("\n=== PREPROCESSING INKREMENTAL BERHASIL ===")
    print("Artikel diperbarui :", updated)
    print("Total artikel      :", total)
    print("Artikel tersisa    : 0")
    print("Backup             :", backup_path)

    return 0


def main():
    parser = argparse.ArgumentParser(
        description="Preprocessing inkremental artikel berita."
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=DEFAULT_DB,
        help="Lokasi database SQLite yang akan diproses."
    )

    args = parser.parse_args()
    db_path = args.db_path.resolve()

    try:
        return preprocess_incremental(db_path)
    except Exception as exc:
        print(f"PREPROCESSING GAGAL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
