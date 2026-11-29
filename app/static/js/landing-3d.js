/**
 * STOPPA CORE — Motor WebGL 3D Multi-Palco de Alta Performance (Three.js)
 * Gerencia 3 palcos 3D independentes em um único loop requestAnimationFrame,
 * renderizando apenas os palcos visíveis na tela (IntersectionObserver):
 *   1. #hero-3d-stage   -> Núcleo Giroscópico + 6 Arcos 3D + Pulsos + Partículas Espaciais
 *   2. #shield-3d-stage -> Escudo Atômico 3D da Última Peça (Colisão Física Aprovado vs Bloqueado)
 *   3. #steps-3d-stage  -> Galpão Modular 3x3 Sincronizado ao Scroll (GSAP ScrollTrigger)
 */
document.addEventListener("DOMContentLoaded", () => {
    if (typeof window.THREE === "undefined") {
        return;
    }

    const THREE = window.THREE;
    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const isMobileViewport = () => window.innerWidth < 768;

    function isLightMode() {
        return document.documentElement.getAttribute("data-theme") === "light";
    }

    function createStageRenderer(canvas, stageEl) {
        if (!canvas || !stageEl) return null;
        try {
            const renderer = new THREE.WebGLRenderer({
                canvas,
                alpha: true,
                antialias: window.innerWidth >= 640,
                powerPreference: "high-performance"
            });
            renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isMobileViewport() ? 1.5 : 2));
            return renderer;
        } catch (_) {
            stageEl.classList.add("webgl-fallback");
            return null;
        }
    }

    const activeScenes = [];

    function registerScene(sceneController) {
        if (!sceneController) return;
        activeScenes.push(sceneController);

        if ("IntersectionObserver" in window) {
            const obs = new IntersectionObserver(
                (entries) => {
                    entries.forEach((entry) => {
                        sceneController.visible = entry.isIntersecting;
                        if (entry.isIntersecting && prefersReducedMotion) {
                            sceneController.renderStatic();
                        }
                    });
                },
                { threshold: 0.04 }
            );
            obs.observe(sceneController.stageEl);
        } else {
            sceneController.visible = true;
        }
    }

    // =========================================================================
    // PALCO 1: HERO — NÚCLEO MULTICANAL + ARCOS 3D + CAMPO DE PARTÍCULAS
    // =========================================================================
    function initHeroScene() {
        const stageEl = document.getElementById("hero-3d-stage");
        const canvas = document.getElementById("hero-3d-canvas");
        const renderer = createStageRenderer(canvas, stageEl);
        if (!renderer) return null;

        const scene = new THREE.Scene();
        const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100);
        camera.position.set(0, 0.2, 7.3);

        const root = new THREE.Group();
        scene.add(root);

        const ambient = new THREE.AmbientLight(0xffffff, 0.9);
        scene.add(ambient);

        const keyLight = new THREE.DirectionalLight(0xf97316, 2.35);
        keyLight.position.set(4.5, 5.5, 6.5);
        scene.add(keyLight);

        const rimLight = new THREE.DirectionalLight(0x94a3b8, 1.4);
        rimLight.position.set(-5, -3.5, 4);
        scene.add(rimLight);

        const coreLight = new THREE.PointLight(0xf97316, 2.8, 11);
        root.add(coreLight);

        // Esfera central polida + casca geodésica
        const coreGeo = new THREE.IcosahedronGeometry(0.88, 3);
        const coreMat = new THREE.MeshStandardMaterial({
            color: 0x0f172a,
            metalness: 0.82,
            roughness: 0.2,
            emissive: 0xf97316,
            emissiveIntensity: 0.26
        });
        const coreMesh = new THREE.Mesh(coreGeo, coreMat);
        root.add(coreMesh);

        const shellGeo = new THREE.IcosahedronGeometry(1.14, 1);
        const shellMat = new THREE.MeshBasicMaterial({
            color: 0xf97316,
            wireframe: true,
            transparent: true,
            opacity: 0.26
        });
        const shellMesh = new THREE.Mesh(shellGeo, shellMat);
        root.add(shellMesh);

        // 3 Anéis giroscópicos
        const ringDefs = [
            { radius: 1.68, tube: 0.017, rx: 1.08, ry: 0.22, speed: 0.3, color: 0xf97316, opacity: 0.76 },
            { radius: 2.22, tube: 0.013, rx: 1.18, ry: -0.28, speed: -0.2, color: 0x64748b, opacity: 0.44 },
            { radius: 2.7, tube: 0.012, rx: 1.12, ry: 0.14, speed: 0.14, color: 0xfb923c, opacity: 0.35 }
        ];

        const rings = ringDefs.map((cfg) => {
            const geo = new THREE.TorusGeometry(cfg.radius, cfg.tube, 16, 112);
            const mat = new THREE.MeshStandardMaterial({
                color: cfg.color,
                metalness: 0.68,
                roughness: 0.26,
                transparent: true,
                opacity: cfg.opacity
            });
            const mesh = new THREE.Mesh(geo, mat);
            mesh.rotation.x = cfg.rx;
            mesh.rotation.y = cfg.ry;
            root.add(mesh);
            return { mesh, mat, cfg };
        });

        // Plano orbital dos 6 canais + Arcos Parabólicos 3D até o Núcleo
        const hubSystem = new THREE.Group();
        hubSystem.rotation.x = 0.92;
        hubSystem.rotation.z = -0.16;
        root.add(hubSystem);

        const satGeo = new THREE.SphereGeometry(0.095, 20, 20);
        const haloGeo = new THREE.RingGeometry(0.14, 0.19, 32);
        const pulseGeo = new THREE.SphereGeometry(0.048, 12, 12);

        const channelNodes = [];
        const orbitR = 2.22;

        for (let i = 0; i < 6; i++) {
            const angle = (i * Math.PI * 2) / 6;
            const sx = Math.cos(angle) * orbitR;
            const sy = Math.sin(angle) * orbitR;
            const satPos = new THREE.Vector3(sx, sy, 0);

            const satMat = new THREE.MeshStandardMaterial({
                color: 0xffffff,
                emissive: 0xf97316,
                emissiveIntensity: 0.85,
                metalness: 0.35,
                roughness: 0.2
            });
            const satMesh = new THREE.Mesh(satGeo, satMat);
            satMesh.position.copy(satPos);
            hubSystem.add(satMesh);

            const haloMat = new THREE.MeshBasicMaterial({
                color: 0xf97316,
                side: THREE.DoubleSide,
                transparent: true,
                opacity: 0.35
            });
            const haloMesh = new THREE.Mesh(haloGeo, haloMat);
            haloMesh.position.copy(satPos);
            hubSystem.add(haloMesh);

            // Curva parabólica 3D elevando-se no eixo Z entre o satélite e o núcleo (0,0,0)
            const midPoint = new THREE.Vector3(sx * 0.5, sy * 0.5, 0.72 + (i % 2) * 0.22);
            const curve = new THREE.QuadraticBezierCurve3(satPos, midPoint, new THREE.Vector3(0, 0, 0));
            const arcPoints = curve.getPoints(36);
            const arcGeo = new THREE.BufferGeometry().setFromPoints(arcPoints);
            const arcMat = new THREE.LineBasicMaterial({
                color: 0xf97316,
                transparent: true,
                opacity: 0.28
            });
            const arcLine = new THREE.Line(arcGeo, arcMat);
            hubSystem.add(arcLine);

            // Esfera de pulso viajando pela parábola 3D
            const pulseMat = new THREE.MeshBasicMaterial({
                color: 0xffedd5,
                transparent: true,
                opacity: 0.92
            });
            const pulseMesh = new THREE.Mesh(pulseGeo, pulseMat);
            hubSystem.add(pulseMesh);

            channelNodes.push({
                index: i,
                angle,
                satMesh,
                satMat,
                haloMesh,
                haloMat,
                arcMat,
                curve,
                pulseMesh,
                pulseOffset: i / 6,
                highlight: 0
            });
        }

        // Campo espacial minimalista de micro-partículas
        const particleCount = isMobileViewport() ? 64 : 135;
        const particlePositions = new Float32Array(particleCount * 3);
        for (let i = 0; i < particleCount; i++) {
            const r = 2.6 + Math.random() * 2.4;
            const theta = Math.random() * Math.PI * 2;
            const phi = Math.acos(2 * Math.random() - 1);
            particlePositions[i * 3] = r * Math.sin(phi) * Math.cos(theta);
            particlePositions[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta) * 0.75;
            particlePositions[i * 3 + 2] = r * Math.cos(phi) * 0.75;
        }
        const particlesGeo = new THREE.BufferGeometry();
        particlesGeo.setAttribute("position", new THREE.BufferAttribute(particlePositions, 3));
        const particlesMat = new THREE.PointsMaterial({
            color: 0xfb923c,
            size: isMobileViewport() ? 0.042 : 0.036,
            transparent: true,
            opacity: 0.55
        });
        const particleCloud = new THREE.Points(particlesGeo, particlesMat);
        root.add(particleCloud);

        // Onda de choque central (burst)
        const waveGeo = new THREE.RingGeometry(0.95, 1.05, 64);
        const waveMat = new THREE.MeshBasicMaterial({
            color: 0xf97316,
            side: THREE.DoubleSide,
            transparent: true,
            opacity: 0
        });
        const waveMesh = new THREE.Mesh(waveGeo, waveMat);
        waveMesh.rotation.x = 0.92;
        root.add(waveMesh);

        let burstIntensity = 0;
        let waveProgress = 0;
        let focusedChannel = -1;

        const pointerTarget = { x: 0, y: 0 };
        const pointerCurrent = { x: 0, y: 0 };

        stageEl.addEventListener("pointermove", (e) => {
            const rect = stageEl.getBoundingClientRect();
            if (!rect.width || !rect.height) return;
            pointerTarget.x = ((e.clientX - rect.left) / rect.width - 0.5) * 0.65;
            pointerTarget.y = ((e.clientY - rect.top) / rect.height - 0.5) * 0.48;
        });

        stageEl.addEventListener("pointerleave", () => {
            pointerTarget.x = 0;
            pointerTarget.y = 0;
        });

        window.stoppa3DBurst = function stoppa3DBurst(mode = "sale") {
            burstIntensity = 1.0;
            waveProgress = 0.01;
            waveMat.color.setHex(mode === "conflict" ? 0x10b981 : 0xf97316);
        };

        window.stoppa3DFocusChannel = function stoppa3DFocusChannel(channelIdx) {
            focusedChannel = typeof channelIdx === "number" ? channelIdx : -1;
            if (focusedChannel >= 0 && channelNodes[focusedChannel]) {
                channelNodes[focusedChannel].highlight = 1.0;
                const targetAngle = channelNodes[focusedChannel].angle;
                pointerTarget.x = Math.cos(targetAngle) * 0.28;
                pointerTarget.y = -Math.sin(targetAngle) * 0.18;
                burstIntensity = Math.max(burstIntensity, 0.55);
            }
        };

        function syncTheme() {
            const light = isLightMode();
            coreMat.color.setHex(light ? 0x1e293b : 0x0f172a);
            ambient.intensity = light ? 1.28 : 0.88;
            rings[1].mat.color.setHex(light ? 0x475569 : 0x94a3b8);
            particlesMat.color.setHex(light ? 0xea580c : 0xfb923c);
            particlesMat.opacity = light ? 0.42 : 0.58;
        }
        syncTheme();

        function resize() {
            const rect = stageEl.getBoundingClientRect();
            const w = Math.max(240, rect.width);
            const h = Math.max(220, rect.height);
            renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isMobileViewport() ? 1.5 : 2));
            renderer.setSize(w, h, false);
            camera.aspect = w / h;
            camera.position.z = w < 420 ? 8.3 : w < 640 ? 7.7 : 7.1;
            camera.updateProjectionMatrix();
        }
        resize();

        const tmpVec = new THREE.Vector3();

        function update(dt, elapsed) {
            pointerCurrent.x += (pointerTarget.x - pointerCurrent.x) * 0.06;
            pointerCurrent.y += (pointerTarget.y - pointerCurrent.y) * 0.06;

            root.rotation.y = pointerCurrent.x + Math.sin(elapsed * 0.34) * 0.14;
            root.rotation.x = pointerCurrent.y * 0.72 + Math.cos(elapsed * 0.26) * 0.08;

            const boost = 1 + burstIntensity * 2.3;
            coreMesh.rotation.y += dt * 0.3 * boost;
            shellMesh.rotation.y -= dt * 0.2 * boost;
            shellMesh.rotation.z += dt * 0.12;
            hubSystem.rotation.z += dt * 0.16 * boost;
            particleCloud.rotation.y += dt * 0.05;
            particleCloud.rotation.x = Math.sin(elapsed * 0.2) * 0.08;

            const coreScale = 1 + Math.sin(elapsed * 2.3) * 0.025 + burstIntensity * 0.075;
            coreMesh.scale.setScalar(coreScale);
            coreMat.emissiveIntensity = (isLightMode() ? 0.3 : 0.25) + burstIntensity * 0.6;

            rings.forEach((r) => {
                r.mesh.rotation.z += dt * r.cfg.speed * boost;
            });

            channelNodes.forEach((node) => {
                if (focusedChannel === node.index) {
                    node.highlight = Math.min(1, node.highlight + dt * 4);
                } else {
                    node.highlight = Math.max(0, node.highlight - dt * 1.8);
                }

                const s = 1 + node.highlight * 0.65;
                node.satMesh.scale.setScalar(s);
                node.haloMesh.scale.setScalar(1 + node.highlight * 0.8 + Math.sin(elapsed * 3 + node.index) * 0.08);
                node.haloMat.opacity = 0.3 + node.highlight * 0.55;
                node.arcMat.opacity = 0.24 + node.highlight * 0.62 + burstIntensity * 0.25;
                node.satMat.emissiveIntensity = 0.85 + node.highlight * 1.1;

                // Pulso viajando continuamente ao longo da parábola 3D até o núcleo
                const t = (elapsed * (0.48 + node.highlight * 0.45) + node.pulseOffset) % 1;
                node.curve.getPoint(t, tmpVec);
                node.pulseMesh.position.copy(tmpVec);
                node.pulseMesh.scale.setScalar(0.85 + node.highlight * 0.65);
            });

            if (waveProgress > 0) {
                waveProgress += dt * 1.65;
                waveMesh.scale.setScalar(1 + waveProgress * 1.9);
                waveMat.opacity = Math.max(0, (1 - waveProgress) * 0.68);
                if (waveProgress >= 1) {
                    waveProgress = 0;
                    waveMat.opacity = 0;
                }
            }

            burstIntensity = Math.max(0, burstIntensity - dt * 1.45);
            renderer.render(scene, camera);
        }

        return {
            stageEl,
            visible: true,
            resize,
            syncTheme,
            update,
            renderStatic() {
                update(0.016, 1.2);
            }
        };
    }

    // =========================================================================
    // PALCO 2: ESCUDO ATÔMICO 3D DA ÚLTIMA PEÇA (#shield-3d-stage)
    // =========================================================================
    function initShieldScene() {
        const stageEl = document.getElementById("shield-3d-stage");
        const canvas = document.getElementById("shield-3d-canvas");
        const renderer = createStageRenderer(canvas, stageEl);
        if (!renderer) return null;

        const scene = new THREE.Scene();
        const camera = new THREE.PerspectiveCamera(36, 2.2, 0.1, 80);
        camera.position.set(0, 0.85, 6.8);
        camera.lookAt(0, 0, 0);

        const ambient = new THREE.AmbientLight(0xffffff, 0.95);
        scene.add(ambient);

        const topLight = new THREE.DirectionalLight(0xf97316, 2.1);
        topLight.position.set(2, 5, 4);
        scene.add(topLight);

        const sideLight = new THREE.DirectionalLight(0x10b981, 1.4);
        sideLight.position.set(-4, 2, 3);
        scene.add(sideLight);

        const root = new THREE.Group();
        scene.add(root);

        // Cubo Central representando a ÚLTIMA UNIDADE FÍSICA no galpão
        const unitGeo = new THREE.BoxGeometry(0.68, 0.68, 0.68);
        const unitMat = new THREE.MeshStandardMaterial({
            color: 0xf97316,
            metalness: 0.55,
            roughness: 0.24,
            emissive: 0xf97316,
            emissiveIntensity: 0.25
        });
        const unitCube = new THREE.Mesh(unitGeo, unitMat);
        root.add(unitCube);

        // Escudo octogonal protetor (Trava de Banco de Dados)
        const shieldGeo = new THREE.OctahedronGeometry(1.18, 1);
        const shieldMat = new THREE.MeshBasicMaterial({
            color: 0x94a3b8,
            wireframe: true,
            transparent: true,
            opacity: 0.28
        });
        const shieldMesh = new THREE.Mesh(shieldGeo, shieldMat);
        root.add(shieldMesh);

        const guardRingGeo = new THREE.TorusGeometry(1.38, 0.02, 16, 96);
        const guardRingMat = new THREE.MeshStandardMaterial({
            color: 0x10b981,
            metalness: 0.6,
            roughness: 0.3,
            transparent: true,
            opacity: 0.65
        });
        const guardRing = new THREE.Mesh(guardRingGeo, guardRingMat);
        guardRing.rotation.x = 1.25;
        root.add(guardRing);

        // Dois trilhos laterais 3D (Esquerda = Pedido #99401 | Direita = Pedido #99402)
        function makeLaneLine(fromX, toX, colorHex) {
            const pts = [new THREE.Vector3(fromX, 0, 0), new THREE.Vector3(toX, 0, 0)];
            const g = new THREE.BufferGeometry().setFromPoints(pts);
            const m = new THREE.LineBasicMaterial({ color: colorHex, transparent: true, opacity: 0.35 });
            return { line: new THREE.Line(g, m), mat: m };
        }
        const laneLeft = makeLaneLine(-4.2, -1.25, 0x10b981);
        const laneRight = makeLaneLine(4.2, 1.25, 0xf97316);
        root.add(laneLeft.line);
        root.add(laneRight.line);

        // Projéteis dos 2 pedidos simultâneos
        const packetGeo = new THREE.SphereGeometry(0.16, 20, 20);
        const packetAMat = new THREE.MeshStandardMaterial({
            color: 0x10b981,
            emissive: 0x10b981,
            emissiveIntensity: 0.9,
            metalness: 0.3,
            roughness: 0.2
        });
        const packetBMat = new THREE.MeshStandardMaterial({
            color: 0xf97316,
            emissive: 0xf97316,
            emissiveIntensity: 0.9,
            metalness: 0.3,
            roughness: 0.2
        });
        const packetA = new THREE.Mesh(packetGeo, packetAMat);
        const packetB = new THREE.Mesh(packetGeo, packetBMat);
        packetA.position.set(-3.6, 0, 0);
        packetB.position.set(3.6, 0, 0);
        root.add(packetA);
        root.add(packetB);

        // Anel de impacto quando o 2º pedido bate no escudo e é bloqueado
        const blockWaveGeo = new THREE.RingGeometry(0.25, 0.34, 40);
        const blockWaveMat = new THREE.MeshBasicMaterial({
            color: 0xef4444,
            side: THREE.DoubleSide,
            transparent: true,
            opacity: 0
        });
        const blockWave = new THREE.Mesh(blockWaveGeo, blockWaveMat);
        blockWave.position.set(1.22, 0, 0);
        blockWave.rotation.y = Math.PI / 2;
        root.add(blockWave);

        // Estados: "idle" | "running" | "resolved"
        let simPhase = "idle";
        let phaseTimer = 0;

        window.stoppa3DTriggerRace = function stoppa3DTriggerRace() {
            simPhase = "running";
            phaseTimer = 0;
            packetA.visible = true;
            packetB.visible = true;
            packetBMat.color.setHex(0xf97316);
            packetBMat.emissive.setHex(0xf97316);
        };

        window.stoppa3DResetRace = function stoppa3DResetRace() {
            simPhase = "idle";
            phaseTimer = 0;
            unitCube.scale.setScalar(1);
            unitMat.color.setHex(0xf97316);
            unitMat.emissive.setHex(0xf97316);
            shieldMat.color.setHex(isLightMode() ? 0x475569 : 0x94a3b8);
            shieldMat.opacity = 0.28;
            guardRingMat.color.setHex(0x10b981);
            packetA.visible = true;
            packetB.visible = true;
            packetA.position.set(-3.6, 0, 0);
            packetB.position.set(3.6, 0, 0);
            packetBMat.color.setHex(0xf97316);
            packetBMat.emissive.setHex(0xf97316);
            blockWaveMat.opacity = 0;
        };

        function syncTheme() {
            const light = isLightMode();
            ambient.intensity = light ? 1.25 : 0.92;
            if (simPhase === "idle") {
                shieldMat.color.setHex(light ? 0x475569 : 0x94a3b8);
            }
        }
        syncTheme();

        function resize() {
            const rect = stageEl.getBoundingClientRect();
            const w = Math.max(240, rect.width);
            const h = Math.max(150, rect.height);
            renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isMobileViewport() ? 1.5 : 2));
            renderer.setSize(w, h, false);
            camera.aspect = w / h;
            camera.position.z = w < 480 ? 8.2 : 6.6;
            camera.updateProjectionMatrix();
        }
        resize();

        function update(dt, elapsed) {
            shieldMesh.rotation.y += dt * 0.35;
            shieldMesh.rotation.x = Math.sin(elapsed * 0.5) * 0.15;
            guardRing.rotation.z += dt * 0.45;
            unitCube.rotation.y += dt * 0.65;
            unitCube.rotation.x += dt * 0.32;

            if (simPhase === "idle") {
                unitCube.position.y = Math.sin(elapsed * 2.4) * 0.08;
                packetA.position.x = -3.5 + Math.sin(elapsed * 2.2) * 0.15;
                packetB.position.x = 3.5 - Math.sin(elapsed * 2.2) * 0.15;
            } else if (simPhase === "running") {
                phaseTimer += dt;
                const t = Math.min(1, phaseTimer / 0.55);

                // Pedido A entra até o núcleo e reserva a peça!
                packetA.position.x = -3.5 + 3.5 * t;

                if (t < 0.68) {
                    // Pedido B corre junto até bater na borda do escudo (x = 1.25)
                    const tb = t / 0.68;
                    packetB.position.x = 3.5 - (3.5 - 1.25) * tb;
                } else {
                    // Escudo fecha em vermelho/âmbar e rebate fisicamente o 2º pedido!
                    const tr = (t - 0.68) / 0.32;
                    packetBMat.color.setHex(0xef4444);
                    packetBMat.emissive.setHex(0xef4444);
                    packetB.position.x = 1.25 + tr * 1.45;
                    packetB.position.y = Math.sin(tr * Math.PI) * 0.35;

                    shieldMat.color.setHex(0x10b981);
                    shieldMat.opacity = 0.58;
                    blockWave.scale.setScalar(1 + tr * 3.2);
                    blockWaveMat.opacity = (1 - tr) * 0.85;
                }

                if (t >= 1) {
                    simPhase = "resolved";
                    packetA.visible = false;
                    packetB.position.y = 0;
                    // Unidade foi reservada com segurança (cubo vira contorno esmeralda / saldo 0 protegido)
                    unitCube.scale.setScalar(0.42);
                    unitMat.color.setHex(0x10b981);
                    unitMat.emissive.setHex(0x10b981);
                    blockWaveMat.opacity = 0;
                }
            } else if (simPhase === "resolved") {
                unitCube.position.y = Math.sin(elapsed * 2.0) * 0.05;
                packetB.position.x = 2.7 + Math.sin(elapsed * 3) * 0.05;
            }

            renderer.render(scene, camera);
        }

        return {
            stageEl,
            visible: false,
            resize,
            syncTheme,
            update,
            renderStatic() {
                update(0.016, 0.8);
            }
        };
    }

    // =========================================================================
    // PALCO 3: GALPÃO MODULAR 3x3 SINCRONIZADO AO SCROLL (#steps-3d-stage)
    // =========================================================================
    function initStepsScene() {
        const stageEl = document.getElementById("steps-3d-stage");
        const canvas = document.getElementById("steps-3d-canvas");
        const renderer = createStageRenderer(canvas, stageEl);
        if (!renderer) return null;

        const scene = new THREE.Scene();
        const camera = new THREE.PerspectiveCamera(35, 2.4, 0.1, 80);
        camera.position.set(0, 3.3, 6.6);
        camera.lookAt(0, -0.1, 0);

        const ambient = new THREE.AmbientLight(0xffffff, 0.95);
        scene.add(ambient);

        const keyLight = new THREE.DirectionalLight(0xf97316, 2.3);
        keyLight.position.set(5, 7, 5);
        scene.add(keyLight);

        const fillLight = new THREE.DirectionalLight(0x94a3b8, 1.3);
        fillLight.position.set(-5, 3, -3);
        scene.add(fillLight);

        const root = new THREE.Group();
        root.rotation.y = Math.PI / 4; // Perspectiva isométrica elegante
        scene.add(root);

        // Plataforma base minimalista
        const baseGeo = new THREE.BoxGeometry(3.6, 0.12, 3.6);
        const baseMat = new THREE.MeshStandardMaterial({
            color: 0x0f172a,
            metalness: 0.7,
            roughness: 0.32
        });
        const basePlate = new THREE.Mesh(baseGeo, baseMat);
        basePlate.position.y = -0.46;
        root.add(basePlate);

        // Grade de 9 cubos modulares (3x3) representando SKUs/Estoque
        const blocks = [];
        const boxGeo = new THREE.BoxGeometry(0.76, 0.56, 0.76);
        const spacing = 1.02;

        for (let gx = -1; gx <= 1; gx++) {
            for (let gz = -1; gz <= 1; gz++) {
                const isCenter = gx === 0 && gz === 0;
                const mat = new THREE.MeshStandardMaterial({
                    color: isCenter ? 0xf97316 : 0x1e293b,
                    metalness: 0.62,
                    roughness: 0.26,
                    emissive: isCenter ? 0xf97316 : 0x000000,
                    emissiveIntensity: isCenter ? 0.32 : 0
                });
                const mesh = new THREE.Mesh(boxGeo, mat);

                // Posição dispersa inicial (Etapa 0: antes de organizar catálogo)
                const scatterY = 0.75 + ((Math.abs(gx) + Math.abs(gz)) % 3) * 0.42;
                const scatterRot = (gx * 0.35 + gz * 0.25);

                root.add(mesh);
                blocks.push({
                    mesh,
                    mat,
                    gx,
                    gz,
                    isCenter,
                    targetX: gx * spacing,
                    targetZ: gz * spacing,
                    scatterX: gx * (spacing * 1.48),
                    scatterZ: gz * (spacing * 1.48),
                    scatterY,
                    scatterRot
                });
            }
        }

        // Anel de sincronização multicanal que desce e envolve o galpão na Etapa 2 & 3
        const syncHaloGeo = new THREE.TorusGeometry(2.45, 0.025, 16, 100);
        const syncHaloMat = new THREE.MeshStandardMaterial({
            color: 0xf97316,
            emissive: 0xf97316,
            emissiveIntensity: 0.5,
            transparent: true,
            opacity: 0
        });
        const syncHalo = new THREE.Mesh(syncHaloGeo, syncHaloMat);
        syncHalo.rotation.x = Math.PI / 2;
        root.add(syncHalo);

        let targetProgress = 0.25;
        let smoothProgress = 0.25;

        window.stoppa3DSetStepsProgress = function stoppa3DSetStepsProgress(val) {
            targetProgress = Math.max(0, Math.min(1, Number(val) || 0));
        };

        // Permite arrastar/mover mouse sobre o palco isométrico
        let hoverTiltX = 0;
        stageEl.addEventListener("pointermove", (e) => {
            const rect = stageEl.getBoundingClientRect();
            if (!rect.width) return;
            hoverTiltX = ((e.clientX - rect.left) / rect.width - 0.5) * 0.45;
        });
        stageEl.addEventListener("pointerleave", () => {
            hoverTiltX = 0;
        });

        function syncTheme() {
            const light = isLightMode();
            ambient.intensity = light ? 1.32 : 0.95;
            baseMat.color.setHex(light ? 0xcbd5e1 : 0x0f172a);
            blocks.forEach((b) => {
                if (!b.isCenter) {
                    b.mat.color.setHex(light ? 0x334155 : 0x1e293b);
                }
            });
        }
        syncTheme();

        function resize() {
            const rect = stageEl.getBoundingClientRect();
            const w = Math.max(240, rect.width);
            const h = Math.max(170, rect.height);
            renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isMobileViewport() ? 1.5 : 2));
            renderer.setSize(w, h, false);
            camera.aspect = w / h;
            camera.position.z = w < 520 ? 8.1 : 6.5;
            camera.updateProjectionMatrix();
        }
        resize();

        function update(dt, elapsed) {
            smoothProgress += (targetProgress - smoothProgress) * 0.07;

            // Fase 1 (0 -> 0.45): Blocos dispersos encaixam na grade 3x3
            const assembleT = Math.min(1, smoothProgress / 0.45);
            // Fase 2 (0.4 -> 0.75): Anel multicanal acende ao redor do galpão
            const connectT = Math.max(0, Math.min(1, (smoothProgress - 0.35) / 0.35));
            // Fase 3 (0.7 -> 1.0): Onda harmônica de automação em tempo real
            const autoT = Math.max(0, Math.min(1, (smoothProgress - 0.65) / 0.35));

            root.rotation.y = Math.PI / 4 + smoothProgress * 0.55 + hoverTiltX * 0.6 + Math.sin(elapsed * 0.35) * 0.06;

            blocks.forEach((b, idx) => {
                const easeA = 1 - Math.pow(1 - assembleT, 3);
                b.mesh.position.x = b.scatterX + (b.targetX - b.scatterX) * easeA;
                b.mesh.position.z = b.scatterZ + (b.targetZ - b.scatterZ) * easeA;

                const waveY = Math.sin(elapsed * 2.8 + idx * 0.55) * 0.12 * autoT;
                b.mesh.position.y = b.scatterY * (1 - easeA) + waveY;
                b.mesh.rotation.y = b.scatterRot * (1 - easeA);

                if (!b.isCenter) {
                    b.mat.emissive.setHex(0xf97316);
                    b.mat.emissiveIntensity = autoT * 0.16 * (0.5 + 0.5 * Math.sin(elapsed * 3 + idx));
                } else {
                    b.mat.emissiveIntensity = 0.32 + connectT * 0.35;
                }
            });

            syncHalo.position.y = 0.85 * (1 - connectT);
            syncHaloMat.opacity = connectT * 0.78;
            syncHalo.scale.setScalar(0.92 + connectT * 0.08 + Math.sin(elapsed * 2.2) * 0.015);

            renderer.render(scene, camera);
        }

        return {
            stageEl,
            visible: false,
            resize,
            syncTheme,
            update,
            renderStatic() {
                smoothProgress = 0.85;
                targetProgress = 0.85;
                update(0.016, 1.0);
            }
        };
    }

    // Inicializa os 3 palcos
    registerScene(initHeroScene());
    registerScene(initShieldScene());
    registerScene(initStepsScene());

    if (!activeScenes.length) return;

    // Sincroniza tema claro/escuro e resize em todas as cenas
    const themeObs = new MutationObserver(() => {
        activeScenes.forEach((sc) => {
            sc.syncTheme();
            if (prefersReducedMotion) sc.renderStatic();
        });
    });
    themeObs.observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["data-theme"]
    });

    window.addEventListener("resize", () => {
        activeScenes.forEach((sc) => {
            sc.resize();
            if (prefersReducedMotion) sc.renderStatic();
        });
    });

    if (prefersReducedMotion) {
        activeScenes.forEach((sc) => sc.renderStatic());
        return;
    }

    // Loop único compartilhado — só atualiza o palco visível na viewport!
    let prevNow = performance.now();
    function masterLoop(now) {
        requestAnimationFrame(masterLoop);
        const dt = Math.min(0.05, (now - prevNow) / 1000);
        prevNow = now;
        const elapsed = now * 0.001;

        for (let i = 0; i < activeScenes.length; i++) {
            if (activeScenes[i].visible) {
                activeScenes[i].update(dt, elapsed);
            }
        }
    }

    requestAnimationFrame(masterLoop);
});
