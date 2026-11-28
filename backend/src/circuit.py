import threading
import time


class Circuit:
    def __init__(self, threshold: int, cooldown: float):
        self.threshold = threshold
        self.cooldown = cooldown
        self.failures = 0
        self.until = 0.0
        self.probe = False
        self.lock = threading.Lock()

    def enter(self) -> bool:
        with self.lock:
            if self.until == 0:
                return True
            if self.probe or self.until > time.monotonic():
                return False
            self.probe = True
            return True

    def finish(self, *, failed: bool) -> None:
        with self.lock:
            if failed:
                self.failures += 1
                if self.probe or self.failures >= self.threshold:
                    self.until = time.monotonic() + self.cooldown
            else:
                self.failures = 0
                self.until = 0
            self.probe = False

    def state(self) -> int:
        with self.lock:
            if self.probe or (self.until and self.until <= time.monotonic()):
                return 2
            return int(self.until > 0)
