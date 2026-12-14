"""
amenaExim - database backup and restore.
"""
import logging
from datetime import date, datetime
from pathlib import Path

from core import config
from core.database import validate_backup_file

log = logging.getLogger("amenaExim.backup")


def default_backup_filename() -> str:
    return f"{config.APP_NAME}_Backup_{date.today():%Y-%m-%d}.db"


def create_backup(db, dest) -> Path:
    """User-requested backup to a chosen file (SQLite online backup API)."""
    dest = Path(dest)
    if dest.suffix.lower() != ".db":
        dest = dest.with_suffix(".db")
    return db.backup_to(dest)


def safety_backup(db, reason: str = "PreRestore") -> Path:
    """Automatic copy into %LOCALAPPDATA%\\amenaExim\\auto_backups."""
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    dest = config.get_auto_backup_dir() / f"{config.APP_NAME}_{reason}_{stamp}.db"
    return db.backup_to(dest)


def restore_backup(db, source) -> dict:
    """Validate `source`, save a safety copy of the current data, then restore.

    Returns {"customers", "sales", "total", "safety_copy"}.
    Raises database.ValidationError if the file is not a valid backup; in that
    case nothing is changed.
    """
    source = Path(source)
    validate_backup_file(source)                  # 1. refuse invalid files
    if source.resolve() == db.path.resolve():
        from core.database import ValidationError
        raise ValidationError("This is the live database itself. Choose a backup file instead.")
    safety = safety_backup(db, "PreRestore")      # 2. protect current data
    info = db.restore_from(source)                # 3. restore via backup API
    db.new_data_epoch()                           # 4. the phone refreshes its copy at the next sync
    info["safety_copy"] = str(safety)
    return info


def _prune(folder, pattern, keep):
    files = sorted(folder.glob(pattern), key=lambda p: p.name)
    for old in files[:-keep] if keep > 0 else files:
        try:
            old.unlink()
        except OSError as exc:
            log.warning("Could not remove old auto backup %s: %s", old, exc)


def auto_backup(db, reason="Startup", force=False) -> Path | None:
    """Automatic copy into the Backups folder on start-up and on exit.

    Skipped when nothing changed since the newest automatic copy (unless force).
    Only the newest config.AUTO_BACKUPS_TO_KEEP automatic copies are kept;
    copies made before a restore or an upgrade are kept separately.
    """
    folder = config.get_auto_backup_dir()
    if db.stats()["sales"] == 0 and not force:
        return None
    autos = sorted(folder.glob(f"{config.APP_NAME}_Auto_*.db"), key=lambda p: p.name)
    if autos and not force:
        try:
            newest = autos[-1]
            if newest.stat().st_mtime >= db.path.stat().st_mtime:
                return None          # database not modified since the last copy
        except OSError:
            pass
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    made = db.backup_to(folder / f"{config.APP_NAME}_Auto_{stamp}_{reason}.db")
    _prune(folder, f"{config.APP_NAME}_Auto_*.db", config.AUTO_BACKUPS_TO_KEEP)
    _prune(folder, f"{config.APP_NAME}_PreRestore_*.db", config.AUTO_BACKUPS_TO_KEEP)
    return made


def daily_auto_backup(db) -> Path | None:
    """Kept for compatibility: start-up copy."""
    return auto_backup(db, "Startup")


def clear_open_files():
    """Remove temporary copies of attachments opened in an earlier session."""
    folder = config.get_open_files_dir()
    for f in folder.glob("*"):
        try:
            f.unlink()
        except OSError:
            pass
