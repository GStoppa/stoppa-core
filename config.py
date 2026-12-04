import os
import secrets
from datetime import timedelta

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def _obter_ou_gerar_secret_key() -> str:
    env_key = os.environ.get("SECRET_KEY", "").strip()
    if env_key:
        return env_key

    secret_file = os.path.join(BASE_DIR, ".secret_key")

    def _ler_chave_salva() -> str | None:
        try:
            with open(secret_file, "r", encoding="utf-8") as f:
                saved = f.read().strip()
                if len(saved) >= 32:
                    return saved
        except OSError:
            return None
        return None

    salva = _ler_chave_salva()
    if salva:
        return salva

    nova_chave = secrets.token_hex(32)
    try:
        # Criação atômica (O_EXCL) para evitar condição de corrida entre múltiplos workers WSGI
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        fd = os.open(secret_file, flags, 0o600)
        try:
            os.write(fd, nova_chave.encode("utf-8"))
        finally:
            os.close(fd)
        try:
            os.chmod(secret_file, 0o600)
        except OSError:
            pass
        return nova_chave
    except FileExistsError:
        salva_concorrente = _ler_chave_salva()
        if salva_concorrente:
            return salva_concorrente
    except OSError:
        pass
    return nova_chave


class Config:
    SECRET_KEY = _obter_ou_gerar_secret_key()
    # Chave dedicada opcional para o cofre AEAD (permite rotacionar SECRET_KEY sem invalidar tokens)
    VAULT_MASTER_KEY = os.environ.get("VAULT_MASTER_KEY", "").strip() or None
    DATABASE = os.path.join(BASE_DIR, "stoppa_core.db")

    # Ative STOPPA_TRUST_PROXY=1 quando operar atrás de Nginx/Cloudflare/load balancer
    TRUST_PROXY = os.environ.get("STOPPA_TRUST_PROXY", "").lower() in ("1", "true", "yes")

    # Fuso de exibição na interface (banco grava 100% em UTC; padrão Brasília UTC-3)
    try:
        DISPLAY_TIMEZONE_OFFSET_HOURS = int(os.environ.get("STOPPA_TZ_OFFSET_HOURS", "-3"))
    except ValueError:
        DISPLAY_TIMEZONE_OFFSET_HOURS = -3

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
