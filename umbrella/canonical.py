"""Canonical serialisation and digests. One definition, used by every component that binds or compares bytes."""
import hashlib
import json


def canonical(obj) -> bytes:
    # allow_nan=False: NaN and Infinity are not JSON; a digest or signature over them could not be checked by a
    # standard JSON implementation elsewhere, so they are refused rather than silently encoded (§038)
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(obj) -> str:
    return hashlib.sha256(canonical(obj)).hexdigest()
