import base64
import hashlib
import hmac
import secrets
import struct
from flask import current_app
from config import Config

VAULT_PREFIX = "enc:v1:"
_SALT = b"stoppa_core_vault_aead_v1"
_PBKDF2_ITERATIONS = 60000
_KEY_CACHE = {}


class VaultDecryptionError(Exception):
    """Lançada quando uma credencial cifrada está corrompida ou a chave não confere."""


def _obter_chave_mestra(secret_key: str = None) -> str:
    if secret_key and str(secret_key).strip():
        return str(secret_key).strip()
    try:
        vault_key = current_app.config.get("VAULT_MASTER_KEY")
        if vault_key and str(vault_key).strip():
            return str(vault_key).strip()
        cfg_key = current_app.config.get("SECRET_KEY")
        if cfg_key:
            return str(cfg_key)
    except RuntimeError:
        pass
    if getattr(Config, "VAULT_MASTER_KEY", None):
        return str(Config.VAULT_MASTER_KEY)
    return str(Config.SECRET_KEY)


def _derivar_chaves(secret_key: str = None) -> tuple[bytes, bytes]:
    master = _obter_chave_mestra(secret_key)
    cached = _KEY_CACHE.get(master)
    if cached is not None:
        return cached

    derived = hashlib.pbkdf2_hmac(
        "sha256",
        master.encode("utf-8"),
        _SALT,
        _PBKDF2_ITERATIONS,
        dklen=64,
    )
    pair = (derived[:32], derived[32:])
    if len(_KEY_CACHE) > 8:
        _KEY_CACHE.clear()
    _KEY_CACHE[master] = pair
    return pair


def _xor_keystream(data: bytes, enc_key: bytes, nonce: bytes) -> bytes:
    out = bytearray(len(data))
    block_count = (len(data) + 31) // 32
    offset = 0
    for counter in range(block_count):
        counter_bytes = struct.pack(">Q", counter)
        keystream = hmac.new(enc_key, nonce + counter_bytes, hashlib.sha256).digest()
        chunk_len = min(32, len(data) - offset)
        for i in range(chunk_len):
            out[offset + i] = data[offset + i] ^ keystream[i]
        offset += chunk_len
    return bytes(out)


def encrypt_secret(plaintext: str, secret_key: str = None) -> str:
    """
    Cifra uma credencial sensível usando Encrypt-then-MAC (HMAC-SHA256 CTR + Tag).
    Retorna string prefixada com 'enc:v1:' segura para armazenamento no SQLite.
    """
    if plaintext is None:
        return ""
    raw = str(plaintext).strip()
    if not raw:
        return ""
    if raw.startswith(VAULT_PREFIX):
        return raw

    enc_key, mac_key = _derivar_chaves(secret_key)
    nonce = secrets.token_bytes(16)
    plaintext_bytes = raw.encode("utf-8")
    ciphertext = _xor_keystream(plaintext_bytes, enc_key, nonce)

    mac_input = VAULT_PREFIX.encode("ascii") + nonce + ciphertext
    tag = hmac.new(mac_key, mac_input, hashlib.sha256).digest()

    blob = base64.urlsafe_b64encode(nonce + tag + ciphertext).decode("ascii")
    return f"{VAULT_PREFIX}{blob}"


def decrypt_secret(token: str, secret_key: str = None) -> str:
    """
    Autentica o MAC em tempo constante e decifra um token gerado por encrypt_secret.
    """
    if token is None:
        return ""
    raw = str(token).strip()
    if not raw:
        return ""
    if not raw.startswith(VAULT_PREFIX):
        raise VaultDecryptionError("Formato de credencial cifrada inválido (prefixo ausente).")

    b64_part = raw[len(VAULT_PREFIX):]
    try:
        decoded = base64.urlsafe_b64decode(b64_part.encode("ascii"))
    except Exception as exc:
        raise VaultDecryptionError("Codificação base64 inválida na credencial cifrada.") from exc

    if len(decoded) < 48:
        raise VaultDecryptionError("Payload cifrado truncado ou corrompido.")

    nonce = decoded[:16]
    tag = decoded[16:48]
    ciphertext = decoded[48:]

    enc_key, mac_key = _derivar_chaves(secret_key)
    mac_input = VAULT_PREFIX.encode("ascii") + nonce + ciphertext
    expected_tag = hmac.new(mac_key, mac_input, hashlib.sha256).digest()

    if not hmac.compare_digest(expected_tag, tag):
        raise VaultDecryptionError("Falha de autenticação criptográfica ao ler credencial.")

    plaintext_bytes = _xor_keystream(ciphertext, enc_key, nonce)
    try:
        return plaintext_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise VaultDecryptionError("Conteúdo decifrado inválido.") from exc


def mask_secret(plaintext: str) -> str:
    """Retorna máscara visual segura preservando apenas os últimos 4 caracteres."""
    if not plaintext:
        return ""
    clean = str(plaintext).strip()
    if not clean:
        return ""
    if len(clean) <= 4:
        return "•" * len(clean)
    return f"{'•' * 8}{clean[-4:]}"
