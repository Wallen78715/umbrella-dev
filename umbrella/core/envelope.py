"""FEDERATION ENVELOPE V2 (Track 2 §006-§007, §024, §026, §045-§046). Strict: every field required, nothing extra,
every value typed and enumerated; failures are NAMED and fail closed. Version negotiation never downgrades below the
floor. Replay of a nonce or a request id is refused for as long as the envelope could still be valid."""
import time

PROTOCOLS = ("2.0",)                   # supported, newest last
PROTOCOL_FLOOR = "2.0"                 # nothing older is spoken, even if both sides offer it
SENSITIVITY = ("PUBLIC", "INTERNAL", "RESTRICTED", "SENSITIVE")
CEILINGS = ("ADVISORY", "VERIFY", "PRESENT", "MUTATE_SELF", "EXECUTE_WITH_HUMAN_APPROVAL")
CANCELLATION = ("NOT_CANCELLABLE", "CANCEL_REQUEST_ONLY")
MAX_SKEW = 5.0
REQUEST = {"requestId": str, "traceId": str, "correlationId": str, "parentRequest": (str, type(None)),
           "sourceSystem": str, "targetSystem": str, "sourceInstance": str, "targetCapability": str, "principal": str,
           "purpose": str, "protocolVersion": str, "schemaVersion": str, "capabilityVersion": str, "createdAt": float,
           "expiresAt": float, "freshnessCeiling": float, "nonce": str, "replayToken": str, "authorityCeiling": str,
           "truthSemantics": str, "provenance": list, "sensitivity": str, "expectedResponse": str, "timeoutMs": int,
           "cancellation": str, "idempotencyKey": (str, type(None)), "payload": dict}
STATES = ("RESULT", "UNKNOWN", "REFUSED", "UNAVAILABLE", "PARTIAL", "TIMEOUT_OUTCOME_UNKNOWN", "CONFLICT", "ABSTAINED")
RESPONSE = {"requestId": str, "responder": str, "capability": str, "state": str, "result": object, "truthState": str,
            "provenance": list, "evidenceRefs": list, "freshness": str, "warnings": list, "refusalReason": (str, type(None)),
            "uncertainty": (str, type(None)), "timingMs": int, "degraded": bool}


def _v(text):
    """'2.0' -> (2, 0). Versions compare as numbers ('10.0' is newer than '2.0'); malformed -> None."""
    try:
        return tuple(int(x) for x in text.split("."))
    except (AttributeError, ValueError):
        return None


def negotiate(offered):
    common = sorted((v for v in PROTOCOLS if v in offered and _v(v) and _v(v) >= _v(PROTOCOL_FLOOR)), key=_v)
    if not common:
        return None, "REFUSED_VERSION: offered %s; floor %s" % (sorted(offered), PROTOCOL_FLOOR)
    return common[-1], "OK"


def _shape(obj, schema, kind):
    if not isinstance(obj, dict):
        return ["%s_NOT_AN_OBJECT" % kind]
    errs = ["UNKNOWN_FIELD: %s" % k for k in sorted(set(obj) - set(schema))]            # §045: no smuggling
    errs += ["MISSING_FIELD: %s" % k for k in sorted(set(schema) - set(obj))]
    for k, t in schema.items():
        if k in obj and t is not object:
            ok = isinstance(obj[k], t) and not (t is int and isinstance(obj[k], bool))
            if t is float:
                ok = isinstance(obj[k], (int, float)) and not isinstance(obj[k], bool)
            if not ok:
                errs.append("BAD_TYPE: %s" % k)
    return errs


class ReplayGuard:
    """Remembers (source, nonce) and request ids until the envelope that carried them has expired. Check-and-record is
    ATOMIC: two threads delivering the same envelope at once can never both pass (hardening; not relying on the GIL)."""
    def __init__(self):
        import threading
        self._seen, self._lock = {}, threading.RLock()

    def check_and_record(self, env, now):
        with self._lock:
            return self._check_and_record(env, now)

    def _check_and_record(self, env, now):
        for k in [v for v, exp in self._seen.items() if exp < now]:
            del self._seen[k]
        for key, code in ((("nonce", env["sourceSystem"], env["nonce"]), "REPLAY_NONCE"),
                          (("request", env["requestId"]), "DUPLICATE_REQUEST_ID")):
            if key in self._seen:
                return code
        self._seen[("nonce", env["sourceSystem"], env["nonce"])] = env["expiresAt"]
        self._seen[("request", env["requestId"])] = env["expiresAt"]
        return None


def validate_request(env, guard, now=None):
    """Every reason this request must be refused; empty means it may be routed."""
    now = time.time() if now is None else now
    errs = _shape(env, REQUEST, "REQUEST")
    if errs:
        return errs
    pv = _v(env["protocolVersion"])
    if env["protocolVersion"] not in PROTOCOLS or pv is None or pv < _v(PROTOCOL_FLOOR):
        errs.append("UNSUPPORTED_PROTOCOL: %s" % env["protocolVersion"])
    for k, allowed in (("sensitivity", SENSITIVITY), ("authorityCeiling", CEILINGS), ("cancellation", CANCELLATION)):
        if env[k] not in allowed:
            errs.append("BAD_VALUE: %s=%r" % (k, env[k]))
    if env["truthSemantics"] != "PRESERVE":
        errs.append("BAD_VALUE: truthSemantics must be PRESERVE")
    if env["createdAt"] > now + MAX_SKEW:
        errs.append("FUTURE_TIMESTAMP")
    if env["expiresAt"] <= now:
        errs.append("EXPIRED")
    if now - env["createdAt"] > env["freshnessCeiling"]:
        errs.append("STALE")
    if env["timeoutMs"] <= 0 or env["expiresAt"] <= env["createdAt"]:
        errs.append("BAD_VALUE: timeout or lifetime")
    if not errs:
        replay = guard.check_and_record(env, now)
        if replay:
            errs.append(replay)
    return errs


def validate_response(resp, request):
    """§007: a response answers THIS request, from ITS target, keeps its state, and never hides a refusal."""
    errs = _shape(resp, RESPONSE, "RESPONSE")
    if errs:
        return errs
    if resp["requestId"] != request["requestId"]:
        errs.append("RESPONSE_SPOOF: answers another request")
    if resp["responder"] != request["targetSystem"] or resp["capability"] != request["targetCapability"]:
        errs.append("RESPONSE_SPOOF: responder or capability is not the one asked")
    if resp["state"] not in STATES:
        errs.append("BAD_VALUE: state=%r" % resp["state"])
    if resp["state"] in ("REFUSED", "ABSTAINED") and not resp["refusalReason"]:
        errs.append("REFUSAL_WITHOUT_REASON")
    if resp["state"] != "RESULT" and resp["result"] is not None:
        errs.append("RESULT_ON_NON_RESULT_STATE: a %s carries no answer" % resp["state"])
    return errs


class DurableReplayGuard(ReplayGuard):
    """§024/§080: the guard survives restarts. Every accepted key is appended and fsync'd BEFORE the request is let
    through; a new process reloads every unexpired key. A torn last line (a crash mid-write) is skipped, never applied."""
    def __init__(self, path):
        super().__init__()
        self.path = path
        import json
        import os
        if os.path.exists(path):
            with open(path) as f:
                for line in f:
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue                                            # torn write: ignored, not half-applied
                    self._seen[tuple(rec["key"])] = rec["expiresAt"]
            with open(path, "rb+") as f:                                     # a torn tail must not swallow the NEXT
                f.seek(0, os.SEEK_END)                                       # record: terminate it on its own line
                if f.tell() and (f.seek(-1, os.SEEK_END) or f.read(1)) != b"\n":
                    f.write(b"\n")
                    f.flush()
                    os.fsync(f.fileno())

    def check_and_record(self, env, now):
        with self._lock:                                                   # the file append joins the atomic section
            return self._durable(env, now)

    def _durable(self, env, now):
        import json
        import os
        code = super().check_and_record(env, now)
        if code is None:
            with open(self.path, "a") as f:
                for key in (("nonce", env["sourceSystem"], env["nonce"]), ("request", env["requestId"])):
                    f.write(json.dumps({"key": list(key), "expiresAt": env["expiresAt"]}) + "\n")
                f.flush()
                os.fsync(f.fileno())
        return code


def compact(guard, now, _crash_before_rename=False):
    """§024: rewrite the durable replay log with only the keys still inside their window -- atomically (temp, fsync,
    rename). A crash before the rename leaves the old log whole. Live keys are never dropped."""
    import json
    import os
    with guard._lock:
        live = {k: exp for k, exp in guard._seen.items() if exp >= now}
        tmp = "%s.compact-%d" % (guard.path, os.getpid())
        with open(tmp, "w") as f:
            for k, exp in sorted(live.items(), key=lambda kv: (kv[1], kv[0])):
                f.write(json.dumps({"key": list(k), "expiresAt": exp}) + "\n")
            f.flush()
            os.fsync(f.fileno())
        if _crash_before_rename:
            raise OSError("simulated crash before rename")
        os.replace(tmp, guard.path)
        guard._seen = dict(live)
        return {"kept": len(live)}
