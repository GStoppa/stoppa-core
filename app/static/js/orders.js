document.addEventListener("DOMContentLoaded", () => {
    const CHANNEL_PREFIXES = {
        aliexpress: "ALI",
        amazon: "AMZ",
        mercadolivre: "MLB",
        shein: "SHN",
        shopee: "SHP",
        tiktok: "TTS"
    };

    const SAMPLE_CUSTOMERS = [
        { name: "Mariana Alves Costa", doc: "348.912.408-22", notes: "Envio Expresso / Coleta agendada" },
        { name: "Rafael Mendonça Duarte", doc: "194.625.830-15", notes: "Entrega Full no mesmo dia" },
        { name: "Camila Ferreira Rocha", doc: "429.701.558-90", notes: "Embalagem reforçada solicitada" },
        { name: "Lucas Andrade Nogueira", doc: "082.519.774-06", notes: "Despacho prioritário" },
        { name: "Beatriz Teixeira Gomes", doc: "276.843.119-44", notes: "Pedido via campanha relâmpago" }
    ];

    // 1. Expansão em acordeão dos itens de cada pedido
    const orderRows = document.querySelectorAll(".order-accordion-row");
    orderRows.forEach((row) => {
        row.addEventListener("click", (e) => {
            if (
                e.target.closest("button") ||
                e.target.closest("a") ||
                e.target.closest("form") ||
                e.target.closest("select") ||
                e.target.closest("input")
            ) {
                return;
            }
            const orderId = row.dataset.orderId;
            const subRow = document.getElementById(`order-items-${orderId}`);
            const chevron = document.getElementById(`chevron-order-${orderId}`);

            if (subRow) subRow.classList.toggle("is-open");
            if (chevron) chevron.classList.toggle("is-expanded");
        });
    });

    // 2. Confirmação defensiva ao cancelar pedido (estorno de estoque)
    const statusForms = document.querySelectorAll(".form-update-order-status");
    statusForms.forEach((form) => {
        form.addEventListener("submit", (e) => {
            const select = form.querySelector('select[name="status"]');
            const orderCode = form.dataset.orderCode || "";
            const currentStatus = form.dataset.currentStatus || "";

            if (select && select.value === "cancelado" && currentStatus !== "cancelado") {
                const confirmado = confirm(
                    `Tem certeza de que deseja CANCELAR o pedido #${orderCode}?\n\n` +
                    `As unidades vendidas serão devolvidas automaticamente ao estoque físico e registradas na Auditoria.`
                );
                if (!confirmado) {
                    e.preventDefault();
                }
            }
        });
    });

    // 3. Controle de abertura/fechamento do Simulador Multicanal
    const simulatorPanel = document.getElementById("simulator-panel");
    const btnToggleSimulator = document.getElementById("btn-toggle-simulator");
    const btnCloseSimulator = document.getElementById("btn-close-simulator");

    function setSimulatorOpen(open) {
        if (!simulatorPanel) return;
        simulatorPanel.classList.toggle("is-open", open);
        if (btnToggleSimulator) {
            btnToggleSimulator.setAttribute("aria-expanded", open ? "true" : "false");
        }
    }

    if (btnToggleSimulator && simulatorPanel) {
        btnToggleSimulator.addEventListener("click", () => {
            const isOpen = simulatorPanel.classList.contains("is-open");
            setSimulatorOpen(!isOpen);
        });
    }

    if (btnCloseSimulator) {
        btnCloseSimulator.addEventListener("click", () => setSimulatorOpen(false));
    }

    // Caso não existam variantes cadastradas, encerra inicialização do formulário do simulador
    const formSimulate = document.getElementById("form-simulate-order");
    if (!formSimulate || !simulatorPanel) return;

    const storeId = parseInt(simulatorPanel.dataset.storeId || "1", 10);
    const webhookSecret = (simulatorPanel.dataset.webhookSecret || "").trim();
    const channelCards = formSimulate.querySelectorAll(".sim-channel-card");
    const channelRadios = formSimulate.querySelectorAll('input[name="channel"]');
    const inputCustomerName = document.getElementById("sim_customer_name");
    const inputCustomerDoc = document.getElementById("sim_customer_doc");
    const inputExternalId = document.getElementById("sim_external_id");
    const selectSimStatus = document.getElementById("sim_status");
    const inputNotes = document.getElementById("sim_notes");
    const itemsList = document.getElementById("sim-items-list");
    const btnAddItem = document.getElementById("btn-add-sim-item");
    const btnRandomCustomer = document.getElementById("btn-random-customer");
    const totalDisplay = document.getElementById("sim-total-display");

    const endpointUrlEl = document.getElementById("webhook-endpoint-url");
    const jsonPreviewEl = document.getElementById("webhook-json-preview");
    const btnCopyWebhook = document.getElementById("btn-copy-webhook");
    const btnFireWebhook = document.getElementById("btn-fire-webhook");
    const webhookFeedbackEl = document.getElementById("webhook-response-feedback");

    // Guarda o template das opções de variantes a partir da primeira linha renderizada pelo Jinja
    const firstSelect = itemsList ? itemsList.querySelector(".sim-variant-select") : null;
    const variantOptionsHtml = firstSelect ? firstSelect.innerHTML : "";

    function getSelectedChannel() {
        const checked = formSimulate.querySelector('input[name="channel"]:checked');
        return checked ? checked.value : "aliexpress";
    }

    function generateOrderCode(channel) {
        const prefix = CHANNEL_PREFIXES[channel] || "PED";
        const now = new Date();
        const yy = String(now.getFullYear()).slice(-2);
        const mm = String(now.getMonth() + 1).padStart(2, "0");
        const dd = String(now.getDate()).padStart(2, "0");
        const rand = Math.floor(1000 + Math.random() * 9000);
        return `${prefix}-${yy}${mm}${dd}-${rand}`;
    }

    function formatCurrencyBR(val) {
        const num = Number.isFinite(val) ? val : 0;
        return num.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
    }

    function syncRowPriceFromVariant(row) {
        const select = row.querySelector(".sim-variant-select");
        const priceInput = row.querySelector(".sim-price-input");
        if (!select || !priceInput) return;

        const opt = select.options[select.selectedIndex];
        if (opt && opt.dataset.price) {
            priceInput.value = parseFloat(opt.dataset.price).toFixed(2);
        }
    }

    let cachedAutoCode = "";

    function getFallbackOrderCode(channel) {
        if (!cachedAutoCode) {
            cachedAutoCode = generateOrderCode(channel);
        }
        return cachedAutoCode;
    }

    function buildWebhookPayload() {
        const channel = getSelectedChannel();
        const items = [];

        itemsList.querySelectorAll(".sim-item-row").forEach((row) => {
            const select = row.querySelector(".sim-variant-select");
            const qtyInput = row.querySelector(".sim-qty-input");
            const priceInput = row.querySelector(".sim-price-input");
            if (!select || !select.value) return;

            const opt = select.options[select.selectedIndex];
            const sku = opt ? opt.dataset.sku : "";
            const qty = Math.max(1, parseInt(qtyInput.value || "1", 10) || 1);
            const unitPrice = Math.max(0, parseFloat(priceInput.value || "0") || 0);

            items.push({
                sku: sku,
                quantity: qty,
                unit_price: Number(unitPrice.toFixed(2))
            });
        });

        const payload = {
            store_id: storeId,
            external_order_id: (inputExternalId.value || "").trim() || getFallbackOrderCode(channel),
            status: selectSimStatus ? selectSimStatus.value : "pago",
            customer_name: (inputCustomerName.value || "").trim() || "Cliente Marketplace",
            items: items
        };

        const doc = (inputCustomerDoc.value || "").trim();
        if (doc) payload.customer_document = doc;

        const notes = (inputNotes.value || "").trim();
        if (notes) payload.notes = notes;

        return payload;
    }

    function recalculateSimulator() {
        let total = 0;
        let hasInsufficientStock = false;

        // Soma quantidades pedidas por variant_id para validar caso o mesmo SKU seja repetido
        const requestedByVariant = {};
        itemsList.querySelectorAll(".sim-item-row").forEach((row) => {
            const select = row.querySelector(".sim-variant-select");
            const qtyInput = row.querySelector(".sim-qty-input");
            if (!select || !select.value) return;
            const qty = Math.max(1, parseInt(qtyInput.value || "1", 10) || 1);
            requestedByVariant[select.value] = (requestedByVariant[select.value] || 0) + qty;
        });

        itemsList.querySelectorAll(".sim-item-row").forEach((row) => {
            const select = row.querySelector(".sim-variant-select");
            const qtyInput = row.querySelector(".sim-qty-input");
            const priceInput = row.querySelector(".sim-price-input");
            const feedback = row.querySelector(".sim-stock-feedback");

            if (!select || !select.value) return;
            const opt = select.options[select.selectedIndex];
            const stock = parseInt(opt.dataset.stock || "0", 10);
            const qty = Math.max(1, parseInt(qtyInput.value || "1", 10) || 1);
            const price = Math.max(0, parseFloat(priceInput.value || "0") || 0);

            total += qty * price;

            const totalRequestedForSku = requestedByVariant[select.value] || qty;
            if (feedback) {
                if (totalRequestedForSku > stock) {
                    hasInsufficientStock = true;
                    feedback.textContent = `Estoque insuficiente: saldo físico atual de ${stock} un (solicitado: ${totalRequestedForSku} un).`;
                    feedback.className = "sim-stock-feedback text-danger";
                } else {
                    const restante = stock - totalRequestedForSku;
                    feedback.textContent = `Saldo físico: ${stock} un → Restará após a baixa: ${restante} un`;
                    feedback.className = "sim-stock-feedback text-muted";
                }
            }
        });

        if (totalDisplay) {
            totalDisplay.textContent = formatCurrencyBR(total);
        }

        const channel = getSelectedChannel();
        if (endpointUrlEl) {
            endpointUrlEl.textContent = `/orders/webhook/${channel}`;
        }

        if (jsonPreviewEl) {
            const payload = buildWebhookPayload();
            jsonPreviewEl.textContent = JSON.stringify(payload, null, 2);
        }

        const btnSubmit = document.getElementById("btn-submit-simulation");
        if (btnSubmit) {
            btnSubmit.dataset.insufficient = hasInsufficientStock ? "true" : "false";
        }
    }

    function bindSimRowEvents(row, initializePrice = true) {
        const select = row.querySelector(".sim-variant-select");
        const qtyInput = row.querySelector(".sim-qty-input");
        const priceInput = row.querySelector(".sim-price-input");
        const btnRemove = row.querySelector(".btn-remove-sim-item");

        if (initializePrice) {
            syncRowPriceFromVariant(row);
        }

        if (select) {
            select.addEventListener("change", () => {
                syncRowPriceFromVariant(row);
                recalculateSimulator();
            });
        }

        if (qtyInput) {
            qtyInput.addEventListener("input", recalculateSimulator);
        }

        if (priceInput) {
            priceInput.addEventListener("input", recalculateSimulator);
        }

        if (btnRemove) {
            btnRemove.addEventListener("click", () => {
                const rows = itemsList.querySelectorAll(".sim-item-row");
                if (rows.length <= 1) {
                    return;
                }
                row.remove();
                recalculateSimulator();
            });
        }
    }

    // Inicializa código externo inicial e eventos da primeira linha
    cachedAutoCode = generateOrderCode(getSelectedChannel());
    if (inputExternalId && !inputExternalId.value) {
        inputExternalId.value = cachedAutoCode;
    }

    itemsList.querySelectorAll(".sim-item-row").forEach((row) => bindSimRowEvents(row, true));

    // Impede envio acidental do formulário quando há estoque insuficiente no preview
    formSimulate.addEventListener("submit", (e) => {
        const btnSubmit = document.getElementById("btn-submit-simulation");
        if (btnSubmit && btnSubmit.dataset.insufficient === "true") {
            e.preventDefault();
            alert("Não é possível registrar o pedido: há item(ns) com estoque físico insuficiente.");
        }
    });

    // Troca de canal atualiza destaque visual, prefixo do código e URL do webhook
    channelRadios.forEach((radio) => {
        radio.addEventListener("change", () => {
            const selected = getSelectedChannel();
            channelCards.forEach((card) => {
                card.classList.toggle("is-selected", card.dataset.channelCard === selected);
            });

            cachedAutoCode = generateOrderCode(selected);
            if (inputExternalId) {
                const currentVal = inputExternalId.value.trim();
                const matchesAutoPattern = /^(SHP|MLB|TTS|ALI|AMZ|SHN|PED)-\d{6,10}-\d{4}$/.test(currentVal);
                if (!currentVal || matchesAutoPattern) {
                    inputExternalId.value = cachedAutoCode;
                }
            }
            recalculateSimulator();
        });
    });

    [inputCustomerName, inputCustomerDoc, inputExternalId, selectSimStatus, inputNotes].forEach((el) => {
        if (!el) return;
        el.addEventListener("input", recalculateSimulator);
        el.addEventListener("change", recalculateSimulator);
    });

    // Adicionar múltiplos SKUs no mesmo pedido simulado
    if (btnAddItem && variantOptionsHtml) {
        btnAddItem.addEventListener("click", () => {
            const row = document.createElement("div");
            row.className = "sim-item-row";
            row.innerHTML = `
                <div class="sim-item-select-wrap">
                    <select name="variant_id[]" class="form-control sim-variant-select" required>
                        ${variantOptionsHtml}
                    </select>
                    <span class="sim-stock-feedback text-muted"></span>
                </div>
                <div class="sim-item-qty-wrap">
                    <input type="number" name="quantity[]" class="form-control sim-qty-input" value="1" min="1" required title="Quantidade vendida">
                </div>
                <div class="sim-item-price-wrap">
                    <input type="number" step="0.01" min="0" name="unit_price[]" class="form-control sim-price-input" placeholder="Preço un." required title="Preço unitário da venda">
                </div>
                <button type="button" class="btn-action btn-delete btn-remove-sim-item" title="Remover item" aria-label="Remover item">
                    <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
                        <line x1="18" y1="6" x2="6" y2="18"></line>
                        <line x1="6" y1="6" x2="18" y2="18"></line>
                    </svg>
                </button>
            `;
            itemsList.appendChild(row);

            // Seleciona o próximo SKU disponível se houver mais de um
            const select = row.querySelector(".sim-variant-select");
            const currentRowsCount = itemsList.querySelectorAll(".sim-item-row").length;
            if (select && select.options.length >= currentRowsCount) {
                select.selectedIndex = currentRowsCount - 1;
            }

            bindSimRowEvents(row, true);
            recalculateSimulator();
        });
    }

    // Gerador rápido de comprador e código para testes consecutivos
    let sampleIndex = 0;
    if (btnRandomCustomer) {
        btnRandomCustomer.addEventListener("click", () => {
            sampleIndex = (sampleIndex + 1) % SAMPLE_CUSTOMERS.length;
            const sample = SAMPLE_CUSTOMERS[sampleIndex];
            cachedAutoCode = generateOrderCode(getSelectedChannel());
            if (inputCustomerName) inputCustomerName.value = sample.name;
            if (inputCustomerDoc) inputCustomerDoc.value = sample.doc;
            if (inputNotes) inputNotes.value = sample.notes;
            if (inputExternalId) inputExternalId.value = cachedAutoCode;
            if (webhookFeedbackEl) webhookFeedbackEl.hidden = true;
            recalculateSimulator();
        });
    }

    // Copiar JSON do Webhook
    if (btnCopyWebhook && jsonPreviewEl) {
        btnCopyWebhook.addEventListener("click", async () => {
            try {
                await navigator.clipboard.writeText(jsonPreviewEl.textContent);
                const original = btnCopyWebhook.textContent;
                btnCopyWebhook.textContent = "Copiado!";
                setTimeout(() => {
                    btnCopyWebhook.textContent = original;
                }, 1600);
            } catch (_) {
                // Fallback silencioso caso clipboard não esteja disponível
            }
        });
    }

    // Disparar evento real via fetch() contra POST /orders/webhook/<channel>
    if (btnFireWebhook) {
        btnFireWebhook.addEventListener("click", async () => {
            const channel = getSelectedChannel();
            const payload = buildWebhookPayload();
            if (inputExternalId && !inputExternalId.value.trim()) {
                inputExternalId.value = payload.external_order_id;
            }

            const headers = { "Content-Type": "application/json" };
            if (webhookSecret) {
                headers["X-Webhook-Secret"] = webhookSecret;
            }

            btnFireWebhook.disabled = true;
            try {
                const resp = await fetch(`/orders/webhook/${channel}`, {
                    method: "POST",
                    headers: headers,
                    body: JSON.stringify(payload)
                });
                const rawText = await resp.text();
                let data = {};
                try {
                    data = rawText ? JSON.parse(rawText) : {};
                } catch (_) {
                    data = { message: "Resposta inesperada do servidor." };
                }

                if (webhookFeedbackEl) {
                    webhookFeedbackEl.hidden = false;
                    const statusTag = `HTTP ${resp.status}`;
                    webhookFeedbackEl.textContent = `[${statusTag}] ${data.message || "Resposta recebida."}`;

                    if (resp.status === 201) {
                        webhookFeedbackEl.className = "webhook-response-feedback is-success";
                        setTimeout(() => {
                            window.location.reload();
                        }, 900);
                    } else if (resp.status === 200 && data.idempotent) {
                        webhookFeedbackEl.className = "webhook-response-feedback is-info";
                    } else {
                        webhookFeedbackEl.className = "webhook-response-feedback is-error";
                    }
                }
            } catch (_) {
                if (webhookFeedbackEl) {
                    webhookFeedbackEl.hidden = false;
                    webhookFeedbackEl.className = "webhook-response-feedback is-error";
                    webhookFeedbackEl.textContent = "Falha de rede ao enviar requisição para o endpoint de webhook.";
                }
            } finally {
                btnFireWebhook.disabled = false;
            }
        });
    }

    recalculateSimulator();
});
