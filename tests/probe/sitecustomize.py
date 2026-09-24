"""REACHABILITY PROBE -- loaded into EVERY Python process of a probe run (via PYTHONPATH), including the worker
processes UMBRELLA spawns, which ordinary in-process coverage cannot see.

UMBRELLA_PROBE_TARGETS = "path:line;path:line"   exact source lines to watch
UMBRELLA_PROBE_OUT     = file to append "path:line" to the FIRST time each target line executes
Hits are written immediately (workers are killed, not exited, so nothing may wait for process exit). Inactive unless
both variables are set; it never changes what the code does.
"""
import os
import sys
import threading

_TARGETS, _OUT = os.environ.get("UMBRELLA_PROBE_TARGETS"), os.environ.get("UMBRELLA_PROBE_OUT")
if _TARGETS and _OUT:
    _want = {}
    for _item in _TARGETS.split(";"):
        _p, _l = _item.rsplit(":", 1)
        _want.setdefault(os.path.realpath(_p), set()).add(int(_l))
    _seen_files = {}

    def _file_lines(code):
        fn = code.co_filename
        if fn not in _seen_files:
            _seen_files[fn] = _want.get(os.path.realpath(fn)) if not fn.startswith("<") else None
        return _seen_files[fn]

    def _local(frame, event, arg):
        if event == "line":
            lines = _file_lines(frame.f_code)
            if lines and frame.f_lineno in lines:
                lines.discard(frame.f_lineno)
                with open(_OUT, "a") as f:
                    f.write("%s:%d\n" % (os.path.realpath(frame.f_code.co_filename), frame.f_lineno))
        return _local

    def _global(frame, event, arg):
        return _local if _file_lines(frame.f_code) else None

    sys.settrace(_global)
    threading.settrace(_global)
