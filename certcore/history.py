"""Undo / redo history based on snapshots of the text boxes."""
from __future__ import annotations

import time
from typing import Any

Snapshot = dict[str, Any]


class History:
    def __init__(self, limit: int = 200) -> None:
        self.limit = limit
        self.undo_stack: list[Snapshot] = []
        self.redo_stack: list[Snapshot] = []
        self._last_key: str | None = None
        self._last_time = 0.0

    def push(self, snapshot: Snapshot, key: str | None = None, coalesce_seconds: float = 1.2) -> None:
        """Record the state *before* a change. Rapid changes with the same key are merged into one step."""
        now = time.monotonic()
        if key is not None and key == self._last_key and now - self._last_time < coalesce_seconds:
            self._last_time = now
            return
        self.undo_stack.append(snapshot)
        if len(self.undo_stack) > self.limit:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self._last_key = key
        self._last_time = now

    def break_chain(self) -> None:
        self._last_key = None

    def undo(self, current: Snapshot) -> Snapshot | None:
        if not self.undo_stack:
            return None
        self.redo_stack.append(current)
        self._last_key = None
        return self.undo_stack.pop()

    def redo(self, current: Snapshot) -> Snapshot | None:
        if not self.redo_stack:
            return None
        self.undo_stack.append(current)
        self._last_key = None
        return self.redo_stack.pop()

    def clear(self) -> None:
        self.undo_stack.clear()
        self.redo_stack.clear()
        self._last_key = None

    @property
    def can_undo(self) -> bool:
        return bool(self.undo_stack)

    @property
    def can_redo(self) -> bool:
        return bool(self.redo_stack)
