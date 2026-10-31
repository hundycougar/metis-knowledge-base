#!/usr/bin/env python3
"""backup_metis_s3.py — Complete disaster recovery backup script with S3 upload and local retention.

Backs up:
1. PostgreSQL Database ('assistant' from Metis Docker container)
2. Secrets & Configs (~/.hermes/.env, personal-assistant-design/.env.production, cron/jobs.json, config.yaml)
3. Knowledge Notes Archive (~/knowledge, excluding .git)
4. Hermes Session State Database (~/.hermes/state.db using atomic SQLite backup API)

All archives are compressed, stored locally with 7-day retention, and uploaded to S3 with AES256 encryption.
"""

from __future__ import annotations

import gzip
import logging
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path

# Paths & Settings
HOME = Path.home()
HERMES_DIR = HOME / ".hermes"
BACKUP_DIR = HERMES_DIR / "backups" / "metis"
LOG_DIR = HERMES_DIR / "logs"
LOG_FILE = LOG_DIR / "backup.log"
KNOWLEDGE_DIR = HOME / "knowledge"
METIS_REPO = HOME / "personal-assistant-design"

# Load ~/.hermes/.env into os.environ if present
_ENV_FILE = HERMES_DIR / ".env"
if _ENV_FILE.exists():
    for line in _ENV_FILE.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if k and k not in os.environ:
                os.environ[k] = v

S3_BUCKET = os.environ.get("METIS_BACKUP_S3_BUCKET", "hermesbackup-339712848648-us-east-2-an")
S3_PREFIX = os.environ.get("METIS_BACKUP_S3_PREFIX", "backups").strip("/")
AWS_REGION = os.environ.get("AWS_DEFAULT_REGION", "us-east-2")
RETENTION_DAYS = int(os.environ.get("BACKUP_RETENTION_DAYS", "7"))

POSTGRES_CONTAINER = "personal-assistant-design-postgres-1"
POSTGRES_USER = "assistant"
POSTGRES_DB = "assistant"

# Logging setup
LOG_DIR.mkdir(parents=True, exist_ok=True)
BACKUP_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger("metis_s3_backup")


def create_postgres_dump(dest_path: Path) -> bool:
    """Stream pg_dump from container through gzip to local file."""
    logger.info("Starting PostgreSQL dump of '%s' from container '%s'...", POSTGRES_DB, POSTGRES_CONTAINER)
    cmd = [
        "docker", "exec", "-i", POSTGRES_CONTAINER,
        "pg_dump", "-U", POSTGRES_USER, "-d", POSTGRES_DB, "--format=custom",
    ]
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        with open(dest_path, "wb") as f_out:
            with gzip.GzipFile(fileobj=f_out, mode="wb", compresslevel=9) as gz_out:
                if proc.stdout is None:
                    logger.error("Could not capture docker stdout")
                    return False
                while True:
                    chunk = proc.stdout.read(65536)
                    if not chunk:
                        break
                    gz_out.write(chunk)

        proc.wait(timeout=180)
        if proc.returncode != 0:
            err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
            logger.error("pg_dump failed with exit code %d: %s", proc.returncode, err)
            if dest_path.exists():
                dest_path.unlink()
            return False

        size_mb = dest_path.stat().st_size / (1024 * 1024)
        logger.info("PostgreSQL dump created: %s (%.2f MB)", dest_path.name, size_mb)
        return True
    except Exception as e:
        logger.error("Exception during pg_dump: %s", e)
        if dest_path.exists():
            dest_path.unlink()
        return False


def create_secrets_archive(dest_path: Path) -> bool:
    """Create a gzipped tarball of critical, gitignored secret files and configs."""
    logger.info("Archiving critical secrets and configuration files...")
    files_to_pack = [
        (HERMES_DIR / ".env", "hermes/.env"),
        (METIS_REPO / ".env.production", "personal-assistant-design/.env.production"),
        (HERMES_DIR / "cron" / "jobs.json", "hermes/cron/jobs.json"),
        (HERMES_DIR / "config.yaml", "hermes/config.yaml"),
    ]
    try:
        with tarfile.open(dest_path, "w:gz", compresslevel=9) as tar:
            for fpath, arcname in files_to_pack:
                if fpath.exists():
                    tar.add(str(fpath), arcname=arcname)
                    logger.info("  Included secret: %s", arcname)
                else:
                    logger.warning("  Optional secret file not found: %s", fpath)

        os.chmod(dest_path, 0o600)
        size_kb = dest_path.stat().st_size / 1024
        logger.info("Secrets archive created: %s (%.1f KB)", dest_path.name, size_kb)
        return True
    except Exception as e:
        logger.error("Failed to create secrets archive: %s", e)
        if dest_path.exists():
            dest_path.unlink()
        return False


def create_knowledge_archive(dest_path: Path) -> bool:
    """Create a gzipped tarball of ~/knowledge excluding .git."""
    if not KNOWLEDGE_DIR.exists():
        logger.warning("~/knowledge directory does not exist, skipping.")
        return False

    logger.info("Archiving knowledge notes from %s...", KNOWLEDGE_DIR)
    try:
        def exclude_git(tarinfo: tarfile.TarInfo) -> tarfile.TarInfo | None:
            if "/.git" in tarinfo.name or tarinfo.name.endswith("/.git"):
                return None
            return tarinfo

        with tarfile.open(dest_path, "w:gz", compresslevel=6) as tar:
            tar.add(str(KNOWLEDGE_DIR), arcname="knowledge", filter=exclude_git)

        size_kb = dest_path.stat().st_size / 1024
        logger.info("Knowledge archive created: %s (%.1f KB)", dest_path.name, size_kb)
        return True
    except Exception as e:
        logger.error("Failed to create knowledge archive: %s", e)
        if dest_path.exists():
            dest_path.unlink()
        return False


def create_hermes_state_backup(dest_path: Path) -> bool:
    """Atomically snapshot ~/.hermes/state.db using SQLite backup API, then gzip."""
    state_db = HERMES_DIR / "state.db"
    if not state_db.exists():
        logger.warning("~/.hermes/state.db does not exist, skipping.")
        return False

    logger.info("Taking atomic snapshot of Hermes state database (%s)...", state_db)
    tmp_snapshot = dest_path.with_suffix(".tmp")
    try:
        src_conn = sqlite3.connect(str(state_db))
        dst_conn = sqlite3.connect(str(tmp_snapshot))
        src_conn.backup(dst_conn)
        dst_conn.close()
        src_conn.close()

        with open(tmp_snapshot, "rb") as f_in, gzip.open(dest_path, "wb", compresslevel=6) as f_out:
            shutil.copyfileobj(f_in, f_out)

        tmp_snapshot.unlink(missing_ok=True)
        size_mb = dest_path.stat().st_size / (1024 * 1024)
        logger.info("Hermes state backup created: %s (%.2f MB)", dest_path.name, size_mb)
        return True
    except Exception as e:
        logger.error("Failed to backup Hermes state.db: %s", e)
        if tmp_snapshot.exists():
            tmp_snapshot.unlink()
        if dest_path.exists():
            dest_path.unlink()
        return False


def upload_to_s3(file_path: Path, s3_key: str) -> bool:
    """Upload backup file to AWS S3 using boto3."""
    try:
        import boto3
    except ImportError:
        logger.error("boto3 is not installed. Install boto3 or run with uv run --with boto3.")
        return False

    logger.info("Uploading %s to s3://%s/%s...", file_path.name, S3_BUCKET, s3_key)
    try:
        session = boto3.Session(region_name=AWS_REGION)
        s3 = session.client("s3")
        s3.upload_file(
            Filename=str(file_path),
            Bucket=S3_BUCKET,
            Key=s3_key,
            ExtraArgs={"ServerSideEncryption": "AES256"},
        )
        logger.info("S3 upload completed: s3://%s/%s", S3_BUCKET, s3_key)
        return True
    except Exception as e:
        logger.error("S3 upload failed for %s: %s", file_path.name, e)
        return False


def prune_old_backups(keep_days: int = 7) -> None:
    """Delete local backups older than keep_days across all backup patterns."""
    now = datetime.now(timezone.utc)
    patterns = ["postgres-*.dump.gz", "secrets-*.tar.gz", "knowledge-*.tar.gz", "hermes-state-*.db.gz"]
    for pattern in patterns:
        for p in BACKUP_DIR.glob(pattern):
            try:
                mtime = datetime.fromtimestamp(p.stat().st_mtime, timezone.utc)
                age_days = (now - mtime).total_seconds() / 86400
                if age_days > keep_days:
                    logger.info("Pruning old local backup: %s (%.1f days old)", p.name, age_days)
                    p.unlink()
            except Exception as e:
                logger.warning("Failed to check/prune %s: %s", p.name, e)


def main() -> int:
    now_utc = datetime.now(timezone.utc)
    timestamp = now_utc.strftime("%Y%m%dT%H%M%SZ")

    logger.info("=== Starting Complete Metis & Hermes Backup [%s] ===", timestamp)

    artifacts: list[tuple[str, Path, str]] = []  # (label, local_path, s3_key)

    # 1. PostgreSQL Database Dump
    pg_file = BACKUP_DIR / f"postgres-{timestamp}.dump.gz"
    if create_postgres_dump(pg_file):
        artifacts.append(("PostgreSQL DB", pg_file, f"{S3_PREFIX}/postgres/{pg_file.name}"))

    # 2. Secrets & Configs Archive
    secrets_file = BACKUP_DIR / f"secrets-{timestamp}.tar.gz"
    if create_secrets_archive(secrets_file):
        artifacts.append(("Secrets & Configs", secrets_file, f"{S3_PREFIX}/secrets/{secrets_file.name}"))

    # 3. Knowledge Notes Archive
    knowledge_file = BACKUP_DIR / f"knowledge-{timestamp}.tar.gz"
    if create_knowledge_archive(knowledge_file):
        artifacts.append(("Knowledge Notes", knowledge_file, f"{S3_PREFIX}/knowledge/{knowledge_file.name}"))

    # 4. Hermes State Database
    state_file = BACKUP_DIR / f"hermes-state-{timestamp}.db.gz"
    if create_hermes_state_backup(state_file):
        artifacts.append(("Hermes State DB", state_file, f"{S3_PREFIX}/hermes-state/{state_file.name}"))

    # Upload all artifacts to S3
    all_s3_ok = True
    for label, local_path, s3_key in artifacts:
        ok = upload_to_s3(local_path, s3_key)
        if not ok:
            all_s3_ok = False

    # Prune local rolling copies
    prune_old_backups(RETENTION_DAYS)

    if all_s3_ok and len(artifacts) > 0:
        logger.info("=== Complete backup successful (%d artifacts uploaded to S3) ===", len(artifacts))
        print(f"✅ Complete backup successful: {len(artifacts)} artifacts uploaded to s3://{S3_BUCKET}/{S3_PREFIX}/")
        return 0
    else:
        logger.error("=== Backup completed with one or more S3 upload errors ===")
        print(f"⚠️ Backups saved locally, but one or more S3 uploads encountered issues. Check {LOG_FILE}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
