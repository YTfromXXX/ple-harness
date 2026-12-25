# Handshake as a GraphQL mutation (design, not built)

Why a mutation: `validate_handshake_vault` consumes a nonce, so calling it twice is not the same as calling it once. Queries must be repeatable, mutations may not be.

```graphql
input HandshakeInput { payload: String! }      # the cure-handshake/v1 JSON text; it is parsed server-side, nothing is trusted from the client
type HandshakeResult { accepted: Boolean!  decision: String!  route: String!  reasons: [String!]!  loopGuardTriggered: Boolean!  isProvisional: Boolean! }
type Mutation { submitHandshake(input: HandshakeInput!): HandshakeResult! }
```
Rules: the result is the validator's result unchanged (fixed reason codes, no payload values); `isProvisional` is always true; a rejected request does not consume its nonce; a replay answers `nonce_replay` and does nothing else; there is no field that returns a key, an address or a message body. The nonce store is the SQLite file next to the server (Redis behind the same protocol later); its TTL must be at least 330 s. Transport: POST only, request size capped (the validator already refuses unknown keys), rate-limited per client, TLS only on the public hosts.

Open choices for the owner: whether the front end ever calls it (a browser would only forward what the server already received by mail) and who may call it (an authenticated service, not a page).
