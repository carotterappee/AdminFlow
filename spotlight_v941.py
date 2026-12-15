
import streamlit as st

from html import escape


# ==========================================
# ADMINFLOW - SPOTLIGHT EXPERIENCE
# ==========================================

TARGETS = {

    "Votre espace actif":
        ".af-company",

    "Choisir votre espace de travail":
        ".st-key-af9_workspace_selector",

    "Invitez votre équipe":
        ".st-key-af_nav_apartment button",

    "Votre tableau de bord":
        ".st-key-af_nav_dashboard button",

    "Importer des données":
        ".st-key-af_nav_upload button",

    "Centre documentaire":
        ".st-key-af_nav_folder_open button",

    "Contrôler votre facturation":
        ".st-key-af_nav_verified_user button",

    "Centre opérationnel":
        ".st-key-af_nav_work button",

    "Connecter vos outils":
        ".st-key-af_nav_mail button",

    "Sauvegardes Cloud":
        ".st-key-af_nav_cloud_upload button",

    "Consulter les archives":
        ".st-key-af94_reader_archives button",

    "Mes dossiers personnels":
        ".st-key-af98_nav_dossiers button",

    "Mon calendrier professionnel":
        ".st-key-af98_nav_calendar button",

    "Votre messagerie personnelle":
        ".st-key-af98_nav_messages button",

    "Mes notifications":
        ".st-key-af98_nav_notifications button",

    "Confidentialité":
        ".af-profile"
}


CARD_STYLE = """
<style>

.af941-card {

    background: #FFFFFF;

    border: 1px solid #DCE3EA;

    border-radius: 18px;

    padding: 26px;

    box-sizing: border-box;

    width: 100%;

    box-shadow: 0 4px 18px rgba(15,23,42,.04);

}

.af941-card .af-guide-icon {

    margin: 0 0 20px 0;

}

.af941-card .af-guide-title {

    margin: 0 0 12px 0;

}

.af941-card .af-guide-text {

    margin-bottom: 20px;

}

.af941-card .af-guide-tip {

    display: block;

    box-sizing: border-box;

    width: 100%;

    padding: 17px 20px;

    margin: 0;

    border-left: 4px solid #059669;

    border-radius: 10px;

    background: #F1F5F9;

    line-height: 1.65;

}

.af941-tip-label {

    display: block;

    font-weight: 700;

    color: #14263D;

    margin-bottom: 5px;

}

@media (max-width: 640px) {

    .af941-card {

        padding: 18px;

    }

}

</style>
"""


def render_card(icon, title, description, tip):

    st.html(
        CARD_STYLE + f"""
<div class="af941-card">

    <div class="af-guide-icon">
        {escape(icon)}
    </div>

    <div class="af-guide-title">
        {escape(title)}
    </div>

    <div class="af-guide-text">
        {escape(description)}
    </div>

    <div class="af-guide-tip">

        <span class="af941-tip-label">
            Conseil AdminFlow
        </span>

        {escape(tip)}

    </div>

</div>
"""
    )


# ==========================================
# MOTEUR D'ECLAIRAGE
# ==========================================


SCRIPT = r"""
<style>

.af942-modal {

    position: fixed !important;
    top: 50% !important;
    left: var(--af942-left) !important;
    width: var(--af942-width) !important;
    max-width: var(--af942-width) !important;
    max-height: calc(100dvh - 48px) !important;

    transform: translateY(-50%) !important;

    background: #F8FAFC !important;
    border: 1px solid #E2E8F0 !important;
    border-radius: 22px !important;

    padding: 22px !important;
    box-sizing: border-box !important;

    overflow-y: auto !important;
    overscroll-behavior: contain !important;

    box-shadow: 0 20px 70px rgba(0,0,0,.25);

    z-index: 2147483646 !important;
}

.af942-modal .af941-card {

    padding: 22px;
}

.af942-modal .af-guide-icon {

    width: 48px;
    height: 48px;
    font-size: 24px;
    margin-bottom: 12px;
}

.af942-modal .af-guide-title {

    font-size: 25px;
}

.af942-modal .af-guide-tip {

    margin: 0;
    padding: 14px 18px;
}

</style>

<script>

(() => {

    if (window.__af941Stop) {
        window.__af941Stop();
    }

    const marker = document.getElementById(
        "af941-spotlight-marker"
    );

    if (!marker) return;

    const selector = marker.dataset.target;

    const panel = marker.closest(
        ".st-key-af941_stage"
    ) || document.querySelector(
        ".st-key-af941_stage"
    );

    if (!panel) return;

    const ns = "http://www.w3.org/2000/svg";

    function element(tag, attributes = {}) {

        const node = document.createElementNS(ns, tag);

        for (const [key, value] of Object.entries(attributes)) {

            node.setAttribute(key, value);
        }

        return node;
    }


    // ======================================
    // CALQUE AU-DESSUS DE TOUTE L'APPLICATION
    // ======================================

    const svg = element("svg", {

        id: "af942-overlay",

        "aria-hidden": "true"
    });

    svg.style.cssText = `
        position:fixed !important;
        inset:0 !important;
        width:100% !important;
        height:100% !important;
        z-index:2147483647 !important;
        pointer-events:none !important;
        display:none;
    `;


    const defs = element("defs");

    const mask = element("mask", {

        id: "af942-mask",

        maskUnits: "userSpaceOnUse",

        maskContentUnits: "userSpaceOnUse",

        "mask-type": "luminance",

        x: 0,

        y: 0
    });


    const background = element("rect", {

        fill: "white",

        x: 0,

        y: 0
    });


    const focus = element("rect", {

        rx: 14,

        fill: "black"
    });


    const panelHole = element("rect", {

        rx: 22,

        fill: "black"
    });


    mask.append(background, focus, panelHole);

    defs.append(mask);

    svg.append(defs);


    const shade = element("rect", {

        x: 0,

        y: 0,

        fill: "#071120",

        "fill-opacity": ".73",

        mask: "url(#af942-mask)"
    });


    const glow = element("rect", {

        rx: 14,

        fill: "none",

        stroke: "#34D399",

        "stroke-width": 3
    });

    glow.style.filter =

        "drop-shadow(0 0 9px rgba(52,211,153,1))";


    svg.append(shade, glow);

    document.body.append(svg);


    let frame = 0;

    let stopped = false;

    let active = false;

    let previousTarget = null;

    let lastScroll = 0;


    // ======================================
    // VERROUILLAGE DE LA SOURIS
    // ======================================

    function insidePanel(event) {

        return event.composedPath().includes(panel);
    }


    function block(event) {

        if (!active || stopped) return;

        if (!marker.isConnected) {

            stop();

            return;
        }

        if (insidePanel(event)) return;

        event.preventDefault();

        event.stopImmediatePropagation();
    }


    const blockedEvents = [

        "pointerdown",

        "pointerup",

        "mousedown",

        "mouseup",

        "click",

        "dblclick",

        "contextmenu",

        "touchstart",

        "touchend",

        "wheel",

        "touchmove"

    ];


    for (const name of blockedEvents) {

        window.addEventListener(

            name,

            block,

            {
                capture: true,
                passive: false
            }
        );
    }


    // ======================================
    // VERROUILLAGE DU CLAVIER
    // ======================================

    function controls() {

        return Array.from(

            panel.querySelectorAll(

                'button:not([disabled]),' +

                'input:not([disabled]),' +

                '[role="switch"],' +

                '[tabindex="0"]'
            )

        ).filter(node =>

            node.getClientRects().length > 0 &&

            node.getAttribute("aria-disabled") !== "true"
        );
    }


    function keyboard(event) {

        if (!active || stopped) return;

        if (event.key === "Tab") {

            const items = controls();

            if (!items.length) {

                event.preventDefault();

                return;
            }

            const first = items[0];

            const last = items[items.length - 1];

            const selected = document.activeElement;


            if (!panel.contains(selected)) {

                event.preventDefault();

                first.focus();

            } else if (

                event.shiftKey && selected === first

            ) {

                event.preventDefault();

                last.focus();

            } else if (

                !event.shiftKey && selected === last

            ) {

                event.preventDefault();

                first.focus();
            }

            return;
        }

        block(event);
    }


    function focusGuard(event) {

        if (!active || stopped) return;

        if (!panel.contains(event.target)) {

            const first = controls()[0];

            if (first) {

                first.focus({
                    preventScroll: true
                });
            }
        }
    }


    window.addEventListener(

        "keydown",

        keyboard,

        true
    );

    window.addEventListener(

        "focusin",

        focusGuard,

        true
    );


    // ======================================
    // GEOMETRIE DE L'ECLAIRAGE
    // ======================================

    function setRect(node, rect) {

        node.setAttribute("x", rect.x);

        node.setAttribute("y", rect.y);

        node.setAttribute("width", rect.w);

        node.setAttribute("height", rect.h);
    }


    function clipped(rect, padding, bounds) {

        const left = Math.max(

            bounds.left,

            rect.left - padding
        );

        const top = Math.max(

            bounds.top,

            rect.top - padding
        );

        const right = Math.min(

            bounds.right,

            rect.right + padding
        );

        const bottom = Math.min(

            bounds.bottom,

            rect.bottom + padding
        );

        return {

            x: left,

            y: top,

            w: Math.max(0, right - left),

            h: Math.max(0, bottom - top)
        };
    }


    function deactivate() {

        active = false;

        svg.style.display = "none";

        panel.classList.remove("af942-modal");

        marker.style.display = "none";
    }


    // ======================================
    // NETTOYAGE EN FIN DE GUIDE
    // ======================================

    function stop() {

        if (stopped) return;

        stopped = true;

        deactivate();

        cancelAnimationFrame(frame);

        svg.remove();

        panel.style.removeProperty("--af942-left");

        panel.style.removeProperty("--af942-width");


        for (const name of blockedEvents) {

            window.removeEventListener(

                name,

                block,

                true
            );
        }

        window.removeEventListener(

            "keydown",

            keyboard,

            true
        );

        window.removeEventListener(

            "focusin",

            focusGuard,

            true
        );


        if (window.__af941Stop === stop) {

            delete window.__af941Stop;
        }
    }


    window.__af941Stop = stop;


    // ======================================
    // POSITIONNEMENT FIXE DU GUIDE
    // ======================================

    function render() {

        if (stopped) return;

        if (

            !marker.isConnected ||

            !panel.isConnected ||

            marker.dataset.target !== selector

        ) {

            stop();

            return;
        }


        frame = requestAnimationFrame(render);


        const w = document.documentElement.clientWidth;

        const h = window.innerHeight;


        const sidebar = document.querySelector(

            '[data-testid="stSidebar"]'
        );


        const sb = sidebar

            ? sidebar.getBoundingClientRect()

            : {left:0, top:0, right:0, bottom:0};


        const sidebarRight = Math.max(

            0,

            Math.min(w, sb.right)
        );


        const available = w - sidebarRight;


        // Sur mobile, conserver le guide classique.

        if (

            w < 768 ||

            available < 440 ||

            h < 360

        ) {

            deactivate();

            return;
        }


        const panelWidth = Math.min(

            880,

            available - 48
        );


        const panelLeft = sidebarRight +

            (available - panelWidth) / 2;


        panel.style.setProperty(

            "--af942-left",

            panelLeft + "px"
        );


        panel.style.setProperty(

            "--af942-width",

            panelWidth + "px"
        );


        panel.classList.add("af942-modal");


        // ==================================
        // DEFILEMENT AUTOMATIQUE DU MENU
        // ==================================

        const target = selector

            ? document.querySelector(selector)

            : null;


        if (

            target &&

            target !== previousTarget

        ) {

            previousTarget = target;

            target.scrollIntoView({

                block: "nearest",

                inline: "nearest",

                behavior: "instant"
            });

            lastScroll = performance.now();
        }


        const viewport = {

            left: 0,

            top: 0,

            right: w,

            bottom: h
        };


        let targetVisible = false;

        let light = {

            x: 0,

            y: 0,

            w: 0,

            h: 0
        };


        if (target) {

            const tr = target.getBoundingClientRect();


            const bounds = {

                left: Math.max(0, sb.left),

                top: Math.max(0, sb.top),

                right: Math.min(w, sb.right),

                bottom: Math.min(h, sb.bottom)
            };


            light = clipped(

                tr,

                7,

                bounds
            );


            targetVisible = (

                light.w > 20 &&

                light.h > 15 &&

                tr.width > 0 &&

                tr.height > 0
            );


            if (

                !targetVisible &&

                sidebarRight > 100 &&

                performance.now() - lastScroll > 600

            ) {

                lastScroll = performance.now();

                target.scrollIntoView({

                    block: "center",

                    inline: "nearest",

                    behavior: "instant"
                });
            }
        }


        if (selector && !targetVisible) {

            marker.textContent =

                "Élément momentanément hors écran. " +

                "Vous pouvez désactiver l'éclairage " +

                "pour rouvrir le menu.";

            marker.style.display = "block";

            marker.style.color = "#64748B";

            marker.style.fontSize = "12px";

        } else {

            marker.style.display = "none";
        }


        const instructions = clipped(

            panel.getBoundingClientRect(),

            5,

            viewport
        );


        if (

            instructions.w < 100 ||

            instructions.h < 40

        ) {

            active = false;

            svg.style.display = "none";

            return;
        }


        svg.setAttribute(

            "viewBox",

            `0 0 ${w} ${h}`
        );


        mask.setAttribute("width", w);

        mask.setAttribute("height", h);

        background.setAttribute("width", w);

        background.setAttribute("height", h);

        shade.setAttribute("width", w);

        shade.setAttribute("height", h);


        setRect(focus, light);

        setRect(glow, light);

        setRect(panelHole, instructions);


        glow.style.display = targetVisible

            ? "block"

            : "none";


        svg.style.display = "block";


        if (!active) {

            active = true;

            const first = controls()[0];

            if (first) {

                first.focus({
                    preventScroll: true
                });
            }
        }
    }


    render();

})();

</script>
"""


def render_spotlight(title):

    selector = TARGETS.get(title, "")

    enabled = st.toggle(

        "Mode guidé immersif",

        value=True,

        key="af941_spotlight_enabled"
    )

    if not enabled:

        return

    html = (

        '<div id="af941-spotlight-marker" '

        'style="display:none" '

        f'data-target="{escape(selector, quote=True)}" '

        f'data-step="{escape(title, quote=True)}">'

        '</div>'
    )

    try:

        st.html(

            html + SCRIPT,

            unsafe_allow_javascript=True
        )

    except TypeError:

        st.caption(

            "Le mode immersif nécessite une "

            "version récente de Streamlit."
        )

