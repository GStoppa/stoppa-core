import sqlite3
from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from app.middlewares.auth_middleware import login_required, calcular_assinatura_senha
from app.models.user_model import User
from app.utils.helpers import validar_email, rate_limiter

profile_bp = Blueprint("profile", __name__, url_prefix="/profile")

@profile_bp.route("/", methods=["GET", "POST"])
@login_required
def index():
    user_id = session.get("user_id")
    user = User.buscar_por_id(user_id)

    if not user:
        session.clear()
        return redirect(url_for("auth.login"))

    if request.method == "POST":
        action = request.form.get("action")

        if action == "update_info":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()

            if not name or not email:
                flash("Nome e e-mail são obrigatórios.", "danger")
                return redirect(url_for("profile.index"))

            if not validar_email(email):
                flash("Insira um endereço de e-mail válido.", "danger")
                return redirect(url_for("profile.index"))
            
            existente = User.buscar_por_email(email)
            if existente and existente.id != user.id:
                flash("Este e-mail já está sendo utilizado por outro usuário.", "danger")
                return redirect(url_for("profile.index"))

            user.name = name
            user.email = email
            try:
                user.salvar()
            except sqlite3.IntegrityError:
                flash("Este e-mail já está sendo utilizado por outro usuário.", "danger")
                return redirect(url_for("profile.index"))

            session["user_name"] = user.name
            flash("Dados do perfil atualizados com sucesso!", "success")

        elif action == "update_password":
            ip_origem = request.remote_addr or "local"
            if not rate_limiter.permitir(f"pwd:{user.id}:{ip_origem}", limite=8, janela_segundos=300):
                flash("Muitas tentativas de alteração de senha. Aguarde alguns minutos.", "danger")
                return redirect(url_for("profile.index"))

            current_password = request.form.get("current_password")
            new_password = request.form.get("new_password")
            confirm_password = request.form.get("confirm_password")

            if not current_password or not new_password or not confirm_password:
                flash("Preencha todos os campos para alterar a senha.", "danger")
                return redirect(url_for("profile.index"))

            if len(current_password) > 128 or len(new_password) > 128:
                flash("A senha deve conter no máximo 128 caracteres.", "danger")
                return redirect(url_for("profile.index"))

            if not user.check_password(current_password):
                flash("A senha atual digitada está incorreta.", "danger")
                return redirect(url_for("profile.index"))

            if new_password != confirm_password:
                flash("A nova senha e a confirmação não conferem.", "danger")
                return redirect(url_for("profile.index"))

            if not new_password.strip() or len(new_password) < 6:
                flash("A nova senha deve ter no mínimo 6 caracteres válidos (não pode ser apenas espaços).", "danger")
                return redirect(url_for("profile.index"))

            user.set_password(new_password)
            user.salvar()
            session["pwd_sig"] = calcular_assinatura_senha(user.password_hash)
            flash("Senha alterada com sucesso! Outras sessões ativas foram desconectadas.", "success")

        return redirect(url_for("profile.index"))

    return render_template("profile/index.html", user=user)