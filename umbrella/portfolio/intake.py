"""STANDING INTAKE ORDER (Order 02 §016-§023, §042, §076): what happens when any artefact arrives.

  KNOWN -> ARTIFACT_RECEIVED -> IDENTITY_VERIFIED -> INVENTORIED -> RECOVERED -> TESTED -> REGISTERED_READONLY
  -> ADAPTER_READY -> CONNECTED_READONLY -> WORK_AUTHORIZED -> BUILD_ENABLED -> REVIEWABLE
Never skips a stage; every step needs evidence. A new artefact enters QUARANTINE: it is copied, hashed, typed and
inventoried WITHOUT extracting archives and WITHOUT running anything it contains. Dangerous content (paths leaving
the archive, links, executables, nested archives) is flagged and holds the artefact before RECOVERED. Running the
project's own code (TESTED) needs an explicit intake policy; the default is no.
"""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import tempfile
import zipfile

STAGES = ("KNOWN", "ARTIFACT_RECEIVED", "IDENTITY_VERIFIED", "INVENTORIED", "RECOVERED", "TESTED",
          "REGISTERED_READONLY", "ADAPTER_READY", "CONNECTED_READONLY", "WORK_AUTHORIZED", "BUILD_ENABLED", "REVIEWABLE")
EXECUTION_STAGES = ("TESTED",)
ARTIFACT_STATES = ("ARTIFACT_CONNECTED", "ARTIFACT_AVAILABLE", "ARTIFACT_REQUIRED", "RECOVERY_REQUIRED",
                   "KNOWN_PROJECT", "UNKNOWN_STATE")


class IntakeRefused(ValueError):
    pass


def advance(record, to, evidence, *, execution_policy=False):
    """Move exactly one stage forward, with evidence. No skipping; no execution without policy; no hold ignored."""
    here = STAGES.index(record["stage"])
    if to not in STAGES or STAGES.index(to) != here + 1:
        raise IntakeRefused("%s -> %s skips or reverses a stage" % (record["stage"], to))
    if not evidence:
        raise IntakeRefused("stage %s needs evidence" % to)
    if to in EXECUTION_STAGES and not execution_policy:
        raise IntakeRefused("%s runs the project's code; no intake policy allows that yet" % to)
    if to == "RECOVERED" and record.get("holds"):
        raise IntakeRefused("quarantine hold: %s" % record["holds"])
    record["stage"] = to
    record["history"].append({"stage": to, "evidence": evidence})
    return record


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def kind(path):
    with open(path, "rb") as f:
        head = f.read(16)
    if head.startswith(b"# v2 git bundle") or head.startswith(b"# v3 git bundle"):
        return "GIT_BUNDLE"
    if head.startswith(b"PK\x03\x04"):
        return "ZIP"
    if head.startswith(b"%PDF"):
        return "PDF"
    return "UNKNOWN_TYPE"


def zip_inventory(path):
    """List an archive WITHOUT extracting it, and flag anything that could escape, link or execute."""
    flags, members, nested, manifests = [], 0, [], []
    with zipfile.ZipFile(path) as z:
        for info in z.infolist():
            members += 1
            n = info.filename
            mode = (info.external_attr >> 16) & 0xFFFF
            if n.startswith("/") or ".." in n.split("/") or ":" in n.split("/")[0]:
                flags.append("PATH_ESCAPE: %s" % n)
            if stat.S_ISLNK(mode):
                flags.append("SYMLINK: %s" % n)
            if mode & 0o111 and not n.endswith("/"):
                flags.append("EXECUTABLE: %s" % n)
            if n.lower().endswith((".zip", ".bundle", ".tar", ".tgz", ".tar.gz")):
                nested.append(n)
            if os.path.basename(n).upper().startswith(("MANIFEST", "CHECKSUMS", "CANDIDATE")):
                manifests.append(n)
            if info.file_size > 500 * 1024 * 1024:
                flags.append("OVERSIZE: %s" % n)
    return {"members": members, "nested": nested, "manifests": manifests, "flags": flags}


def bundle_inventory(path):
    """Refs of a git bundle, and a clone's identity. Git never runs hooks shipped inside a bundle."""
    heads = subprocess.run(["git", "bundle", "list-heads", path], capture_output=True, text=True)
    refs = [ln.split(" ", 1)[1] for ln in heads.stdout.splitlines() if " " in ln]
    work = tempfile.mkdtemp(prefix="intake-clone-")
    subprocess.run(["git", "clone", "-q", "--mirror", path, work + "/r.git"], check=True, capture_output=True)
    g = lambda *a: subprocess.run(["git", "--git-dir", work + "/r.git", *a], capture_output=True, text=True).stdout.strip()
    tags = {t: g("rev-parse", t + "^{commit}") for t in g("tag", "-l").split()}
    shutil.rmtree(work, ignore_errors=True)
    return {"refs": len(refs), "tags": tags, "headCommits": sorted(set(ln.split(" ")[0] for ln in heads.stdout.splitlines()))[:5]}


def receive(project_id, path, quarantine_dir, expected=None):
    """The standing intake order, up to INVENTORIED. Returns the intake record; runs nothing from the artefact."""
    rec = {"projectId": project_id, "stage": "KNOWN", "history": [{"stage": "KNOWN", "evidence": "registry entry"}],
           "holds": [], "expected": expected}
    os.makedirs(quarantine_dir, exist_ok=True)
    q = os.path.join(quarantine_dir, os.path.basename(path))
    shutil.copyfile(path, q)
    os.chmod(q, 0o444)                                         # quarantined copy is read-only; the original untouched
    digest, k = sha256(q), kind(q)
    rec["fingerprint"] = {"projectId": project_id, "fileSha256": digest, "kind": k, "size": os.path.getsize(q)}
    advance(rec, "ARTIFACT_RECEIVED", "quarantined copy %s (sha256 %s, %s)" % (q, digest[:16], k))
    inv = bundle_inventory(q) if k == "GIT_BUNDLE" else zip_inventory(q) if k == "ZIP" else {"note": "no inventory for %s" % k}
    rec["inventory"] = inv
    if expected:
        tag, commit = expected.get("tag"), expected.get("commit")
        have = inv.get("tags", {}) if k == "GIT_BUNDLE" else {}
        commits = inv.get("headCommits", []) + list(have.values())
        ok = (expected.get("sha256") in (None, digest)) and \
            (tag is None or (tag in have and (commit is None or have[tag].startswith(commit)))) and \
            (tag is not None or commit is None or any(c.startswith(commit) for c in commits))   # commit-only identity
        if not ok:
            rec["holds"].append("CANDIDATE_MISMATCH: expected %s" % json.dumps(expected, sort_keys=True))
            return rec                                        # identity not verified: the intake stops here
        advance(rec, "IDENTITY_VERIFIED", "matches the expected identity %s" % json.dumps(expected, sort_keys=True))
    else:
        rec["holds"].append("IDENTITY_UNVERIFIED: no expected identity was declared for this artefact")
        return rec
    rec["holds"] += inv.get("flags", [])
    advance(rec, "INVENTORIED", "inventory recorded without extraction or execution (%d flags)" % len(inv.get("flags", [])))
    rec["fingerprint"].update({"candidate": expected.get("tag"), "commit": (inv.get("tags", {}) or {}).get(expected.get("tag"))})
    return rec
