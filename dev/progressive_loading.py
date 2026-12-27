"""Application load states and startup checkpoints for progressive loading (Phase 1).

This module contains the pure state model used to plan progressive startup.
It is not connected to the current startup path yet.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Dict, List, Optional


class ApplicationLoadState(str, Enum):
    NOT_LOADED = "not_loaded"
    QUEUED = "queued"
    LOADING = "loading"
    READY = "ready"
    FAILED = "failed"


class LoadPriority(int, Enum):
    FOREGROUND = 0
    FIRST = 1
    BACKGROUND = 2


STARTUP_CHECKPOINTS = ("T0", "T1", "T2", "T3")


def checkpoint_timing_operation(checkpoint: str) -> str:
    """Return the fixed privacy-safe timing operation name for a checkpoint."""
    if checkpoint not in STARTUP_CHECKPOINTS:
        raise ValueError("Unknown startup checkpoint: {}".format(checkpoint))
    return "startup checkpoint " + checkpoint


@dataclass
class ApplicationLoadStatus:
    key: str
    state: ApplicationLoadState = ApplicationLoadState.NOT_LOADED
    generation: int = 0
    priority: LoadPriority = LoadPriority.BACKGROUND
    phase: str = ""
    error: str = ""


class ApplicationLoadingQueue:
    """Ordered, deduplicating application load queue.

    All state changes are expected on the UI thread. Generation tokens let
    callers ignore results from superseded or invalidated loads.
    """

    def __init__(self) -> None:
        self._statuses: Dict[str, ApplicationLoadStatus] = {}
        self._order: List[str] = []
        self._generation = 0

    def status(self, key: str) -> Optional[ApplicationLoadStatus]:
        return self._statuses.get(key)

    def states(self) -> Dict[str, ApplicationLoadState]:
        return {key: status.state for key, status in self._statuses.items()}

    def pending_keys(self) -> List[str]:
        return [
            key for key in self._order
            if self._statuses[key].state in (
                ApplicationLoadState.QUEUED, ApplicationLoadState.LOADING,
            )
        ]

    def queued_keys(self) -> List[str]:
        return [
            key for key in self._order
            if self._statuses[key].state is ApplicationLoadState.QUEUED
        ]

    def is_idle(self) -> bool:
        return not self.pending_keys()

    def _insert(self, status: ApplicationLoadStatus) -> None:
        position = len(self._order)
        for index, key in enumerate(self._order):
            if self._statuses[key].priority > status.priority:
                position = index
                break
        self._order.insert(position, status.key)

    def _next_generation(self) -> int:
        self._generation += 1
        return self._generation

    def enqueue(
        self, key: str, priority: LoadPriority = LoadPriority.BACKGROUND,
        *, retry: bool = False,
    ) -> ApplicationLoadStatus:
        if not isinstance(key, str) or not key:
            raise ValueError("A non-empty application key is required.")
        priority = LoadPriority(priority)
        existing = self._statuses.get(key)
        if existing is not None:
            if existing.state in (
                ApplicationLoadState.QUEUED, ApplicationLoadState.LOADING,
                ApplicationLoadState.READY,
            ):
                return existing
            if existing.state is ApplicationLoadState.FAILED and not retry:
                return existing
            if key in self._order:
                self._order.remove(key)
        status = ApplicationLoadStatus(
            key=key,
            state=ApplicationLoadState.QUEUED,
            generation=self._next_generation(),
            priority=priority,
        )
        self._statuses[key] = status
        self._insert(status)
        return status

    def promote(self, key: str) -> bool:
        """Raise a queued job to foreground priority. Running jobs keep running."""
        status = self._statuses.get(key)
        if status is None:
            return False
        if status.state is ApplicationLoadState.LOADING:
            status.priority = LoadPriority.FOREGROUND
            return False
        if status.state is not ApplicationLoadState.QUEUED:
            return False
        status.priority = LoadPriority.FOREGROUND
        self._order.remove(key)
        self._insert(status)
        return True

    def set_phase(self, key: str, phase: str) -> bool:
        status = self._statuses.get(key)
        if status is None or status.state not in (
            ApplicationLoadState.QUEUED, ApplicationLoadState.LOADING,
        ):
            return False
        status.phase = str(phase)
        return True

    def begin(self, key: str) -> Optional[ApplicationLoadStatus]:
        """Start one specific queued application."""
        status = self._statuses.get(key)
        if status is None or status.state is not ApplicationLoadState.QUEUED:
            return None
        status.state = ApplicationLoadState.LOADING
        status.phase = ""
        status.error = ""
        return status

    def start_next(self) -> Optional[ApplicationLoadStatus]:
        for key in self._order:
            status = self._statuses[key]
            if status.state is ApplicationLoadState.QUEUED:
                status.state = ApplicationLoadState.LOADING
                status.error = ""
                return status
        return None

    def _current(self, key: str, generation: int) -> Optional[ApplicationLoadStatus]:
        status = self._statuses.get(key)
        if status is None or status.state is not ApplicationLoadState.LOADING:
            return None
        if status.generation != generation:
            return None
        return status

    def mark_ready(self, key: str, generation: int) -> bool:
        status = self._current(key, generation)
        if status is None:
            return False
        status.state = ApplicationLoadState.READY
        status.phase = ""
        status.error = ""
        if key in self._order:
            self._order.remove(key)
        return True

    def mark_failed(self, key: str, generation: int, error: str = "") -> bool:
        status = self._current(key, generation)
        if status is None:
            return False
        status.state = ApplicationLoadState.FAILED
        status.phase = ""
        status.error = str(error)
        if key in self._order:
            self._order.remove(key)
        return True

    def invalidate(self, key: str) -> bool:
        """Cancel pending work and reset the entry; stale results are ignored.

        Returns True when an active (queued or loading) job was cancelled.
        """
        status = self._statuses.get(key)
        if status is None:
            return False
        cancelled = status.state in (
            ApplicationLoadState.QUEUED, ApplicationLoadState.LOADING,
        )
        if key in self._order:
            self._order.remove(key)
        self._statuses[key] = ApplicationLoadStatus(
            key=key,
            state=ApplicationLoadState.NOT_LOADED,
            generation=self._next_generation(),
        )
        return cancelled
