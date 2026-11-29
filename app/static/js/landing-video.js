/**
 * STOPPA CORE — Motor de Vídeo & Motion Reel Cinematográfico (60 FPS + HTML5 Video)
 * - Hidrata tags <video data-video-src> automaticamente quando arquivos .mp4/.webm existem,
 *   pausando fora da tela via IntersectionObserver para máxima fluidez mobile e desktop.
 * - Renderiza o Motion Reel interativo de 3 capítulos (ciclo contínuo + play/pause + capítulos)
 *   e controla o Modal Widescreen "Ver em 45 segundos".
 */
document.addEventListener("DOMContentLoaded", () => {
    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    function isLightTheme() {
        return document.documentElement.getAttribute("data-theme") === "light";
    }

    // =========================================================================
    // 1. HIDRATAÇÃO INTELIGENTE DE VÍDEOS NATIVOS (<video data-video-src>)
    // =========================================================================
    const videoObserver =
        "IntersectionObserver" in window
            ? new IntersectionObserver(
                  (entries) => {
                      entries.forEach((entry) => {
                          const vid = entry.target;
                          if (!(vid instanceof HTMLVideoElement) || !vid.dataset.hydrated) return;
                          if (entry.isIntersecting && !prefersReducedMotion) {
                              vid.play().catch(() => {});
                          } else {
                              vid.pause();
                          }
                      });
                  },
                  { threshold: 0.2 }
              )
            : null;

    document.querySelectorAll("video[data-video-src]").forEach(async (videoEl) => {
        const src = videoEl.dataset.videoSrc;
        if (!src) return;
        try {
            const head = await fetch(src, { method: "HEAD" });
            if (!head.ok) return;
            videoEl.src = src;
            videoEl.dataset.hydrated = "true";
            videoEl.classList.add("is-ready");
            const parentStage = videoEl.closest(".media-video-stage");
            if (parentStage) {
                parentStage.classList.add("has-native-video");
            }
            if (videoObserver) {
                videoObserver.observe(videoEl);
            } else if (!prefersReducedMotion) {
                videoEl.play().catch(() => {});
            }
        } catch (_) {
            // Mantém silenciosamente o Motion Reel / Poster de alta definição
        }
    });

    // =========================================================================
    // 2. DADOS DOS 3 CAPÍTULOS DO REEL INTERATIVO (100% PORTUGUÊS-BR)
    // =========================================================================
    const CHAPTERS = [
        {
            index: 0,
            tag: "01 · VENDA APROVADA",
            title: "O pedido entra e reserva a peça no mesmo instante",
            caption: "Uma compra na Shopee ou no Mercado Livre é reconhecida na hora e bloqueia a unidade antes que outra loja venda o mesmo item.",
            metricLabel: "TEMPO DE RESPOSTA",
            metricValue: "< 1 segundo",
            channels: ["AliExpress", "Amazon", "Mercado Livre", "Shein", "Shopee", "TikTok Shop"],
            activeChannel: 4 // Shopee
        },
        {
            index: 1,
            tag: "02 · PROPAGAÇÃO MULTICANAL",
            title: "As 6 lojas recebem o novo saldo sem planilha manual",
            caption: "AliExpress, Amazon, Mercado Livre, Shein, Shopee e TikTok Shop passam a enxergar o estoque real atualizado automaticamente.",
            metricLabel: "CANAIS ALINHADOS",
            metricValue: "6 de 6 lojas",
            channels: ["AliExpress", "Amazon", "Mercado Livre", "Shein", "Shopee", "TikTok Shop"],
            activeChannel: -1 // Todos sincronizando
        },
        {
            index: 2,
            tag: "03 · PROTEÇÃO & AUDITORIA",
            title: "Zero estoque negativo e rastro completo para sua equipe",
            caption: "Vendas simultâneas da última peça entram em fila segura, cancelamentos devolvem o saldo sozinhos e cada ação fica registrada.",
            metricLabel: "RISCO DE FURO",
            metricValue: "0% negativo",
            channels: ["AliExpress", "Amazon", "Mercado Livre", "Shein", "Shopee", "TikTok Shop"],
            activeChannel: 2 // Mercado Livre
        }
    ];

    // =========================================================================
    // 3. RENDERIZADOR CANVAS 2D MINIMALISTA (REEL EMBUTIDO & MODAL)
    // =========================================================================
    function createReelRenderer(canvasEl, getState) {
        if (!canvasEl) return { resize() {}, renderOnce() {} };
        const ctx = canvasEl.getContext("2d");
        let width = 800;
        let height = 450;
        let dpr = 1;

        function resize() {
            const rect = canvasEl.getBoundingClientRect();
            if (!rect.width || !rect.height) return;
            dpr = Math.min(window.devicePixelRatio || 1, 2);
            width = rect.width;
            height = rect.height;
            canvasEl.width = Math.round(width * dpr);
            canvasEl.height = Math.round(height * dpr);
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        }

        function draw(timeSec) {
            if (!ctx || !width || !height) return;
            const state = getState();
            const light = isLightTheme();
            const chIdx = state.chapterIndex;

            ctx.clearRect(0, 0, width, height);

            // Fundo arquitetônico ultra-limpo
            const bgGrad = ctx.createRadialGradient(
                width * 0.5,
                height * 0.48,
                16,
                width * 0.5,
                height * 0.5,
                Math.max(width, height) * 0.72
            );
            if (light) {
                bgGrad.addColorStop(0, "rgba(255, 247, 237, 0.96)");
                bgGrad.addColorStop(0.55, "rgba(248, 250, 252, 0.98)");
                bgGrad.addColorStop(1, "rgba(241, 245, 249, 1)");
            } else {
                bgGrad.addColorStop(0, "rgba(30, 22, 18, 0.95)");
                bgGrad.addColorStop(0.5, "rgba(11, 17, 30, 0.98)");
                bgGrad.addColorStop(1, "rgba(7, 11, 20, 1)");
            }
            ctx.fillStyle = bgGrad;
            ctx.fillRect(0, 0, width, height);

            // Grade sutil minimalista
            const step = Math.max(44, Math.round(width / 16));
            ctx.strokeStyle = light ? "rgba(15, 23, 42, 0.035)" : "rgba(148, 163, 184, 0.045)";
            ctx.lineWidth = 1;
            ctx.beginPath();
            for (let x = step; x < width; x += step) {
                ctx.moveTo(x, 0);
                ctx.lineTo(x, height);
            }
            for (let y = step; y < height; y += step) {
                ctx.moveTo(0, y);
                ctx.lineTo(width, y);
            }
            ctx.stroke();

            const cx = width * 0.5;
            const cy = height * 0.48;
            const baseR = Math.min(width, height) * 0.31;

            // Órbitas concêntricas suaves
            [0.52, 1.0].forEach((mult, idx) => {
                ctx.beginPath();
                ctx.arc(cx, cy, baseR * mult, 0, Math.PI * 2);
                ctx.strokeStyle =
                    idx === 0
                        ? "rgba(249, 115, 22, 0.24)"
                        : light
                        ? "rgba(15, 23, 42, 0.09)"
                        : "rgba(148, 163, 184, 0.14)";
                ctx.lineWidth = idx === 0 ? 1.25 : 1;
                ctx.stroke();
            });

            // 6 nós dos marketplaces em ordem alfabética ao redor do núcleo
            const labels = ["AliExpress", "Amazon", "M. Livre", "Shein", "Shopee", "TikTok"];
            const nodes = labels.map((name, i) => {
                const angle = -Math.PI / 2 + (i * Math.PI * 2) / 6;
                return {
                    name,
                    i,
                    x: cx + Math.cos(angle) * baseR * 1.04,
                    y: cy + Math.sin(angle) * baseR * 0.92
                };
            });

            // Trilhas luminosas entre o núcleo e as 6 lojas
            nodes.forEach((node) => {
                const isSource = chIdx === 0 && node.i === 4;
                const isBroadcast = chIdx === 1;
                const isShielded = chIdx === 2 && (node.i === 0 || node.i === 4);

                ctx.beginPath();
                ctx.moveTo(cx, cy);
                ctx.lineTo(node.x, node.y);
                ctx.strokeStyle =
                    isSource || isBroadcast || isShielded
                        ? "rgba(249, 115, 22, 0.34)"
                        : light
                        ? "rgba(15, 23, 42, 0.08)"
                        : "rgba(148, 163, 184, 0.12)";
                ctx.lineWidth = isSource || isBroadcast ? 1.6 : 1;
                ctx.stroke();

                // Pulso viajando na trilha
                if (isSource || isBroadcast || isShielded) {
                    const speed = chIdx === 1 ? 0.85 : 0.7;
                    const rawT = (timeSec * speed + node.i * 0.14) % 1;
                    // Cena 0: loja -> núcleo | Cena 1: núcleo -> 6 lojas | Cena 2: fila protegida
                    const t = chIdx === 0 ? 1 - rawT : rawT;
                    const px = cx + (node.x - cx) * t;
                    const py = cy + (node.y - cy) * t;

                    const pulseColor =
                        chIdx === 2 && node.i === 4 && rawT > 0.55
                            ? "#EF4444"
                            : chIdx === 1
                            ? "#10B981"
                            : "#F97316";

                    ctx.beginPath();
                    ctx.arc(px, py, 3.6, 0, Math.PI * 2);
                    ctx.fillStyle = pulseColor;
                    ctx.fill();

                    ctx.beginPath();
                    ctx.arc(px, py, 10, 0, Math.PI * 2);
                    ctx.fillStyle =
                        pulseColor === "#10B981"
                            ? "rgba(16, 185, 129, 0.18)"
                            : pulseColor === "#EF4444"
                            ? "rgba(239, 68, 68, 0.18)"
                            : "rgba(249, 115, 22, 0.22)";
                    ctx.fill();
                }
            });

            // Escudo protetor na Cena 3
            if (chIdx === 2) {
                const shieldPulse = 1 + Math.sin(timeSec * 3.2) * 0.04;
                ctx.beginPath();
                ctx.arc(cx, cy, baseR * 0.42 * shieldPulse, 0, Math.PI * 2);
                ctx.strokeStyle = "rgba(16, 185, 129, 0.55)";
                ctx.lineWidth = 2;
                ctx.stroke();
            }

            // Núcleo Central Stoppa Core
            const coreRadius = Math.max(26, Math.min(40, baseR * 0.27));
            const glowR = coreRadius * (1.65 + Math.sin(timeSec * 2.6) * 0.12);
            const coreGlow = ctx.createRadialGradient(cx, cy, coreRadius * 0.2, cx, cy, glowR);
            coreGlow.addColorStop(0, "rgba(249, 115, 22, 0.42)");
            coreGlow.addColorStop(1, "rgba(249, 115, 22, 0)");
            ctx.fillStyle = coreGlow;
            ctx.beginPath();
            ctx.arc(cx, cy, glowR, 0, Math.PI * 2);
            ctx.fill();

            ctx.beginPath();
            ctx.arc(cx, cy, coreRadius, 0, Math.PI * 2);
            ctx.fillStyle = light ? "#0F172A" : "#111827";
            ctx.fill();
            ctx.lineWidth = 2;
            ctx.strokeStyle = "#F97316";
            ctx.stroke();

            ctx.fillStyle = "#FFFFFF";
            ctx.font = `700 ${Math.max(9, Math.round(coreRadius * 0.28))}px 'Space Grotesk', Inter, sans-serif`;
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.fillText("STOPPA", cx, cy - 5);
            ctx.fillStyle = "#F97316";
            ctx.fillText("CORE", cx, cy + 7);

            // Pílulas minimalistas dos 6 canais
            const fontSize = width < 480 ? 10 : 11.5;
            ctx.font = `600 ${fontSize}px Inter, system-ui, sans-serif`;
            nodes.forEach((node) => {
                const padX = width < 480 ? 8 : 11;
                const textW = ctx.measureText(node.name).width;
                const boxW = textW + padX * 2;
                const boxH = width < 480 ? 24 : 28;
                const bx = node.x - boxW / 2;
                const by = node.y - boxH / 2;

                const highlighted =
                    chIdx === 1 ||
                    (chIdx === 0 && node.i === 4) ||
                    (chIdx === 2 && node.i === 0);

                ctx.beginPath();
                if (typeof ctx.roundRect === "function") {
                    ctx.roundRect(bx, by, boxW, boxH, 999);
                } else {
                    ctx.rect(bx, by, boxW, boxH);
                }
                ctx.fillStyle = light
                    ? highlighted
                        ? "#FFFFFF"
                        : "rgba(255, 255, 255, 0.88)"
                    : highlighted
                    ? "rgba(22, 32, 51, 0.96)"
                    : "rgba(15, 23, 42, 0.86)";
                ctx.fill();
                ctx.lineWidth = 1.2;
                ctx.strokeStyle = highlighted
                    ? "rgba(249, 115, 22, 0.7)"
                    : light
                    ? "rgba(15, 23, 42, 0.12)"
                    : "rgba(148, 163, 184, 0.2)";
                ctx.stroke();

                ctx.fillStyle = light ? "#0F172A" : "#F8FAFC";
                ctx.textAlign = "center";
                ctx.textBaseline = "middle";
                ctx.fillText(node.name, node.x, node.y + 0.5);
            });
        }

        resize();
        return { resize, draw };
    }

    // =========================================================================
    // 4. CONTROLE DO REEL PRINCIPAL NA PÁGINA (#video-showcase)
    // =========================================================================
    const inlineCanvas = document.getElementById("inline-reel-canvas");
    const inlinePlayBtn = document.getElementById("btn-inline-reel-toggle");
    const inlineChapterBtns = document.querySelectorAll("[data-reel-chapter]");
    const inlineProgressFill = document.getElementById("inline-reel-progress");
    const inlineTitleEl = document.getElementById("inline-reel-title");
    const inlineCaptionEl = document.getElementById("inline-reel-caption");
    const inlineMetricLabelEl = document.getElementById("inline-reel-metric-label");
    const inlineMetricValEl = document.getElementById("inline-reel-metric-value");

    const CHAPTER_DURATION_SEC = 7.5; // 22.5s ciclo ágil inline
    const inlineState = {
        playing: !prefersReducedMotion,
        visible: true,
        chapterIndex: 0,
        elapsedInChapter: 0
    };

    function syncInlineChapterUI(idx) {
        const ch = CHAPTERS[idx] || CHAPTERS[0];
        inlineChapterBtns.forEach((btn, i) => {
            const active = i === idx;
            btn.classList.toggle("is-active", active);
            btn.setAttribute("aria-selected", active ? "true" : "false");
        });
        if (inlineTitleEl) inlineTitleEl.textContent = ch.title;
        if (inlineCaptionEl) inlineCaptionEl.textContent = ch.caption;
        if (inlineMetricLabelEl) inlineMetricLabelEl.textContent = ch.metricLabel;
        if (inlineMetricValEl) inlineMetricValEl.textContent = ch.metricValue;
    }

    function syncInlinePlayBtn() {
        if (!inlinePlayBtn) return;
        inlinePlayBtn.setAttribute("aria-label", inlineState.playing ? "Pausar demonstração" : "Reproduzir demonstração");
        inlinePlayBtn.dataset.playing = inlineState.playing ? "true" : "false";
        const labelSpan = inlinePlayBtn.querySelector("[data-play-label]");
        if (labelSpan) {
            labelSpan.textContent = inlineState.playing ? "Pausar" : "Reproduzir";
        }
    }

    const inlineRenderer = createReelRenderer(inlineCanvas, () => inlineState);
    syncInlineChapterUI(0);
    syncInlinePlayBtn();

    inlineChapterBtns.forEach((btn) => {
        btn.addEventListener("click", () => {
            const idx = parseInt(btn.dataset.reelChapter || "0", 10);
            inlineState.chapterIndex = Math.max(0, Math.min(2, idx));
            inlineState.elapsedInChapter = 0;
            syncInlineChapterUI(inlineState.chapterIndex);
            inlineRenderer.draw(performance.now() / 1000);
        });
    });

    if (inlinePlayBtn) {
        inlinePlayBtn.addEventListener("click", () => {
            inlineState.playing = !inlineState.playing;
            syncInlinePlayBtn();
        });
    }

    if (inlineCanvas && "IntersectionObserver" in window) {
        const reelObs = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    inlineState.visible = entry.isIntersecting;
                });
            },
            { threshold: 0.1 }
        );
        reelObs.observe(inlineCanvas);
    }

    // =========================================================================
    // 5. MODAL CINEMA "VER EM 45 SEGUNDOS" (#video-tour-modal)
    // =========================================================================
    const modalEl = document.getElementById("video-tour-modal");
    const openModalBtns = document.querySelectorAll("[data-open-video-modal]");
    const closeModalBtns = document.querySelectorAll("[data-close-video-modal]");
    const modalCanvas = document.getElementById("modal-reel-canvas");
    const modalNativeVideo = document.getElementById("modal-native-video");
    const modalProgressFill = document.getElementById("modal-reel-progress");
    const modalTimeLabel = document.getElementById("modal-reel-time");
    const modalTagEl = document.getElementById("modal-reel-tag");
    const modalTitleEl = document.getElementById("modal-reel-title");
    const modalCaptionEl = document.getElementById("modal-reel-caption");
    const modalToggleBtn = document.getElementById("btn-modal-reel-toggle");
    const modalChapterBtns = document.querySelectorAll("[data-modal-chapter]");

    const MODAL_TOTAL_SEC = 45;
    const modalState = {
        open: false,
        playing: false,
        currentTime: 0,
        chapterIndex: 0
    };

    const modalRenderer = createReelRenderer(modalCanvas, () => modalState);

    function formatClock(sec) {
        const s = Math.max(0, Math.min(MODAL_TOTAL_SEC, Math.floor(sec)));
        return `00:${String(s).padStart(2, "0")}`;
    }

    function syncModalUI() {
        const chIdx = Math.min(2, Math.floor((modalState.currentTime / MODAL_TOTAL_SEC) * 3));
        modalState.chapterIndex = chIdx;
        const ch = CHAPTERS[chIdx] || CHAPTERS[0];

        if (modalTagEl) modalTagEl.textContent = ch.tag;
        if (modalTitleEl) modalTitleEl.textContent = ch.title;
        if (modalCaptionEl) modalCaptionEl.textContent = ch.caption;
        if (modalProgressFill) {
            const pct = Math.min(100, (modalState.currentTime / MODAL_TOTAL_SEC) * 100);
            modalProgressFill.style.width = `${pct.toFixed(1)}%`;
        }
        if (modalTimeLabel) {
            modalTimeLabel.textContent = `${formatClock(modalState.currentTime)} / 00:45`;
        }
        modalChapterBtns.forEach((btn, i) => {
            btn.classList.toggle("is-active", i === chIdx);
        });
        if (modalToggleBtn) {
            modalToggleBtn.dataset.playing = modalState.playing ? "true" : "false";
            const span = modalToggleBtn.querySelector("[data-modal-play-label]");
            if (span) span.textContent = modalState.playing ? "Pausar" : "Reproduzir";
        }
    }

    function setVideoModalOpen(open) {
        if (!modalEl) return;
        modalState.open = open;
        modalState.playing = open;
        if (open) {
            modalState.currentTime = 0;
        }
        modalEl.classList.toggle("is-open", open);
        modalEl.setAttribute("aria-hidden", open ? "false" : "true");
        document.body.style.overflow = open ? "hidden" : "";

        if (window.stoppaLenis) {
            if (open) window.stoppaLenis.stop();
            else window.stoppaLenis.start();
        }

        if (open) {
            requestAnimationFrame(() => {
                modalRenderer.resize();
                syncModalUI();
                modalRenderer.draw(performance.now() / 1000);
            });
            if (modalNativeVideo && modalNativeVideo.dataset.hydrated) {
                modalNativeVideo.currentTime = 0;
                modalNativeVideo.play().catch(() => {});
            }
        } else if (modalNativeVideo && modalNativeVideo.dataset.hydrated) {
            modalNativeVideo.pause();
        }
    }

    openModalBtns.forEach((btn) => {
        btn.addEventListener("click", () => setVideoModalOpen(true));
    });

    closeModalBtns.forEach((btn) => {
        btn.addEventListener("click", () => setVideoModalOpen(false));
    });

    modalChapterBtns.forEach((btn) => {
        btn.addEventListener("click", () => {
            const idx = parseInt(btn.dataset.modalChapter || "0", 10);
            modalState.currentTime = idx * 15;
            modalState.playing = true;
            syncModalUI();
        });
    });

    if (modalToggleBtn) {
        modalToggleBtn.addEventListener("click", () => {
            modalState.playing = !modalState.playing;
            syncModalUI();
        });
    }

    document.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && modalState.open) {
            setVideoModalOpen(false);
        }
    });

    // =========================================================================
    // 6. LOOP DE ANIMAÇÃO COMPARTILHADO (60 FPS ECONÔMICO)
    // =========================================================================
    let lastTs = performance.now();

    function frameLoop(now) {
        const dt = Math.min(0.1, (now - lastTs) / 1000);
        lastTs = now;
        const timeSec = now / 1000;

        if (inlineCanvas && inlineState.visible) {
            if (inlineState.playing) {
                inlineState.elapsedInChapter += dt;
                if (inlineState.elapsedInChapter >= CHAPTER_DURATION_SEC) {
                    inlineState.elapsedInChapter = 0;
                    inlineState.chapterIndex = (inlineState.chapterIndex + 1) % CHAPTERS.length;
                    syncInlineChapterUI(inlineState.chapterIndex);
                }
                if (inlineProgressFill) {
                    const totalElapsed =
                        inlineState.chapterIndex * CHAPTER_DURATION_SEC + inlineState.elapsedInChapter;
                    const totalPct = (totalElapsed / (CHAPTER_DURATION_SEC * CHAPTERS.length)) * 100;
                    inlineProgressFill.style.width = `${Math.min(100, totalPct).toFixed(1)}%`;
                }
            }
            inlineRenderer.draw(inlineState.playing ? timeSec : 1.5);
        }

        if (modalState.open && modalCanvas) {
            if (modalState.playing) {
                modalState.currentTime += dt;
                if (modalState.currentTime >= MODAL_TOTAL_SEC) {
                    modalState.currentTime = 0;
                }
                syncModalUI();
            }
            modalRenderer.draw(modalState.playing ? timeSec : 1.5);
        }

        requestAnimationFrame(frameLoop);
    }

    window.addEventListener("resize", () => {
        inlineRenderer.resize();
        if (modalState.open) {
            modalRenderer.resize();
        }
    });

    const themeObs = new MutationObserver(() => {
        inlineRenderer.draw(performance.now() / 1000);
        if (modalState.open) {
            modalRenderer.draw(performance.now() / 1000);
        }
    });
    themeObs.observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["data-theme"]
    });

    requestAnimationFrame(frameLoop);
});
