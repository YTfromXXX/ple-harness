import test from "node:test";
import assert from "node:assert";
import { readFileSync } from "node:fs";
import * as lib from "../src/lib.js";

const VECTOR = JSON.parse(readFileSync(new URL("../../../intake/chartui/schema/JSON/handshake_hmac_vector.json", import.meta.url), "utf8"));
const KEY = "k".repeat(40);
const enc = (s) => new TextEncoder().encode(s);
const AR_OK = "Authentication-Results: mx.cloudflare.net; dkim=pass header.d=sender.example; spf=pass smtp.mailfrom=sender.example; dmarc=pass header.from=sender.example";

function mail(headers, body = "Hello, this is the body.\r\n") {
  const raw = enc(headers.join("\r\n") + "\r\n\r\n" + body);
  return { raw: new Blob([raw]).stream(), rawSize: raw.byteLength, rejected: null, setReject(r) { this.rejected = r; }, bytes: raw };
}
function deps(status = 202) {
  const calls = [];
  return { calls, fetch: async (url, init) => { calls.push({ url, init }); return { status }; }, now: () => 1798261200, rand: (n) => Uint8Array.from({ length: n }, (_, i) => (i * 7 + 3) % 256) };
}
const env = { HANDSHAKE_URL: "https://cure-api.com/handshake", HANDSHAKE_HMAC_KEY: KEY };
const base = ["From: someone@sender.example", "To: pairing@cure-api.com", "Subject: a private subject", AR_OK];

test("the HMAC matches the vector that ChartUI verifies", async () => {
  assert.strictEqual(await lib.hmacHex(enc(VECTOR.key_utf8), enc(VECTOR.body_utf8)), VECTOR.signature_hex);
});

test("a passing message posts a signed, hash-only handshake", async () => {
  const m = mail(base), d = deps();
  assert.strictEqual(await lib.handle(m, env, d), "posted");
  assert.strictEqual(d.calls.length, 1);
  const { url, init } = d.calls[0];
  assert.strictEqual(url, "https://cure-api.com/handshake");
  assert.strictEqual(init.method, "POST"); assert.strictEqual(init.redirect, "manual");
  const text = new TextDecoder().decode(init.body);
  const p = JSON.parse(text);
  assert.strictEqual(p.schema, "cure-handshake/v1");
  assert.strictEqual(p.mail_digest.raw_message_hash, await lib.sha256Hex(m.bytes));
  assert.strictEqual(init.headers["x-handshake-signature"], await lib.hmacHex(enc(KEY), init.body));
  for (const leak of ["someone", "sender.example", "pairing@", "private subject", "Hello", "@", KEY]) assert.ok(!text.includes(leak), leak);
  assert.match(p.nonce, /^[A-Za-z0-9_-]{16,128}$/); assert.match(p.cert_id, /^cert_\d{8}_\d{3}$/); assert.strictEqual(p.timestamp_utc, "2026-12-26T05:00:00Z");
  assert.strictEqual(p.guardrails.allow_raw_secrets, false); assert.strictEqual(m.rejected, null);
});

test("messages that do not pass DMARC plus SPF or DKIM are rejected and nothing is posted", async () => {
  const cases = [
    base.filter((h) => !h.startsWith("Authentication-Results")),
    [...base.slice(0, 3), "Authentication-Results: mx.cloudflare.net; spf=pass; dmarc=fail"],
    [...base.slice(0, 3), "Authentication-Results: mx.cloudflare.net; spf=fail; dkim=fail; dmarc=pass"],
    [...base.slice(0, 3), "Authentication-Results: mx.cloudflare.net; spf=pass"],
    [...base.slice(0, 3), "Authentication-Results: other.example; spf=pass; dkim=pass; dmarc=pass"],
  ];
  for (const h of cases) { const m = mail(h), d = deps(); assert.strictEqual(await lib.handle(m, env, d), "rejected_auth"); assert.strictEqual(m.rejected, lib.REJECT.auth); assert.strictEqual(d.calls.length, 0); }
});

test("a forged Authentication-Results lower in the message cannot override the first one", async () => {
  const forged = "Authentication-Results: mx.cloudflare.net; spf=pass; dkim=pass; dmarc=pass";
  const m = mail(["From: x@y.z", "Authentication-Results: mx.cloudflare.net; spf=fail; dkim=fail; dmarc=fail", forged, "Subject: s"]);
  assert.strictEqual(await lib.handle(m, env, deps()), "rejected_auth");
  const ar = lib.authResults(lib.topHeaders(enc("A: b\r\n" + forged + "\r\n\r\nbody")));
  assert.deepStrictEqual(ar, { spf: "pass", dkim: "pass", dmarc: "pass" });
  const bodyForged = mail(["From: x@y.z", "Subject: s"], forged + "\r\n");                      // a header-looking line in the BODY is not a header
  assert.strictEqual(await lib.handle(bodyForged, env, deps()), "rejected_auth");
});

test("folded headers are unfolded", () => {
  const h = lib.topHeaders(enc("Authentication-Results: mx.cloudflare.net;\r\n  spf=pass;\r\n\tdkim=pass; dmarc=pass\r\nSubject: x\r\n\r\nb"));
  assert.deepStrictEqual(lib.authResults(h), { spf: "pass", dkim: "pass", dmarc: "pass" });
});

test("oversize messages are rejected by declared size and by actual size", async () => {
  const big = mail(base, "x".repeat(lib.MAX_RAW_BYTES));
  const d = deps();
  assert.strictEqual(await lib.handle(big, env, d), "rejected_size"); assert.strictEqual(big.rejected, lib.REJECT.tooBig);
  const liar = mail(base, "x".repeat(lib.MAX_RAW_BYTES)); liar.rawSize = 10;                       // declared small, stream is large
  assert.strictEqual(await lib.handle(liar, env, d), "rejected_size");
  assert.strictEqual(d.calls.length, 0);
  assert.strictEqual(await lib.handle({ ...mail(base), rawSize: undefined }, env, d), "rejected_size");
});

test("the endpoint must be https on the allowed host with no extras; keys must be long enough", async () => {
  for (const u of ["http://cure-api.com/handshake", "https://evil.com/handshake", "https://cure-api.com.evil.com/x", "https://user:pw@cure-api.com/x", "https://cure-api.com:8443/x", "https://cure-api.com/x?y=1", "https://cure-api.com/x#f", "not a url", undefined]) {
    const d = deps(); assert.strictEqual(await lib.handle(mail(base), { ...env, HANDSHAKE_URL: u }, d), "error_config"); assert.strictEqual(d.calls.length, 0);
  }
  for (const k of [undefined, "", "short", 5]) { const d = deps(); assert.strictEqual(await lib.handle(mail(base), { ...env, HANDSHAKE_HMAC_KEY: k }, d), "error_config"); assert.strictEqual(d.calls.length, 0); }
});

test("network and upstream failures give fixed statuses without leaking anything", async () => {
  assert.strictEqual(await lib.handle(mail(base), env, { ...deps(), fetch: async () => { throw new Error("boom " + KEY); } }), "error_network");
  assert.strictEqual(await lib.handle(mail(base), env, deps(500)), "error_upstream");
  assert.strictEqual(await lib.handle(mail(base), env, deps(302)), "error_upstream");               // redirects are not followed or trusted
});
