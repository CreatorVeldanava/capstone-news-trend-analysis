from __future__ import annotations

import csv
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo
import os
import sqlite3
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[2]
APP_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT / "dashboard-frontend"

configured_data_dir = os.getenv("NEWS_DATA_DIR")
DATA_DIR = Path(configured_data_dir).expanduser() if configured_data_dir else ROOT / "outputs"
HANDOFF_DIR = ROOT / 'transfer' / 'transfer' / 'fatih_handoff_20261215'
DB_PATH = Path(os.getenv("NEWS_DB_PATH", str(ROOT / "data" / "news.db")))

app = FastAPI(
    title="News Trend Analysis API",
    description="API lokal untuk dashboard analisis tren dan evolusi topik berita.",
    version="1.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/assets", StaticFiles(directory=FRONTEND_DIR), name="assets")

CSV_FILES = {
    "assignments": "integrated_article_assignments.csv",
    "families": "event_family_summary.csv",
    "subevents": "event_subevent_summary.csv",
    "event_daily": "event_daily_summary.csv",
    "topic_events": "topic_event_summary.csv",
    "topic_daily": "topic_daily_tracking.csv",
    "topic_summary": "topic_tracking_summary.csv",
    "topic_trend": "topic_trend_daily.csv",
}


def find_csv(filename: str) -> Path | None:
    candidates = [
        HANDOFF_DIR / "Integration" / filename,
        HANDOFF_DIR / "EventTracking" / filename,
        HANDOFF_DIR / "TopicTracking" / filename,
        HANDOFF_DIR / "TrendAnalysis" / filename,
        DATA_DIR / filename,
        ROOT / "outputs" / filename,
        ROOT / "outputs" / "Integration" / filename,
        ROOT / "outputs" / "EventTracking" / filename,
        ROOT / "outputs" / "TrendAnalysis" / filename,
    ]

    for candidate in candidates:
        if candidate.is_file():
            return candidate

    for search_root in [HANDOFF_DIR, DATA_DIR, ROOT / "outputs"]:
        if search_root.is_dir():
            try:
                match = next(search_root.rglob(filename), None)
                if match and match.is_file():
                    return match
            except (OSError, PermissionError):
                pass

    return None

def read_csv(key: str) -> list[dict[str, str]]:
    path = find_csv(CSV_FILES[key])
    if path is None:
        return []

    try:
        with path.open("r", encoding="utf-8-sig", newline="") as file:
            return list(csv.DictReader(file))
    except (OSError, csv.Error, UnicodeError):
        return []


def read_only_connection():
    uri = DB_PATH.resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=10)


def database_counts() -> dict[str, Any]:
    result = {
        "available": False,
        "article_count": 0,
        "latest_fetched_at": None,
        "latest_published_at_wib": None,
        "latest_published_date_wib": None,
    }

    if not DB_PATH.is_file():
        return result

    try:
        with read_only_connection() as conn:
            result["article_count"] = conn.execute(
                "SELECT COUNT(*) FROM articles"
            ).fetchone()[0]
            result["latest_fetched_at"] = conn.execute(
                "SELECT MAX(fetched_at) FROM articles"
            ).fetchone()[0]
            values = conn.execute(
                """SELECT published_at FROM articles
                   WHERE published_at IS NOT NULL
                   AND TRIM(published_at) <> ''"""
            ).fetchall()

        latest = None
        for (value,) in values:
            try:
                dt = parsedate_to_datetime(value)
                if dt.tzinfo is None:
                    continue
                dt = dt.astimezone(ZoneInfo("Asia/Jakarta"))
                if latest is None or dt > latest:
                    latest = dt
            except (TypeError, ValueError, OverflowError):
                continue

        if latest is not None:
            result["latest_published_at_wib"] = latest.isoformat()
            result["latest_published_date_wib"] = latest.date().isoformat()

        result["available"] = True
    except (sqlite3.Error, OSError):
        pass

    return result


def data_status() -> dict[str, Any]:
    files = {}

    for key, filename in CSV_FILES.items():
        path = find_csv(filename)
        files[key] = {
            "filename": filename,
            "available": path is not None,
            "path": str(path) if path else None,
        }

    candidate_paths = [
        Path(item["path"])
        for item in files.values()
        if item["path"]
    ]

    if DB_PATH.is_file():
        candidate_paths.append(DB_PATH)

    modification_times = []

    for candidate in candidate_paths:
        try:
            modification_times.append(candidate.stat().st_mtime)
        except (OSError, PermissionError):
            pass

    latest_file_modified_at = (
        datetime.fromtimestamp(max(modification_times)).astimezone().isoformat(timespec="seconds")
        if modification_times else None
    )

    db = database_counts()

    return {
        "data_directory": str(DATA_DIR),
        "database_path": str(DB_PATH),
        "database_available": db["available"],
        "database_article_count": db["article_count"],
        "database_latest_fetched_at": db["latest_fetched_at"],
        "latest_file_modified_at": latest_file_modified_at,
        "files": files,
        "ready": db["available"] and any(item["available"] for item in files.values()),
    }


def assignment_index() -> dict[str, dict[str, str]]:
    rows = read_csv("assignments")
    return {
        str(row.get("id", "")).strip(): row
        for row in rows
        if str(row.get("id", "")).strip()
    }


DEFAULT_CLASSIFIER_PATH = (
    ROOT
    / "outputs"
    / "topic_classifier_v2_merged_staging_20261218_041447"
    / "new_article_predictions.csv"
)
configured_classifier_path = os.getenv("NEWS_CLASSIFIER_PATH")
CLASSIFIER_PATH = (
    Path(configured_classifier_path).expanduser()
    if configured_classifier_path
    else DEFAULT_CLASSIFIER_PATH
)
if not CLASSIFIER_PATH.is_absolute():
    CLASSIFIER_PATH = ROOT / CLASSIFIER_PATH


def classifier_index() -> dict[str, dict[str, str]]:
    if not CLASSIFIER_PATH.is_file():
        return {}

    try:
        with CLASSIFIER_PATH.open(
            "r", encoding="utf-8-sig", newline=""
        ) as file:
            return {
                str(row.get("id", "")).strip(): row
                for row in csv.DictReader(file)
                if str(row.get("id", "")).strip()
            }
    except (OSError, csv.Error, UnicodeError):
        return {}


def topic_name_index() -> dict[str, str]:
    return {
        str(row.get("topic_id", "")).strip():
            str(row.get("topic_name", "")).strip()
        for row in read_csv("topic_summary")
        if str(row.get("topic_id", "")).strip()
    }


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "News Trend Analysis API"}


@app.get("/api/status")
def status():
    return data_status()


@app.get("/api/summary")
def summary():
    assignments = read_csv("assignments")
    topics = read_csv("topic_summary")
    families = read_csv("families")
    subevents = read_csv("subevents")
    daily = read_csv("topic_daily")

    db = database_counts()
    historical_assignments = assignment_index()
    predictions = classifier_index()

    historical_count = len(historical_assignments)
    new_prediction_ids = set(predictions) - set(historical_assignments)
    classifier_prediction_count = len(new_prediction_ids)

    classifier_review_count = sum(
        1
        for article_id in new_prediction_ids
        if str(
            predictions[article_id].get("review_required", "")
        ).strip().lower() == "true"
    )

    if db["available"]:
        article_count = db["article_count"]
        unanalysed_count = max(
            article_count - historical_count - classifier_prediction_count,
            0,
        )
    else:
        article_count = historical_count
        unanalysed_count = 0
        classifier_prediction_count = 0
        classifier_review_count = 0

    latest_analysis_date = None
    for row in assignments:
        candidate = (
            row.get("tanggal_wib")
            or row.get("published_at_wib")
            or row.get("published_at")
        )
        if candidate and (
            latest_analysis_date is None or candidate > latest_analysis_date
        ):
            latest_analysis_date = candidate

    if latest_analysis_date is None:
        dates = [row.get("tanggal") for row in daily if row.get("tanggal")]
        latest_analysis_date = max(dates) if dates else None

    latest_date = db.get("latest_published_date_wib") or latest_analysis_date

    return {
        "article_count": article_count,
        "database_article_count": article_count,
        "historical_analysis_article_count": historical_count,
        "classifier_prediction_article_count": classifier_prediction_count,
        "classifier_review_article_count": classifier_review_count,
        "unanalysed_article_count": unanalysed_count,
        "topic_count": len(topics),
        "event_family_count": len(families),
        "subevent_count": len(subevents),
        "latest_data_date": latest_date,
        "latest_analysis_date": latest_analysis_date,
        "latest_published_at_wib": db["latest_published_at_wib"],
        "database_latest_fetched_at": db["latest_fetched_at"],
        "topic_daily_rows": len(daily),
        "data_status": data_status(),
    }


@app.get("/api/topics")
def topics():
    return {"items": read_csv("topic_summary")}


@app.get("/api/topic-evolution")
def topic_evolution():
    return {"items": read_csv("topic_daily")}


@app.get("/api/events")
def events():
    return {
        "families": read_csv("families"),
        "subevents": read_csv("subevents"),
        "daily": read_csv("event_daily"),
        "topic_events": read_csv("topic_events"),
    }


@app.get("/api/trends")
def trends():
    return {
        "items": read_csv("topic_trend"),
        "topic_daily": read_csv("topic_daily"),
        "event_daily": read_csv("event_daily"),
    }


@app.get("/api/news")
def news(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    q: str = Query(default="", max_length=200),
    date_from: date | None = None,
    date_to: date | None = None,
    weekday: int | None = Query(default=None, ge=0, le=6),
    time_from: time | None = None,
    time_to: time | None = None,
):
    assignments = assignment_index()
    historical_count = len(assignments)
    db = database_counts()

    query_text = q.strip().lower()
    jakarta = ZoneInfo("Asia/Jakarta")
    weekday_names = [
        "Senin", "Selasa", "Rabu", "Kamis",
        "Jumat", "Sabtu", "Minggu"
    ]

    def parse_publication(value):
        try:
            published = parsedate_to_datetime(value or "")
            if published.tzinfo is None:
                published = published.replace(tzinfo=jakarta)
            return published.astimezone(jakarta)
        except (TypeError, ValueError, OverflowError):
            return None

    def matches_time_filter(published):
        if published is None:
            return False

        published_date = published.date()
        published_time = published.time().replace(tzinfo=None)

        if date_from and published_date < date_from:
            return False
        if date_to and published_date > date_to:
            return False
        if weekday is not None and published.weekday() != weekday:
            return False

        if time_from and time_to:
            if time_from <= time_to:
                if not (time_from <= published_time <= time_to):
                    return False
            else:
                # Mendukung rentang lintas tengah malam, misalnya 22:00–02:00.
                if not (
                    published_time >= time_from
                    or published_time <= time_to
                ):
                    return False
        elif time_from and published_time < time_from:
            return False
        elif time_to and published_time > time_to:
            return False

        return True

    if db["available"]:
        try:
            with read_only_connection() as conn:
                rows = conn.execute(
                    """
                    SELECT id, title, source, published_at, fetched_at,
                           url, topic_id, topic_name
                    FROM articles
                    """
                ).fetchall()

            predictions = classifier_index()
            topic_names = topic_name_index()
            matched_items = []

            for row in rows:
                article_id = str(row[0])
                published = parse_publication(row[3])

                if not matches_time_filter(published):
                    continue

                historical = assignments.get(article_id)

                if historical:
                    item = dict(historical)
                    item.update({
                        "id": article_id,
                        "title": row[1] or item.get("title", ""),
                        "source": row[2] or item.get("source", ""),
                        "published_at": row[3] or item.get("published_at", ""),
                        "url": row[5] or "",
                        "analysis_status": "Hasil analisis historis",
                    })
                else:
                    item = {
                        "id": article_id,
                        "title": row[1] or "",
                        "source": row[2] or "",
                        "published_at": row[3] or "",
                        "url": row[5] or "",
                        "topic_id": "",
                        "topic_name": "Belum dianalisis",
                        "event_family_id": "",
                        "subevent_id": "",
                        "topic_status": "Belum dianalisis",
                        "event_status": "Belum dievaluasi",
                        "assignment_status": "Belum dianalisis",
                        "analysis_status": "Belum dianalisis",
                    }

                    prediction = predictions.get(article_id)

                    if prediction:
                        predicted_id = str(
                            prediction.get("predicted_topic_id", "")
                        ).strip()

                        accepted = (
                            str(prediction.get("accepted_by_threshold", ""))
                            .strip().lower() == "true"
                        )
                        review = (
                            str(prediction.get("review_required", ""))
                            .strip().lower() == "true"
                        )

                        if review:
                            classifier_status = "Prediksi perlu review"
                        elif accepted:
                            classifier_status = (
                                "Prediksi classifier (eksperimental)"
                            )
                        else:
                            classifier_status = (
                                "Prediksi belum memenuhi threshold"
                            )

                        item.update({
                            "predicted_topic_id": predicted_id,
                            "predicted_topic_name": topic_names.get(
                                predicted_id, ""
                            ),
                            "classifier_top_score": prediction.get(
                                "top_score", ""
                            ),
                            "classifier_margin": prediction.get(
                                "margin", ""
                            ),
                            "classifier_accepted_by_threshold": (
                                prediction.get("accepted_by_threshold", "")
                            ),
                            "classifier_review_required": (
                                prediction.get("review_required", "")
                            ),
                            "classifier_review_reason": (
                                prediction.get("review_reason", "")
                            ),
                            "classifier_status": classifier_status,
                            "analysis_status": classifier_status,
                        })

                if published:
                    item.update({
                        "published_at_wib": published.isoformat(),
                        "tanggal_wib": published.date().isoformat(),
                        "day_name_wib": weekday_names[published.weekday()],
                        "weekday_wib": published.weekday(),
                        "time_wib": published.strftime("%H:%M:%S"),
                        "hour_wib": published.hour,
                    })

                if query_text:
                    searchable = [
                        item.get("id", ""),
                        item.get("title", ""),
                        item.get("source", ""),
                        item.get("topic_name", ""),
                        item.get("predicted_topic_name", ""),
                        item.get("event_family_id", ""),
                        item.get("subevent_id", ""),
                        item.get("analysis_status", ""),
                        item.get("classifier_status", ""),
                        item.get("event_status", ""),
                    ]
                    if not any(
                        query_text in str(value or "").lower()
                        for value in searchable
                    ):
                        continue

                sort_timestamp = (
                    published.timestamp() if published else float("-inf")
                )
                matched_items.append((sort_timestamp, item))

            matched_items.sort(key=lambda pair: pair[0], reverse=True)

            filtered_total = len(matched_items)
            page_items = [
                item for _, item in matched_items[offset:offset + limit]
            ]

            return {
                "items": page_items,
                "total": db["article_count"],
                "filtered_total": filtered_total,
                "historical_analysis_total": historical_count,
                "classifier_prediction_total": len(
                    set(predictions) - set(assignments)
                ),
                "unanalysed_total": max(
                    db["article_count"]
                    - historical_count
                    - len(set(predictions) - set(assignments)),
                    0,
                ),
                "limit": limit,
                "offset": offset,
                "has_more": offset + len(page_items) < filtered_total,
                "filters": {
                    "q": q,
                    "date_from": date_from.isoformat() if date_from else None,
                    "date_to": date_to.isoformat() if date_to else None,
                    "weekday": weekday,
                    "time_from": time_from.isoformat() if time_from else None,
                    "time_to": time_to.isoformat() if time_to else None,
                    "timezone": "Asia/Jakarta",
                },
                "source": "SQLite database + historical analysis snapshot",
            }

        except sqlite3.Error as exc:
            return {
                "items": [],
                "total": 0,
                "filtered_total": 0,
                "historical_analysis_total": historical_count,
                "unanalysed_total": 0,
                "error": str(exc),
            }

    # Fallback jika database tidak tersedia.
    rows = read_csv("assignments")
    fallback_items = []

    for item in rows:
        value = (
            item.get("published_at_wib")
            or item.get("published_at")
            or item.get("tanggal_wib")
            or item.get("tanggal")
            or ""
        )
        published = parse_publication(value)

        if not matches_time_filter(published):
            continue

        if query_text:
            searchable = [
                item.get("title", ""),
                item.get("source", ""),
                item.get("topic_name", ""),
                item.get("event_family_id", ""),
                item.get("event_status", ""),
            ]
            if not any(
                query_text in str(value or "").lower()
                for value in searchable
            ):
                continue

        fallback_items.append(item)

    filtered_total = len(fallback_items)

    return {
        "items": fallback_items[offset:offset + limit],
        "total": len(rows),
        "filtered_total": filtered_total,
        "historical_analysis_total": len(rows),
        "unanalysed_total": 0,
        "limit": limit,
        "offset": offset,
        "has_more": offset + limit < filtered_total,
        "source": "Historical analysis snapshot (database unavailable)",
    }
@app.get("/", include_in_schema=False)
def index():
    index_file = FRONTEND_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(index_file)

    return {
        "message": "Frontend belum dibuat.",
        "api_docs": "/docs",
        "health": "/api/health",
    }
