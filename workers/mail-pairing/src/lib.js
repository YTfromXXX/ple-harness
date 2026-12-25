// Pure, injectable logic of the mail-pairing Worker. Nothing here logs, stores or forwards message content.
const MAX_RAW_BYTES = 1024 * 1024;           // pairing mail is a notification, not an attachment carrier
const MAX_HEADER_BYTES = 64 * 1024;
const TRUSTED_AUTHSERV = "mx.cloudflare.net";
const ALLOWED_HOSTS = ["cure-api.com"];
const REJECT = { tooBig: "message too large", auth: "authentication failed", other: "not accepted" };

const b64url = (bytes) => btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");

async function readCapped(stream, cap) {
  const reader = stream.getReader();
  const chunks = [];
  let n = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    n += value.byteLength;
    if (n > cap) { await reader.cancel(); throw new Error("too_big"); }
    chunks.push(value);
  }
  const out = new Uint8Array(n);
  let o = 0;
  for (const c of chunks) { out.set(c, o); o += c.byteLength; }
  return out;
}

/** Unfolded header lines of the top header block, in order, as [name(lower-case), value]. */
function topHeaders(raw) {
  const text = new TextDecoder("latin1").decode(raw.subarray(0, Math.min(raw.byteLength, MAX_HEADER_BYTES)));
  const end = text.search(/\r?\n\r?\n/);
  const block = end === -1 ? text : text.slice(0, end);
  const lines = block.split(/\r?\n/).reduce((acc, l) => { if (/^[ \t]/.test(l) && acc.length) acc[acc.length - 1] += " " + l.trim(); else acc.push(l); return acc; }, []);
  return lines.map((l) => { const i = l.indexOf(":"); return i < 1 ? null : [l.slice(0, i).trim().toLowerCase(), l.slice(i + 1).trim()]; }).filter(Boolean);
}

/** The FIRST Authentication-Results header (the one Email Routing prepends), only if its authserv-id is the trusted one. Later copies are sender-controlled and ignored. */
function authResults(headers) {
  const first = headers.find(([n]) => n === "authentication-results");
  if (!first) return null;
  const parts = first[1].split(";").map((s) => s.trim());
  if (parts[0].toLowerCase() !== TRUSTED_AUTHSERV) return null;
  const r = {};
  for (const p of parts.slice(1)) { const m = /^([a-z]+)=([a-z]+)/i.exec(p); if (m && !(m[1].toLowerCase() in r)) r[m[1].toLowerCase()] = m[2].toLowerCase(); }
  return r;
}

const passes = (ar) => ar !== null && ar.dmarc === "pass" && (ar.spf === "pass" || ar.dkim === "pass");

async function sha256Hex(bytes) { return hex(await crypto.subtle.digest("SHA-256", bytes)); }

async function hmacHex(keyBytes, bodyBytes) {
  const k = await crypto.subtle.importKey("raw", keyBytes, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return hex(await crypto.subtle.sign("HMAC", k, bodyBytes));
}

function certId(now, hash) {
  const d = new Date(now * 1000).toISOString().slice(0, 10).replace(/-/g, "");
  return "cert_" + d + "_" + String(parseInt(hash.slice(0, 6), 16) % 1000).padStart(3, "0");
}

/** cure-handshake/v1 body: the hash of the raw message and nothing else about it. */
async function buildPayload(raw, now, rand) {
  const hash = await sha256Hex(raw);
  return {
    schema: "cure-handshake/v1", direction: "oracle_to_vm_vault", cert_id: certId(now, hash), nonce: b64url(rand(24)),
    timestamp_utc: new Date(now * 1000).toISOString().replace(/\.\d{3}Z$/, "Z"),
    routing_meta: { area: "sig2", code_namespace: "COMMUNICATE", pairing_driver: "env:GEMINI_FLASH_API_KEY", botanical_set: "default" },
    rack_binding: { subgraph: "apollo_book_rack", allowed_color_letters: ["S", "R", "B", "P"], default_channel_id: 1, fallback_mode: "luna-6" },
    mail_digest: { algo: "sha256", raw_message_hash: hash, route_type: "prompt_cure_api" },
    guardrails: { popkivy_mod_range: [0.9, 1.07], loop_guard: true, allow_raw_secrets: false, is_provisional: true },
  };
}

function endpoint(url) {
  const u = new URL(url);
  if (u.protocol !== "https:" || !ALLOWED_HOSTS.includes(u.hostname) || u.username || u.password || u.port || u.search || u.hash) throw new Error("bad_endpoint");
  return u.toString();
}

/** deps: {fetch, now (seconds), rand (n -> Uint8Array)}. Returns a fixed status string; never the message, an address or the key. */
async function handle(message, env, deps) {
  if (!(message.rawSize <= MAX_RAW_BYTES)) { message.setReject(REJECT.tooBig); return "rejected_size"; }
  let raw;
  try { raw = await readCapped(message.raw, MAX_RAW_BYTES); } catch { message.setReject(REJECT.tooBig); return "rejected_size"; }
  if (!passes(authResults(topHeaders(raw)))) { message.setReject(REJECT.auth); return "rejected_auth"; }
  let url;
  try { url = endpoint(env.HANDSHAKE_URL); } catch { return "error_config"; }
  if (typeof env.HANDSHAKE_HMAC_KEY !== "string" || env.HANDSHAKE_HMAC_KEY.length < 32) return "error_config";
  const body = new TextEncoder().encode(JSON.stringify(await buildPayload(raw, deps.now(), deps.rand)));
  const sig = await hmacHex(new TextEncoder().encode(env.HANDSHAKE_HMAC_KEY), body);
  let res;
  try {
    res = await deps.fetch(url, { method: "POST", redirect: "manual", headers: { "content-type": "application/json", "x-handshake-signature": sig }, body });
  } catch { return "error_network"; }
  return res.status >= 200 && res.status < 300 ? "posted" : "error_upstream";
}

export { MAX_RAW_BYTES, TRUSTED_AUTHSERV, ALLOWED_HOSTS, REJECT, topHeaders, authResults, passes, sha256Hex, hmacHex, buildPayload, endpoint, handle, readCapped };
