# Mobile ports (Android / Go, iOS / Swift): what a port must reproduce

`conformance_vectors.json` (made by `tools/make_vectors.py`) fixes the byte-level behaviour that a Go or Swift port of luna-6's memory and of the sigma2 signatures has to match:
- the **canonical JSON** (sorted keys, no spaces, non-ASCII written as itself, no HTML escaping, no `\/` escaping; Go: `SetEscapeHTML(false)` and sorted map keys; Swift: `.sortedKeys` + `.withoutEscapingSlashes`, and check non-ASCII output);
- the **luna-6 hash chain** (three lines, including a query with `<`, `&`, `"` and `/`);
- the **paper signature** (domain prefix + SHA-256 digest, Ed25519 over those bytes, base64url without padding) and its tamper case;
- the **hand-over statement** (both holders sign the same canonical body).
The test `tests/backend/test_mobile_vectors.py` checks the vectors with plain `hashlib` and `cryptography`, not with the project's own code, so they describe the format, not one implementation. The signing seeds are public test phrases: never use them for a real signature.

Not decided or built: the Android / iOS apps themselves, how the apps get the data (the local endpoint on the device, or a remote one), and where a user's key lives on a phone (the platform key store, never a file in the repository).
