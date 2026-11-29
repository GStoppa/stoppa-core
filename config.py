import os
import secrets
from datetime import timedelta

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def _obter_ou_gerar_secret_key() -> str:
    env_key = os.environ.get("SECRET_KEY", "").strip()
    if env_key:
        return env_key

    secret_file = os.path.join(BASE_DIR, ".secret_key")
    if os.path.exists(secret_file):
        try:
            with open(secret_file, "r", encoding="utf-8") as f:
                saved = f.read().strip()
                if len(saved) >= 32:
                    return saved
        except OSError:
            pass

    nova_chave = secrets.token_hex(32)
    try:
        with open(secret_file, "w", encoding="utf-8") as f:
            f.write(nova_chave)
    except OSError:
        pass
    return nova_chave


class Config:
    SECRET_KEY = _obter_ou_gerar_secret_key()
    DATABASE = os.path.join(BASE_DIR, "stoppa_core.db")

    # Limite máximo de 10MB por requisição em lote e 2MB por imagem individual
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024
    MAX_SINGLE_FILE_BYTES = 2 * 1024 * 1024

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "").lower() in ("1", "true", "yes")
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)

    # Proteção CSRF estrita ativa globalmente para formulários POST
    CSRF_ENABLED = True

    # Despacho imediato da fila de sincronização multicanal após commits de estoque
    SYNC_AUTO_DISPATCH = True
