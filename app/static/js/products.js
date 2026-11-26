document.addEventListener("DOMContentLoaded", () => {
    const ICON_PLACEHOLDER_SVG = `
        <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <rect width="18" height="18" x="3" y="3" rx="2" ry="2"></rect>
            <circle cx="9" cy="9" r="2"></circle>
            <path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"></path>
        </svg>
    `;

    const ICON_REMOVE_SVG = `
        <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
            <line x1="18" y1="6" x2="6" y2="18"></line>
            <line x1="6" y1="6" x2="18" y2="18"></line>
        </svg>
    `;

    // 1. Acordeão da Tabela de Catálogo (Expansão de Linhas de Variação)
    document.querySelectorAll(".accordion-row").forEach((row) => {
        row.addEventListener("click", (e) => {
            if (
                e.target.closest("button") ||
                e.target.closest("a") ||
                e.target.closest("form") ||
                e.target.closest("input") ||
                e.target.closest("select")
            ) {
                return;
            }
            const prodId = row.dataset.id;
            if (!prodId) return;
            const subRow = document.getElementById(`variants-${prodId}`);
            const chevron = document.getElementById(`chevron-${prodId}`);

            if (subRow) subRow.classList.toggle("is-open");
            if (chevron) chevron.classList.toggle("is-expanded");
        });
    });

    // 2. Comutador de Produto Simples vs Com Variações
    const radioVariants = document.querySelectorAll('input[name="has_variants"]');
    const blocoSimples = document.getElementById("bloco-simples");
    const blocoVariacoes = document.getElementById("bloco-variacoes");

    function atualizarEstadoBlocos(comGrade) {
        if (!blocoSimples || !blocoVariacoes) return;

        blocoSimples.style.display = comGrade ? "none" : "block";
        blocoVariacoes.style.display = comGrade ? "block" : "none";
        blocoSimples.querySelectorAll("input, select, textarea").forEach((inp) => (inp.disabled = comGrade));
        blocoVariacoes.querySelectorAll("input, select, textarea").forEach((inp) => (inp.disabled = !comGrade));
    }

    if (radioVariants.length > 0) {
        const radioAtivo = document.querySelector('input[name="has_variants"]:checked');
        atualizarEstadoBlocos(Boolean(radioAtivo && radioAtivo.value === "1"));

        radioVariants.forEach((radio) => {
            radio.addEventListener("change", (e) => {
                atualizarEstadoBlocos(e.target.value === "1");
            });
        });
    }

    // 3. Fábrica compartilhada de linha de variação (Novo Produto & Edição)
    function criarLinhaVariacao({ rowId, fieldPrefix, previewId, placeholderName, enforceMinOne }) {
        const tr = document.createElement("tr");
        tr.innerHTML = `
            <td>
                <input type="hidden" name="${fieldPrefix}variant_row_id[]" value="${rowId}">
                <input type="text" name="${fieldPrefix}variant_name[]" class="form-control input-col-name" placeholder="${placeholderName}" required>
            </td>
            <td><input type="text" name="${fieldPrefix}variant_sku[]" class="form-control input-col-sku" placeholder="SKU" required></td>
            <td><input type="text" name="${fieldPrefix}variant_barcode[]" class="form-control input-col-ean" placeholder="EAN"></td>
            <td><input type="text" name="${fieldPrefix}variant_cost[]" class="form-control input-col-cost" placeholder="0,00"></td>
            <td><input type="text" name="${fieldPrefix}variant_price[]" class="form-control input-col-sale" placeholder="49,90" required></td>
            <td><input type="number" name="${fieldPrefix}variant_stock[]" class="form-control input-col-qty" value="0" min="0"></td>
            <td><input type="number" name="${fieldPrefix}variant_min_stock[]" class="form-control input-col-min" value="5" min="1"></td>
            <td>
                <div class="file-preview-cell">
                    <div class="preview-thumb-box" id="${previewId}">
                        <span class="preview-placeholder-icon">${ICON_PLACEHOLDER_SVG}</span>
                    </div>
                    <input type="file" name="${fieldPrefix}variant_image_${rowId}" accept=".png, .jpg, .jpeg, .webp" class="input-col-file file-preview-input" data-preview-target="${previewId}">
                </div>
            </td>
            <td class="text-center">
                <button type="button" class="btn-action btn-delete btn-remove-row" data-enforce-min="${enforceMinOne ? "1" : "0"}" title="Remover Linha" aria-label="Remover Linha">${ICON_REMOVE_SVG}</button>
            </td>
        `;
        conectarEventosDeLinha(tr);
        if (window.aplicarMascaras) window.aplicarMascaras(tr);
        return tr;
    }

    function conectarEventosDeLinha(contexto) {
        contexto.querySelectorAll(".btn-remove-row").forEach((btn) => {
            if (btn.dataset.removeConfigured) return;
            btn.dataset.removeConfigured = "true";

            btn.addEventListener("click", () => {
                const tbody = btn.closest("tbody");
                const enforceMin = btn.dataset.enforceMin !== "0" && tbody && tbody.id === "corpo-variacoes";
                if (enforceMin && tbody.querySelectorAll("tr").length <= 1) {
                    alert("A grade deve conter pelo menos uma linha de variação.");
                    return;
                }
                const tr = btn.closest("tr");
                if (tr) tr.remove();
            });
        });

        contexto.querySelectorAll(".file-preview-input").forEach((input) => {
            if (input.dataset.previewConfigured) return;
            input.dataset.previewConfigured = "true";

            input.addEventListener("change", (e) => {
                const targetId = input.dataset.previewTarget;
                const container = document.getElementById(targetId);
                if (!container || !e.target.files || !e.target.files[0]) return;

                const reader = new FileReader();
                reader.onload = (re) => {
                    container.innerHTML = `<img src="${re.target.result}" alt="Preview">`;
                };
                reader.readAsDataURL(e.target.files[0]);
            });
        });
    }

    function proximoIndiceLinha(container, inputName, prefix, fallbackMin = 0) {
        if (!container) return fallbackMin;
        let maxIdx = fallbackMin - 1;
        container.querySelectorAll(`input[name="${inputName}"]`).forEach((inp) => {
            const val = (inp.value || "").trim();
            if (val.startsWith(prefix)) {
                const num = parseInt(val.slice(prefix.length), 10);
                if (!Number.isNaN(num) && num > maxIdx) {
                    maxIdx = num;
                }
            }
        });
        return maxIdx + 1;
    }

    const btnAddVariant = document.getElementById("btn-add-variant");
    const corpoVariacoes = document.getElementById("corpo-variacoes");
    let variantCount = proximoIndiceLinha(
        corpoVariacoes,
        "variant_row_id[]",
        "row_",
        corpoVariacoes ? corpoVariacoes.querySelectorAll("tr").length : 1
    );

    if (btnAddVariant && corpoVariacoes) {
        btnAddVariant.addEventListener("click", () => {
            const rowId = `row_${variantCount++}`;
            corpoVariacoes.appendChild(
                criarLinhaVariacao({
                    rowId,
                    fieldPrefix: "",
                    previewId: `preview_${rowId}`,
                    placeholderName: "Ex: Azul M",
                    enforceMinOne: true
                })
            );
        });
    }

    const btnAddEditVariant = document.getElementById("btn-add-edit-variant");
    const corpoVariacoesEdicao = document.getElementById("corpo-variacoes-edicao");
    let newEditCount = proximoIndiceLinha(
        corpoVariacoesEdicao,
        "new_variant_row_id[]",
        "new_",
        0
    );

    if (btnAddEditVariant && corpoVariacoesEdicao) {
        btnAddEditVariant.addEventListener("click", () => {
            const rowId = `new_${newEditCount++}`;
            corpoVariacoesEdicao.appendChild(
                criarLinhaVariacao({
                    rowId,
                    fieldPrefix: "new_",
                    previewId: `preview_new_${rowId}`,
                    placeholderName: "Ex: Vermelho G",
                    enforceMinOne: false
                })
            );
        });
    }

    conectarEventosDeLinha(document);

    // 4. Exclusão de Variação Individual com confirmação na tela de edição
    const formDeleteVariant = document.getElementById("form-delete-single-variant");
    document.querySelectorAll(".btn-delete-single-variant").forEach((btn) => {
        btn.addEventListener("click", () => {
            const varId = btn.dataset.id;
            const varName = btn.dataset.name || "esta variação";
            const varSku = btn.dataset.sku || "";

            if (confirm(`Tem certeza de que deseja excluir a variação "${varName}" (SKU: ${varSku})?`)) {
                if (formDeleteVariant) {
                    formDeleteVariant.action = `/products/variant/${varId}/excluir`;
                    formDeleteVariant.submit();
                }
            }
        });
    });

    // 5. Confirmação de Exclusão de Produto Inteiro
    document.querySelectorAll(".form-delete-product").forEach((form) => {
        form.addEventListener("submit", (e) => {
            const name = form.dataset.name || "este produto";
            if (!confirm(`Tem certeza de que deseja excluir o produto "${name}" e todas as suas variações?`)) {
                e.preventDefault();
            }
        });
    });

    // 6. Permite clicar na caixa da miniatura para abrir a seleção de foto
    document.addEventListener("click", (e) => {
        const thumbBox = e.target.closest(".preview-thumb-box");
        if (thumbBox) {
            const container = thumbBox.closest(".file-preview-cell") || thumbBox.closest("td");
            const fileInput = container ? container.querySelector('input[type="file"]') : null;
            if (fileInput) fileInput.click();
        }
    });
});
