"""H-02: debate store. Snapshot JSON is the source of truth; events are an append-only log."""

from __future__ import annotations

import json
import os
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .config import DATA_DIR, runs_dir
from .contracts import DebateSession


class StoreError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class DebateStore:
    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root else runs_dir() / "debates"

    def _snapshot(self, debate_id: str) -> Path:
        return self.root / f"{debate_id}.json"

    def _events(self, debate_id: str) -> Path:
        return self.root / f"{debate_id}.events.jsonl"

    @contextmanager
    def _lock_snapshot(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        # Keep a stable lock file since the snapshot itself is replaced on each save.
        with path.with_suffix(".lock").open("a+b") as lock:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl

                fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            yield

    def _write_atomic(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def create(self, session: DebateSession) -> None:
        path = self._snapshot(session.debate_id)
        try:
            with self._lock_snapshot(path):
                if path.exists():
                    raise StoreError("DEBATE_EXISTS")
                self._write_atomic(path, session.model_dump_json(indent=2))
        except OSError as e:
            raise StoreError("STORE_WRITE_FAILED") from e

    def load(self, debate_id: str) -> DebateSession | None:
        path = self._snapshot(debate_id)
        if not path.exists():
            return None
        return DebateSession.model_validate_json(path.read_text(encoding="utf-8"))

    def save(self, session: DebateSession, *, expected_version: int) -> None:
        """Write a session whose version was bumped from expected_version."""
        path = self._snapshot(session.debate_id)
        try:
            with self._lock_snapshot(path):
                current = self.load(session.debate_id)
                if current is None:
                    raise StoreError("DEBATE_NOT_FOUND")
                if current.version != expected_version:
                    raise StoreError("STALE_STATE")
                self._write_atomic(path, session.model_dump_json(indent=2))
        except OSError as e:
            raise StoreError("STORE_WRITE_FAILED") from e

    def list_owned(self, owner: str) -> list[DebateSession]:
        if not self.root.exists():
            return []
        sessions = (DebateSession.model_validate_json(p.read_text(encoding="utf-8"))
                    for p in self.root.glob("dbt_*.json"))
        return sorted((x for x in sessions if x.owner == owner), key=lambda x: x.created_at)

    def append_event(self, debate_id: str, event: str, **fields) -> None:
        record = {"event": event, "at": datetime.now(timezone.utc).isoformat(), **fields}
        path = self._events(debate_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


class PgDebateStore:
    """Same interface as DebateStore, backed by Postgres (e.g. Supabase) so records survive app restarts.
    The version check runs inside one UPDATE, so concurrent saves still get STALE_STATE."""

    SCHEMA = """
    create table if not exists debates (
        debate_id text primary key,
        owner text,
        version integer not null,
        created_at timestamptz not null,
        data jsonb not null
    );
    create index if not exists debates_owner_created on debates (owner, created_at);
    create table if not exists debate_events (
        id bigserial primary key,
        debate_id text not null,
        event text not null,
        at timestamptz not null default now(),
        fields jsonb not null
    );
    """

    def __init__(self, url: str):
        self.url = url
        with self._conn() as c:
            c.execute(self.SCHEMA)

    def _conn(self):
        import psycopg

        # shortcut: one connection per call (~1 round trip each); add a pool if latency matters.
        # prepare_threshold=None keeps it working behind Supabase's transaction pooler.
        return psycopg.connect(self.url, autocommit=True, prepare_threshold=None)

    def _run(self, sql: str, params: tuple):
        import psycopg

        try:
            with self._conn() as c:
                cur = c.execute(sql, params)
                return cur.rowcount, (cur.fetchall() if cur.description else [])
        except psycopg.Error as e:
            raise StoreError("STORE_WRITE_FAILED") from e

    def create(self, session: DebateSession) -> None:
        n, _ = self._run("insert into debates (debate_id, owner, version, created_at, data) values (%s, %s, %s, %s, %s)"
                         " on conflict (debate_id) do nothing",
                         (session.debate_id, session.owner, session.version, session.created_at,
                          session.model_dump_json()))
        if n == 0:
            raise StoreError("DEBATE_EXISTS")

    def load(self, debate_id: str) -> DebateSession | None:
        _, rows = self._run("select data from debates where debate_id = %s", (debate_id,))
        return DebateSession.model_validate(rows[0][0]) if rows else None

    def save(self, session: DebateSession, *, expected_version: int) -> None:
        n, _ = self._run("update debates set data = %s, version = %s where debate_id = %s and version = %s",
                         (session.model_dump_json(), session.version, session.debate_id, expected_version))
        if n == 0:
            raise StoreError("STALE_STATE" if self.load(session.debate_id) else "DEBATE_NOT_FOUND")

    def append_event(self, debate_id: str, event: str, **fields) -> None:
        self._run("insert into debate_events (debate_id, event, fields) values (%s, %s, %s)",
                  (debate_id, event, json.dumps(fields, ensure_ascii=False, default=str)))

    def list_owned(self, owner: str) -> list[DebateSession]:
        _, rows = self._run("select data from debates where owner = %s order by created_at", (owner,))
        return [DebateSession.model_validate(r[0]) for r in rows]


def make_store():
    """Postgres when DATABASE_URL is set (Streamlit Cloud passes top-level secrets as env vars), else local files."""
    url = os.environ.get("DATABASE_URL")
    return PgDebateStore(url) if url else DebateStore()


def load_topics() -> list[dict]:
    return json.loads((DATA_DIR / "topics.json").read_text(encoding="utf-8"))["topics"]


def load_personas() -> dict:
    return json.loads((DATA_DIR / "personas.json").read_text(encoding="utf-8"))
