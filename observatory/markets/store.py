"""Separate SQLite storage and request accounting for the market study."""

import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from ..models import utc_text

APPLICATION_ID = 1296256843


class BudgetExhausted(Exception):
    pass


class MarketsStore:
    def __init__(self, path):
        self.path = Path(path).resolve()

    def initialize(self):
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        try:
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            if self.path.stat().st_size:
                uri = f"{self.path.as_uri()}?mode=ro&immutable=1"
                with closing(sqlite3.connect(uri, uri=True)) as connection:
                    app_id = connection.execute("PRAGMA application_id").fetchone()[0]
                if app_id != APPLICATION_ID:
                    raise ValueError("OBS_MARKETS_DB_PATH must refer to a dedicated markets database")
        else:
            os.close(descriptor)
        with self.transaction(write=True) as connection:
            connection.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))

    @contextmanager
    def transaction(self, *, write=False):
        uri = f"{self.path.as_uri()}?mode={'rw' if write else 'ro'}"
        with closing(sqlite3.connect(uri, uri=True)) as connection, connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys=ON")
            if write:
                connection.execute("BEGIN IMMEDIATE")
            yield connection

    def usage(self, provider, batch, utc_day):
        with self.transaction() as connection:
            return self._usage(connection, provider, batch, utc_day)

    @staticmethod
    def _usage(connection, provider, batch, utc_day):
        day_count = connection.execute(
            "SELECT count(*) FROM api_attempts WHERE provider = ? AND utc_day = ?",
            (provider, utc_day),
        ).fetchone()[0]
        batch_count = connection.execute(
            "SELECT count(*) FROM api_attempts WHERE provider = ? AND batch = ?",
            (provider, batch),
        ).fetchone()[0]
        return day_count, batch_count

    def reserve(self, provider, batch, request_key, now, *, daily_cap, batch_cap):
        started_at = utc_text(now)
        day = started_at[:10]
        with self.transaction(write=True) as connection:
            latest = connection.execute(
                "SELECT 1 FROM api_attempts WHERE provider = ? AND request_key = ? LIMIT 1",
                (provider, request_key),
            ).fetchone()
            if latest is not None:
                return None
            if (provider == "gnews" and connection.execute(
                """SELECT 1 FROM api_attempts WHERE provider = ? AND utc_day = ?
                   AND error IN ('HTTP 403', 'HTTP 429', 'Plan restrictions') LIMIT 1""",
                (provider, day),
            ).fetchone()):
                raise BudgetExhausted("GNews collection stopped for this UTC day after a quota or plan error")
            day_count, batch_count = self._usage(connection, provider, batch, day)
            if day_count >= daily_cap or batch_count >= batch_cap:
                raise BudgetExhausted(f"{provider}: daily or batch request limit reached")
            cursor = connection.execute(
                """INSERT INTO api_attempts (provider, batch, request_key, utc_day, started_at, status)
                   VALUES (?, ?, ?, ?, ?, 'reserved')""",
                (provider, batch, request_key, day, started_at),
            )
            return cursor.lastrowid

    def reserve_retry(self, provider, batch, request_key, now, *, daily_cap, batch_cap, retries=3):
        """Like reserve, but allows a few new attempts after failed ones for the same request."""
        pattern = request_key.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "#%"
        with self.transaction() as connection:
            # A request first made without retries (plain key) counts as one of the attempts.
            rows = connection.execute(
                """SELECT status FROM api_attempts WHERE provider = ?
                   AND (request_key = ? OR request_key LIKE ? ESCAPE '\\')""",
                (provider, request_key, pattern),
            ).fetchall()
        if any(row["status"] != "failed" for row in rows) or len(rows) >= retries:
            return None
        return self.reserve(provider, batch, f"{request_key}#{len(rows) + 1}", now,
                            daily_cap=daily_cap, batch_cap=batch_cap)

    @staticmethod
    def finish(connection, attempt_id, now, error=None):
        connection.execute(
            "UPDATE api_attempts SET finished_at = ?, status = ?, error = ? WHERE id = ?",
            (utc_text(now), "failed" if error else "ok", error, attempt_id),
        )

    def period(self):
        with self.transaction() as connection:
            return connection.execute("SELECT * FROM study_period").fetchone()
