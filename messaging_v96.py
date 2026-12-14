
import streamlit as st

from html import escape
from datetime import datetime, timezone

from archive_v8 import api, CloudError


# ==========================================
# ADMINFLOW V0.9.6 - INTERNAL MESSAGING
# ==========================================

TABLE = "/rest/v1/af96_messages"

PAGE_SIZE = 50

ROLES = {

    "owner": "Administrateur",
    "manager": "Gestionnaire",
    "viewer": "Lecteur"

}


STYLE = """
<style>

.af96-chat {

    background: #FFFFFF;

    border: 1px solid #E2E8F0;

    border-radius: 16px;

    padding: 18px;

    height: 420px;

    overflow-y: auto;

    display: flex;

    flex-direction: column-reverse;

    gap: 14px;

    box-sizing: border-box;

}

.af96-message {

    max-width: 82%;

    padding: 12px 16px;

    border-radius: 15px;

    font-size: 14px;

    line-height: 1.6;

    color: #14263D;

    white-space: pre-wrap;

    overflow-wrap: anywhere;

    flex-shrink: 0;

}

.af96-sent {

    background: #DDF2E9;

    align-self: flex-end;

    border-bottom-right-radius: 4px;

}

.af96-received {

    background: #F1F5F9;

    align-self: flex-start;

    border-bottom-left-radius: 4px;

}

.af96-time {

    display: block;

    font-size: 10px;

    color: #64748B;

    margin-top: 6px;

    text-align: right;

}

.af96-empty {

    color: #64748B;

    text-align: center;

    margin: auto;

}

.af96-header {

    background: #FFFFFF;

    border: 1px solid #E2E8F0;

    padding: 15px;

    border-radius: 14px;

    display: flex;

    align-items: center;

    gap: 12px;

}

.af96-avatar {

    width: 44px;

    height: 44px;

    min-width: 44px;

    border-radius: 50%;

    background: linear-gradient(
        135deg,#14263D,#059669
    );

    color: white;

    display: flex;

    align-items: center;

    justify-content: center;

    font-weight: 700;

}

.af96-name {

    font-size: 16px;

    font-weight: 700;

    color: #14263D;

    overflow-wrap: anywhere;

}

.af96-position {

    color: #64748B;

    font-size: 12px;

}

</style>
"""


# ==========================================
# DONNEES
# ==========================================

def directory(org_id):

    return api(

        "POST",

        "/rest/v1/rpc/af96_directory",

        body={
            "p_org": org_id
        }

    ) or []


def messages(org_id, uid, peer, page=0):

    filters = (

        f"(and(sender_id.eq.{uid},"

        f"recipient_id.eq.{peer}),"

        f"and(sender_id.eq.{peer},"

        f"recipient_id.eq.{uid}))"

    )

    return api(

        "GET",

        TABLE,

        params={

            "organization_id": "eq." + org_id,

            "or": filters,

            "select": (
                "id,sender_id,recipient_id,"
                "content,created_at,read_at"
            ),

            "order": "created_at.desc,id.desc",

            "limit": PAGE_SIZE,

            "offset": page * PAGE_SIZE

        }

    ) or []


def send_message(org_id, peer, content):

    content = content.strip()

    if not 1 <= len(content) <= 4000:

        raise ValueError(

            "Le message doit contenir "
            "entre 1 et 4 000 caractères."

        )

    api(

        "POST",

        TABLE,

        body={

            "organization_id": org_id,

            "recipient_id": peer,

            "content": content

        },

        prefer="return=minimal"

    )


def mark_read(org_id, peer, rows, uid):

    ids = [

        message["id"]

        for message in rows

        if message["recipient_id"] == uid

        and not message.get("read_at")

    ]

    if not ids:

        return

    api(

        "POST",

        "/rest/v1/rpc/af96_mark_read",

        body={

            "p_org": org_id,

            "p_peer": peer,

            "p_ids": ids

        }

    )


# ==========================================
# AFFICHAGE
# ==========================================

def initials(name):

    words = name.split()

    if len(words) >= 2:

        return (
            words[0][0]
            + words[-1][0]
        ).upper()

    return name[:2].upper() or "AF"


def format_time(value):

    try:

        date = datetime.fromisoformat(

            value.replace("Z", "+00:00")

        )

        return date.astimezone(
            timezone.utc
        ).strftime("%d/%m · %H:%M")

    except (ValueError, AttributeError):

        return ""


def render_header(contact):

    name = contact["display_name"]

    position = contact.get("position") or ROLES.get(

        contact.get("role"),

        "Collaborateur"

    )

    st.html(

        f"""
<div class="af96-header">
    <div class="af96-avatar">
        {escape(initials(name))}
    </div>
    <div>
        <div class="af96-name">
            {escape(name)}
        </div>
        <div class="af96-position">
            {escape(position)}
        </div>
    </div>
</div>
"""

    )


def render_messages(rows, uid):

    if not rows:

        st.html(

            """
<div class="af96-chat">
    <div class="af96-empty">
        Aucun message pour le moment.<br>
        Commencez votre conversation !
    </div>
</div>
"""

        )

        return

    bubbles = []

    for message in rows:

        own = message["sender_id"] == uid

        css = (

            "af96-sent"

            if own else "af96-received"

        )

        stamp = format_time(

            message["created_at"]

        )

        if own:

            stamp += (

                " · Lu ✓✓"

                if message.get("read_at")

                else " · Envoyé ✓"

            )

        content = escape(
            message["content"]
        )

        bubbles.append(

            f'<div class="af96-message {css}">'
            f'{content}'
            f'<span class="af96-time">'
            f'{escape(stamp)}'
            f'</span></div>'

        )

    st.html(

        '<div class="af96-chat">'

        + "".join(bubbles)

        + '</div>'

    )


# ==========================================
# PAGE DE MESSAGERIE
# ==========================================

def afficher_messaging_v96():

    from enterprise_v9 import (

        user,

        context,

        list_organizations

    )

    uid = user().get("id")

    if not uid:

        st.error("Connexion requise.")
        return

    st.html(STYLE)

    st.markdown("""
<div class="hero">
    <p>ADMINFLOW / COLLABORATION</p>
    <h1>Messagerie interne</h1>
    <p>
        Échangez avec les collaborateurs
        de votre entreprise.
    </p>
</div>
""", unsafe_allow_html=True)

    try:

        organizations = list_organizations()

    except CloudError as error:

        st.error(str(error))
        return

    if not organizations:

        st.info(

            "Créez ou rejoignez une entreprise "
            "pour accéder à votre messagerie."

        )

        return

    orgs = {

        item["id"]: item

        for item in organizations

    }

    options = list(orgs)

    active_org = context().get("id")

    default = (

        options.index(active_org)

        if active_org in options

        else 0

    )

    org_id = st.selectbox(

        "Entreprise de la conversation",

        options,

        index=default,

        format_func=lambda k: (

            orgs[k]["name"]

            + " · "

            + k[:6]

        ),

        key="af96_org"

    )

    if org_id not in orgs:

        return

    st.caption(

        "Vos conversations sont séparées "
        "par entreprise. Ce choix ne modifie "
        "pas votre espace de sauvegarde actif."

    )

    st.button(

        "Actualiser les messages",

        icon=":material/refresh:",

        key="af96_refresh"

    )

    try:

        contacts = directory(org_id)

    except CloudError as error:

        st.error(str(error))
        return

    unread = sum(

        int(c.get("unread") or 0)

        for c in contacts

    )

    c1, c2 = st.columns(2)

    c1.metric(

        "Collaborateurs",

        len(contacts)

    )

    c2.metric(

        "Messages non lus",

        unread

    )

    if not contacts:

        st.info(

            "Vous êtes actuellement seul "
            "dans cette entreprise. Invitez "
            "des collaborateurs pour commencer."

        )

        return


    # ANNUAIRE ET CONVERSATION

    left, right = st.columns([1, 2])

    with left:

        st.subheader("Collaborateurs")

        search = st.text_input(

            "Rechercher",

            placeholder="Nom, fonction, adresse e-mail",

            key="af96_search_" + org_id

        ).strip().casefold()

        visible = [

            c for c in contacts

            if search in (

                c["display_name"]

                + " "

                + c.get("position", "")

                + " "

                + c.get("email", "")

            ).casefold()

        ]

        if not visible:

            st.info("Aucun résultat.")
            return

        index = {

            c["user_id"]: c

            for c in visible

        }

        choices = [None] + list(index)

        peer_key = "af96_peer_" + org_id

        if (

            peer_key in st.session_state

            and st.session_state[peer_key]
            not in choices

        ):

            st.session_state[peer_key] = None

        def contact_label(value):

            if value is None:

                return "Choisir un collaborateur"

            contact = index[value]

            count = int(
                contact.get("unread") or 0
            )

            label = (

                contact["display_name"]

                + " · "

                + contact.get("email", "")

            )

            if count:

                label += f"  ({count} non lu"

                label += "s)" if count > 1 else ")"

            return label

        peer = st.radio(

            "Conversations",

            choices,

            format_func=contact_label,

            key=peer_key,

            label_visibility="collapsed"

        )

    with right:

        if peer is None:

            st.info(

                "Sélectionnez un collaborateur "
                "pour ouvrir une conversation."

            )

            return

        contact = index[peer]

        render_header(contact)

        thread = org_id + "_" + peer

        page_key = "af96_page_" + thread

        page = st.session_state.get(

            page_key, 0

        )

        try:

            rows = messages(

                org_id,

                uid,

                peer,

                page

            )

        except CloudError as error:

            st.error(str(error))
            return

        nav1, nav2 = st.columns(2)

        if nav1.button(

            "Messages récents",

            disabled=page == 0,

            key="af96_recent_" + thread,

            use_container_width=True

        ):

            st.session_state[page_key] = max(

                0, page - 1

            )

            st.rerun()

        if nav2.button(

            "Messages plus anciens",

            disabled=len(rows) < PAGE_SIZE,

            key="af96_older_" + thread,

            use_container_width=True

        ):

            st.session_state[page_key] = page + 1

            st.rerun()

        render_messages(rows, uid)

        try:

            mark_read(

                org_id,

                peer,

                rows,

                uid

            )

        except CloudError:

            st.warning(

                "Accusé de lecture indisponible."

            )

        st.caption(

            "Horaires UTC · Les compteurs sont "
            "actualisés au prochain rafraîchissement."

        )


        # REDACTION DU MESSAGE

        draft_key = "af96_draft_" + thread

        if st.session_state.get(

            "af96_clear"

        ) == draft_key:

            st.session_state[draft_key] = ""

            st.session_state.pop(
                "af96_clear", None
            )

        with st.form(

            "af96_send_" + thread

        ):

            content = st.text_area(

                "Votre message",

                placeholder="Écrivez votre message...",

                max_chars=4000,

                key=draft_key,

                height=100

            )

            submit = st.form_submit_button(

                "Envoyer le message",

                type="primary",

                use_container_width=True

            )

        if submit:

            try:

                send_message(

                    org_id,

                    peer,

                    content

                )

                st.session_state["af96_clear"] = (

                    draft_key

                )

                st.session_state[page_key] = 0

                st.rerun()

            except ValueError as error:

                st.warning(str(error))

            except CloudError:

                st.error(

                    "Envoi non confirmé. Votre "
                    "brouillon est conservé. "
                    "Actualisez avant de réessayer."

                )

        st.caption(

            "Conversation réservée aux deux "
            "participants autorisés."

        )

