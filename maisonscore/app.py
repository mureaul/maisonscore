import asyncio
import calendar
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Hashable, Optional, TypeVar

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

APP_VERSION = "20.1.33"
StructuralBucket = TypeVar("StructuralBucket", bound=Hashable)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("MAISONSCORE_DATA_DIR", str(BASE_DIR / "data")))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "maisonscore.db"
HOST_PROJECT_DIR = Path(os.environ.get("MAISONSCORE_HOST_DIR", "/host/maisonscore"))
STATIC_DIR = BASE_DIR / "static"

logger = logging.getLogger("maisonscore")

app = FastAPI(title="MaisonScore API", version=APP_VERSION)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

DEFAULT_LEVELS = ["RDC"]
DEFAULT_ZONES = [
    ("Cuisine", "RDC"),
]
DEFAULT_FREQUENCIES = [
    ("Quotidien", 1),
    ("Hebdo", 7),
    ("Bi-hebdo", 14),
    ("Mensuel", 30),
    ("Trimestriel", 90),
    ("Semestriel", 182),
    ("Annuel", 365),
    ("Ponctuel", None),
]
DEFAULT_THRESHOLDS = {
    "Quotidien": 5,
    "Hebdo": 4,
    "Bi-hebdo": 3,
    "Mensuel": 3,
    "Trimestriel": 2,
    "Semestriel": 2,
    "Annuel": 1,
    "Ponctuel": 999,
}
DEFAULT_CHILD_BONUS_POTENTIAL_PERCENT = 100

DEFAULT_BACKUP_SETTINGS = {
    "backup_enabled": "1",
    "backup_frequency": "daily",
    "backup_path": str(DATA_DIR / "backups"),
    "backup_keep_count": "14",
    "backup_last_run": "",
}

DEFAULT_GITHUB_SETTINGS = {
    "github_backup_enabled": "0",
    "github_repo_url": "",
    "github_branch": "main",
    "github_target_folder": "maisonscore",
    "github_local_repo_dir": str(DATA_DIR / "github_repo"),
    "github_token": "",
    "github_auto_on_version": "1",
    "github_last_version": "",
    "github_last_sync": "",
    "github_last_status": "",
}

MEMBER_COLORS = ["#10b981", "#3b82f6", "#f59e0b", "#a855f7", "#ec4899", "#06b6d4"]

DEFAULT_CHORE_ICONS = [
    ("broom", "Balai", '<path d="M4 20h10M12 4l8 8-4 4-8-8 4-4zM6 14l4 4-2 2H4v-2l2-2z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'),
    ("vacuum", "Aspirateur", '<rect x="5" y="13" width="10" height="6" rx="2" fill="none" stroke="currentColor" stroke-width="2"/><path d="M15 16h2a2 2 0 0 0 2-2V7a3 3 0 0 0-6 0v6" fill="none" stroke="currentColor" stroke-width="2"/>'),
    ("sponge", "Éponge", '<rect x="3" y="8" width="18" height="9" rx="3" fill="none" stroke="currentColor" stroke-width="2"/><path d="M7 8l3-3h6l3 3" fill="none" stroke="currentColor" stroke-width="2"/>'),
    ("laundry", "Linge", '<rect x="4" y="3" width="16" height="18" rx="2" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="13" r="4" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="8" cy="6.5" r="1" fill="currentColor"/>'),
    ("dishes", "Vaisselle", '<circle cx="12" cy="12" r="7" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="3" fill="none" stroke="currentColor" stroke-width="2"/>'),
    ("kitchen", "Cuisine", '<path d="M6 3v8M9 3v8M7.5 11v10M16 3c0 4 2 5 2 8v10" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'),
    ("trash", "Poubelles", '<path d="M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'),
    ("windows", "Vitres", '<rect x="4" y="4" width="16" height="16" rx="2" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 4v16M4 12h16" stroke="currentColor" stroke-width="2"/>'),
    ("garden", "Jardin", '<path d="M12 21V11M12 15c-4 0-7-3-7-7 4 0 7 3 7 7zm0-2c4 0 7-3 7-7-4 0-7 3-7 7z" fill="none" stroke="currentColor" stroke-width="2"/>'),
    ("pool", "Piscine", '<path d="M2 15c2 2 4 2 6 0s4-2 6 0 4 2 6 0M2 19c2 2 4 2 6 0s4-2 6 0 4 2 6 0M7 11V6a2 2 0 0 1 4 0v5M13 11V6a2 2 0 0 1 4 0v5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'),
    ("tools", "Technique", '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l2-2a6 6 0 0 1-7.8 7.8l-7.2 7.2a2 2 0 0 1-2.8-2.8l7.2-7.2a6 6 0 0 1 7.8-7.8z" fill="none" stroke="currentColor" stroke-width="2"/>'),
    ("box", "Rangement", '<path d="M3 8l9-4 9 4-9 4-9-4zM3 8v9l9 4 9-4V8M12 12v9" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'),
    ("sparkle", "Initiative", '<path d="M12 3l2.2 6.3L21 12l-6.8 2.7L12 21l-2.2-6.3L3 12l6.8-2.7z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'),
]

DEFAULT_CHALLENGE_ICONS = [
    ("trophy", "Trophée", '<path d="M6 4h12v5a6 6 0 0 1-12 0V4zM6 6H3v2a3 3 0 0 0 3 3M18 6h3v2a3 3 0 0 1-3 3M12 15v5M8 20h8" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'),
    ("gift", "Cadeau", '<rect x="3" y="9" width="18" height="12" rx="2" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 9v12M3 14h18M12 9c-2 0-4-2-4-4a2 2 0 0 1 4 0c0 2 0 4 0 4zm0 0c2 0 4-2 4-4a2 2 0 0 0-4 0" fill="none" stroke="currentColor" stroke-width="2"/>'),
    ("star", "Étoile", '<polygon points="12 3 14.9 9 21.5 9.9 16.7 14.6 17.9 21.2 12 18.1 6.1 21.2 7.3 14.6 2.5 9.9 9.1 9" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'),
    ("medal", "Médaille", '<circle cx="12" cy="14" r="6" fill="none" stroke="currentColor" stroke-width="2"/><path d="M9 3h6l-1.5 5h-3L9 3z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'),
    ("crown", "Couronne", '<path d="M3 18l2-11 7 5 7-5 2 11H3z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'),
    ("ticket", "Cinéma", '<rect x="2" y="6" width="20" height="12" rx="2" fill="none" stroke="currentColor" stroke-width="2"/><path d="M9 6v12M15 6v12" stroke="currentColor" stroke-width="2" stroke-dasharray="2 2"/>'),
    ("pizza", "Restaurant", '<path d="M12 3L3 20l9-2 9 2L12 3z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/><circle cx="12" cy="13" r="1.5" fill="currentColor"/>'),
    ("flight", "Escapade", '<path d="M21 16v-2l-8-5V3.5a1.5 1.5 0 0 0-3 0V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5l8 2.5z" fill="currentColor"/>'),
    ("gamepad", "Loisirs", '<rect x="3" y="7" width="18" height="11" rx="4" fill="none" stroke="currentColor" stroke-width="2"/><path d="M8 12.5h3M9.5 11v3M15.5 12h.01M17.5 13.5h.01" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'),
    ("sparkles_gold", "Jackpot", '<path d="M12 2l2.5 6.8L21 12l-6.5 3.2L12 22l-2.5-6.8L3 12l6.5-3.2z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>'),
]

DEFAULT_AVATAR_ICONS = [
    ("memoji_1", "Memoji Chignon", '<circle cx="12" cy="13" r="7.2" fill="#f6c7a4"/><circle cx="12" cy="4.8" r="2.8" fill="#4b2e1e"/><path d="M5 11.5c0-4.2 3.2-6.5 7-6.5s7 2.3 7 6.5c-1.5-2.2-3.8-3.2-7-3.2s-5.5 1-7 3.2z" fill="#4b2e1e"/><circle cx="9.2" cy="13.2" r="1.05" fill="#1e293b"/><circle cx="14.8" cy="13.2" r="1.05" fill="#1e293b"/><ellipse cx="7.6" cy="15" rx="1.3" ry="0.8" fill="#fb7185" opacity="0.55"/><ellipse cx="16.4" cy="15" rx="1.3" ry="0.8" fill="#fb7185" opacity="0.55"/><path d="M9.4 16.3c1.3 1.4 3.9 1.4 5.2 0" fill="none" stroke="#7c2d12" stroke-width="1.6" stroke-linecap="round"/>'),
    ("memoji_2", "Memoji Lunettes", '<circle cx="12" cy="13" r="7.2" fill="#e0ac8b"/><path d="M5.2 11.2c.6-4.4 3.6-6.4 6.8-6.4 3.4 0 6.4 2.1 6.8 6.4-2.2-1.8-4.5-2.4-6.8-2.4s-4.6.6-6.8 2.4z" fill="#1f2937"/><rect x="6.5" y="11.4" width="4.5" height="3.2" rx="1.1" fill="#e0f2fe" fill-opacity="0.35" stroke="#0f172a" stroke-width="1.4"/><rect x="13" y="11.4" width="4.5" height="3.2" rx="1.1" fill="#e0f2fe" fill-opacity="0.35" stroke="#0f172a" stroke-width="1.4"/><path d="M11 12.8h2" stroke="#0f172a" stroke-width="1.4"/><path d="M9.6 16.7c1.4 1.1 3.4 1.1 4.8 0" fill="none" stroke="#5c2d1c" stroke-width="1.6" stroke-linecap="round"/>'),
    ("memoji_3", "Memoji Casquette", '<circle cx="12" cy="13.8" r="6.8" fill="#f3c69f"/><path d="M5.3 10.6C5.8 6.3 8.8 4.4 12 4.4s6.2 1.9 6.7 6.2H5.3z" fill="#2563eb"/><path d="M5 10.4h15.5c.8 0 1.2.8.6 1.3l-2.3 1.1H5z" fill="#1d4ed8"/><circle cx="9.3" cy="13.8" r="1" fill="#0f172a"/><circle cx="14.7" cy="13.8" r="1" fill="#0f172a"/><path d="M9.3 16.9c1.5 1.3 3.9 1.3 5.4 0" fill="none" stroke="#7c2d12" stroke-width="1.6" stroke-linecap="round"/>'),
    ("memoji_4", "Memoji Boucles", '<circle cx="5.6" cy="10.2" r="2.5" fill="#7c3f1d"/><circle cx="18.4" cy="10.2" r="2.5" fill="#7c3f1d"/><circle cx="8.2" cy="6.6" r="2.6" fill="#7c3f1d"/><circle cx="15.8" cy="6.6" r="2.6" fill="#7c3f1d"/><circle cx="12" cy="5.8" r="2.8" fill="#7c3f1d"/><circle cx="12" cy="13.4" r="6.8" fill="#fcd5b5"/><circle cx="9.4" cy="13.2" r="1" fill="#1e293b"/><circle cx="14.6" cy="13.2" r="1" fill="#1e293b"/><ellipse cx="7.9" cy="14.9" rx="1.2" ry="0.7" fill="#f43f5e" opacity="0.45"/><ellipse cx="16.1" cy="14.9" rx="1.2" ry="0.7" fill="#f43f5e" opacity="0.45"/><circle cx="12" cy="16.6" r="1.4" fill="#9f1239"/>'),
    ("memoji_5", "Memoji Couronne", '<circle cx="12" cy="13.8" r="6.8" fill="#d49b72"/><path d="M5.4 11.2c.6-2.8 2.8-4.2 6.6-4.2s6 1.4 6.6 4.2c-2-1.2-4.2-1.7-6.6-1.7s-4.6.5-6.6 1.7z" fill="#27272a"/><path d="M6.2 7.4L7.8 3.2l4.2 2.8 4.2-2.8 1.6 4.2z" fill="#facc15" stroke="#ca8a04" stroke-width="0.9" stroke-linejoin="round"/><circle cx="9.3" cy="13.6" r="1" fill="#0f172a"/><circle cx="14.7" cy="13.6" r="1" fill="#0f172a"/><path d="M9.6 16.9h4.8" fill="none" stroke="#451a03" stroke-width="1.7" stroke-linecap="round"/>'),
    ("memoji_6", "Memoji Frange", '<circle cx="12" cy="13.4" r="7" fill="#fde2c8"/><path d="M5 12.2C5.2 6.9 8.3 4.5 12 4.5s6.8 2.4 7 7.7l-2.4-2.5-2.2 2.7-2.4-2.8-2.4 2.8-2.2-2.7z" fill="#d97706"/><circle cx="9.3" cy="13.6" r="1" fill="#1e293b"/><circle cx="14.7" cy="13.6" r="1" fill="#1e293b"/><path d="M9.2 16.2c1.4 1.8 4.2 1.8 5.6 0" fill="none" stroke="#9a3412" stroke-width="1.6" stroke-linecap="round"/>'),
    ("memoji_7", "Memoji Nattes", '<circle cx="5.2" cy="14.5" r="2.1" fill="#92400e"/><circle cx="18.8" cy="14.5" r="2.1" fill="#92400e"/><path d="M5.4 11.8V15M18.6 11.8V15" stroke="#b45309" stroke-width="2.4" stroke-linecap="round"/><circle cx="12" cy="13.2" r="6.8" fill="#f7cfb2"/><path d="M5.4 11.5C6 6.8 8.9 5 12 5s6 1.8 6.6 6.5c-2-1.8-4.2-2.5-6.6-2.5s-4.6.7-6.6 2.5z" fill="#92400e"/><circle cx="9.3" cy="13.4" r="1" fill="#1e293b"/><circle cx="14.7" cy="13.4" r="1" fill="#1e293b"/><path d="M9.5 16.4c1.3 1.4 3.7 1.4 5 0" fill="none" stroke="#7c2d12" stroke-width="1.6" stroke-linecap="round"/>'),
    ("memoji_8", "Memoji Cool", '<circle cx="12" cy="13.5" r="7" fill="#c6865c"/><path d="M5.3 11.4c.7-4.3 3.5-6.2 6.7-6.2s6 1.9 6.7 6.2c-2-1.5-4.2-2-6.7-2s-4.7.5-6.7 2z" fill="#111827"/><rect x="6.6" y="11.8" width="4.4" height="2.8" rx="0.9" fill="#0f172a"/><rect x="13" y="11.8" width="4.4" height="2.8" rx="0.9" fill="#0f172a"/><path d="M11 13h2" stroke="#0f172a" stroke-width="1.6"/><path d="M9.3 16.6c1.6 1.5 4.2 1.5 5.8-.3" fill="none" stroke="#3f1d0b" stroke-width="1.7" stroke-linecap="round"/>'),
]

SLUG_RE = re.compile(r"^[a-z0-9_-]{2,40}$")
PERIOD_KEY_RE = {
    "week": re.compile(r"^\d{4}-W\d{2}$"),
    "month": re.compile(r"^\d{4}-\d{2}$"),
    "year": re.compile(r"^\d{4}$"),
}
FORBIDDEN_SVG_RE = re.compile(
    r"(<\s*script|<\s*iframe|<\s*object|<\s*embed|<\s*foreignObject|<\s*link|<\s*meta|on[a-z]+\s*=|javascript\s*:|data\s*:\s*text/html)",
    re.IGNORECASE,
)

_backup_lock = threading.Lock()
_github_lock = threading.Lock()
_scheduler_task: Optional[asyncio.Task] = None


def validate_and_normalize_svg(raw_svg: str) -> str:
    text = (raw_svg or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Format SVG obligatoire")
    if len(text) > 16_000:
        raise HTTPException(status_code=400, detail="SVG trop volumineux (max 16 Ko)")
    if FORBIDDEN_SVG_RE.search(text):
        raise HTTPException(status_code=400, detail="SVG rejeté : balises ou attributs dangereux détectés")
    if not re.match(r"^<\s*svg\b", text, re.IGNORECASE):
        raise HTTPException(status_code=400, detail="Le contenu doit être une balise <svg ...>...</svg> valide")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise HTTPException(status_code=400, detail=f"SVG XML invalide : {exc}") from exc
    if root.tag.split("}")[-1].lower() != "svg":
        raise HTTPException(status_code=400, detail="La racine doit être <svg>")
    if not (root.attrib.get("viewBox") or root.attrib.get("viewbox") or "").strip():
        raise HTTPException(status_code=400, detail="Attribut viewBox obligatoire sur <svg>")
    inner_parts: list[str] = []
    if root.text and root.text.strip():
        inner_parts.append(root.text.strip())
    for child in list(root):
        child_tag = child.tag.split("}")[-1].lower()
        if child_tag in ("script", "iframe", "object", "embed", "foreignobject", "link", "meta"):
            raise HTTPException(status_code=400, detail=f"Balise SVG interdite : <{child_tag}>")
        for attr in list(child.attrib.keys()):
            attr_low = attr.split("}")[-1].lower()
            if attr_low.startswith("on") or attr_low in ("href", "xlink:href"):
                val = (child.attrib[attr] or "").strip().lower()
                if attr_low.startswith("on") or val.startswith("javascript:") or val.startswith("data:text/html"):
                    raise HTTPException(status_code=400, detail=f"Attribut SVG interdit : {attr}")
        inner_parts.append(ET.tostring(child, encoding="unicode"))
    normalized = "".join(inner_parts).strip()
    if not normalized:
        raise HTTPException(status_code=400, detail="Le <svg> ne contient aucun tracé")
    return normalized


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


def get_setting_value(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    return str(row["value"]) if row and row["value"] is not None else default


def set_setting_value(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO app_settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def get_backup_config(conn: sqlite3.Connection) -> dict:
    cfg = {}
    for k, dv in DEFAULT_BACKUP_SETTINGS.items():
        cfg[k] = get_setting_value(conn, k, dv)
    cfg["enabled"] = cfg["backup_enabled"] == "1"
    try:
        cfg["keep_count"] = max(1, min(365, int(cfg["backup_keep_count"])))
    except ValueError:
        cfg["keep_count"] = 14
    return cfg


def get_github_config(conn: sqlite3.Connection, include_token: bool = False) -> dict:
    cfg = {}
    for k, dv in DEFAULT_GITHUB_SETTINGS.items():
        cfg[k] = get_setting_value(conn, k, dv)
    out = {
        "enabled": cfg["github_backup_enabled"] == "1",
        "auto_on_version": cfg["github_auto_on_version"] == "1",
        "repo_url": cfg["github_repo_url"],
        "branch": cfg["github_branch"] or "main",
        "target_folder": cfg["github_target_folder"] or "maisonscore",
        "local_repo_dir": cfg["github_local_repo_dir"] or str(DATA_DIR / "github_repo"),
        "has_token": bool(cfg["github_token"]),
        "last_version": cfg["github_last_version"],
        "last_sync": cfg["github_last_sync"],
        "last_status": cfg["github_last_status"],
        "current_version": APP_VERSION,
    }
    if include_token:
        out["token"] = cfg["github_token"]
    return out


def resolve_safe_backup_dir(raw_path: str) -> Path:
    cleaned = (raw_path or "").strip() or str(DATA_DIR / "backups")
    target = Path(cleaned).expanduser()
    if not target.is_absolute():
        target = (BASE_DIR / target).resolve()
    else:
        target = target.resolve()
    target.mkdir(parents=True, exist_ok=True)
    return target


def write_sqlite_snapshot(dest_file: Path) -> None:
    dest_file.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=str(dest_file.parent), suffix=".db.tmp", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    src = sqlite3.connect(str(DB_PATH), timeout=30.0)
    dst = sqlite3.connect(str(tmp_path))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    os.replace(tmp_path, dest_file)


def run_db_backup_and_purge(
    backup_dir_raw: Optional[str] = None,
    keep_count: Optional[int] = None,
    update_last_run: bool = True,
) -> dict:
    with _backup_lock:
        conn = get_conn()
        cfg = get_backup_config(conn)
        backup_dir = resolve_safe_backup_dir(backup_dir_raw or cfg["backup_path"])
        keep = max(1, min(365, int(keep_count if keep_count is not None else cfg["keep_count"])))

        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        backup_file = backup_dir / f"maisonscore_{stamp}.db"
        write_sqlite_snapshot(backup_file)

        backups = sorted(
            backup_dir.glob("maisonscore_*.db"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        deleted_files: list[str] = []
        for old_file in backups[keep:]:
            try:
                old_file.unlink()
                deleted_files.append(old_file.name)
            except OSError as exc:
                logger.warning("Impossible de supprimer l'ancienne sauvegarde %s: %s", old_file, exc)

        run_ts = datetime.now(timezone.utc).isoformat()
        if update_last_run:
            set_setting_value(conn, "backup_last_run", run_ts)
            conn.commit()
        conn.close()

        remaining = sorted(
            backup_dir.glob("maisonscore_*.db"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        return {
            "ok": True,
            "file": str(backup_file),
            "filename": backup_file.name,
            "size_bytes": backup_file.stat().st_size,
            "deleted": deleted_files,
            "kept_count": len(remaining),
            "ran_at": run_ts,
        }


def is_backup_due(cfg: dict, now: datetime) -> bool:
    if not cfg["enabled"]:
        return False
    freq = cfg["backup_frequency"]
    if freq == "manual":
        return False
    last_raw = (cfg.get("backup_last_run") or "").strip()
    if not last_raw:
        return True
    try:
        last_dt = datetime.fromisoformat(last_raw)
        if last_dt.tzinfo is None:
            last_dt = last_dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return True
    elapsed = now - last_dt
    intervals = {
        "hourly": timedelta(hours=1),
        "daily": timedelta(days=1),
        "weekly": timedelta(days=7),
        "monthly": timedelta(days=30),
    }
    return elapsed >= intervals.get(freq, timedelta(days=1))


def _build_authenticated_url(repo_url: str, token: str) -> str:
    url = (repo_url or "").strip()
    tok = (token or "").strip()
    if not tok or not url.startswith("https://"):
        return url
    without_scheme = url[len("https://"):]
    if "@" in without_scheme.split("/", 1)[0]:
        return url
    return f"https://x-access-token:{tok}@{without_scheme}"


def _run_git(args: list[str], cwd: Path, env: Optional[dict] = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-c", "safe.directory=*", *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def _should_ignore_project_entry(name: str, is_dir: bool) -> bool:
    ignored_names = {
        ".git",
        "__pycache__",
        ".venv",
        "venv",
        "node_modules",
        ".pytest_cache",
        ".DS_Store",
        ".env",
        "github_repo",
    }
    if name in ignored_names:
        return True
    if not is_dir and name.endswith((
        ".bak",
        ".pyc",
        ".pyo",
        ".db",
        ".db-journal",
        ".db-wal",
        ".db-shm",
        ".sqlite",
        ".sqlite3",
    )):
        return True
    return False


def _copy_project_tree(src_root: Path, dst_root: Path) -> int:
    copied_entries = 0
    for item in src_root.iterdir():
        is_dir = item.is_dir()
        if _should_ignore_project_entry(item.name, is_dir):
            continue
        target = dst_root / item.name
        if is_dir:
            def _ignore(_cur_dir: str, names: list[str]) -> set[str]:
                return {n for n in names if _should_ignore_project_entry(n, (Path(_cur_dir) / n).is_dir())}

            shutil.copytree(item, target, dirs_exist_ok=True, ignore=_ignore)
            copied_entries += 1
        else:
            shutil.copy2(item, target)
            copied_entries += 1
    return copied_entries


def run_github_source_backup(force: bool = False) -> dict:
    with _github_lock:
        conn = get_conn()
        gh = get_github_config(conn, include_token=True)
        conn.close()

        repo_url = (gh["repo_url"] or "").strip()
        branch = (gh["branch"] or "main").strip()
        target_folder = (gh["target_folder"] or "maisonscore").strip().strip("/")
        local_repo = Path(gh["local_repo_dir"]).expanduser().resolve()
        token_val = (gh["token"] or "").strip()

        def record_status(status_msg: str, synced_at: Optional[str] = None, version_val: Optional[str] = None) -> None:
            c = get_conn()
            set_setting_value(c, "github_last_status", status_msg[:500])
            if synced_at:
                set_setting_value(c, "github_last_sync", synced_at)
            if version_val is not None:
                set_setting_value(c, "github_last_version", version_val)
            c.commit()
            c.close()

        if not repo_url:
            msg = "URL du dépôt GitHub manquante"
            record_status(f"Erreur : {msg}")
            return {"ok": False, "detail": msg}

        if not force and gh["auto_on_version"] and gh["last_version"] == APP_VERSION:
            return {"ok": True, "skipped": True, "version": APP_VERSION, "detail": "Version déjà sauvegardée"}

        auth_url = _build_authenticated_url(repo_url, token_val)
        env = os.environ.copy()
        env["GIT_TERMINAL_PROMPT"] = "0"

        try:
            if not (local_repo / ".git").exists():
                local_repo.parent.mkdir(parents=True, exist_ok=True)
                if local_repo.exists():
                    shutil.rmtree(local_repo)
                clone_res = subprocess.run(
                    ["git", "-c", "safe.directory=*", "clone", "--branch", branch, auth_url, str(local_repo)],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=120,
                    check=False,
                )
                if clone_res.returncode != 0:
                    local_repo.mkdir(parents=True, exist_ok=True)
                    _run_git(["init", "-b", branch], local_repo, env)
                    _run_git(["remote", "add", "origin", auth_url], local_repo, env)
            else:
                _run_git(["remote", "set-url", "origin", auth_url], local_repo, env)
                fetch_res = _run_git(["fetch", "origin", branch], local_repo, env)
                if fetch_res.returncode == 0:
                    _run_git(["checkout", "-B", branch, f"origin/{branch}"], local_repo, env)
                else:
                    _run_git(["checkout", "-B", branch], local_repo, env)

            dest_dir = local_repo / target_folder if target_folder else local_repo
            if dest_dir.exists():
                for child in dest_dir.iterdir():
                    if child.name == ".git":
                        continue
                    if child.is_dir():
                        shutil.rmtree(child)
                    else:
                        child.unlink()
            dest_dir.mkdir(parents=True, exist_ok=True)

            source_root = HOST_PROJECT_DIR if HOST_PROJECT_DIR.exists() else BASE_DIR
            copied_entries = _copy_project_tree(source_root, dest_dir)

            snapshot_path = dest_dir / "db_snapshot" / "maisonscore_snapshot.db"
            write_sqlite_snapshot(snapshot_path)

            manifest = {
                "app": "MaisonScore",
                "version": APP_VERSION,
                "source_root": str(source_root),
                "target_folder": target_folder,
                "db_snapshot": "db_snapshot/maisonscore_snapshot.db",
                "exported_at": datetime.now(timezone.utc).isoformat(),
            }
            (dest_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

            _run_git(["config", "user.name", "MaisonScore Backup"], local_repo, env)
            _run_git(["config", "user.email", "backup@maisonscore.local"], local_repo, env)
            _run_git(["add", "-A"], local_repo, env)

            status_res = _run_git(["status", "--porcelain"], local_repo, env)
            now_ts = datetime.now(timezone.utc).isoformat()
            if not status_res.stdout.strip():
                record_status(f"OK (aucun changement) — v{APP_VERSION}", synced_at=now_ts, version_val=APP_VERSION)
                return {"ok": True, "no_changes": True, "version": APP_VERSION, "synced_at": now_ts}

            commit_msg = f"chore(backup): MaisonScore v{APP_VERSION} + snapshot DB"
            commit_res = _run_git(["commit", "-m", commit_msg], local_repo, env)
            if commit_res.returncode != 0:
                err = (commit_res.stderr or commit_res.stdout or "commit échoué").strip()
                record_status(f"Erreur commit : {err}")
                return {"ok": False, "detail": err}

            push_res = _run_git(["push", "-u", "origin", branch], local_repo, env)
            if push_res.returncode != 0:
                err = (push_res.stderr or push_res.stdout or "push échoué").strip()
                record_status(f"Erreur push : {err}")
                return {"ok": False, "detail": err}

            record_status(
                f"OK — v{APP_VERSION} ({source_root}) + snapshot DB poussés vers {branch}/{target_folder}",
                synced_at=now_ts,
                version_val=APP_VERSION,
            )
            return {
                "ok": True,
                "version": APP_VERSION,
                "source_root": str(source_root),
                "branch": branch,
                "target_folder": target_folder,
                "copied_entries": copied_entries,
                "db_snapshot": "db_snapshot/maisonscore_snapshot.db",
                "synced_at": now_ts,
            }
        except Exception as exc:
            msg = str(exc)
            record_status(f"Erreur : {msg}")
            return {"ok": False, "detail": msg}


async def _scheduler_loop() -> None:
    while True:
        try:
            await asyncio.sleep(60)
            conn = get_conn()
            cfg = get_backup_config(conn)
            conn.close()
            if is_backup_due(cfg, datetime.now(timezone.utc)):
                await asyncio.to_thread(run_db_backup_and_purge)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.exception("Erreur boucle sauvegarde auto: %s", exc)


def ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def drop_legacy_season_column(conn: sqlite3.Connection) -> None:
    cols = [row["name"] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()]
    if "season" not in cols:
        return
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.execute(
            """
            CREATE TABLE tasks_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                zone TEXT NOT NULL,
                frequency TEXT NOT NULL DEFAULT 'Hebdo',
                start_mmdd TEXT NOT NULL DEFAULT '01-01',
                end_mmdd TEXT NOT NULL DEFAULT '12-31',
                points INTEGER NOT NULL DEFAULT 10,
                child_bonus INTEGER NOT NULL DEFAULT 0,
                icon TEXT NOT NULL DEFAULT 'broom',
                is_constrained INTEGER NOT NULL DEFAULT 0,
                next_due TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        conn.execute(
            """
            INSERT INTO tasks_new(
                id, title, zone, frequency, start_mmdd, end_mmdd,
                points, child_bonus, icon, next_due, active
            )
            SELECT
                id, title, zone,
                COALESCE(NULLIF(frequency, ''), 'Hebdo'),
                COALESCE(NULLIF(start_mmdd, ''), '01-01'),
                COALESCE(NULLIF(end_mmdd, ''), '12-31'),
                COALESCE(points, 10),
                COALESCE(child_bonus, 0),
                COALESCE(NULLIF(icon, ''), 'broom'),
                next_due,
                COALESCE(active, 1)
            FROM tasks
            """
        )
        conn.execute("DROP TABLE tasks")
        conn.execute("ALTER TABLE tasks_new RENAME TO tasks")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def sanitize_icon(conn: sqlite3.Connection, value: Optional[str], kind: str) -> str:
    default = "memoji_1" if kind == "avatar" else ("trophy" if kind == "challenge" else "broom")
    if not value:
        return default
    cleaned = value.strip()
    row = conn.execute("SELECT 1 FROM icon_library WHERE kind = ? AND slug = ?", (kind, cleaned)).fetchone()
    return cleaned if row else default


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, digest = stored.split("$", 1)
    except ValueError:
        return False
    computed = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return hmac.compare_digest(computed, digest)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_child_bonus_potential_percent(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT value FROM app_settings WHERE key = 'child_bonus_potential_percent'").fetchone()
    if not row:
        return DEFAULT_CHILD_BONUS_POTENTIAL_PERCENT
    try:
        val = int(row["value"])
    except (ValueError, TypeError):
        return DEFAULT_CHILD_BONUS_POTENTIAL_PERCENT
    return max(0, min(100, val))


def period_start(period: str) -> str:
    today = date.today()
    if period == "week":
        start = today - timedelta(days=today.weekday())
    elif period == "month":
        start = today.replace(day=1)
    elif period == "year":
        start = today.replace(month=1, day=1)
    else:
        raise HTTPException(status_code=400, detail="Période invalide (week, month, year)")
    return start.isoformat()


def format_period_key(period: str, ref_date: date) -> str:
    if period == "week":
        iso_y, iso_w, _ = ref_date.isocalendar()
        return f"{iso_y}-W{iso_w:02d}"
    if period == "month":
        return ref_date.strftime("%Y-%m")
    if period == "year":
        return ref_date.strftime("%Y")
    raise HTTPException(status_code=400, detail="Période invalide")


def validate_period_key(period: str, period_key: str) -> str:
    cleaned = (period_key or "").strip()
    if period == "week":
        m = re.match(r"^(\d{4})-W(\d{1,2})$", cleaned, re.IGNORECASE)
        if m:
            cleaned = f"{m.group(1)}-W{int(m.group(2)):02d}"
    pattern = PERIOD_KEY_RE.get(period)
    if not pattern or not pattern.match(cleaned):
        raise HTTPException(status_code=400, detail=f"Clé de période invalide pour {period}")
    return cleaned


def slot_alternation_index(period: str, period_key: str) -> int:
    if period == "week":
        y_s, w_s = period_key.split("-W")
        return int(y_s) * 53 + int(w_s)
    if period == "month":
        y_s, m_s = period_key.split("-")
        return int(y_s) * 12 + (int(m_s) - 1)
    return int(period_key)


def pick_default_alternating_reward(rewards: list[dict], period: str, period_key: str) -> Optional[dict]:
    if not rewards:
        return None
    return rewards[slot_alternation_index(period, period_key) % len(rewards)]


def shift_ym(year: int, month: int, delta_months: int) -> tuple[int, int]:
    total = (year * 12 + (month - 1)) + delta_months
    return divmod(total, 12)[0], divmod(total, 12)[1] + 1


def month_end_date(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def build_period_slots(period: str, years_ahead: int = 2, ref_date: Optional[date] = None) -> list[dict]:
    today = ref_date or date.today()
    current_key = format_period_key(period, today)
    slots: list[dict] = []
    if period == "week":
        start_monday = today - timedelta(days=today.weekday())
        end_limit = date(today.year + years_ahead, today.month, min(today.day, calendar.monthrange(today.year + years_ahead, today.month)[1]))
        seen = set()
        cur = start_monday
        while cur <= end_limit:
            iso_y, iso_w, _ = cur.isocalendar()
            key = f"{iso_y}-W{iso_w:02d}"
            if key not in seen:
                seen.add(key)
                week_end = cur + timedelta(days=6)
                slots.append({"period_key": key, "label": f"S{iso_w:02d}", "range_label": f"{cur.strftime('%d/%m')} → {week_end.strftime('%d/%m/%Y')}", "is_current": key == current_key})
            cur += timedelta(days=7)
    elif period == "month":
        for offset in range(0, years_ahead * 12 + 1):
            y, m = shift_ym(today.year, today.month, offset)
            key = f"{y:04d}-{m:02d}"
            dt = date(y, m, 1)
            slots.append({"period_key": key, "label": dt.strftime("%b %y").capitalize(), "range_label": f"01/{m:02d}/{y} → {calendar.monthrange(y, m)[1]:02d}/{m:02d}/{y}", "is_current": key == current_key})
    elif period == "year":
        for offset in range(0, years_ahead + 1):
            y = today.year + offset
            key = f"{y:04d}"
            slots.append({"period_key": key, "label": f"{y}", "range_label": f"01/01/{y} → 31/12/{y}", "is_current": key == current_key})
    else:
        raise HTTPException(status_code=400, detail="Période invalide")
    return slots


def get_scheduled_rewards(conn: sqlite3.Connection, period: str, period_key: str) -> tuple[list[dict], bool]:
    rows = conn.execute(
        """
        SELECT rt.id, rt.period, rt.target_percent, rt.label, COALESCE(rt.icon, 'trophy') AS icon, COALESCE(rt.is_catalog, 1) AS is_catalog
        FROM challenge_schedules cs
        JOIN reward_thresholds rt ON rt.id = cs.reward_id
        WHERE cs.period = ? AND cs.period_key = ? AND rt.period = ?
        ORDER BY rt.target_percent ASC, rt.id ASC
        """,
        (period, period_key, period),
    ).fetchall()
    if rows:
        return [{**dict(r), "source": "explicit"} for r in rows], True
    pool = [dict(r) for r in conn.execute("SELECT * FROM reward_thresholds WHERE period = ? AND COALESCE(is_catalog, 1) = 1 ORDER BY id ASC", (period,)).fetchall()]
    default_reward = pick_default_alternating_reward(pool, period, period_key)
    return ([{**default_reward, "source": "default"}], False) if default_reward else ([], False)


def is_in_validity_period(start_mmdd: str, end_mmdd: str, target: Optional[date] = None) -> bool:
    cur = (target or date.today()).strftime("%m-%d")
    return (start_mmdd <= cur <= end_mmdd) if start_mmdd <= end_mmdd else (cur >= start_mmdd or cur <= end_mmdd)


def _is_daily_or_punctual(frequency: str, days_interval: Optional[int]) -> bool:
    freq_low = (frequency or "").strip().lower()
    if days_interval is None or "ponct" in freq_low or "unique" in freq_low:
        return True
    if days_interval <= 1 or "quotid" in freq_low:
        return True
    return False


def _window_bounds_for_interval(interval: int) -> tuple[int, int, int]:
    if interval <= 7:
        return max(2, interval - 2), interval + 2, 2
    if interval <= 14:
        return max(7, interval - 3), interval + 3, 3
    if interval <= 31:
        tol = max(3, round(interval * 0.15))
        return interval - tol, interval + tol, 5
    tol = max(5, min(21, round(interval * 0.12)))
    return interval - tol, interval + tol, 7


def _clamp_to_season_window(candidate: date, start_mmdd: str, end_mmdd: str, fallback: date) -> tuple[date, bool]:
    if is_in_validity_period(start_mmdd, end_mmdd, candidate):
        return candidate, False
    best_d: Optional[date] = None
    best_dist = 10**9
    for delta in range(-120, 121):
        d = candidate + timedelta(days=delta)
        if is_in_validity_period(start_mmdd, end_mmdd, d):
            dist = abs(delta)
            if dist < best_dist:
                best_dist = dist
                best_d = d
    if best_d is not None:
        return best_d, True
    return fallback, True


def _load_daily_base_loads(
    conn: sqlite3.Connection,
    start_date: date,
    end_date: date,
    exclude_task_id: Optional[int] = None,
    override_dues: Optional[dict[int, date]] = None,
) -> dict[date, int]:
    loads: dict[date, int] = {}
    cur = start_date
    while cur <= end_date:
        loads[cur] = 0
        cur += timedelta(days=1)

    rows = conn.execute(
        "SELECT id, points, next_due, active FROM tasks WHERE active = 1"
    ).fetchall()
    for r in rows:
        tid = int(r["id"])
        if exclude_task_id is not None and tid == int(exclude_task_id):
            continue
        if override_dues is not None and tid in override_dues:
            due = override_dues[tid]
        else:
            try:
                due = date.fromisoformat(str(r["next_due"])[:10])
            except ValueError:
                continue
        if start_date <= due <= end_date:
            loads[due] = loads.get(due, 0) + int(r["points"] or 0)
    return loads


def _high_score_cutoff(scores: list[int]) -> Optional[tuple[float, int]]:
    if len(scores) < 2:
        return None
    ordered = sorted(scores)
    median = (ordered[(len(ordered) - 1) // 2] + ordered[len(ordered) // 2]) / 2
    upper_quartile = ordered[(3 * len(ordered) + 3) // 4 - 1]
    return median, upper_quartile


def _structural_date_candidates(task: dict, today: date) -> list[date]:
    interval = int(task["days_interval"])
    first_available = next(
        (today + timedelta(days=offset) for offset in range(366)
         if is_in_validity_period(
             task["start_mmdd"] or "01-01",
             task["end_mmdd"] or "12-31",
             today + timedelta(days=offset),
         )),
        None,
    )
    if first_available is None:
        raise HTTPException(status_code=400, detail="Aucune échéance possible dans la période d'activité")
    candidates = [
        first_available + timedelta(days=offset)
        for offset in range(interval)
        if is_in_validity_period(
            task["start_mmdd"] or "01-01",
            task["end_mmdd"] or "12-31",
            first_available + timedelta(days=offset),
        )
    ]
    if not candidates:
        raise HTTPException(status_code=400, detail="Aucune échéance possible dans la période d'activité")
    return candidates


def _structural_occurrences(task: dict, first_due: date, today: date, horizon_end: date) -> list[date]:
    interval = int(task["days_interval"])
    due = max(today, first_due)
    occurrences = []
    while due <= horizon_end:
        if is_in_validity_period(
            task["start_mmdd"] or "01-01",
            task["end_mmdd"] or "12-31",
            due,
        ):
            occurrences.append(due)
        if interval <= 0:
            break
        due += timedelta(days=interval)
    return occurrences


def _projected_due_dates_for_period(
    next_due: str,
    interval: Optional[int],
    start_mmdd: str,
    end_mmdd: str,
    period_start: date,
    period_end: date,
    today: date,
    history_start_date: date,
    last_validated_at: Optional[str] = None,
) -> list[dict[str, str]]:
    calculation_start = max(period_start, history_start_date)
    if calculation_start > period_end:
        return []
    try:
        due_date = date.fromisoformat(str(next_due)[:10])
    except ValueError:
        return []

    is_current_period = period_start <= today <= period_end
    if interval is None or interval <= 0:
        if calculation_start <= due_date <= period_end and is_in_validity_period(start_mmdd, end_mmdd, due_date):
            return [{"date": due_date.isoformat(), "source": "projected"}]
        if is_current_period and history_start_date <= due_date < period_start and is_in_validity_period(start_mmdd, end_mmdd, due_date):
            return [{"date": due_date.isoformat(), "source": "overdue"}]
        return []
    if is_current_period and history_start_date <= due_date < period_start:
        if is_in_validity_period(start_mmdd, end_mmdd, due_date):
            try:
                last_validated_date = date.fromisoformat(str(last_validated_at)[:10]) if last_validated_at else None
            except ValueError:
                last_validated_date = None
            if last_validated_date and last_validated_date >= due_date:
                return []
            return [{"date": due_date.isoformat(), "source": "overdue"}]
        return []
    if due_date < calculation_start:
        intervals_to_skip = (calculation_start - due_date).days
        due_date += timedelta(days=interval * ((intervals_to_skip + interval - 1) // interval))
    else:
        intervals_to_rewind = (due_date - calculation_start).days // interval
        due_date -= timedelta(days=interval * intervals_to_rewind)
    if due_date > period_end:
        return []

    due_dates = []
    while due_date <= period_end:
        if is_in_validity_period(start_mmdd, end_mmdd, due_date):
            due_dates.append({"date": due_date.isoformat(), "source": "projected"})
        due_date += timedelta(days=interval)
    return due_dates


def _recurrence_dates_in_range(
    next_due: date,
    interval: Optional[int],
    start_mmdd: str,
    end_mmdd: str,
    period_start: date,
    period_end: date,
) -> list[date]:
    if interval is None or interval <= 0:
        return [next_due] if period_start <= next_due <= period_end and is_in_validity_period(start_mmdd, end_mmdd, next_due) else []
    due_date = next_due
    if due_date < period_start:
        intervals_to_skip = (period_start - due_date).days
        due_date += timedelta(days=interval * ((intervals_to_skip + interval - 1) // interval))
    elif due_date > period_end:
        intervals_to_rewind = (due_date - period_end).days
        due_date -= timedelta(days=interval * ((intervals_to_rewind + interval - 1) // interval))
    dates = []
    while due_date < period_start:
        due_date += timedelta(days=interval)
    while due_date <= period_end:
        if is_in_validity_period(start_mmdd, end_mmdd, due_date):
            dates.append(due_date)
        due_date += timedelta(days=interval)
    return dates


def _add_structural_occurrences(
    task: dict,
    occurrences: list[date],
    point_loads: dict[date, int],
    task_counts: dict[date, int],
    structural_counts: Optional[dict[date, int]] = None,
) -> None:
    points = int(task["points"] or 0)
    for due in occurrences:
        point_loads[due] = point_loads.get(due, 0) + points
        task_counts[due] = task_counts.get(due, 0) + 1
        if structural_counts is not None:
            structural_counts[due] = structural_counts.get(due, 0) + 1


def _structural_month_week_bucket(day: date) -> tuple[int, int, int]:
    days_in_month = calendar.monthrange(day.year, day.month)[1]
    week_slot = min(3, ((day.day - 1) * 4) // days_in_month)
    return day.year, day.month, week_slot


def _structural_load_delta(
    loads: dict[StructuralBucket, int],
    occurrences: list[date],
    points: int,
    bucket_for: Callable[[date], StructuralBucket],
) -> int:
    additions: dict[StructuralBucket, int] = {}
    for due in occurrences:
        bucket = bucket_for(due)
        additions[bucket] = additions.get(bucket, 0) + points
    return sum(
        (loads.get(bucket, 0) + added) ** 2 - loads.get(bucket, 0) ** 2
        for bucket, added in additions.items()
    )


def _structural_calendar_metrics(
    point_loads: dict[date, int],
    task_counts: dict[date, int],
    structural_counts: dict[date, int],
    available_days: set[date],
) -> dict:
    calendar_days = available_days | set(point_loads) | set(task_counts)
    available_weeks = {day - timedelta(days=day.weekday()) for day in available_days}
    occupied_weeks = {
        day - timedelta(days=day.weekday())
        for day in available_days
        if structural_counts.get(day, 0) > 0
    }
    sundays = [day for day in calendar_days if day.weekday() == 6]
    sunday_excess = [
        max(0, point_loads.get(day, 0) - 60) for day in sundays
    ]
    return {
        "empty_days": sum(structural_counts.get(day, 0) == 0 for day in available_days),
        "empty_weeks": len(available_weeks - occupied_weeks),
        "peak_points": max((point_loads.get(day, 0) for day in calendar_days), default=0),
        "max_sunday_points": max((point_loads.get(day, 0) for day in sundays), default=0),
        "sunday_overflow_points": sum(sunday_excess),
        "sunday_overflow_penalty": sum(excess ** 2 for excess in sunday_excess),
        "total_points": sum(point_loads.get(day, 0) for day in calendar_days),
        "total_occurrences": sum(structural_counts.get(day, 0) for day in available_days),
        "all_task_empty_days": sum(task_counts.get(day, 0) == 0 for day in calendar_days),
    }


def _optimize_structural_schedule(
    fixed_rows: list[dict],
    movable_rows: list[dict],
    frequency_map: dict[str, Optional[int]],
    today: date,
    horizon_end: date,
    score_cutoff: Optional[tuple[float, int]] = None,
    count_fixed_structural: bool = False,
    protected_windows: Optional[list[dict]] = None,
) -> tuple[dict[int, date], dict, dict]:
    point_loads: dict[date, int] = {}
    task_counts: dict[date, int] = {}
    structural_counts: dict[date, int] = {}
    fixed_structural_counts: dict[date, int] = {}
    month_point_loads: dict[tuple[int, int], int] = {}
    month_week_point_loads: dict[tuple[int, int, int], int] = {}
    weekday_point_loads: dict[int, int] = {}
    available_days: set[date] = set()

    def task_with_interval(row: dict) -> dict:
        task = dict(row)
        task["days_interval"] = int(
            task.get("days_interval") or frequency_map.get(task["frequency"]) or 0
        )
        task["start_mmdd"] = task.get("start_mmdd") or "01-01"
        task["end_mmdd"] = task.get("end_mmdd") or "12-31"
        return task

    def protected_occurrence_counts(task: dict, due: date) -> list[int]:
        counts = []
        for window in protected_windows or []:
            if window["kind"] == "score":
                counts.append(len(_projected_due_dates_for_period(
                    due.isoformat(),
                    task["days_interval"],
                    task["start_mmdd"],
                    task["end_mmdd"],
                    window["start"],
                    window["end"],
                    window["today"],
                    window["history_start"],
                )))
            elif window["kind"] == "planning":
                planning_due = planning_due_for_task(
                    due.isoformat(),
                    task["frequency"],
                    task["days_interval"],
                    window["today"],
                    task.get("last_validated_at"),
                    window["history_start"],
                )
                is_within_filter = planning_due is not None and planning_due <= window["end"]
                counts.extend((
                    int(is_within_filter),
                    int(is_within_filter and is_in_validity_period(
                        task["start_mmdd"], task["end_mmdd"], planning_due
                    )),
                ))
                counts.append(len(_recurrence_dates_in_range(
                    due,
                    task["days_interval"],
                    task["start_mmdd"],
                    task["end_mmdd"],
                    window["start"],
                    window["end"],
                )))
            else:
                counts.append(len(_recurrence_dates_in_range(
                    due,
                    task["days_interval"],
                    task["start_mmdd"],
                    task["end_mmdd"],
                    window["start"],
                    window["end"],
                )))
        return counts

    fixed_tasks = [task_with_interval(row) for row in fixed_rows]
    movable_tasks = [task_with_interval(row) for row in movable_rows]
    for task in fixed_tasks:
        try:
            due = date.fromisoformat(str(task["next_due"])[:10])
        except (ValueError, TypeError):
            due = today
        occurrences = _structural_occurrences(task, due, today, horizon_end)
        structural_counts_for_task = (
            fixed_structural_counts
            if count_fixed_structural and task["days_interval"] >= 28
            else None
        )
        _add_structural_occurrences(
            task,
            occurrences,
            point_loads,
            task_counts,
            structural_counts_for_task,
        )

    for due, points in point_loads.items():
        month_key = (due.year, due.month)
        month_week_key = _structural_month_week_bucket(due)
        weekday = due.weekday()
        month_point_loads[month_key] = month_point_loads.get(month_key, 0) + points
        month_week_point_loads[month_week_key] = (
            month_week_point_loads.get(month_week_key, 0) + points
        )
        weekday_point_loads[weekday] = weekday_point_loads.get(weekday, 0) + points

    structural_counts = dict(fixed_structural_counts)
    structural_week_counts: dict[date, int] = {}
    for due, count in structural_counts.items():
        week_start = due - timedelta(days=due.weekday())
        structural_week_counts[week_start] = structural_week_counts.get(week_start, 0) + count

    domains: dict[int, list[date]] = {}
    projected: dict[tuple[int, date], list[date]] = {}
    original_occurrences: dict[int, list[date]] = {}
    for task in movable_tasks:
        task_id = int(task["id"])
        try:
            original_due = date.fromisoformat(str(task["next_due"])[:10])
        except (ValueError, TypeError):
            original_due = today
        original_occurrences[task_id] = _structural_occurrences(
            task, original_due, today, horizon_end
        )
        available_days.update(original_occurrences[task_id])
        candidates = _structural_date_candidates(task, today)
        representatives: dict[tuple[date, ...], date] = {}
        candidate_occurrences: dict[date, list[date]] = {}
        protected_counts = protected_occurrence_counts(task, original_due)
        for candidate in candidates:
            occurrences = _structural_occurrences(task, candidate, today, horizon_end)
            candidate_occurrences[candidate] = occurrences
            if protected_occurrence_counts(task, candidate) != protected_counts:
                continue
            available_days.update(occurrences)
            projection_key = tuple(occurrences)
            previous = representatives.get(projection_key)
            if previous is None or (
                candidate == original_due and previous != original_due
            ):
                representatives[projection_key] = candidate
        if not representatives:
            representatives[tuple(original_occurrences[task_id])] = original_due
            candidate_occurrences[original_due] = original_occurrences[task_id]
        domains[task_id] = list(representatives.values())
        for candidate in domains[task_id]:
            projected[(task_id, candidate)] = candidate_occurrences[candidate]

    if score_cutoff is None:
        score_cutoff = _high_score_cutoff(
            [int(task["points"] or 0) for task in movable_tasks]
            + [
                int(task["points"] or 0)
                for task in fixed_tasks
                if task["days_interval"] >= 28
            ]
        )

    before_point_loads = dict(point_loads)
    before_task_counts = dict(task_counts)
    before_structural_counts = dict(fixed_structural_counts)
    for task in movable_tasks:
        task_id = int(task["id"])
        occurrences = original_occurrences[task_id]
        _add_structural_occurrences(
            task,
            occurrences,
            before_point_loads,
            before_task_counts,
            before_structural_counts,
        )
    before_metrics = _structural_calendar_metrics(
        before_point_loads,
        before_task_counts,
        before_structural_counts,
        available_days,
    )

    movable_tasks.sort(
        key=lambda task: (
            -int(task["days_interval"]),
            -int(task["points"] or 0),
            int(task["id"]),
        )
    )
    assigned: dict[int, date] = {}
    assigned_occurrences: dict[int, list[date]] = {}

    # Calendar coverage outranks the best-effort Sunday limit.
    def candidate_key(
        task: dict,
        candidate: date,
        objective_snapshot: tuple[int, int, int, int, int],
    ) -> tuple:
        occurrences = projected[(int(task["id"]), candidate)]
        empty_weeks, empty_days, sunday_penalty, total_occurrences, squared_load = objective_snapshot
        occurrence_days = set(occurrences)
        occurrence_weeks = {
            due - timedelta(days=due.weekday()) for due in occurrences
        }
        week_gains = sum(structural_week_counts.get(week, 0) == 0 for week in occurrence_weeks)
        day_gains = sum(structural_counts.get(due, 0) == 0 for due in occurrence_days)
        points = int(task["points"] or 0)
        sunday_penalty_delta = sum(
            max(0, point_loads.get(due, 0) + points - 60) ** 2
            - max(0, point_loads.get(due, 0) - 60) ** 2
            for due in occurrence_days
            if due.weekday() == 6
        )
        squared_load_delta = sum(
            (point_loads.get(due, 0) + points) ** 2 - point_loads.get(due, 0) ** 2
            for due in occurrence_days
        )
        month_load_delta = _structural_load_delta(
            month_point_loads,
            occurrences,
            points,
            lambda due: (due.year, due.month),
        )
        month_week_load_delta = _structural_load_delta(
            month_week_point_loads,
            occurrences,
            points,
            _structural_month_week_bucket,
        )
        weekday_load_delta = _structural_load_delta(
            weekday_point_loads,
            occurrences,
            points,
            lambda due: due.weekday(),
        )
        prefer_saturday = bool(
            score_cutoff is not None
            and points > score_cutoff[0]
            and points >= score_cutoff[1]
        )
        saturday_points = (
            sum(points for due in occurrence_days if due.weekday() == 5)
            if prefer_saturday else 0
        )
        try:
            old_due = date.fromisoformat(str(task["next_due"])[:10])
        except (ValueError, TypeError):
            old_due = None
        return (
            empty_weeks - week_gains,
            empty_days - day_gains,
            sunday_penalty + sunday_penalty_delta,
            month_load_delta,
            month_week_load_delta,
            weekday_load_delta,
            squared_load + squared_load_delta,
            -(total_occurrences + len(occurrences)),
            -saturday_points,
            0 if candidate == old_due else 1,
            candidate,
        )

    def current_objective() -> tuple[int, int, int, int, int]:
        metrics = _structural_calendar_metrics(
            point_loads, task_counts, structural_counts, available_days
        )
        calendar_days = available_days | set(point_loads) | set(task_counts)
        return (
            metrics["empty_weeks"],
            metrics["empty_days"],
            metrics["sunday_overflow_penalty"],
            metrics["total_occurrences"],
            sum(point_loads.get(day, 0) ** 2 for day in calendar_days),
        )

    def apply_task(task: dict, occurrences: list[date], multiplier: int) -> None:
        points = int(task["points"] or 0) * multiplier
        for due in occurrences:
            point_loads[due] = point_loads.get(due, 0) + points
            task_counts[due] = task_counts.get(due, 0) + multiplier
            structural_counts[due] = structural_counts.get(due, 0) + multiplier
            week_start = due - timedelta(days=due.weekday())
            structural_week_counts[week_start] = (
                structural_week_counts.get(week_start, 0) + multiplier
            )
            if point_loads[due] == 0:
                point_loads.pop(due)
            if task_counts[due] == 0:
                task_counts.pop(due)
            if structural_counts[due] == 0:
                structural_counts.pop(due)
            if structural_week_counts[week_start] == 0:
                structural_week_counts.pop(week_start)
            month_key = (due.year, due.month)
            month_week_key = _structural_month_week_bucket(due)
            weekday = due.weekday()
            month_point_loads[month_key] = month_point_loads.get(month_key, 0) + points
            month_week_point_loads[month_week_key] = (
                month_week_point_loads.get(month_week_key, 0) + points
            )
            weekday_point_loads[weekday] = weekday_point_loads.get(weekday, 0) + points
            if month_point_loads[month_key] == 0:
                month_point_loads.pop(month_key)
            if month_week_point_loads[month_week_key] == 0:
                month_week_point_loads.pop(month_week_key)
            if weekday_point_loads[weekday] == 0:
                weekday_point_loads.pop(weekday)

    for task in movable_tasks:
        task_id = int(task["id"])
        objective = current_objective()
        selected = min(
            domains[task_id],
            key=lambda due: candidate_key(task, due, objective),
        )
        occurrences = projected[(task_id, selected)]
        assigned[task_id] = selected
        assigned_occurrences[task_id] = occurrences
        apply_task(task, occurrences, 1)

    # A bounded coordinate-descent pass improves the greedy assignment without unbounded preview time.
    for _ in range(4):
        improved = False
        for task in movable_tasks:
            task_id = int(task["id"])
            old_due = assigned[task_id]
            old_occurrences = assigned_occurrences[task_id]
            apply_task(task, old_occurrences, -1)
            objective = current_objective()
            selected = min(
                domains[task_id],
                key=lambda due: candidate_key(task, due, objective),
            )
            selected_occurrences = projected[(task_id, selected)]
            if selected != old_due:
                improved = True
            assigned[task_id] = selected
            assigned_occurrences[task_id] = selected_occurrences
            apply_task(task, selected_occurrences, 1)
        if not improved:
            break

    after_metrics = _structural_calendar_metrics(
        point_loads, task_counts, structural_counts, available_days
    )
    return assigned, before_metrics, after_metrics


def compute_structurally_balanced_due(
    conn: sqlite3.Connection,
    frequency: str,
    days_interval: int,
    points: int,
    start_mmdd: str,
    end_mmdd: str,
    ref_date: Optional[date] = None,
) -> date:
    today = ref_date or date.today()
    frequency_map = get_frequency_map(conn)
    fixed_rows = [
        dict(row)
        for row in conn.execute(
        "SELECT id, frequency, points, next_due, start_mmdd, end_mmdd FROM tasks WHERE active = 1"
        ).fetchall()
    ]
    new_task = {
        "id": -1,
        "frequency": frequency,
        "days_interval": days_interval,
        "points": points,
        "start_mmdd": start_mmdd,
        "end_mmdd": end_mmdd,
        "next_due": today.isoformat(),
    }
    frequency_map[frequency] = days_interval
    assigned, _, _ = _optimize_structural_schedule(
        fixed_rows=fixed_rows,
        movable_rows=[new_task],
        frequency_map=frequency_map,
        today=today,
        horizon_end=today + timedelta(days=365),
        count_fixed_structural=True,
    )
    return assigned[-1]


def compute_initial_balanced_due(
    conn: sqlite3.Connection,
    frequency: str,
    days_interval: Optional[int],
    points: int,
    start_mmdd: str,
    end_mmdd: str,
    ref_date: Optional[date] = None,
) -> date:
    today = ref_date or date.today()
    if not days_interval or days_interval <= 1:
        return today
    if days_interval >= 28:
        return compute_structurally_balanced_due(
            conn=conn,
            frequency=frequency,
            days_interval=days_interval,
            points=points,
            start_mmdd=start_mmdd,
            end_mmdd=end_mmdd,
            ref_date=today,
        )

    first_available = next(
        (today + timedelta(days=offset) for offset in range(366)
         if is_in_validity_period(start_mmdd, end_mmdd, today + timedelta(days=offset))),
        None,
    )
    if first_available is None:
        raise HTTPException(status_code=400, detail="Aucune échéance possible dans la période d'activité")

    last_candidate = first_available + timedelta(days=days_interval - 1)
    candidates = [
        first_available + timedelta(days=offset)
        for offset in range(days_interval)
        if is_in_validity_period(start_mmdd, end_mmdd, first_available + timedelta(days=offset))
    ]
    if not candidates:
        raise HTTPException(status_code=400, detail="Aucune échéance possible dans la période d'activité")

    load_start = first_available - timedelta(days=first_available.weekday())
    load_end = last_candidate + timedelta(days=6 - last_candidate.weekday())
    loads = {load_start + timedelta(days=offset): 0 for offset in range((load_end - load_start).days + 1)}
    frequency_map = get_frequency_map(conn)
    rows = conn.execute(
        "SELECT frequency, points, next_due, start_mmdd, end_mmdd FROM tasks WHERE active = 1"
    ).fetchall()
    for row in rows:
        task_frequency = row["frequency"] or ""
        interval = frequency_map.get(task_frequency)
        task_points = int(row["points"] or 0)
        if interval == 1 or "quotid" in task_frequency.strip().lower():
            current = max(today, load_start)
            while current <= load_end:
                if is_in_validity_period(row["start_mmdd"], row["end_mmdd"], current):
                    loads[current] += task_points
                current += timedelta(days=1)
            continue
        try:
            due_date = date.fromisoformat(str(row["next_due"])[:10])
        except ValueError:
            continue
        if due_date < today:
            due_date = today
        if (
            load_start <= due_date <= load_end
            and is_in_validity_period(row["start_mmdd"], row["end_mmdd"], due_date)
        ):
            loads[due_date] += task_points

    def candidate_score(candidate: date) -> tuple[float, int, int, date]:
        week_start = candidate - timedelta(days=candidate.weekday())
        week_load = sum(loads.get(week_start + timedelta(days=offset), 0) for offset in range(7))
        day_load = loads.get(candidate, 0)
        return (day_load + week_load / 7.0, week_load, day_load, candidate)

    best_due = min(candidates, key=candidate_score)
    loads[best_due] += int(points or 0)
    return best_due


def compute_balanced_next_due(
    conn: sqlite3.Connection,
    task_id: Optional[int],
    frequency: str,
    days_interval: Optional[int],
    points: int,
    is_constrained: bool,
    done_date: date,
    current_next_due: Optional[date] = None,
    start_mmdd: str = "01-01",
    end_mmdd: str = "12-31",
    override_dues: Optional[dict[int, date]] = None,
    tolerance_days: Optional[int] = None,
) -> date:
    if not days_interval or days_interval <= 0:
        return done_date
    if _is_daily_or_punctual(frequency, days_interval):
        raw_due = done_date + timedelta(days=days_interval)
        clamped, _ = _clamp_to_season_window(raw_due, start_mmdd, end_mmdd, raw_due)
        return clamped

    nominal_due = done_date + timedelta(days=days_interval)
    if is_constrained:
        clamped, _ = _clamp_to_season_window(nominal_due, start_mmdd, end_mmdd, nominal_due)
        return clamped

    min_d, max_d, min_anti_stick = _window_bounds_for_interval(days_interval)
    if tolerance_days is not None:
        tol = max(0, int(tolerance_days))
        min_d = max(2, days_interval - tol)
        max_d = days_interval + tol
    start_cand = done_date + timedelta(days=min_d)
    end_cand = done_date + timedelta(days=max_d)
    earliest_allowed = done_date + timedelta(days=max(2, min_anti_stick))
    if start_cand < earliest_allowed:
        start_cand = earliest_allowed
    if end_cand < start_cand:
        end_cand = nominal_due

    loads = _load_daily_base_loads(
        conn,
        start_cand - timedelta(days=7),
        end_cand + timedelta(days=7),
        exclude_task_id=task_id,
        override_dues=override_dues,
    )

    week_start = nominal_due - timedelta(days=nominal_due.weekday())
    week_loads = [loads.get(week_start + timedelta(days=i), 0) for i in range(7)]
    avg_week_load = (sum(week_loads) / 7.0) if week_loads else 0.0

    best_date = nominal_due
    best_cost = float("inf")

    cur = start_cand
    while cur <= end_cand:
        delta = (cur - done_date).days
        diff_nominal = abs(delta - days_interval)
        day_load = loads.get(cur, 0)

        in_season = is_in_validity_period(start_mmdd, end_mmdd, cur)
        season_penalty = 0.0 if in_season else 120.0

        load_excess = max(0.0, (day_load + int(points or 0)) - avg_week_load)
        load_penalty = (day_load / max(1.0, avg_week_load + 1.0)) * 6.0 + (load_excess * 0.25)

        stick_penalty = 500.0 if delta <= 1 else (40.0 if delta < min_anti_stick else 0.0)

        weekend_bias = 0.0
        if days_interval <= 14 and cur.weekday() == 6:
            weekend_bias = 1.5

        cost = (diff_nominal * 4.5) + load_penalty + stick_penalty + weekend_bias + season_penalty
        if cost < best_cost or (cost == best_cost and abs((cur - nominal_due).days) < abs((best_date - nominal_due).days)):
            best_cost = cost
            best_date = cur
        cur += timedelta(days=1)

    clamped_best, _ = _clamp_to_season_window(best_date, start_mmdd, end_mmdd, best_date)
    return clamped_best


def _planning_filter_window(filter_key: str, today: date) -> Optional[tuple[date, date]]:
    if filter_key == "all":
        return None
    if filter_key == "today":
        return today, today
    if filter_key == "week":
        start = today - timedelta(days=today.weekday())
        return start, start + timedelta(days=6)
    if filter_key == "next7":
        return today, today + timedelta(days=7)
    if filter_key == "month":
        start = today.replace(day=1)
        return start, month_end_date(today.year, today.month)
    if filter_key == "next30":
        return today, today + timedelta(days=30)
    if filter_key == "quarter":
        first_month = ((today.month - 1) // 3) * 3 + 1
        start = today.replace(month=first_month, day=1)
        return start, month_end_date(today.year, first_month + 2)
    if filter_key == "year":
        return date(today.year, 1, 1), date(today.year, 12, 31)
    raise ValueError(f"Filtre de période inconnu : {filter_key}")


def compute_structural_rebalance_plan(
    conn: sqlite3.Connection,
    planning_filter: str = "all",
) -> dict:
    today = date.today()
    timeline_end = today + timedelta(days=365)
    first_completion = conn.execute(
        "SELECT MIN(substr(created_at, 1, 10)) AS first_date FROM completion_logs WHERE status = 'approved'"
    ).fetchone()["first_date"]
    try:
        history_start_date = date.fromisoformat(first_completion) if first_completion else today
    except ValueError:
        history_start_date = today
    current_week_start = today - timedelta(days=today.weekday())
    current_month_start = today.replace(day=1)
    protected_windows = [
        {
            "kind": "score",
            "start": current_week_start,
            "end": current_week_start + timedelta(days=6),
            "today": today,
            "history_start": history_start_date,
        },
        {
            "kind": "score",
            "start": current_month_start,
            "end": month_end_date(today.year, today.month),
            "today": today,
            "history_start": history_start_date,
        },
        {
            "kind": "score",
            "start": date(today.year, 1, 1),
            "end": date(today.year, 12, 31),
            "today": today,
            "history_start": history_start_date,
        },
    ]
    planning_window = _planning_filter_window(planning_filter, today)
    if planning_window:
        protected_windows.append({
            "kind": "planning",
            "start": planning_window[0],
            "end": planning_window[1],
            "today": today,
            "history_start": history_start_date,
        })
    frequency_map = get_frequency_map(conn)
    rows = conn.execute(
        """
        SELECT id, title, zone, frequency, points, start_mmdd, end_mmdd,
               COALESCE(is_constrained, 0) AS is_constrained, next_due,
               (SELECT MAX(cl.created_at) FROM completion_logs cl
                WHERE cl.task_id = tasks.id AND cl.status = 'approved') AS last_validated_at
        FROM tasks
        WHERE active = 1
        ORDER BY points DESC, next_due ASC, id ASC
        """
    ).fetchall()
    candidates = [
        row for row in rows
        if (frequency_map.get(row["frequency"]) or 0) >= 28
        and not bool(row["is_constrained"])
    ]
    candidate_ids = {int(row["id"]) for row in candidates}
    score_cutoff = _high_score_cutoff([
        int(row["points"] or 0) for row in candidates
    ])
    movable_rows = [
        {
            **dict(row),
            "days_interval": int(frequency_map[row["frequency"]]),
        }
        for row in candidates
    ]
    fixed_rows = [
        dict(row) for row in rows if int(row["id"]) not in candidate_ids
    ]
    override_dues, before_metrics, after_metrics = _optimize_structural_schedule(
        fixed_rows=fixed_rows,
        movable_rows=movable_rows,
        frequency_map=frequency_map,
        today=today,
        horizon_end=timeline_end,
        score_cutoff=score_cutoff,
        protected_windows=protected_windows,
    )
    changes: list[dict] = []
    schedule: list[dict] = []

    def parsed_due(value: object) -> date:
        try:
            return date.fromisoformat(str(value)[:10])
        except ValueError:
            return today

    candidates.sort(key=lambda row: (-int(row["points"] or 0), int(row["id"])))
    for row in candidates:
        task_id = int(row["id"])
        interval = int(frequency_map[row["frequency"]])
        old_due = parsed_due(row["next_due"])
        new_due = override_dues[task_id]
        schedule.append({
            "task_id": task_id,
            "title": row["title"],
            "zone": row["zone"],
            "frequency": row["frequency"],
            "days_interval": interval,
            "points": int(row["points"] or 0),
            "old_due": old_due.isoformat(),
            "new_due": new_due.isoformat(),
            "moved": new_due != old_due,
        })
        if new_due != old_due:
            changes.append({
                "task_id": task_id,
                "title": row["title"],
                "zone": row["zone"],
                "frequency": row["frequency"],
                "points": int(row["points"] or 0),
                "old_due": old_due.isoformat(),
                "new_due": new_due.isoformat(),
                "delta_days": (new_due - old_due).days,
            })

    structural_count = sum(
        1 for row in rows if (frequency_map.get(row["frequency"]) or 0) >= 28
    )
    constrained_count = sum(
        1 for row in rows
        if (frequency_map.get(row["frequency"]) or 0) >= 28 and bool(row["is_constrained"])
    )
    timeline: list[dict] = []
    for row in rows:
        task_id = int(row["id"])
        interval = int(frequency_map.get(row["frequency"]) or 0)
        is_constrained = bool(row["is_constrained"])
        due = override_dues.get(task_id, parsed_due(row["next_due"]))
        while interval > 0 and due < today:
            due += timedelta(days=interval)
        if interval <= 0:
            due = max(today, due)
        old_due = parsed_due(row["next_due"])
        occurrence_index = 0
        while due <= timeline_end:
            if due >= today and is_in_validity_period(
                row["start_mmdd"] or "01-01",
                row["end_mmdd"] or "12-31",
                due,
            ):
                timeline.append({
                    "task_id": task_id,
                    "title": row["title"],
                    "zone": row["zone"],
                    "frequency": row["frequency"],
                    "days_interval": interval,
                    "points": int(row["points"] or 0),
                    "date": due.isoformat(),
                    "occurrence": occurrence_index,
                    "moved": task_id in override_dues and override_dues[task_id] != old_due,
                    "is_constrained": is_constrained,
                })
            if interval <= 0:
                break
            due += timedelta(days=interval)
            occurrence_index += 1

    return {
        "today": today.isoformat(),
        "timeline_end": timeline_end.isoformat(),
        "planning_filter": planning_filter,
        "eligible_count": len(candidates),
        "constrained_excluded": constrained_count,
        "short_interval_excluded": len(rows) - structural_count,
        "changes_count": len(changes),
        "metrics": {
            "before": before_metrics,
            "after": after_metrics,
        },
        "changes": changes,
        "schedule": schedule,
        "frequency_rows": [
            {"frequency": frequency, "days_interval": interval}
            for frequency, interval in sorted(
                frequency_map.items(),
                key=lambda item: (item[1] or 0, item[0].lower()),
            )
        ],
        "timeline": timeline,
    }


def add_frequency_days(base: date, days_interval: Optional[int]) -> date:
    return base + timedelta(days=days_interval) if days_interval else base


def get_frequency_map(conn: sqlite3.Connection) -> dict[str, Optional[int]]:
    return {r["name"]: r["days_interval"] for r in conn.execute("SELECT name, days_interval FROM frequencies").fetchall()}


def period_bounds_for_frequency(
    today: date,
    frequency: str,
    days_interval: Optional[int],
) -> Optional[tuple[date, date]]:
    freq_low = (frequency or "").strip().lower()
    if "quotid" in freq_low or days_interval == 1:
        return today, today
    if "bi-hebdo" in freq_low or "bihebdo" in freq_low or "hebdo" in freq_low or (days_interval is not None and days_interval <= 14):
        start = today - timedelta(days=today.weekday())
        return start, start + timedelta(days=6)
    if "mensu" in freq_low or (days_interval is not None and days_interval <= 31):
        start = today.replace(day=1)
        return start, month_end_date(today.year, today.month)
    if "trim" in freq_low or (days_interval is not None and days_interval <= 100):
        first_month = ((today.month - 1) // 3) * 3 + 1
        start = today.replace(month=first_month, day=1)
        return start, month_end_date(today.year, first_month + 2)
    if "semes" in freq_low or (days_interval is not None and days_interval <= 200):
        first_month = 1 if today.month <= 6 else 7
        start = today.replace(month=first_month, day=1)
        return start, month_end_date(today.year, first_month + 5)
    if "annu" in freq_low or (days_interval is not None and days_interval >= 300):
        return date(today.year, 1, 1), date(today.year, 12, 31)
    return None


def period_end_for_frequency(today: date, frequency: str, days_interval: Optional[int]) -> Optional[date]:
    bounds = period_bounds_for_frequency(today, frequency, days_interval)
    return bounds[1] if bounds else None


def planning_due_for_task(
    next_due_str: str,
    frequency: str,
    days_interval: Optional[int],
    ref_date: date,
    last_validated_at: Optional[str] = None,
    history_start_date: Optional[date] = None,
) -> Optional[date]:
    try:
        next_due = date.fromisoformat(str(next_due_str)[:10])
    except ValueError:
        return None

    bounds = period_bounds_for_frequency(ref_date, frequency, days_interval)
    if bounds is None:
        return next_due
    period_start, period_end = bounds
    grace_days = max(1, min((period_end - period_start).days // 2, 7))
    window_start = period_start - timedelta(days=grace_days)
    if history_start_date:
        window_start = max(window_start, history_start_date)
    if window_start > period_end:
        return None
    if next_due > period_end:
        if not days_interval or days_interval <= 0:
            return None
        days_back = (next_due - period_end).days
        intervals_back = days_back // days_interval
        if days_back % days_interval:
            intervals_back += 1
        first_candidate = next_due - timedelta(days=days_interval * intervals_back)
        candidate_step = -days_interval
    elif next_due < window_start:
        if not days_interval or days_interval <= 0:
            return None
        days_forward = (window_start - next_due).days
        intervals_forward = (days_forward + days_interval - 1) // days_interval
        first_candidate = next_due + timedelta(days=days_interval * intervals_forward)
        candidate_step = days_interval
    else:
        first_candidate = next_due
        candidate_step = 0

    try:
        last_validated = date.fromisoformat(str(last_validated_at)[:10]) if last_validated_at else None
    except ValueError:
        last_validated = None
    candidates: list[date] = []
    current = first_candidate
    while window_start <= current <= period_end:
        candidates.append(current)
        if candidate_step == 0:
            break
        current += timedelta(days=candidate_step)
    if last_validated:
        candidates = [candidate for candidate in candidates if candidate > last_validated]
        if days_interval and days_interval >= 28 and next_due > period_end:
            candidates = [
                candidate for candidate in candidates
                if (candidate - last_validated).days > grace_days
            ]
    return max(candidates) if candidates else None


def is_in_frequency_period(next_due_str: str, frequency: str, freq_map: dict[str, Optional[int]], ref_date: Optional[date] = None) -> bool:
    today = ref_date or date.today()
    cutoff = period_end_for_frequency(today, frequency, freq_map.get(frequency))
    if cutoff is None:
        return True
    try:
        return date.fromisoformat(next_due_str[:10]) <= cutoff
    except ValueError:
        return True


def compute_potential_breakdown_for_date(
    conn: sqlite3.Connection,
    period: str,
    ref_date: date,
    due_overrides: Optional[dict[int, str]] = None,
) -> dict:
    if period == "week":
        period_start_date = ref_date - timedelta(days=ref_date.weekday())
        period_end_date = period_start_date + timedelta(days=6)
    elif period == "month":
        period_start_date = ref_date.replace(day=1)
        period_end_date = period_start_date.replace(day=calendar.monthrange(ref_date.year, ref_date.month)[1])
    else:
        period_start_date = ref_date.replace(month=1, day=1)
        period_end_date = ref_date.replace(month=12, day=31)
    days = (period_end_date - period_start_date).days + 1
    today = date.today()
    first_completion = conn.execute(
        "SELECT MIN(substr(created_at, 1, 10)) AS first_date FROM completion_logs WHERE status = 'approved'"
    ).fetchone()["first_date"]
    try:
        history_start_date = date.fromisoformat(first_completion) if first_completion else today
    except ValueError:
        history_start_date = today
    calculation_start_date = max(period_start_date, history_start_date)

    freq_rows = conn.execute(
        "SELECT name, days_interval FROM frequencies ORDER BY CASE WHEN days_interval IS NULL THEN 999999 ELSE days_interval END ASC, lower(name) ASC"
    ).fetchall()
    freq_map = {r["name"]: r["days_interval"] for r in freq_rows}
    bonus_percent = get_child_bonus_potential_percent(conn)
    period_end_exclusive = (period_end_date + timedelta(days=1)).isoformat()
    completion_rows = conn.execute(
        """
        SELECT task_id, substr(created_at, 1, 10) AS completion_date, points
        FROM completion_logs
        WHERE status = 'approved' AND task_id IS NOT NULL
          AND created_at >= ? AND created_at < ?
        """,
        (calculation_start_date.isoformat(), period_end_exclusive),
    ).fetchall()
    actual_dates_by_task: dict[int, set[date]] = {}
    completed_points_by_task: dict[int, int] = {}
    for completion in completion_rows:
        try:
            completion_date = date.fromisoformat(completion["completion_date"])
        except ValueError:
            continue
        task_id = int(completion["task_id"])
        actual_dates_by_task.setdefault(task_id, set()).add(completion_date)
        completed_points_by_task[task_id] = (
            completed_points_by_task.get(task_id, 0) + int(completion["points"] or 0)
        )

    rows = conn.execute(
        """
        SELECT t.id, t.title, t.zone, t.frequency, t.points, t.child_bonus,
               COALESCE(t.icon, 'broom') AS icon, t.start_mmdd, t.end_mmdd,
               t.next_due, t.active,
               (SELECT MAX(cl2.created_at) FROM completion_logs cl2
                WHERE cl2.task_id = t.id AND cl2.status = 'approved') AS last_validated_at
        FROM tasks t
        WHERE t.active = 1 OR EXISTS (
            SELECT 1 FROM completion_logs cl
            WHERE cl.task_id = t.id AND cl.status = 'approved'
              AND cl.created_at >= ? AND cl.created_at < ?
        )
        ORDER BY lower(t.title) ASC
        """,
        (calculation_start_date.isoformat(), period_end_exclusive),
    ).fetchall()
    base_total = 0
    bonus_total = 0
    groups_map: dict[str, dict] = {}
    for r in rows:
        freq_name = r["frequency"] or "Ponctuel"
        interval = freq_map.get(freq_name)
        next_due = (due_overrides or {}).get(int(r["id"]), r["next_due"])
        projected_dates = _projected_due_dates_for_period(
            next_due,
            interval,
            r["start_mmdd"],
            r["end_mmdd"],
            period_start_date,
            period_end_date,
            today,
            history_start_date,
            r["last_validated_at"],
        )
        actual_dates = sorted(
            due_date for due_date in actual_dates_by_task.get(int(r["id"]), set())
            if is_in_validity_period(r["start_mmdd"], r["end_mmdd"], due_date)
        )
        for actual_date in actual_dates:
            if projected_dates:
                nearest_projected = min(
                    projected_dates,
                    key=lambda due_date: abs((date.fromisoformat(due_date["date"]) - actual_date).days),
                )
                projected_dates.remove(nearest_projected)
        due_dates = sorted(
            projected_dates + [{"date": actual_date.isoformat(), "source": "actual"} for actual_date in actual_dates],
            key=lambda due_date: due_date["date"],
        )
        occurrences = len(due_dates)
        pts = int(r["points"] or 0)
        cbonus = int(r["child_bonus"] or 0)
        task_base = pts * occurrences
        task_bonus = cbonus * occurrences
        task_weighted_bonus = task_bonus * (bonus_percent / 100.0)
        task_subtotal = round(task_base + task_weighted_bonus)
        planning_due = planning_due_for_task(
            r["next_due"],
            freq_name,
            interval,
            today,
            r["last_validated_at"],
            history_start_date,
        )
        planning_available = bool(
            r["active"]
            and planning_due
            and is_in_validity_period(r["start_mmdd"], r["end_mmdd"], planning_due)
        )
        unavailable_overdue_count = sum(
            1
            for due_date in due_dates
            if due_date["source"] != "actual"
            and date.fromisoformat(due_date["date"]) < today
            and (not planning_available or due_date["date"] != planning_due.isoformat())
        )
        compensation_points = round(
            (pts + cbonus * (bonus_percent / 100.0)) * unavailable_overdue_count
        )
        base_total += task_base
        bonus_total += task_bonus
        grp = groups_map.setdefault(freq_name, {
            "frequency": freq_name,
            "days_interval": interval,
            "occurrences": 0,
            "base_total": 0,
            "bonus_total": 0,
            "total": 0,
            "tasks": [],
        })
        grp["occurrences"] += occurrences
        grp["base_total"] += task_base
        grp["bonus_total"] += task_bonus
        grp["total"] += task_subtotal
        grp["tasks"].append({
            "id": int(r["id"]),
            "title": r["title"],
            "zone": r["zone"],
            "icon": r["icon"] or "broom",
            "points": pts,
            "child_bonus": cbonus,
            "occurrences": occurrences,
            "due_dates": due_dates,
            "subtotal": task_subtotal,
            "completed_points": completed_points_by_task.get(int(r["id"]), 0),
            "compensation_points": compensation_points,
        })
    weighted_bonus = round(bonus_total * (bonus_percent / 100.0))
    raw_total = base_total + weighted_bonus
    potential_points = raw_total
    by_frequency = sorted(
        groups_map.values(),
        key=lambda g: (999999 if g["days_interval"] is None else int(g["days_interval"]), g["frequency"].lower()),
    )
    return {
        "period": period,
        "period_days": days,
        "period_start": period_start_date.isoformat(),
        "period_end": period_end_date.isoformat(),
        "history_start_date": history_start_date.isoformat(),
        "history_start_is_fallback": not bool(first_completion),
        "potential_points": potential_points,
        "raw_total": raw_total,
        "min_floor_applied": False,
        "base_points": base_total,
        "bonus_points": bonus_total,
        "weighted_bonus_points": weighted_bonus,
        "child_bonus_potential_percent": bonus_percent,
        "by_frequency": by_frequency,
    }


def compute_month_targets_for_date(
    conn: sqlite3.Connection,
    ref_date: date,
    due_overrides: Optional[dict[int, str]] = None,
) -> list[dict]:
    breakdown = compute_potential_breakdown_for_date(
        conn,
        "month",
        ref_date,
        due_overrides=due_overrides,
    )
    potential = breakdown["potential_points"]
    rewards, _ = get_scheduled_rewards(conn, "month", ref_date.strftime("%Y-%m"))
    return [
        {
            "reward_id": int(r["id"]),
            "label": r["label"],
            "target_percent": int(r["target_percent"]),
            "potential_points": int(potential),
            "base_points": int(breakdown["base_points"]),
            "bonus_points": int(breakdown["bonus_points"]),
            "child_bonus_potential_percent": int(breakdown["child_bonus_potential_percent"]),
            "target_points": max(1, round(potential * int(r["target_percent"]) / 100)) if potential > 0 else 0,
        }
        for r in rewards
    ]


def capture_monthly_snapshot(conn: sqlite3.Connection, month_key: str, is_final: bool = True, overwrite: bool = False) -> None:
    year_s, month_s = month_key.split("-")
    targets = compute_month_targets_for_date(conn, month_end_date(int(year_s), int(month_s)))
    now = now_iso()
    for t in targets:
        if overwrite:
            conn.execute(
                """
                INSERT INTO monthly_target_snapshots(month_key, reward_id, potential_points, target_percent, target_points, label, captured_at, is_final)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(month_key, reward_id) DO UPDATE SET
                    potential_points = excluded.potential_points, target_percent = excluded.target_percent,
                    target_points = excluded.target_points, label = excluded.label, captured_at = excluded.captured_at,
                    is_final = MAX(monthly_target_snapshots.is_final, excluded.is_final)
                """,
                (month_key, t["reward_id"], t["potential_points"], t["target_percent"], t["target_points"], t["label"], now, 1 if is_final else 0),
            )
        else:
            conn.execute(
                "INSERT OR IGNORE INTO monthly_target_snapshots(month_key, reward_id, potential_points, target_percent, target_points, label, captured_at, is_final) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                (month_key, t["reward_id"], t["potential_points"], t["target_percent"], t["target_points"], t["label"], now, 1 if is_final else 0),
            )


def ensure_past_month_snapshots(conn: sqlite3.Connection, months_back: int = 6) -> None:
    today = date.today()
    current_ym = f"{today.year:04d}-{today.month:02d}"
    for offset in range(-months_back, 0):
        y, m = shift_ym(today.year, today.month, offset)
        ym = f"{y:04d}-{m:02d}"
        if ym < current_ym:
            capture_monthly_snapshot(conn, ym, is_final=True, overwrite=False)


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS icon_library (
            id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL CHECK(kind IN ('chore', 'challenge', 'avatar')),
            slug TEXT NOT NULL, label TEXT NOT NULL, svg_body TEXT NOT NULL, sort_order INTEGER NOT NULL DEFAULT 0, UNIQUE(kind, slug)
        );
        CREATE TABLE IF NOT EXISTS members (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, role TEXT NOT NULL CHECK(role IN ('admin', 'parent', 'enfant')),
            password_hash TEXT NOT NULL, color TEXT NOT NULL DEFAULT '#10b981', icon TEXT NOT NULL DEFAULT 'memoji_1', created_at TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, member_id INTEGER NOT NULL REFERENCES members(id) ON DELETE CASCADE, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS levels (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, sort_order INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS zones (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, level_id INTEGER REFERENCES levels(id) ON DELETE SET NULL, sort_order INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS frequencies (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, days_interval INTEGER, tolerance_days INTEGER, sort_order INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, zone TEXT NOT NULL, frequency TEXT NOT NULL DEFAULT 'Hebdo',
            start_mmdd TEXT NOT NULL DEFAULT '01-01', end_mmdd TEXT NOT NULL DEFAULT '12-31', points INTEGER NOT NULL DEFAULT 10,
            child_bonus INTEGER NOT NULL DEFAULT 0, icon TEXT NOT NULL DEFAULT 'broom', next_due TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS completion_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, task_id INTEGER REFERENCES tasks(id) ON DELETE SET NULL, task_title TEXT NOT NULL, zone TEXT NOT NULL,
            member_id INTEGER NOT NULL REFERENCES members(id) ON DELETE CASCADE, is_initiative INTEGER NOT NULL DEFAULT 0, minutes_spent INTEGER NOT NULL DEFAULT 0,
            points INTEGER NOT NULL, status TEXT NOT NULL CHECK(status IN ('approved', 'pending', 'rejected')), reviewed_by INTEGER REFERENCES members(id) ON DELETE SET NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS reward_thresholds (
            id INTEGER PRIMARY KEY AUTOINCREMENT, period TEXT NOT NULL CHECK(period IN ('week', 'month', 'year')),
            target_percent INTEGER NOT NULL DEFAULT 80, label TEXT NOT NULL, icon TEXT NOT NULL DEFAULT 'trophy', is_catalog INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS challenge_schedules (
            id INTEGER PRIMARY KEY AUTOINCREMENT, reward_id INTEGER NOT NULL REFERENCES reward_thresholds(id) ON DELETE CASCADE,
            period TEXT NOT NULL CHECK(period IN ('week', 'month', 'year')), period_key TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(reward_id, period, period_key)
        );
        CREATE TABLE IF NOT EXISTS reward_claims (
            id INTEGER PRIMARY KEY AUTOINCREMENT, reward_id INTEGER NOT NULL REFERENCES reward_thresholds(id) ON DELETE CASCADE,
            period TEXT NOT NULL, period_key TEXT NOT NULL, reached_at TEXT NOT NULL, validated_by INTEGER REFERENCES members(id) ON DELETE SET NULL, validated_at TEXT,
            UNIQUE(reward_id, period, period_key)
        );
        CREATE TABLE IF NOT EXISTS preference_thresholds (frequency TEXT PRIMARY KEY, min_count INTEGER NOT NULL DEFAULT 3);
        CREATE TABLE IF NOT EXISTS monthly_target_snapshots (
            month_key TEXT NOT NULL, reward_id INTEGER NOT NULL REFERENCES reward_thresholds(id) ON DELETE CASCADE, potential_points INTEGER NOT NULL,
            target_percent INTEGER NOT NULL, target_points INTEGER NOT NULL, label TEXT NOT NULL, captured_at TEXT NOT NULL, is_final INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(month_key, reward_id)
        );
        """
    )

    cur.execute("INSERT OR IGNORE INTO app_settings(key, value) VALUES('child_bonus_potential_percent', ?)", (str(DEFAULT_CHILD_BONUS_POTENTIAL_PERCENT),))
    for k, v in {**DEFAULT_BACKUP_SETTINGS, **DEFAULT_GITHUB_SETTINGS}.items():
        cur.execute("INSERT OR IGNORE INTO app_settings(key, value) VALUES(?, ?)", (k, v))

    for idx, (slug, label, svg_body) in enumerate(DEFAULT_CHORE_ICONS):
        cur.execute("INSERT OR IGNORE INTO icon_library(kind, slug, label, svg_body, sort_order) VALUES('chore', ?, ?, ?, ?)", (slug, label, svg_body, idx))
    for idx, (slug, label, svg_body) in enumerate(DEFAULT_CHALLENGE_ICONS):
        cur.execute("INSERT OR IGNORE INTO icon_library(kind, slug, label, svg_body, sort_order) VALUES('challenge', ?, ?, ?, ?)", (slug, label, svg_body, idx))
    for idx, (slug, label, svg_body) in enumerate(DEFAULT_AVATAR_ICONS):
        cur.execute("INSERT OR IGNORE INTO icon_library(kind, slug, label, svg_body, sort_order) VALUES('avatar', ?, ?, ?, ?)", (slug, label, svg_body, idx))

    ensure_column(conn, "members", "color", "TEXT NOT NULL DEFAULT '#10b981'")
    ensure_column(conn, "members", "icon", "TEXT NOT NULL DEFAULT 'memoji_1'")
    ensure_column(conn, "members", "created_at", "TEXT NOT NULL DEFAULT ''")
    cur.execute("UPDATE members SET created_at = ? WHERE created_at IS NULL OR created_at = ''", (now_iso(),))
    cur.execute("UPDATE members SET icon = 'memoji_1' WHERE icon IS NULL OR icon = '' OR icon LIKE 'avatar_%'")

    ensure_column(conn, "zones", "level_id", "INTEGER REFERENCES levels(id) ON DELETE SET NULL")
    ensure_column(conn, "tasks", "child_bonus", "INTEGER NOT NULL DEFAULT 0")
    ensure_column(conn, "tasks", "icon", "TEXT NOT NULL DEFAULT 'broom'")
    ensure_column(conn, "tasks", "start_mmdd", "TEXT NOT NULL DEFAULT '01-01'")
    ensure_column(conn, "tasks", "end_mmdd", "TEXT NOT NULL DEFAULT '12-31'")
    ensure_column(conn, "tasks", "is_constrained", "INTEGER NOT NULL DEFAULT 0")
    drop_legacy_season_column(conn)
    cur.execute("UPDATE tasks SET icon = 'broom' WHERE icon IS NULL OR icon = ''")

    ensure_column(conn, "reward_thresholds", "icon", "TEXT NOT NULL DEFAULT 'trophy'")
    ensure_column(conn, "reward_thresholds", "is_catalog", "INTEGER NOT NULL DEFAULT 1")
    cur.execute("UPDATE reward_thresholds SET icon = 'trophy' WHERE icon IS NULL OR icon = ''")

    for idx, lname in enumerate(DEFAULT_LEVELS):
        cur.execute("INSERT OR IGNORE INTO levels(name, sort_order) VALUES(?, ?)", (lname, idx))

    level_ids = {r["name"]: r["id"] for r in cur.execute("SELECT id, name FROM levels").fetchall()}
    default_level_id = level_ids.get("RDC")
    for idx, (zname, lname) in enumerate(DEFAULT_ZONES):
        cur.execute("INSERT OR IGNORE INTO zones(name, level_id, sort_order) VALUES(?, ?, ?)", (zname, level_ids.get(lname, default_level_id), idx))
    if default_level_id is not None:
        cur.execute("UPDATE zones SET level_id = ? WHERE level_id IS NULL", (default_level_id,))

    ensure_column(conn, "frequencies", "tolerance_days", "INTEGER")
    for idx, (fname, days) in enumerate(DEFAULT_FREQUENCIES):
        tol_default = None
        if days is not None and days > 1:
            tol_default = 2 if days <= 7 else (3 if days <= 14 else max(3, min(14, round(days * 0.15))))
        cur.execute("INSERT OR IGNORE INTO frequencies(name, days_interval, tolerance_days, sort_order) VALUES(?, ?, ?, ?)", (fname, days, tol_default, idx))

    if cur.execute("SELECT COUNT(*) AS c FROM members").fetchone()["c"] == 0:
        for name, role, pwd, color, icon in [
            ("Ludovic", "admin", "admin123", "#10b981", "memoji_5"),
            ("Parent", "parent", "parent123", "#3b82f6", "memoji_2"),
            ("Enfant", "enfant", "enfant123", "#f59e0b", "memoji_1"),
        ]:
            cur.execute("INSERT INTO members(name, role, password_hash, color, icon, created_at) VALUES(?, ?, ?, ?, ?, ?)", (name, role, hash_password(pwd), color, icon, now_iso()))

    if cur.execute("SELECT COUNT(*) AS c FROM tasks").fetchone()["c"] == 0:
        today_str = date.today().isoformat()
        cur.executemany(
            "INSERT INTO tasks(title, zone, frequency, start_mmdd, end_mmdd, points, child_bonus, icon, next_due, active) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, 1)",
            [
                ("Tester le pH et le chlore", "Piscine", "Hebdo", "05-01", "09-30", 20, 5, "pool", today_str),
                ("Nettoyer le skimmer / panier", "Piscine", "Hebdo", "05-01", "09-30", 25, 5, "pool", today_str),
                ("Tondre la pelouse", "Extérieur", "Hebdo", "04-01", "10-31", 40, 10, "garden", today_str),
                ("Désherber les massifs", "Extérieur", "Mensuel", "03-01", "10-31", 30, 10, "garden", today_str),
                ("Passer l'aspirateur pièces de vie", "Intérieur", "Hebdo", "01-01", "12-31", 25, 10, "vacuum", today_str),
                ("Nettoyer filtres VMC / clim", "Technique", "Trimestriel", "01-01", "12-31", 35, 0, "tools", today_str),
            ],
        )

    if cur.execute("SELECT COUNT(*) AS c FROM reward_thresholds").fetchone()["c"] == 0:
        cur.executemany(
            "INSERT INTO reward_thresholds(period, target_percent, label, icon) VALUES(?, ?, ?, ?)",
            [
                ("week", 50, "Cinéma / soirée film en famille", "ticket"),
                ("week", 80, "Sortie glacier ou bowling", "gift"),
                ("month", 75, "Restaurant au choix de la famille", "pizza"),
                ("year", 80, "Week-end escapade familial", "flight"),
            ],
        )

    for freq, count in DEFAULT_THRESHOLDS.items():
        cur.execute("INSERT OR IGNORE INTO preference_thresholds(frequency, min_count) VALUES(?, ?)", (freq, count))
    for r in cur.execute("SELECT name FROM frequencies").fetchall():
        cur.execute("INSERT OR IGNORE INTO preference_thresholds(frequency, min_count) VALUES(?, 3)", (r["name"],))

    ensure_past_month_snapshots(conn, months_back=6)
    conn.commit()
    conn.close()


@app.on_event("startup")
def on_startup() -> None:
    global _scheduler_task
    init_db()
    loop = asyncio.get_running_loop()
    _scheduler_task = loop.create_task(_scheduler_loop())

    conn = get_conn()
    gh = get_github_config(conn)
    conn.close()
    if gh["enabled"] and gh["auto_on_version"] and gh["last_version"] != APP_VERSION:
        threading.Thread(target=lambda: run_github_source_backup(force=False), daemon=True).start()


@app.on_event("shutdown")
async def on_shutdown() -> None:
    global _scheduler_task
    if _scheduler_task:
        _scheduler_task.cancel()
        _scheduler_task = None


class LoginRequest(BaseModel):
    name: str
    password: str


class SettingsUpdate(BaseModel):
    child_bonus_potential_percent: int = Field(..., ge=0, le=100)


class BackupSettingsUpdate(BaseModel):
    enabled: bool = True
    frequency: str = Field(default="daily", pattern="^(manual|hourly|daily|weekly|monthly)$")
    path: str = Field(..., min_length=1, max_length=400)
    keep_count: int = Field(..., ge=1, le=365)


class GithubBackupSettingsUpdate(BaseModel):
    enabled: bool = False
    auto_on_version: bool = True
    repo_url: str = Field(default="", max_length=400)
    branch: str = Field(default="main", min_length=1, max_length=100)
    target_folder: str = Field(default="maisonscore", min_length=1, max_length=200)
    local_repo_dir: str = Field(default="", max_length=400)
    token: Optional[str] = Field(default=None, max_length=400)


class IconCreate(BaseModel):
    kind: str = Field(..., pattern="^(chore|challenge|avatar)$")
    slug: str = Field(..., min_length=2, max_length=40)
    label: str = Field(..., min_length=2, max_length=60)
    svg: str = Field(..., min_length=10, max_length=16_000)


class IconUpdate(BaseModel):
    label: str = Field(..., min_length=2, max_length=60)
    svg: Optional[str] = Field(default=None, max_length=16_000)


class MemberCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=40)
    role: str = Field(..., pattern="^(admin|parent|enfant)$")
    password: str = Field(..., min_length=4, max_length=80)
    color: str = Field(default="#a855f7", pattern="^#[0-9a-fA-F]{6}$")
    icon: str = Field(default="memoji_1", min_length=1, max_length=64)


class MemberUpdate(BaseModel):
    color: Optional[str] = Field(default=None, pattern="^#[0-9a-fA-F]{6}$")
    role: Optional[str] = Field(default=None, pattern="^(admin|parent|enfant)$")
    icon: Optional[str] = Field(default=None, min_length=1, max_length=64)


class PasswordResetRequest(BaseModel):
    new_password: str = Field(..., min_length=4, max_length=80)


class LevelCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=40)
    sort_order: Optional[int] = Field(default=None, ge=0, le=9999)


class LevelUpdate(BaseModel):
    name: str = Field(..., min_length=2, max_length=40)
    sort_order: Optional[int] = Field(default=None, ge=0, le=9999)


class ZoneCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=40)
    level_id: Optional[int] = None


class ZoneUpdate(BaseModel):
    name: str = Field(..., min_length=2, max_length=40)
    level_id: Optional[int] = None


class FrequencyCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=40)
    days_interval: Optional[int] = Field(default=None, ge=1, le=3650)
    tolerance_days: Optional[int] = Field(default=None, ge=0, le=365)
    min_count: Optional[int] = Field(default=3, ge=1, le=999)


class FrequencyUpdate(BaseModel):
    name: str = Field(..., min_length=2, max_length=40)
    days_interval: Optional[int] = Field(default=None, ge=1, le=3650)
    tolerance_days: Optional[int] = Field(default=None, ge=0, le=365)
    min_count: Optional[int] = Field(default=None, ge=1, le=999)


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=120)
    zone: str
    frequency: str = "Hebdo"
    start_mmdd: str = Field(default="01-01", pattern=r"^\d{2}-\d{2}$")
    end_mmdd: str = Field(default="12-31", pattern=r"^\d{2}-\d{2}$")
    points: int = Field(default=20, ge=5, le=500)
    child_bonus: int = Field(default=0, ge=0, le=200)
    icon: str = Field(default="broom", min_length=1, max_length=64)
    is_constrained: int = Field(default=0, ge=0, le=1)
    next_due: Optional[str] = None


class TaskUpdate(BaseModel):
    title: str = Field(..., min_length=2, max_length=120)
    zone: str
    frequency: str
    points: int = Field(..., ge=5, le=500)
    child_bonus: int = Field(default=0, ge=0, le=200)
    icon: Optional[str] = Field(default=None, min_length=1, max_length=64)
    next_due: str
    start_mmdd: str = Field(default="01-01", pattern=r"^\d{2}-\d{2}$")
    end_mmdd: str = Field(default="12-31", pattern=r"^\d{2}-\d{2}$")
    is_constrained: int = Field(default=0, ge=0, le=1)
    active: int = Field(default=1, ge=0, le=1)


class CompleteRequest(BaseModel):
    task_id: Optional[int] = None
    is_initiative: bool = False
    custom_title: Optional[str] = None
    minutes_spent: Optional[int] = Field(default=None, ge=1, le=600)


class ThresholdItem(BaseModel):
    frequency: str
    min_count: int = Field(..., ge=1, le=999)


class ThresholdsUpdate(BaseModel):
    thresholds: list[ThresholdItem]


class RewardCreate(BaseModel):
    period: str = Field(..., pattern="^(week|month|year)$")
    target_percent: int = Field(..., ge=1, le=300)
    label: str = Field(..., min_length=2, max_length=120)
    icon: str = Field(default="trophy", min_length=1, max_length=64)


class RewardUpdate(BaseModel):
    period: str = Field(..., pattern="^(week|month|year)$")
    target_percent: int = Field(..., ge=1, le=300)
    label: str = Field(..., min_length=2, max_length=120)
    icon: Optional[str] = Field(default=None, min_length=1, max_length=64)


class ScheduleAssignRequest(BaseModel):
    period: str = Field(..., pattern="^(week|month|year)$")
    period_key: str = Field(..., min_length=4, max_length=16)
    reward_id: int = Field(..., ge=1)


class CustomScheduleRewardCreate(BaseModel):
    period: str = Field(..., pattern="^(week|month|year)$")
    period_key: str = Field(..., min_length=4, max_length=16)
    target_percent: int = Field(..., ge=1, le=300)
    label: str = Field(..., min_length=2, max_length=120)
    icon: str = Field(default="trophy", min_length=1, max_length=64)


class ScheduleSetRequest(BaseModel):
    period: str = Field(..., pattern="^(week|month|year)$")
    period_key: str = Field(..., min_length=4, max_length=16)
    reward_ids: list[int | str | None] = Field(default_factory=list)


def get_current_user(authorization: Optional[str] = Header(default=None)) -> sqlite3.Row:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentification requise")
    token = authorization.split(" ", 1)[1].strip()
    conn = get_conn()
    row = conn.execute(
        "SELECT m.id, m.name, m.role, m.color, COALESCE(m.icon, 'memoji_1') AS icon FROM sessions s JOIN members m ON m.id = s.member_id WHERE s.token = ?",
        (token,),
    ).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=401, detail="Session invalide ou expirée")
    return row


def require_admin(user: sqlite3.Row = Depends(get_current_user)) -> sqlite3.Row:
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Réservé à l'administrateur")
    return user


def require_adult(user: sqlite3.Row = Depends(get_current_user)) -> sqlite3.Row:
    if user["role"] not in ("admin", "parent"):
        raise HTTPException(status_code=403, detail="Réservé aux parents et administrateur")
    return user


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse(content=(STATIC_DIR / "index.html").read_text(encoding="utf-8"))


@app.get("/favicon.ico")
def favicon() -> Response:
    icon_file = STATIC_DIR / "favicon.ico"
    if icon_file.exists():
        return FileResponse(icon_file, media_type="image/x-icon")
    return Response(status_code=204)


@app.get("/sw.js")
def service_worker() -> FileResponse:
    return FileResponse(STATIC_DIR / "sw.js", media_type="application/javascript")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "version": APP_VERSION}


@app.get("/api/backup/settings")
def get_backup_settings_ep(admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    cfg = get_backup_config(conn)
    conn.close()
    return {
        "enabled": cfg["enabled"],
        "frequency": cfg["backup_frequency"],
        "path": cfg["backup_path"],
        "keep_count": cfg["keep_count"],
        "last_run": cfg["backup_last_run"],
    }


@app.put("/api/backup/settings")
def update_backup_settings_ep(req: BackupSettingsUpdate, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    resolved_dir = resolve_safe_backup_dir(req.path)
    conn = get_conn()
    set_setting_value(conn, "backup_enabled", "1" if req.enabled else "0")
    set_setting_value(conn, "backup_frequency", req.frequency)
    set_setting_value(conn, "backup_path", str(resolved_dir))
    set_setting_value(conn, "backup_keep_count", str(req.keep_count))
    conn.commit()
    conn.close()
    return {"ok": True, "path": str(resolved_dir)}


@app.post("/api/backup/run")
def run_backup_now_ep(admin: sqlite3.Row = Depends(require_admin)) -> dict:
    return run_db_backup_and_purge(update_last_run=True)


@app.get("/api/backup/list")
def list_backups_ep(admin: sqlite3.Row = Depends(require_admin)) -> list[dict]:
    conn = get_conn()
    cfg = get_backup_config(conn)
    conn.close()
    backup_dir = resolve_safe_backup_dir(cfg["backup_path"])
    files = sorted(backup_dir.glob("maisonscore_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [
        {
            "filename": p.name,
            "size_bytes": p.stat().st_size,
            "modified_at": datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc).isoformat(),
        }
        for p in files[:50]
    ]


@app.get("/api/github-backup/settings")
def get_github_backup_settings_ep(admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    data = get_github_config(conn, include_token=False)
    conn.close()
    return data


@app.put("/api/github-backup/settings")
def update_github_backup_settings_ep(req: GithubBackupSettingsUpdate, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    set_setting_value(conn, "github_backup_enabled", "1" if req.enabled else "0")
    set_setting_value(conn, "github_auto_on_version", "1" if req.auto_on_version else "0")
    set_setting_value(conn, "github_repo_url", req.repo_url.strip())
    set_setting_value(conn, "github_branch", req.branch.strip() or "main")
    set_setting_value(conn, "github_target_folder", req.target_folder.strip().strip("/") or "maisonscore")
    if req.local_repo_dir and req.local_repo_dir.strip():
        set_setting_value(conn, "github_local_repo_dir", req.local_repo_dir.strip())
    if req.token is not None and req.token.strip():
        set_setting_value(conn, "github_token", req.token.strip())
    conn.commit()
    conn.close()
    return {"ok": True}


@app.post("/api/github-backup/run")
def run_github_backup_now_ep(force: bool = True, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    result = run_github_source_backup(force=force)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("detail", "Échec de la sauvegarde GitHub"))
    return result


@app.get("/api/settings")
def get_settings(user: sqlite3.Row = Depends(get_current_user)) -> dict:
    conn = get_conn()
    pct = get_child_bonus_potential_percent(conn)
    conn.close()
    return {"child_bonus_potential_percent": pct}


@app.put("/api/settings")
def update_settings(req: SettingsUpdate, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    set_setting_value(conn, "child_bonus_potential_percent", str(req.child_bonus_potential_percent))
    conn.commit()
    conn.close()
    return {"ok": True, "child_bonus_potential_percent": req.child_bonus_potential_percent}


@app.get("/api/icons")
def list_icons(kind: Optional[str] = Query(default=None, pattern="^(chore|challenge|avatar)$"), user: sqlite3.Row = Depends(get_current_user)) -> list[dict]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT id, kind, slug, label, svg_body, sort_order FROM icon_library WHERE kind = ? ORDER BY lower(label) ASC, id ASC", (kind,)
    ).fetchall() if kind else conn.execute(
        "SELECT id, kind, slug, label, svg_body, sort_order FROM icon_library ORDER BY kind ASC, lower(label) ASC, id ASC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/icons")
def create_icon(req: IconCreate, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    slug = req.slug.strip().lower()
    if not SLUG_RE.match(slug):
        raise HTTPException(status_code=400, detail="Identifiant invalide")
    svg_body = validate_and_normalize_svg(req.svg)
    conn = get_conn()
    try:
        max_order = conn.execute("SELECT COALESCE(MAX(sort_order), -1) + 1 AS n FROM icon_library WHERE kind = ?", (req.kind,)).fetchone()["n"]
        cur = conn.execute("INSERT INTO icon_library(kind, slug, label, svg_body, sort_order) VALUES(?, ?, ?, ?, ?)", (req.kind, slug, req.label.strip(), svg_body, max_order))
        conn.commit()
        row = conn.execute("SELECT id, kind, slug, label, svg_body, sort_order FROM icon_library WHERE id = ?", (cur.lastrowid,)).fetchone()
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=409, detail="Identifiant déjà existant")
    conn.close()
    return dict(row)


@app.put("/api/icons/{icon_id}")
def update_icon(icon_id: int, req: IconUpdate, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    existing = conn.execute("SELECT * FROM icon_library WHERE id = ?", (icon_id,)).fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="Icône introuvable")
    svg_body = validate_and_normalize_svg(req.svg) if req.svg is not None and req.svg.strip() else existing["svg_body"]
    conn.execute("UPDATE icon_library SET label = ?, svg_body = ? WHERE id = ?", (req.label.strip(), svg_body, icon_id))
    conn.commit()
    row = conn.execute("SELECT id, kind, slug, label, svg_body, sort_order FROM icon_library WHERE id = ?", (icon_id,)).fetchone()
    conn.close()
    return dict(row)


@app.delete("/api/icons/{icon_id}")
def delete_icon(icon_id: int, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    row = conn.execute("SELECT * FROM icon_library WHERE id = ?", (icon_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Icône introuvable")
    conn.execute("DELETE FROM icon_library WHERE id = ?", (icon_id,))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/api/members/public")
def list_members_public() -> list[dict]:
    conn = get_conn()
    rows = conn.execute("SELECT id, name, role, color, COALESCE(icon, 'memoji_1') AS icon FROM members ORDER BY lower(name) ASC, id ASC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/login")
def login(req: LoginRequest) -> dict:
    conn = get_conn()
    member = conn.execute("SELECT id, name, role, color, COALESCE(icon, 'memoji_1') AS icon, password_hash FROM members WHERE lower(name) = lower(?)", (req.name.strip(),)).fetchone()
    if not member or not verify_password(req.password, member["password_hash"]):
        conn.close()
        raise HTTPException(status_code=401, detail="Identifiants invalides")
    token = secrets.token_urlsafe(32)
    conn.execute("INSERT INTO sessions(token, member_id, created_at) VALUES(?, ?, ?)", (token, member["id"], now_iso()))
    conn.commit()
    conn.close()
    return {"token": token, "user": {"id": member["id"], "name": member["name"], "role": member["role"], "color": member["color"], "icon": member["icon"]}}


@app.post("/api/logout")
def logout(authorization: Optional[str] = Header(default=None)) -> dict:
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1].strip()
        conn = get_conn()
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
        conn.close()
    return {"ok": True}


@app.get("/api/me")
def me(user: sqlite3.Row = Depends(get_current_user)) -> dict:
    return dict(user)


@app.get("/api/meta")
def get_meta(user: sqlite3.Row = Depends(get_current_user)) -> dict:
    conn = get_conn()
    levels = conn.execute("SELECT id, name, sort_order FROM levels ORDER BY sort_order ASC, lower(name) ASC, id ASC").fetchall()
    zones = conn.execute("SELECT z.id, z.name, z.level_id, z.sort_order, l.name AS level_name FROM zones z LEFT JOIN levels l ON l.id = z.level_id ORDER BY COALESCE(l.sort_order, 999) ASC, lower(z.name) ASC, z.id ASC").fetchall()
    frequencies = conn.execute("SELECT f.id, f.name, f.days_interval, f.tolerance_days, f.sort_order, COALESCE(pt.min_count, 3) AS min_count FROM frequencies f LEFT JOIN preference_thresholds pt ON pt.frequency = f.name ORDER BY CASE WHEN f.days_interval IS NULL THEN 999999 ELSE f.days_interval END ASC, lower(f.name) ASC, f.id ASC").fetchall()
    conn.close()
    return {"levels": [dict(r) for r in levels], "zones": [dict(r) for r in zones], "frequencies": [dict(r) for r in frequencies]}


@app.post("/api/levels")
def create_level(req: LevelCreate, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    order_val = req.sort_order if req.sort_order is not None else conn.execute("SELECT COALESCE(MAX(sort_order), -1) + 1 AS n FROM levels").fetchone()["n"]
    cur = conn.execute("INSERT INTO levels(name, sort_order) VALUES(?, ?)", (req.name.strip(), order_val))
    conn.commit()
    conn.close()
    return {"id": cur.lastrowid, "name": req.name.strip(), "sort_order": order_val}


@app.put("/api/levels/{level_id}")
def update_level(level_id: int, req: LevelUpdate, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    row = conn.execute("SELECT id, sort_order FROM levels WHERE id = ?", (level_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Niveau introuvable")
    conn.execute("UPDATE levels SET name = ?, sort_order = ? WHERE id = ?", (req.name.strip(), req.sort_order if req.sort_order is not None else row["sort_order"], level_id))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.delete("/api/levels/{level_id}")
def delete_level(level_id: int, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    conn.execute("DELETE FROM levels WHERE id = ?", (level_id,))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.post("/api/zones")
def create_zone(req: ZoneCreate, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    max_order = conn.execute("SELECT COALESCE(MAX(sort_order), -1) + 1 AS n FROM zones").fetchone()["n"]
    cur = conn.execute("INSERT INTO zones(name, level_id, sort_order) VALUES(?, ?, ?)", (req.name.strip(), req.level_id, max_order))
    conn.commit()
    conn.close()
    return {"id": cur.lastrowid, "name": req.name.strip(), "level_id": req.level_id}


@app.put("/api/zones/{zone_id}")
def update_zone(zone_id: int, req: ZoneUpdate, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    old = conn.execute("SELECT name, level_id FROM zones WHERE id = ?", (zone_id,)).fetchone()
    if not old:
        conn.close()
        raise HTTPException(status_code=404, detail="Zone introuvable")
    new_name = req.name.strip()
    conn.execute("UPDATE zones SET name = ?, level_id = ? WHERE id = ?", (new_name, req.level_id if req.level_id is not None else old["level_id"], zone_id))
    if new_name != old["name"]:
        conn.execute("UPDATE tasks SET zone = ? WHERE zone = ?", (new_name, old["name"]))
        conn.execute("UPDATE completion_logs SET zone = ? WHERE zone = ?", (new_name, old["name"]))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.delete("/api/zones/{zone_id}")
def delete_zone(zone_id: int, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    conn.execute("DELETE FROM zones WHERE id = ?", (zone_id,))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.post("/api/frequencies")
def create_frequency(req: FrequencyCreate, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    max_order = conn.execute("SELECT COALESCE(MAX(sort_order), -1) + 1 AS n FROM frequencies").fetchone()["n"]
    cur = conn.execute("INSERT INTO frequencies(name, days_interval, tolerance_days, sort_order) VALUES(?, ?, ?, ?)", (req.name.strip(), req.days_interval, req.tolerance_days, max_order))
    set_setting_value(conn, f"freq_min_{req.name.strip()}", str(req.min_count or 3))
    conn.execute("INSERT INTO preference_thresholds(frequency, min_count) VALUES(?, ?) ON CONFLICT(frequency) DO UPDATE SET min_count = excluded.min_count", (req.name.strip(), req.min_count or 3))
    conn.commit()
    conn.close()
    return {"id": cur.lastrowid, "name": req.name.strip(), "days_interval": req.days_interval, "tolerance_days": req.tolerance_days}


@app.put("/api/frequencies/{freq_id}")
def update_frequency(freq_id: int, req: FrequencyUpdate, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    old = conn.execute("SELECT name FROM frequencies WHERE id = ?", (freq_id,)).fetchone()
    if not old:
        conn.close()
        raise HTTPException(status_code=404, detail="Fréquence introuvable")
    new_name = req.name.strip()
    conn.execute("UPDATE frequencies SET name = ?, days_interval = ?, tolerance_days = ? WHERE id = ?", (new_name, req.days_interval, req.tolerance_days, freq_id))
    if new_name != old["name"]:
        conn.execute("UPDATE tasks SET frequency = ? WHERE frequency = ?", (new_name, old["name"]))
        conn.execute("UPDATE preference_thresholds SET frequency = ? WHERE frequency = ?", (new_name, old["name"]))
    if req.min_count is not None:
        conn.execute("INSERT INTO preference_thresholds(frequency, min_count) VALUES(?, ?) ON CONFLICT(frequency) DO UPDATE SET min_count = excluded.min_count", (new_name, req.min_count))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.delete("/api/frequencies/{freq_id}")
def delete_frequency(freq_id: int, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    conn.execute("DELETE FROM frequencies WHERE id = ?", (freq_id,))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/api/members")
def list_members(admin: sqlite3.Row = Depends(require_admin)) -> list[dict]:
    conn = get_conn()
    rows = conn.execute("SELECT id, name, role, color, COALESCE(icon, 'memoji_1') AS icon, created_at FROM members ORDER BY lower(name) ASC, id ASC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/members")
def create_member(req: MemberCreate, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    icon = sanitize_icon(conn, req.icon, "avatar")
    cur = conn.execute("INSERT INTO members(name, role, password_hash, color, icon, created_at) VALUES(?, ?, ?, ?, ?, ?)", (req.name.strip(), req.role, hash_password(req.password), req.color, icon, now_iso()))
    conn.commit()
    conn.close()
    return {"id": cur.lastrowid, "name": req.name.strip(), "role": req.role, "color": req.color, "icon": icon}


@app.put("/api/members/{member_id}")
def update_member(member_id: int, req: MemberUpdate, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    if req.color:
        conn.execute("UPDATE members SET color = ? WHERE id = ?", (req.color, member_id))
    if req.role:
        conn.execute("UPDATE members SET role = ? WHERE id = ?", (req.role, member_id))
    if req.icon is not None:
        conn.execute("UPDATE members SET icon = ? WHERE id = ?", (sanitize_icon(conn, req.icon, "avatar"), member_id))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.put("/api/members/{member_id}/password")
def reset_member_password(member_id: int, req: PasswordResetRequest, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    conn.execute("UPDATE members SET password_hash = ? WHERE id = ?", (hash_password(req.new_password), member_id))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.delete("/api/members/{member_id}")
def delete_member(member_id: int, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    conn.execute("DELETE FROM members WHERE id = ?", (member_id,))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/api/tasks")
def list_tasks(zone: Optional[str] = None, include_inactive: bool = False, include_out_of_season: bool = False, user: sqlite3.Row = Depends(get_current_user)) -> list[dict]:
    conn = get_conn()
    is_adult = user["role"] in ("admin", "parent")
    freq_map = get_frequency_map(conn)
    query = """
        SELECT t.*, COALESCE(t.icon, 'broom') AS icon,
               CASE WHEN EXISTS (SELECT 1 FROM completion_logs cl WHERE cl.task_id = t.id AND cl.status = 'pending') THEN 1 ELSE 0 END AS pending_validation,
               (SELECT MAX(cl2.created_at) FROM completion_logs cl2 WHERE cl2.task_id = t.id AND cl2.status = 'approved') AS last_validated_at
        FROM tasks t WHERE 1=1
    """
    params: list = []
    if not (include_inactive and is_adult):
        query += " AND t.active = 1"
    if zone:
        query += " AND t.zone = ?"
        params.append(zone)
    query += " ORDER BY t.next_due ASC, t.points DESC"
    today = date.today()
    rows = conn.execute(query, params).fetchall()
    first_completion = conn.execute(
        "SELECT MIN(substr(created_at, 1, 10)) AS first_date FROM completion_logs WHERE status = 'approved'"
    ).fetchone()["first_date"]
    try:
        history_start_date = date.fromisoformat(first_completion) if first_completion else today
    except ValueError:
        history_start_date = today
    conn.close()
    show_all = is_adult and include_out_of_season
    result = []
    for r in rows:
        item = dict(r)
        item["in_season"] = is_in_validity_period(item["start_mmdd"], item["end_mmdd"], today)
        planning_due = planning_due_for_task(
            item["next_due"],
            item["frequency"],
            freq_map.get(item["frequency"]),
            today,
            item["last_validated_at"],
            history_start_date,
        )
        item["in_current_frequency_period"] = planning_due is not None
        item["planning_due"] = planning_due.isoformat() if planning_due else item["next_due"]
        item["planning_due_projected"] = bool(
            planning_due and planning_due.isoformat() != str(item["next_due"])[:10]
        )
        item["planning_due_in_season"] = bool(
            planning_due
            and is_in_validity_period(item["start_mmdd"], item["end_mmdd"], planning_due)
        )
        if show_all or (planning_due is not None and item["planning_due_in_season"]):
            result.append(item)
    return result


@app.post("/api/tasks")
def create_task(req: TaskCreate, user: sqlite3.Row = Depends(require_adult)) -> dict:
    conn = get_conn()
    icon = sanitize_icon(conn, req.icon, "chore")
    if req.next_due:
        next_due = req.next_due
    else:
        try:
            next_due = compute_initial_balanced_due(
                conn=conn,
                frequency=req.frequency,
                days_interval=get_frequency_map(conn).get(req.frequency),
                points=req.points,
                start_mmdd=req.start_mmdd,
                end_mmdd=req.end_mmdd,
            ).isoformat()
        except HTTPException:
            conn.close()
            raise
    cur = conn.execute(
        "INSERT INTO tasks(title, zone, frequency, start_mmdd, end_mmdd, points, child_bonus, icon, is_constrained, next_due, active) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)",
        (req.title.strip(), req.zone, req.frequency, req.start_mmdd, req.end_mmdd, req.points, req.child_bonus, icon, req.is_constrained, next_due),
    )
    conn.commit()
    row = conn.execute("SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
    conn.close()
    return dict(row)


@app.put("/api/tasks/{task_id}")
def update_task(task_id: int, req: TaskUpdate, user: sqlite3.Row = Depends(require_adult)) -> dict:
    conn = get_conn()
    existing = conn.execute("SELECT icon FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="Tâche introuvable")
    icon = sanitize_icon(conn, req.icon, "chore") if req.icon is not None else existing["icon"]
    conn.execute(
        "UPDATE tasks SET title = ?, zone = ?, frequency = ?, points = ?, child_bonus = ?, icon = ?, is_constrained = ?, next_due = ?, start_mmdd = ?, end_mmdd = ?, active = ? WHERE id = ?",
        (req.title.strip(), req.zone, req.frequency, req.points, req.child_bonus, icon, req.is_constrained, req.next_due, req.start_mmdd, req.end_mmdd, req.active, task_id),
    )
    conn.commit()
    conn.close()
    return {"ok": True}


@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: int, user: sqlite3.Row = Depends(require_adult)) -> dict:
    conn = get_conn()
    conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.post("/api/complete")
def complete_task(req: CompleteRequest, user: sqlite3.Row = Depends(get_current_user)) -> dict:
    conn = get_conn()
    status = "pending" if user["role"] == "enfant" else "approved"
    reviewed_by = user["id"] if status == "approved" else None
    icon = "sparkle"
    if req.is_initiative:
        if not req.custom_title or not req.custom_title.strip():
            conn.close()
            raise HTTPException(status_code=400, detail="Intitulé requis pour une initiative")
        minutes = req.minutes_spent or 15
        points = max(5, minutes)
        task_id, title, zone = None, req.custom_title.strip(), "Initiative"
    else:
        task = conn.execute("SELECT * FROM tasks WHERE id = ?", (req.task_id,)).fetchone()
        if not task:
            conn.close()
            raise HTTPException(status_code=404, detail="Tâche introuvable")
        task_id, title, zone = task["id"], task["title"], task["zone"]
        if status in ("approved", "pending"):
            today_key = datetime.now(timezone.utc).date().isoformat()
            duplicate = conn.execute(
                """
                SELECT 1 FROM completion_logs
                WHERE task_id = ?
                  AND (
                    status = 'pending'
                    OR (status = 'approved' AND substr(created_at, 1, 10) = ?)
                  )
                LIMIT 1
                """,
                (task_id, today_key),
            ).fetchone()
            if duplicate:
                conn.close()
                raise HTTPException(
                    status_code=409,
                    detail="Cette tâche a déjà été validée ou envoyée aujourd'hui",
                )
        icon = task["icon"] or "broom"
        points = int(task["points"]) + (int(task["child_bonus"]) if user["role"] == "enfant" else 0)
        minutes = 0
        if status == "approved":
            freq_row = conn.execute("SELECT days_interval, tolerance_days FROM frequencies WHERE name = ?", (task["frequency"],)).fetchone()
            interval = freq_row["days_interval"] if freq_row else 7
            tol_days = freq_row["tolerance_days"] if freq_row else None
            if interval:
                is_constr = bool(task["is_constrained"]) if "is_constrained" in task.keys() else False
                cur_due = None
                try:
                    cur_due = date.fromisoformat(str(task["next_due"])[:10])
                except Exception:
                    cur_due = None
                next_d = compute_balanced_next_due(
                    conn=conn,
                    task_id=task["id"],
                    frequency=task["frequency"],
                    days_interval=interval,
                    points=int(task["points"] or 0),
                    is_constrained=is_constr,
                    done_date=date.today(),
                    current_next_due=cur_due,
                    start_mmdd=task["start_mmdd"] or "01-01",
                    end_mmdd=task["end_mmdd"] or "12-31",
                    tolerance_days=tol_days,
                )
                conn.execute("UPDATE tasks SET next_due = ? WHERE id = ?", (next_d.isoformat(), task["id"]))
            else:
                conn.execute("UPDATE tasks SET active = 0 WHERE id = ?", (task["id"],))
    cur = conn.execute(
        "INSERT INTO completion_logs(task_id, task_title, zone, member_id, is_initiative, minutes_spent, points, status, reviewed_by, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (task_id, title, zone, user["id"], 1 if req.is_initiative else 0, minutes, points, status, reviewed_by, now_iso()),
    )
    conn.commit()
    conn.close()
    return {"id": cur.lastrowid, "title": title, "zone": zone, "icon": icon, "points": points, "status": status}


@app.post("/api/logs/{log_id}/review")
def review_log(log_id: int, action: str = Query(..., pattern="^(approve|reject)$"), user: sqlite3.Row = Depends(require_adult)) -> dict:
    conn = get_conn()
    log = conn.execute("SELECT * FROM completion_logs WHERE id = ?", (log_id,)).fetchone()
    if not log:
        conn.close()
        raise HTTPException(status_code=404, detail="Action introuvable")
    new_status = "approved" if action == "approve" else "rejected"
    conn.execute("UPDATE completion_logs SET status = ?, reviewed_by = ? WHERE id = ?", (new_status, user["id"], log_id))
    if new_status == "approved" and log["task_id"]:
        task = conn.execute("SELECT * FROM tasks WHERE id = ?", (log["task_id"],)).fetchone()
        if task:
            freq_row = conn.execute("SELECT days_interval, tolerance_days FROM frequencies WHERE name = ?", (task["frequency"],)).fetchone()
            interval = freq_row["days_interval"] if freq_row else 7
            tol_days = freq_row["tolerance_days"] if freq_row else None
            if interval:
                is_constr = bool(task["is_constrained"]) if "is_constrained" in task.keys() else False
                cur_due = None
                try:
                    cur_due = date.fromisoformat(str(task["next_due"])[:10])
                except Exception:
                    cur_due = None
                try:
                    ref_done_date = date.fromisoformat(str(log["created_at"])[:10])
                except Exception:
                    ref_done_date = date.today()
                next_d = compute_balanced_next_due(
                    conn=conn,
                    task_id=task["id"],
                    frequency=task["frequency"],
                    days_interval=interval,
                    points=int(task["points"] or 0),
                    is_constrained=is_constr,
                    done_date=ref_done_date,
                    current_next_due=cur_due,
                    start_mmdd=task["start_mmdd"] or "01-01",
                    end_mmdd=task["end_mmdd"] or "12-31",
                    tolerance_days=tol_days,
                )
                conn.execute("UPDATE tasks SET next_due = ? WHERE id = ?", (next_d.isoformat(), task["id"]))
            else:
                conn.execute("UPDATE tasks SET active = 0 WHERE id = ?", (task["id"],))
    conn.commit()
    conn.close()
    return {"ok": True, "status": new_status}


@app.delete("/api/logs/purge")
def purge_logs(admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    count = conn.execute("SELECT COUNT(*) AS c FROM completion_logs").fetchone()["c"]
    conn.execute("DELETE FROM completion_logs")
    conn.execute("DELETE FROM reward_claims")
    conn.execute("DELETE FROM monthly_target_snapshots")
    conn.commit()
    conn.close()
    return {"ok": True, "deleted": count}


@app.delete("/api/logs/{log_id}")
def delete_log(log_id: int, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    cursor = conn.execute("DELETE FROM completion_logs WHERE id = ?", (log_id,))
    if cursor.rowcount == 0:
        conn.close()
        raise HTTPException(status_code=404, detail="Action introuvable")
    conn.commit()
    conn.close()
    return {"ok": True, "deleted": 1}


@app.get("/api/planner/structural-rebalance/preview")
def structural_rebalance_preview(
    planning_filter: str = Query(default="all", pattern="^(all|today|week|next7|month|next30|quarter|year)$"),
    admin: sqlite3.Row = Depends(require_admin),
) -> dict:
    conn = get_conn()
    try:
        return compute_structural_rebalance_plan(conn, planning_filter=planning_filter)
    finally:
        conn.close()


@app.post("/api/planner/structural-rebalance/apply")
def structural_rebalance_apply(
    planning_filter: str = Query(default="all", pattern="^(all|today|week|next7|month|next30|quarter|year)$"),
    admin: sqlite3.Row = Depends(require_admin),
) -> dict:
    conn = get_conn()
    try:
        plan = compute_structural_rebalance_plan(conn, planning_filter=planning_filter)
        for change in plan["changes"]:
            conn.execute(
                "UPDATE tasks SET next_due = ? WHERE id = ? AND active = 1 AND COALESCE(is_constrained, 0) = 0",
                (change["new_due"], change["task_id"]),
            )
        conn.commit()
        return {
            "ok": True,
            "applied_count": len(plan["changes"]),
            "plan": plan,
        }
    finally:
        conn.close()


@app.get("/api/dashboard")
def dashboard(period: str = Query(default="week", pattern="^(week|month|year)$"), mine_only: bool = False, user: sqlite3.Row = Depends(get_current_user)) -> dict:
    since = period_start(period)
    pkey = format_period_key(period, date.today())
    conn = get_conn()
    breakdown = compute_potential_breakdown_for_date(conn, period, date.today())
    potential = breakdown["potential_points"]
    rows = conn.execute(
        "SELECT m.id, m.name, m.role, m.color, COALESCE(m.icon, 'memoji_1') AS icon, COALESCE(SUM(CASE WHEN l.status = 'approved' AND l.created_at >= ? THEN l.points ELSE 0 END), 0) AS score FROM members m LEFT JOIN completion_logs l ON l.member_id = m.id GROUP BY m.id ORDER BY score DESC, lower(m.name) ASC",
        (since,),
    ).fetchall()
    leaderboard = [dict(r) for r in rows]
    total_family = sum(r["score"] for r in leaderboard)
    scheduled_rewards, is_explicit_schedule = get_scheduled_rewards(conn, period, pkey)
    rewards = []
    for r in scheduled_rewards:
        target_pts = max(1, round(potential * int(r["target_percent"]) / 100)) if potential > 0 else 0
        unlocked = potential > 0 and total_family >= target_pts
        if unlocked:
            conn.execute("INSERT OR IGNORE INTO reward_claims(reward_id, period, period_key, reached_at) VALUES(?, ?, ?, ?)", (r["id"], period, pkey, now_iso()))
        progress_percent = min(100, round((total_family / target_pts) * 100)) if target_pts > 0 else 0
        rewards.append({**r, "target_points": target_pts, "potential_points": potential, "unlocked": unlocked, "progress_percent": progress_percent})
    conn.commit()
    claims = conn.execute("SELECT c.id, c.reward_id, c.period, c.period_key, c.reached_at, c.validated_at, r.label, COALESCE(r.icon, 'trophy') AS icon, r.target_percent, v.name AS validated_by FROM reward_claims c JOIN reward_thresholds r ON r.id = c.reward_id LEFT JOIN members v ON v.id = c.validated_by ORDER BY c.reached_at DESC LIMIT 30").fetchall()
    pending = conn.execute("SELECT l.*, m.name AS member_name, COALESCE(t.icon, CASE WHEN l.is_initiative = 1 THEN 'sparkle' ELSE 'broom' END) AS icon FROM completion_logs l JOIN members m ON m.id = l.member_id LEFT JOIN tasks t ON t.id = l.task_id WHERE l.status = 'pending' ORDER BY l.created_at DESC").fetchall()
    logs = conn.execute(
        f"SELECT l.*, m.name AS member_name, COALESCE(t.icon, CASE WHEN l.is_initiative = 1 THEN 'sparkle' ELSE 'broom' END) AS icon FROM completion_logs l JOIN members m ON m.id = l.member_id LEFT JOIN tasks t ON t.id = l.task_id WHERE l.created_at >= ? {'AND l.member_id = ?' if mine_only else ''} ORDER BY l.created_at DESC LIMIT 100",
        (since, user["id"]) if mine_only else (since,),
    ).fetchall()
    conn.close()
    return {
        "period": period, "period_key": pkey, "is_explicit_schedule": is_explicit_schedule, "since": since,
        "total_family": total_family, "potential_points": potential, "potential_breakdown": breakdown, "leaderboard": leaderboard,
        "rewards": rewards, "claims": [dict(c) for c in claims], "pending": [dict(p) for p in pending], "logs": [dict(l) for l in logs],
    }


def history_range_start(history_range: str, today: Optional[date] = None) -> Optional[date]:
    reference = today or date.today()
    if history_range == "all":
        return None
    if history_range == "7d":
        return reference - timedelta(days=6)
    if history_range == "30d":
        return reference - timedelta(days=29)
    if history_range in {"3m", "12m"}:
        months_back = 3 if history_range == "3m" else 12
        month_index = reference.year * 12 + reference.month - 1 - months_back
        year, month_zero_based = divmod(month_index, 12)
        month = month_zero_based + 1
        return date(year, month, min(reference.day, calendar.monthrange(year, month)[1]))
    raise ValueError(f"Unknown history range: {history_range}")


@app.get("/api/history/logs")
def history_logs(
    history_range: str = Query(default="all", pattern="^(all|7d|30d|3m|12m)$"),
    mine_only: bool = False,
    user: sqlite3.Row = Depends(get_current_user),
) -> dict:
    start_date = history_range_start(history_range)
    conditions, params = [], []
    if start_date is not None:
        conditions.append("l.created_at >= ?")
        params.append(start_date.isoformat())
    if mine_only:
        conditions.append("l.member_id = ?")
        params.append(user["id"])
    where_clause = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    conn = get_conn()
    try:
        logs = conn.execute(
            "SELECT l.*, m.name AS member_name, "
            "COALESCE(t.icon, CASE WHEN l.is_initiative = 1 THEN 'sparkle' ELSE 'broom' END) AS icon "
            "FROM completion_logs l JOIN members m ON m.id = l.member_id "
            "LEFT JOIN tasks t ON t.id = l.task_id"
            f"{where_clause} ORDER BY l.created_at DESC",
            params,
        ).fetchall()
        return {"logs": [dict(log) for log in logs]}
    finally:
        conn.close()


@app.get("/api/history/monthly")
def monthly_history(months_back: int = Query(default=6, ge=1, le=24), months_ahead: int = Query(default=24, ge=0, le=36), user: sqlite3.Row = Depends(get_current_user)) -> dict:
    conn = get_conn()
    ensure_past_month_snapshots(conn, months_back=months_back)
    conn.commit()
    members = [dict(r) for r in conn.execute("SELECT id, name, role, color, COALESCE(icon, 'memoji_1') AS icon FROM members ORDER BY lower(name) ASC, id ASC").fetchall()]
    today = date.today()
    current_ym = f"{today.year:04d}-{today.month:02d}"
    pct_bonus = get_child_bonus_potential_percent(conn)
    start_y, start_m = shift_ym(today.year, today.month, -months_back)
    score_rows = conn.execute("SELECT substr(created_at, 1, 7) AS ym, member_id, SUM(points) AS pts FROM completion_logs WHERE status = 'approved' AND created_at >= ? GROUP BY ym, member_id", (f"{start_y:04d}-{start_m:02d}-01",)).fetchall()
    scores_by_ym: dict[str, dict[int, int]] = {}
    for r in score_rows:
        scores_by_ym.setdefault(r["ym"], {})[int(r["member_id"])] = int(r["pts"])
    snap_rows = conn.execute("SELECT month_key, reward_id, potential_points, target_percent, target_points, label, is_final FROM monthly_target_snapshots ORDER BY month_key ASC, target_percent ASC, reward_id ASC").fetchall()
    snaps_by_ym: dict[str, list[dict]] = {}
    for sr in snap_rows:
        snaps_by_ym.setdefault(sr["month_key"], []).append(dict(sr))
    due_overrides: Optional[dict[int, str]] = None
    if months_ahead:
        structural_plan = compute_structural_rebalance_plan(conn)
        due_overrides = {
            int(item["task_id"]): item["new_due"]
            for item in structural_plan["schedule"]
        }
    series = []
    for offset in range(-months_back, months_ahead + 1):
        y, m = shift_ym(today.year, today.month, offset)
        ym = f"{y:04d}-{m:02d}"
        end_dt = month_end_date(y, m)
        kind = "past" if ym < current_ym else ("current" if ym == current_ym else "future")
        month_due_overrides = due_overrides if kind == "future" else None
        breakdown = compute_potential_breakdown_for_date(
            conn,
            "month",
            end_dt,
            due_overrides=month_due_overrides,
        )
        potential = breakdown["potential_points"]
        if ym <= current_ym and ym in snaps_by_ym:
            targets, snapshot_source = snaps_by_ym[ym], "snapshot"
            snap_pot = max((int(t["potential_points"]) for t in targets), default=potential)
        else:
            targets = compute_month_targets_for_date(
                conn,
                end_dt,
                due_overrides=month_due_overrides,
            )
            snapshot_source, snap_pot = ("live" if kind == "current" else "projection"), potential
        by_member = {str(mem["id"]): int(scores_by_ym.get(ym, {}).get(mem["id"], 0)) for mem in members}
        series.append({"month": ym, "kind": kind, "total": sum(by_member.values()), "by_member": by_member, "potential_points": snap_pot, "projected_total": breakdown["base_points"] if kind == "future" else None, "targets": targets, "snapshot_source": snapshot_source})
    conn.close()
    return {"members": members, "current_month": current_ym, "child_bonus_potential_percent": pct_bonus, "series": series}


@app.post("/api/history/monthly/snapshot")
def create_monthly_snapshot(month_key: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"), is_final: bool = True, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    ym = month_key or date.today().strftime("%Y-%m")
    conn = get_conn()
    capture_monthly_snapshot(conn, ym, is_final=is_final, overwrite=True)
    conn.commit()
    conn.close()
    return {"ok": True, "month_key": ym, "is_final": is_final}


@app.post("/api/claims/{claim_id}/validate")
def validate_claim(claim_id: int, user: sqlite3.Row = Depends(require_adult)) -> dict:
    conn = get_conn()
    conn.execute("UPDATE reward_claims SET validated_by = ?, validated_at = ? WHERE id = ?", (user["id"], now_iso(), claim_id))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/api/preferences")
def get_preferences(user: sqlite3.Row = Depends(get_current_user)) -> list[dict]:
    conn = get_conn()
    freq_map = get_frequency_map(conn)
    rows = conn.execute(
        """
        SELECT t.id, t.title, t.zone, t.frequency, t.points, t.child_bonus, t.start_mmdd, t.end_mmdd, t.next_due,
               COALESCE(t.icon, 'broom') AS icon, COUNT(l.id) AS done_count, COALESCE(pt.min_count, 3) AS threshold,
               CASE WHEN EXISTS (SELECT 1 FROM completion_logs cl WHERE cl.task_id = t.id AND cl.status = 'pending') THEN 1 ELSE 0 END AS pending_validation
        FROM completion_logs l JOIN tasks t ON t.id = l.task_id LEFT JOIN preference_thresholds pt ON pt.frequency = t.frequency
        WHERE l.member_id = ? AND l.status = 'approved' AND t.active = 1 GROUP BY t.id HAVING done_count >= threshold ORDER BY done_count DESC, lower(t.title) ASC
        """,
        (user["id"],),
    ).fetchall()
    conn.close()
    today = date.today()
    return [dict(r) for r in rows if is_in_validity_period(r["start_mmdd"], r["end_mmdd"], today) and is_in_frequency_period(r["next_due"], r["frequency"], freq_map, today)]


@app.get("/api/rewards")
def list_rewards(user: sqlite3.Row = Depends(require_adult)) -> list[dict]:
    conn = get_conn()
    rows = conn.execute("SELECT id, period, target_percent, label, COALESCE(icon, 'trophy') AS icon, COALESCE(is_catalog, 1) AS is_catalog FROM reward_thresholds WHERE COALESCE(is_catalog, 1) = 1 ORDER BY CASE period WHEN 'week' THEN 1 WHEN 'month' THEN 2 ELSE 3 END, lower(label) ASC, id ASC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/api/rewards")
def create_reward(req: RewardCreate, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    icon = sanitize_icon(conn, req.icon, "challenge")
    cur = conn.execute("INSERT INTO reward_thresholds(period, target_percent, label, icon, is_catalog) VALUES(?, ?, ?, ?, 1)", (req.period, req.target_percent, req.label.strip(), icon))
    conn.commit()
    conn.close()
    return {"id": cur.lastrowid, "period": req.period, "target_percent": req.target_percent, "label": req.label.strip(), "icon": icon, "is_catalog": 1}


@app.put("/api/rewards/{reward_id}")
def update_reward(reward_id: int, req: RewardUpdate, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    existing = conn.execute("SELECT icon FROM reward_thresholds WHERE id = ?", (reward_id,)).fetchone()
    if not existing:
        conn.close()
        raise HTTPException(status_code=404, detail="Challenge introuvable")
    icon = sanitize_icon(conn, req.icon, "challenge") if req.icon is not None else existing["icon"]
    conn.execute("UPDATE reward_thresholds SET period = ?, target_percent = ?, label = ?, icon = ? WHERE id = ?", (req.period, req.target_percent, req.label.strip(), icon, reward_id))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.delete("/api/rewards/{reward_id}")
def delete_reward(reward_id: int, admin: sqlite3.Row = Depends(require_admin)) -> dict:
    conn = get_conn()
    conn.execute("DELETE FROM reward_thresholds WHERE id = ?", (reward_id,))
    conn.commit()
    conn.close()
    return {"ok": True}


@app.get("/api/rewards/schedules")
def list_reward_schedules(period: str = Query(default="week", pattern="^(week|month|year)$"), years_ahead: int = Query(default=2, ge=1, le=5), user: sqlite3.Row = Depends(require_adult)) -> dict:
    conn = get_conn()
    rewards = [dict(r) for r in conn.execute("SELECT id, period, target_percent, label, COALESCE(icon, 'trophy') AS icon, COALESCE(is_catalog, 1) AS is_catalog FROM reward_thresholds WHERE period = ? AND COALESCE(is_catalog, 1) = 1 ORDER BY id ASC", (period,)).fetchall()]
    rows = conn.execute("SELECT cs.period_key, cs.reward_id, rt.label, rt.target_percent, COALESCE(rt.icon, 'trophy') AS icon, COALESCE(rt.is_catalog, 1) AS is_catalog FROM challenge_schedules cs JOIN reward_thresholds rt ON rt.id = cs.reward_id WHERE cs.period = ? ORDER BY cs.period_key ASC, rt.target_percent ASC, rt.id ASC", (period,)).fetchall()
    conn.close()
    explicit_by_key: dict[str, list[dict]] = {}
    for r in rows:
        explicit_by_key.setdefault(r["period_key"], []).append(dict(r))
    today = date.today()
    slots = build_period_slots(period, years_ahead=years_ahead, ref_date=today)
    for slot in slots:
        key = slot["period_key"]
        explicit_list = explicit_by_key.get(key, [])
        default_r = pick_default_alternating_reward(rewards, period, key)
        if explicit_list:
            slot["is_explicit"] = True
            slot["explicit_reward_ids"] = [int(x["reward_id"]) for x in explicit_list]
            slot["assignments"] = explicit_list
        else:
            slot["is_explicit"] = False
            slot["explicit_reward_ids"] = []
            slot["assignments"] = [{"reward_id": int(default_r["id"]), "label": default_r["label"], "target_percent": int(default_r["target_percent"]), "icon": default_r["icon"], "is_catalog": 1}] if default_r else []
        slot["default_reward_id"] = int(default_r["id"]) if default_r else None
        slot["assignment_count"] = len(slot["assignments"])
    return {"period": period, "years_ahead": years_ahead, "current_key": format_period_key(period, today), "rewards": rewards, "slots": slots}


@app.post("/api/rewards/schedules/custom")
def create_custom_scheduled_reward(req: CustomScheduleRewardCreate, user: sqlite3.Row = Depends(require_adult)) -> dict:
    period_key = validate_period_key(req.period, req.period_key)
    conn = get_conn()
    icon = sanitize_icon(conn, req.icon, "challenge")
    cur = conn.execute("INSERT INTO reward_thresholds(period, target_percent, label, icon, is_catalog) VALUES(?, ?, ?, ?, 0)", (req.period, req.target_percent, req.label.strip(), icon))
    reward_id = cur.lastrowid
    conn.execute("INSERT INTO challenge_schedules(reward_id, period, period_key, created_at) VALUES(?, ?, ?, ?)", (reward_id, req.period, period_key, now_iso()))
    conn.commit()
    conn.close()
    return {"ok": True, "reward_id": reward_id, "period": req.period, "period_key": period_key, "label": req.label.strip(), "target_percent": req.target_percent, "is_catalog": 0}


@app.put("/api/rewards/schedules")
def set_reward_schedule(req: ScheduleSetRequest, user: sqlite3.Row = Depends(require_adult)) -> dict:
    period_key = validate_period_key(req.period, req.period_key)
    conn = get_conn()
    valid_ids: list[int] = []
    for raw_id in req.reward_ids:
        if raw_id is None or str(raw_id).strip() == "":
            continue
        rid = int(raw_id)
        if conn.execute("SELECT 1 FROM reward_thresholds WHERE id = ? AND period = ?", (rid, req.period)).fetchone() and rid not in valid_ids:
            valid_ids.append(rid)
    conn.execute("DELETE FROM challenge_schedules WHERE period = ? AND period_key = ?", (req.period, period_key))
    now = now_iso()
    for rid in valid_ids:
        conn.execute("INSERT INTO challenge_schedules(reward_id, period, period_key, created_at) VALUES(?, ?, ?, ?)", (rid, req.period, period_key, now))
    conn.commit()
    conn.close()
    return {"ok": True, "period": req.period, "period_key": period_key, "reward_ids": valid_ids}


@app.delete("/api/rewards/schedules")
def clear_reward_schedule(period: str = Query(..., pattern="^(week|month|year)$"), period_key: str = Query(..., min_length=4, max_length=16), user: sqlite3.Row = Depends(require_adult)) -> dict:
    clean_key = validate_period_key(period, period_key)
    conn = get_conn()
    conn.execute("DELETE FROM challenge_schedules WHERE period = ? AND period_key = ?", (period, clean_key))
    conn.commit()
    conn.close()
    return {"ok": True}