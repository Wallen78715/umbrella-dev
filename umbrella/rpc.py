"""Worker processes. Each sovereign system runs in its OWN operating-system process, started from its read-only
frozen checkout. Nothing is shared between the two processes: no memory, no module, no store.

Wire format: one JSON object per line.
  request   {"id": n, "op": str, "args": {...}}
  response  {"id": n, "ok": true, "result": ..., "resultDigest": sha256(canonical(result))}
            {"id": n, "ok": false, "error": str}
  callback  {"callback": str, "cbid": k, "args": {...}}   (worker asks the orchestrator to do something mid-call)
  reply     {"cbid": k, "result": ...}
A response whose digest does not match its result is treated as corrupted in transit and refused.
"""
import json
import os
import select
import subprocess
import sys
import time

from .canonical import digest


class WorkerUnavailable(RuntimeError):
    pass


class WorkerProtocolError(RuntimeError):
    pass


class Worker:
    def __init__(self, host_script, env_extra=None, timeout=60.0):
        self.host_script, self.timeout = host_script, timeout
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1")
        env.update(env_extra or {})
        self.proc = subprocess.Popen([sys.executable, host_script], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, env=env, bufsize=1)
        self._n = 0
        self._fd, self._buf = self.proc.stdout.fileno(), b""   # read the descriptor directly (F-U49)

    def alive(self):
        return self.proc.poll() is None

    def stop(self):
        if self.alive():
            self.proc.kill()
            self.proc.wait(timeout=5)
        for stream in (self.proc.stdin, self.proc.stdout):
            try:
                stream.close()
            except (OSError, ValueError):
                pass

    def _readline(self, deadline):
        """One line from the worker. Reads the raw descriptor into our own buffer: waiting with select() on a
        descriptor while reading through Python's buffered wrapper can hide an already-received line from select()
        and time out on data that has in fact arrived (F-U49)."""
        while b"\n" not in self._buf:
            left = deadline - time.monotonic()
            if left <= 0:
                raise WorkerUnavailable("timed out waiting for the worker")
            r, _, _ = select.select([self._fd], [], [], left)
            if r:
                chunk = os.read(self._fd, 65536)
                if not chunk:
                    raise WorkerUnavailable("the worker exited")
                self._buf += chunk
        line, self._buf = self._buf.split(b"\n", 1)
        return json.loads(line.decode("utf-8"))

    def call(self, op, args=None, on_callback=None):
        if not self.alive():
            raise WorkerUnavailable("the worker is not running")
        self._n += 1
        rid = self._n
        try:
            self.proc.stdin.write(json.dumps({"id": rid, "op": op, "args": args or {}}) + "\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError) as e:
            raise WorkerUnavailable("could not reach the worker: %s" % e)
        deadline = time.monotonic() + self.timeout
        while True:
            msg = self._readline(deadline)
            if "callback" in msg:
                if on_callback is None:
                    reply = {"cbid": msg["cbid"], "error": "no callback handler for %r" % msg["callback"]}
                else:
                    try:
                        reply = {"cbid": msg["cbid"], "result": on_callback(msg["callback"], msg["args"])}
                    except Exception as e:           # the worker must learn the callback failed, never hang
                        reply = {"cbid": msg["cbid"], "error": "%s: %s" % (type(e).__name__, e)}
                self.proc.stdin.write(json.dumps(reply) + "\n")
                self.proc.stdin.flush()
                continue
            if msg.get("id") != rid:
                if isinstance(msg.get("id"), int) and msg["id"] < rid:
                    continue               # a late reply to a request that already timed out: discarded, never used
                raise WorkerProtocolError("response for another request")
            if not msg.get("ok"):
                raise WorkerProtocolError(msg.get("error", "worker error"))
            if msg.get("resultDigest") != digest(msg.get("result")):
                raise WorkerProtocolError("result digest mismatch; the result is refused as corrupted")
            return msg["result"], msg["resultDigest"]
