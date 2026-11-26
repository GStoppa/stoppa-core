import math
import threading
import time
from collections import defaultdict, deque
from urllib.parse import urljoin, urlparse
from flask import request

CATEGORIAS_PADRAO = ("Vestuário", "Calçados", "Acessórios", "Eletrônicos", "Geral")


def validar_email(email: str) -> bool:
    """
    Valida de forma defensiva se o endereço de e-mail possui formato básico válido (usuario@dominio.ext).
    """
    if not email or not isinstance(email, str):
        return False
    limpo = email.strip()
    if " " in limpo or limpo.count("@") != 1:
        return False
    usuario, dominio = limpo.split("@")
    if not usuario or "." not in dominio:
        return False
    partes_dominio = dominio.split(".")
    return all(len(p) > 0 for p in partes_dominio) and len(partes_dominio[-1]) >= 2


def escapar_like(termo: str) -> str:
    """
    Escapa caracteres curinga (%, _ e \\) para buscas seguras com SQLite LIKE ... ESCAPE '\\'.
    """
    if not termo:
        return ""
    return termo.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def url_segura_local(target: str, fallback: str = "/") -> str:
    """
    Garante que o destino de redirecionamento pertença estritamente ao mesmo host da aplicação,
    prevenindo vulnerabilidades de Open Redirect via cabeçalho Referer ou parâmetros externos.
    """
    if not target or not isinstance(target, str):
        return fallback
    limpo = target.strip().replace("\\", "/")
    if not limpo or limpo.startswith("//"):
        return fallback
    try:
        ref_url = urlparse(request.host_url)
        test_url = urlparse(urljoin(request.host_url, limpo))
        if test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc:
            caminho = test_url.path or "/"
            if test_url.query:
                caminho = f"{caminho}?{test_url.query}"
            return caminho
    except Exception:
        pass
    return fallback


def converter_numero(valor, tipo=float, padrao=0.0):
    """
    Converte valores monetários ou numéricos formatados no padrão brasileiro
    (com vírgula, prefixo R$ e espaços) para float ou int de forma defensiva,
    rejeitando booleanos, NaN e Infinity.
    """
    if valor is None or isinstance(valor, bool):
        return padrao
    limpo = str(valor).strip().replace("R$", "").replace(" ", "")
    if limpo == "":
        return padrao
    if "," in limpo and "." in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    elif "," in limpo:
        limpo = limpo.replace(",", ".")
    try:
        numero_float = float(limpo)
        if not math.isfinite(numero_float):
            return padrao
        if tipo is int:
            if not numero_float.is_integer():
                return padrao
            resultado = int(numero_float)
        else:
            resultado = tipo(numero_float)
        return max(resultado, tipo(0))
    except (ValueError, TypeError, OverflowError):
        return padrao


def parse_inteiro_estrito(valor, nome_campo: str = "quantidade", permitir_zero: bool = True) -> int:
    """
    Valida estritamente números inteiros não negativos sem converter entradas inválidas
    ou negativas silenciosamente para zero. Lança ValueError em caso de erro.
    """
    if valor is None or isinstance(valor, bool):
        raise ValueError(f"Informe um valor numérico inteiro válido para {nome_campo}.")
    texto = str(valor).strip()
    if texto == "":
        raise ValueError(f"O campo {nome_campo} é obrigatório.")
    try:
        if any(c in texto for c in (".", ",")):
            raise ValueError()
        numero = int(texto)
    except ValueError:
        raise ValueError(f"Valor inválido para {nome_campo}: informe apenas números inteiros.")

    if numero < 0:
        raise ValueError(f"O valor de {nome_campo} não pode ser negativo.")
    if not permitir_zero and numero == 0:
        raise ValueError(f"O valor de {nome_campo} deve ser superior a zero.")
    return numero


def parse_float_finito(valor, nome_campo: str = "valor", permitir_zero: bool = True) -> float:
    """
    Valida estritamente números decimais finitos (rejeita bool, NaN, Infinity e negativos).
    """
    if valor is None or isinstance(valor, bool):
        raise ValueError(f"Valor inválido para {nome_campo}.")
    limpo = str(valor).strip().replace("R$", "").replace(" ", "")
    if limpo == "":
        raise ValueError(f"O campo {nome_campo} é obrigatório.")
    if "," in limpo and "." in limpo:
        limpo = limpo.replace(".", "").replace(",", ".")
    elif "," in limpo:
        limpo = limpo.replace(",", ".")
    try:
        numero = float(limpo)
    except (ValueError, TypeError):
        raise ValueError(f"Valor numérico inválido para {nome_campo}.")

    if not math.isfinite(numero):
        raise ValueError(f"O campo {nome_campo} deve conter um número finito válido.")
    if numero < 0:
        raise ValueError(f"O campo {nome_campo} não pode ser negativo.")
    if not permitir_zero and numero == 0:
        raise ValueError(f"O campo {nome_campo} deve ser superior a zero.")
    return round(numero, 2)


class RateLimiter:
    """
    Limitador leve de taxa em memória (janela deslizante) para proteção contra força bruta e flood.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._eventos = defaultdict(deque)

    def permitir(self, chave: str, limite: int, janela_segundos: int) -> bool:
        agora = time.monotonic()
        corte = agora - janela_segundos
        with self._lock:
            fila = self._eventos[chave]
            while fila and fila[0] < corte:
                fila.popleft()
            if len(fila) >= limite:
                return False
            fila.append(agora)
            return True

    def limpar(self):
        with self._lock:
            self._eventos.clear()


rate_limiter = RateLimiter()
