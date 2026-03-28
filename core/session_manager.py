"""Session time logic — Section 6.1 of the spec.

Truth table (UTC):
00:00-08:00  Asia=YES  London=no   US=no   → YES (Asia)
08:00-09:00  Asia=YES  London=YES  US=no   → YES (Asia active)
09:00-13:30  Asia=no   London=YES  US=no   → NO  (London only)
13:30-16:30  Asia=no   London=YES  US=YES  → YES (US active)
16:30-21:00  Asia=no   London=no   US=YES  → YES (US only)
21:00-00:00  Asia=no   London=no   US=no   → NO  (Dead hours)
"""

from datetime import datetime, time as dtime


class SessionManager:
    def __init__(self, config: dict = None):
        self.config = config or {}

    def is_trading_allowed(self, utc_now: datetime) -> tuple:
        """Returns (allowed: bool, session_name: str)."""
        t = utc_now.time()

        asia = dtime(0, 0) <= t < dtime(9, 0)
        us = dtime(13, 30) <= t < dtime(21, 0)
        london = dtime(8, 0) <= t < dtime(16, 30)

        if asia:
            return True, "asia_session"
        if us:
            return True, "us_session"
        if london:
            return False, "london_session_observe"
        return False, "off_hours_learning"

    def get_current_session(self, utc_now: datetime) -> str:
        """Return human-readable session name."""
        _, session = self.is_trading_allowed(utc_now)
        return session
