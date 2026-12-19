"""TAG GUARD: a candidate tag is refused for a dirty worktree, a missing token, no clean room, an identity mismatch,
code changed after the clean room, a red room or red portability, or a stale claim; records-only changes are allowed."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import tag_candidate as TG  # noqa: E402

GREEN = {"identity": {"matches": True}, "gate": {"suiteWithoutArtefacts": {"exit": 0}, "labFaults": {"exit": 0}}, "portability": {"env-cleared": {"exit": 0}, "tz-changed": {"exit": 0}}}


class TagGuard(unittest.TestCase):
    def test_tg01_a_green_room_with_records_only_changes_may_be_tagged(self):
        self.assertEqual(TG.decide(GREEN, "h", ["evidence/lab-cleanroom.json", "FOUNDATION.json", "exports/x.json"], [], False, True), [])

    def test_tg02_every_reason_to_refuse_is_named(self):
        cases = [("code changed", dict(GREEN), ["umbrella/lab/policy/compiler.py"], [], False, True, "CODE_CHANGED_AFTER_THE_CLEAN_ROOM"),
                 ("no room", None, [], [], False, True, "NO_CLEAN_ROOM_RECORD"),
                 ("identity", dict(GREEN, identity={"matches": False}), [], [], False, True, "CLEAN_ROOM_IDENTITY_MISMATCH"),
                 ("red room", dict(GREEN, gate={"suiteWithoutArtefacts": {"exit": 1}, "labFaults": {"exit": 0}}), [], [], False, True, "CLEAN_ROOM_NOT_GREEN"),
                 ("red portability", dict(GREEN, portability={"locale-C": {"exit": 1}}), [], [], False, True, "PORTABILITY_NOT_GREEN"),
                 ("stale", dict(GREEN), [], ["x"], False, True, "STALE_CLAIMS"), ("dirty", dict(GREEN), [], [], True, True, "WORKTREE_DIRTY"), ("token", dict(GREEN), [], [], False, False, "NO_WRITER_TOKEN")]
        for name, room, changed, stale, dirty, tok, code in cases:
            with self.subTest(name):
                self.assertTrue(any(w.startswith(code) for w in TG.decide(room, "h", changed, stale, dirty, tok)), name)


if __name__ == "__main__":
    unittest.main()
