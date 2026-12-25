"""Signed story packs (.ppcpack) for distributing PPC expansion stories online.

A pack is a zip holding:

    manifest.json    pack metadata, chapters (story text + code block),
                     and the SHA-256 of every asset
    signature.json   {"alg": "Ed25519", "public_key": <hex>, "sig": <hex>}
    assets/...       optional files (models, story text, images)

The signature covers the canonical JSON of the manifest, and the manifest
pins every asset by hash, so one signature covers the whole pack.

load_pack() refuses a pack unless: the signer's key is in the caller's
trusted set, the signature verifies, every asset matches its hash, there
are no unlisted files, the zip is within size limits with safe paths, and
every chapter's code parses and applies against the item catalog.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import stat
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from ppc_sdk import PACK_FORMAT, SDK_VERSION
from ppc_sdk.codes import Phase, parse
from ppc_sdk.items import ItemCatalog, builtin_catalog
from ppc_sdk.runtime import apply_codes

MAX_ENTRIES = 256
MAX_TOTAL_BYTES = 32 * 1024 * 1024
MAX_MANIFEST_BYTES = 256 * 1024
MAX_CHAPTERS = 64

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,47}$")
_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}$")


class PackError(ValueError):
    pass


@dataclass(frozen=True)
class Chapter:
    chapter_id: str
    title: str
    story: str
    codes: str


@dataclass(frozen=True)
class StoryPack:
    pack_id: str
    title: str
    version: str
    signer: str          # public key hex
    sha256: str          # of the .ppcpack file
    chapters: tuple[Chapter, ...]
    assets: dict[str, str]

    def chapter(self, chapter_id: str) -> Chapter:
        for c in self.chapters:
            if c.chapter_id == chapter_id:
                return c
        raise KeyError(chapter_id)


# ── keys ──────────────────────────────────────────────────────────────────────

def generate_private_key() -> Ed25519PrivateKey:
    return Ed25519PrivateKey.generate()


def private_key_pem(key: Ed25519PrivateKey) -> bytes:
    return key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )


def load_private_key(pem: bytes) -> Ed25519PrivateKey:
    key = serialization.load_pem_private_key(pem, password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise PackError("signing key must be Ed25519")
    return key


def public_key_hex(key: Ed25519PrivateKey) -> str:
    return key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


# ── manifest ──────────────────────────────────────────────────────────────────

def canonical_manifest(manifest: dict) -> bytes:
    return json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _safe_asset_name(name: str) -> bool:
    p = PurePosixPath(name)
    return (
        len(p.parts) >= 2 and p.parts[0] == "assets" and not p.is_absolute()
        and all(part not in ("", ".", "..") for part in p.parts) and "\\" not in name
    )


def _version_tuple(v: object) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in str(v).split("."))
    except ValueError:
        raise PackError(f"bad version {v!r}") from None


def validate_manifest(manifest: dict, catalog: ItemCatalog) -> list[Chapter]:
    if manifest.get("format") != PACK_FORMAT:
        raise PackError(f"format must be {PACK_FORMAT}")
    if not _ID_RE.match(str(manifest.get("pack_id", ""))):
        raise PackError("pack_id must be 2–48 chars of a-z, 0-9, -")
    if not isinstance(manifest.get("title"), str) or not manifest["title"].strip():
        raise PackError("title is required")
    if not _VERSION_RE.match(str(manifest.get("version", ""))):
        raise PackError("version must be MAJOR.MINOR.PATCH")
    if _version_tuple(manifest.get("sdk_min", "1.0")) > _version_tuple(SDK_VERSION):
        raise PackError(f"pack needs SDK {manifest.get('sdk_min')}, this is {SDK_VERSION}")
    assets = manifest.get("assets", {})
    if not isinstance(assets, dict):
        raise PackError("assets must be an object")
    for name, digest in assets.items():
        if not _safe_asset_name(name) or not _HEX64_RE.match(str(digest)):
            raise PackError(f"bad asset entry {name!r}")

    raw_chapters = manifest.get("chapters")
    if not isinstance(raw_chapters, list) or not 1 <= len(raw_chapters) <= MAX_CHAPTERS:
        raise PackError(f"chapters must be a list of 1..{MAX_CHAPTERS}")
    chapters: list[Chapter] = []
    seen: set[str] = set()
    for raw in raw_chapters:
        cid = str(raw.get("chapter_id", ""))
        if not _ID_RE.match(cid) or cid in seen:
            raise PackError(f"bad or duplicate chapter_id {cid!r}")
        seen.add(cid)
        chapter = Chapter(cid, str(raw.get("title", "")), str(raw.get("story", "")), str(raw.get("codes", "")))
        lines = parse(chapter.codes)                       # format + checksum
        for phase in Phase:                                # every branch must apply
            apply_codes(lines, catalog, phase)
        chapters.append(chapter)
    return chapters


# ── build ─────────────────────────────────────────────────────────────────────

def build_pack(source_dir: Path, key: Ed25519PrivateKey, out_path: Path,
               catalog: ItemCatalog | None = None) -> Path:
    """Sign source_dir/manifest.json (+ source_dir/assets/**) into out_path."""
    catalog = catalog or builtin_catalog()
    manifest = json.loads((source_dir / "manifest.json").read_text(encoding="utf-8"))
    files: dict[str, bytes] = {}
    asset_root = source_dir / "assets"
    if asset_root.is_dir():
        for path in sorted(asset_root.rglob("*")):
            if path.is_symlink():
                raise PackError(f"symlinks are not allowed: {path}")
            if path.is_file():
                files[path.relative_to(source_dir).as_posix()] = path.read_bytes()
    manifest["format"] = PACK_FORMAT
    manifest["assets"] = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    validate_manifest(manifest, catalog)

    body = canonical_manifest(manifest)
    signature = {"alg": "Ed25519", "public_key": public_key_hex(key), "sig": key.sign(body).hex()}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", body)
        z.writestr("signature.json", json.dumps(signature, indent=2))
        for name, data in files.items():
            z.writestr(name, data)
    return out_path


# ── load / verify ─────────────────────────────────────────────────────────────

def load_pack(data: bytes, trusted_keys: set[str], catalog: ItemCatalog | None = None) -> StoryPack:
    """Verify a .ppcpack given as bytes. Raises PackError on any problem."""
    catalog = catalog or builtin_catalog()
    if not trusted_keys:
        raise PackError("no trusted signer keys configured")
    if len(data) > MAX_TOTAL_BYTES:
        raise PackError("pack file too large")
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise PackError("not a zip file") from None

    with z:
        infos = z.infolist()
        if len(infos) > MAX_ENTRIES:
            raise PackError("too many files in pack")
        if sum(i.file_size for i in infos) > MAX_TOTAL_BYTES:
            raise PackError("pack expands beyond the size limit")
        names = [i.filename for i in infos]
        if len(set(names)) != len(names):
            raise PackError("duplicate file names in pack")
        for info in infos:
            if stat.S_ISLNK(info.external_attr >> 16):
                raise PackError("symlinks are not allowed in packs")
            if info.filename not in ("manifest.json", "signature.json") and not _safe_asset_name(info.filename):
                raise PackError(f"unsafe path in pack: {info.filename!r}")
        if "manifest.json" not in names or "signature.json" not in names:
            raise PackError("pack needs manifest.json and signature.json")
        if z.getinfo("manifest.json").file_size > MAX_MANIFEST_BYTES:
            raise PackError("manifest too large")

        body = z.read("manifest.json")
        try:
            signature = json.loads(z.read("signature.json"))
            manifest = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise PackError("manifest or signature is not valid JSON") from None

        if signature.get("alg") != "Ed25519":
            raise PackError("unsupported signature algorithm")
        signer = str(signature.get("public_key", "")).lower()
        if signer not in {k.lower() for k in trusted_keys}:
            raise PackError("pack is signed by an untrusted key")
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(signer)).verify(
                bytes.fromhex(str(signature.get("sig", ""))), body
            )
        except (InvalidSignature, ValueError):
            raise PackError("signature does not verify") from None
        if canonical_manifest(manifest) != body:
            raise PackError("manifest is not in canonical form")

        chapters = validate_manifest(manifest, catalog)
        assets: dict[str, str] = manifest.get("assets", {})
        stored = {n for n in names if n not in ("manifest.json", "signature.json") and not n.endswith("/")}
        if stored != set(assets):
            raise PackError("pack files do not match the manifest's asset list")
        for name, digest in assets.items():
            if hashlib.sha256(z.read(name)).hexdigest() != digest:
                raise PackError(f"asset {name} does not match its hash")

    return StoryPack(
        pack_id=manifest["pack_id"], title=manifest["title"], version=manifest["version"],
        signer=signer, sha256=hashlib.sha256(data).hexdigest(),
        chapters=tuple(chapters), assets=dict(assets),
    )


def load_pack_file(path: Path, trusted_keys: set[str], catalog: ItemCatalog | None = None) -> StoryPack:
    if path.stat().st_size > MAX_TOTAL_BYTES:
        raise PackError("pack file too large")
    return load_pack(path.read_bytes(), trusted_keys, catalog)
