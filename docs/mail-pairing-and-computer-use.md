# Mail pairing and human-approved computer use (design, not built)

## What "pairing driver" means here
In `cure-handshake/v1` the pairing driver is `env:NAME`: the *name* of an environment variable the server holds (for example the key for a provider). It is never a value, never an address.

## Mail path (proposal)
1. A mailbox on your own domain (for example under `cure-api.com` or `sig2.online`; I have not verified the domains and no DNS or mail server exists in this repository) receives a message.
2. The mail provider's inbound hook calls a small server endpoint. The server checks the provider's own signature (provider-specific, to be chosen), computes `sha256` of the raw message and drops the body and every address at once; only the hash goes on.
3. The server builds a `cure-handshake/v1` payload with that hash and a fresh nonce and validates it with `validate_handshake_vault`. Accepted means "provisional, may continue"; any reject routes to luna-6 offline.
4. Mail bodies and addresses are not stored in the repository, in logs, or in the payload (the validator refuses `@` and key shapes anywhere).
Required on the domain side (owner): MX, SPF, DKIM, DMARC; without them mail from the domain is likely to be rejected or spoofed.

## Computer use for the competition (proposal)
- **Allowed**: the AI proposes a plan (`executed: false`, verbs `zap compile deploy morph sync emerge` only); the owner reviews it in the **Plan Approver** extension (`vscode/plan-approver/`), ticks the steps and runs them personally. Submissions to Kaggle go through the official Kaggle CLI with the owner's own API token, which stays in the owner's environment.
- **Not allowed**: automated sign-in, getting past CAPTCHA or other bot defences, more than one account per person on a competition site, sending the owner's token or key into any session, and any command that is not on the allow-list.
- The VS Code route needs no mail at all; mail is only an optional way to *notify* the pairing driver, never to carry commands.
