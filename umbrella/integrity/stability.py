"""SOURCE STABILITY (Track 2 §003): evidence generated against moving source is invalid.

A snapshot binds commit, tree and the exact working-tree state (status, tracked diff, contents of untracked files).
A run records its snapshot at start and end; any difference outside the run's own declared output files makes the
run's evidence INVALID_SOURCE_MOVED. A run may write only the files it declares.
"""
import hashlib
import subprocess


class SourceMoved(RuntimeError):
    pass


def _git(repo, *a, binary=False):
    r = subprocess.run(["git", *a], cwd=repo, capture_output=True, check=True)
    return r.stdout if binary else r.stdout.decode().strip()


def snapshot(repo, own_outputs=()):
    own = set(own_outputs)
    raw = _git(repo, "status", "--porcelain=v1", "--untracked-files=all", binary=True).decode()
    status = [ln for ln in raw.splitlines() if ln and ln[3:] not in own]   # raw: the XY field may begin with a space
    h = hashlib.sha256()
    for ln in status:
        h.update(ln.encode() + b"\n")
    tracked = [ln[3:] for ln in status if not ln.startswith("??")]
    if tracked:
        h.update(_git(repo, "diff", "HEAD", "--binary", "--", *tracked, binary=True))
    for ln in status:
        if ln.startswith("??"):
            with open("%s/%s" % (repo, ln[3:]), "rb") as f:
                h.update(hashlib.sha256(f.read()).digest())
    return {"commit": _git(repo, "rev-parse", "HEAD"), "tree": _git(repo, "rev-parse", "HEAD^{tree}"),
            "worktree": h.hexdigest(), "dirtyEntries": len(status)}


def compare(start, end):
    moved = [k for k in ("commit", "tree", "worktree") if start[k] != end[k]]
    return {"start": start, "end": end, "stable": not moved, "moved": moved,
            "verdict": "STABLE" if not moved else "INVALID_SOURCE_MOVED"}


def evidence_ok(run_ok, stability):
    """A run's evidence counts only if the run passed AND the source stood still for its whole duration."""
    return bool(run_ok) and stability["stable"]


def verdict(run_ok, stability, ok_word="PASS", fail_word="FAIL"):
    return (ok_word if run_ok else fail_word) if stability["stable"] else "INVALID_SOURCE_MOVED"
