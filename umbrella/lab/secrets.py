"""SECRET SCAN (Founder ruling R-03-006): find secrets without leaking them.

A finding records path, line, detector and a salted fingerprint (sha256 of a per-run random salt + the secret,
truncated): enough to tell two findings apart within one report, useless for recovering or linking the secret.
Never the secret, never the line's text.
"""
import hashlib
import os
import re
import secrets as _rand

DETECTORS = {
    "PEM_PRIVATE_KEY": re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----"),
    "OPENSSH_PRIVATE_KEY": re.compile("-----BEGIN " + "OPENSSH " + "PRIVATE KEY-----"),   # assembled: never matches itself
    "AWS_ACCESS_KEY": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "GITHUB_TOKEN": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    "SLACK_TOKEN": re.compile(r"\bxox[abpors]-[A-Za-z0-9-]{10,}\b"),
    "ASSIGNED_SECRET": re.compile(r"(?i)\b(?:api[_-]?key|secret|token|password|passwd)\b\s*[:=]\s*[\"']([A-Za-z0-9_\-+/=]{16,})[\"']"),
}
RAW_KEY = re.compile(r"^\s*[0-9a-fA-F]{64}\s*$")        # an Ed25519 seed or HMAC key written raw into a key file
KEY_FILE = re.compile(r"(?i)(\.key|\.pem|id_ed25519|id_rsa|founder_key|session_key)$")


def scan_text(path, text, salt):
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        for name, rx in DETECTORS.items():
            for m in rx.finditer(line):
                hit = m.group(1) if m.groups() else m.group(0)
                out.append({"path": path, "line": n, "detector": name,
                            "fingerprint": hashlib.sha256(salt + hit.encode()).hexdigest()[:12]})
        if KEY_FILE.search(path) and RAW_KEY.match(line):
            out.append({"path": path, "line": n, "detector": "RAW_KEY_IN_KEY_FILE",
                        "fingerprint": hashlib.sha256(salt + line.strip().encode()).hexdigest()[:12]})
    return out


def scan(paths_and_texts):
    salt = _rand.token_bytes(16)                       # per run: fingerprints cannot be linked across reports
    findings = []
    for path, text in paths_and_texts:
        findings += scan_text(path, text, salt)
    return {"findings": findings, "count": len(findings), "detectors": sorted(DETECTORS) + ["RAW_KEY_IN_KEY_FILE"],
            "evidenceRule": "path, line, detector, salted fingerprint -- never the secret or the line"}


def files_under(root, rels):
    for rel in rels:
        p = os.path.join(root, rel)
        try:
            with open(p, "r", encoding="utf-8", errors="strict") as f:
                yield rel, f.read()
        except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
            continue                                    # binaries (png, bundles) are hashed elsewhere, not text-scanned
