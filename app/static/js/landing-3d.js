/**
 * STOPPA CORE — Motor WebGL 3D Cinematográfico Multi-Palco (Three.js r128)
 * Pipeline PBR de Estúdio (PMREMGenerator + ACESFilmicToneMapping + sRGB),
 * Shader GLSL Fresnel atmosférico, Arcos TubeGeometry com cometas luminosos,
 * Textura Bokeh óptica, Raycaster 3D com Tooltip flutuante e Drag-to-Rotate 360° com inércia.
 *
 * Mantém um único loop requestAnimationFrame pausando palcos fora da tela (IntersectionObserver):
 *   1. #hero-3d-stage   -> Núcleo Giroscópico Pro + 6 Arcos Tubulares + Satélites + Raycaster HUD
 *   2. #shield-3d-stage -> Escudo Fresnel Duplo da Última Peça + Deflexão de Partículas 3D
 *   3. #steps-3d-stage  -> Galpão Modular 3x3 + Fibra Óptica Multicanal Sincronizada ao Scroll
 */
document.addEventListener("DOMContentLoaded", () => {
    if (typeof window.THREE === "undefined") {
        return;
    }

    const THREE = window.THREE;
    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const isMobileViewport = () => window.innerWidth < 768;
    const CHANNELS_DISPLAY = ["AliExpress", "Amazon", "Mercado Livre", "Shein", "Shopee", "TikTok Shop"];

    function isLightMode() {
        return document.documentElement.getAttribute("data-theme") === "light";
    }

    // =========================================================================
    // HELPERS COMPARTILHADOS DE RENDERIZAÇÃO & FÍSICA (ZERO DOWNLOAD EXTERNO)
    // =========================================================================
    function createSoftParticleTexture() {
        const c = document.createElement("canvas");
        c.width = 64;
        c.height = 64;
        const ctx = c.getContext("2d");
        const grad = ctx.createRadialGradient(32, 32, 2, 32, 32, 32);
        grad.addColorStop(0, "rgba(255, 255, 255, 1)");
        grad.addColorStop(0.28, "rgba(253, 186, 116, 0.92)");
        grad.addColorStop(0.62, "rgba(249, 115, 22, 0.35)");
        grad.addColorStop(1, "rgba(249, 115, 22, 0)");
        ctx.fillStyle = grad;
        ctx.fillRect(0, 0, 64, 64);
        const tex = new THREE.CanvasTexture(c);
        tex.needsUpdate = true;
        return tex;
    }

    const softBokehTexture = createSoftParticleTexture();

    function buildStudioEnvMap(renderer) {
        try {
            const pmrem = new THREE.PMREMGenerator(renderer);
            pmrem.compileEquirectangularShader();
            const envScene = new THREE.Scene();
            envScene.background = new THREE.Color(0x090f1d);

            const panelGeo = new THREE.PlaneGeometry(8, 8);
            const topMat = new THREE.MeshBasicMaterial({ color: 0xf8fafc, side: THREE.DoubleSide });
            const topPanel = new THREE.Mesh(panelGeo, topMat);
            topPanel.position.set(0, 6, 0);
            topPanel.rotation.x = Math.PI / 2;
            envScene.add(topPanel);

            const warmMat = new THREE.MeshBasicMaterial({ color: 0xf97316, side: THREE.DoubleSide });
            const warmPanel = new THREE.Mesh(panelGeo, warmMat);
            warmPanel.position.set(6, 1.5, 2);
            warmPanel.rotation.y = -Math.PI / 2;
            envScene.add(warmPanel);

            const coolMat = new THREE.MeshBasicMaterial({ color: 0x38bdf8, side: THREE.DoubleSide });
            const coolPanel = new THREE.Mesh(panelGeo, coolMat);
            coolPanel.position.set(-6, -1, 2);
            coolPanel.rotation.y = Math.PI / 2;
            envScene.add(coolPanel);

            const rt = pmrem.fromScene(envScene, 0.04);
            panelGeo.dispose();
            topMat.dispose();
            warmMat.dispose();
            coolMat.dispose();
            pmrem.dispose();
            return rt.texture;
        } catch (_) {
            return null;
        }
    }

    function createFresnelMaterial(hexColor, power = 2.6, opacity = 0.65) {
        return new THREE.ShaderMaterial({
            uniforms: {
                uColor: { value: new THREE.Color(hexColor) },
                uPower: { value: power },
                uOpacity: { value: opacity },
                uPulse: { value: 1.0 }
            },
            vertexShader: `
                varying vec3 vNormalW;
                varying vec3 vViewDirW;
                void main() {
                    vec4 worldPos = modelMatrix * vec4(position, 1.0);
                    vNormalW = normalize(mat3(modelMatrix) * normal);
                    vViewDirW = normalize(cameraPosition - worldPos.xyz);
                    gl_Position = projectionMatrix * viewMatrix * worldPos;
                }
            `,
            fragmentShader: `
                uniform vec3 uColor;
                uniform float uPower;
                uniform float uOpacity;
                uniform float uPulse;
                varying vec3 vNormalW;
                varying vec3 vViewDirW;
                void main() {
                    float ndotv = clamp(abs(dot(normalize(vNormalW), normalize(vViewDirW))), 0.0, 1.0);
                    float fresnel = pow(1.0 - ndotv, uPower);
                    gl_FragColor = vec4(uColor, clamp(fresnel * uOpacity * uPulse, 0.0, 1.0));
                }
            `,
            transparent: true,
            depthWrite: false,
            blending: THREE.AdditiveBlending
        });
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
            renderer.outputEncoding = THREE.sRGBEncoding;
            renderer.toneMapping = THREE.ACESFilmicToneMapping;
            renderer.toneMappingExposure = 1.18;
            return renderer;
        } catch (_) {
            stageEl.classList.add("webgl-fallback");
            return null;
        }
    }

    function attachDragInertia(stageEl, options = {}) {
        const state = {
            dragging: false,
            moved: false,
            lastX: 0,
            lastY: 0,
            dragRotY: 0,
            dragRotX: 0,
            velY: 0,
            velX: 0,
            hoverX: 0,
            hoverY: 0,
            smoothHoverX: 0,
            smoothHoverY: 0
        };
        const minX = typeof options.minX === "number" ? options.minX : -0.68;
        const maxX = typeof options.maxX === "number" ? options.maxX : 0.68;
        const allowX = options.allowX !== false;

        stageEl.addEventListener("pointerdown", (e) => {
            if (e.button !== 0 && e.pointerType === "mouse") return;
            state.dragging = true;
            state.moved = false;
            state.lastX = e.clientX;
            state.lastY = e.clientY;
            state.velX = 0;
            state.velY = 0;
            if (typeof stageEl.setPointerCapture === "function") {
                try {
                    stageEl.setPointerCapture(e.pointerId);
                } catch (_) {}
            }
        });

        stageEl.addEventListener("pointermove", (e) => {
            const rect = stageEl.getBoundingClientRect();
            if (rect.width && rect.height) {
                state.hoverX = ((e.clientX - rect.left) / rect.width - 0.5) * 0.45;
                state.hoverY = ((e.clientY - rect.top) / rect.height - 0.5) * 0.34;
            }
            if (!state.dragging) return;
            const dx = e.clientX - state.lastX;
            const dy = e.clientY - state.lastY;
            if (Math.abs(dx) > 2 || Math.abs(dy) > 2) state.moved = true;
            state.lastX = e.clientX;
            state.lastY = e.clientY;

            const rotStepY = dx * 0.0085;
            const rotStepX = allowX ? dy * 0.006 : 0;
            state.dragRotY += rotStepY;
            state.dragRotX = Math.max(minX, Math.min(maxX, state.dragRotX + rotStepX));
            state.velY = rotStepY;
            state.velX = rotStepX;
        });

        function endDrag() {
            state.dragging = false;
        }
        stageEl.addEventListener("pointerup", endDrag);
        stageEl.addEventListener("pointercancel", endDrag);
        stageEl.addEventListener("pointerleave", () => {
            state.dragging = false;
            state.hoverX = 0;
            state.hoverY = 0;
        });

        stageEl.addEventListener("dblclick", () => {
            state.dragRotY = 0;
            state.dragRotX = 0;
            state.velY = 0.06;
            state.velX = 0;
            if (typeof options.onReset === "function") options.onReset();
        });

        state.step = () => {
            if (!state.dragging) {
                state.dragRotY += state.velY;
                if (allowX) {
                    state.dragRotX = Math.max(minX, Math.min(maxX, state.dragRotX + state.velX));
                }
                state.velY *= 0.93;
                state.velX *= 0.92;
            }
            state.smoothHoverX += (state.hoverX - state.smoothHoverX) * 0.07;
            state.smoothHoverY += (state.hoverY - state.smoothHoverY) * 0.07;
        };
        return state;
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
    // PALCO 1: HERO — NÚCLEO GIROSCÓPICO PBR + FRESNEL + ARCOS 3D + RAYCASTER
    // =========================================================================
    function initHeroScene() {
        const stageEl = document.getElementById("hero-3d-stage");
        const canvas = document.getElementById("hero-3d-canvas");
        const tooltipEl = document.getElementById("hero-3d-tooltip");
        const renderer = createStageRenderer(canvas, stageEl);
        if (!renderer) return null;

        const scene = new THREE.Scene();
        const envMap = buildStudioEnvMap(renderer);
        if (envMap) scene.environment = envMap;

        const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100);
        camera.position.set(0, 0.22, 7.2);

        const root = new THREE.Group();
        scene.add(root);

        const ambient = new THREE.AmbientLight(0xffffff, 0.72);
        scene.add(ambient);

        const keyLight = new THREE.DirectionalLight(0xf97316, 2.2);
        keyLight.position.set(4.5, 5.5, 6.5);
        scene.add(keyLight);

        const rimLight = new THREE.DirectionalLight(0x38bdf8, 1.15);
        rimLight.position.set(-5.5, -3.5, 4);
        scene.add(rimLight);

        const coreLight = new THREE.PointLight(0xf97316, 2.6, 11);
        root.add(coreLight);

        // 1. Núcleo Triplo: Esfera Incandescente + Icosaedro Metálico + Halo Fresnel GLSL + Casca
        const innerCoreMat = new THREE.MeshBasicMaterial({ color: 0xfb923c });
        const innerCore = new THREE.Mesh(new THREE.SphereGeometry(0.42, 24, 24), innerCoreMat);
        root.add(innerCore);

        const coreGeo = new THREE.IcosahedronGeometry(0.86, 3);
        const coreMat = new THREE.MeshStandardMaterial({
            color: 0x0f172a,
            metalness: 0.88,
            roughness: 0.18,
            emissive: 0xf97316,
            emissiveIntensity: 0.22
        });
        const coreMesh = new THREE.Mesh(coreGeo, coreMat);
        root.add(coreMesh);

        const fresnelMat = createFresnelMaterial(0xf97316, 2.35, 0.78);
        const fresnelSphere = new THREE.Mesh(new THREE.SphereGeometry(1.04, 36, 36), fresnelMat);
        root.add(fresnelSphere);

        const shellGeo = new THREE.IcosahedronGeometry(1.18, 1);
        const shellMat = new THREE.MeshBasicMaterial({
            color: 0xf97316,
            wireframe: true,
            transparent: true,
            opacity: 0.22
        });
        const shellMesh = new THREE.Mesh(shellGeo, shellMat);
        root.add(shellMesh);

        // 2. Base Polar 3D de Telemetria
        const telemetryGroup = new THREE.Group();
        telemetryGroup.position.y = -1.68;
        telemetryGroup.rotation.x = Math.PI / 2;
        root.add(telemetryGroup);

        const baseRingInnerMat = new THREE.MeshBasicMaterial({
            color: 0xf97316,
            side: THREE.DoubleSide,
            transparent: true,
            opacity: 0.22
        });
        telemetryGroup.add(new THREE.Mesh(new THREE.RingGeometry(1.45, 1.48, 72), baseRingInnerMat));

        const baseRingOuterMat = new THREE.MeshBasicMaterial({
            color: 0x64748b,
            side: THREE.DoubleSide,
            transparent: true,
            opacity: 0.18
        });
        telemetryGroup.add(new THREE.Mesh(new THREE.RingGeometry(2.15, 2.18, 84), baseRingOuterMat));

        // 3. Anéis Giroscópicos Metálicos
        const ringDefs = [
            { radius: 1.68, tube: 0.022, rx: 1.08, ry: 0.22, speed: 0.28, color: 0xf97316, opacity: 0.84 },
            { radius: 2.22, tube: 0.016, rx: 1.18, ry: -0.28, speed: -0.2, color: 0x64748b, opacity: 0.5 },
            { radius: 2.68, tube: 0.014, rx: 1.12, ry: 0.14, speed: 0.14, color: 0xfb923c, opacity: 0.38 }
        ];
        const rings = ringDefs.map((cfg) => {
            const geo = new THREE.TorusGeometry(cfg.radius, cfg.tube, 18, 120);
            const mat = new THREE.MeshStandardMaterial({
                color: cfg.color,
                metalness: 0.82,
                roughness: 0.22,
                transparent: true,
                opacity: cfg.opacity
            });
            const mesh = new THREE.Mesh(geo, mat);
            mesh.rotation.x = cfg.rx;
            mesh.rotation.y = cfg.ry;
            root.add(mesh);
            return { mesh, mat, cfg };
        });

        // 4. Plano Orbital dos 6 Canais + Tubos Ópticos Curvos + Cometas Duplos
        const hubSystem = new THREE.Group();
        hubSystem.rotation.x = 0.92;
        hubSystem.rotation.z = -0.16;
        root.add(hubSystem);

        const satGeo = new THREE.SphereGeometry(0.11, 22, 22);
        const haloGeo = new THREE.RingGeometry(0.16, 0.22, 32);
        const cometCoreGeo = new THREE.SphereGeometry(0.052, 12, 12);
        const cometAuraGeo = new THREE.SphereGeometry(0.095, 12, 12);

        const channelNodes = [];
        const rayTargets = [];
        const orbitR = 2.22;

        for (let i = 0; i < 6; i++) {
            const angle = (i * Math.PI * 2) / 6;
            const sx = Math.cos(angle) * orbitR;
            const sy = Math.sin(angle) * orbitR;
            const satPos = new THREE.Vector3(sx, sy, 0);

            const satMat = new THREE.MeshStandardMaterial({
                color: 0xffffff,
                emissive: 0xf97316,
                emissiveIntensity: 0.95,
                metalness: 0.45,
                roughness: 0.18
            });
            const satMesh = new THREE.Mesh(satGeo, satMat);
            satMesh.position.copy(satPos);
            satMesh.userData.channelIndex = i;
            hubSystem.add(satMesh);
            rayTargets.push(satMesh);

            const haloMat = new THREE.MeshBasicMaterial({
                color: 0xf97316,
                side: THREE.DoubleSide,
                transparent: true,
                opacity: 0.4
            });
            const haloMesh = new THREE.Mesh(haloGeo, haloMat);
            haloMesh.position.copy(satPos);
            hubSystem.add(haloMesh);

            const midPoint = new THREE.Vector3(sx * 0.5, sy * 0.5, 0.78 + (i % 2) * 0.24);
            const curve = new THREE.QuadraticBezierCurve3(satPos, midPoint, new THREE.Vector3(0, 0, 0));
            const tubeGeo = new THREE.TubeGeometry(curve, 36, 0.016, 8, false);
            const tubeMat = new THREE.MeshStandardMaterial({
                color: 0xf97316,
                emissive: 0xf97316,
                emissiveIntensity: 0.35,
                transparent: true,
                opacity: 0.34,
                roughness: 0.3
            });
            hubSystem.add(new THREE.Mesh(tubeGeo, tubeMat));

            const cometGroup = new THREE.Group();
            const cometCore = new THREE.Mesh(
                cometCoreGeo,
                new THREE.MeshBasicMaterial({ color: 0xffedd5 })
            );
            const cometAura = new THREE.Mesh(
                cometAuraGeo,
                new THREE.MeshBasicMaterial({ color: 0xf97316, transparent: true, opacity: 0.38 })
            );
            cometGroup.add(cometCore);
            cometGroup.add(cometAura);
            hubSystem.add(cometGroup);

            channelNodes.push({
                index: i,
                name: CHANNELS_DISPLAY[i],
                angle,
                satMesh,
                satMat,
                haloMesh,
                haloMat,
                tubeMat,
                curve,
                cometGroup,
                pulseOffset: i / 6,
                highlight: 0
            });
        }

        // 5. Campo Espacial de Partículas Bokeh
        const particleCount = isMobileViewport() ? 65 : 140;
        const particlePositions = new Float32Array(particleCount * 3);
        for (let i = 0; i < particleCount; i++) {
            const r = 2.55 + Math.random() * 2.5;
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
            map: softBokehTexture,
            size: isMobileViewport() ? 0.12 : 0.095,
            transparent: true,
            opacity: 0.78,
            depthWrite: false,
            blending: THREE.AdditiveBlending
        });
        const particleCloud = new THREE.Points(particlesGeo, particlesMat);
        root.add(particleCloud);

        // 6. Onda de Choque Central (burst)
        const waveMat = new THREE.MeshBasicMaterial({
            color: 0xf97316,
            side: THREE.DoubleSide,
            transparent: true,
            opacity: 0
        });
        const waveMesh = new THREE.Mesh(new THREE.RingGeometry(0.95, 1.07, 64), waveMat);
        waveMesh.rotation.x = 0.92;
        root.add(waveMesh);

        let burstIntensity = 0;
        let waveProgress = 0;
        let focusedChannel = -1;
        let hoveredChannel = -1;

        const drag = attachDragInertia(stageEl, {
            onReset: () => {
                burstIntensity = Math.max(burstIntensity, 0.75);
                waveProgress = 0.01;
            }
        });

        // Raycaster 3D para detectar satélites sob o ponteiro e exibir Tooltip HUD
        const raycaster = new THREE.Raycaster();
        const pointerNDC = new THREE.Vector2(-99, -99);
        const stageButtons = document.querySelectorAll("[data-stage-channel]");

        stageEl.addEventListener("pointermove", (e) => {
            const rect = stageEl.getBoundingClientRect();
            if (!rect.width || !rect.height) return;
            pointerNDC.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
            pointerNDC.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
        });

        stageEl.addEventListener("pointerleave", () => {
            pointerNDC.set(-99, -99);
            hoveredChannel = -1;
            stageEl.style.cursor = "grab";
            if (tooltipEl) tooltipEl.hidden = true;
            stageButtons.forEach((b) => b.classList.remove("is-focused"));
        });

        window.stoppa3DBurst = function stoppa3DBurst(mode = "sale") {
            burstIntensity = 1.0;
            waveProgress = 0.01;
            const hex = mode === "conflict" ? 0x10b981 : 0xf97316;
            waveMat.color.setHex(hex);
            fresnelMat.uniforms.uColor.value.setHex(hex);
        };

        window.stoppa3DFocusChannel = function stoppa3DFocusChannel(channelIdx) {
            focusedChannel = typeof channelIdx === "number" ? channelIdx : -1;
            if (focusedChannel >= 0 && channelNodes[focusedChannel]) {
                channelNodes[focusedChannel].highlight = 1.0;
                burstIntensity = Math.max(burstIntensity, 0.55);
                fresnelMat.uniforms.uColor.value.setHex(0xf97316);
            }
        };

        function syncTheme() {
            const light = isLightMode();
            renderer.toneMappingExposure = light ? 1.08 : 1.18;
            ambient.intensity = light ? 1.05 : 0.72;
            coreMat.color.setHex(light ? 0x1e293b : 0x0f172a);
            rings[1].mat.color.setHex(light ? 0x475569 : 0x94a3b8);
            fresnelMat.blending = light ? THREE.NormalBlending : THREE.AdditiveBlending;
            fresnelMat.uniforms.uOpacity.value = light ? 0.55 : 0.78;
            particlesMat.blending = light ? THREE.NormalBlending : THREE.AdditiveBlending;
            particlesMat.opacity = light ? 0.65 : 0.82;
        }
        syncTheme();

        function resize() {
            const rect = stageEl.getBoundingClientRect();
            const w = Math.max(240, rect.width);
            const h = Math.max(220, rect.height);
            renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isMobileViewport() ? 1.5 : 2));
            renderer.setSize(w, h, false);
            camera.aspect = w / h;
            camera.position.z = w < 420 ? 8.3 : w < 640 ? 7.7 : 7.05;
            camera.updateProjectionMatrix();
        }
        resize();

        const tmpVec = new THREE.Vector3();
        const projVec = new THREE.Vector3();

        function update(dt, elapsed) {
            drag.step();

            root.rotation.y = drag.dragRotY + drag.smoothHoverX + Math.sin(elapsed * 0.34) * 0.14;
            root.rotation.x = drag.dragRotX + drag.smoothHoverY * 0.72 + Math.cos(elapsed * 0.26) * 0.08;

            const boost = 1 + burstIntensity * 2.3;
            coreMesh.rotation.y += dt * 0.3 * boost;
            shellMesh.rotation.y -= dt * 0.2 * boost;
            shellMesh.rotation.z += dt * 0.12;
            hubSystem.rotation.z += dt * 0.15 * boost;
            telemetryGroup.rotation.z -= dt * 0.08;
            particleCloud.rotation.y += dt * 0.05;
            particleCloud.rotation.x = Math.sin(elapsed * 0.2) * 0.08;

            const coreScale = 1 + Math.sin(elapsed * 2.3) * 0.025 + burstIntensity * 0.08;
            coreMesh.scale.setScalar(coreScale);
            innerCore.scale.setScalar(1 + Math.sin(elapsed * 4.2) * 0.05 + burstIntensity * 0.14);
            fresnelSphere.scale.setScalar(1 + Math.sin(elapsed * 2.3) * 0.03 + burstIntensity * 0.1);
            fresnelMat.uniforms.uPulse.value = 1 + Math.sin(elapsed * 2.8) * 0.12 + burstIntensity * 0.65;
            coreMat.emissiveIntensity = (isLightMode() ? 0.26 : 0.22) + burstIntensity * 0.55;

            rings.forEach((r) => {
                r.mesh.rotation.z += dt * r.cfg.speed * boost;
            });

            // Raycasting nos 6 satélites apenas quando ponteiro dentro do viewport e sem arrastar
            if (!drag.dragging && pointerNDC.x > -1.1 && pointerNDC.x < 1.1) {
                raycaster.setFromCamera(pointerNDC, camera);
                const hits = raycaster.intersectObjects(rayTargets, false);
                if (hits.length > 0) {
                    const hitIdx = hits[0].object.userData.channelIndex;
                    if (hoveredChannel !== hitIdx) {
                        hoveredChannel = hitIdx;
                        stageButtons.forEach((b, bi) => b.classList.toggle("is-focused", bi === hitIdx));
                    }
                    stageEl.style.cursor = "pointer";
                } else {
                    if (hoveredChannel !== -1) {
                        hoveredChannel = -1;
                        stageButtons.forEach((b) => b.classList.remove("is-focused"));
                    }
                    stageEl.style.cursor = "grab";
                }
            } else if (drag.dragging) {
                stageEl.style.cursor = "grabbing";
            }

            const activeIdx = hoveredChannel >= 0 ? hoveredChannel : focusedChannel;

            channelNodes.forEach((node) => {
                if (activeIdx === node.index) {
                    node.highlight = Math.min(1, node.highlight + dt * 4.5);
                } else {
                    node.highlight = Math.max(0, node.highlight - dt * 1.8);
                }

                node.satMesh.scale.setScalar(1 + node.highlight * 0.7);
                node.haloMesh.scale.setScalar(1 + node.highlight * 0.9 + Math.sin(elapsed * 3 + node.index) * 0.08);
                node.haloMat.opacity = 0.34 + node.highlight * 0.55;
                node.tubeMat.opacity = 0.28 + node.highlight * 0.6 + burstIntensity * 0.24;
                node.tubeMat.emissiveIntensity = 0.32 + node.highlight * 0.95 + burstIntensity * 0.45;
                node.satMat.emissiveIntensity = 0.9 + node.highlight * 1.15;

                const t = (elapsed * (0.48 + node.highlight * 0.45) + node.pulseOffset) % 1;
                node.curve.getPoint(t, tmpVec);
                node.cometGroup.position.copy(tmpVec);
                node.cometGroup.scale.setScalar(0.85 + node.highlight * 0.7);
            });

            // Atualiza posição 2D do Tooltip HUD sobre o satélite destacado em 3D
            if (tooltipEl) {
                if (hoveredChannel >= 0 && channelNodes[hoveredChannel]) {
                    const node = channelNodes[hoveredChannel];
                    node.satMesh.getWorldPosition(projVec);
                    projVec.project(camera);
                    const px = (projVec.x * 0.5 + 0.5) * stageEl.clientWidth;
                    const py = (-projVec.y * 0.5 + 0.5) * stageEl.clientHeight;
                    tooltipEl.style.left = `${Math.max(54, Math.min(stageEl.clientWidth - 54, px)).toFixed(1)}px`;
                    tooltipEl.style.top = `${Math.max(32, Math.min(stageEl.clientHeight - 16, py)).toFixed(1)}px`;
                    tooltipEl.textContent = `${node.name} · Sincronizado`;
                    tooltipEl.hidden = false;
                } else {
                    tooltipEl.hidden = true;
                }
            }

            if (waveProgress > 0) {
                waveProgress += dt * 1.65;
                waveMesh.scale.setScalar(1 + waveProgress * 1.95);
                waveMat.opacity = Math.max(0, (1 - waveProgress) * 0.7);
                if (waveProgress >= 1) {
                    waveProgress = 0;
                    waveMat.opacity = 0;
                    fresnelMat.uniforms.uColor.value.setHex(0xf97316);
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
    // PALCO 2: ESCUDO FRESNEL 3D DA ÚLTIMA PEÇA + PARTÍCULAS DE DEFLEXÃO
    // =========================================================================
    function initShieldScene() {
        const stageEl = document.getElementById("shield-3d-stage");
        const canvas = document.getElementById("shield-3d-canvas");
        const renderer = createStageRenderer(canvas, stageEl);
        if (!renderer) return null;

        const scene = new THREE.Scene();
        const envMap = buildStudioEnvMap(renderer);
        if (envMap) scene.environment = envMap;

        const camera = new THREE.PerspectiveCamera(36, 2.2, 0.1, 80);
        camera.position.set(0, 0.9, 6.8);
        camera.lookAt(0, 0, 0);

        const ambient = new THREE.AmbientLight(0xffffff, 0.78);
        scene.add(ambient);

        const topLight = new THREE.DirectionalLight(0xf97316, 2.2);
        topLight.position.set(2, 5, 4);
        scene.add(topLight);

        const sideLight = new THREE.DirectionalLight(0x10b981, 1.45);
        sideLight.position.set(-4, 2, 3);
        scene.add(sideLight);

        const root = new THREE.Group();
        scene.add(root);

        // Pedestal magnético inferior com 2 anéis
        const pedMat = new THREE.MeshStandardMaterial({
            color: 0x0f172a,
            metalness: 0.78,
            roughness: 0.28
        });
        const pedestal = new THREE.Mesh(new THREE.CylinderGeometry(1.15, 1.32, 0.1, 36), pedMat);
        pedestal.position.y = -0.92;
        root.add(pedestal);

        // Cubo central (Última unidade física)
        const unitMat = new THREE.MeshStandardMaterial({
            color: 0xf97316,
            metalness: 0.65,
            roughness: 0.2,
            emissive: 0xf97316,
            emissiveIntensity: 0.28
        });
        const unitCube = new THREE.Mesh(new THREE.BoxGeometry(0.66, 0.66, 0.66), unitMat);
        root.add(unitCube);

        // Cúpula Fresnel GLSL + Casca geodésica do escudo
        const shieldFresnelMat = createFresnelMaterial(0x10b981, 2.2, 0.55);
        const shieldDome = new THREE.Mesh(new THREE.SphereGeometry(1.16, 32, 32), shieldFresnelMat);
        root.add(shieldDome);

        const shieldWireMat = new THREE.MeshBasicMaterial({
            color: 0x94a3b8,
            wireframe: true,
            transparent: true,
            opacity: 0.24
        });
        const shieldWire = new THREE.Mesh(new THREE.OctahedronGeometry(1.22, 1), shieldWireMat);
        root.add(shieldWire);

        const guardRingMat = new THREE.MeshStandardMaterial({
            color: 0x10b981,
            metalness: 0.75,
            roughness: 0.25,
            transparent: true,
            opacity: 0.7
        });
        const guardRing = new THREE.Mesh(new THREE.TorusGeometry(1.42, 0.022, 16, 96), guardRingMat);
        guardRing.rotation.x = 1.25;
        root.add(guardRing);

        // Trilhos tubulares 3D (Esquerda = #99401 | Direita = #99402)
        function makeTubeTrack(fromX, toX, colorHex) {
            const curve = new THREE.LineCurve3(new THREE.Vector3(fromX, 0, 0), new THREE.Vector3(toX, 0, 0));
            const g = new THREE.TubeGeometry(curve, 12, 0.018, 8, false);
            const m = new THREE.MeshStandardMaterial({
                color: colorHex,
                emissive: colorHex,
                emissiveIntensity: 0.35,
                transparent: true,
                opacity: 0.4
            });
            return new THREE.Mesh(g, m);
        }
        root.add(makeTubeTrack(-4.2, -1.25, 0x10b981));
        root.add(makeTubeTrack(4.2, 1.25, 0xf97316));

        // Projéteis luminosos com halo
        const packetAMat = new THREE.MeshStandardMaterial({
            color: 0x10b981,
            emissive: 0x10b981,
            emissiveIntensity: 0.95,
            metalness: 0.3,
            roughness: 0.2
        });
        const packetBMat = new THREE.MeshStandardMaterial({
            color: 0xf97316,
            emissive: 0xf97316,
            emissiveIntensity: 0.95,
            metalness: 0.3,
            roughness: 0.2
        });
        const packetA = new THREE.Mesh(new THREE.SphereGeometry(0.16, 20, 20), packetAMat);
        const packetB = new THREE.Mesh(new THREE.SphereGeometry(0.16, 20, 20), packetBMat);
        packetA.position.set(-3.6, 0, 0);
        packetB.position.set(3.6, 0, 0);
        root.add(packetA);
        root.add(packetB);

        // Duas ondas de impacto no ponto da colisão
        const blockWaveMat = new THREE.MeshBasicMaterial({
            color: 0xef4444,
            side: THREE.DoubleSide,
            transparent: true,
            opacity: 0
        });
        const blockWave = new THREE.Mesh(new THREE.RingGeometry(0.24, 0.34, 40), blockWaveMat);
        blockWave.position.set(1.22, 0, 0);
        blockWave.rotation.y = Math.PI / 2;
        root.add(blockWave);

        // 18 Partículas 3D de deflexão na colisão
        const sparkCount = 18;
        const sparks = [];
        const sparkGeo = new THREE.SphereGeometry(0.045, 8, 8);
        for (let i = 0; i < sparkCount; i++) {
            const sm = new THREE.MeshBasicMaterial({
                color: i % 2 === 0 ? 0xef4444 : 0xfb923c,
                transparent: true,
                opacity: 0
            });
            const mesh = new THREE.Mesh(sparkGeo, sm);
            mesh.visible = false;
            root.add(mesh);
            sparks.push({
                mesh,
                mat: sm,
                vx: 0,
                vy: 0,
                vz: 0,
                life: 0
            });
        }

        function spawnDeflectionSparks() {
            sparks.forEach((s) => {
                s.mesh.visible = true;
                s.mesh.position.set(1.22, 0, 0);
                s.vx = 1.4 + Math.random() * 2.2;
                s.vy = (Math.random() - 0.5) * 3.0;
                s.vz = (Math.random() - 0.5) * 2.6;
                s.life = 1.0;
                s.mat.opacity = 0.95;
            });
        }

        let simPhase = "idle";
        let phaseTimer = 0;
        let sparked = false;

        const drag = attachDragInertia(stageEl, { minX: -0.35, maxX: 0.35 });

        window.stoppa3DTriggerRace = function stoppa3DTriggerRace() {
            simPhase = "running";
            phaseTimer = 0;
            sparked = false;
            packetA.visible = true;
            packetB.visible = true;
            packetBMat.color.setHex(0xf97316);
            packetBMat.emissive.setHex(0xf97316);
        };

        window.stoppa3DResetRace = function stoppa3DResetRace() {
            simPhase = "idle";
            phaseTimer = 0;
            sparked = false;
            unitCube.scale.setScalar(1);
            unitMat.color.setHex(0xf97316);
            unitMat.emissive.setHex(0xf97316);
            shieldWireMat.color.setHex(isLightMode() ? 0x475569 : 0x94a3b8);
            shieldWireMat.opacity = 0.24;
            shieldFresnelMat.uniforms.uColor.value.setHex(0x10b981);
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
            renderer.toneMappingExposure = light ? 1.08 : 1.18;
            ambient.intensity = light ? 1.1 : 0.78;
            pedMat.color.setHex(light ? 0xcbd5e1 : 0x0f172a);
            shieldFresnelMat.blending = light ? THREE.NormalBlending : THREE.AdditiveBlending;
            if (simPhase === "idle") {
                shieldWireMat.color.setHex(light ? 0x475569 : 0x94a3b8);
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
            camera.position.z = w < 480 ? 8.3 : 6.7;
            camera.updateProjectionMatrix();
        }
        resize();

        function update(dt, elapsed) {
            drag.step();
            root.rotation.y = drag.dragRotY * 0.65 + drag.smoothHoverX * 0.35;
            root.rotation.x = drag.dragRotX * 0.45 + drag.smoothHoverY * 0.22;

            shieldWire.rotation.y += dt * 0.36;
            shieldWire.rotation.x = Math.sin(elapsed * 0.5) * 0.14;
            guardRing.rotation.z += dt * 0.45;
            unitCube.rotation.y += dt * 0.65;
            unitCube.rotation.x += dt * 0.32;
            shieldFresnelMat.uniforms.uPulse.value = 1 + Math.sin(elapsed * 2.5) * 0.15;

            if (simPhase === "idle") {
                unitCube.position.y = Math.sin(elapsed * 2.4) * 0.08;
                packetA.position.x = -3.5 + Math.sin(elapsed * 2.2) * 0.15;
                packetB.position.x = 3.5 - Math.sin(elapsed * 2.2) * 0.15;
            } else if (simPhase === "running") {
                phaseTimer += dt;
                const t = Math.min(1, phaseTimer / 0.56);

                packetA.position.x = -3.5 + 3.5 * t;

                if (t < 0.66) {
                    const tb = t / 0.66;
                    packetB.position.x = 3.5 - (3.5 - 1.25) * tb;
                } else {
                    if (!sparked) {
                        sparked = true;
                        spawnDeflectionSparks();
                    }
                    const tr = (t - 0.66) / 0.34;
                    packetBMat.color.setHex(0xef4444);
                    packetBMat.emissive.setHex(0xef4444);
                    packetB.position.x = 1.25 + tr * 1.5;
                    packetB.position.y = Math.sin(tr * Math.PI) * 0.38;

                    shieldWireMat.color.setHex(0x10b981);
                    shieldWireMat.opacity = 0.62;
                    shieldFresnelMat.uniforms.uPulse.value = 1.8;
                    blockWave.scale.setScalar(1 + tr * 3.4);
                    blockWaveMat.opacity = (1 - tr) * 0.9;
                }

                if (t >= 1) {
                    simPhase = "resolved";
                    packetA.visible = false;
                    packetB.position.y = 0;
                    unitCube.scale.setScalar(0.42);
                    unitMat.color.setHex(0x10b981);
                    unitMat.emissive.setHex(0x10b981);
                    blockWaveMat.opacity = 0;
                }
            } else if (simPhase === "resolved") {
                unitCube.position.y = Math.sin(elapsed * 2.0) * 0.05;
                packetB.position.x = 2.75 + Math.sin(elapsed * 3) * 0.05;
            }

            // Atualiza faíscas de deflexão 3D
            sparks.forEach((s) => {
                if (s.life <= 0) return;
                s.life -= dt * 2.1;
                s.mesh.position.x += s.vx * dt;
                s.mesh.position.y += s.vy * dt;
                s.mesh.position.z += s.vz * dt;
                s.vy -= dt * 4.5;
                s.mat.opacity = Math.max(0, s.life);
                if (s.life <= 0) s.mesh.visible = false;
            });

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
    // PALCO 3: GALPÃO MODULAR 3x3 + FIBRA ÓPTICA MULTICANAL (#steps-3d-stage)
    // =========================================================================
    function initStepsScene() {
        const stageEl = document.getElementById("steps-3d-stage");
        const canvas = document.getElementById("steps-3d-canvas");
        const renderer = createStageRenderer(canvas, stageEl);
        if (!renderer) return null;

        const scene = new THREE.Scene();
        const envMap = buildStudioEnvMap(renderer);
        if (envMap) scene.environment = envMap;

        const camera = new THREE.PerspectiveCamera(35, 2.4, 0.1, 80);
        camera.position.set(0, 3.35, 6.7);
        camera.lookAt(0, -0.1, 0);

        const ambient = new THREE.AmbientLight(0xffffff, 0.78);
        scene.add(ambient);

        const keyLight = new THREE.DirectionalLight(0xf97316, 2.3);
        keyLight.position.set(5, 7, 5);
        scene.add(keyLight);

        const fillLight = new THREE.DirectionalLight(0x38bdf8, 1.15);
        fillLight.position.set(-5, 3, -3);
        scene.add(fillLight);

        const root = new THREE.Group();
        scene.add(root);

        const baseMat = new THREE.MeshStandardMaterial({
            color: 0x0f172a,
            metalness: 0.76,
            roughness: 0.3
        });
        const basePlate = new THREE.Mesh(new THREE.BoxGeometry(3.6, 0.12, 3.6), baseMat);
        basePlate.position.y = -0.46;
        root.add(basePlate);

        const gridHelper = new THREE.GridHelper(3.4, 6, 0xf97316, 0x334155);
        gridHelper.position.y = -0.39;
        gridHelper.material.transparent = true;
        gridHelper.material.opacity = 0.28;
        root.add(gridHelper);

        // 9 módulos 3x3 com tampa superior luminosa
        const blocks = [];
        const boxGeo = new THREE.BoxGeometry(0.76, 0.52, 0.76);
        const capGeo = new THREE.BoxGeometry(0.62, 0.04, 0.62);
        const spacing = 1.02;

        for (let gx = -1; gx <= 1; gx++) {
            for (let gz = -1; gz <= 1; gz++) {
                const isCenter = gx === 0 && gz === 0;
                const mat = new THREE.MeshStandardMaterial({
                    color: isCenter ? 0xf97316 : 0x1e293b,
                    metalness: 0.72,
                    roughness: 0.24,
                    emissive: isCenter ? 0xf97316 : 0x000000,
                    emissiveIntensity: isCenter ? 0.32 : 0
                });
                const mesh = new THREE.Mesh(boxGeo, mat);

                const capMat = new THREE.MeshBasicMaterial({
                    color: isCenter ? 0xffedd5 : 0xf97316,
                    transparent: true,
                    opacity: isCenter ? 0.85 : 0.18
                });
                const cap = new THREE.Mesh(capGeo, capMat);
                cap.position.y = 0.28;
                mesh.add(cap);

                root.add(mesh);
                blocks.push({
                    mesh,
                    mat,
                    capMat,
                    isCenter,
                    targetX: gx * spacing,
                    targetZ: gz * spacing,
                    scatterX: gx * (spacing * 1.48),
                    scatterZ: gz * (spacing * 1.48),
                    scatterY: 0.75 + ((Math.abs(gx) + Math.abs(gz)) % 3) * 0.42,
                    scatterRot: gx * 0.35 + gz * 0.25
                });
            }
        }

        // Anel Multicanal + 6 Nós conectados por Arcos Tubulares TubeGeometry
        const syncHaloMat = new THREE.MeshStandardMaterial({
            color: 0xf97316,
            emissive: 0xf97316,
            emissiveIntensity: 0.55,
            transparent: true,
            opacity: 0
        });
        const syncHalo = new THREE.Mesh(new THREE.TorusGeometry(2.45, 0.028, 16, 100), syncHaloMat);
        syncHalo.rotation.x = Math.PI / 2;
        root.add(syncHalo);

        const fiberLinks = [];
        const nodeGeo = new THREE.SphereGeometry(0.085, 14, 14);
        const pulseGeo = new THREE.SphereGeometry(0.048, 10, 10);

        for (let i = 0; i < 6; i++) {
            const a = (i * Math.PI * 2) / 6;
            const nx = Math.cos(a) * 2.45;
            const nz = Math.sin(a) * 2.45;
            const startP = new THREE.Vector3(nx, 0, nz);
            const midP = new THREE.Vector3(nx * 0.5, 0.75, nz * 0.5);
            const endP = new THREE.Vector3(0, 0.28, 0);

            const nMat = new THREE.MeshStandardMaterial({
                color: 0xffffff,
                emissive: 0xf97316,
                emissiveIntensity: 0.85,
                transparent: true,
                opacity: 0
            });
            const nMesh = new THREE.Mesh(nodeGeo, nMat);
            nMesh.position.copy(startP);
            root.add(nMesh);

            const curve = new THREE.QuadraticBezierCurve3(startP, midP, endP);
            const tubeMat = new THREE.MeshStandardMaterial({
                color: 0xf97316,
                emissive: 0xf97316,
                emissiveIntensity: 0.5,
                transparent: true,
                opacity: 0
            });
            const tubeMesh = new THREE.Mesh(new THREE.TubeGeometry(curve, 24, 0.014, 6, false), tubeMat);
            root.add(tubeMesh);

            const pulseMat = new THREE.MeshBasicMaterial({ color: 0xffedd5, transparent: true, opacity: 0 });
            const pulseMesh = new THREE.Mesh(pulseGeo, pulseMat);
            root.add(pulseMesh);

            fiberLinks.push({ nMat, tubeMat, pulseMesh, pulseMat, curve, offset: i / 6 });
        }

        let targetProgress = 0.25;
        let smoothProgress = 0.25;

        window.stoppa3DSetStepsProgress = function stoppa3DSetStepsProgress(val) {
            targetProgress = Math.max(0, Math.min(1, Number(val) || 0));
        };

        const drag = attachDragInertia(stageEl, { minX: -0.25, maxX: 0.35 });

        function syncTheme() {
            const light = isLightMode();
            renderer.toneMappingExposure = light ? 1.08 : 1.18;
            ambient.intensity = light ? 1.15 : 0.78;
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
            camera.position.z = w < 520 ? 8.2 : 6.6;
            camera.updateProjectionMatrix();
        }
        resize();

        const tmpV = new THREE.Vector3();

        function update(dt, elapsed) {
            drag.step();
            smoothProgress += (targetProgress - smoothProgress) * 0.075;

            const assembleT = Math.min(1, smoothProgress / 0.45);
            const connectT = Math.max(0, Math.min(1, (smoothProgress - 0.35) / 0.35));
            const autoT = Math.max(0, Math.min(1, (smoothProgress - 0.65) / 0.35));

            root.rotation.y =
                Math.PI / 4 +
                smoothProgress * 0.55 +
                drag.dragRotY +
                drag.smoothHoverX * 0.6 +
                Math.sin(elapsed * 0.35) * 0.06;
            root.rotation.x = drag.dragRotX * 0.4;

            blocks.forEach((b, idx) => {
                const easeA = 1 - Math.pow(1 - assembleT, 3);
                b.mesh.position.x = b.scatterX + (b.targetX - b.scatterX) * easeA;
                b.mesh.position.z = b.scatterZ + (b.targetZ - b.scatterZ) * easeA;

                const waveY = Math.sin(elapsed * 2.8 + idx * 0.55) * 0.12 * autoT;
                b.mesh.position.y = b.scatterY * (1 - easeA) + waveY;
                b.mesh.rotation.y = b.scatterRot * (1 - easeA);

                if (!b.isCenter) {
                    const pulseVal = 0.5 + 0.5 * Math.sin(elapsed * 3 + idx);
                    b.mat.emissive.setHex(0xf97316);
                    b.mat.emissiveIntensity = autoT * 0.18 * pulseVal;
                    b.capMat.opacity = 0.14 + connectT * 0.25 + autoT * 0.5 * pulseVal;
                } else {
                    b.mat.emissiveIntensity = 0.32 + connectT * 0.4;
                }
            });

            syncHalo.position.y = 0.85 * (1 - connectT);
            syncHaloMat.opacity = connectT * 0.82;
            syncHalo.scale.setScalar(0.92 + connectT * 0.08 + Math.sin(elapsed * 2.2) * 0.015);

            fiberLinks.forEach((f) => {
                f.nMat.opacity = connectT * 0.95;
                f.tubeMat.opacity = connectT * 0.42 + autoT * 0.25;
                f.pulseMat.opacity = autoT * 0.92;
                if (autoT > 0.02) {
                    const t = (elapsed * 0.55 + f.offset) % 1;
                    f.curve.getPoint(t, tmpV);
                    f.pulseMesh.position.copy(tmpV);
                }
            });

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
