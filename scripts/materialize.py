#!/usr/bin/env python3
"""Materialize the two frozen systems as READ-ONLY checkouts, verified against their pins.

UMBRELLA never runs code from a mutable copy of a frozen system. This script:
  1. checks each source bundle's sha256 against the pin,
  2. clones it into a fresh directory,
  3. checks out the pinned commit and verifies commit AND tree,
  4. removes write permission from the whole checkout.

Usage:
  python3 scripts/materialize.py --mind-bundle PATH --wbx-bundle PATH [--wbx-tag-bundle PATH] --dest DIR
Prints the two roots as shell exports.
"""
import argparse
import hashlib
import os
import stat
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from umbrella.manifests import MIND_MANIFEST, WHITEBOXX_MANIFEST, CAPTAIN_MIND_MANIFEST  # noqa: E402


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git(*args, cwd=None):
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit("git %s failed: %s" % (" ".join(args), p.stderr.strip()))
    return p.stdout.strip()


def make_read_only(root):
    for d, dirs, files in os.walk(root):
        if ".git" in d.split(os.sep):
            continue
        for name in files:
            p = os.path.join(d, name)
            os.chmod(p, os.stat(p).st_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
    for d, dirs, files in os.walk(root, topdown=False):
        if ".git" in d.split(os.sep):
            continue
        os.chmod(d, os.stat(d).st_mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))


def materialize(manifest, bundle, dest):
    pin = manifest["candidateIdentity"]
    got = sha256(bundle)
    if pin.get("bundleSha256") and got != pin["bundleSha256"]:
        raise SystemExit("%s bundle sha256 %s does not match pin %s" % (manifest["systemId"], got, pin["bundleSha256"]))
    target = os.path.join(dest, manifest["systemId"].lower())
    if os.path.exists(target):
        raise SystemExit("%s already exists; materialization never reuses a directory" % target)
    git("clone", "-q", bundle, target)
    git("-c", "advice.detachedHead=false", "checkout", "-q", "--detach", pin["commit"], cwd=target)
    commit, tree = git("rev-parse", "HEAD", cwd=target), git("rev-parse", "HEAD^{tree}", cwd=target)
    if (commit, tree) != (pin["commit"], pin["tree"]):
        raise SystemExit("%s identity mismatch: %s/%s" % (manifest["systemId"], commit, tree))
    make_read_only(target)
    return target


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--mind-bundle", required=True)
    ap.add_argument("--wbx-bundle", required=True)
    ap.add_argument("--dest", required=True)
    a = ap.parse_args(argv)
    os.makedirs(a.dest, exist_ok=True)
    m = materialize(MIND_MANIFEST, a.mind_bundle, a.dest)
    w = materialize(WHITEBOXX_MANIFEST, a.wbx_bundle, a.dest)
    c = materialize(CAPTAIN_MIND_MANIFEST, a.mind_bundle, a.dest)     # Captain Mind lives in the MIND bundle's history
    print("export UMBRELLA_CAPTAIN_ROOT=%s" % c)
    print("export UMBRELLA_MIND_ROOT=%s" % m)
    print("export UMBRELLA_WBX_ROOT=%s" % w)
    print("export UMBRELLA_MIND_BUNDLE=%s" % os.path.abspath(a.mind_bundle))    # the portfolio battery reads the
    print("export UMBRELLA_WBX_BUNDLE=%s" % os.path.abspath(a.wbx_bundle))      # artefacts, never a builder path


if __name__ == "__main__":
    main()
