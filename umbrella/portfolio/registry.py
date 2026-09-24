"""PROJECT REGISTRY (§007-§013, §034, §047-§048, §088, §113).

Every manifest field is a FACT with a provenance class:
  OBSERVED     read mechanically from an artefact available to this session (with the evidence that shows it)
  USER_STATED  stated by the Founder; no artefact here confirms it
  DERIVED      computed from OBSERVED facts
  UNKNOWN      nobody knows yet
A USER_STATED status can never be promoted to OBSERVED by editing the registry: `observe()` requires evidence, and
a status fact is OBSERVED only when an intake of a real artefact produced it. Registration grants no work: a newly
registered project is read-only until a signed Founder decision enables work.
"""
import json
import os
import shutil
import subprocess
import tempfile

from . import MANIFEST_SCHEMA
from ..canonical import digest

FACT_CLASSES = ("OBSERVED", "USER_STATED", "DERIVED", "UNKNOWN")
MATURITY = ("DISCOVERED", "REGISTERED", "RECOVERABLE", "FUNCTIONAL", "PARTIAL", "INTEGRATION_READY",
            "REVIEW_CANDIDATE", "INDEPENDENT_REVIEW_PENDING", "ASSURED", "PRODUCTION_READY", "BLOCKED_EXTERNAL",
            "LEGACY", "RETIRED", "FROZEN", "EXPERIMENTAL", "ARTIFACT_MISSING", "ROLE_CANON_REQUIRED", "MODELED")
STAGES = ("DISCOVERED", "REGISTERED", "REPRODUCED", "CONNECTED_READONLY", "WORK_ENABLED", "REPAIR_ENABLED",
          "BUILD_ENABLED", "RELEASE_PIPELINE_ENABLED")
WORK_STAGES = STAGES[STAGES.index("WORK_ENABLED"):]
CLASSES = ("BRAIN", "INFRASTRUCTURE", "OPERATIONS", "AGENT", "PRODUCT", "EXTERNAL_ADAPTER", "COMPONENT")
CELL_STATES = ("NOT_NEEDED", "ARTIFACT_REQUIRED", "CONTRACT_READY", "READ_ONLY", "CONNECTED", "WORK_ENABLED",
               "BLOCKED", "PROHIBITED", "EXPERIMENTAL")           # Order 02 §080
EVIDENCED_CELLS = ("READ_ONLY", "CONNECTED", "WORK_ENABLED", "EXPERIMENTAL")   # contact must be proven, not configured


class RegistryViolation(ValueError):
    pass


def fact(value, cls, evidence=None):
    if cls not in FACT_CLASSES:
        raise RegistryViolation("undeclared fact class %r" % cls)
    if cls in ("OBSERVED", "DERIVED") and not evidence:
        raise RegistryViolation("an %s fact needs evidence" % cls)
    return {"value": value, "class": cls, "evidence": evidence}


def new_manifest(project_id, name, project_class, *, maturity, maturity_class="USER_STATED", maturity_evidence=None,
                 notes=None):
    if project_class not in CLASSES:
        raise RegistryViolation("undeclared class %r" % project_class)
    if maturity not in MATURITY:
        raise RegistryViolation("undeclared maturity %r" % maturity)
    return {"schema": MANIFEST_SCHEMA, "projectId": project_id, "name": name, "class": project_class,
            "maturity": fact(maturity, maturity_class, maturity_evidence),
            "stage": "REGISTERED", "source": fact(None, "UNKNOWN"), "capabilities": [], "blockers": [],
            "recovery": fact(None, "UNKNOWN"), "review": fact("NOT_STARTED", "USER_STATED"),
            "allowedOperations": ["read"], "prohibitedOperations": ["write", "deploy", "publish"],
            "relationships": [], "notes": list(notes or [])}


def observe(manifest, field, value, evidence):
    """Record a mechanically established fact. This is the ONLY way a field becomes OBSERVED."""
    if not evidence:
        raise RegistryViolation("observe() requires evidence for %s" % field)
    manifest[field] = fact(value, "OBSERVED", evidence)
    return manifest


def enable_work(manifest, stage, decision_ok):
    """Work stages need a verified, signed Founder decision; registration alone never grants them (§013)."""
    if stage in WORK_STAGES and not decision_ok:
        raise RegistryViolation("%s needs a signed Founder decision for %s" % (stage, manifest["projectId"]))
    manifest["stage"] = stage
    if stage in WORK_STAGES:
        manifest["allowedOperations"] = sorted(set(manifest["allowedOperations"]) | {"branch", "test"})
    return manifest


def intake_git_bundle(bundle, commit, expected_sha256=None, test_command=None, runs=1):
    """§008 intake of a git artefact in a DISPOSABLE clone: checksum, identity, file count, optional reproduction.
    Returns observations with evidence; it never modifies the artefact."""
    obs = {"bundle": bundle}
    sha = subprocess.run(["sha256sum", bundle], capture_output=True, text=True).stdout.split()[0]
    obs["sha256"] = sha
    if expected_sha256 and sha != expected_sha256:
        raise RegistryViolation("bundle sha256 %s does not match the expected %s" % (sha, expected_sha256))
    work = tempfile.mkdtemp(prefix="intake-")
    try:
        return _intake_in(work, bundle, commit, obs, test_command, runs)
    finally:
        shutil.rmtree(work, ignore_errors=True)       # F-U89: a clone per intake, never left behind


def _intake_in(work, bundle, commit, obs, test_command, runs):
    repo = os.path.join(work, "r")
    subprocess.run(["git", "clone", "-q", bundle, repo], check=True, capture_output=True)
    if subprocess.run(["git", "cat-file", "-e", commit + "^{commit}"], cwd=repo, capture_output=True).returncode != 0:
        raise RegistryViolation("commit %s is not in this bundle" % commit)
    subprocess.run(["git", "-c", "advice.detachedHead=false", "checkout", "-q", commit], cwd=repo, check=True,
                   capture_output=True)                  # the intake owns git's output; nothing leaks (F-U56)
    g = lambda *a: subprocess.run(["git", *a], cwd=repo, capture_output=True, text=True).stdout.strip()
    obs.update(commit=g("rev-parse", "HEAD"), tree=g("rev-parse", "HEAD^{tree}"),
               files=len(g("ls-files").splitlines()), tags=g("tag", "--points-at", "HEAD").split())
    if test_command:
        results = []
        for _ in range(runs):
            p = subprocess.run(test_command, cwd=repo, shell=True, capture_output=True, text=True, timeout=1800,
                               env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
            lines = p.stderr.strip().splitlines()
            summary = [ln for ln in lines if ln.startswith("Ran ") or ln in ("OK",) or ln.startswith("FAILED")]
            results.append({"returncode": p.returncode, "tail": " / ".join(summary) or (lines or [""])[-1]})
        obs["reproduction"] = {"command": test_command, "runs": results,
                               "clean_after": g("status", "--porcelain", "--untracked-files=no") == ""}
    obs["intakeDigest"] = digest({k: v for k, v in obs.items() if k != "bundle"})
    return obs


class Registry:
    def __init__(self, directory):
        self.dir = directory
        os.makedirs(directory, exist_ok=True)

    def path(self, pid):
        return os.path.join(self.dir, pid + ".json")

    def save(self, manifest):
        validate(manifest)
        with open(self.path(manifest["projectId"]), "w") as f:
            json.dump(manifest, f, indent=1, sort_keys=True)

    def load(self, pid):
        with open(self.path(pid)) as f:
            m = json.load(f)
        validate(m)
        return m

    def all(self):
        return [self.load(f[:-5]) for f in sorted(os.listdir(self.dir)) if f.endswith(".json")]


def validate(m):
    required = {"schema", "projectId", "name", "class", "maturity", "stage", "source", "capabilities", "blockers",
                "recovery", "review", "allowedOperations", "prohibitedOperations", "relationships", "notes"}
    if set(m) != required:
        raise RegistryViolation("manifest fields differ from schema %s: %s" % (MANIFEST_SCHEMA, sorted(set(m) ^ required)))
    if m["schema"].split(".")[0] != MANIFEST_SCHEMA.split(".")[0]:
        raise RegistryViolation("unsupported manifest schema %s" % m["schema"])
    for k in ("maturity", "source", "recovery", "review"):
        f = m[k]
        if f["class"] not in FACT_CLASSES or (f["class"] in ("OBSERVED", "DERIVED") and not f["evidence"]):
            raise RegistryViolation("%s.%s: %s without evidence" % (m["projectId"], k, f["class"]))
    if m["stage"] in WORK_STAGES and "write" in m["prohibitedOperations"] and "branch" not in m["allowedOperations"]:
        raise RegistryViolation("inconsistent work stage")
    return m


def assignable(agent_manifest):
    """§006/§022: an agent may receive work only if it EXISTS AND RUNS -- an observed, FUNCTIONAL agent. A role that is
    merely known (ROLE_CANON_REQUIRED) or merely modelled (MODELED, e.g. the recovered lions) takes no work."""
    m = agent_manifest["maturity"]
    return agent_manifest["class"] == "AGENT" and m["value"] == "FUNCTIONAL" and m["class"] == "OBSERVED"


def matrix_cell(state, evidence=None):
    """§080/§088: any cell claiming contact (read-only, connected, work-enabled, experimental) needs evidence of a
    passing probe or test -- configured is not connected, and a contract is not contact."""
    if state not in CELL_STATES:
        raise RegistryViolation("undeclared cell state %r" % state)
    if state in EVIDENCED_CELLS and not evidence:
        raise RegistryViolation("%s requires evidence of a passing probe or test" % state)
    return {"state": state, "evidence": evidence}
