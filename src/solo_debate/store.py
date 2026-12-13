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

    def append_event(self, debate_id: str, event: str, **fields) -> None:
        record = {"event": event, "at": datetime.now(timezone.utc).isoformat(), **fields}
        path = self._events(debate_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def load_topics() -> list[dict]:
    return json.loads((DATA_DIR / "topics.json").read_text(encoding="utf-8"))["topics"]


def load_personas() -> dict:
    return json.loads((DATA_DIR / "personas.json").read_text(encoding="utf-8"))
