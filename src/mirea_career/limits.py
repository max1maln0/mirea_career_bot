"""Per-process burst limits keyed by verified Telegram ID, never by proxy headers."""
from collections import OrderedDict, deque
from math import ceil
from threading import Lock
from time import monotonic

from mirea_career.consultations.errors import Problem


class RequestLimit:
    def __init__(self, capacity: int):
        self.capacity = capacity
        self.lock = Lock()
        self.windows: OrderedDict[int, deque[float]] = OrderedDict()

    def retry_after(self, user: int) -> int:
        """Reserve one use, or return the seconds to wait. Builders also run in threads."""
        with self.lock:
            now = monotonic()
            window = self.windows.setdefault(user, deque())
            self.windows.move_to_end(user)
            if len(self.windows) > 10000:
                self.windows.popitem(last=False)
            while window and window[0] <= now - 60:
                window.popleft()
            if len(window) >= self.capacity:
                return max(1, ceil(window[0] + 60 - now))
            window.append(now)
            return 0

    def check(self, user: int) -> None:
        if self.retry_after(user):
            raise Problem(429, "Слишком много запросов. Повторите через минуту.")
