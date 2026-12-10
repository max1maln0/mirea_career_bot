"""Per-process burst limits keyed by verified Telegram ID, never by proxy headers."""
from collections import OrderedDict, deque
from time import monotonic

from mirea_career.consultations.errors import Problem


class RequestLimit:
    def __init__(self, capacity: int):
        self.capacity = capacity
        self.windows: OrderedDict[int, deque[float]] = OrderedDict()

    def check(self, user: int) -> None:
        now = monotonic()
        window = self.windows.setdefault(user, deque())
        self.windows.move_to_end(user)
        if len(self.windows) > 10000:
            self.windows.popitem(last=False)
        while window and window[0] <= now - 60:
            window.popleft()
        if len(window) >= self.capacity:
            raise Problem(429, "Слишком много запросов. Повторите через минуту.")
        window.append(now)
