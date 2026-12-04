/**
 * STOPPA CORE — Controlador Interativo do Dashboard Analítico (/welcome)
 * - Filtros em tempo real (7d / 30d / 90d + 6 Marketplaces) via /api/dashboard/metrics
 * - Sincronização bidirecional com os Palcos 3D WebGL (dashboard-3d.js)
 * - Gráfico SVG interativo de Tendência Diária com tooltip flutuante e alternador de métrica
 * - Funil de Expedição animado, Abas de Inteligência de Estoque (Ruptura, Curva ABC, Parados)
 * - Busca instantânea por SKU e botão "Aplicar Sugestão" para reposição rápida
 */
(function () {
    "use strict";

    function formatCurrency(val) {
        return Number(val || 0).toLocaleString("pt-BR", {
            style: "currency",
            currency: "BRL"
        });
    }

    function escapeHtml(str) {
        return String(str == null ? "" : str)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    document.addEventListener("DOMContentLoaded", function () {
        const bootScript = document.getElementById("dashboard-initial-data");
        if (!bootScript) return;

        let state;
        try {
            state = JSON.parse(bootScript.textContent || "{}");
        } catch (_) {
            return;
        }

        const rootEl = document.getElementById("dash-analytics-root");
        const apiUrl = rootEl ? rootEl.getAttribute("data-api-url") : "/api/dashboard/metrics";
        const csrfToken = rootEl ? rootEl.getAttribute("data-csrf") : "";
        const stockUrlTpl = rootEl ? rootEl.getAttribute("data-stock-url-tpl") : "/stock/update/0";

        let activeDays = (state.filters && state.filters.days) || 30;
        let activeChannel = (state.filters && state.filters.channel) || "all";
        let activeSeriesMetric = state.is_gestor ? "revenue" : "units";
        let activeIntelTab = "rupture";
        let skuSearchTerm = "";

        // Glare interativo nos cards padrão Landing Page
        if (window.matchMedia("(hover: hover) and (pointer: fine)").matches) {
            document.querySelectorAll(".dash-glass-card").forEach(function (card) {
                card.addEventListener("pointermove", function (e) {
                    const r = card.getBoundingClientRect();
                    if (!r.width || !r.height) return;
                    card.style.setProperty("--glare-x", (((e.clientX - r.left) / r.width) * 100).toFixed(1) + "%");
                    card.style.setProperty("--glare-y", (((e.clientY - r.top) / r.height) * 100).toFixed(1) + "%");
                });
            });
        }

        // Coreografia suave de entrada GSAP
        if (window.gsap && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
            window.gsap.fromTo(
                "[data-dash-stagger]",
                { opacity: 0, y: 14 },
                { opacity: 1, y: 0, duration: 0.55, stagger: 0.045, ease: "expo.out", clearProps: "transform,opacity" }
            );
        }

        // Alternador Modo 3D Interativo vs Modo Compacto 2D (inicialização tardia do WebGL)
        const section3d = document.getElementById("dash-3d-section");
        const toggle3dBtn = document.getElementById("btn-toggle-3d-mode");
        const savedCompact = localStorage.getItem("stoppa_dash_compact_2d") === "1";

        function applyCompactState(isCompact) {
            if (!section3d || !toggle3dBtn) return;
            if (isCompact) {
                section3d.setAttribute("hidden", "");
                toggle3dBtn.setAttribute("aria-pressed", "false");
                toggle3dBtn.querySelector("span").textContent = "Mostrar Palcos 3D";
            } else {
                section3d.removeAttribute("hidden");
                toggle3dBtn.setAttribute("aria-pressed", "true");
                toggle3dBtn.querySelector("span").textContent = "Palcos 3D Ativos";
                if (typeof window.stoppaInitDashboard3D === "function") {
                    window.stoppaInitDashboard3D(state);
                }
                if (typeof window.stoppaResizeDashboard3D === "function") {
                    requestAnimationFrame(window.stoppaResizeDashboard3D);
                }
            }
        }
        applyCompactState(savedCompact);

        if (toggle3dBtn) {
            toggle3dBtn.addEventListener("click", function () {
                const currentlyHidden = section3d && section3d.hasAttribute("hidden");
                const nextCompact = !currentlyHidden;
                localStorage.setItem("stoppa_dash_compact_2d", nextCompact ? "1" : "0");
                applyCompactState(nextCompact);
            });
        }

        // =====================================================================
        // RENDERIZAÇÃO DO GRÁFICO SVG INTERATIVO DE TENDÊNCIA DIÁRIA
        // =====================================================================
        const chartSvg = document.getElementById("dash-trend-svg");
        const chartTooltip = document.getElementById("dash-trend-tooltip");
        const chartWrap = document.getElementById("dash-trend-wrap");

        function renderTrendChart() {
            if (!chartSvg) return;
            const series = state.daily_series || [];
            const w = 680;
            const h = 230;
            const padL = 48;
            const padR = 18;
            const padT = 18;
            const padB = 32;
            const innerW = w - padL - padR;
            const innerH = h - padT - padB;

            if (!series.length) {
                chartSvg.innerHTML = "";
                return;
            }

            const values = series.map(function (d) {
                return Number(d[activeSeriesMetric] || 0);
            });
            const maxV = Math.max(1, ...values);

            const pts = series.map(function (d, i) {
                const x = padL + (series.length === 1 ? innerW / 2 : (i / (series.length - 1)) * innerW);
                const y = padT + innerH - (Number(d[activeSeriesMetric] || 0) / maxV) * innerH;
                return { x: x, y: y, d: d };
            });

            const linePath = pts
                .map(function (p, idx) {
                    return (idx === 0 ? "M " : "L ") + p.x.toFixed(1) + " " + p.y.toFixed(1);
                })
                .join(" ");

            const areaPath =
                linePath +
                " L " +
                pts[pts.length - 1].x.toFixed(1) +
                " " +
                (padT + innerH) +
                " L " +
                pts[0].x.toFixed(1) +
                " " +
                (padT + innerH) +
                " Z";

            let gridLines = "";
            for (let g = 0; g <= 3; g++) {
                const gy = padT + (g / 3) * innerH;
                const gVal = maxV * (1 - g / 3);
                const labelTxt =
                    activeSeriesMetric === "revenue"
                        ? gVal >= 1000
                            ? "R$" + (gVal / 1000).toFixed(1) + "k"
                            : "R$" + Math.round(gVal)
                        : Math.round(gVal);
                gridLines +=
                    '<line x1="' + padL + '" y1="' + gy.toFixed(1) + '" x2="' + (w - padR) + '" y2="' + gy.toFixed(1) + '" class="dash-svg-grid"/>' +
                    '<text x="' + (padL - 8) + '" y="' + (gy + 4).toFixed(1) + '" text-anchor="end" class="dash-svg-axis">' + labelTxt + "</text>";
            }

            const stepX = Math.max(1, Math.ceil(series.length / 7));
            let xLabels = "";
            pts.forEach(function (p, idx) {
                if (idx % stepX === 0 || idx === pts.length - 1) {
                    xLabels +=
                        '<text x="' + p.x.toFixed(1) + '" y="' + (h - 8) + '" text-anchor="middle" class="dash-svg-axis">' +
                        escapeHtml(p.d.label) +
                        "</text>";
                }
            });

            let circles = "";
            pts.forEach(function (p, idx) {
                circles +=
                    '<circle cx="' + p.x.toFixed(1) + '" cy="' + p.y.toFixed(1) + '" r="4.2" class="dash-svg-dot" data-pt-idx="' + idx + '"/>';
            });

            chartSvg.innerHTML =
                '<defs>' +
                '  <linearGradient id="dashAreaGrad" x1="0" y1="0" x2="0" y2="1">' +
                '    <stop offset="0%" stop-color="#f97316" stop-opacity="0.36"/>' +
                '    <stop offset="100%" stop-color="#f97316" stop-opacity="0.0"/>' +
                "  </linearGradient>" +
                "</defs>" +
                gridLines +
                '<path d="' + areaPath + '" fill="url(#dashAreaGrad)"/>' +
                '<path d="' + linePath + '" fill="none" stroke="#f97316" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>' +
                circles +
                xLabels;

            chartSvg.querySelectorAll(".dash-svg-dot").forEach(function (dot) {
                dot.addEventListener("mouseenter", function () {
                    const idx = Number(dot.getAttribute("data-pt-idx"));
                    const item = series[idx];
                    if (!item || !chartTooltip || !chartWrap) return;
                    const extraRev = state.is_gestor ? " · " + formatCurrency(item.revenue) : "";
                    chartTooltip.textContent =
                        item.label + " · " + item.orders + " ped · " + item.units + " un" + extraRev;
                    chartTooltip.hidden = false;
                });
            });

            if (chartWrap && chartTooltip) {
                chartWrap.onmousemove = function (ev) {
                    if (chartTooltip.hidden) return;
                    const rect = chartWrap.getBoundingClientRect();
                    chartTooltip.style.left = Math.max(70, Math.min(rect.width - 70, ev.clientX - rect.left)) + "px";
                    chartTooltip.style.top = Math.max(28, ev.clientY - rect.top - 14) + "px";
                };
                chartWrap.onmouseleave = function () {
                    chartTooltip.hidden = true;
                };
            }
        }

        // =====================================================================
        // FUNIL DE EXPEDIÇÃO & CHIPS DE CANAIS
        // =====================================================================
        function renderFunnelAndChannels() {
            const funnelContainer = document.getElementById("dash-funnel-bars");
            if (funnelContainer) {
                const funnel = state.funnel || [];
                funnelContainer.innerHTML = funnel
                    .map(function (f) {
                        const cls = f.status === "cancelado" ? "is-danger" : f.status === "entregue" ? "is-emerald" : "";
                        return (
                            '<div class="dash-funnel-row">' +
                            '  <div class="dash-funnel-meta">' +
                            "    <span>" + escapeHtml(f.label) + "</span>" +
                            "    <strong>" + f.count + " (" + f.pct + "%)</strong>" +
                            "  </div>" +
                            '  <div class="dash-funnel-track">' +
                            '    <div class="dash-funnel-fill ' + cls + '" style="width:' + Math.max(2, f.pct) + '%"></div>' +
                            "  </div>" +
                            "</div>"
                        );
                    })
                    .join("");
            }

            // Sincroniza chips abaixo do Palco 3D #1
            document.querySelectorAll("[data-dash-channel-chip]").forEach(function (chip) {
                const code = chip.getAttribute("data-dash-channel-chip");
                chip.classList.toggle("is-active", code === activeChannel);
            });
        }

        // =====================================================================
        // TABELA DE INTELIGÊNCIA DE ESTOQUE (RUPTURA / CURVA ABC / PARADOS)
        // =====================================================================
        function renderInventoryTable() {
            const tbody = document.getElementById("dash-intel-tbody");
            const thead = document.getElementById("dash-intel-thead");
            if (!tbody || !thead) return;

            const inv = state.inventory || {};
            let rows =
                activeIntelTab === "abc"
                    ? inv.abc_curve || []
                    : activeIntelTab === "dead"
                    ? inv.dead_stock || []
                    : inv.rupture_risk || [];

            if (skuSearchTerm) {
                const q = skuSearchTerm.toLowerCase();
                rows = rows.filter(function (r) {
                    return (
                        String(r.sku || "").toLowerCase().includes(q) ||
                        String(r.display_name || "").toLowerCase().includes(q) ||
                        String(r.category_name || "").toLowerCase().includes(q)
                    );
                });
            }

            if (activeIntelTab === "rupture") {
                thead.innerHTML =
                    "<tr>" +
                    "<th>Produto / SKU</th>" +
                    "<th>Saldo / Mín</th>" +
                    "<th>Giro Diário</th>" +
                    "<th>Cobertura Estimada</th>" +
                    "<th>Sugestão (+30d)</th>" +
                    "<th class='text-right'>Reposição Rápida</th>" +
                    "</tr>";

                if (!rows.length) {
                    tbody.innerHTML =
                        '<tr><td colspan="6" class="text-center text-muted py-4">Nenhum SKU em risco de ruptura para o filtro atual.</td></tr>';
                    return;
                }

                tbody.innerHTML = rows
                    .map(function (r) {
                        const covBadge =
                            r.stock_quantity === 0
                                ? '<span class="integ-status-pill status-error">Esgotado (0d)</span>'
                                : r.coverage_days !== null
                                ? '<span class="integ-status-pill ' +
                                  (r.urgency === "critical" ? "status-error" : "status-token_expired") +
                                  '">' + r.coverage_days + " dia(s)</span>"
                                : '<span class="integ-status-pill status-token_expired">Abaixo do mín.</span>';

                        const targetNewStock = r.stock_quantity + r.suggested_restock;
                        const actionUrl = stockUrlTpl.replace(/\/0(\/|$)/, "/" + r.variant_id + "$1");

                        return (
                            "<tr>" +
                            "<td><strong>" + escapeHtml(r.display_name) + "</strong><small class='text-muted d-block'><code>" + escapeHtml(r.sku) + "</code> · " + escapeHtml(r.category_name) + "</small></td>" +
                            "<td><strong>" + r.stock_quantity + " un</strong> <small class='text-muted'>(mín " + r.min_stock + ")</small></td>" +
                            "<td><code>" + r.avg_daily_sales + " un/d</code></td>" +
                            "<td>" + covBadge + "</td>" +
                            "<td><strong class='text-emerald'>+" + r.suggested_restock + " un</strong> <small class='text-muted'>(meta " + targetNewStock + ")</small></td>" +
                            "<td class='text-right'>" +
                            '  <form method="POST" action="' + escapeHtml(actionUrl) + '" class="quick-stock-form dash-restock-form">' +
                            '    <input type="hidden" name="csrf_token" value="' + escapeHtml(csrfToken) + '">' +
                            '    <input type="hidden" name="expected_stock" value="' + r.stock_quantity + '">' +
                            '    <input type="hidden" name="reason" value="Reposição inteligente pelo Dashboard">' +
                            '    <input type="number" name="stock_quantity" value="' + targetNewStock + '" min="0" class="form-control dash-restock-input" title="Novo saldo físico após reposição" required>' +
                            '    <button type="submit" class="btn-action btn-edit">Aplicar</button>' +
                            "  </form>" +
                            "</td>" +
                            "</tr>"
                        );
                    })
                    .join("");
            } else if (activeIntelTab === "abc") {
                thead.innerHTML =
                    "<tr>" +
                    "<th>Classe</th>" +
                    "<th>Produto / SKU</th>" +
                    "<th>Categoria</th>" +
                    "<th>Unidades Vendidas</th>" +
                    "<th>Participação</th>" +
                    (state.is_gestor ? "<th class='text-right'>Receita no Período</th>" : "<th class='text-right'>Saldo Atual</th>") +
                    "</tr>";

                if (!rows.length) {
                    tbody.innerHTML =
                        '<tr><td colspan="6" class="text-center text-muted py-4">Nenhum SKU encontrado.</td></tr>';
                    return;
                }

                tbody.innerHTML = rows
                    .map(function (r) {
                        const clsPill =
                            r.abc_class === "A"
                                ? "status-connected"
                                : r.abc_class === "B"
                                ? "status-token_expired"
                                : "status-disconnected";
                        const colRight = state.is_gestor
                            ? "<strong>" + formatCurrency(r.revenue) + "</strong>"
                            : "<strong>" + r.stock_quantity + " un</strong>";

                        return (
                            "<tr>" +
                            '<td><span class="integ-status-pill ' + clsPill + '">Classe ' + escapeHtml(r.abc_class) + "</span></td>" +
                            "<td><strong>" + escapeHtml(r.display_name) + "</strong><small class='text-muted d-block'><code>" + escapeHtml(r.sku) + "</code></small></td>" +
                            "<td>" + escapeHtml(r.category_name) + "</td>" +
                            "<td><strong>" + r.sold_units + " un</strong></td>" +
                            "<td><code>" + r.share_pct + "%</code></td>" +
                            "<td class='text-right'>" + colRight + "</td>" +
                            "</tr>"
                        );
                    })
                    .join("");
            } else {
                thead.innerHTML =
                    "<tr>" +
                    "<th>Produto / SKU</th>" +
                    "<th>Categoria</th>" +
                    "<th>Saldo Parado</th>" +
                    "<th>Saídas no Período</th>" +
                    (state.is_gestor ? "<th class='text-right'>Capital Imobilizado</th>" : "<th class='text-right'>Estoque Mínimo</th>") +
                    "</tr>";

                if (!rows.length) {
                    tbody.innerHTML =
                        '<tr><td colspan="5" class="text-center text-muted py-4">Excelente! Nenhum SKU com estoque parado no período selecionado.</td></tr>';
                    return;
                }

                tbody.innerHTML = rows
                    .map(function (r) {
                        const colRight = state.is_gestor
                            ? "<strong>" + formatCurrency(r.tied_capital) + "</strong>"
                            : "<span>" + r.min_stock + " un</span>";

                        return (
                            "<tr>" +
                            "<td><strong>" + escapeHtml(r.display_name) + "</strong><small class='text-muted d-block'><code>" + escapeHtml(r.sku) + "</code></small></td>" +
                            "<td>" + escapeHtml(r.category_name) + "</td>" +
                            "<td><strong>" + r.stock_quantity + " un</strong></td>" +
                            "<td><span class='text-muted'>0 un (" + activeDays + "d)</span></td>" +
                            "<td class='text-right'>" + colRight + "</td>" +
                            "</tr>"
                        );
                    })
                    .join("");
            }
        }

        // =====================================================================
        // ATUALIZAÇÃO DOS KPIS SUPERIORES
        // =====================================================================
        function updateTopKpis() {
            const s = state.summary || {};
            const setTxt = function (id, txt) {
                const el = document.getElementById(id);
                if (el) el.textContent = txt;
            };

            if (state.is_gestor) {
                setTxt("kpi-val-revenue", formatCurrency(s.receita_periodo));
                setTxt("kpi-sub-ticket", "Ticket médio: " + formatCurrency(s.ticket_medio));
                setTxt("kpi-val-patrimony", formatCurrency(s.valor_estoque));
                setTxt(
                    "kpi-sub-margin",
                    "Lucro proj.: " + formatCurrency(s.lucro_projetado) + " (" + s.margem_geral + "%)"
                );
            } else {
                setTxt("kpi-val-units-sold", s.pecas_vendidas + " un");
                setTxt("kpi-val-stock-units", s.total_unidades + " un");
            }

            setTxt("kpi-val-orders", String(s.pedidos_confirmados || 0));
            setTxt(
                "kpi-sub-orders",
                (s.pecas_vendidas || 0) + " un expedidas · Cancel.: " + (s.taxa_cancelamento_pct || 0) + "%"
            );
            setTxt("kpi-val-rupture", String(s.ruptura_critica_count || 0));
            setTxt(
                "kpi-sub-rupture",
                (s.dead_stock_count || 0) + " sem giro · " + ((state.sync_health && state.sync_health.drifted_listings) || 0) + " drift(s)"
            );
            setTxt(
                "dash-active-filter-badge",
                (state.filters && state.filters.channel_label ? state.filters.channel_label : "Todos") +
                    " · " +
                    activeDays +
                    " dias"
            );
            const deadTabBtn = document.querySelector('[data-intel-tab="dead"]');
            if (deadTabBtn) {
                deadTabBtn.textContent = "Estoque Parado (" + (s.dead_stock_count || 0) + ")";
            }
        }

        function refreshAllUI() {
            updateTopKpis();
            renderTrendChart();
            renderFunnelAndChannels();
            renderInventoryTable();
            if (typeof window.stoppaUpdateDashboard3D === "function") {
                window.stoppaUpdateDashboard3D(state);
            }
        }

        // Busca remota AJAX ao trocar período ou canal
        async function fetchDashboardMetrics(days, channel) {
            activeDays = days;
            activeChannel = channel;

            document.querySelectorAll("[data-dash-days]").forEach(function (btn) {
                btn.classList.toggle("is-active", Number(btn.getAttribute("data-dash-days")) === activeDays);
            });
            const selCh = document.getElementById("dash-channel-select");
            if (selCh) selCh.value = activeChannel;

            try {
                const url =
                    apiUrl +
                    "?days=" +
                    encodeURIComponent(activeDays) +
                    "&channel=" +
                    encodeURIComponent(activeChannel);
                const resp = await fetch(url, {
                    headers: { Accept: "application/json", "X-Requested-With": "fetch" }
                });
                if (!resp.ok) return;
                const payload = await resp.json();
                if (payload && payload.ok && payload.data) {
                    state = payload.data;
                    refreshAllUI();
                }
            } catch (_) {
                // Mantém estado local em caso de instabilidade momentânea
            }
        }

        // Exposto para clique nas torres do Palco 3D #1
        window.stoppaDashSelectChannel = function (channelCode) {
            fetchDashboardMetrics(activeDays, channelCode || "all");
        };

        // Listeners de período, canal, métrica do gráfico, abas e busca
        document.querySelectorAll("[data-dash-days]").forEach(function (btn) {
            btn.addEventListener("click", function () {
                fetchDashboardMetrics(Number(btn.getAttribute("data-dash-days")), activeChannel);
            });
        });

        const chSelect = document.getElementById("dash-channel-select");
        if (chSelect) {
            chSelect.addEventListener("change", function () {
                fetchDashboardMetrics(activeDays, chSelect.value);
            });
        }

        document.querySelectorAll("[data-dash-channel-chip]").forEach(function (chip) {
            chip.addEventListener("click", function () {
                const code = chip.getAttribute("data-dash-channel-chip");
                const next = activeChannel === code ? "all" : code;
                fetchDashboardMetrics(activeDays, next);
            });
        });

        document.querySelectorAll("[data-series-metric]").forEach(function (btn) {
            btn.addEventListener("click", function () {
                activeSeriesMetric = btn.getAttribute("data-series-metric");
                document.querySelectorAll("[data-series-metric]").forEach(function (b) {
                    b.classList.toggle("is-active", b === btn);
                });
                renderTrendChart();
            });
        });

        document.querySelectorAll("[data-intel-tab]").forEach(function (tabBtn) {
            tabBtn.addEventListener("click", function () {
                activeIntelTab = tabBtn.getAttribute("data-intel-tab");
                document.querySelectorAll("[data-intel-tab]").forEach(function (b) {
                    b.classList.toggle("is-active", b === tabBtn);
                });
                renderInventoryTable();
            });
        });

        const searchInput = document.getElementById("dash-sku-search");
        if (searchInput) {
            searchInput.addEventListener("input", function () {
                skuSearchTerm = searchInput.value.trim();
                renderInventoryTable();
            });
        }

        // Render inicial no frame zero
        refreshAllUI();
    });
})();
