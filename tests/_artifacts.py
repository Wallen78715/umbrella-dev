"""UMBRELLA 2 Wave 1: tests that need a REAL product artefact declare it. Without the artefact the class is skipped with
the machine code EXTERNAL_ARTIFACT_MISSING -- a recorded limitation (LIMITATIONS.json), not a failure and not a pass."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from umbrella import paths  # noqa: E402


def needs(*names):
    def deco(cls):
        orig = getattr(cls, "setUpClass", None)

        @classmethod
        def setUpClass(klass):
            paths.require(*names)
            if orig is not None:
                orig.__func__(klass) if hasattr(orig, "__func__") else orig()
        cls.setUpClass = setUpClass
        cls.REQUIRES_ARTIFACTS = names
        return cls
    return deco
