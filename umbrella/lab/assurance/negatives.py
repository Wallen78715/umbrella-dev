"""NEGATIVE TESTS BY ASSERTION, NOT BY NAME (Grand Discovery 1, q5). A test is NEGATIVE when it asserts a refusal or an
absence: assertRaises (also as a context manager), assertFalse, assertNotIn, or an assertion that mentions a refusal code
(REFUSED, HOLD, DENY, STALE, UNKNOWN, ...). A name that sounds negative proves nothing; neither does a name that does not."""
import ast
import re

CODES = re.compile(r"^(REFUSED|HOLD|FAILED|DENY|DENIED|NOT_|UNKNOWN|OUTCOME_UNKNOWN|UNAVAILABLE|STALE|EXPIRED|REVOKED|SUPERSEDED|INVALID|MALFORMED|MISSING|ILLEGAL|DUPLICATE|INCOMPLETE|"
                   r"AUTHORITY|PRIVACY|FRESHNESS|WORDING|EVIDENCE|SCHEMA|EPISTEMICS|VERSION|FAILURE|CONFLICT|KILLED|ESCALATED|TIME_LIMIT|RESOURCE_LIMIT|OUTSIDE_ENVELOPE|DATA_LIMIT|CYCLE|"
                   r"TYPE_VIOLATION|DEVICE_TRUST|NO_|SKIPPED|FUTURE|REQUEST_TOO_LARGE|CORRELATION|IDENTITY_PROOF|POLICY_|CAPABILITY_VERSION|HUMAN_APPROVAL|RESULT_MISBOUND|REPLAYED|SIDE_EFFECT|"
                   r"SPOOFED|FORGED|BAD_|UNSUPPORTED|IRREVERSIBLE|PARTIALLY|TRUNCATED|CHAIN_BROKEN|RECORD_ALTERED|SEQUENCE_BROKEN|MISMATCH|FAILED_QUARANTINE|INTEGRITY_FAILED|CRASH|"
                   r"UNSIGNED|UNKNOWN_SIGNER|REGISTRY_MISMATCH|CLEAN_ROOM_|INHERITED_RECORD_DOES_NOT_MATCH|CODE_CHANGED|WORKTREE_DIRTY|NO_WRITER|PORTABILITY_NOT_GREEN|STALE_CLAIMS|"
                   r"EVENT_LOG_|CAUSAL_|CIRCUIT_|MALFORMED_STEP|PEER_ANSWERED_UNKNOWN)")                    # codes added by the waves since the classifier was written
NEGATIVE_CALLS = ("assertRaises", "assertRaisesRegex", "assertFalse", "assertNotIn", "assertIsNone")


def is_negative(fn):
    for node in ast.walk(fn):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in NEGATIVE_CALLS:
                return True
            if node.func.attr.startswith("assert"):
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and CODES.match(sub.value):
                        return True
    return False


def classify_source(source):
    """{test name: negative?} for every test_* method in a test module's source."""
    out = {}
    for c in ast.parse(source).body:
        if isinstance(c, ast.ClassDef):
            for n in c.body:
                if isinstance(n, ast.FunctionDef) and n.name.startswith("test_"):
                    out["%s.%s" % (c.name, n.name)] = is_negative(n)
    return out
