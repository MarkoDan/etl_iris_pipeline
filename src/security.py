from __future__ import annotations

import base64
import json
import os
from typing import Any, Dict, Tuple


ENC_COL_META = "meta_b64"   # nonce/iv (or empty for fernet)
ENC_COL_BLOB = "blob_b64"   # ciphertext/token

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import padding
from cryptography.fernet import Fernet
from pathlib import Path
from cryptography.hazmat.primitives import hmac, hashes
from cryptography.exceptions import InvalidSignature


def _raw_key() -> bytes:
    """
    Reads ENC_KEY_B64 from environment and returns raw bytes.

    AESGCM expects key sizes of 16/24/32 bytes (AES-128/192/256).
    We use 32 bytes (AES-256).
    """
    key_b64 = os.getenv("ENC_KEY_B64")
    if not key_b64:
        raise RuntimeError("Missing ENC_KEY_B64 in .env")
    
    key = base64.b64decode(key_b64)
    if len(key) not in (16, 24, 32):
        raise RuntimeError(f"Bad AES key length: {len(key)} bytes (must be 16/24/32)")
    return key



def _method() -> str:
    """
    ENC_METHOD values: AES_GCM, AES_CBC, FERNET
    Default is AES_GCM.
    """
    return (os.getenv("ENC_METHOD") or "AES_GCM").strip().upper()


def _normalize_row(row: Dict[str, Any]) -> Dict[str, Any]:
    """
    Make sure values are JSON-serializable and stable types.
    """
    return {
        "sepal_length": float(row["sepal_length"]),
        "sepal_width": float(row["sepal_width"]),
        "petal_length": float(row["petal_length"]),
        "petal_width": float(row["petal_width"]),
        "species": str(row["species"]),
    }

def _hmac_key() -> bytes:
 
    rel = os.getenv("HMAC_KEY_FILE", "keys/hmac_key.b64")

    # project root: .../etl_iris_pipeline (src/security.py -> parents[1])
    root = Path(__file__).resolve().parents[1]
    key_path = (root / rel).resolve()

    if not key_path.exists():
        raise RuntimeError(f"HMAC key file not found: {key_path}")

    key_b64 = key_path.read_text(encoding="utf-8").strip()
    key = base64.b64decode(key_b64)

    if len(key) < 32:
        raise RuntimeError(f"HMAC key too short: {len(key)} bytes (use 32+)")
    return key


def encrypt_row_aes_gcm(row: Dict[str, Any]) -> Tuple[str, str]:
    """
    Encrypts a single row (dict) using AES-GCM.

    Returns (nonce_b64, ciphertext_b64).

    Notes:
    - AES-GCM is AEAD: it provides confidentiality + integrity (tamper detection).
    - Nonce must be UNIQUE per encryption (not secret). We generate random 12 bytes.
    """
    key = _raw_key()
    aesgcm = AESGCM(key)

    nonce = os.urandom(12)  # recommended size for GCM
    plaintext = json.dumps(row, separators=(",", ":")).encode("utf-8")

    ciphertext = aesgcm.encrypt(nonce, plaintext, associated_data=None)
    # ciphertext here includes the authentication tag (appended)

    return base64.b64encode(nonce).decode(), base64.b64encode(ciphertext).decode()




def decrypt_row_aes_gcm(nonce_b64: str, ciphertext_b64: str) -> Dict[str, Any]:
    """
    Decrypts one encrypted row back into a dict.

    If ciphertext was tampered with, AESGCM.decrypt will throw an exception.
    """
    key = _raw_key()
    aesgcm = AESGCM(key)

    nonce = base64.b64decode(nonce_b64)
    ciphertext = base64.b64decode(ciphertext_b64)

    plaintext = aesgcm.decrypt(nonce, ciphertext, associated_data=None)
    return json.loads(plaintext.decode("utf-8"))


def encrypt_row_aes_cbc(row: Dict[str, Any]) -> Tuple[str, str]:
    """
    AES-CBC + HMAC-SHA256:
    - meta_b64 = IV (16 bytes)
    - blob_b64 = base64(ciphertext || hmac_tag)

    HMAC gives integrity: if iv/ciphertext changes, we detect it before decrypting.
    """
    enc_key = _raw_key()
    mac_key = _hmac_key()

    iv = os.urandom(16)
    plaintext = json.dumps(_normalize_row(row), separators=(",", ":")).encode("utf-8")

    # CBC needs padding to 16-byte blocks
    padder = padding.PKCS7(128).padder()
    padded = padder.update(plaintext) + padder.finalize()

    cipher = Cipher(algorithms.AES(enc_key), modes.CBC(iv))
    encryptor = cipher.encryptor()
    ciphertext = encryptor.update(padded) + encryptor.finalize()

    # HMAC over iv || ciphertext
    h = hmac.HMAC(mac_key, hashes.SHA256())
    h.update(iv + ciphertext)
    tag = h.finalize()  # 32 bytes

    blob = ciphertext + tag
    return base64.b64encode(iv).decode(), base64.b64encode(blob).decode()

def decrypt_row_aes_cbc(meta_b64: str, blob_b64: str) -> Dict[str, Any]:
    """
    Verify HMAC first (integrity), then decrypt.
    """
    enc_key = _raw_key()
    mac_key = _hmac_key()

    iv = base64.b64decode(meta_b64)
    blob = base64.b64decode(blob_b64)

    if len(blob) < 32:
        raise ValueError("Invalid blob: too short to contain HMAC tag")

    ciphertext, tag = blob[:-32], blob[-32:]

    # Verify HMAC over iv || ciphertext (BEFORE decrypting)
    h = hmac.HMAC(mac_key, hashes.SHA256())
    h.update(iv + ciphertext)
    try:
        h.verify(tag)
    except InvalidSignature as e:
        raise ValueError("HMAC verification failed: data was modified (tampered)") from e

    cipher = Cipher(algorithms.AES(enc_key), modes.CBC(iv))
    decryptor = cipher.decryptor()
    padded = decryptor.update(ciphertext) + decryptor.finalize()

    unpadder = padding.PKCS7(128).unpadder()
    plaintext = unpadder.update(padded) + unpadder.finalize()

    return json.loads(plaintext.decode("utf-8"))

def _fernet() -> Fernet:
    """
    Fernet expects a urlsafe base64 key that decodes to 32 bytes.
    We reuse the raw AES key from ENC_KEY_B64 and convert it to urlsafe format.
    """
    raw = _raw_key()
    fkey = base64.urlsafe_b64decode(raw)
    return Fernet(fkey)


def encrypt_row_fernet(row: Dict[str, Any]) -> Tuple[str, str]:
    """
    Fernet token already includes IV + HMAC etc, so meta can be empty.
    - meta_b64 = ""
    - blob_b64 = token (already base64/url-safe)
    """
    token = _fernet().encrypt(
        json.dumps(_normalize_row(row), separators=(",", ":")).encode("utf-8")
    )
    return "", token.decode("utf-8")


def decrypt_row_fernet(meta_b64: str, blob_b64: str) -> Dict[str, Any]:
    plaintext = _fernet().decrypt(blob_b64.encode("utf-8"))
    return json.loads(plaintext.decode("utf-8"))


def encrypt_row(row: Dict[str, Any]) -> Tuple[str, str]:
    m = _method()
    if m == "AES_GCM":
        return encrypt_row_aes_gcm(row)
    if m == "AES_CBC":
        return encrypt_row_aes_cbc(row)
    if m == "FERNET":
        return encrypt_row_fernet(row)
    raise RuntimeError(f"Unknown ENC_METHOD: {m}")


def decrypt_row(meta_b64: str, blob_b64: str) -> Dict[str, Any]:
    m = _method()
    if m == "AES_GCM":
        return decrypt_row_aes_gcm(meta_b64, blob_b64)
    if m == "AES_CBC":
        return decrypt_row_aes_cbc(meta_b64, blob_b64)
    if m == "FERNET":
        return decrypt_row_fernet(meta_b64, blob_b64)
    raise RuntimeError(f"Unknown ENC_METHOD: {m}")
