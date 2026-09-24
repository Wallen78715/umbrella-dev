"""SYSTEM MANIFESTS -- how a sovereign system is described to UMBRELLA.

Every value in the two manifests below was read from the frozen artefacts in Phase 0; nothing is inferred.
A capability that is not listed here does not exist as far as UMBRELLA is concerned, and routing to it is refused.
"""
import copy

MANIFEST_VERSION = "1.0"
REQUIRED_FIELDS = ("manifestVersion", "systemId", "systemVersion", "candidateIdentity", "protocolVersions",
                   "capabilities", "notConnected", "healthContract", "evidenceContract", "failureModes", "role")
ROLES = ("REASONING", "AUTHORITY")          # extended by future systems only through a new manifest version
CAPABILITY_KINDS = ("READ", "PROTECTED_WRITE", "AUTHORITY")
AUTHORITY_REQUIREMENTS = ("SESSION", "SCOPE", "WHITEBOXX_AUTHORIZATION", "FOUNDER_CONFIRMATION")

MIND_TRUTH_CLASSES = ("OBSERVATION", "DERIVED_VIEW", "UNKNOWN", "FALSE_BELIEF", "SINCERE_BUT_FALSE",
                      "POSSIBLE_LIE_OR_ERROR", "NEEDS_REVIEW", "MIS_ATTACHED", "ORPHANED", "STALE")

MIND_MANIFEST = {
    "manifestVersion": MANIFEST_VERSION,
    "systemId": "MIND",
    "role": "REASONING",
    "systemVersion": "mind-realfilm-repair-01-candidate",
    "candidateIdentity": {
        "commit": "47f41a40c42bcfad96d158ea300e31cd4d3d77d2",
        "tree": "3f6158e212a92d7d952a1628354ab629a7da6c9c",
        "tag": "mind-realfilm-repair-01-candidate",
        "bundleSha256": "f54f6cbc06aeccb3f6907697e276d6a4e7dbadc94d01c90994aa8447c50ec181",
    },
    "protocolVersions": {"PLATFORM_API_VERSION": "1.3.0"},
    "capabilities": {
        "mind.ask": {"kind": "READ", "requires": ["SESSION", "SCOPE"],
                     "surface": "mind_language.nl.ask(platform, question)"},
        "mind.report": {"kind": "READ", "requires": ["SESSION", "SCOPE"],
                        "surface": "MindPlatform.report(kind)",
                        "kinds": {"scenes": [], "clock": [], "continuity": [], "evidence-audit": [],
                                  "epistemic-audit": [], "scorecard": [], "knowledge-audit": ["scene_ref"],
                                  "audience-lead": ["character_id", "scene_ref"]}},
        "mind.ingest": {"kind": "PROTECTED_WRITE", "requires": list(AUTHORITY_REQUIREMENTS), "enforcement": "UMBRELLA_ENFORCED",
                        "surface": "MindPlatform.ingest(text, fmt, name)"},
        "mind.anchor": {"kind": "PROTECTED_WRITE", "requires": list(AUTHORITY_REQUIREMENTS), "enforcement": "UMBRELLA_ENFORCED",
                        "surface": "MindPlatform.anchor(scene_ref, story_time, evidence_id, reason, supersede)"},
        "mind.register_source": {"kind": "PROTECTED_WRITE", "requires": list(AUTHORITY_REQUIREMENTS), "enforcement": "UMBRELLA_ENFORCED",
                                 "surface": "MindPlatform.register_source(source_id, kind, version, supplied_by, description)"},
        "mind.reveal_secret": {"kind": "PROTECTED_WRITE", "requires": list(AUTHORITY_REQUIREMENTS), "enforcement": "UMBRELLA_ENFORCED",
                               "surface": "MindPlatform.reveal_secret(...)"},
    },
    "notConnected": {
        "workstation HTTP (42 routes)": "NOT_CONNECTED -- UMBRELLA uses the Platform API only",
        "register_ingestor": "NOT_CONNECTED -- mutates the process, not the store; no bridge need",
        "Hollywood Zero": "NOT_CONNECTED on MIND's own side",
        "model provider": "NOT_CONFIGURED on MIND's own side",
        "Captain write": "FORBIDDEN on MIND's own side",
    },
    "truthClasses": list(MIND_TRUTH_CLASSES),
    "healthContract": {"operation": "MindPlatform.doctor()", "mutates": False},
    "evidenceContract": {"operation": "MindPlatform.resolve_evidence(evidence_id)",
                         "note": "entity ids are NOT stable across re-ingestion; never used as foreign keys"},
    "failureModes": ["UNAVAILABLE", "INCOMPATIBLE", "DECLINED", "REFUSED", "FAILED"],
}

WHITEBOXX_MANIFEST = {
    "manifestVersion": MANIFEST_VERSION,
    "systemId": "WHITEBOXX",
    "role": "AUTHORITY",
    "systemVersion": "whiteboxx-pre-external-01",
    "candidateIdentity": {
        "commit": "469293d8642844288186b33772b48ec6c1871119",
        "tree": "ac3f1c1a5b92e09a9c0314352c2a934961766d17",
        "tag": "whiteboxx-pre-external-01 (present in the estate bundle only; see finding F-W2)",
        "bundleSha256": "81fb7ffeadbc7f0f7a444e4e598ececb6303512b5b7a6dbd7e4018d3ad685286",
    },
    "protocolVersions": {"backbone": "backbone/loop.py + backbone/session.py at the frozen tree"},
    "capabilities": {
        "whiteboxx.session": {"kind": "AUTHORITY", "surface": "backbone.session.login / Session.state"},
        "whiteboxx.read_gate": {"kind": "AUTHORITY", "surface": "backbone.loop.BackboneRequest(path=READ).narrow"},
        "whiteboxx.protected_gate": {"kind": "AUTHORITY",
                                     "surface": "backbone.loop.AuthorityEnvelope + backbone.loop.execute"},
        "whiteboxx.claim_verdict": {"kind": "AUTHORITY",
                                    "surface": "kernel/ceiling.py make_reference, submit, accept_kernel_claim + "
                                               "kernel/whitebox_kernel.py accept_claim",
                                    "limits": "adjudicates provenance and currentness of an OPAQUE reference; never "
                                              "content, never truth (is_true is always null)",
                                    "qualification": "HISTORICAL in WHITEBOXX's own manifest; re-qualified by "
                                                     "scripts/requalify_kernel.py before use"},
    },
    "notConnected": {
        "BRAIN / CORTEX / COMMAND / COCKPIT cognition": "NOT_CONNECTED -- never presented as reasoning (Founder ruling)",
        "product/ui_server.py (First Signal UI)": "NOT_CONNECTED -- not an authority service",
        "SNAP / HOME hardware": "EXTERNAL_DEPENDENCY -- specified, not built",
        "confirm_by_human() as evidence of a human act": "REFUSED -- UMBRELLA's Founder channel is the only confirmation source",
    },
    "healthContract": {"operation": "host hello: frozen identity + import of backbone", "mutates": False},
    "evidenceContract": {"operation": "backbone.loop.result_to_observation", "note": "in-memory only in the frozen code"},
    "failureModes": ["UNAVAILABLE", "INCOMPATIBLE", "REFUSED", "NOT_EXECUTED", "FAILED", "UNKNOWN"],
}


def validate_manifest(m) -> list:
    """The future-plugin contract: a system is registrable only if this returns no violations."""
    v = [f"missing {k}" for k in REQUIRED_FIELDS if k not in m]
    if v:
        return v
    if m["manifestVersion"] != MANIFEST_VERSION:
        v.append(f"manifestVersion {m['manifestVersion']!r} is not {MANIFEST_VERSION!r}")
    if m["role"] not in ROLES:
        v.append(f"role {m['role']!r} not in {ROLES}")
    ci = m["candidateIdentity"]
    for k in ("commit", "tree"):
        if not isinstance(ci.get(k), str) or len(ci[k]) != 40:
            v.append(f"candidateIdentity.{k} must be a full 40-hex git id")
    for cid, cap in m["capabilities"].items():
        if not cid.startswith(m["systemId"].lower() + "."):
            v.append(f"capability {cid!r} is not namespaced to {m['systemId']}")
        if cap.get("kind") not in CAPABILITY_KINDS:
            v.append(f"capability {cid!r} has kind {cap.get('kind')!r}")
        if cap.get("kind") == "PROTECTED_WRITE" and set(cap.get("requires", [])) != set(AUTHORITY_REQUIREMENTS):
            v.append(f"protected capability {cid!r} must require all of {AUTHORITY_REQUIREMENTS}")
        if cap.get("kind") == "AUTHORITY" and m["role"] != "AUTHORITY":
            v.append(f"{cid!r}: only an AUTHORITY system may offer an AUTHORITY capability")
    return v


def get(system_id):
    return copy.deepcopy({"MIND": MIND_MANIFEST, "WHITEBOXX": WHITEBOXX_MANIFEST}[system_id])
