"""Observable state, computed values, stores, and batching."""

from __future__ import annotations

import pytest

from motui.state import Computed, State, Store, batch


def test_state_notifies_only_on_effective_changes() -> None:
    state = State(1)
    seen: list[int] = []
    subscription = state.subscribe(seen.append)
    assert state.set(1) is False
    assert state.set(2) is True
    assert seen == [2]
    assert state.version == 1
    subscription.cancel()
    state.set(3)
    assert seen == [2]


def test_update_and_subscription_context_manager() -> None:
    state = State(2)
    with state.subscribe(lambda value: None):
        assert state.update(lambda value: value * 2) is True
    assert state.get() == 4


def test_computed_tracks_explicit_dependencies() -> None:
    left = State(2)
    right = State(3)
    total = Computed(lambda: left.get() + right.get(), left, right)
    assert total.get() == 5
    left.set(4)
    assert total.get() == 7
    assert total.version == 1
    total.close()


def test_batch_coalesces_notifications() -> None:
    state = State(0)
    seen: list[int] = []
    state.subscribe(seen.append)
    with batch():
        state.set(1)
        state.set(2)
        state.set(3)
    assert seen == [3]


def test_nested_batch_flushes_once() -> None:
    state = State(0)
    seen: list[int] = []
    state.subscribe(seen.append)
    with batch():
        state.set(1)
        with batch():
            state.set(2)
    assert seen == [2]


def test_store_registers_and_disposes_values() -> None:
    store = Store()
    count = store.add("count", State(1))
    double = store.computed("double", lambda: count.get() * 2, count)
    assert store["count"] is count
    assert store["double"] is double
    assert double.get() == 2
    with pytest.raises(ValueError):
        store.add("count", State(2))
    with pytest.raises(KeyError):
        store["missing"]
    store.dispose()
    count.set(3)
    assert double.get() == 2
