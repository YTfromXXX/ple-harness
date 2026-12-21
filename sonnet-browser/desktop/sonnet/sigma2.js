/* σ2 — browser mirror of ppc_sdk/sigma2.py (Ed25519 via WebCrypto, BIP39 + SLIP-0010).
   Needs a secure context (https, localhost or file) and window.SONNET_BIP39 (bip39_english.data.js).
   The private key is imported as non-extractable: page code can sign with it, not read it. */
"use strict";
const Sigma2 = (() => {
  const PREFIX = "s2", PURPOSE = 8017, HARD = 0x80000000;
  const DOMAIN = new TextEncoder().encode("sonnetscore/1 sigma2\0");
  const enc = new TextEncoder();
  const subtle = () => {
    if (!globalThis.crypto || !crypto.subtle) throw new Error("σ2 needs a secure context (https or localhost)");
    return crypto.subtle;
  };
  const words = () => {
    const w = globalThis.SONNET_BIP39;
    if (!Array.isArray(w) || w.length !== 2048) throw new Error("BIP39 word list not loaded");
    return w;
  };
  const b64 = (u8) => btoa(String.fromCharCode(...u8)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  const unb64 = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - s.length % 4) % 4)), (c) => c.charCodeAt(0));
  const hex = (u8) => Array.from(u8, (b) => b.toString(16).padStart(2, "0")).join("");
  const cat = (...a) => { const o = new Uint8Array(a.reduce((n, x) => n + x.length, 0)); let i = 0; for (const x of a) { o.set(x, i); i += x.length; } return o; };
  const sha256 = async (u8) => new Uint8Array(await subtle().digest("SHA-256", u8));
  const hmac512 = async (key, data) => {
    const k = await subtle().importKey("raw", key, { name: "HMAC", hash: "SHA-512" }, false, ["sign"]);
    return new Uint8Array(await subtle().sign("HMAC", k, data));
  };
  const nfkd = (s) => s.normalize("NFKD");

  // ---- canonical score bytes (same as sonnetscore.canonical: sorted keys, compact) ----
  const stable = (v) => Array.isArray(v) ? "[" + v.map(stable).join(",") + "]"
    : v && typeof v === "object" ? "{" + Object.keys(v).filter((k) => v[k] !== undefined).sort().map((k) => JSON.stringify(k) + ":" + stable(v[k])).join(",") + "}"
    : JSON.stringify(v);
  const canonical = (s) => enc.encode(stable({ format: s.format, bpm: s.bpm, time: s.time, notes: s.notes }));

  // ---- BIP39 ----
  async function entropyToMnemonic(ent) {
    if (![16, 20, 24, 28, 32].includes(ent.length)) throw new Error("entropy must be 128-256 bits");
    const cs = ent.length * 8 / 32, h = (await sha256(ent))[0];
    let bits = Array.from(ent, (b) => b.toString(2).padStart(8, "0")).join("") + h.toString(2).padStart(8, "0").slice(0, cs);
    const w = words(), out = [];
    for (let i = 0; i < bits.length; i += 11) out.push(w[parseInt(bits.slice(i, i + 11), 2)]);
    return out.join(" ");
  }
  async function mnemonicToEntropy(m) {
    const ws = nfkd(m).toLowerCase().trim().split(/\s+/), w = words();
    if (![12, 15, 18, 21, 24].includes(ws.length)) throw new Error("a mnemonic has 12, 15, 18, 21 or 24 words");
    const bad = ws.filter((x) => w.indexOf(x) < 0);
    if (bad.length) throw new Error("not in the BIP39 English list: " + bad.slice(0, 3).join(", "));
    const bits = ws.map((x) => w.indexOf(x).toString(2).padStart(11, "0")).join("");
    const cs = ws.length * 11 / 33, eb = bits.slice(0, bits.length - cs);
    const ent = new Uint8Array(eb.length / 8);
    for (let i = 0; i < ent.length; i++) ent[i] = parseInt(eb.slice(i * 8, i * 8 + 8), 2);
    const want = (await sha256(ent))[0].toString(2).padStart(8, "0").slice(0, cs);
    if (want !== bits.slice(-cs)) throw new Error("checksum does not match (a word is wrong or out of order)");
    return ent;
  }
  async function newMnemonic(n = 12) {
    return entropyToMnemonic(crypto.getRandomValues(new Uint8Array(n * 11 * 32 / 33 / 8)));
  }
  async function mnemonicToSeed(m, pass = "") {
    await mnemonicToEntropy(m);
    const norm = nfkd(m).toLowerCase().trim().split(/\s+/).join(" ");
    const k = await subtle().importKey("raw", enc.encode(norm), "PBKDF2", false, ["deriveBits"]);
    return new Uint8Array(await subtle().deriveBits({ name: "PBKDF2", hash: "SHA-512", salt: enc.encode("mnemonic" + nfkd(pass)), iterations: 2048 }, k, 512));
  }

  // ---- SLIP-0010 ed25519 ----
  async function slip10(seed, path) {
    let i = await hmac512(enc.encode("ed25519 seed"), seed), key = i.slice(0, 32), chain = i.slice(32);
    for (const idx of path) {
      if (idx < HARD) throw new Error("ed25519 supports hardened derivation only");
      const ib = new Uint8Array(4); new DataView(ib.buffer).setUint32(0, idx >>> 0);
      i = await hmac512(chain, cat(new Uint8Array([0]), key, ib));
      key = i.slice(0, 32); chain = i.slice(32);
    }
    return { key, chain };
  }
  const path = (account = 0) => [(PURPOSE | HARD) >>> 0, HARD >>> 0, (account | HARD) >>> 0];

  // ---- keys ----
  const PKCS8 = Uint8Array.from([0x30, 0x2e, 0x02, 0x01, 0x00, 0x30, 0x05, 0x06, 0x03, 0x2b, 0x65, 0x70, 0x04, 0x22, 0x04, 0x20]);
  async function keyFromPrivate(priv) {
    // import once to learn the public key, then keep only a non-extractable copy
    const tmp = await subtle().importKey("pkcs8", cat(PKCS8, priv), { name: "Ed25519" }, true, ["sign"]);
    const jwk = await subtle().exportKey("jwk", tmp);
    const pub = unb64(jwk.x);
    const privateKey = await subtle().importKey("jwk", { kty: "OKP", crv: "Ed25519", d: jwk.d, x: jwk.x }, { name: "Ed25519" }, false, ["sign"]);
    jwk.d = "";
    return { privateKey, public: pub, id: await keyId(pub) };
  }
  async function generate() {
    const kp = await subtle().generateKey({ name: "Ed25519" }, false, ["sign", "verify"]);
    const pub = new Uint8Array(await subtle().exportKey("raw", kp.publicKey));
    return { privateKey: kp.privateKey, public: pub, id: await keyId(pub) };
  }
  async function keyFromMnemonic(m, pass = "", account = 0) {
    return keyFromPrivate((await slip10(await mnemonicToSeed(m, pass), path(account))).key);
  }
  const keyId = async (pub) => hex(await sha256(pub)).slice(0, 16);

  // ---- sign / verify ----
  const message = (score) => cat(DOMAIN, canonical(score));
  async function signScore(score, key) {
    const sig = new Uint8Array(await subtle().sign("Ed25519", key.privateKey, message(score)));
    return Object.assign({}, score, { sigma: `${PREFIX}:${b64(key.public)}:${b64(sig)}` });
  }
  function parse(sigma) {
    const p = String(sigma || "").split(":");
    if (p.length !== 3 || p[0] !== PREFIX) throw new Error("not a σ2 signature (s2:<key>:<sig>)");
    const pub = unb64(p[1]), sig = unb64(p[2]);
    if (pub.length !== 32 || sig.length !== 64) throw new Error("σ2: key must be 32 bytes and signature 64");
    return { pub, sig };
  }
  async function verifyScore(score, trusted = null) {
    const { pub, sig } = parse(score.sigma);
    const k = await subtle().importKey("raw", pub, { name: "Ed25519" }, false, ["verify"]);
    if (!(await subtle().verify("Ed25519", k, sig, message(score)))) throw new Error("σ2: signature does not match this score");
    const id = await keyId(pub);
    if (trusted && !trusted.includes(id)) throw new Error(`σ2: key ${id} is not registered`);
    return id;
  }

  // ---- keyreg/1: prove the key to the server at Pop Pass login (mirror of ppc_sdk/keyreg.request) ----
  const signBytes = async (key, u8) => new Uint8Array(await subtle().sign("Ed25519", key.privateKey, u8));
  async function keyregRequest(challenge, key, oldKey = null) {
    const token = String(challenge).trim();
    if (!/^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(token)) throw new Error("challenge must be the server's keyreg/1 token");
    const req = { challenge: token, pub: b64(key.public), sig: b64(await signBytes(key, cat(enc.encode("sonnet keyreg/1\0"), enc.encode(token)))) };
    if (oldKey) req.endorse = b64(await signBytes(oldKey, cat(enc.encode("sonnet keyreg/1 rotate\0"), enc.encode(token), new Uint8Array([0]), key.public)));
    return req;
  }

  // ---- keep the key on this device (IndexedDB stores the non-extractable CryptoKey) ----
  const DB = "sonnet-sigma2";
  function idb(mode, fn) {
    return new Promise((res, rej) => {
      let req;
      try { req = indexedDB.open(DB, 1); } catch (e) { rej(e); return; }
      req.onupgradeneeded = () => req.result.createObjectStore("keys");
      req.onerror = () => rej(req.error);
      req.onsuccess = () => {
        const tx = req.result.transaction("keys", mode), r = fn(tx.objectStore("keys"));
        tx.oncomplete = () => res(r && r.result); tx.onerror = () => rej(tx.error);
      };
    });
  }
  const save = (key) => idb("readwrite", (s) => s.put({ privateKey: key.privateKey, public: key.public, id: key.id }, "default"));
  const load = () => idb("readonly", (s) => s.get("default"));
  const forget = () => idb("readwrite", (s) => s.delete("default"));

  return { PREFIX, PURPOSE, canonical, entropyToMnemonic, mnemonicToEntropy, newMnemonic, mnemonicToSeed, slip10, path,
           keyFromPrivate, keyFromMnemonic, generate, keyId, signScore, verifyScore, parse, keyregRequest, save, load, forget, hex, b64 };
})();
globalThis.Sigma2 = Sigma2;
