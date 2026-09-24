"""The UMBRELLA side of the Trust Core's IPC contract.

The Core is a separate OS process with its own lifecycle. This client refuses a Core that speaks another protocol
version, turns every loss of contact (exit, kill, stall past the timeout) into CoreUnavailable -- never into
permission -- and exposes nothing the Core does not.
"""
import json
import os
import signal
import time

from ..rpc import Worker, WorkerUnavailable, WorkerProtocolError
from .core import CoreRefused

CORE_PROTOCOL_VERSION = "1.0.0"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE_HOST = os.path.join(HERE, "workers", "core_host.py")


class CoreUnavailable(RuntimeError):
    pass


class CoreIncompatible(RuntimeError):
    pass


class CoreClient:
    def __init__(self, state_dir, founder_public_key, *, pins=None, policy_ttl=600.0, change_ttl=120.0,
                 timeout=10.0, env_extra=None, cooldown=2.0):
        self.env = {"CORE_STATE": state_dir, "FOUNDER_PUBLIC_KEY": founder_public_key,
                    "CORE_PINS": json.dumps(pins or {}), "CORE_POLICY_TTL": str(policy_ttl),
                    "CORE_CHANGE_TTL": str(change_ttl)}
        self.env.update(env_extra or {})
        self.timeout, self.worker, self.public_key, self.pid = timeout, None, None, None
        self.cooldown, self._open_until = cooldown, 0.0     # §048 circuit breaker
        self.start()

    def start(self):
        if self.worker is not None:
            self.worker.stop()             # the previous Core process's pipes are closed, never leaked
        self._open_until = 0.0             # a new Core process starts with a closed circuit
        self.worker = Worker(CORE_HOST, self.env, timeout=self.timeout)
        hello, _ = self.worker.call("hello")
        if hello.get("coreProtocol") != CORE_PROTOCOL_VERSION:
            self.worker.stop()
            raise CoreIncompatible("Trust Core speaks protocol %r, this UMBRELLA speaks %r; refused"
                                   % (hello.get("coreProtocol"), CORE_PROTOCOL_VERSION))
        if self.public_key is not None and hello["publicKey"] != self.public_key:
            self.worker.stop()
            raise CoreIncompatible("a different Trust Core key answered; refused")
        self.public_key, self.pid = hello["publicKey"], hello["pid"]
        return hello

    def _call(self, op, args=None):
        if self.worker is None or not self.worker.alive():
            raise CoreUnavailable("CORE_UNAVAILABLE: the Trust Core process is not running")
        if time.monotonic() < self._open_until:          # after a failure: stop hammering a stalled Core
            raise CoreUnavailable("CORE_UNAVAILABLE: CIRCUIT_OPEN for %.1f s more" % (self._open_until - time.monotonic()))
        try:
            return self.worker.call(op, args)[0]
        except WorkerUnavailable as e:
            self._open_until = time.monotonic() + self.cooldown
            raise CoreUnavailable("CORE_UNAVAILABLE: %s" % e)

    def alive(self):
        """LOCAL process-handle check -- no message to the Core. Detects a crashed or killed Core instantly; a
        stalled Core is detected only by the next call that times out (F-U48)."""
        return self.worker is not None and self.worker.alive()

    # --- the contract
    def status(self):
        return self._call("status")

    @property
    def policy_version(self):
        return self._call("status")["policyVersion"]

    def propose(self, change):
        try:
            return self._call("propose", {"change": change})
        except WorkerProtocolError as e:
            raise CoreRefused(str(e))

    def commit(self, confirmation):
        r = self._call("commit", {"confirmation": confirmation})
        if "refused" in r:
            raise CoreRefused(r["refused"])
        return r["committed"]

    def policy_for(self, node_id):
        return self._call("policy_for", {"node_id": node_id})

    def route_permits(self, source, destination, operation):
        return self._call("route_permits", {"source": source, "destination": destination, "operation": operation})

    def twin(self):
        return self._call("twin")

    # --- lifecycle (the Core's, not UMBRELLA's)
    def kill(self):
        os.kill(self.worker.proc.pid, signal.SIGKILL)
        self.worker.proc.wait(timeout=5)

    def shutdown(self):
        """Clean shutdown: close its input; the Core finishes and exits on its own."""
        self.worker.proc.stdin.close()
        code = self.worker.proc.wait(timeout=10)
        self.worker.stop()
        return code

    def stop(self):
        if self.worker is not None:
            self.worker.stop()
