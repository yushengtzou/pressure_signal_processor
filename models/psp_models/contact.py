"""Contact / pressure-event golden model.

TODO(engineer): define the event semantics in docs/ip/contact_detector/spec.md first:
  - states and transitions (hysteresis thresholds, minimum dwell / debounce)
  - event codes (CONTACT_ON, CONTACT_OFF, PRESSURE_RISE, ...)
  - what timestamp / sample index an event is attributed to
Then implement detect_events() as an independent reference for the RTL FSM.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    sample_index: int
    channel: int
    code: str


def detect_events(pressure, dpdt, *, channel: int, on_th: int, off_th: int, rise_th: int) -> list[Event]:
    raise NotImplementedError
