"""Central bank halt logic — Section 6.2 of the spec.

HALT ALL TRADING during monetary policy events from FED, ECB, PBOC.
Halt window: 15 min BEFORE → 30 min AFTER event concludes.
NOT halted for fiscal/economic data (CPI, NFP, GDP, etc.).
"""

import json
import os
from datetime import datetime, timedelta
from typing import Optional

import structlog

from models.schemas import EconomicEvent

log = structlog.get_logger()


class EventCalendar:
    def __init__(self, config: dict = None):
        self.config = config or {}
        karim = self.config.get("karim", {})
        self.halt_before_minutes = karim.get("halt_before_event_minutes", 15)
        self.halt_after_minutes = karim.get("halt_after_event_minutes", 30)
        self.events: list[EconomicEvent] = []

    def load_from_json(self, json_path: str = None) -> int:
        """Load events from calendar JSON file. Returns count loaded."""
        if json_path is None:
            json_path = os.path.join(
                os.path.dirname(os.path.dirname(__file__)), "data", "calendar_2026.json"
            )
        if not os.path.exists(json_path):
            log.warning("calendar_json_missing", path=json_path)
            return 0

        with open(json_path, "r") as f:
            data = json.load(f)

        self.events = []
        for evt in data.get("events", []):
            scheduled = datetime.fromisoformat(evt["scheduled_time"].replace("Z", "+00:00"))
            # Strip timezone info for naive UTC comparison
            scheduled = scheduled.replace(tzinfo=None)
            duration = evt.get("duration_minutes", 90)

            event = EconomicEvent(
                institution=evt["institution"],
                event_type=evt.get("event_type", "monetary_policy"),
                event_name=evt["event_name"],
                scheduled_time=scheduled,
                duration_minutes=duration,
                halt_start=scheduled - timedelta(minutes=self.halt_before_minutes),
                halt_end=scheduled + timedelta(minutes=duration) + timedelta(minutes=self.halt_after_minutes),
                notes=evt.get("notes", ""),
            )
            self.events.append(event)

        log.info("calendar_loaded", event_count=len(self.events))
        return len(self.events)

    def is_halted(self, utc_now: datetime) -> tuple:
        """Check if trading should be halted due to a monetary policy event.

        Returns (halted: bool, reason: str).
        Only monetary_policy events trigger halts.
        """
        for event in self.events:
            if event.event_type != "monetary_policy":
                continue
            if event.halt_start and event.halt_end:
                if event.halt_start <= utc_now <= event.halt_end:
                    return True, f"{event.institution} {event.event_name} halt until {event.halt_end.isoformat()}"
        return False, ""

    def get_next_event(self, utc_now: datetime) -> Optional[EconomicEvent]:
        """Get the next upcoming monetary policy event."""
        future = [
            e for e in self.events
            if e.event_type == "monetary_policy" and e.scheduled_time and e.scheduled_time > utc_now
        ]
        if not future:
            return None
        return min(future, key=lambda e: e.scheduled_time)

    def set_events(self, events: list[EconomicEvent]) -> None:
        """Replace events (used by calendar fetcher to overlay API data)."""
        self.events = events
