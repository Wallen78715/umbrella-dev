"""FAILURE ENGINEERING (Track 2 §030-§032): per-peer circuit breakers and bounded in-flight work.

A breaker opens after `threshold` consecutive failures (a crash, or a timeout -- whose OUTCOME stays unknown) and
then refuses at once, naming the underlying error; after `cooldown` it lets exactly ONE probe through (HALF_OPEN):
success closes it, failure re-opens it. A peer's in-flight calls are bounded; a hung call counts until it truly
returns, so a stuck peer saturates and is refused instead of spawning unbounded work. Nothing is shared between peers.
"""
import threading


class Breaker:
    def __init__(self, threshold=3, cooldown=30.0):
        self.threshold, self.cooldown = threshold, cooldown
        self.state, self.failures, self.opened_at, self.last_error, self.probing = "CLOSED", 0, None, None, False

    def allow(self, now):
        if self.state == "OPEN":
            if now - self.opened_at < self.cooldown:
                return False, "CIRCUIT_OPEN since %.0fs: %s" % (now - self.opened_at, self.last_error)
            self.state, self.probing = "HALF_OPEN", False
        if self.state == "HALF_OPEN":
            if self.probing:
                return False, "CIRCUIT_HALF_OPEN: a probe is already in flight (%s)" % self.last_error
            self.probing = True
        return True, "OK"

    def success(self):
        self.state, self.failures, self.probing = "CLOSED", 0, False

    def failure(self, reason, now):
        self.failures += 1
        self.last_error = reason
        if self.state == "HALF_OPEN" or self.failures >= self.threshold:
            self.state, self.opened_at, self.probing = "OPEN", now, False


class InFlight:
    def __init__(self, limit=8):
        self.limit, self.count, self._lock = limit, {}, threading.Lock()

    def enter(self, sid):
        with self._lock:
            if self.count.get(sid, 0) >= self.limit:
                return False
            self.count[sid] = self.count.get(sid, 0) + 1
            return True

    def leave(self, sid):
        with self._lock:
            self.count[sid] -= 1
