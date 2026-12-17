"""Take a consistent copy of the database, also while the app is running.

    manage.py backup_db                                  # → <database folder>/backups/db-<time>.sqlite3
    manage.py backup_db --keep 14                        # … and keep only the 14 newest
    manage.py backup_db --label pre-migrate --if-pending-migrations --keep 5

Uses SQLite's backup API, so the copy is complete and consistent even with the app writing
(simply copying db.sqlite3 is not: the app runs in WAL mode). The copy is checked, then moved
into place, so a half-written file never looks like a backup. Copies contain everything, the
editors' two-factor secrets included: keep copies made elsewhere encrypted.

In production, run it nightly as a Coolify scheduled task in the backend container, and copy
the backups folder off the server (see README.md). The container also takes a copy before
applying new migrations.
"""

import datetime as dt
import os
import sqlite3
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


class Command(BaseCommand):
    help = "Write a consistent copy of the SQLite database to a backups folder."
    requires_system_checks = []  # they would open (and so create) a missing database

    def add_arguments(self, parser):
        parser.add_argument("--dir", help="Folder for the copies (default: 'backups' next to the database).")
        parser.add_argument("--label", default="db", help="Start of the file name (default 'db').")
        parser.add_argument("--keep", type=int, default=0,
                            help="Keep only this many copies with this label, deleting older ones (0: keep all).")
        parser.add_argument("--if-pending-migrations", action="store_true",
                            help="Only if there are migrations not applied yet (used before migrating).")

    def handle(self, *args, dir=None, label="db", keep=0, if_pending_migrations=False, **options):
        source = Path(settings.DATABASES["default"]["NAME"])
        if not source.exists():
            self.stdout.write("No database yet: nothing to back up.")
            return
        if if_pending_migrations and not self._pending_migrations():
            return

        folder = Path(dir) if dir else source.parent / "backups"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%d-%H%M%S")
        target = folder / f"{label}-{stamp}.sqlite3"
        partial = target.with_suffix(".partial")

        connection.ensure_connection()
        copy = sqlite3.connect(partial)
        try:
            connection.connection.backup(copy)
            check = copy.execute("PRAGMA quick_check").fetchone()[0]
        finally:
            copy.close()
        if check != "ok":
            partial.unlink(missing_ok=True)
            raise CommandError(f"The copy failed its integrity check ({check}); nothing was kept.")
        os.chmod(partial, 0o600)
        partial.replace(target)
        self.stdout.write(f"Backed up to {target} ({target.stat().st_size // 1024} KB).")

        if keep > 0:
            copies = sorted(folder.glob(f"{label}-*.sqlite3"))
            for old in copies[:-keep]:
                old.unlink()
                self.stdout.write(f"Removed old backup {old.name}.")

    @staticmethod
    def _pending_migrations() -> bool:
        executor = MigrationExecutor(connection)
        return bool(executor.migration_plan(executor.loader.graph.leaf_nodes()))
