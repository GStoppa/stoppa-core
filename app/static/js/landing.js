/**
 * STOPPA CORE — Física Amortecida de Hover, Micro-Interações & Coreografia de Scroll (100% PT-BR)
 * - Zero conflito entre GSAP ScrollTrigger e transições CSS de :hover (clearProps após entrada)
 * - Barras de progresso aceleradas por GPU (scaleX via requestAnimationFrame) com histerese no header
 * - Tilt 3D e botões magnéticos interpolados com gsap.quickTo (entrada sedosa e saída sem estalo)
 * - Acordeão FAQ animado em altura/opacidade e transições suaves de abas e permissões
 */
document.addEventListener("DOMContentLoaded", () => {
    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const hasFinePointer = window.matchMedia("(hover: hover) and (pointer: fine)").matches;

    // 1. Ano atual no rodapé
    const yearEl = document.getElementById("landing-year");
    if (yearEl) {
        yearEl.textContent = String(new Date().getFullYear());
    }

    // 2. Lenis Smooth Scroll calibrado com GSAP ScrollTrigger
    let lenis = null;
    if (!prefersReducedMotion && typeof window.Lenis === "function") {
        try {
            lenis = new window.Lenis({
                lerp: 0.095,
                smoothWheel: true,
                wheelMultiplier: 0.95
            });
            window.stoppaLenis = lenis;

            if (window.gsap && window.ScrollTrigger) {
                window.gsap.registerPlugin(window.ScrollTrigger);
                lenis.on("scroll", window.ScrollTrigger.update);
                window.gsap.ticker.add((time) => {
                    lenis.raf(time * 1000);
                });
                window.gsap.ticker.lagSmoothing(0);
            } else {
                const loop = (t) => {
                    lenis.raf(t);
                    requestAnimationFrame(loop);
                };
                requestAnimationFrame(loop);
            }
        } catch (_) {
            lenis = null;
        }
    }

    function scrollToTarget(target) {
        if (lenis) {
            lenis.scrollTo(target, { offset: -76, duration: 0.95 });
            return;
        }
        if (typeof target === "number") {
            window.scrollTo({ top: target, behavior: prefersReducedMotion ? "auto" : "smooth" });
        } else if (target && typeof target.scrollIntoView === "function") {
            target.scrollIntoView({ behavior: prefersReducedMotion ? "auto" : "smooth" });
        }
    }

    // 3. Menu Mobile em Tela Cheia
    const menuOpenBtn = document.getElementById("mobile-menu-open");
    const menuCloseBtn = document.getElementById("mobile-menu-close");
    const menuDrawer = document.getElementById("mobile-menu-drawer");

    function setMobileMenu(open) {
        if (!menuDrawer) return;
        menuDrawer.classList.toggle("is-open", open);
        menuDrawer.setAttribute("aria-hidden", open ? "false" : "true");
        if (menuOpenBtn) {
            menuOpenBtn.setAttribute("aria-expanded", open ? "true" : "false");
        }
        document.body.style.overflow = open ? "hidden" : "";
        if (lenis) {
            if (open) lenis.stop();
            else lenis.start();
        }
    }

    if (menuOpenBtn) {
        menuOpenBtn.addEventListener("click", () => {
            const isOpen = menuDrawer && menuDrawer.classList.contains("is-open");
            setMobileMenu(!isOpen);
        });
    }

    if (menuCloseBtn) {
        menuCloseBtn.addEventListener("click", () => setMobileMenu(false));
    }

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && menuDrawer && menuDrawer.classList.contains("is-open")) {
            setMobileMenu(false);
        }
    });

    window.addEventListener("resize", () => {
        if (window.innerWidth > 1120 && menuDrawer && menuDrawer.classList.contains("is-open")) {
            setMobileMenu(false);
        }
    });

    document.querySelectorAll('a[href^="#"]').forEach((link) => {
        link.addEventListener("click", (e) => {
            const href = link.getAttribute("href");
            if (!href || href === "#") return;
            const target = document.querySelector(href);
            if (!target) return;
            e.preventDefault();
            if (menuDrawer && menuDrawer.classList.contains("is-open")) {
                setMobileMenu(false);
            }
            scrollToTarget(href === "#topo" ? 0 : target);
        });
    });

    // 4. Barra de Leitura GPU (scaleX) & Scroll-Spy com Histerese (Zero Flicker)
    const progressBar = document.getElementById("scroll-progress-bar");
    const header = document.getElementById("landing-header");
    const spyLinks = document.querySelectorAll("[data-spy-link]");
    const spyItems = Array.from(spyLinks)
        .map((link) => {
            const id = link.dataset.spyLink;
            const sec = document.getElementById(id);
            return sec ? { id, link, sec } : null;
        })
        .filter(Boolean);

    let isHeaderScrolled = false;
    let scrollTicking = false;

    function flushScrollChrome() {
        scrollTicking = false;
        const y = window.scrollY || document.documentElement.scrollTop;
        const maxScroll = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
        const ratio = Math.min(1, Math.max(0, y / maxScroll));

        if (progressBar) {
            progressBar.style.transform = `scaleX(${ratio.toFixed(4)})`;
        }

        // Histerese para evitar oscilação quando o usuário para perto do topo
        if (header) {
            if (!isHeaderScrolled && y > 38) {
                isHeaderScrolled = true;
                header.classList.add("is-scrolled");
            } else if (isHeaderScrolled && y < 18) {
                isHeaderScrolled = false;
                header.classList.remove("is-scrolled");
            }
        }

        if (spyItems.length) {
            let currentId = "";
            const marker = y + window.innerHeight * 0.36;
            for (const item of spyItems) {
                if (marker >= item.sec.offsetTop) {
                    currentId = item.id;
                }
            }
            spyItems.forEach((item) => {
                item.link.classList.toggle("is-active", item.id === currentId);
            });
        }
    }

    window.addEventListener(
        "scroll",
        () => {
            if (!scrollTicking) {
                scrollTicking = true;
                requestAnimationFrame(flushScrollChrome);
            }
        },
        { passive: true }
    );
    flushScrollChrome();

    // 5. Conexão Interativa dos 6 Canais no Palco 3D do Hero
    const stageChips = document.querySelectorAll("[data-stage-channel]");
    stageChips.forEach((chip) => {
        const idx = parseInt(chip.dataset.channelIdx || "0", 10);
        const activateChip = () => {
            stageChips.forEach((c) => c.classList.toggle("is-focused", c === chip));
            if (typeof window.stoppa3DFocusChannel === "function") {
                window.stoppa3DFocusChannel(idx);
            }
        };
        chip.addEventListener("pointerenter", activateChip);
        chip.addEventListener("click", activateChip);
        chip.addEventListener("pointerleave", () => {
            chip.classList.remove("is-focused");
            if (typeof window.stoppa3DFocusChannel === "function") {
                window.stoppa3DFocusChannel(-1);
            }
        });
    });

    // 6. Controle das 3 Etapas + Palco 3D Modular (#como-funciona)
    const stepCards = document.querySelectorAll(".sc-step-card[data-step-progress]");
    const stepsPhaseLabel = document.getElementById("steps-3d-phase-label");
    const stepsFill = document.getElementById("steps-progress-fill");

    function updateStepHighlightByProgress(p) {
        if (!stepCards.length) return;
        const activeIdx = p < 0.38 ? 0 : p < 0.75 ? 1 : 2;
        stepCards.forEach((card, i) => {
            const active = i === activeIdx;
            card.classList.toggle("is-active-step", active);
            if (active && stepsPhaseLabel && card.dataset.stepLabel) {
                stepsPhaseLabel.textContent = card.dataset.stepLabel;
            }
        });
    }

    stepCards.forEach((card) => {
        card.addEventListener("click", () => {
            const p = parseFloat(card.dataset.stepProgress || "0.5");
            if (typeof window.stoppa3DSetStepsProgress === "function") {
                window.stoppa3DSetStepsProgress(p);
            }
            if (stepsFill) {
                if (window.gsap && !prefersReducedMotion) {
                    window.gsap.to(stepsFill, { scaleX: p, duration: 0.48, ease: "expo.out", overwrite: "auto" });
                } else {
                    stepsFill.style.transform = `scaleX(${p})`;
                }
            }
            updateStepHighlightByProgress(p);
        });
    });

    // 7. Animações de Scroll Refinadas (GSAP ScrollTrigger sem matar o :hover CSS!)
    const countedSet = new WeakSet();
    function runCountUp(el) {
        if (countedSet.has(el)) return;
        countedSet.add(el);
        const goal = parseInt(el.dataset.countup || "0", 10);
        if (!goal || prefersReducedMotion) {
            el.textContent = goal.toLocaleString("pt-BR");
            return;
        }
        const duration = 1000;
        const t0 = performance.now();
        function step(now) {
            const p = Math.min(1, (now - t0) / duration);
            const eased = 1 - Math.pow(1 - p, 3);
            el.textContent = Math.round(goal * eased).toLocaleString("pt-BR");
            if (p < 1) requestAnimationFrame(step);
        }
        requestAnimationFrame(step);
    }

    const revealElements = document.querySelectorAll(".reveal-block, .reveal-item");

    if (!prefersReducedMotion && window.gsap && window.ScrollTrigger) {
        const gsap = window.gsap;
        const ScrollTrigger = window.ScrollTrigger;
        gsap.registerPlugin(ScrollTrigger);

        document.documentElement.classList.add("has-gsap-scroll");

        // Cabeçalhos de seção com cascata sutil (eyebrow -> título -> subtítulo)
        gsap.utils.toArray(".reveal-block").forEach((block) => {
            if (block.classList.contains("sc-section-head")) {
                const parts = block.children;
                gsap.set(block, { opacity: 1, y: 0 });
                gsap.fromTo(
                    parts,
                    { opacity: 0, y: 20 },
                    {
                        opacity: 1,
                        y: 0,
                        duration: 0.72,
                        stagger: 0.075,
                        ease: "expo.out",
                        clearProps: "transform",
                        scrollTrigger: {
                            trigger: block,
                            start: "top 88%",
                            once: true
                        }
                    }
                );
            } else {
                gsap.fromTo(
                    block,
                    { opacity: 0, y: 24 },
                    {
                        opacity: 1,
                        y: 0,
                        duration: 0.75,
                        ease: "expo.out",
                        clearProps: "transform",
                        scrollTrigger: {
                            trigger: block,
                            start: "top 88%",
                            once: true,
                            onEnter: () => block.querySelectorAll("[data-countup]").forEach(runCountUp)
                        }
                    }
                );
            }
        });

        // Grids de cartões: anima entrada e limpa transform no final para liberar 100% o hover!
        [
            ".sc-pain-grid",
            ".sc-showcase-grid",
            ".sc-steps-grid",
            ".sc-compare-grid",
            ".sc-channels-grid",
            ".sc-plans-grid"
        ].forEach((selector) => {
            const group = document.querySelector(selector);
            if (!group) return;
            const cards = group.querySelectorAll(".reveal-item");
            if (!cards.length) return;

            gsap.fromTo(
                cards,
                { opacity: 0, y: 26 },
                {
                    opacity: 1,
                    y: 0,
                    duration: 0.72,
                    stagger: 0.08,
                    ease: "expo.out",
                    clearProps: "transform",
                    onComplete: () => {
                        cards.forEach((c) => c.classList.add("is-visible"));
                    },
                    scrollTrigger: {
                        trigger: group,
                        start: "top 86%",
                        once: true
                    }
                }
            );
        });

        // Barra das 3 etapas acelerada por GPU (scaleX) + Galpão Modular 3D
        const stepsSection = document.getElementById("como-funciona");
        if (stepsFill && stepsSection) {
            gsap.fromTo(
                stepsFill,
                { scaleX: 0 },
                {
                    scaleX: 1,
                    ease: "none",
                    scrollTrigger: {
                        trigger: stepsSection,
                        start: "top 78%",
                        end: "center 38%",
                        scrub: 0.35,
                        onUpdate: (self) => {
                            if (typeof window.stoppa3DSetStepsProgress === "function") {
                                window.stoppa3DSetStepsProgress(self.progress);
                            }
                            updateStepHighlightByProgress(self.progress);
                        }
                    }
                }
            );
        }

        // Parallax em .sc-parallax-inner (sem interferir no zoom de :hover da tag <img>!)
        gsap.utils.toArray(".sc-parallax-inner").forEach((wrap) => {
            gsap.fromTo(
                wrap,
                { yPercent: -5, scale: 1.08 },
                {
                    yPercent: 5,
                    scale: 1.02,
                    ease: "none",
                    scrollTrigger: {
                        trigger: wrap.closest(".sc-feature-card") || wrap,
                        start: "top bottom",
                        end: "bottom top",
                        scrub: 0.5
                    }
                }
            );
        });
    } else if ("IntersectionObserver" in window && !prefersReducedMotion) {
        const io = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        entry.target.classList.add("is-visible");
                        entry.target.querySelectorAll("[data-countup]").forEach(runCountUp);
                        io.unobserve(entry.target);
                    }
                });
            },
            { threshold: 0.1 }
        );
        revealElements.forEach((el) => io.observe(el));
    } else {
        revealElements.forEach((el) => {
            el.classList.add("is-visible");
            el.querySelectorAll("[data-countup]").forEach(runCountUp);
        });
    }

    // 8. Física Amortecida de Hover (gsap.quickTo — Zero Estalo na Entrada e na Saída!)
    if (!prefersReducedMotion && hasFinePointer) {
        const tiltCards = document.querySelectorAll(
            ".sc-pain-card, .sc-feature-card:not(.sc-rbac-card), .sc-channel-card, .sc-plan-card, .sc-step-card"
        );

        if (window.gsap) {
            const gsap = window.gsap;

            tiltCards.forEach((card) => {
                gsap.set(card, { transformPerspective: 1100 });
                const maxDeg = card.classList.contains("sc-channel-card") ? 3.8 : 3.2;

                const rxTo = gsap.quickTo(card, "rotationX", { duration: 0.42, ease: "power3.out" });
                const ryTo = gsap.quickTo(card, "rotationY", { duration: 0.42, ease: "power3.out" });
                const yTo = gsap.quickTo(card, "y", { duration: 0.36, ease: "power3.out" });

                card.addEventListener("pointerenter", () => {
                    yTo(-4);
                });

                card.addEventListener("pointermove", (e) => {
                    const rect = card.getBoundingClientRect();
                    if (!rect.width || !rect.height) return;
                    const px = (e.clientX - rect.left) / rect.width;
                    const py = (e.clientY - rect.top) / rect.height;

                    card.style.setProperty("--glare-x", `${(px * 100).toFixed(1)}%`);
                    card.style.setProperty("--glare-y", `${(py * 100).toFixed(1)}%`);

                    rxTo((0.5 - py) * maxDeg * 2);
                    ryTo((px - 0.5) * maxDeg * 2);
                });

                card.addEventListener("pointerleave", () => {
                    rxTo(0);
                    ryTo(0);
                    yTo(0);
                });
            });

            document.querySelectorAll(".magnetic-cta").forEach((btn) => {
                // Sobrescreve transition de transform para não atrasar o efeito magnético
                btn.classList.add("has-magnetic-js");
                const xTo = gsap.quickTo(btn, "x", { duration: 0.34, ease: "power3.out" });
                const yTo = gsap.quickTo(btn, "y", { duration: 0.34, ease: "power3.out" });

                btn.addEventListener("pointermove", (e) => {
                    const rect = btn.getBoundingClientRect();
                    xTo((e.clientX - rect.left - rect.width / 2) * 0.16);
                    yTo((e.clientY - rect.top - rect.height / 2) * 0.18 - 2);
                });

                btn.addEventListener("pointerleave", () => {
                    xTo(0);
                    yTo(0);
                });
            });
        }
    }

    // 9. Abas do Simulador com Transição Suave (#simulador)
    const simTabs = document.querySelectorAll("[data-sim-tab]");
    const simPanes = document.querySelectorAll("[data-sim-pane]");

    simTabs.forEach((tab) => {
        tab.addEventListener("click", () => {
            const target = tab.dataset.simTab;
            simTabs.forEach((t) => {
                const active = t === tab;
                t.classList.toggle("is-active", active);
                t.setAttribute("aria-selected", active ? "true" : "false");
            });
            simPanes.forEach((pane) => {
                const match = pane.dataset.simPane === target;
                pane.hidden = !match;
                if (match && window.gsap && !prefersReducedMotion) {
                    window.gsap.fromTo(
                        pane,
                        { opacity: 0, y: 8 },
                        { opacity: 1, y: 0, duration: 0.32, ease: "expo.out", clearProps: "transform" }
                    );
                }
            });
            if (target === "race") {
                requestAnimationFrame(() => {
                    window.dispatchEvent(new Event("resize"));
                });
            }
        });
    });

    // 10. Simulador de Venda ao Vivo (Ordem Alfabética dos 6 Canais)
    const simPills = document.querySelectorAll(".sc-sim-pill");
    const btnSimSale = document.getElementById("btn-sim-sale");
    const stockValEl = document.getElementById("sim-stock-val");
    const revValEl = document.getElementById("sim-revenue-val");
    const ordersBadgeEl = document.getElementById("sim-orders-badge");
    const statusLabelEl = document.getElementById("sim-status-label");
    const feedListEl = document.getElementById("sim-feed-list");
    const auditListEl = document.getElementById("sim-audit-list");
    const simWindow = document.getElementById("sim-window");
    const kpiStock = document.getElementById("sim-kpi-stock");
    const kpiRev = document.getElementById("sim-kpi-rev");

    const CATALOG_SAMPLES = [
        { sku: "JAQ-CORTA-P", title: "Jaqueta Corta-Vento Preta (Tam. P)", price: 189.9 },
        { sku: "TEN-RUN-41", title: "Tênis Performance Carbon (Tam. 41)", price: 329.0 },
        { sku: "CAM-TECH-M", title: "Camiseta Dry Aero Cinza (Tam. M)", price: 119.9 },
        { sku: "MOCH-URB-UN", title: "Mochila Impermeável Urban", price: 249.5 }
    ];

    const CHANNELS_ALPHA = ["aliexpress", "amazon", "mercadolivre", "shein", "shopee", "tiktok"];

    let simStock = 1420;
    let simRevenue = 148920.0;
    let simAuditCount = 18;
    let sampleCursor = 0;

    function formatBRL(v) {
        return v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
    }

    simPills.forEach((pill) => {
        pill.addEventListener("click", () => {
            simPills.forEach((p) => p.classList.remove("is-active"));
            pill.classList.add("is-active");
            const idx = CHANNELS_ALPHA.indexOf(pill.dataset.simChannel || "aliexpress");
            if (idx >= 0 && typeof window.stoppa3DFocusChannel === "function") {
                window.stoppa3DFocusChannel(idx);
            }
        });
    });

    function pulseStageChannel(channelSlug) {
        const chip = document.querySelector(`[data-stage-channel="${channelSlug}"]`);
        if (!chip) return;
        chip.classList.add("is-pulsing");
        setTimeout(() => chip.classList.remove("is-pulsing"), 900);
    }

    if (btnSimSale) {
        btnSimSale.addEventListener("click", () => {
            const activePill = document.querySelector(".sc-sim-pill.is-active") || simPills[0];
            const chSlug = activePill ? activePill.dataset.simChannel : "aliexpress";
            const chLabel = activePill ? activePill.dataset.simLabel : "AliExpress";
            const prefix = activePill ? activePill.dataset.simPrefix : "ALI";
            const prod = CATALOG_SAMPLES[sampleCursor % CATALOG_SAMPLES.length];
            sampleCursor += 1;

            if (simStock <= 1) simStock = 1420;
            const prevStock = simStock;
            simStock -= 1;
            simRevenue += prod.price;
            simAuditCount += 1;

            const orderNum = Math.floor(1000 + Math.random() * 8999);

            if (stockValEl) stockValEl.textContent = simStock.toLocaleString("pt-BR");
            if (revValEl) revValEl.textContent = formatBRL(simRevenue);
            if (ordersBadgeEl) ordersBadgeEl.textContent = String(simAuditCount);

            if (statusLabelEl) {
                statusLabelEl.textContent = `Venda ${chLabel} sincronizada`;
                setTimeout(() => {
                    statusLabelEl.textContent = "Estoque Sincronizado";
                }, 1900);
            }

            if (simWindow) {
                simWindow.classList.add("is-flashing");
                setTimeout(() => simWindow.classList.remove("is-flashing"), 480);
            }

            [kpiStock, kpiRev].forEach((box) => {
                if (!box) return;
                box.classList.add("is-pulsing");
                setTimeout(() => box.classList.remove("is-pulsing"), 480);
            });

            if (feedListEl) {
                const row = document.createElement("div");
                row.className = "sc-feed-item";
                row.innerHTML = `
                    <span class="sc-feed-ch"></span>
                    <span class="sc-feed-desc"></span>
                    <strong class="sc-feed-delta"></strong>
                    <span class="sc-feed-when">agora</span>
                `;
                row.querySelector(".sc-feed-ch").textContent = chLabel;
                row.querySelector(".sc-feed-desc").textContent = `#${prefix}-${orderNum} · ${prod.title}`;
                row.querySelector(".sc-feed-delta").textContent = `-1 un → ${simStock.toLocaleString("pt-BR")} un`;
                feedListEl.prepend(row);
                while (feedListEl.children.length > 4) {
                    feedListEl.lastElementChild.remove();
                }
            }

            if (auditListEl) {
                const aRow = document.createElement("div");
                aRow.className = "sc-feed-item";
                aRow.innerHTML = `
                    <span class="sc-feed-ch">Saída (-1)</span>
                    <span class="sc-feed-desc"></span>
                    <strong class="sc-feed-delta"></strong>
                    <span class="sc-feed-when">Automação</span>
                `;
                aRow.querySelector(".sc-feed-desc").textContent = `SKU ${prod.sku} · Venda automática ${chLabel}`;
                aRow.querySelector(".sc-feed-delta").textContent = `${prevStock.toLocaleString("pt-BR")} → ${simStock.toLocaleString("pt-BR")} un`;
                auditListEl.prepend(aRow);
                while (auditListEl.children.length > 4) {
                    auditListEl.lastElementChild.remove();
                }
            }

            const chIdx = Math.max(0, CHANNELS_ALPHA.indexOf(chSlug));

            pulseStageChannel(chSlug);
            if (typeof window.stoppa3DFocusChannel === "function") {
                window.stoppa3DFocusChannel(chIdx);
            }
            if (typeof window.stoppa3DBurst === "function") {
                window.stoppa3DBurst("sale");
            }
            if (window.stoppaRiveBus && typeof window.stoppaRiveBus.notifySale === "function") {
                window.stoppaRiveBus.notifySale(chIdx);
            }
        });
    }

    // 11. Desafio da Última Peça + Escudo 3D (#shield-3d-stage)
    const btnRaceRun = document.getElementById("btn-race-run");
    const btnRaceReset = document.getElementById("btn-race-reset");
    const shieldStage = document.getElementById("shield-3d-stage");
    const raceCardA = document.getElementById("race-card-a");
    const raceCardB = document.getElementById("race-card-b");
    const raceOutA = document.getElementById("race-out-a");
    const raceOutB = document.getElementById("race-out-b");
    const raceBadge = document.getElementById("race-stock-badge");
    const raceNum = document.getElementById("race-stock-num");
    const raceNote = document.getElementById("race-note");

    if (btnRaceRun && btnRaceReset) {
        const executeRaceTest = () => {
            if (btnRaceRun.disabled) return;
            btnRaceRun.disabled = true;

            if (typeof window.stoppa3DTriggerRace === "function") {
                window.stoppa3DTriggerRace();
            }
            if (typeof window.stoppa3DBurst === "function") {
                window.stoppa3DBurst("conflict");
            }
            if (window.stoppaRiveBus && typeof window.stoppaRiveBus.notifyConflict === "function") {
                window.stoppaRiveBus.notifyConflict();
            }

            setTimeout(() => {
                if (raceCardA) raceCardA.classList.add("is-winner");
                if (raceCardB) raceCardB.classList.add("is-blocked");
                if (raceOutA) raceOutA.textContent = "Aprovado · Saldo 1 → 0 un";
                if (raceOutB) raceOutB.textContent = "Bloqueado pelo Escudo";
                if (raceNum) raceNum.textContent = "0 un";
                if (raceBadge) raceBadge.classList.add("is-zero");
                if (raceNote) {
                    raceNote.textContent =
                        "Resultado: o pedido #99401 atravessou e levou a última peça; o #99402 foi rebatido pelo escudo sem negativar seu saldo.";
                }
                btnRaceRun.hidden = true;
                btnRaceReset.hidden = false;
            }, 380);
        };

        btnRaceRun.addEventListener("click", executeRaceTest);
        if (shieldStage) {
            shieldStage.addEventListener("click", () => {
                if (!btnRaceRun.hidden) executeRaceTest();
            });
        }

        btnRaceReset.addEventListener("click", () => {
            if (typeof window.stoppa3DResetRace === "function") {
                window.stoppa3DResetRace();
            }
            if (raceCardA) raceCardA.classList.remove("is-winner");
            if (raceCardB) raceCardB.classList.remove("is-blocked");
            if (raceOutA) raceOutA.textContent = "Aguardando disparo";
            if (raceOutB) raceOutB.textContent = "Aguardando disparo";
            if (raceNum) raceNum.textContent = "1 un";
            if (raceBadge) raceBadge.classList.remove("is-zero");
            if (raceNote) {
                raceNote.textContent = "Unidade reposta no escudo 3D. Clique novamente para repetir o teste.";
            }
            btnRaceReset.hidden = true;
            btnRaceRun.hidden = false;
            btnRaceRun.disabled = false;
        });
    }

    // 12. Seletor Interativo de Permissões de Equipe com Transição Suave (#recursos)
    const roleBtns = document.querySelectorAll("[data-role-btn]");
    const permBoxes = document.querySelectorAll("#rbac-grid [data-perm-key]");

    const PERM_MATRIX = {
        owner: { stock: true, finance: true, orders: true, secrets: true },
        manager: { stock: true, finance: true, orders: true, secrets: false },
        operator: { stock: true, finance: false, orders: false, secrets: false }
    };
    const ROLE_INDEX = { owner: 0, manager: 1, operator: 2 };

    roleBtns.forEach((btn) => {
        btn.addEventListener("click", () => {
            const role = btn.dataset.roleBtn || "owner";
            const rules = PERM_MATRIX[role] || PERM_MATRIX.owner;

            roleBtns.forEach((b) => b.classList.toggle("is-active", b === btn));

            permBoxes.forEach((box) => {
                const allowed = Boolean(rules[box.dataset.permKey]);
                box.classList.toggle("is-blocked", !allowed);
                const badge = box.querySelector(".sc-perm-badge");
                if (badge) {
                    badge.textContent = allowed ? "LIBERADO" : "OCULTO PARA O CARGO";
                }
            });

            if (window.gsap && !prefersReducedMotion) {
                window.gsap.fromTo(
                    permBoxes,
                    { y: 4 },
                    { y: 0, duration: 0.28, stagger: 0.03, ease: "expo.out", clearProps: "transform" }
                );
            }

            if (window.stoppaRiveBus && typeof window.stoppaRiveBus.notifyRole === "function") {
                window.stoppaRiveBus.notifyRole(ROLE_INDEX[role] || 0);
            }
        });
    });

    // 13. Calculadora de Economia & Prejuízo Evitado (#economia)
    const slOrders = document.getElementById("calc-orders");
    const slTicket = document.getElementById("calc-ticket");
    const slChannels = document.getElementById("calc-channels");

    const lblOrders = document.getElementById("calc-orders-label");
    const lblTicket = document.getElementById("calc-ticket-label");
    const lblChannels = document.getElementById("calc-channels-label");

    const outMonthly = document.getElementById("calc-monthly-val");
    const outYearly = document.getElementById("calc-yearly-val");
    const outHours = document.getElementById("calc-hours-val");
    const outCancels = document.getElementById("calc-cancels-val");

    function paintSliderTrack(slider) {
        if (!slider) return;
        const min = parseFloat(slider.min || "0");
        const max = parseFloat(slider.max || "100");
        const val = parseFloat(slider.value || "0");
        const pct = ((val - min) / Math.max(1, max - min)) * 100;
        const isLight = document.documentElement.getAttribute("data-theme") === "light";
        const trackRest = isLight ? "#CBD5E1" : "#162033";
        slider.style.background = `linear-gradient(90deg, #F97316 0%, #FB923C ${pct}%, ${trackRest} ${pct}%)`;
    }

    function updateCalculator() {
        if (!slOrders || !slTicket || !slChannels) return;
        const orders = parseInt(slOrders.value, 10) || 600;
        const ticket = parseFloat(slTicket.value) || 145;
        const channels = parseInt(slChannels.value, 10) || 4;

        if (lblOrders) lblOrders.textContent = `${orders.toLocaleString("pt-BR")} pedidos/mês`;
        if (lblTicket) lblTicket.textContent = formatBRL(ticket);
        if (lblChannels) lblChannels.textContent = `${channels} canais ativos`;

        const riskRate = 0.018 + (channels - 2) * 0.0095;
        const savedOrders = Math.max(2, Math.round(orders * riskRate));
        const monthlyMoney = savedOrders * ticket;
        const yearlyMoney = monthlyMoney * 12;
        const savedHours = Math.max(6, Math.round(orders * 0.032 + channels * 4.8));

        if (outMonthly) outMonthly.textContent = `${formatBRL(monthlyMoney)} / mês`;
        if (outYearly) outYearly.textContent = `Equivalente a ${formatBRL(yearlyMoney)} protegidos em 12 meses`;
        if (outHours) outHours.textContent = `${savedHours}h / mês`;
        if (outCancels) outCancels.textContent = `~${savedOrders} pedidos`;

        [slOrders, slTicket, slChannels].forEach(paintSliderTrack);
    }

    [slOrders, slTicket, slChannels].forEach((sl) => {
        if (sl) sl.addEventListener("input", updateCalculator);
    });
    updateCalculator();

    const calcThemeObs = new MutationObserver(updateCalculator);
    calcThemeObs.observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["data-theme"]
    });

    // 14. Acordeão Suave no FAQ (Sem Pulo Seco ao Abrir ou Fechar)
    const faqItems = document.querySelectorAll(".sc-faq-item");

    function closeFaqSmoothly(item) {
        if (!item.open) return;
        const answer = item.querySelector(".sc-faq-a");
        if (!answer || prefersReducedMotion || !window.gsap) {
            item.open = false;
            return;
        }
        window.gsap.to(answer, {
            height: 0,
            opacity: 0,
            duration: 0.24,
            ease: "power2.inOut",
            onComplete: () => {
                item.open = false;
                window.gsap.set(answer, { clearProps: "height,opacity" });
            }
        });
    }

    function openFaqSmoothly(item) {
        const answer = item.querySelector(".sc-faq-a");
        item.open = true;
        if (!answer || prefersReducedMotion || !window.gsap) return;

        window.gsap.killTweensOf(answer);
        const fullH = answer.scrollHeight;
        window.gsap.fromTo(
            answer,
            { height: 0, opacity: 0 },
            {
                height: fullH,
                opacity: 1,
                duration: 0.3,
                ease: "expo.out",
                onComplete: () => {
                    window.gsap.set(answer, { clearProps: "height,opacity" });
                }
            }
        );
    }

    faqItems.forEach((item) => {
        const summary = item.querySelector(".sc-faq-q");
        if (!summary) return;
        summary.addEventListener("click", (e) => {
            if (prefersReducedMotion || !window.gsap) return;
            e.preventDefault();
            if (item.open) {
                closeFaqSmoothly(item);
            } else {
                faqItems.forEach((other) => {
                    if (other !== item && other.open) closeFaqSmoothly(other);
                });
                openFaqSmoothly(item);
            }
        });
    });
});
