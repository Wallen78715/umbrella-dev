# Your Founder key — plain-language guide

Umbrella lets only YOU approve important things. It checks that with a key only you hold.

**1. Make your key (once, on your own computer).** `python3 founder_tool.py keygen MyFounderKey`
It prints your *public* key and a *fingerprint* like `A1B2 C3D4 E5F6 0718`. The folder `MyFounderKey` now holds your
*private* key. **Never send, upload, email or paste that folder or the `founder.key` file — to anyone, including AI.**
Keep a backup of the folder on a USB stick you store safely: if the key is lost, it cannot be recovered.

**2. Register it.** Send the *public* key and read the fingerprint aloud (or type it) in the conversation. Umbrella
records it only after you confirm the fingerprint — this first step is trust-on-first-use, so do it yourself.

**3. Approve things.** When Umbrella shows you a challenge or decision file, save it and run
`python3 founder_tool.py sign MyFounderKey that-file.json`, then send back what it prints. That output contains a
signature, never your private key.

**If you think the key leaked:** say so immediately. The old key is revoked and you make a new one (step 1 again).

**If WHITEBOXX is down (your ruling R-02-004).** MIND can still answer you, marked *unverified advice*. Umbrella gives
you a small "degraded read" file for each question; sign it with step 3 and send back what it prints. It is valid for
two minutes and only for that one question. Nothing that needs verification can be approved this way.
