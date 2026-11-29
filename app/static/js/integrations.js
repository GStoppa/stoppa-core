/**
 * Stoppa Core — Interações da Central de Integrações Multicanal
 * - Abertura suave de gavetas de configuração por canal
 * - Teste de conexão assíncrono via fetch + CSRF com atualização em tempo real do card
 */
(function () {
    "use strict";

    document.addEventListener("DOMContentLoaded", function () {
        const grid = document.getElementById("integ-channels-grid");
        const csrfToken = grid ? grid.getAttribute("data-csrf") : "";

        document.querySelectorAll(".js-toggle-config").forEach(function (btn) {
            btn.addEventListener("click", function () {
                const targetId = btn.getAttribute("data-target");
                const drawer = targetId ? document.getElementById(targetId) : null;
                if (!drawer) return;
                const willOpen = drawer.hasAttribute("hidden");
                if (willOpen) {
                    drawer.removeAttribute("hidden");
                    btn.setAttribute("aria-expanded", "true");
                    btn.textContent = "Fechar";
                } else {
                    drawer.setAttribute("hidden", "");
                    btn.setAttribute("aria-expanded", "false");
                    btn.textContent = "Configurar";
                }
            });
        });

        document.querySelectorAll(".js-test-channel").forEach(function (btn) {
            btn.addEventListener("click", async function () {
                const url = btn.getAttribute("data-url");
                const channel = btn.getAttribute("data-channel");
                const feedback = document.querySelector('[data-feedback="' + channel + '"]');
                const badge = document.querySelector('[data-status-badge="' + channel + '"]');
                if (!url) return;

                const originalLabel = btn.textContent;
                btn.disabled = true;
                btn.textContent = "Testando...";

                try {
                    const resp = await fetch(url, {
                        method: "POST",
                        headers: {
                            "Accept": "application/json",
                            "X-Requested-With": "fetch",
                            "X-CSRF-Token": csrfToken || "",
                        },
                    });
                    const data = await resp.json();

                    if (feedback) {
                        feedback.removeAttribute("hidden");
                        feedback.className = "integ-ajax-feedback " + (data.ok ? "is-ok" : "is-err");
                        feedback.textContent = data.message + (data.latency_ms ? " (" + data.latency_ms + " ms)" : "");
                    }
                    if (badge) {
                        badge.className = "integ-status-pill status-" + (data.ok ? "connected" : "error");
                        badge.textContent = data.ok ? "Conectado" : "Erro";
                    }
                } catch (err) {
                    if (feedback) {
                        feedback.removeAttribute("hidden");
                        feedback.className = "integ-ajax-feedback is-err";
                        feedback.textContent = "Falha de rede ao testar o conector.";
                    }
                } finally {
                    btn.disabled = false;
                    btn.textContent = originalLabel;
                }
            });
        });
    });
})();
