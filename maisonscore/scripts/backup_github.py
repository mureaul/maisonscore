import argparse
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Sauvegarde du code source MaisonScore vers GitHub")
    parser.add_argument("--source-dir", required=True, type=Path)
    parser.add_argument("--repo-url", required=True)
    parser.add_argument("--branch", default="main")
    parser.add_argument("--folder", default="maisonscore")
    parser.add_argument("--local-dir", required=True, type=Path)
    parser.add_argument("--version", default="19.0.0")
    parser.add_argument("--token-env", default="GITHUB_TOKEN")
    args = parser.parse_args()

    token = os.environ.get(args.token_env, "").strip()
    url = args.repo_url.strip()
    if token and url.startswith("https://") and "@" not in url.split("/", 3)[2]:
        url = f"https://x-access-token:{token}@{url[len('https://'):]}"

    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    local_dir = args.local_dir.resolve()

    def git(*cmd: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *cmd], cwd=str(local_dir), env=env, capture_output=True, text=True, check=False)

    if not (local_dir / ".git").exists():
        local_dir.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "--branch", args.branch, url, str(local_dir)], env=env, check=True)
    else:
        git("remote", "set-url", "origin", url)
        git("fetch", "origin", args.branch)
        git("checkout", "-B", args.branch, f"origin/{args.branch}")

    dest = local_dir / args.folder.strip("/")
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)

    excluded = {"data", "__pycache__", ".git", ".venv", "venv", ".pytest_cache"}
    for item in args.source_dir.iterdir():
        if item.name in excluded:
            continue
        if item.is_dir():
            shutil.copytree(item, dest / item.name, ignore=shutil.ignore_patterns(*excluded, "*.pyc", "*.db*"))
        elif item.suffix.lower() not in {".db", ".db-wal", ".db-shm", ".pyc"}:
            shutil.copy2(item, dest / item.name)

    (dest / "manifest.json").write_text(
        json.dumps({"app": "MaisonScore", "version": args.version, "exported_at": datetime.now(timezone.utc).isoformat()}, indent=2),
        encoding="utf-8",
    )

    git("config", "user.name", "MaisonScore Backup")
    git("config", "user.email", "backup@maisonscore.local")
    git("add", "-A")
    if git("status", "--porcelain").stdout.strip():
        git("commit", "-m", f"chore(backup): MaisonScore v{args.version}")
        res = git("push", "-u", "origin", args.branch)
        if res.returncode != 0:
            raise RuntimeError(res.stderr or res.stdout)
    print(json.dumps({"ok": True, "version": args.version, "folder": args.folder}))


if __name__ == "__main__":
    main()