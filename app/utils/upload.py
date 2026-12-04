import os
import time
import uuid
from flask import current_app

EXTENSOES_PERMITIDAS = {"png", "jpg", "jpeg", "webp"}
TAMANHO_MAXIMO_IMAGEM_BYTES = 2 * 1024 * 1024  # 2MB por imagem individual


def extensao_permitida(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in EXTENSOES_PERMITIDAS


def validar_tamanho_imagem(file, max_bytes: int = None) -> bool:
    """
    Valida o tamanho individual do arquivo enviado (padrão 2MB) sem consumir o ponteiro de leitura.
    """
    limite = max_bytes
    if limite is None:
        try:
            limite = current_app.config.get("MAX_SINGLE_FILE_BYTES", TAMANHO_MAXIMO_IMAGEM_BYTES)
        except RuntimeError:
            limite = TAMANHO_MAXIMO_IMAGEM_BYTES

    try:
        pos_atual = file.tell()
        file.seek(0, os.SEEK_END)
        tamanho = file.tell()
        file.seek(pos_atual)
        return 0 < tamanho <= limite
    except Exception:
        try:
            file.seek(0)
        except Exception:
            pass
        return False


def detectar_formato_imagem(file) -> str | None:
    """
    Inspeciona os magic bytes do arquivo e retorna 'png', 'jpeg', 'webp' ou None.
    """
    try:
        header = file.read(16)
        if len(header) < 12:
            return None

        if header.startswith(b"\x89PNG\r\n\x1a\n"):
            return "png"

        if header.startswith(b"\xff\xd8\xff"):
            return "jpeg"

        if header.startswith(b"RIFF") and header[8:12] == b"WEBP":
            return "webp"

        return None
    except Exception:
        return None
    finally:
        try:
            file.seek(0)
        except Exception:
            pass


def validar_cabecalho_imagem(file) -> bool:
    """
    Inspeciona a assinatura binária (magic bytes) do cabeçalho do arquivo
    para assegurar que se trata de uma imagem genuína (PNG, JPEG ou WEBP).
    """
    return detectar_formato_imagem(file) is not None


def remover_imagem_produto(caminho_relativo: str) -> None:
    """
    Remove fisicamente um arquivo de imagem confinado estritamente dentro de static/uploads/.
    """
    if not caminho_relativo or not isinstance(caminho_relativo, str):
        return
    try:
        uploads_root = os.path.realpath(os.path.join(current_app.static_folder, "uploads"))
        caminho_absoluto = os.path.realpath(os.path.join(current_app.static_folder, caminho_relativo))

        # Proteção contra Path Traversal: só permite exclusão dentro de static/uploads/
        if os.path.commonpath([uploads_root, caminho_absoluto]) != uploads_root:
            return
        if caminho_absoluto == uploads_root:
            return

        if os.path.exists(caminho_absoluto) and os.path.isfile(caminho_absoluto):
            os.remove(caminho_absoluto)
    except Exception:
        pass


def _validar_e_salvar_imagem(file, subpasta: str, prefixo: str, label_erro: str, imagem_antiga=None) -> str:
    if not file or not file.filename:
        return None

    if not extensao_permitida(file.filename):
        raise ValueError(
            f"Extensão não suportada em {label_erro}. Utilize apenas PNG, JPG, JPEG ou WEBP."
        )

    if not validar_tamanho_imagem(file):
        raise ValueError(
            f"O arquivo enviado para {label_erro} excede o limite individual de 2MB ou está vazio."
        )

    formato_real = detectar_formato_imagem(file)
    if not formato_real:
        raise ValueError(
            f"O arquivo enviado para {label_erro} não é uma imagem válida ou está corrompido."
        )

    ext = file.filename.rsplit(".", 1)[1].lower()
    ext_esperada = "jpeg" if ext in ("jpg", "jpeg") else ext
    if formato_real != ext_esperada:
        raise ValueError(
            f"A extensão (.{ext}) de {label_erro} não corresponde ao conteúdo real da imagem ({formato_real.upper()})."
        )
    timestamp = int(time.time() * 1000)
    token = uuid.uuid4().hex[:6]
    novo_nome = f"{prefixo}_{timestamp}_{token}.{ext}"

    pasta_destino = os.path.join(current_app.static_folder, "uploads", subpasta)
    os.makedirs(pasta_destino, exist_ok=True)

    caminho_completo = os.path.join(pasta_destino, novo_nome)
    file.save(caminho_completo)

    if imagem_antiga:
        remover_imagem_produto(imagem_antiga)

    return f"uploads/{subpasta}/{novo_nome}"


def salvar_imagem_produto(file, prefixo="var", imagem_antiga=None) -> str:
    """
    Valida e salva a imagem do produto em uploads/products/ com nome único.
    """
    return _validar_e_salvar_imagem(
        file=file,
        subpasta="products",
        prefixo=prefixo,
        label_erro=f"'{file.filename}'" if file and file.filename else "a imagem do produto",
        imagem_antiga=imagem_antiga,
    )


def salvar_logo_loja(file, imagem_antiga=None) -> str:
    """
    Valida e salva o logotipo da loja em uploads/logos/ com nome único garantido.
    """
    return _validar_e_salvar_imagem(
        file=file,
        subpasta="logos",
        prefixo="logo",
        label_erro="o logotipo",
        imagem_antiga=imagem_antiga,
    )
