import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import pytz
import requests


def parse_hhmm(hhmm: str) -> Tuple[int, int]:
    hour, minute = hhmm.split(":")
    return int(hour), int(minute)


def get_active_killzone(current_dt: datetime, killzones: List[Dict[str, str]]) -> Optional[str]:
    """Returns the active killzone name if current_dt falls within a configured session window."""
    current_tuple = (current_dt.hour, current_dt.minute)
    for kz in killzones:
        start_tuple = parse_hhmm(kz["start"])
        end_tuple = parse_hhmm(kz["end"])
        if start_tuple <= current_tuple <= end_tuple:
            return kz["name"]
    return None


def fetch_high_impact_usd_news(news_cfg: Dict[str, Any], tz: pytz.BaseTzInfo) -> List[datetime]:
    """Loads manual news overrides and optionally fetches weekly high-impact USD events."""
    events: List[datetime] = []

    for dt_str in news_cfg.get("manual_news_eat", []):
        naive = datetime.strptime(dt_str, "%Y-%m-%d %H:%M")
        events.append(tz.localize(naive))

    if news_cfg.get("fetch_forexfactory", True):
        try:
            url = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
            resp = requests.get(url, timeout=8)
            if resp.status_code == 200:
                for item in resp.json():
                    if item.get("country") == "USD" and item.get("impact") == "High":
                        dt_utc = datetime.fromisoformat(item["date"])
                        events.append(dt_utc.astimezone(tz))
        except Exception as exc:
            logging.warning(f"Calendar fetch skipped/failed ({exc}); using manual news overrides only.")

    return events


def is_news_blackout(
    current_dt: datetime, news_times: List[datetime], buffer_minutes: int
) -> Tuple[bool, str]:
    """Checks if current_dt is within +/- buffer_minutes of any high-impact USD event."""
    buf = timedelta(minutes=buffer_minutes)
    for event_dt in news_times:
        if (event_dt - buf) <= current_dt <= (event_dt + buf):
            return True, f"High-impact USD news window around {event_dt.strftime('%H:%M %Z')}"
    return False, ""
