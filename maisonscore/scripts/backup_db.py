import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def backup_and_purge(db_path: Path, backup_dir: Path, keep_count: int) -> dict:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dst_file = backup_dir / f"maisonscore_{stamp}.db"

    src = sqlite3.connect(str(db_path), timeout=30.0)
    dst = sqlite3.connect(str(dst_file))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    files = sorted(backup_dir.glob("maisonscore_*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    deleted = []
    for old in files[max(1, keep_count):]:
        old.unlink()
        deleted.append(old.name)

    return {"file": str(dst_file), "deleted": deleted, "kept": len(files[:max(1, keep_count)])}


def main() -> None:
    parser = argparse.ArgumentParser(description="Sauvegarde SQLite MaisonScore + purge")
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--path", required=True, type=Path)
    parser.add_argument("--keep", default=14, type=int)
    args = parser.parse_args()
    res = backup_and_purge(args.db, args.path, args.keep)
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()