import hashlib
import hmac
from functools import wraps
from flask import session, redirect, url_for, abort, g
from app.models.user_model import User
from app.models.store_model import Store


def calcular_assinatura_senha(password_hash: str) -> str:
    if not password_hash:
        return ""
    return hashlib.sha256(str(password_hash).encode("utf-8")).hexdigest()[:16]


def _carregar_usuario_autenticado():
    """
    Carrega e faz cache do usuário autenticado em flask.g durante a requisição atual,
    evitando consultas duplicadas quando @login_required e @role_required são combinados.
    Valida também a assinatura do hash de senha para invalidar sessões antigas após troca de senha.
    """
    if hasattr(g, "_auth_checked"):
        return g.current_user

    g._auth_checked = True
    g.current_user = None

    user_id = session.get("user_id")
    if not user_id:
        return None

    user = User.buscar_por_id(user_id)
    if not user:
        session.clear()
        return None

    esperada = calcular_assinatura_senha(user.password_hash)
    atual_sig = session.get("pwd_sig")
    if atual_sig and esperada and not hmac.compare_digest(str(atual_sig), esperada):
        session.clear()
        return None
    if not atual_sig and esperada:
        session["pwd_sig"] = esperada

    session.permanent = True
    session["user_name"] = user.name
    session["user_role"] = user.role
    session["store_id"] = user.store_id

    if user.store_id:
        store = Store.buscar_por_id(user.store_id)
        session["store_name"] = store.name if store else "Minha Loja"
        session["store_logo_url"] = store.logo_url if store and store.logo_url else None

    g.current_user = user
    return user


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        user = _carregar_usuario_autenticado()
        if not user:
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return decorated_function


def role_required(*allowed_roles):
    if len(allowed_roles) == 1 and isinstance(allowed_roles[0], (list, tuple, set)):
        roles_set = set(allowed_roles[0])
    else:
        roles_set = set(allowed_roles)

    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            user = _carregar_usuario_autenticado()
            if not user:
                return redirect(url_for("auth.login"))

            if user.role not in roles_set:
                abort(403)

            return f(*args, **kwargs)
        return decorated_function
    return decorator
