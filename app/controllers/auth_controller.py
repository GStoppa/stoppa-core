from flask import Blueprint, render_template, request, redirect, url_for, session, flash, current_app
from werkzeug.security import generate_password_hash, check_password_hash
from app.database import DatabaseConnection
from app.middlewares.auth_middleware import calcular_assinatura_senha
from app.models.user_model import User
from app.models.store_model import Store
from app.models.category_model import Category
from app.utils.helpers import validar_email, CATEGORIAS_PADRAO, rate_limiter

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")
_DUMMY_PASSWORD_HASH = generate_password_hash("stoppa-core-timing-shield-placeholder")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("main.welcome"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password") or ""

        ip_origem = request.remote_addr or "local"
        if not rate_limiter.permitir(f"login_ip:{ip_origem}", limite=30, janela_segundos=300) or not rate_limiter.permitir(
            f"login:{ip_origem}:{email}", limite=10, janela_segundos=300
        ):
            flash(
                "Muitas tentativas de login consecutivas. Aguarde alguns minutos antes de tentar novamente.",
                "danger",
            )
            return render_template("auth/login.html", form_data={"email": email}), 429

        if not email or not password:
            flash("Informe o e-mail e a senha de acesso.", "danger")
            return render_template("auth/login.html", form_data={"email": email})

        if len(password) > 128:
            flash("E-mail ou senha incorretos.", "danger")
            return render_template("auth/login.html", form_data={"email": email})

        user = User.buscar_por_email(email)
        if not user:
            # Equaliza custo computacional para mitigar enumeração de e-mails por tempo
            check_password_hash(_DUMMY_PASSWORD_HASH, password)
        elif user.check_password(password):
            session.clear()
            session.permanent = True
            session["user_id"] = user.id
            session["user_name"] = user.name
            session["user_role"] = user.role
            session["store_id"] = user.store_id
            session["pwd_sig"] = calcular_assinatura_senha(user.password_hash)

            store = Store.buscar_por_id(user.store_id)
            session["store_name"] = store.name if store else "Minha Loja"
            session["store_logo_url"] = store.logo_url if store and store.logo_url else None

            flash(f"Bem-vindo(a) de volta, {user.name}!", "success")
            return redirect(url_for("main.welcome"))

        flash("E-mail ou senha incorretos.", "danger")
        return render_template("auth/login.html", form_data={"email": email})

    return render_template("auth/login.html", form_data={})


@auth_bp.route("/cadastro", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("main.welcome"))

    if request.method == "POST":
        ip_origem = request.remote_addr or "local"
        store_name = request.form.get("store_name", "").strip()
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        safe_form = {"store_name": store_name, "name": name, "email": email}

        if not rate_limiter.permitir(f"register:{ip_origem}", limite=10, janela_segundos=600):
            flash(
                "Muitas solicitações de cadastro em sequência. Aguarde alguns minutos antes de tentar novamente.",
                "danger",
            )
            return render_template("auth/register.html", form_data=safe_form), 429

        if not store_name or not name or not email or not password or not confirm_password:
            flash("Todos os campos são obrigatórios.", "danger")
            return render_template("auth/register.html", form_data=safe_form)

        if not validar_email(email):
            flash("Insira um endereço de e-mail válido (ex: seu.nome@dominio.com).", "danger")
            return render_template("auth/register.html", form_data=safe_form)

        if not password.strip() or len(password) < 6 or len(password) > 128:
            flash("A senha deve conter entre 6 e 128 caracteres válidos (não pode ser apenas espaços).", "danger")
            return render_template("auth/register.html", form_data=safe_form)

        if password != confirm_password:
            flash("A confirmação de senha não confere com a senha digitada.", "danger")
            return render_template("auth/register.html", form_data=safe_form)

        if User.buscar_por_email(email):
            flash("Este e-mail já está em uso por outro usuário.", "danger")
            return render_template("auth/register.html", form_data=safe_form)

        try:
            with DatabaseConnection(immediate=True) as conn:
                cursor = conn.cursor()
                nova_loja = Store(name=store_name).salvar(cursor=cursor)
                for nome_cat in CATEGORIAS_PADRAO:
                    Category(store_id=nova_loja.id, name=nome_cat).salvar(cursor=cursor)
                novo_usuario = User(
                    name=name,
                    email=email,
                    store_id=nova_loja.id,
                    role="owner",
                )
                novo_usuario.set_password(password)
                novo_usuario.salvar(cursor=cursor)

            flash("Conta e loja criadas com sucesso! Faça login para iniciar.", "success")
            return redirect(url_for("auth.login"))
        except Exception:
            current_app.logger.exception("Erro interno ao cadastrar nova conta/loja.")
            flash("Não foi possível concluir o cadastro no momento. Tente novamente.", "danger")
            return render_template("auth/register.html", form_data=safe_form)

    return render_template("auth/register.html", form_data={})


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Sessão encerrada com sucesso.", "info")
    return redirect(url_for("auth.login"))
