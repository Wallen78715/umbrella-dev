"""CAUSAL ORDER (Track 2 §025): transport order is not semantic order. A message names what must be applied before
it ("after"); it waits until those are applied. A dependency that never arrives leaves the message PENDING, reported
as ORDERING_UNRESOLVED -- it is never applied out of order to make progress."""


class CausalInbox:
    def __init__(self):
        self.applied, self.pending, self.log = set(), {}, []

    def receive(self, msg_id, after=()):
        self.pending[msg_id] = tuple(after)
        progressed = True
        while progressed:
            progressed = False
            for mid, deps in list(self.pending.items()):
                if all(d in self.applied for d in deps):
                    self.applied.add(mid)
                    self.log.append(mid)
                    del self.pending[mid]
                    progressed = True
        return list(self.log)

    def unresolved(self):
        return {mid: [d for d in deps if d not in self.applied] for mid, deps in self.pending.items()}
