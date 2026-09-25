"""ONE WRITER, MECHANICALLY (Founder ruling R-03-006; Order 02 §017).

The lock lives inside the repository's git directory (never committed): created atomically (O_EXCL) with the
writer's identity. Only its holder may check it successfully, commit through the hook, merge jobs, or release it.
A second writer is refused at every one of those points. No lock held means nobody may write.
"""
import json
import os
import subprocess
import time


class WriterConflict(RuntimeError):
    pass


def _lock(repo):
    gd = subprocess.run(["git", "rev-parse", "--git-dir"], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()
    return os.path.join(repo, gd, "umbrella-writer.lock") if not os.path.isabs(gd) else os.path.join(gd, "umbrella-writer.lock")


def holder(repo):
    try:
        with open(_lock(repo)) as f:
            return json.load(f)["writer"]
    except FileNotFoundError:
        return None


def acquire(repo, writer):
    try:
        fd = os.open(_lock(repo), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        if holder(repo) == writer:
            return writer                                   # re-entrant for the same writer
        raise WriterConflict("the repository's writer is %r; %r may not write" % (holder(repo), writer))
    with os.fdopen(fd, "w") as f:
        json.dump({"writer": writer, "pid": os.getpid(), "since": time.time()}, f)
    return writer


def check(repo, writer):
    h = holder(repo)
    if h is None:
        raise WriterConflict("no writer lock is held; nobody may write")
    if h != writer:
        raise WriterConflict("the repository's writer is %r; %r may not write" % (h, writer))
    return True


def release(repo, writer):
    check(repo, writer)
    os.remove(_lock(repo))


HOOK = """#!/bin/sh
# Umbrella one-writer hook: the committing identity must hold the writer lock.
WHO="${UMBRELLA_WRITER:-$(git config user.name)}"
exec python3 -c "import sys; sys.path.insert(0, sys.argv[1]); from umbrella.portfolio import writer as W
try:
    W.check(sys.argv[2], sys.argv[3])
except W.WriterConflict as e:
    print('COMMIT REFUSED:', e); sys.exit(1)" "%s" "$(git rev-parse --show-toplevel)" "$WHO"
"""


def install_hook(repo, umbrella_root):
    gd = _lock(repo).rsplit(os.sep, 1)[0]
    os.makedirs(os.path.join(gd, "hooks"), exist_ok=True)
    path = os.path.join(gd, "hooks", "pre-commit")
    with open(path, "w") as f:
        f.write(HOOK % umbrella_root)
    os.chmod(path, 0o755)
    return path


STALE_AFTER = 14 * 24 * 3600          # an identity lock whose holder has not committed here for two weeks


def last_commit_by(repo, writer):
    out = subprocess.run(["git", "log", "-1", "--format=%ct", "--author=" + writer], cwd=repo, capture_output=True,
                         text=True).stdout.strip()
    return float(out) if out else None


def is_stale(repo, now=None):
    """Stale only if BOTH the lock and the holder's last commit here are older than STALE_AFTER."""
    now = time.time() if now is None else now
    h = holder(repo)
    if h is None:
        return False
    with open(_lock(repo)) as f:
        since = json.load(f)["since"]
    last = last_commit_by(repo, h)
    return now - since > STALE_AFTER and (last is None or now - last > STALE_AFTER)


def take_over_stale(repo, new_writer, ruling_ref, reason, now=None):
    """Track 2 §003: never a silent reclaim. Only a stale lock, only with a Founder ruling reference and a reason,
    and every take-over appended to an audit trail beside the lock."""
    if not is_stale(repo, now):
        raise WriterConflict("the lock held by %r is not stale; it cannot be taken over" % holder(repo))
    if not ruling_ref or not reason:
        raise WriterConflict("taking over a stale lock needs a Founder ruling reference and a reason")
    old = holder(repo)
    with open(_lock(repo).replace("umbrella-writer.lock", "umbrella-writer-audit.jsonl"), "a") as f:
        f.write(json.dumps({"event": "STALE_LOCK_TAKEN_OVER", "from": old, "to": new_writer, "ruling": ruling_ref,
                            "reason": reason, "at": time.time() if now is None else now}) + "\n")
    os.remove(_lock(repo))
    return acquire(repo, new_writer)
