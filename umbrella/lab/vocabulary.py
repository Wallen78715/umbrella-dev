"""UMBRELLA LANGUAGE (§154): ONE action vocabulary for every lab. 'mutate' in the inherited kernel means 'write' here;
'execute'/'act' are external effects; only a human may 'authorize'."""
ACTIONS = ("read", "ask", "answer", "advise", "verify", "write", "execute", "act", "authorize")
ACTION_RANK = {"read": 0, "ask": 0, "answer": 0, "advise": 1, "verify": 1, "write": 2, "execute": 3, "act": 3, "authorize": 4}   # consequence order, shared by every lab
ALIASES = {"mutate": "write"}


def normalize(action):
    return ALIASES.get(action, action)
