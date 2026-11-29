/**
 * STOPPA CORE — Palco WebGL 3D Cinematográfico & Animações Padrão Landing (Login / Cadastro)
 * Pipeline PBR (PMREMGenerator + ACESFilmicToneMapping + sRGB), Shader GLSL Fresnel,
 * TubeGeometry com cometas luminosos, Bokeh, Raycaster 3D com Tooltip e Drag 360° com inércia:
 *   - Cena "login": Cofre Giroscópico de Acesso Seguro (cúpula esmeralda ativa ao digitar senha)
 *   - Cena "register": Galpão Modular 3x3 + Scanner Laser 3D + Anel Multicanal (0/5 -> 5/5)
 */
document.addEventListener("DOMContentLoaded", () => {
    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const hasFinePointer = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
    const isMobileViewport = () => window.innerWidth < 768;
    const CHANNELS_DISPLAY = ["AliExpress", "Amazon", "Mercado Livre", "Shein", "Shopee", "TikTok Shop"];

    function isLightMode() {
        return document.documentElement.getAttribute("data-theme") === "light";
    }

    // =========================================================================
    // 1. COREOGRAFIA DE ANIMAÇÕES GSAP (PADRÃO LANDING PAGE)
    // =========================================================================
    const staggerEls = document.querySelectorAll("[data-auth-stagger]");
    if (!prefersReducedMotion && window.gsap && staggerEls.length) {
        window.gsap.fromTo(
            staggerEls,
            { opacity: 0, y: 18 },
            {
                opacity: 1,
                y: 0,
                duration: 0.68,
                stagger: 0.055,
                ease: "expo.out",
                clearProps: "transform,opacity"
            }
        );
    }

    if (!prefersReducedMotion && hasFinePointer && window.gsap) {
        document.querySelectorAll(".auth-submit-btn").forEach((btn) => {
            btn.classList.add("has-magnetic-js");
            const xTo = window.gsap.quickTo(btn, "x", { duration: 0.34, ease: "power3.out" });
            const yTo = window.gsap.quickTo(btn, "y", { duration: 0.34, ease: "power3.out" });

            btn.addEventListener("pointermove", (e) => {
                const rect = btn.getBoundingClientRect();
                xTo((e.clientX - rect.left - rect.width / 2) * 0.14);
                yTo((e.clientY - rect.top - rect.height / 2) * 0.18 - 1.5);
            });

            btn.addEventListener("pointerleave", () => {
                xTo(0);
                yTo(0);
            });
        });

        document.querySelectorAll(".auth-card").forEach((card) => {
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

    // =========================================================================
    // 2. MOTOR WEBGL 3D CINEMATOGRÁFICO (THREE.JS r128)
    // =========================================================================
    const stageEl = document.getElementById("auth-3d-stage");
    const canvasEl = document.getElementById("auth-3d-canvas");
    const tooltipEl = document.getElementById("auth-3d-tooltip");
    const loginStatePill = document.getElementById("auth-3d-state");

    if (!stageEl || !canvasEl || typeof window.THREE === "undefined") {
        return;
    }

    const THREE = window.THREE;
    const sceneMode = stageEl.dataset.authScene === "register" ? "register" : "login";

    let renderer;
    try {
        renderer = new THREE.WebGLRenderer({
            canvas: canvasEl,
            alpha: true,
            antialias: window.innerWidth >= 640,
            powerPreference: "high-performance"
        });
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isMobileViewport() ? 1.5 : 2));
        renderer.outputEncoding = THREE.sRGBEncoding;
        renderer.toneMapping = THREE.ACESFilmicToneMapping;
        renderer.toneMappingExposure = 1.18;
    } catch (_) {
        stageEl.classList.add("webgl-fallback");
        return;
    }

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

    function buildStudioEnvMap(ren) {
        try {
            const pmrem = new THREE.PMREMGenerator(ren);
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

    function createFresnelMaterial(hexColor, power = 2.5, opacity = 0.72) {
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

    const scene = new THREE.Scene();
    const envMap = buildStudioEnvMap(renderer);
    if (envMap) scene.environment = envMap;

    const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100);
    const root = new THREE.Group();
    scene.add(root);

    const ambient = new THREE.AmbientLight(0xffffff, 0.76);
    scene.add(ambient);

    const keyLight = new THREE.DirectionalLight(0xf97316, 2.3);
    keyLight.position.set(4.5, 6, 5.5);
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(0x38bdf8, 1.25);
    rimLight.position.set(-5, -3, 4);
    scene.add(rimLight);

    // Estado de Drag 360° + Inércia + Raycasting
    const drag = {
        dragging: false,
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

    const raycaster = new THREE.Raycaster();
    const pointerNDC = new THREE.Vector2(-99, -99);
    let rayTargets = [];
    let hoveredChannel = -1;

    let burstIntensity = 0;
    let focusedChannel = -1;
    let registerProgress = 0;
    let smoothRegisterProgress = 0;
    let passwordGuardTarget = 0;
    let passwordGuardSmooth = 0;
    let emailBoostTarget = 0;

    // Campo espacial de partículas Bokeh
    const particleCount = isMobileViewport() ? 54 : 120;
    const particlePositions = new Float32Array(particleCount * 3);
    for (let i = 0; i < particleCount; i++) {
        const r = 2.5 + Math.random() * 2.25;
        const theta = Math.random() * Math.PI * 2;
        const phi = Math.acos(2 * Math.random() - 1);
        particlePositions[i * 3] = r * Math.sin(phi) * Math.cos(theta);
        particlePositions[i * 3 + 1] = r * Math.sin(phi) * Math.sin(theta) * 0.74;
        particlePositions[i * 3 + 2] = r * Math.cos(phi) * 0.74;
    }
    const particlesGeo = new THREE.BufferGeometry();
    particlesGeo.setAttribute("position", new THREE.BufferAttribute(particlePositions, 3));
    const particlesMat = new THREE.PointsMaterial({
        color: 0xfb923c,
        map: createSoftParticleTexture(),
        size: isMobileViewport() ? 0.12 : 0.092,
        transparent: true,
        opacity: 0.78,
        depthWrite: false,
        blending: THREE.AdditiveBlending
    });
    const particleCloud = new THREE.Points(particlesGeo, particlesMat);
    root.add(particleCloud);

    let satWorldList = [];
    let updateSceneFn = () => {};
    let syncThemeFn = () => {};
    let triggerBurstFn = () => {
        burstIntensity = 1.0;
    };

    if (sceneMode === "login") {
        // =====================================================================
        // CENA "login": COFRE GIROSCÓPICO DE ACESSO SEGURO
        // =====================================================================
        camera.position.set(0, 0.18, 7.1);

        const coreLight = new THREE.PointLight(0xf97316, 2.6, 10);
        root.add(coreLight);

        const innerCore = new THREE.Mesh(
            new THREE.SphereGeometry(0.4, 24, 24),
            new THREE.MeshBasicMaterial({ color: 0xfb923c })
        );
        root.add(innerCore);

        const coreMat = new THREE.MeshStandardMaterial({
            color: 0x0f172a,
            metalness: 0.88,
            roughness: 0.18,
            emissive: 0xf97316,
            emissiveIntensity: 0.24
        });
        const coreMesh = new THREE.Mesh(new THREE.IcosahedronGeometry(0.84, 3), coreMat);
        root.add(coreMesh);

        const fresnelMat = createFresnelMaterial(0xf97316, 2.35, 0.78);
        const fresnelSphere = new THREE.Mesh(new THREE.SphereGeometry(1.03, 34, 34), fresnelMat);
        root.add(fresnelSphere);

        // Cúpula protetora esmeralda (ativa ao focar/digitar no campo de senha!)
        const vaultDomeWireMat = new THREE.MeshBasicMaterial({
            color: 0x10b981,
            wireframe: true,
            transparent: true,
            opacity: 0.16
        });
        const vaultDome = new THREE.Mesh(new THREE.IcosahedronGeometry(1.26, 1), vaultDomeWireMat);
        root.add(vaultDome);

        const ringDefs = [
            { radius: 1.66, tube: 0.022, rx: 1.08, ry: 0.22, speed: 0.3, color: 0xf97316, opacity: 0.84 },
            { radius: 2.18, tube: 0.016, rx: 1.18, ry: -0.28, speed: -0.2, color: 0x64748b, opacity: 0.5 },
            { radius: 2.64, tube: 0.014, rx: 1.12, ry: 0.14, speed: 0.15, color: 0xfb923c, opacity: 0.38 }
        ];
        const rings = ringDefs.map((cfg) => {
            const mat = new THREE.MeshStandardMaterial({
                color: cfg.color,
                metalness: 0.82,
                roughness: 0.22,
                transparent: true,
                opacity: cfg.opacity
            });
            const mesh = new THREE.Mesh(new THREE.TorusGeometry(cfg.radius, cfg.tube, 18, 114), mat);
            mesh.rotation.x = cfg.rx;
            mesh.rotation.y = cfg.ry;
            root.add(mesh);
            return { mesh, mat, cfg };
        });

        const hubSystem = new THREE.Group();
        hubSystem.rotation.x = 0.92;
        hubSystem.rotation.z = -0.16;
        root.add(hubSystem);

        const satGeo = new THREE.SphereGeometry(0.105, 20, 20);
        const haloGeo = new THREE.RingGeometry(0.155, 0.21, 30);
        const cometCoreGeo = new THREE.SphereGeometry(0.05, 10, 10);
        const cometAuraGeo = new THREE.SphereGeometry(0.09, 10, 10);
        const channelNodes = [];
        const orbitR = 2.18;

        for (let i = 0; i < 6; i++) {
            const angle = (i * Math.PI * 2) / 6;
            const sx = Math.cos(angle) * orbitR;
            const sy = Math.sin(angle) * orbitR;
            const satPos = new THREE.Vector3(sx, sy, 0);

            const satMat = new THREE.MeshStandardMaterial({
                color: 0xffffff,
                emissive: 0xf97316,
                emissiveIntensity: 0.92,
                metalness: 0.42,
                roughness: 0.2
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
                opacity: 0.38
            });
            const haloMesh = new THREE.Mesh(haloGeo, haloMat);
            haloMesh.position.copy(satPos);
            hubSystem.add(haloMesh);

            const midPoint = new THREE.Vector3(sx * 0.5, sy * 0.5, 0.76 + (i % 2) * 0.22);
            const curve = new THREE.QuadraticBezierCurve3(satPos, midPoint, new THREE.Vector3(0, 0, 0));
            const tubeMat = new THREE.MeshStandardMaterial({
                color: 0xf97316,
                emissive: 0xf97316,
                emissiveIntensity: 0.36,
                transparent: true,
                opacity: 0.32
            });
            hubSystem.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 32, 0.015, 8, false), tubeMat));

            const cometGroup = new THREE.Group();
            cometGroup.add(new THREE.Mesh(cometCoreGeo, new THREE.MeshBasicMaterial({ color: 0xffedd5 })));
            cometGroup.add(
                new THREE.Mesh(cometAuraGeo, new THREE.MeshBasicMaterial({ color: 0xf97316, transparent: true, opacity: 0.36 }))
            );
            hubSystem.add(cometGroup);

            channelNodes.push({
                index: i,
                name: CHANNELS_DISPLAY[i],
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
        satWorldList = channelNodes;

        const waveMat = new THREE.MeshBasicMaterial({
            color: 0xf97316,
            side: THREE.DoubleSide,
            transparent: true,
            opacity: 0
        });
        const waveMesh = new THREE.Mesh(new THREE.RingGeometry(0.92, 1.04, 56), waveMat);
        waveMesh.rotation.x = 0.92;
        root.add(waveMesh);

        let waveProgress = 0;
        const tmpVec = new THREE.Vector3();

        triggerBurstFn = (hexColor = 0xf97316) => {
            burstIntensity = 1.0;
            waveProgress = 0.01;
            waveMat.color.setHex(hexColor);
        };

        syncThemeFn = () => {
            const light = isLightMode();
            renderer.toneMappingExposure = light ? 1.08 : 1.18;
            ambient.intensity = light ? 1.08 : 0.76;
            coreMat.color.setHex(light ? 0x1e293b : 0x0f172a);
            rings[1].mat.color.setHex(light ? 0x475569 : 0x94a3b8);
            fresnelMat.blending = light ? THREE.NormalBlending : THREE.AdditiveBlending;
            particlesMat.blending = light ? THREE.NormalBlending : THREE.AdditiveBlending;
            particlesMat.opacity = light ? 0.65 : 0.8;
        };

        updateSceneFn = (dt, elapsed) => {
            passwordGuardSmooth += (passwordGuardTarget - passwordGuardSmooth) * 0.08;
            emailBoostTarget = Math.max(0, emailBoostTarget - dt * 0.8);

            const boost = 1 + burstIntensity * 2.2 + emailBoostTarget * 0.9;
            coreMesh.rotation.y += dt * 0.3 * boost;
            vaultDome.rotation.y -= dt * (0.22 + passwordGuardSmooth * 0.45);
            vaultDome.rotation.z += dt * 0.14;
            hubSystem.rotation.z += dt * 0.16 * boost;

            const pulse = 1 + Math.sin(elapsed * 2.3) * 0.025 + burstIntensity * 0.075;
            coreMesh.scale.setScalar(pulse);
            innerCore.scale.setScalar(1 + Math.sin(elapsed * 4.2) * 0.05 + burstIntensity * 0.12);
            fresnelSphere.scale.setScalar(1 + Math.sin(elapsed * 2.3) * 0.03 + burstIntensity * 0.1);
            fresnelMat.uniforms.uPulse.value = 1 + Math.sin(elapsed * 2.8) * 0.12 + burstIntensity * 0.65;

            // Interpola cor Fresnel e cúpula para esmeralda quando digitando senha
            fresnelMat.uniforms.uColor.value.setHex(passwordGuardSmooth > 0.35 ? 0x10b981 : 0xf97316);
            vaultDomeWireMat.opacity = 0.14 + passwordGuardSmooth * 0.48;
            vaultDome.scale.setScalar(1 + passwordGuardSmooth * 0.08 + Math.sin(elapsed * 2.8) * 0.015);
            coreMat.emissiveIntensity = (isLightMode() ? 0.28 : 0.24) + burstIntensity * 0.55;

            rings.forEach((r, idx) => {
                r.mesh.rotation.z += dt * r.cfg.speed * boost;
                // Alinha os anéis como fechadura de cofre durante digitação da senha
                const targetRx = r.cfg.rx * (1 - passwordGuardSmooth * 0.32);
                r.mesh.rotation.x += (targetRx - r.mesh.rotation.x) * 0.08;
                if (idx === 0) {
                    r.mat.emissive.setHex(passwordGuardSmooth > 0.35 ? 0x10b981 : 0x000000);
                    r.mat.emissiveIntensity = passwordGuardSmooth * 0.45;
                }
            });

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
                node.tubeMat.opacity = 0.28 + node.highlight * 0.6 + burstIntensity * 0.22;
                node.tubeMat.emissiveIntensity = 0.32 + node.highlight * 0.95 + burstIntensity * 0.4;
                node.satMat.emissiveIntensity = 0.9 + node.highlight * 1.1;

                const t = (elapsed * (0.48 + node.highlight * 0.45 + emailBoostTarget * 0.35) + node.pulseOffset) % 1;
                node.curve.getPoint(t, tmpVec);
                node.cometGroup.position.copy(tmpVec);
                node.cometGroup.scale.setScalar(0.85 + node.highlight * 0.65);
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
        };
    } else {
        // =====================================================================
        // CENA "register": GALPÃO MODULAR 3x3 + SCANNER LASER + ANEL MULTICANAL
        // =====================================================================
        camera.position.set(0, 2.4, 6.45);
        camera.lookAt(0, -0.1, 0);

        const isoGroup = new THREE.Group();
        isoGroup.rotation.y = Math.PI / 4;
        root.add(isoGroup);

        const baseMat = new THREE.MeshStandardMaterial({
            color: 0x0f172a,
            metalness: 0.76,
            roughness: 0.28
        });
        const basePlate = new THREE.Mesh(new THREE.BoxGeometry(3.45, 0.12, 3.45), baseMat);
        basePlate.position.y = -0.46;
        isoGroup.add(basePlate);

        const gridHelper = new THREE.GridHelper(3.3, 6, 0xf97316, 0x334155);
        gridHelper.position.y = -0.39;
        gridHelper.material.transparent = true;
        gridHelper.material.opacity = 0.26;
        isoGroup.add(gridHelper);

        // 9 Módulos 3x3 com tampa luminosa superior
        const blocks = [];
        const boxGeo = new THREE.BoxGeometry(0.74, 0.52, 0.74);
        const capGeo = new THREE.BoxGeometry(0.6, 0.04, 0.6);
        const spacing = 0.98;
        for (let gx = -1; gx <= 1; gx++) {
            for (let gz = -1; gz <= 1; gz++) {
                const isCenter = gx === 0 && gz === 0;
                const mat = new THREE.MeshStandardMaterial({
                    color: isCenter ? 0xf97316 : 0x1e293b,
                    metalness: 0.72,
                    roughness: 0.24,
                    emissive: 0xf97316,
                    emissiveIntensity: isCenter ? 0.36 : 0.04
                });
                const mesh = new THREE.Mesh(boxGeo, mat);

                const capMat = new THREE.MeshBasicMaterial({
                    color: isCenter ? 0xffedd5 : 0xf97316,
                    transparent: true,
                    opacity: isCenter ? 0.9 : 0.18
                });
                const cap = new THREE.Mesh(capGeo, capMat);
                cap.position.y = 0.28;
                mesh.add(cap);

                isoGroup.add(mesh);
                blocks.push({
                    mesh,
                    mat,
                    capMat,
                    isCenter,
                    targetX: gx * spacing,
                    targetZ: gz * spacing,
                    scatterX: gx * spacing * 1.4,
                    scatterZ: gz * spacing * 1.4,
                    scatterY: 0.45 + ((Math.abs(gx) + Math.abs(gz)) % 3) * 0.26
                });
            }
        }

        // Feixe Scanner Laser Horizontal 3D varrendo a matriz
        const scannerMat = new THREE.MeshBasicMaterial({
            color: 0xf97316,
            transparent: true,
            opacity: 0.65
        });
        const scannerBeam = new THREE.Mesh(new THREE.BoxGeometry(3.35, 0.025, 0.035), scannerMat);
        scannerBeam.position.y = 0.36;
        isoGroup.add(scannerBeam);

        // Anel Orbital + 6 Satélites + 6 Arcos Tubulares TubeGeometry
        const haloRingMat = new THREE.MeshStandardMaterial({
            color: 0xf97316,
            emissive: 0xf97316,
            emissiveIntensity: 0.5,
            transparent: true,
            opacity: 0.65
        });
        const haloRing = new THREE.Mesh(new THREE.TorusGeometry(2.38, 0.024, 16, 96), haloRingMat);
        haloRing.rotation.x = Math.PI / 2;
        isoGroup.add(haloRing);

        const satGeo = new THREE.SphereGeometry(0.095, 16, 16);
        const satRingGroup = new THREE.Group();
        isoGroup.add(satRingGroup);
        const regSats = [];
        const tmpArcV = new THREE.Vector3();

        for (let i = 0; i < 6; i++) {
            const a = (i * Math.PI * 2) / 6;
            const sx = Math.cos(a) * 2.38;
            const sz = Math.sin(a) * 2.38;
            const startP = new THREE.Vector3(sx, 0.12, sz);
            const midP = new THREE.Vector3(sx * 0.5, 0.72, sz * 0.5);
            const endP = new THREE.Vector3(0, 0.26, 0);

            const sMat = new THREE.MeshStandardMaterial({
                color: 0xffffff,
                emissive: 0xf97316,
                emissiveIntensity: 0.85
            });
            const sMesh = new THREE.Mesh(satGeo, sMat);
            sMesh.position.copy(startP);
            sMesh.userData.channelIndex = i;
            satRingGroup.add(sMesh);
            rayTargets.push(sMesh);

            const curve = new THREE.QuadraticBezierCurve3(startP, midP, endP);
            const tubeMat = new THREE.MeshStandardMaterial({
                color: 0xf97316,
                emissive: 0xf97316,
                emissiveIntensity: 0.4,
                transparent: true,
                opacity: 0.25
            });
            satRingGroup.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 24, 0.013, 6, false), tubeMat));

            const comet = new THREE.Mesh(
                new THREE.SphereGeometry(0.044, 8, 8),
                new THREE.MeshBasicMaterial({ color: 0xffedd5 })
            );
            satRingGroup.add(comet);

            regSats.push({
                index: i,
                name: CHANNELS_DISPLAY[i],
                satMesh: sMesh,
                mat: sMat,
                tubeMat,
                curve,
                comet,
                offset: i / 6,
                highlight: 0
            });
        }
        satWorldList = regSats;

        syncThemeFn = () => {
            const light = isLightMode();
            renderer.toneMappingExposure = light ? 1.08 : 1.18;
            ambient.intensity = light ? 1.15 : 0.78;
            baseMat.color.setHex(light ? 0xcbd5e1 : 0x0f172a);
            blocks.forEach((b) => {
                if (!b.isCenter) {
                    b.mat.color.setHex(light ? 0x334155 : 0x1e293b);
                }
            });
            particlesMat.blending = light ? THREE.NormalBlending : THREE.AdditiveBlending;
            particlesMat.opacity = light ? 0.65 : 0.8;
        };

        updateSceneFn = (dt, elapsed) => {
            smoothRegisterProgress += (registerProgress - smoothRegisterProgress) * 0.08;
            const isReady = smoothRegisterProgress >= 0.96;
            const assembleT = Math.min(1, 0.35 + smoothRegisterProgress * 0.65);
            const easeA = 1 - Math.pow(1 - assembleT, 3);

            isoGroup.rotation.y = Math.PI / 4 + elapsed * 0.12 + smoothRegisterProgress * 0.55 + burstIntensity * 0.1;
            satRingGroup.rotation.y += dt * (0.24 + burstIntensity * 0.55);

            // Scanner varrendo suavemente sobre os módulos
            scannerBeam.position.z = Math.sin(elapsed * 1.45) * 1.48;
            scannerMat.color.setHex(isReady ? 0x10b981 : 0xf97316);
            scannerMat.opacity = 0.42 + smoothRegisterProgress * 0.38;

            blocks.forEach((b, idx) => {
                b.mesh.position.x = b.scatterX + (b.targetX - b.scatterX) * easeA;
                b.mesh.position.z = b.scatterZ + (b.targetZ - b.scatterZ) * easeA;
                const waveY = Math.sin(elapsed * 2.6 + idx * 0.55) * (0.055 + smoothRegisterProgress * 0.065);
                b.mesh.position.y = b.scatterY * (1 - easeA) + waveY;

                if (!b.isCenter) {
                    const litThreshold = idx / 9;
                    const isLit = smoothRegisterProgress >= litThreshold;
                    b.mat.emissive.setHex(isReady ? 0x10b981 : 0xf97316);
                    b.mat.emissiveIntensity = (isLit ? 0.26 : 0.05) + burstIntensity * 0.18;
                    b.capMat.color.setHex(isReady ? 0x6ee7b7 : 0xf97316);
                    b.capMat.opacity = isLit ? 0.68 : 0.16;
                } else {
                    b.mat.emissive.setHex(isReady ? 0x10b981 : 0xf97316);
                    b.mat.emissiveIntensity = 0.38 + smoothRegisterProgress * 0.35 + burstIntensity * 0.45;
                }
            });

            haloRingMat.color.setHex(isReady ? 0x10b981 : 0xf97316);
            haloRingMat.emissive.setHex(isReady ? 0x10b981 : 0xf97316);
            haloRingMat.opacity = 0.45 + smoothRegisterProgress * 0.45 + burstIntensity * 0.2;
            haloRing.position.y = 0.25 * (1 - smoothRegisterProgress);

            const activeIdx = hoveredChannel >= 0 ? hoveredChannel : focusedChannel;
            regSats.forEach((sat) => {
                if (activeIdx === sat.index) {
                    sat.highlight = Math.min(1, sat.highlight + dt * 4.5);
                } else {
                    sat.highlight = Math.max(0, sat.highlight - dt * 1.8);
                }
                sat.satMesh.scale.setScalar(1 + sat.highlight * 0.7 + burstIntensity * 0.22);
                sat.mat.emissiveIntensity = 0.85 + sat.highlight * 1.15;
                sat.tubeMat.opacity = 0.2 + smoothRegisterProgress * 0.3 + sat.highlight * 0.45;

                const t = (elapsed * (0.45 + sat.highlight * 0.45) + sat.offset) % 1;
                sat.curve.getPoint(t, tmpArcV);
                sat.comet.position.copy(tmpArcV);
            });
        };
    }

    syncThemeFn();

    // =========================================================================
    // 3. EVENTOS DE DRAG 360°, RAYCASTER, CHIPS & INPUTS DO FORMULÁRIO
    // =========================================================================
    stageEl.addEventListener("pointerdown", (e) => {
        if (e.button !== 0 && e.pointerType === "mouse") return;
        drag.dragging = true;
        drag.lastX = e.clientX;
        drag.lastY = e.clientY;
        drag.velX = 0;
        drag.velY = 0;
        stageEl.style.cursor = "grabbing";
        if (typeof stageEl.setPointerCapture === "function") {
            try {
                stageEl.setPointerCapture(e.pointerId);
            } catch (_) {}
        }
    });

    stageEl.addEventListener("pointermove", (e) => {
        const rect = stageEl.getBoundingClientRect();
        if (rect.width && rect.height) {
            drag.hoverX = ((e.clientX - rect.left) / rect.width - 0.5) * 0.45;
            drag.hoverY = ((e.clientY - rect.top) / rect.height - 0.5) * 0.34;
            pointerNDC.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
            pointerNDC.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
        }
        if (!drag.dragging) return;
        const dx = e.clientX - drag.lastX;
        const dy = e.clientY - drag.lastY;
        drag.lastX = e.clientX;
        drag.lastY = e.clientY;

        const rStepY = dx * 0.0085;
        const rStepX = dy * 0.006;
        drag.dragRotY += rStepY;
        drag.dragRotX = Math.max(-0.55, Math.min(0.55, drag.dragRotX + rStepX));
        drag.velY = rStepY;
        drag.velX = rStepX;
    });

    function releaseDrag() {
        drag.dragging = false;
        stageEl.style.cursor = hoveredChannel >= 0 ? "pointer" : "grab";
    }
    stageEl.addEventListener("pointerup", releaseDrag);
    stageEl.addEventListener("pointercancel", releaseDrag);
    stageEl.addEventListener("pointerleave", () => {
        drag.dragging = false;
        drag.hoverX = 0;
        drag.hoverY = 0;
        pointerNDC.set(-99, -99);
        hoveredChannel = -1;
        stageEl.style.cursor = "grab";
        if (tooltipEl) tooltipEl.hidden = true;
    });

    stageEl.addEventListener("dblclick", () => {
        drag.dragRotY = 0;
        drag.dragRotX = 0;
        drag.velY = 0.06;
        drag.velX = 0;
        triggerBurstFn();
    });

    const channelChips = document.querySelectorAll("[data-auth-channel]");
    channelChips.forEach((chip) => {
        const idx = parseInt(chip.dataset.authChannel || "0", 10);
        const activate = () => {
            focusedChannel = idx;
            channelChips.forEach((c) => c.classList.toggle("is-active", c === chip));
            triggerBurstFn();
        };
        chip.addEventListener("pointerenter", activate);
        chip.addEventListener("click", activate);
        chip.addEventListener("pointerleave", () => {
            focusedChannel = -1;
            chip.classList.remove("is-active");
        });
    });

    const formInputs = document.querySelectorAll(".auth-card .form-control");
    const emailInput = document.getElementById("email");
    const passwordInput = document.getElementById("password");
    const progressPill = document.getElementById("auth-progress-pill");

    function updateRegisterProgress() {
        if (sceneMode !== "register" || !formInputs.length) return;
        let filled = 0;
        formInputs.forEach((inp) => {
            if ((inp.value || "").trim().length > 0) filled += 1;
        });
        registerProgress = filled / formInputs.length;
        if (progressPill) {
            progressPill.textContent =
                filled === formInputs.length
                    ? `${filled}/${formInputs.length} Loja Pronta!`
                    : `${filled}/${formInputs.length} preenchidos`;
            progressPill.classList.toggle("is-complete", filled === formInputs.length);
        }
    }

    if (sceneMode === "login") {
        if (emailInput) {
            emailInput.addEventListener("focus", () => {
                emailBoostTarget = 1.0;
                passwordGuardTarget = 0;
                if (loginStatePill) {
                    loginStatePill.textContent = "Identificando Conta...";
                    loginStatePill.classList.remove("is-complete");
                }
                triggerBurstFn(0xf97316);
            });
            emailInput.addEventListener("input", () => {
                emailBoostTarget = 0.85;
            });
            emailInput.addEventListener("blur", () => {
                if (document.activeElement !== passwordInput && loginStatePill) {
                    loginStatePill.textContent = "Arraste em 360°";
                }
            });
        }

        if (passwordInput) {
            passwordInput.addEventListener("focus", () => {
                passwordGuardTarget = 1.0;
                if (loginStatePill) {
                    loginStatePill.textContent = "Criptografia Ativa";
                    loginStatePill.classList.add("is-complete");
                }
                triggerBurstFn(0x10b981);
            });
            passwordInput.addEventListener("input", () => {
                passwordGuardTarget = 1.0;
                burstIntensity = Math.max(burstIntensity, 0.35);
            });
            passwordInput.addEventListener("blur", () => {
                passwordGuardTarget = 0;
                if (loginStatePill) {
                    loginStatePill.textContent = "Arraste em 360°";
                    loginStatePill.classList.remove("is-complete");
                }
            });
        }
    } else {
        formInputs.forEach((inp) => {
            inp.addEventListener("focus", () => triggerBurstFn());
            inp.addEventListener("input", () => {
                updateRegisterProgress();
                burstIntensity = Math.max(burstIntensity, 0.4);
            });
        });
        updateRegisterProgress();
    }

    // =========================================================================
    // 4. RESIZE, VISIBILIDADE, TEMA & LOOP 60 FPS
    // =========================================================================
    function resizeRenderer() {
        const rect = stageEl.getBoundingClientRect();
        const w = Math.max(200, rect.width);
        const h = Math.max(130, rect.height);
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isMobileViewport() ? 1.5 : 2));
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        if (sceneMode === "login") {
            camera.position.z = w < 380 ? 8.4 : w < 520 ? 7.6 : 7.0;
        } else {
            camera.position.z = w < 380 ? 7.9 : w < 520 ? 7.1 : 6.4;
        }
        camera.updateProjectionMatrix();
    }

    resizeRenderer();
    window.addEventListener("resize", resizeRenderer);

    const themeObs = new MutationObserver(() => {
        syncThemeFn();
        if (prefersReducedMotion) renderer.render(scene, camera);
    });
    themeObs.observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["data-theme"]
    });

    let isVisible = true;
    if ("IntersectionObserver" in window) {
        const visObs = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    isVisible = entry.isIntersecting;
                });
            },
            { threshold: 0.04 }
        );
        visObs.observe(stageEl);
    }

    if (prefersReducedMotion) {
        registerProgress = 0.8;
        smoothRegisterProgress = 0.8;
        updateSceneFn(0.016, 1.0);
        renderer.render(scene, camera);
        return;
    }

    const projVec = new THREE.Vector3();
    let lastNow = performance.now();

    function animate(now) {
        requestAnimationFrame(animate);
        if (!isVisible) {
            lastNow = now;
            return;
        }

        const dt = Math.min(0.05, (now - lastNow) / 1000);
        lastNow = now;
        const elapsed = now * 0.001;

        if (!drag.dragging) {
            drag.dragRotY += drag.velY;
            drag.dragRotX = Math.max(-0.55, Math.min(0.55, drag.dragRotX + drag.velX));
            drag.velY *= 0.93;
            drag.velX *= 0.92;
        }
        drag.smoothHoverX += (drag.hoverX - drag.smoothHoverX) * 0.07;
        drag.smoothHoverY += (drag.hoverY - drag.smoothHoverY) * 0.07;

        root.rotation.y = drag.dragRotY + drag.smoothHoverX + Math.sin(elapsed * 0.34) * 0.12;
        root.rotation.x = drag.dragRotX + drag.smoothHoverY * 0.65 + Math.cos(elapsed * 0.25) * 0.06;

        particleCloud.rotation.y += dt * 0.05;
        particleCloud.rotation.x = Math.sin(elapsed * 0.22) * 0.07;

        // Raycaster 3D nos satélites
        if (!drag.dragging && rayTargets.length && pointerNDC.x > -1.1 && pointerNDC.x < 1.1) {
            raycaster.setFromCamera(pointerNDC, camera);
            const hits = raycaster.intersectObjects(rayTargets, false);
            if (hits.length > 0) {
                const hitIdx = hits[0].object.userData.channelIndex;
                if (hoveredChannel !== hitIdx) {
                    hoveredChannel = hitIdx;
                    channelChips.forEach((c, ci) => c.classList.toggle("is-active", ci === hitIdx));
                }
                stageEl.style.cursor = "pointer";
            } else {
                if (hoveredChannel !== -1) {
                    hoveredChannel = -1;
                    channelChips.forEach((c) => c.classList.remove("is-active"));
                }
                stageEl.style.cursor = "grab";
            }
        }

        updateSceneFn(dt, elapsed);

        if (tooltipEl) {
            if (hoveredChannel >= 0 && satWorldList[hoveredChannel]) {
                const node = satWorldList[hoveredChannel];
                node.satMesh.getWorldPosition(projVec);
                projVec.project(camera);
                const px = (projVec.x * 0.5 + 0.5) * stageEl.clientWidth;
                const py = (-projVec.y * 0.5 + 0.5) * stageEl.clientHeight;
                tooltipEl.style.left = `${Math.max(52, Math.min(stageEl.clientWidth - 52, px)).toFixed(1)}px`;
                tooltipEl.style.top = `${Math.max(30, Math.min(stageEl.clientHeight - 16, py)).toFixed(1)}px`;
                tooltipEl.textContent = `${node.name} · Sincronizado`;
                tooltipEl.hidden = false;
            } else {
                tooltipEl.hidden = true;
            }
        }

        burstIntensity = Math.max(0, burstIntensity - dt * 1.45);
        renderer.render(scene, camera);
    }

    requestAnimationFrame(animate);
});
