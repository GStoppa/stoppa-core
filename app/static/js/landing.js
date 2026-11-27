/**
 * STOPPA CORE — Motor Interativo da Landing Page
 * Web 3D Adaptativo (Three.js + Fallback Canvas 2D), Simulador ao Vivo,
 * Demo RBAC, Calculadora ROI, Perspective Tilt, Spotlight & Scroll Motion.
 */
document.addEventListener("DOMContentLoaded", () => {
    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    // 1. Ano dinâmico no rodapé
    const yearEl = document.getElementById("landing-current-year");
    if (yearEl) {
        yearEl.textContent = String(new Date().getFullYear());
    }

    // 2. Telemetria de Scroll, Navbar Floating Pill e Sticky Conversion Dock
    const progressBar = document.getElementById("scroll-progress-bar");
    const header = document.getElementById("landing-header");
    const stickyDock = document.getElementById("sticky-cta-dock");
    const ctaFinal = document.getElementById("cta-final");
    let scrollRatio = 0;

    function atualizarScrollUI() {
        const scrollTop = window.scrollY || document.documentElement.scrollTop;
        const docHeight = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
        scrollRatio = Math.min(1, Math.max(0, scrollTop / docHeight));

        if (progressBar) {
            progressBar.style.width = `${(scrollRatio * 100).toFixed(2)}%`;
        }

        if (header) {
            header.classList.toggle("is-scrolled", scrollTop > 56);
        }

        if (stickyDock) {
            let nearBottom = false;
            if (ctaFinal) {
                const rect = ctaFinal.getBoundingClientRect();
                nearBottom = rect.top < window.innerHeight * 0.85;
            }
            const showDock = scrollTop > 560 && !nearBottom;
            stickyDock.classList.toggle("is-visible", showDock);
            stickyDock.setAttribute("aria-hidden", showDock ? "false" : "true");
        }
    }

    window.addEventListener("scroll", atualizarScrollUI, { passive: true });
    atualizarScrollUI();

    // 3. Reveal on Scroll + Count-Up de Métricas
    const revealEls = document.querySelectorAll(".reveal-on-scroll");
    const countUpAnimated = new WeakSet();

    function animarContador(el) {
        if (countUpAnimated.has(el)) return;
        countUpAnimated.add(el);

        const target = parseInt(el.dataset.countup || "0", 10);
        if (!target || prefersReducedMotion) {
            el.textContent = target.toLocaleString("pt-BR");
            return;
        }

        const duration = 1100;
        const start = performance.now();

        function tick(now) {
            const elapsed = Math.min(1, (now - start) / duration);
            const eased = 1 - Math.pow(1 - elapsed, 3);
            const current = Math.round(target * eased);
            el.textContent = current.toLocaleString("pt-BR");
            if (elapsed < 1) {
                requestAnimationFrame(tick);
            }
        }
        requestAnimationFrame(tick);
    }

    if ("IntersectionObserver" in window && !prefersReducedMotion) {
        const observer = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        entry.target.classList.add("is-revealed");
                        entry.target.querySelectorAll("[data-countup]").forEach(animarContador);
                        observer.unobserve(entry.target);
                    }
                });
            },
            { threshold: 0.14, rootMargin: "0px 0px -40px 0px" }
        );
        revealEls.forEach((el) => observer.observe(el));
    } else {
        revealEls.forEach((el) => {
            el.classList.add("is-revealed");
            el.querySelectorAll("[data-countup]").forEach(animarContador);
        });
    }

    // 4. Cursor Spotlight, 3D Perspective Tilt e Botões Magnéticos
    if (!prefersReducedMotion) {
        document.querySelectorAll(".spotlight-card").forEach((card) => {
            card.addEventListener("mousemove", (e) => {
                const rect = card.getBoundingClientRect();
                card.style.setProperty("--spot-x", `${(e.clientX - rect.left).toFixed(1)}px`);
                card.style.setProperty("--spot-y", `${(e.clientY - rect.top).toFixed(1)}px`);
            });
        });

        document.querySelectorAll(".tilt-card").forEach((card) => {
            const maxTilt = parseFloat(card.dataset.tiltMax || "5");
            card.addEventListener("mousemove", (e) => {
                if (window.innerWidth < 1024) return;
                const rect = card.getBoundingClientRect();
                const nx = (e.clientX - rect.left) / rect.width - 0.5;
                const ny = (e.clientY - rect.top) / rect.height - 0.5;
                const rotY = (nx * maxTilt * 2).toFixed(2);
                const rotX = (-ny * maxTilt * 2).toFixed(2);
                card.style.transform = `perspective(1200px) rotateX(${rotX}deg) rotateY(${rotY}deg)`;
            });

            card.addEventListener("mouseleave", () => {
                card.style.transform = "";
            });
        });

        document.querySelectorAll(".magnetic-btn").forEach((btn) => {
            btn.addEventListener("mousemove", (e) => {
                if (window.innerWidth < 1024) return;
                const rect = btn.getBoundingClientRect();
                const dx = (e.clientX - rect.left - rect.width / 2) * 0.16;
                const dy = (e.clientY - rect.top - rect.height / 2) * 0.16;
                btn.style.transform = `translate(${dx.toFixed(1)}px, ${dy.toFixed(1)}px)`;
            });
            btn.addEventListener("mouseleave", () => {
                btn.style.transform = "";
            });
        });
    }

    // 5. Abas do Painel Interativo (#demo)
    const previewTabs = document.querySelectorAll("[data-preview-tab]");
    const previewPanes = document.querySelectorAll("[data-pane]");

    previewTabs.forEach((tab) => {
        tab.addEventListener("click", () => {
            const target = tab.dataset.previewTab;
            previewTabs.forEach((t) => {
                const active = t === tab;
                t.classList.toggle("is-active", active);
                t.setAttribute("aria-selected", active ? "true" : "false");
            });
            previewPanes.forEach((pane) => {
                const match = pane.dataset.pane === target;
                pane.classList.toggle("is-active", match);
                pane.hidden = !match;
            });
        });
    });

    // 6. Simulador de Venda ao Vivo + Pulso 3D
    const simPills = document.querySelectorAll(".sim-pill");
    const btnSimSale = document.getElementById("btn-landing-sim-sale");
    const stockValEl = document.getElementById("sim-stock-val");
    const revenueValEl = document.getElementById("sim-revenue-val");
    const ordersBadgeEl = document.getElementById("sim-orders-badge");
    const liveFeedEl = document.getElementById("sim-live-feed");
    const ordersListEl = document.getElementById("sim-orders-list");
    const auditListEl = document.getElementById("sim-audit-list");
    const whChannelEl = document.getElementById("sim-wh-channel");
    const whJsonEl = document.getElementById("sim-wh-json");
    const syncStatusEl = document.getElementById("live-sync-status-text");
    const mockupWindow = document.getElementById("live-mockup-window");
    const kpiStock = document.getElementById("kpi-card-stock");
    const kpiRev = document.getElementById("kpi-card-revenue");

    const SAMPLE_SKUS = [
        { sku: "JAQ-CORTA-P", label: "Jaqueta Corta-Vento Preta (P)", price: 189.9, buyer: "Beatriz Gomes" },
        { sku: "TEN-RUN-41", label: "Tênis Performance Carbon (41)", price: 329.0, buyer: "Lucas Nogueira" },
        { sku: "CAM-TECH-M", label: "Camiseta Dry Aero Cinza (M)", price: 119.9, buyer: "Mariana Costa" },
        { sku: "MOCH-URB-UN", label: "Mochila Impermeável Urban", price: 249.5, buyer: "Rafael Duarte" }
    ];

    let simStock = 1420;
    let simRevenue = 148920.0;
    let simOrderCount = 14;
    let simStepIndex = 0;
    let trigger3DBurst = null;

    function formatBRL(val) {
        return val.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
    }

    simPills.forEach((pill) => {
        pill.addEventListener("click", () => {
            simPills.forEach((p) => p.classList.remove("is-active"));
            pill.classList.add("is-active");
            if (whChannelEl) {
                whChannelEl.textContent = pill.dataset.simChannel || "shein";
            }
        });
    });

    function pulsarNoOrbital(channelKey) {
        const node = document.querySelector(`.orbital-node[data-node-channel="${channelKey}"]`);
        if (!node) return;
        node.classList.add("is-pulsing");
        setTimeout(() => node.classList.remove("is-pulsing"), 850);
    }

    if (btnSimSale) {
        btnSimSale.addEventListener("click", () => {
            const activePill = document.querySelector(".sim-pill.is-active") || simPills[0];
            const channel = activePill ? activePill.dataset.simChannel : "shein";
            const channelLabel = activePill ? activePill.dataset.simLabel : "Shein";
            const prefix = activePill ? activePill.dataset.simPrefix : "SHN";
            const item = SAMPLE_SKUS[simStepIndex % SAMPLE_SKUS.length];
            simStepIndex += 1;

            if (simStock <= 1) simStock = 1420;
            const prevStock = simStock;
            simStock -= 1;
            simRevenue += item.price;
            simOrderCount += 1;

            const randId = Math.floor(1000 + Math.random() * 8999);
            const orderCode = `${prefix}-261126-${randId}`;

            if (stockValEl) stockValEl.textContent = simStock.toLocaleString("pt-BR");
            if (revenueValEl) revenueValEl.textContent = formatBRL(simRevenue);
            if (ordersBadgeEl) ordersBadgeEl.textContent = String(simOrderCount);

            if (syncStatusEl) {
                syncStatusEl.textContent = `Baixa ${channelLabel} propagada (11ms)`;
                setTimeout(() => {
                    syncStatusEl.textContent = "Hub Sincronizado";
                }, 2000);
            }

            if (mockupWindow) {
                mockupWindow.classList.add("is-flashing");
                setTimeout(() => mockupWindow.classList.remove("is-flashing"), 520);
            }

            [kpiStock, kpiRev].forEach((el) => {
                if (!el) return;
                el.classList.add("kpi-pulse");
                setTimeout(() => el.classList.remove("kpi-pulse"), 520);
            });

            if (liveFeedEl) {
                const row = document.createElement("div");
                row.className = "live-feed-row";
                row.innerHTML = `
                    <span class="feed-badge"></span>
                    <span class="feed-code"></span>
                    <span class="feed-sku"></span>
                    <strong class="feed-delta"></strong>
                    <span class="feed-time">agora</span>
                `;
                row.querySelector(".feed-badge").textContent = channelLabel;
                row.querySelector(".feed-code").textContent = `#${orderCode}`;
                row.querySelector(".feed-sku").textContent = `SKU: ${item.sku} · ${item.label}`;
                row.querySelector(".feed-delta").textContent = `-1 un → ${simStock.toLocaleString("pt-BR")} un`;
                liveFeedEl.prepend(row);
                while (liveFeedEl.children.length > 4) {
                    liveFeedEl.lastElementChild.remove();
                }
            }

            if (ordersListEl) {
                const ord = document.createElement("div");
                ord.className = "mini-order-item";
                ord.innerHTML = `
                    <div>
                        <strong></strong>
                        <small></small>
                    </div>
                    <span class="mini-status-pill pill-paid">Pago · Baixado</span>
                `;
                ord.querySelector("strong").textContent = `#${orderCode}`;
                ord.querySelector("small").textContent = `${channelLabel} · ${item.buyer} · 1 un`;
                ordersListEl.prepend(ord);
                while (ordersListEl.children.length > 4) {
                    ordersListEl.lastElementChild.remove();
                }
            }

            if (auditListEl) {
                const aud = document.createElement("div");
                aud.className = "mini-audit-row";
                aud.innerHTML = `
                    <code></code>
                    <span class="mini-audit-type type-out">Saída (-1)</span>
                    <span class="audit-transition"></span>
                    <span class="mini-audit-actor">Webhook / Automação</span>
                `;
                aud.querySelector("code").textContent = item.sku;
                aud.querySelector(".audit-transition").innerHTML = `${prevStock.toLocaleString("pt-BR")} un → <strong>${simStock.toLocaleString("pt-BR")} un</strong>`;
                auditListEl.prepend(aud);
                while (auditListEl.children.length > 4) {
                    auditListEl.lastElementChild.remove();
                }
            }

            if (whChannelEl) whChannelEl.textContent = channel;
            if (whJsonEl) {
                whJsonEl.textContent = JSON.stringify(
                    {
                        store_id: 1,
                        external_order_id: orderCode,
                        status: "pago",
                        items: [{ sku: item.sku, quantity: 1, unit_price: item.price }]
                    },
                    null,
                    2
                );
            }

            pulsarNoOrbital(channel);
            if (typeof trigger3DBurst === "function") {
                trigger3DBurst();
            }
        });
    }

    // 7. Demonstração Interativa de RBAC por Cargo (#operacao)
    const rbacButtons = document.querySelectorAll("[data-rbac-role]");
    const rbacItems = document.querySelectorAll("#rbac-matrix-preview [data-perm]");

    const RBAC_RULES = {
        owner: { stock: true, finance: true, orders: true, secrets: true },
        manager: { stock: true, finance: true, orders: true, secrets: false },
        operator: { stock: true, finance: false, orders: false, secrets: false }
    };

    rbacButtons.forEach((btn) => {
        btn.addEventListener("click", () => {
            const role = btn.dataset.rbacRole || "owner";
            const rules = RBAC_RULES[role] || RBAC_RULES.owner;

            rbacButtons.forEach((b) => b.classList.toggle("is-active", b === btn));

            rbacItems.forEach((item) => {
                const permKey = item.dataset.perm;
                const allowed = Boolean(rules[permKey]);
                item.classList.toggle("is-allowed", allowed);
                item.classList.toggle("is-blocked", !allowed);
                const statusEl = item.querySelector(".rbac-perm-status");
                if (statusEl) {
                    statusEl.textContent = allowed ? "LIBERADO" : "BLOQUEADO · RBAC";
                }
            });
        });
    });

    // 8. Calculadora Interativa de ROI (#roi)
    const sliderOrders = document.getElementById("roi-orders");
    const sliderTicket = document.getElementById("roi-ticket");
    const sliderChannels = document.getElementById("roi-channels");

    const valOrders = document.getElementById("roi-orders-val");
    const valTicket = document.getElementById("roi-ticket-val");
    const valChannels = document.getElementById("roi-channels-val");

    const outMoney = document.getElementById("roi-saved-money");
    const outYearly = document.getElementById("roi-yearly-money");
    const outHours = document.getElementById("roi-saved-hours");
    const outCancels = document.getElementById("roi-saved-cancels");

    function atualizarGradienteRange(slider) {
        if (!slider) return;
        const min = parseFloat(slider.min || "0");
        const max = parseFloat(slider.max || "100");
        const val = parseFloat(slider.value || "0");
        const pct = ((val - min) / Math.max(1, max - min)) * 100;
        const isLight = document.documentElement.getAttribute("data-theme") === "light";
        const restColor = isLight ? "#E2E8F0" : "#162033";
        slider.style.background = `linear-gradient(90deg, #F97316 0%, #FB923C ${pct}%, ${restColor} ${pct}%)`;
    }

    function recalcularROI() {
        if (!sliderOrders || !sliderTicket || !sliderChannels) return;
        const orders = parseInt(sliderOrders.value, 10) || 600;
        const ticket = parseFloat(sliderTicket.value) || 145;
        const channels = parseInt(sliderChannels.value, 10) || 4;

        if (valOrders) valOrders.textContent = `${orders.toLocaleString("pt-BR")} pedidos/mês`;
        if (valTicket) valTicket.textContent = formatBRL(ticket);
        if (valChannels) valChannels.textContent = `${channels} canais ativos`;

        // Taxa média de furo/divergência cresce conforme o número de canais gerenciados manualmente
        const taxaRisco = 0.018 + (channels - 2) * 0.0095;
        const vendasProtegidas = Math.max(2, Math.round(orders * taxaRisco));
        const valorMensal = vendasProtegidas * ticket;
        const valorAnual = valorMensal * 12;
        const horasPoupadas = Math.max(6, Math.round((orders * 0.032) + channels * 4.8));

        if (outMoney) outMoney.textContent = formatBRL(valorMensal);
        if (outYearly) outYearly.textContent = `Equivalente a ${formatBRL(valorAnual)} protegidos por ano`;
        if (outHours) outHours.textContent = `${horasPoupadas}h / mês`;
        if (outCancels) outCancels.textContent = `~${vendasProtegidas} vendas`;

        [sliderOrders, sliderTicket, sliderChannels].forEach(atualizarGradienteRange);
    }

    [sliderOrders, sliderTicket, sliderChannels].forEach((sl) => {
        if (sl) sl.addEventListener("input", recalcularROI);
    });
    recalcularROI();

    // 9. Acordeão exclusivo opcional no FAQ (mantém leitura limpa)
    const faqItems = document.querySelectorAll(".faq-item");
    faqItems.forEach((item) => {
        item.addEventListener("toggle", () => {
            if (item.open) {
                faqItems.forEach((other) => {
                    if (other !== item && other.open) {
                        other.open = false;
                    }
                });
            }
        });
    });

    // 10. Cena Web 3D Interativa & Adaptativa ao Tema (Three.js + Fallback 2D)
    const canvas3d = document.getElementById("hero-3d-canvas");
    if (!canvas3d) return;

    function getThemeColors() {
        const isLight = document.documentElement.getAttribute("data-theme") === "light";
        return {
            isLight,
            primary: 0xf97316,
            accent: isLight ? 0xea580c : 0xfb923c,
            wire: isLight ? 0x334155 : 0x94a3b8,
            ringOpacity: isLight ? 0.22 : 0.3,
            wireOpacity: isLight ? 0.2 : 0.26
        };
    }

    function iniciarWebGLThree() {
        if (!window.THREE) return false;
        let renderer;
        try {
            renderer = new window.THREE.WebGLRenderer({
                canvas: canvas3d,
                alpha: true,
                antialias: true,
                powerPreference: "high-performance"
            });
        } catch (_) {
            return false;
        }

        const THREE = window.THREE;
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

        const scene = new THREE.Scene();
        const camera = new THREE.PerspectiveCamera(44, 1, 0.1, 100);
        camera.position.set(0, 0.2, 8.2);

        const rootGroup = new THREE.Group();
        scene.add(rootGroup);

        // Posiciona o núcleo 3D levemente à direita no desktop para compor com a coluna editorial
        function atualizarPosicaoGrupo() {
            const w = canvas3d.clientWidth || window.innerWidth;
            const h = canvas3d.clientHeight || 620;
            renderer.setSize(w, h, false);
            camera.aspect = w / Math.max(1, h);
            camera.updateProjectionMatrix();
            rootGroup.position.x = w > 1120 ? 2.15 : 0;
            rootGroup.position.y = w > 1120 ? 0.05 : -0.35;
        }

        const palette = getThemeColors();

        // Núcleo externo wireframe icosaédrico
        const coreGeo = new THREE.IcosahedronGeometry(1.38, 1);
        const coreMat = new THREE.MeshBasicMaterial({
            color: palette.primary,
            wireframe: true,
            transparent: true,
            opacity: 0.52
        });
        const coreMesh = new THREE.Mesh(coreGeo, coreMat);
        rootGroup.add(coreMesh);

        // Núcleo interno octaedro sólido energético
        const innerGeo = new THREE.OctahedronGeometry(0.68, 0);
        const innerMat = new THREE.MeshBasicMaterial({
            color: palette.accent,
            wireframe: false,
            transparent: true,
            opacity: 0.22
        });
        const innerMesh = new THREE.Mesh(innerGeo, innerMat);
        rootGroup.add(innerMesh);

        // Dois anéis orbitais de telemetria
        const ringGeo1 = new THREE.TorusGeometry(2.35, 0.012, 12, 96);
        const ringMat = new THREE.MeshBasicMaterial({
            color: palette.wire,
            transparent: true,
            opacity: palette.ringOpacity
        });
        const ring1 = new THREE.Mesh(ringGeo1, ringMat);
        ring1.rotation.x = Math.PI * 0.36;
        ring1.rotation.y = Math.PI * 0.12;
        rootGroup.add(ring1);

        const ringGeo2 = new THREE.TorusGeometry(2.85, 0.01, 12, 96);
        const ring2 = new THREE.Mesh(ringGeo2, ringMat);
        ring2.rotation.x = -Math.PI * 0.28;
        ring2.rotation.z = Math.PI * 0.18;
        rootGroup.add(ring2);

        // 6 Nós Orbitais representando os 6 Marketplaces + Raios de Conexão
        const satelliteGroup = new THREE.Group();
        rootGroup.add(satelliteGroup);

        const satNodeGeo = new THREE.OctahedronGeometry(0.14, 0);
        const satNodeMat = new THREE.MeshBasicMaterial({ color: palette.primary });
        const lineMat = new THREE.LineBasicMaterial({
            color: palette.primary,
            transparent: true,
            opacity: palette.wireOpacity
        });

        const satellites = [];
        for (let i = 0; i < 6; i++) {
            const angle = (i / 6) * Math.PI * 2;
            const radius = 2.45;
            const yOffset = (i % 2 === 0 ? 1 : -1) * 0.42;
            const pos = new THREE.Vector3(
                Math.cos(angle) * radius,
                yOffset,
                Math.sin(angle) * radius
            );

            const sat = new THREE.Mesh(satNodeGeo, satNodeMat);
            sat.position.copy(pos);
            satelliteGroup.add(sat);

            const lineGeo = new THREE.BufferGeometry().setFromPoints([
                new THREE.Vector3(0, 0, 0),
                pos
            ]);
            const beam = new THREE.Line(lineGeo, lineMat);
            satelliteGroup.add(beam);

            // Partícula de pulso óptico viajando do núcleo ao nó
            const pulseGeo = new THREE.SphereGeometry(0.055, 8, 8);
            const pulseMat = new THREE.MeshBasicMaterial({ color: 0xfdba74 });
            const pulse = new THREE.Mesh(pulseGeo, pulseMat);
            satelliteGroup.add(pulse);

            satellites.push({ pos, pulse, phase: i / 6 });
        }

        atualizarPosicaoGrupo();
        window.addEventListener("resize", atualizarPosicaoGrupo);

        // Reage em tempo real à troca Dark <-> Light
        const themeObserver = new MutationObserver(() => {
            const next = getThemeColors();
            coreMat.color.setHex(next.primary);
            innerMat.color.setHex(next.accent);
            ringMat.color.setHex(next.wire);
            ringMat.opacity = next.ringOpacity;
            lineMat.opacity = next.wireOpacity;
            recalcularROI();
        });
        themeObserver.observe(document.documentElement, {
            attributes: true,
            attributeFilter: ["data-theme"]
        });

        let targetMouseX = 0;
        let targetMouseY = 0;
        let burstEnergy = 0;

        window.addEventListener(
            "mousemove",
            (e) => {
                targetMouseX = (e.clientX / Math.max(1, window.innerWidth) - 0.5) * 0.65;
                targetMouseY = (e.clientY / Math.max(1, window.innerHeight) - 0.5) * 0.45;
            },
            { passive: true }
        );

        trigger3DBurst = () => {
            burstEnergy = 1.0;
        };

        let isHeroVisible = true;
        if ("IntersectionObserver" in window) {
            const heroObs = new IntersectionObserver((entries) => {
                isHeroVisible = entries[0] ? entries[0].isIntersecting : true;
            });
            heroObs.observe(canvas3d);
        }

        // Se prefers-reduced-motion estiver ativo, renderiza um frame estático elegante
        if (prefersReducedMotion) {
            renderer.render(scene, camera);
            return true;
        }

        let clockStart = performance.now();
        function animate(now) {
            requestAnimationFrame(animate);
            if (!isHeroVisible) return;

            const t = (now - clockStart) * 0.001;
            burstEnergy *= 0.93;

            const speedBoost = 1 + burstEnergy * 3.2;
            coreMesh.rotation.y += 0.0045 * speedBoost;
            coreMesh.rotation.x += 0.0022 * speedBoost;

            innerMesh.rotation.y -= 0.008 * speedBoost;
            const scalePulse = 1 + Math.sin(t * 2.6) * 0.05 + burstEnergy * 0.24;
            innerMesh.scale.setScalar(scalePulse);

            satelliteGroup.rotation.y = t * 0.24 + scrollRatio * 1.8;
            ring1.rotation.z = t * 0.15;
            ring2.rotation.y = -t * 0.12;

            rootGroup.rotation.y += (targetMouseX - rootGroup.rotation.y) * 0.05;
            rootGroup.rotation.x += (targetMouseY - rootGroup.rotation.x) * 0.05;

            satellites.forEach((s) => {
                const progress = (t * (0.55 + burstEnergy * 0.9) + s.phase) % 1;
                s.pulse.position.copy(s.pos).multiplyScalar(progress);
            });

            renderer.render(scene, camera);
        }
        requestAnimationFrame(animate);
        return true;
    }

    // Fallback leve em Canvas 2D caso Three.js CDN não carregue (ex.: ambiente offline)
    function iniciarFallbackCanvas2D() {
        const ctx = canvas3d.getContext("2d");
        if (!ctx) return;

        function resize() {
            canvas3d.width = canvas3d.clientWidth || window.innerWidth;
            canvas3d.height = canvas3d.clientHeight || 580;
        }
        resize();
        window.addEventListener("resize", resize);

        let burst = 0;
        trigger3DBurst = () => {
            burst = 1;
        };

        function draw(now) {
            const t = now * 0.001;
            burst *= 0.94;
            ctx.clearRect(0, 0, canvas3d.width, canvas3d.height);

            const cx = canvas3d.width > 1120 ? canvas3d.width * 0.72 : canvas3d.width * 0.5;
            const cy = canvas3d.height * 0.5;
            const baseR = Math.min(canvas3d.width, canvas3d.height) * 0.26;

            ctx.strokeStyle = "rgba(249, 115, 22, 0.22)";
            ctx.lineWidth = 1.2;
            ctx.beginPath();
            ctx.arc(cx, cy, baseR * (1 + burst * 0.12), 0, Math.PI * 2);
            ctx.stroke();

            for (let i = 0; i < 6; i++) {
                const a = t * 0.35 + (i / 6) * Math.PI * 2;
                const nx = cx + Math.cos(a) * baseR;
                const ny = cy + Math.sin(a) * baseR * 0.62;

                ctx.strokeStyle = "rgba(249, 115, 22, 0.18)";
                ctx.beginPath();
                ctx.moveTo(cx, cy);
                ctx.lineTo(nx, ny);
                ctx.stroke();

                ctx.fillStyle = "#F97316";
                ctx.beginPath();
                ctx.arc(nx, ny, 4, 0, Math.PI * 2);
                ctx.fill();
            }

            if (!prefersReducedMotion) {
                requestAnimationFrame(draw);
            }
        }
        requestAnimationFrame(draw);
    }

    if (!iniciarWebGLThree()) {
        iniciarFallbackCanvas2D();
    }
});
