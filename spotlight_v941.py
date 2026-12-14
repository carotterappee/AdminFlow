
import streamlit as st

from html import escape


# ==========================================
# ADMINFLOW - SPOTLIGHT EXPERIENCE
# ==========================================

TARGETS = {

    "Votre espace entreprise":
        ".af-company",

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

    const ns = "http://www.w3.org/2000/svg";

    const svg = document.createElementNS(ns, "svg");

    svg.id = "af941-overlay";

    svg.setAttribute("aria-hidden", "true");

    Object.assign(svg.style, {

        position: "fixed",

        top: "0",

        left: "0",

        width: "100vw",

        height: "100vh",

        zIndex: "9999",

        pointerEvents: "none",

        display: "none"

    });


    function element(tag, attributes) {

        const node = document.createElementNS(ns, tag);

        for (const [key, value] of Object.entries(attributes)) {

            node.setAttribute(key, value);

        }

        return node;

    }


    const defs = element("defs", {});

    const mask = element("mask", {

        id: "af941-mask",

        maskUnits: "userSpaceOnUse",

        maskContentUnits: "userSpaceOnUse",

        x: "0",

        y: "0"

    });

    const background = element("rect", {

        x: "0",

        y: "0",

        fill: "white"

    });


    // Zone lumineuse autour de l'element explique.

    const focus = element("rect", {

        rx: "14",

        fill: "black"

    });


    // Zone lumineuse autour des instructions.

    const panelHole = element("rect", {

        rx: "16",

        fill: "black"

    });


    mask.append(background, focus, panelHole);

    defs.append(mask);

    svg.append(defs);


    // Assombrissement general.

    const shade = element("rect", {

        x: "0",

        y: "0",

        fill: "#0F172A",

        "fill-opacity": "0.68",

        mask: "url(#af941-mask)"

    });

    svg.append(shade);


    // Halo lumineux.

    const glow = element("rect", {

        rx: "14",

        fill: "none",

        stroke: "#34D399",

        "stroke-width": "3",

        "vector-effect": "non-scaling-stroke"

    });

    glow.style.filter =

        "drop-shadow(0 0 7px rgba(52,211,153,.9))";

    svg.append(glow);

    document.body.append(svg);


    let frame = 0;

    let stopped = false;

    let previousTarget = null;

    let previousGeometry = "";


    function stop() {

        stopped = true;

        cancelAnimationFrame(frame);

        svg.remove();

        if (window.__af941Stop === stop) {

            delete window.__af941Stop;

        }

    }

    window.__af941Stop = stop;


    function setRect(node, rect) {

        node.setAttribute("x", rect.x);

        node.setAttribute("y", rect.y);

        node.setAttribute("width", rect.w);

        node.setAttribute("height", rect.h);

    }


    function clippedRect(rect, padding, bounds) {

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


    function render() {

        if (stopped) return;

        if (

            !marker.isConnected ||

            marker.dataset.target !== selector

        ) {

            stop();

            return;

        }


        frame = requestAnimationFrame(render);


        const target = document.querySelector(selector);

        const panel = document.querySelector(

            ".st-key-af941_stage"

        );


        if (!target || !panel) {

            svg.style.display = "none";

            return;

        }


        const w = document.documentElement.clientWidth;

        const h = window.innerHeight;


        // Sur petit ecran le guide classique reste utilisable.

        if (w < 768) {

            svg.style.display = "none";

            return;

        }


        if (target !== previousTarget) {

            previousTarget = target;

            target.scrollIntoView({

                block: "nearest",

                inline: "nearest",

                behavior: "auto"

            });

        }


        const tr = target.getBoundingClientRect();

        const pr = panel.getBoundingClientRect();

        const sidebar = target.closest(

            '[data-testid="stSidebar"]'

        );


        const viewport = {

            left: 0,

            top: 0,

            right: w,

            bottom: h

        };


        let bounds = viewport;

        if (sidebar) {

            const sb = sidebar.getBoundingClientRect();

            bounds = {

                left: Math.max(0, sb.left),

                top: Math.max(0, sb.top),

                right: Math.min(w, sb.right),

                bottom: Math.min(h, sb.bottom)

            };

        }


        const light = clippedRect(

            tr, 6, bounds

        );

        const instructions = clippedRect(

            pr, 10, viewport

        );


        // Ne pas assombrir la page si la cible
        // ou le guide ne sont plus visibles.

        if (

            light.w < 20 ||

            light.h < 15 ||

            instructions.w < 100 ||

            instructions.h < 20

        ) {

            svg.style.display = "none";

            return;

        }


        const geometry = JSON.stringify([

            w, h, light, instructions

        ]);


        if (geometry !== previousGeometry) {

            previousGeometry = geometry;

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

        }

        svg.style.display = "block";

    }

    render();

})();

</script>
"""


def render_spotlight(title):

    selector = TARGETS.get(title)

    if not selector:

        return

    enabled = st.toggle(
        "Mettre en lumière la fonctionnalité",
        value=True,
        key="af941_spotlight_enabled"
    )

    if not enabled:

        return

    html = (
        '<div id="af941-spotlight-marker" '
        'style="display:none" '
        f'data-target="{escape(selector, quote=True)}">'
        '</div>'
    )

    try:

        st.html(
            html + SCRIPT,
            unsafe_allow_javascript=True
        )

    except TypeError:

        st.caption(
            "Le mode Spotlight nécessite une "
            "version plus récente de Streamlit."
        )

