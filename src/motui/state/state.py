"""Explicit observable state, computed values, stores, and batching."""

from __future__ import annotations

import threading
from collections.abc import Callable, Generator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import TypeVar

__all__ = ["Computed", "State", "Store", "Subscription", "batch"]

T = TypeVar("T")
Callback = Callable[[T], None]


def _equal(left: object, right: object) -> bool:
    if left is right:
        return True
    try:
        return bool(left == right)
    except Exception:
        return False


class _Batch:
    def __init__(self) -> None:
        self.pending: set[object] = set()


_current_batch: ContextVar[_Batch | None] = ContextVar("motui_state_batch", default=None)


@contextmanager
def batch() -> Generator[None, None, None]:
    """Coalesce notifications until the outermost batch exits."""
    current = _current_batch.get()
    if current is not None:
        yield
        return
    current = _Batch()
    token = _current_batch.set(current)
    try:
        yield
    finally:
        _current_batch.reset(token)
        for observable in tuple(current.pending):
            observable._flush()  # type: ignore[attr-defined]


class Subscription:
    """A disposable observable subscription."""

    __slots__ = ("_on_cancel", "active")

    def __init__(self, on_cancel: Callable[[], None]) -> None:
        self._on_cancel = on_cancel
        self.active = True

    def cancel(self) -> None:
        """Stop future notifications; idempotent."""
        if not self.active:
            return
        self.active = False
        self._on_cancel()

    def __enter__(self) -> Subscription:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.cancel()


class _Observable[T]:
    def __init__(self) -> None:
        self._subscribers: dict[int, Callback[T]] = {}
        self._next_subscriber = 0
        self._version = 0
        self._lock = threading.RLock()

    @property
    def version(self) -> int:
        return self._version

    def subscribe(self, callback: Callback[T]) -> Subscription:
        """Register ``callback`` and return a disposable subscription."""
        if not callable(callback):
            raise TypeError("state subscriber must be callable")
        with self._lock:
            token = self._next_subscriber
            self._next_subscriber += 1
            self._subscribers[token] = callback

        def cancel() -> None:
            with self._lock:
                self._subscribers.pop(token, None)

        return Subscription(cancel)

    def _bump(self) -> None:
        self._version += 1

    def _notify(self) -> None:
        current = _current_batch.get()
        if current is not None:
            current.pending.add(self)
            return
        self._flush()

    def _flush(self) -> None:
        with self._lock:
            callbacks = tuple(self._subscribers.values())
        for callback in callbacks:
            callback(self.get())  # type: ignore[attr-defined]


class State(_Observable[T]):
    """A mutable observable value."""

    def __init__(self, value: T) -> None:
        super().__init__()
        self._value = value

    def get(self) -> T:
        """Read the current value."""
        return self._value

    def set(self, value: T) -> bool:
        """Replace the value; return whether it changed."""
        with self._lock:
            if _equal(self._value, value):
                return False
            self._value = value
            self._bump()
        self._notify()
        return True

    def update(self, fn: Callable[[T], T]) -> bool:
        """Replace the value with ``fn(current)``."""
        if not callable(fn):
            raise TypeError("state update must be callable")
        return self.set(fn(self._value))


class Computed(_Observable[T]):
    """A cached value derived from explicit observable dependencies."""

    def __init__(self, fn: Callable[[], T], *dependencies: _Observable[object]) -> None:
        super().__init__()
        if not callable(fn):
            raise TypeError("computed value must be callable")
        self._fn = fn
        self._value: T
        self._has_value = False
        self._dirty = True
        self._dependency_subscriptions: list[Subscription] = []
        self._closed = False
        for dependency in dependencies:
            self._dependency_subscriptions.append(
                dependency.subscribe(self._on_dependency)
            )
        self._recompute()

    def _on_dependency(self, _value: object) -> None:
        if self._closed:
            return
        self._recompute()

    def _recompute(self) -> None:
        value = self._fn()
        changed = self._has_value and not _equal(self._value, value)
        self._value = value
        self._has_value = True
        self._dirty = False
        if changed:
            self._bump()
            self._notify()

    def get(self) -> T:
        """Read the cached value, recomputing only when dirty."""
        if self._dirty:
            self._recompute()
        return self._value

    def close(self) -> None:
        """Release dependency subscriptions."""
        if self._closed:
            return
        self._closed = True
        for subscription in self._dependency_subscriptions:
            subscription.cancel()
        self._dependency_subscriptions.clear()


class Store:
    """A named collection of states and computed values."""

    def __init__(self) -> None:
        self._states: dict[str, State[object]] = {}
        self._computed: dict[str, Computed[object]] = {}

    def add(self, name: str, state: State[T]) -> State[T]:
        """Register a state under ``name``."""
        if name in self._states or name in self._computed:
            raise ValueError(f"duplicate state name: {name!r}")
        self._states[name] = state  # type: ignore[assignment]
        return state

    def computed(
        self,
        name: str,
        fn: Callable[[], T],
        *dependencies: _Observable[object],
    ) -> Computed[T]:
        """Register a computed value under ``name``."""
        if name in self._states or name in self._computed:
            raise ValueError(f"duplicate state name: {name!r}")
        value = Computed(fn, *dependencies)
        self._computed[name] = value  # type: ignore[assignment]
        return value

    def state(self, name: str) -> State[object]:
        """Return a registered state."""
        try:
            return self._states[name]
        except KeyError:
            raise KeyError(f"no state named {name!r}") from None

    def __getitem__(self, name: str) -> State[object] | Computed[object]:
        if name in self._states:
            return self._states[name]
        if name in self._computed:
            return self._computed[name]
        raise KeyError(f"no state named {name!r}")

    def dispose(self) -> None:
        """Release all computed subscriptions."""
        for value in self._computed.values():
            value.close()
        self._computed.clear()
