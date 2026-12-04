/**
 * STOPPA CORE — Motor Global do Painel Administrativo & Autenticação
 * Preserva 100% dos utilitários (alertas, steppers, gaveta mobile, segredo webhook, history back)
 * e adiciona micro-animações leves (entrada escalonada limpa + brilho sutil em mouse fino).
 */

/**
 * Remove o alerta com transição de opacidade e encolhimento vertical.
 * @param {HTMLElement} botao - O botão de fechar clicado.
 */
function fecharAlerta(botao) {
    const alerta = botao.closest(".alert");
    if (!alerta || alerta.dataset.closing === "true") return;
    alerta.dataset.closing = "true";

    alerta.style.transition =
        "opacity 0.22s ease, transform 0.22s ease, max-height 0.26s ease, margin 0.22s ease, padding 0.22s ease";
    alerta.style.opacity = "0";
    alerta.style.transform = "translateY(-6px)";
    alerta.style.maxHeight = alerta.offsetHeight + "px";

    setTimeout(() => {
        alerta.style.maxHeight = "0px";
        alerta.style.paddingTop = "0px";
        alerta.style.paddingBottom = "0px";
        alerta.style.marginTop = "0px";
        alerta.style.marginBottom = "0px";
    }, 50);

    setTimeout(() => {
        alerta.remove();
        const container = document.querySelector(".alerts-container");
        if (container && container.querySelectorAll(".alert").length === 0) {
            container.remove();
        }
    }, 280);
}

/**
 * Inicializa os steppers integrados nos formulários de ajuste rápido de estoque.
 */
function inicializarSteppersEstoque(contexto = document) {
    const formularios = contexto.querySelectorAll(".quick-stock-form");

    formularios.forEach((form) => {
        const input = form.querySelector(".quick-stock-input");
        if (!input || input.closest(".stepper-widget")) return;

        const widget = document.createElement("div");
        widget.className = "stepper-widget";
        input.parentNode.insertBefore(widget, input);
        widget.appendChild(input);

        const arrows = document.createElement("div");
        arrows.className = "stepper-arrows";
        arrows.innerHTML = `
            <button type="button" class="stepper-arrow up" title="Aumentar (+1)" aria-label="Aumentar 1 unidade" tabindex="-1">
                <svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="m18 15-6-6-6 6"/></svg>
            </button>
            <button type="button" class="stepper-arrow down" title="Diminuir (-1)" aria-label="Diminuir 1 unidade" tabindex="-1">
                <svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>
            </button>
        `;
        widget.appendChild(arrows);

        function pulsarWidget() {
            widget.classList.remove("is-bumped");
            void widget.offsetWidth;
            widget.classList.add("is-bumped");
            setTimeout(() => widget.classList.remove("is-bumped"), 260);
        }

        arrows.querySelector(".up").addEventListener("click", (e) => {
            e.preventDefault();
            e.stopPropagation();
            const valorAtual = parseInt(input.value, 10) || 0;
            input.value = valorAtual + 1;
            pulsarWidget();
            input.dispatchEvent(new Event("input", { bubbles: true }));
            input.dispatchEvent(new Event("change", { bubbles: true }));
        });

        arrows.querySelector(".down").addEventListener("click", (e) => {
            e.preventDefault();
            e.stopPropagation();
            const valorAtual = parseInt(input.value, 10) || 0;
            input.value = Math.max(0, valorAtual - 1);
            pulsarWidget();
            input.dispatchEvent(new Event("input", { bubbles: true }));
            input.dispatchEvent(new Event("change", { bubbles: true }));
        });
    });
}

document.addEventListener("DOMContentLoaded", () => {
    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const hasFinePointer = window.matchMedia("(hover: hover) and (pointer: fine)").matches;

    // 1. Menu Mobile (Gaveta Lateral, Overlay e tecla Escape)
    const mobileBtn = document.getElementById("mobile-menu-btn");
    const sidebar = document.getElementById("sidebar");
    const overlay = document.getElementById("sidebar-overlay");

    function abrirMenuMobile() {
        if (sidebar) sidebar.classList.add("is-open");
        if (overlay) overlay.classList.add("is-active");
        if (mobileBtn) mobileBtn.setAttribute("aria-expanded", "true");
        document.body.style.overflow = "hidden";
    }

    function fecharMenuMobile() {
        if (sidebar) sidebar.classList.remove("is-open");
        if (overlay) overlay.classList.remove("is-active");
        if (mobileBtn) mobileBtn.setAttribute("aria-expanded", "false");
        document.body.style.overflow = "";
    }

    if (mobileBtn) {
        mobileBtn.addEventListener("click", () => {
            const aberto = sidebar && sidebar.classList.contains("is-open");
            if (aberto) fecharMenuMobile();
            else abrirMenuMobile();
        });
    }

    if (overlay) {
        overlay.addEventListener("click", fecharMenuMobile);
    }

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && sidebar && sidebar.classList.contains("is-open")) {
            fecharMenuMobile();
        }
    });

    window.addEventListener("resize", () => {
        if (window.innerWidth > 1024 && sidebar && sidebar.classList.contains("is-open")) {
            fecharMenuMobile();
        }
    });

    // 2. Delegação única de clique para alertas dinâmicos
    document.addEventListener("click", (e) => {
        const btn = e.target.closest(".alert-close");
        if (btn) {
            fecharAlerta(btn);
        }
    });

    // 3. Dispensar alertas automaticamente após 6 segundos
    document.querySelectorAll(".alert").forEach((alerta) => {
        setTimeout(() => {
            if (document.body.contains(alerta)) {
                const btn = alerta.querySelector(".alert-close");
                if (btn) fecharAlerta(btn);
            }
        }, 6000);
    });

    // 4. Confirmação defensiva na exclusão de membros da equipe
    document.querySelectorAll(".form-delete-member").forEach((form) => {
        form.addEventListener("submit", (e) => {
            const name = form.dataset.name || "este membro";
            if (!confirm(`Tem certeza de que deseja remover o acesso de "${name}" desta loja?`)) {
                e.preventDefault();
            }
        });
    });

    // 5. Inicialização única dos steppers de estoque presentes no DOM
    inicializarSteppersEstoque(document);

    // 5b. Preview global de upload de imagem (atende /store/settings e /products/* com trava de 2MB)
    document.addEventListener("change", (e) => {
        const input = e.target.closest(".file-preview-input");
        if (!input || !input.files || !input.files[0]) return;
        const file = input.files[0];
        if (file.size > 2 * 1024 * 1024) {
            alert("A imagem selecionada excede o limite máximo de 2MB.");
            input.value = "";
            return;
        }
        const targetId = input.dataset.previewTarget;
        const container = targetId ? document.getElementById(targetId) : null;
        if (!container) return;

        const reader = new FileReader();
        reader.onload = (re) => {
            container.innerHTML = "";
            const img = document.createElement("img");
            img.src = re.target.result;
            img.alt = "Preview";
            container.appendChild(img);
        };
        reader.readAsDataURL(file);
    });

    // 6. Botão "Voltar" desacoplado de inline handlers (tela 403 e utilitários)
    const btnHistoryBack = document.getElementById("btn-history-back");
    if (btnHistoryBack) {
        btnHistoryBack.addEventListener("click", () => {
            window.history.back();
        });
    }

    // 7. Cópia e rotação defensiva do segredo de Webhook em /store/settings
    const btnCopyWebhookSecret = document.getElementById("btn-copy-webhook-secret");
    const inputWebhookSecret = document.getElementById("store-webhook-secret");
    if (btnCopyWebhookSecret && inputWebhookSecret) {
        btnCopyWebhookSecret.addEventListener("click", async () => {
            const secretVal = inputWebhookSecret.value || "";
            if (!secretVal) return;

            let copiado = false;
            try {
                if (navigator.clipboard && navigator.clipboard.writeText) {
                    await navigator.clipboard.writeText(secretVal);
                    copiado = true;
                }
            } catch (_) {
                copiado = false;
            }

            if (!copiado) {
                inputWebhookSecret.select();
                inputWebhookSecret.setSelectionRange(0, secretVal.length);
                try {
                    copiado = document.execCommand("copy");
                } catch (_) {
                    copiado = false;
                }
            }

            if (copiado) {
                const original = btnCopyWebhookSecret.textContent;
                btnCopyWebhookSecret.textContent = "Copiado!";
                btnCopyWebhookSecret.classList.add("is-copied");
                setTimeout(() => {
                    btnCopyWebhookSecret.textContent = original;
                    btnCopyWebhookSecret.classList.remove("is-copied");
                }, 1600);
            }
        });
    }

    document.querySelectorAll(".form-regenerate-secret").forEach((form) => {
        form.addEventListener("submit", (e) => {
            const confirmado = confirm(
                "Tem certeza de que deseja regenerar o segredo de webhook da loja?\n\n" +
                "Integrações externas configuradas com o segredo anterior deixarão de autenticar até serem atualizadas."
            );
            if (!confirmado) {
                e.preventDefault();
            }
        });
    });

    // 8. Entrada escalonada leve & limpa nos painéis internos (sem travar :hover)
    if (!prefersReducedMotion) {
        const enterTargets = document.querySelectorAll(
            ".dashboard-metrics-grid .kpi-card, .content-body > .content-box, .content-body > .dashboard-split-layout > .content-panel, .content-body > .form-container-sm > .content-box, .content-body > .form-container-md .content-box, .auth-split-shell, .auth-card-solo"
        );
        enterTargets.forEach((el, idx) => {
            el.style.animationDelay = `${Math.min(idx * 45, 240)}ms`;
            el.classList.add("app-enter-animating");
            el.addEventListener(
                "animationend",
                () => {
                    el.classList.remove("app-enter-animating");
                    el.style.animationDelay = "";
                },
                { once: true }
            );
        });
    }

    // 9. Brilho especular suave sob o cursor em dispositivos com mouse fino
    if (!prefersReducedMotion && hasFinePointer) {
        document.querySelectorAll(".kpi-card, .channel-integration-item").forEach((card) => {
            card.addEventListener("pointermove", (e) => {
                const rect = card.getBoundingClientRect();
                if (!rect.width || !rect.height) return;
                const px = ((e.clientX - rect.left) / rect.width) * 100;
                const py = ((e.clientY - rect.top) / rect.height) * 100;
                card.style.setProperty("--glare-x", `${px.toFixed(1)}%`);
                card.style.setProperty("--glare-y", `${py.toFixed(1)}%`);
            });
        });
    }
});
