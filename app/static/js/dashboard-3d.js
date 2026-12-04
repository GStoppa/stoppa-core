/**
 * STOPPA CORE — Motor WebGL 3D Orientado a Dados do Dashboard (/welcome)
 * Pipeline Three.js r128 no padrão da Landing Page:
 *   - PMREMGenerator (reflexos de estúdio sem HDR externo) + ACESFilmicToneMapping + sRGBEncoding
 *   - Shader GLSL Fresnel atmosférico no núcleo central de estoque
 *   - TubeGeometry com cometas luminosos proporcionais ao giro de cada canal
 *   - Palco #1 (#dash-hub-3d-stage): Hub Orbital 3D dos 6 Marketplaces (torres reativas a vendas + clique filtra canal)
 *   - Palco #2 (#dash-cat-3d-stage): Matriz 3D de Categorias (colunas duplas Estoque × Vendidos)
 *   - Raycaster 3D com Tooltips HUD flutuantes, Drag-to-Rotate 360° com inércia e IntersectionObserver (60 FPS)
 */
(function () {
    "use strict";

    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const isMobile = () => window.innerWidth < 768;

    function isLightMode() {
        return document.documentElement.getAttribute("data-theme") === "light";
    }

    function createSoftParticleTexture(THREE) {
        const c = document.createElement("canvas");
        c.width = 64;
        c.height = 64;
        const ctx = c.getContext("2d");
        const grad = ctx.createRadialGradient(32, 32, 2, 32, 32, 32);
        grad.addColorStop(0, "rgba(255, 255, 255, 1)");
        grad.addColorStop(0.3, "rgba(253, 186, 116, 0.9)");
        grad.addColorStop(0.65, "rgba(249, 115, 22, 0.32)");
        grad.addColorStop(1, "rgba(249, 115, 22, 0)");
        ctx.fillStyle = grad;
        ctx.fillRect(0, 0, 64, 64);
        const tex = new THREE.CanvasTexture(c);
        tex.needsUpdate = true;
        return tex;
    }

    function buildStudioEnvMap(THREE, renderer) {
        try {
            const pmrem = new THREE.PMREMGenerator(renderer);
            pmrem.compileEquirectangularShader();
            const envScene = new THREE.Scene();
            envScene.background = new THREE.Color(0x0b1120);

            const l1 = new THREE.Mesh(
                new THREE.SphereGeometry(4, 16, 16),
                new THREE.MeshBasicMaterial({ color: 0xffedd5 })
            );
            l1.position.set(12, 16, 12);
            envScene.add(l1);

            const l2 = new THREE.Mesh(
                new THREE.SphereGeometry(5, 16, 16),
                new THREE.MeshBasicMaterial({ color: 0x38bdf8 })
            );
            l2.position.set(-14, -8, -10);
            envScene.add(l2);

            const l3 = new THREE.Mesh(
                new THREE.SphereGeometry(4, 16, 16),
                new THREE.MeshBasicMaterial({ color: 0xf97316 })
            );
            l3.position.set(0, 12, -15);
            envScene.add(l3);

            const rt = pmrem.fromScene(envScene, 0.04);
            pmrem.dispose();
            return rt.texture;
        } catch (_) {
            return null;
        }
    }

    function createFresnelMaterial(THREE, hexColor, opacity) {
        return new THREE.ShaderMaterial({
            transparent: true,
            depthWrite: false,
            blending: THREE.AdditiveBlending,
            uniforms: {
                uColor: { value: new THREE.Color(hexColor) },
                uPower: { value: 2.3 },
                uOpacity: { value: opacity || 0.55 },
                uPulse: { value: 1.0 }
            },
            vertexShader: [
                "varying vec3 vNormalW;",
                "varying vec3 vViewDir;",
                "void main() {",
                "  vec4 worldPos = modelMatrix * vec4(position, 1.0);",
                "  vNormalW = normalize(mat3(modelMatrix) * normal);",
                "  vViewDir = normalize(cameraPosition - worldPos.xyz);",
                "  gl_Position = projectionMatrix * viewMatrix * worldPos;",
                "}"
            ].join("\n"),
            fragmentShader: [
                "uniform vec3 uColor;",
                "uniform float uPower;",
                "uniform float uOpacity;",
                "uniform float uPulse;",
                "varying vec3 vNormalW;",
                "varying vec3 vViewDir;",
                "void main() {",
                "  float fresnel = pow(1.0 - clamp(dot(vNormalW, vViewDir), 0.0, 1.0), uPower);",
                "  gl_FragColor = vec4(uColor, fresnel * uOpacity * uPulse);",
                "}"
            ].join("\n")
        });
    }

    function attachDragInertia(stageEl, state, onClickTap) {
        let isDown = false;
        let movedDist = 0;
        let startX = 0;
        let startY = 0;
        let lastX = 0;
        let lastY = 0;

        stageEl.addEventListener("pointerdown", function (e) {
            isDown = true;
            movedDist = 0;
            startX = lastX = e.clientX;
            startY = lastY = e.clientY;
            state.velY = 0;
            state.velX = 0;
        });

        window.addEventListener("pointermove", function (e) {
            if (!isDown) return;
            const dx = e.clientX - lastX;
            const dy = e.clientY - lastY;
            lastX = e.clientX;
            lastY = e.clientY;
            movedDist += Math.abs(dx) + Math.abs(dy);

            state.dragY += dx * 0.0075;
            state.dragX = Math.max(-0.45, Math.min(0.55, state.dragX + dy * 0.005));
            state.velY = dx * 0.0075;
            state.velX = dy * 0.004;
        });

        window.addEventListener("pointerup", function (e) {
            if (!isDown) return;
            isDown = false;
            if (movedDist < 6 && typeof onClickTap === "function") {
                const rect = stageEl.getBoundingClientRect();
                if (
                    e.clientX >= rect.left &&
                    e.clientX <= rect.right &&
                    e.clientY >= rect.top &&
                    e.clientY <= rect.bottom
                ) {
                    onClickTap(e);
                }
            }
        });

        stageEl.addEventListener("dblclick", function () {
            state.dragY = 0;
            state.dragX = 0;
            state.velY = 0.06;
            state.velX = 0;
        });
    }

    function healthHex(healthState) {
        if (healthState === "error") return 0xef4444;
        if (healthState === "drift") return 0xf59e0b;
        if (healthState === "healthy") return 0x10b981;
        return 0x64748b;
    }

    function formatBRL(val) {
        return Number(val || 0).toLocaleString("pt-BR", {
            style: "currency",
            currency: "BRL"
        });
    }

    // =========================================================================
    // PALCO #1: HUB ORBITAL 3D DOS 6 MARKETPLACES (DATA-DRIVEN)
    // =========================================================================
    function initHub3DStage(THREE, initialData) {
        const stageEl = document.getElementById("dash-hub-3d-stage");
        const canvasEl = document.getElementById("dash-hub-3d-canvas");
        const tooltipEl = document.getElementById("dash-hub-3d-tooltip");
        if (!stageEl || !canvasEl) return null;

        let renderer;
        try {
            renderer = new THREE.WebGLRenderer({
                canvas: canvasEl,
                alpha: true,
                antialias: !isMobile(),
                powerPreference: "high-performance"
            });
            renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isMobile() ? 1.5 : 2));
            renderer.outputEncoding = THREE.sRGBEncoding;
            renderer.toneMapping = THREE.ACESFilmicToneMapping;
            renderer.toneMappingExposure = isLightMode() ? 1.08 : 1.18;
        } catch (_) {
            stageEl.classList.add("webgl-fallback");
            return null;
        }

        const scene = new THREE.Scene();
        const envTex = buildStudioEnvMap(THREE, renderer);
        if (envTex) scene.environment = envTex;

        const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 80);
        camera.position.set(0, 4.9, 9.8);
        camera.lookAt(0, 0.3, 0);

        const ambLight = new THREE.AmbientLight(0xffffff, isLightMode() ? 0.85 : 0.52);
        scene.add(ambLight);

        const keyLight = new THREE.DirectionalLight(0xffedd5, 1.35);
        keyLight.position.set(6, 10, 7);
        scene.add(keyLight);

        const rimLight = new THREE.PointLight(0x38bdf8, 1.15, 22);
        rimLight.position.set(-7, 4, -6);
        scene.add(rimLight);

        const root = new THREE.Group();
        scene.add(root);

        // Anéis polares de telemetria na base
        const ringMat = new THREE.MeshBasicMaterial({
            color: 0x94a3b8,
            transparent: true,
            opacity: 0.18,
            side: THREE.DoubleSide
        });
        [2.25, 3.55].forEach(function (r) {
            const ring = new THREE.Mesh(new THREE.RingGeometry(r - 0.02, r + 0.02, 64), ringMat);
            ring.rotation.x = -Math.PI / 2;
            ring.position.y = -0.65;
            root.add(ring);
        });

        // Núcleo central de estoque + Halo Fresnel
        const coreGroup = new THREE.Group();
        coreGroup.position.set(0, 0.25, 0);
        root.add(coreGroup);

        const coreMat = new THREE.MeshStandardMaterial({
            color: 0xf97316,
            emissive: 0x9a3412,
            emissiveIntensity: 0.42,
            metalness: 0.65,
            roughness: 0.22
        });
        const coreMesh = new THREE.Mesh(new THREE.IcosahedronGeometry(0.78, 1), coreMat);
        coreGroup.add(coreMesh);

        const coreWire = new THREE.Mesh(
            new THREE.IcosahedronGeometry(0.96, 1),
            new THREE.MeshBasicMaterial({
                color: 0xfdba74,
                wireframe: true,
                transparent: true,
                opacity: 0.28
            })
        );
        coreGroup.add(coreWire);

        const fresnelMat = createFresnelMaterial(THREE, 0xf97316, 0.62);
        const fresnelShell = new THREE.Mesh(new THREE.SphereGeometry(1.16, 28, 28), fresnelMat);
        coreGroup.add(fresnelShell);

        // Partículas Bokeh sutis
        const pCount = isMobile() ? 26 : 48;
        const pPos = new Float32Array(pCount * 3);
        for (let i = 0; i < pCount; i++) {
            const ang = Math.random() * Math.PI * 2;
            const rad = 1.6 + Math.random() * 3.2;
            pPos[i * 3] = Math.cos(ang) * rad;
            pPos[i * 3 + 1] = -0.4 + Math.random() * 2.4;
            pPos[i * 3 + 2] = Math.sin(ang) * rad;
        }
        const pGeo = new THREE.BufferGeometry();
        pGeo.setAttribute("position", new THREE.BufferAttribute(pPos, 3));
        const pMat = new THREE.PointsMaterial({
            size: 0.22,
            map: createSoftParticleTexture(THREE),
            transparent: true,
            opacity: 0.65,
            depthWrite: false,
            blending: THREE.AdditiveBlending
        });
        const particles = new THREE.Points(pGeo, pMat);
        root.add(particles);

        // 6 Nós Orbitais (Pedestal + Torre Proporcional + Cap Luminoso + Arco TubeGeometry + Cometa)
        const nodes = [];
        const pickMeshes = [];
        const orbitRadius = 3.35;
        const cometGeo = new THREE.SphereGeometry(0.085, 12, 12);

        for (let i = 0; i < 6; i++) {
            const angle = (i / 6) * Math.PI * 2 - Math.PI / 2;
            const nx = Math.cos(angle) * orbitRadius;
            const nz = Math.sin(angle) * orbitRadius;

            const nodeGroup = new THREE.Group();
            nodeGroup.position.set(nx, -0.62, nz);
            root.add(nodeGroup);

            const baseMesh = new THREE.Mesh(
                new THREE.CylinderGeometry(0.46, 0.52, 0.14, 24),
                new THREE.MeshStandardMaterial({
                    color: 0x1e293b,
                    metalness: 0.7,
                    roughness: 0.28
                })
            );
            nodeGroup.add(baseMesh);

            const towerMat = new THREE.MeshStandardMaterial({
                color: 0xf97316,
                emissive: 0x7c2d12,
                emissiveIntensity: 0.28,
                metalness: 0.58,
                roughness: 0.22
            });
            const towerGeo = new THREE.CylinderGeometry(0.28, 0.32, 1.0, 20);
            towerGeo.translate(0, 0.5, 0);
            const towerMesh = new THREE.Mesh(towerGeo, towerMat);
            towerMesh.position.y = 0.07;
            towerMesh.userData.nodeIndex = i;
            nodeGroup.add(towerMesh);
            pickMeshes.push(towerMesh);

            const capMat = new THREE.MeshBasicMaterial({ color: 0x10b981 });
            const capRing = new THREE.Mesh(new THREE.TorusGeometry(0.34, 0.038, 12, 28), capMat);
            capRing.rotation.x = Math.PI / 2;
            capRing.position.y = 1.12;
            nodeGroup.add(capRing);

            // Hitbox invisível confortável para clique/hover
            const hitBox = new THREE.Mesh(
                new THREE.CylinderGeometry(0.55, 0.55, 2.6, 12),
                new THREE.MeshBasicMaterial({ visible: false })
            );
            hitBox.position.y = 1.1;
            hitBox.userData.nodeIndex = i;
            nodeGroup.add(hitBox);
            pickMeshes.push(hitBox);

            // Arco parabólico de fibra óptica entre o núcleo e o satélite
            const startVec = new THREE.Vector3(0, 0.25, 0);
            const endVec = new THREE.Vector3(nx, 0.2, nz);
            const midVec = startVec.clone().lerp(endVec, 0.5);
            midVec.y += 1.25;
            const curve = new THREE.QuadraticBezierCurve3(startVec, midVec, endVec);
            const tubeMat = new THREE.MeshBasicMaterial({
                color: 0xf97316,
                transparent: true,
                opacity: 0.26
            });
            const tubeMesh = new THREE.Mesh(new THREE.TubeGeometry(curve, 26, 0.022, 8, false), tubeMat);
            root.add(tubeMesh);

            const cometMat = new THREE.MeshBasicMaterial({ color: 0xffedd5 });
            const comet = new THREE.Mesh(cometGeo, cometMat);
            root.add(comet);

            nodes.push({
                index: i,
                code: "",
                name: "",
                data: null,
                group: nodeGroup,
                towerMesh: towerMesh,
                towerMat: towerMat,
                capRing: capRing,
                capMat: capMat,
                tubeMat: tubeMat,
                curve: curve,
                comet: comet,
                currentHeight: 0.45,
                targetHeight: 0.45,
                speed: 0.28,
                phase: i * 0.17,
                selected: false
            });
        }

        let currentPayload = initialData;
        let hoveredIndex = -1;
        let isVisible = true;
        const pointerNDC = new THREE.Vector2(-99, -99);
        const raycaster = new THREE.Raycaster();
        const projVec = new THREE.Vector3();

        const dragState = { dragY: 0, dragX: 0, velY: 0, velX: 0 };

        function syncNodesWithData(payload) {
            currentPayload = payload;
            const channels = (payload && payload.channels) || [];
            const selectedChannel = (payload && payload.filters && payload.filters.channel) || "all";
            const summary = (payload && payload.summary) || {};

            // Saúde global reflete na cor do halo Fresnel central
            const coreHex =
                summary.ruptura_critica_count > 0
                    ? 0xef4444
                    : summary.baixo_estoque > 0
                    ? 0xf59e0b
                    : 0xf97316;
            fresnelMat.uniforms.uColor.value.setHex(coreHex);

            const maxOrders = Math.max(
                1,
                ...channels.map(function (c) {
                    return Number(c.orders || 0);
                })
            );

            nodes.forEach(function (node, idx) {
                const ch = channels[idx];
                if (!ch) return;
                node.code = ch.code;
                node.name = ch.name;
                node.data = ch;
                node.selected = selectedChannel !== "all" && selectedChannel === ch.code;

                const ratio =
                    ch.share_pct > 0
                        ? ch.share_pct / 100
                        : Number(ch.orders || 0) / maxOrders;
                node.targetHeight = 0.35 + Math.min(1.0, Math.max(0.06, ratio)) * 1.95;
                node.speed = 0.22 + Math.min(0.65, Number(ch.orders || 0) * 0.08);

                const hColor = healthHex(ch.health_state);
                node.capMat.color.setHex(hColor);

                if (node.selected) {
                    node.towerMat.color.setHex(0xf97316);
                    node.towerMat.emissive.setHex(0xc2410c);
                    node.towerMat.emissiveIntensity = 0.62;
                    node.tubeMat.opacity = 0.62;
                } else if (selectedChannel !== "all") {
                    node.towerMat.color.setHex(0x475569);
                    node.towerMat.emissive.setHex(0x0f172a);
                    node.towerMat.emissiveIntensity = 0.12;
                    node.tubeMat.opacity = 0.12;
                } else {
                    node.towerMat.color.setHex(ch.orders > 0 ? 0xf97316 : 0x334155);
                    node.towerMat.emissive.setHex(ch.orders > 0 ? 0x9a3412 : 0x0f172a);
                    node.towerMat.emissiveIntensity = ch.orders > 0 ? 0.32 : 0.12;
                    node.tubeMat.opacity = ch.conn_status === "connected" ? 0.32 : 0.1;
                }
            });
        }

        function resize() {
            const w = stageEl.clientWidth || 320;
            const h = stageEl.clientHeight || 280;
            camera.aspect = w / h;
            camera.updateProjectionMatrix();
            renderer.setSize(w, h, false);
        }

        stageEl.addEventListener("pointermove", function (e) {
            const rect = stageEl.getBoundingClientRect();
            if (!rect.width || !rect.height) return;
            pointerNDC.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
            pointerNDC.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
        });

        stageEl.addEventListener("pointerleave", function () {
            pointerNDC.set(-99, -99);
            hoveredIndex = -1;
            if (tooltipEl) tooltipEl.hidden = true;
        });

        attachDragInertia(stageEl, dragState, function () {
            if (hoveredIndex >= 0 && nodes[hoveredIndex] && nodes[hoveredIndex].code) {
                const clickedCode = nodes[hoveredIndex].code;
                const activeCh =
                    (currentPayload && currentPayload.filters && currentPayload.filters.channel) || "all";
                const nextCh = activeCh === clickedCode ? "all" : clickedCode;
                if (typeof window.stoppaDashSelectChannel === "function") {
                    window.stoppaDashSelectChannel(nextCh);
                }
            }
        });

        const io = new IntersectionObserver(
            function (entries) {
                entries.forEach(function (entry) {
                    isVisible = entry.isIntersecting;
                });
            },
            { threshold: 0.05 }
        );
        io.observe(stageEl);
        window.addEventListener("resize", resize);

        syncNodesWithData(initialData);
        resize();

        let clockStart = performance.now();
        function renderFrame(now) {
            requestAnimationFrame(renderFrame);
            if (!isVisible || document.hidden) return;

            const t = (now - clockStart) * 0.001;
            const light = isLightMode();
            renderer.toneMappingExposure = light ? 1.06 : 1.18;
            ambLight.intensity = light ? 0.92 : 0.54;

            if (!prefersReducedMotion) {
                dragState.dragY += dragState.velY;
                dragState.velY *= 0.93;
                dragState.velX *= 0.9;
                root.rotation.y = t * 0.14 + dragState.dragY;
                root.rotation.x = dragState.dragX;

                coreMesh.rotation.y = t * 0.45;
                coreWire.rotation.y = -t * 0.3;
                fresnelMat.uniforms.uPulse.value = 0.88 + Math.sin(t * 2.6) * 0.16;
                particles.rotation.y = -t * 0.06;
            }

            // Raycasting para hover 3D e tooltip HUD
            if (pointerNDC.x > -2) {
                raycaster.setFromCamera(pointerNDC, camera);
                const hits = raycaster.intersectObjects(pickMeshes, false);
                hoveredIndex = hits.length > 0 ? hits[0].object.userData.nodeIndex : -1;
            } else {
                hoveredIndex = -1;
            }

            nodes.forEach(function (node, idx) {
                const isHover = idx === hoveredIndex;
                const goalH = isHover ? node.targetHeight * 1.12 : node.targetHeight;
                node.currentHeight += (goalH - node.currentHeight) * 0.1;
                node.towerMesh.scale.y = Math.max(0.2, node.currentHeight);
                node.capRing.position.y = 0.09 + node.currentHeight;

                if (!prefersReducedMotion) {
                    const u = (t * node.speed + node.phase) % 1;
                    node.curve.getPointAt(u, node.comet.position);
                } else {
                    node.curve.getPointAt(0.5, node.comet.position);
                }
            });

            if (hoveredIndex >= 0 && tooltipEl && nodes[hoveredIndex].data) {
                const n = nodes[hoveredIndex];
                const d = n.data;
                n.capRing.getWorldPosition(projVec);
                projVec.project(camera);
                const px = (projVec.x * 0.5 + 0.5) * stageEl.clientWidth;
                const py = (-projVec.y * 0.5 + 0.5) * stageEl.clientHeight;
                tooltipEl.style.left = Math.max(70, Math.min(stageEl.clientWidth - 70, px)).toFixed(1) + "px";
                tooltipEl.style.top = Math.max(34, Math.min(stageEl.clientHeight - 18, py)).toFixed(1) + "px";

                const extra =
                    currentPayload && currentPayload.is_gestor
                        ? " · " + formatBRL(d.revenue)
                        : " · " + d.units + " un";
                tooltipEl.textContent = d.name + " · " + d.orders + " ped (" + d.share_pct + "%)" + extra;
                tooltipEl.hidden = false;
                stageEl.style.cursor = "pointer";
            } else {
                if (tooltipEl) tooltipEl.hidden = true;
                stageEl.style.cursor = "grab";
            }

            renderer.render(scene, camera);
        }
        requestAnimationFrame(renderFrame);

        return {
            update: syncNodesWithData,
            resize: resize
        };
    }

    // =========================================================================
    // PALCO #2: MATRIZ 3D DE CATEGORIAS (ESTOQUE FÍSICO × UNIDADES VENDIDAS)
    // =========================================================================
    function initCategories3DStage(THREE, initialData) {
        const stageEl = document.getElementById("dash-cat-3d-stage");
        const canvasEl = document.getElementById("dash-cat-3d-canvas");
        const tooltipEl = document.getElementById("dash-cat-3d-tooltip");
        if (!stageEl || !canvasEl) return null;

        let renderer;
        try {
            renderer = new THREE.WebGLRenderer({
                canvas: canvasEl,
                alpha: true,
                antialias: !isMobile(),
                powerPreference: "high-performance"
            });
            renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, isMobile() ? 1.5 : 2));
            renderer.outputEncoding = THREE.sRGBEncoding;
            renderer.toneMapping = THREE.ACESFilmicToneMapping;
            renderer.toneMappingExposure = isLightMode() ? 1.06 : 1.16;
        } catch (_) {
            stageEl.classList.add("webgl-fallback");
            return null;
        }

        const scene = new THREE.Scene();
        const envTex = buildStudioEnvMap(THREE, renderer);
        if (envTex) scene.environment = envTex;

        const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 80);
        camera.position.set(0, 4.4, 9.4);
        camera.lookAt(0, 0.4, 0);

        const ambLight = new THREE.AmbientLight(0xffffff, 0.62);
        scene.add(ambLight);
        const dirLight = new THREE.DirectionalLight(0xffffff, 1.25);
        dirLight.position.set(5, 9, 7);
        scene.add(dirLight);

        const root = new THREE.Group();
        root.rotation.y = -0.28;
        scene.add(root);

        // Plataforma isométrica de base
        const deck = new THREE.Mesh(
            new THREE.BoxGeometry(7.2, 0.16, 3.6),
            new THREE.MeshStandardMaterial({
                color: 0x0f172a,
                metalness: 0.65,
                roughness: 0.32
            })
        );
        deck.position.y = -0.82;
        root.add(deck);

        const gridHelper = new THREE.GridHelper(7.0, 10, 0x334155, 0x1e293b);
        gridHelper.position.y = -0.73;
        gridHelper.scale.z = 0.5;
        root.add(gridHelper);

        const barsGroup = new THREE.Group();
        root.add(barsGroup);

        let barItems = [];
        let pickTargets = [];
        let currentPayload = initialData;
        let isVisible = true;
        const pointerNDC = new THREE.Vector2(-99, -99);
        const raycaster = new THREE.Raycaster();
        const projVec = new THREE.Vector3();
        const dragState = { dragY: -0.24, dragX: 0.05, velY: 0, velX: 0 };

        function rebuildBars(payload) {
            currentPayload = payload;
            while (barsGroup.children.length > 0) {
                const child = barsGroup.children[0];
                child.traverse(function (obj) {
                    if (obj.geometry && typeof obj.geometry.dispose === "function") {
                        obj.geometry.dispose();
                    }
                    if (obj.material) {
                        if (Array.isArray(obj.material)) {
                            obj.material.forEach(function (m) {
                                if (m && typeof m.dispose === "function") m.dispose();
                            });
                        } else if (typeof obj.material.dispose === "function") {
                            obj.material.dispose();
                        }
                    }
                });
                barsGroup.remove(child);
            }
            barItems = [];
            pickTargets = [];

            const cats = ((payload && payload.categories) || []).slice(0, 6);
            if (!cats.length) return;

            const maxVal = Math.max(
                1,
                ...cats.map(function (c) {
                    return Math.max(Number(c.stock_units || 0), Number(c.sold_units || 0));
                })
            );

            const spacing = Math.min(1.15, 5.8 / Math.max(1, cats.length));
            const startX = -((cats.length - 1) * spacing) / 2;

            cats.forEach(function (cat, idx) {
                const gx = startX + idx * spacing;
                const slot = new THREE.Group();
                slot.position.set(gx, -0.74, 0);
                barsGroup.add(slot);

                const stockGeo = new THREE.BoxGeometry(0.32, 1.0, 0.32);
                stockGeo.translate(0, 0.5, 0);
                const stockMat = new THREE.MeshStandardMaterial({
                    color: 0x38bdf8,
                    emissive: 0x075985,
                    emissiveIntensity: 0.25,
                    metalness: 0.55,
                    roughness: 0.24
                });
                const stockBar = new THREE.Mesh(stockGeo, stockMat);
                stockBar.position.set(-0.19, 0, -0.1);
                stockBar.scale.y = 0.1;
                slot.add(stockBar);

                const soldGeo = new THREE.BoxGeometry(0.32, 1.0, 0.32);
                soldGeo.translate(0, 0.5, 0);
                const soldMat = new THREE.MeshStandardMaterial({
                    color: 0xf97316,
                    emissive: 0x9a3412,
                    emissiveIntensity: 0.38,
                    metalness: 0.52,
                    roughness: 0.2
                });
                const soldBar = new THREE.Mesh(soldGeo, soldMat);
                soldBar.position.set(0.19, 0, 0.12);
                soldBar.scale.y = 0.1;
                slot.add(soldBar);

                const hit = new THREE.Mesh(
                    new THREE.BoxGeometry(0.88, 2.9, 0.9),
                    new THREE.MeshBasicMaterial({ visible: false })
                );
                hit.position.y = 1.3;
                hit.userData.catIndex = idx;
                slot.add(hit);
                pickTargets.push(hit);

                const targetStockH = 0.22 + (Number(cat.stock_units || 0) / maxVal) * 2.25;
                const targetSoldH = 0.16 + (Number(cat.sold_units || 0) / maxVal) * 2.25;

                barItems.push({
                    cat: cat,
                    slot: slot,
                    stockBar: stockBar,
                    soldBar: soldBar,
                    stockMat: stockMat,
                    soldMat: soldMat,
                    curStockH: 0.12,
                    curSoldH: 0.12,
                    targetStockH: targetStockH,
                    targetSoldH: targetSoldH
                });
            });
        }

        function resize() {
            const w = stageEl.clientWidth || 320;
            const h = stageEl.clientHeight || 280;
            camera.aspect = w / h;
            camera.updateProjectionMatrix();
            renderer.setSize(w, h, false);
        }

        stageEl.addEventListener("pointermove", function (e) {
            const rect = stageEl.getBoundingClientRect();
            if (!rect.width || !rect.height) return;
            pointerNDC.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
            pointerNDC.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
        });

        stageEl.addEventListener("pointerleave", function () {
            pointerNDC.set(-99, -99);
            if (tooltipEl) tooltipEl.hidden = true;
        });

        attachDragInertia(stageEl, dragState, null);

        const io = new IntersectionObserver(
            function (entries) {
                entries.forEach(function (entry) {
                    isVisible = entry.isIntersecting;
                });
            },
            { threshold: 0.05 }
        );
        io.observe(stageEl);
        window.addEventListener("resize", resize);

        rebuildBars(initialData);
        resize();

        function renderFrame() {
            requestAnimationFrame(renderFrame);
            if (!isVisible || document.hidden) return;

            const light = isLightMode();
            deck.material.color.setHex(light ? 0xe2e8f0 : 0x0f172a);
            ambLight.intensity = light ? 0.92 : 0.62;

            if (!prefersReducedMotion) {
                dragState.dragY += dragState.velY;
                dragState.velY *= 0.92;
                root.rotation.y = dragState.dragY;
                root.rotation.x = dragState.dragX;
            }

            let hoveredCat = -1;
            if (pointerNDC.x > -2 && pickTargets.length) {
                raycaster.setFromCamera(pointerNDC, camera);
                const hits = raycaster.intersectObjects(pickTargets, false);
                hoveredCat = hits.length > 0 ? hits[0].object.userData.catIndex : -1;
            }

            barItems.forEach(function (b, idx) {
                const boost = idx === hoveredCat ? 1.1 : 1.0;
                b.curStockH += (b.targetStockH * boost - b.curStockH) * 0.12;
                b.curSoldH += (b.targetSoldH * boost - b.curSoldH) * 0.12;
                b.stockBar.scale.y = Math.max(0.12, b.curStockH);
                b.soldBar.scale.y = Math.max(0.12, b.curSoldH);
                b.soldMat.emissiveIntensity = idx === hoveredCat ? 0.68 : 0.36;
            });

            if (hoveredCat >= 0 && tooltipEl && barItems[hoveredCat]) {
                const item = barItems[hoveredCat];
                projVec.set(0, Math.max(item.curStockH, item.curSoldH) + 0.25, 0);
                item.slot.localToWorld(projVec);
                projVec.project(camera);
                const px = (projVec.x * 0.5 + 0.5) * stageEl.clientWidth;
                const py = (-projVec.y * 0.5 + 0.5) * stageEl.clientHeight;
                tooltipEl.style.left = Math.max(76, Math.min(stageEl.clientWidth - 76, px)).toFixed(1) + "px";
                tooltipEl.style.top = Math.max(32, Math.min(stageEl.clientHeight - 16, py)).toFixed(1) + "px";

                const c = item.cat;
                const revPart =
                    currentPayload && currentPayload.is_gestor ? " · " + formatBRL(c.revenue) : "";
                tooltipEl.textContent =
                    c.name + " · Est: " + c.stock_units + " un · Vend: " + c.sold_units + " un" + revPart;
                tooltipEl.hidden = false;
            } else if (tooltipEl) {
                tooltipEl.hidden = true;
            }

            renderer.render(scene, camera);
        }
        requestAnimationFrame(renderFrame);

        return {
            update: rebuildBars,
            resize: resize
        };
    }

    // Expõe inicializador e atualizador global para dashboard.js
    let hubController = null;
    let catController = null;

    window.stoppaInitDashboard3D = function (initialData) {
        if (typeof window.THREE === "undefined") return;
        if (!hubController) {
            hubController = initHub3DStage(window.THREE, initialData);
        } else {
            hubController.update(initialData);
        }
        if (!catController) {
            catController = initCategories3DStage(window.THREE, initialData);
        } else {
            catController.update(initialData);
        }
    };

    window.stoppaUpdateDashboard3D = function (nextData) {
        if (hubController) hubController.update(nextData);
        if (catController) catController.update(nextData);
    };

    window.stoppaResizeDashboard3D = function () {
        if (hubController) hubController.resize();
        if (catController) catController.resize();
    };
})();
