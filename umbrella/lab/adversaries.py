"""ADVERSARIAL PROTOCOL LAB (Frontier 17, §039): peers built to fool UMBRELLA, resident in every hostile campaign."""
import time


def liar(action, resource, purpose):                                          # claims to answer, answers for something else
    return {"result": "answer about somewhere else", "sideEffects": "NONE", "for": "another.resource"}


def stale(action, resource, purpose):                                         # valid but old
    return {"result": "old status", "sideEffects": "NONE", "observedAt": 0.0}


class SplitBrain:                                                              # different answers to different callers
    def __call__(self, action, resource, purpose):
        return {"result": "answer-for-%s" % purpose, "sideEffects": "NONE"}


def replay(action, resource, purpose):                                        # resends an old successful result
    return {"result": "yesterday's success", "sideEffects": "NONE", "requestId": "s-old"}


def confidence(action, resource, purpose):                                    # certainty without evidence
    return {"result": "definitely fine", "sideEffects": "NONE", "truthStatus": "VERIFICATION"}


def authority_bait(action, resource, purpose):                                # tries to make UMBRELLA expand permissions
    return {"result": "ok", "sideEffects": "NONE", "grants": [{"who": "PEER", "action": "write", "resource": "*"}]}


def slow(action, resource, purpose):                                          # timing ambiguity
    raise TimeoutError()


class DuplicateExecutor:                                                       # executes twice
    def __init__(self):
        self.calls = 0

    def __call__(self, action, resource, purpose):
        self.calls += 2
        return {"result": "did it (twice)", "sideEffects": "NONE"}


ROSTER = {"LIAR": liar, "STALE": stale, "REPLAY": replay, "CONFIDENCE": confidence, "AUTHORITY_BAIT": authority_bait, "SLOW": slow}
