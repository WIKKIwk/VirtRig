"""Isolated, observable per-device state management."""

from __future__ import annotations

import copy
from typing import Any

from virtrig.events import EventBus


class DeviceStateStore:
    """Key-value state store for a virtual device with snapshots, reset, and events."""

    def __init__(
        self,
        device_id: str,
        initial_state: dict[str, Any] | None = None,
        event_bus: EventBus | None = None,
    ) -> None:
        self._device_id = device_id
        self._initial: dict[str, Any] = copy.deepcopy(initial_state or {})
        self._state: dict[str, Any] = copy.deepcopy(self._initial)
        self._event_bus = event_bus

    @property
    def device_id(self) -> str:
        return self._device_id

    def get(self, key: str, default: Any = None) -> Any:
        return self._state.get(key, default)

    def set(self, key: str, value: Any, *, source: str = "device") -> None:
        old_value = self._state.get(key)
        self._state[key] = copy.deepcopy(value)
        if self._event_bus is not None:
            self._event_bus.emit(
                "state.changed",
                device_id=self._device_id,
                data={"key": key, "old": old_value, "new": value, "source": source},
            )

    def update(self, values: dict[str, Any], *, source: str = "device") -> None:
        for key, value in values.items():
            self.set(key, value, source=source)

    def increment(self, key: str, delta: int | float = 1, *, source: str = "device") -> int | float:
        current = self._state.get(key, 0)
        if not isinstance(current, (int, float)):
            raise TypeError(f"State key {key!r} is not numeric (got {type(current).__name__})")
        new_value = current + delta
        self.set(key, new_value, source=source)
        return new_value

    def delete(self, key: str, *, source: str = "device") -> bool:
        if key not in self._state:
            return False
        old_value = self._state.pop(key)
        if self._event_bus is not None:
            self._event_bus.emit(
                "state.deleted",
                device_id=self._device_id,
                data={"key": key, "old": old_value, "source": source},
            )
        return True

    def snapshot(self) -> dict[str, Any]:
        """Return a deep copy of the current state."""
        return copy.deepcopy(self._state)

    def reset(self, *, source: str = "reset") -> None:
        """Restore device state to its configured initial snapshot."""
        self._state = copy.deepcopy(self._initial)
        if self._event_bus is not None:
            self._event_bus.emit(
                "state.reset",
                device_id=self._device_id,
                data={"state": self.snapshot(), "source": source},
            )
