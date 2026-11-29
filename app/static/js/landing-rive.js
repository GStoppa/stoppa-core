/**
 * STOPPA CORE — Ponte Oficial Rive (@rive-app/canvas)
 * Inicializa automaticamente arquivos .riv declarados via [data-rive-src] quando presentes
 * em /static/rive/, sincronizando State Machines com eventos de venda, conflito, hover, RBAC e tema.
 * Enquanto o arquivo .riv opcional não estiver presente, preserva o palco vetorial nativo limpo.
 */
document.addEventListener("DOMContentLoaded", () => {
    const instances = [];

    function isLightTheme() {
        return document.documentElement.getAttribute("data-theme") === "light";
    }

    function setInput(entry, name, value) {
        if (!entry || !entry.inputs) return;
        const inp = entry.inputs[name];
        if (!inp) return;
        if (typeof value === "undefined" && typeof inp.fire === "function") {
            inp.fire();
        } else {
            inp.value = value;
        }
    }

    window.stoppaRiveBus = {
        notifySale(channelIndex = 0) {
            instances.forEach((inst) => {
                setInput(inst, "canalAtivo", channelIndex);
                setInput(inst, "dispararVenda");
            });
        },
        notifyConflict() {
            instances.forEach((inst) => {
                setInput(inst, "conflitoTrigger");
            });
        },
        notifyRole(roleIndex = 0) {
            instances.forEach((inst) => {
                setInput(inst, "cargoAtivo", roleIndex);
            });
        },
        syncTheme(light) {
            instances.forEach((inst) => {
                setInput(inst, "isLightMode", Boolean(light));
            });
        }
    };

    const themeObs = new MutationObserver(() => {
        window.stoppaRiveBus.syncTheme(isLightTheme());
    });
    themeObs.observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["data-theme"]
    });

    if (!window.rive || typeof window.rive.Rive !== "function") {
        return;
    }

    const slots = document.querySelectorAll("[data-rive-src]");
    slots.forEach(async (slot) => {
        const src = slot.dataset.riveSrc;
        const stateMachine = slot.dataset.riveStateMachine || "StoppaStateMachine";
        if (!src) return;

        try {
            const headResp = await fetch(src, { method: "HEAD" });
            if (!headResp.ok) return;
        } catch (_) {
            return;
        }

        const canvas = document.createElement("canvas");
        canvas.className = "rive-mounted-canvas";
        canvas.setAttribute("aria-hidden", "true");
        slot.appendChild(canvas);

        const riveInstance = new window.rive.Rive({
            src,
            canvas,
            autoplay: true,
            stateMachines: stateMachine,
            onLoad: () => {
                riveInstance.resizeDrawingSurfaceToCanvas();
                const rawInputs = riveInstance.stateMachineInputs(stateMachine) || [];
                const inputMap = {};
                rawInputs.forEach((i) => {
                    inputMap[i.name] = i;
                });
                const entry = { riveInstance, inputs: inputMap };
                instances.push(entry);
                slot.classList.add("has-rive-active");
                setInput(entry, "isLightMode", isLightTheme());

                slot.addEventListener("pointerenter", () => setInput(entry, "hoverAtivo", true));
                slot.addEventListener("pointerleave", () => setInput(entry, "hoverAtivo", false));
            }
        });

        window.addEventListener("resize", () => {
            riveInstance.resizeDrawingSurfaceToCanvas();
        });
    });
});
