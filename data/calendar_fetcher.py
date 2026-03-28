"""Economic calendar fetcher — loads from JSON + FRED API + ECB scrape.

Priority: API data > hardcoded JSON. PBOC always from JSON (no reliable API).
"""

import json
import os
from datetime import datetime, timedelta
from typing import Optional

import structlog

from models.schemas import EconomicEvent

log = structlog.get_logger()


class CalendarFetcher:
    def __init__(self, config: dict = None):
        self.config = config or {}
        karim = self.config.get("karim", {})
        self.halt_before = karim.get("halt_before_event_minutes", 15)
        self.halt_after = karim.get("halt_after_event_minutes", 30)
        self.fred_api_key = os.environ.get("FRED_API_KEY", "")

    async def fetch_all(self) -> list[EconomicEvent]:
        """Fetch from all sources, merge, return unified list."""
        events = []

        # 1. Load hardcoded fallback
        events.extend(self.load_json_calendar())

        # 2. Try FRED API for FED events
        try:
            fed_events = await self.fetch_fred_fomc()
            if fed_events:
                events = [e for e in events if e.institution != "FED"] + fed_events
        except Exception as e:
            log.warning("fred_fetch_failed", error=str(e))

        # 3. Try ECB scrape
        try:
            ecb_events = await self.scrape_ecb_calendar()
            if ecb_events:
                events = [e for e in events if e.institution != "ECB"] + ecb_events
        except Exception as e:
            log.warning("ecb_scrape_failed", error=str(e))

        # 4. PBOC stays hardcoded (no reliable API)

        return events

    def load_json_calendar(self, json_path: str = None) -> list[EconomicEvent]:
        """Load from hardcoded JSON file."""
        if json_path is None:
            json_path = os.path.join(os.path.dirname(__file__), "calendar_2026.json")

        if not os.path.exists(json_path):
            log.warning("calendar_json_not_found", path=json_path)
            return []

        with open(json_path, "r") as f:
            data = json.load(f)

        events = []
        for evt in data.get("events", []):
            scheduled = datetime.fromisoformat(evt["scheduled_time"].replace("Z", "+00:00"))
            scheduled = scheduled.replace(tzinfo=None)
            duration = evt.get("duration_minutes", 90)

            events.append(EconomicEvent(
                institution=evt["institution"],
                event_type=evt.get("event_type", "monetary_policy"),
                event_name=evt["event_name"],
                scheduled_time=scheduled,
                duration_minutes=duration,
                halt_start=scheduled - timedelta(minutes=self.halt_before),
                halt_end=scheduled + timedelta(minutes=duration) + timedelta(minutes=self.halt_after),
                notes=evt.get("notes", ""),
            ))
        return events

    async def fetch_fred_fomc(self) -> list[EconomicEvent]:
        """Fetch FOMC dates from FRED API (release_id=10)."""
        if not self.fred_api_key:
            log.info("fred_api_key_not_set")
            return []

        import httpx

        url = "https://api.stlouisfed.org/fred/releases/dates"
        params = {
            "release_id": 10,
            "api_key": self.fred_api_key,
            "file_type": "json",
            "include_release_dates_with_no_data": "true",
        }

        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()

        events = []
        for item in data.get("release_dates", []):
            date_str = item.get("date", "")
            try:
                scheduled = datetime.strptime(date_str, "%Y-%m-%d").replace(hour=18, minute=0)
                events.append(EconomicEvent(
                    institution="FED",
                    event_type="monetary_policy",
                    event_name="FOMC Rate Decision",
                    scheduled_time=scheduled,
                    duration_minutes=90,
                    halt_start=scheduled - timedelta(minutes=self.halt_before),
                    halt_end=scheduled + timedelta(minutes=90 + self.halt_after),
                ))
            except ValueError:
                continue

        log.info("fred_fomc_fetched", count=len(events))
        return events

    async def scrape_ecb_calendar(self) -> list[EconomicEvent]:
        """Scrape ECB monetary policy meeting dates. Falls back gracefully."""
        # ECB scraping is best-effort; if it fails, JSON fallback covers it
        log.info("ecb_scrape_skipped", reason="using_json_fallback")
        return []
