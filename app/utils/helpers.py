import math
import re
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlparse
from flask import request

CATEGORIAS_PADRAO = ("Vestuário", "Calçados", "Acessórios", "Eletrônicos", "Geral")


def utc_now() -> datetime:
    """Retorna o instante atual timezone-aware em UTC."""
    return datetime.now(timezone.utc)


def utc_now_str(offset_seconds: int = 0) -> str:
    """Retorna timestamp canônico UTC ('YYYY-MM-DD HH:MM:SS') imune a fuso/horário de verão do host."""
    alvo = datetime.now(timezone.utc) + timedelta(seconds=offset_seconds)
    return alvo.strftime("%Y-%m-%d %H:%M:%S")


def utc_stamp_compact() -> str:
    """Retorna carimbo compacto UTC ('YYMMDDHHMMSS') para códigos únicos de pedidos."""
    return datetime.now(timezone.utc).strftime("%y%m%d%H%M%S")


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


_MILHAR_PTBR_RE = re.compile(r"^[1-9]\d{0,2}(\.\d{3})+$")


def _normalizar_numero_br(limpo: str) -> str:
    """
    Normaliza strings numéricas PT-BR e EN-US:
    - '1.234,56' -> '1234.56'
    - '123,45'   -> '123.45'
    - '1.000'    -> '1000' (separador de milhar brasileiro sem centavos)
    - '0.500'    -> '0.500' / '99.90' -> '99.90' (decimais preservados)
    """
    if "," in limpo and "." in limpo:
        return limpo.replace(".", "").replace(",", ".")
    if "," in limpo:
        return limpo.replace(",", ".")
    if _MILHAR_PTBR_RE.fullmatch(limpo):
        return limpo.replace(".", "")
    return limpo


def converter_numero(valor, tipo=float, padrao=0.0):
    """
    Converte valores monetários ou numéricos formatados no padrão brasileiro
    (com vírgula, separador de milhar, prefixo R$ e espaços) para float ou int de forma defensiva,
    rejeitando booleanos, NaN e Infinity.
    """
    if valor is None or isinstance(valor, bool):
        return padrao
    limpo = str(valor).strip().replace("R$", "").replace(" ", "")
    if limpo == "":
        return padrao
    limpo = _normalizar_numero_br(limpo)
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


def parse_inteiro_estrito(
    valor,
    nome_campo: str = "quantidade",
    permitir_zero: bool = True,
    maximo: int = 2_000_000_000,
) -> int:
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
    if maximo is not None and numero > maximo:
        raise ValueError(f"O valor de {nome_campo} excede o limite máximo permitido ({maximo}).")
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
    limpo = _normalizar_numero_br(limpo)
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
    Limitador leve de taxa em memória (janela deslizante) com limpeza automática de chaves
    expiradas e teto de memória contra ataques de exaustão (OOM DoS).
    """

    MAX_KEYS = 4096

    def __init__(self):
        self._lock = threading.Lock()
        self._eventos = {}
        self._ops = 0

    def _limpar_expiradas(self, agora: float):
        remover = [k for k, (fila, janela) in self._eventos.items() if not fila or fila[-1] < agora - janela]
        for k in remover:
            self._eventos.pop(k, None)
        if len(self._eventos) >= self.MAX_KEYS:
            # Remove o quarto mais antigo caso o limite rígido seja atingido
            ordenados = sorted(
                self._eventos.items(),
                key=lambda kv: kv[1][0][-1] if kv[1][0] else 0.0,
            )
            folga = max(1, self.MAX_KEYS // 4)
            qtd_remover = max(1, len(self._eventos) - self.MAX_KEYS + folga)
            for k, _ in ordenados[:qtd_remover]:
                self._eventos.pop(k, None)

    def permitir(self, chave: str, limite: int, janela_segundos: int) -> bool:
        agora = time.monotonic()
        corte = agora - janela_segundos
        with self._lock:
            self._ops += 1
            if self._ops % 256 == 0 or len(self._eventos) >= self.MAX_KEYS:
                self._limpar_expiradas(agora)

            entrada = self._eventos.get(chave)
            if entrada is None:
                fila = deque()
                self._eventos[chave] = (fila, janela_segundos)
            else:
                fila, _ = entrada

            while fila and fila[0] < corte:
                fila.popleft()

            if len(fila) >= limite:
                return False

            fila.append(agora)
            return True

    def limpar(self):
        with self._lock:
            self._eventos.clear()
            self._ops = 0


rate_limiter = RateLimiter()
