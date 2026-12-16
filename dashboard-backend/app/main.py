from __future__ import annotations

import csv
from datetime import datetime
import os
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[2]
APP_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT / "dashboard-frontend"

configured_data_dir = os.getenv("NEWS_DATA_DIR")
DATA_DIR = Path(configured_data_dir).expanduser() if configured_data_dir else ROOT / "outputs"
DB_PATH = Path(os.getenv("NEWS_DB_PATH", str(ROOT / "data" / "news.db")))

app = FastAPI(
    title="News Trend Analysis API",
    description="API lokal untuk dashboard analisis tren dan evolusi topik berita.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

CSV_FILES = {
    "assignments": "integrated_article_assignments.csv",
    "families": "event_family_summary.csv",
    "subevents": "event_subevent_summary.csv",
    "event_daily": "event_daily_summary.csv",
    "topic_events": "topic_event_summary.csv",
    "topic_daily": "topic_daily_tracking.csv",
    "topic_summary": "topic_tracking_summary.csv",
}


def find_csv(filename: str) -> Path | None:
    candidates = [
        DATA_DIR / filename,
        ROOT / "outputs" / filename,
        ROOT / "outputs" / "Integration" / filename,
        ROOT / "outputs" / "EventTracking" / filename,
        ROOT / "outputs" / "TrendAnalysis" / filename,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate

    search_roots = [DATA_DIR, ROOT / "outputs"]
    for search_root in search_roots:
        if search_root.is_dir():
            try:
                match = next(search_root.rglob(filename), None)
                if match and match.is_file():
                    return match
            except (OSError, PermissionError):
                pass
    return None


def read_csv(key: str) -> list[dict[str, str]]:
    filename = CSV_FILES[key]
    path = find_csv(filename)
    if path is None:
        return []
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as file:
            return list(csv.DictReader(file))
    except (OSError, csv.Error, UnicodeError):
        return []


def to_number(value: Any, default: int = 0) -> int:
    try:
        return int(float(str(value).replace(",", "").strip()))
    except (TypeError, ValueError):
        return default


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

    return {
        "data_directory": str(DATA_DIR),
        "database_path": str(DB_PATH),
        "database_available": DB_PATH.is_file(),
        "files": files,
        "ready": any(item["available"] for item in files.values()),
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

    article_count = len(assignments)
    if not article_count and DB_PATH.is_file():
        try:
            with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as conn:
                article_count = conn.execute("SELECT COUNT(*) FROM news").fetchone()[0]
        except (sqlite3.Error, OSError):
            pass

    latest_date = None
    for row in assignments:
        candidate = row.get("tanggal_wib") or row.get("published_at_wib") or row.get("published_at")
        if candidate and (latest_date is None or candidate > latest_date):
            latest_date = candidate

    if latest_date is None:
        dates = [row.get("tanggal") for row in daily if row.get("tanggal")]
        latest_date = max(dates) if dates else None

    return {
        "article_count": article_count,
        "topic_count": len(topics),
        "event_family_count": len(families),
        "subevent_count": len(subevents),
        "latest_data_date": latest_date,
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
    return {"items": read_csv("event_daily"), "topic_daily": read_csv("topic_daily")}


@app.get("/api/news")
def news(limit: int = 100):
    limit = max(1, min(limit, 500))
    rows = read_csv("assignments")
    return {"items": rows[:limit], "total": len(rows)}


if FRONTEND_DIR.is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIR), name="assets")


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
