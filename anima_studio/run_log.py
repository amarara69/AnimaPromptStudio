from collections import deque
from datetime import datetime, timezone
import traceback


class RunLog:
    def __init__(self, max_items=300):
        self._items = deque(maxlen=max_items)

    def add(self, level, message, **details):
        entry = {
            "time": datetime.now(timezone.utc).isoformat(),
            "level": level,
            "message": message,
            "details": details,
        }
        self._items.appendleft(entry)
        return entry

    def info(self, message, **details):
        return self.add("info", message, **details)

    def error(self, message, exc=None, **details):
        if exc is not None:
            details["error"] = str(exc)
            details["traceback"] = traceback.format_exc()
        return self.add("error", message, **details)

    def list(self, limit=100):
        return list(self._items)[:limit]
