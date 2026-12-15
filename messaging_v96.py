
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

    name = contact_name(contact)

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



PREMIUM_STYLE = """
<style>

.af961-title {
    font-size: 30px;
    font-weight: 800;
    color: #14263D;
    letter-spacing: -.8px;
}

.af961-subtitle {
    font-size: 14px;
    color: #64748B;
    margin-bottom: 16px;
}

.st-key-af961_contacts {
    background: white;
    padding: 14px;
    border: 1px solid #E2E8F0;
    border-radius: 16px;
}

.st-key-af961_contacts [class*="st-key-af961_contact_"] {
    padding: 6px;
    border-radius: 12px;
    border: 1px solid transparent;
    transition: background .15s ease;
}

.st-key-af961_contacts [class*="st-key-af961_contact_"]:hover {
    background: #F1F5F9;
}

.st-key-af961_contacts [class*="st-key-af961_contact_active_"] {
    background: #DDF2E9 !important;
    border-color: #B7E3CF !important;
}

.st-key-af961_contacts button {
    background: transparent !important;
    color: #14263D !important;
    border: 0 !important;
    box-shadow: none !important;
    justify-content: flex-start !important;
    text-align: left !important;
    padding: 8px !important;
    min-height: 48px;
    border-radius: 10px;
}

.st-key-af961_contacts button:hover {
    background: rgba(5,150,105,.07) !important;
}

.st-key-af961_contacts button p {
    font-size: 14px;
    font-weight: 600;
    overflow-wrap: anywhere;
}

.st-key-af961_contacts button code {
    display: inline-flex;
    width: 36px;
    height: 36px;
    border-radius: 50%;
    justify-content: center;
    align-items: center;
    color: white !important;
    background: linear-gradient(135deg,#14263D,#059669);
    margin-right: 7px;
    font-size: 12px;
    font-weight: 700;
    vertical-align: middle;
}

.af961-contact-role {
    font-size: 11px;
    color: #64748B;
    margin-left: 12px;
}

.af961-preview {
    font-size: 12px;
    color: #64748B;
    padding: 2px 12px 8px;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}

.af961-unread {
    display: inline-block;
    background: #059669;
    color: white;
    border-radius: 20px;
    padding: 2px 8px;
    font-size: 11px;
    margin-left: 12px;
    font-weight: 700;
}

.af96-header {
    padding: 14px 18px;
    border-radius: 16px;
}

.af96-chat {
    height: 420px;
    background: #FFFFFF;
    padding: 24px;
    gap: 12px;
}

.af96-message {
    max-width: 80%;
    font-size: 14px;
    padding: 10px 15px;
}

.af96-sent {
    background: #DDF2E9;
}

.af96-received {
    background: #EDF2F7;
}

.af961-empty-chat {
    border: 1px solid #E2E8F0;
    background: #FFFFFF;
    border-radius: 16px;
    min-height: 420px;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-direction: column;
    text-align: center;
    padding: 24px;
    color: #64748B;
}

.af961-empty-icon {
    width: 62px;
    height: 62px;
    background: #DDF2E9;
    color: #047857;
    display: flex;
    justify-content: center;
    align-items: center;
    border-radius: 18px;
    font-size: 28px;
    margin-bottom: 18px;
}

.af961-empty-title {
    color: #14263D;
    font-size: 19px;
    font-weight: 700;
    margin-bottom: 10px;
}

.st-key-af961_composer textarea {
    background: white !important;
    border-radius: 12px !important;
    font-size: 14px;
}

.st-key-af961_composer button {
    border-radius: 11px !important;
}

</style>
"""


# ==========================================
# NOMS ET IDENTIFIANTS
# ==========================================

def contact_name(contact):

    import re

    name = str(
        contact.get("display_name") or ""
    ).strip()

    email = str(
        contact.get("email") or ""
    ).strip()

    # Les anciens comptes sans profil peuvent
    # utiliser leur identifiant comme libelle.

    if not name or name.casefold() == email.casefold():

        local = email.split("@")[0]

        name = re.sub(
            r"[._-]+", " ", local
        ).strip().title()

    return " ".join(
        name.split()
    )[:120] or "Collaborateur"


def safe_button_text(value):

    import string

    value = " ".join(str(value).split())

    return "".join(
        "\\" + char
        if char in string.punctuation
        else char
        for char in value
    )


def contact_initials(name):

    words = name.split()

    letters = [
        word[0].upper()
        for word in words
        if word and word[0].isalnum()
    ]

    if len(letters) >= 2:
        return letters[0] + letters[-1]

    cleaned = "".join(
        char for char in name
        if char.isalnum()
    )

    return cleaned[:2].upper() or "AF"


# ==========================================
# APERCUS DES CONVERSATIONS RECENTES
# ==========================================

def recent_previews(org_id, uid):

    rows = api(

        "GET",

        TABLE,

        params={

            "organization_id": "eq." + org_id,

            "or": (
                f"(sender_id.eq.{uid},"
                f"recipient_id.eq.{uid})"
            ),

            "select": (
                "sender_id,recipient_id,"
                "content,created_at"
            ),

            "order": "created_at.desc,id.desc",

            "limit": 200

        }

    ) or []

    previews = {}

    for message in rows:

        own = message["sender_id"] == uid

        peer = (
            message["recipient_id"]
            if own else message["sender_id"]
        )

        if peer in previews:
            continue

        content = " ".join(
            message["content"].split()
        )

        if len(content) > 85:
            content = content[:82] + "..."

        if own:
            content = "Vous : " + content

        previews[peer] = {

            "text": content,

            "date": message["created_at"]

        }

    return previews


def select_contact(org_id, peer):

    st.session_state[
        "af961_selected_" + org_id
    ] = peer

    st.session_state[
        "af96_page_" + org_id + "_" + peer
    ] = 0


# ==========================================
# CARTE DE CONTACT
# ==========================================

def render_contact_card(
    contact, org_id, selected, previews
):

    peer = contact["user_id"]

    name = contact_name(contact)

    avatar = contact_initials(name)

    role = contact.get("position") or ROLES.get(
        contact.get("role"),
        "Collaborateur"
    )

    count = int(
        contact.get("unread") or 0
    )

    active = peer == selected

    prefix = (
        "af961_contact_active_"
        if active
        else "af961_contact_idle_"
    )

    preview = previews.get(peer, {}).get(
        "text", "Ouvrir la conversation"
    )

    with st.container(
        key=prefix + org_id + "_" + peer
    ):

        label = (
            f"`{avatar}`  "
            f"**{safe_button_text(name)}**"
        )

        st.button(

            label,

            key="af961_open_" + org_id + "_" + peer,

            use_container_width=True,

            on_click=select_contact,

            args=(org_id, peer)

        )

        badge = ""

        if count:

            badge = (
                '<span class="af961-unread">'
                f'{count} non lu'
                f'{"s" if count > 1 else ""}'
                '</span>'
            )

        st.html(
            f"""
<div class="af961-contact-role">
    {escape(str(role))}
    {badge}
</div>
<div class="af961-preview">
    {escape(preview)}
</div>
"""
        )


def empty_conversation():

    st.html("""
<div class="af961-empty-chat">

    <div class="af961-empty-icon">✉</div>

    <div class="af961-empty-title">
        Vos conversations
    </div>

    <div>
        Sélectionnez un collaborateur
        pour commencer à échanger.
    </div>

</div>
""")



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

    st.html(STYLE + PREMIUM_STYLE)

    st.html("""
<div class="af961-title">
    Messagerie interne
</div>
<div class="af961-subtitle">
    Échangez avec vos collaborateurs.
</div>
""")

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

    st.caption(
        f"{len(contacts)} collaborateur(s)"
        f" · {unread} message(s) non lu(s)"
    )

    if not contacts:

        st.info(

            "Vous êtes actuellement seul "
            "dans cette entreprise. Invitez "
            "des collaborateurs pour commencer."

        )

        return


    # CONVERSATIONS PREMIUM

    try:

        previews = recent_previews(org_id, uid)

    except CloudError:

        previews = {}

    index = {
        c["user_id"]: c
        for c in contacts
    }

    selected_key = "af961_selected_" + org_id

    # Conserver la conversation ouverte
    # dans l'ancienne interface.

    if selected_key not in st.session_state:

        previous = st.session_state.get(
            "af96_peer_" + org_id
        )

        st.session_state[selected_key] = (
            previous if previous in index
            else None
        )

    peer = st.session_state.get(selected_key)

    if peer not in index:

        peer = None

        st.session_state[selected_key] = None

    left, right = st.columns([1, 2.2])

    with left:

        with st.container(key="af961_contacts"):

            st.markdown("#### Conversations")

            search = st.text_input(

                "Rechercher un collaborateur",

                placeholder="Rechercher...",

                label_visibility="collapsed",

                key="af96_search_" + org_id

            ).strip().casefold()

            visible = [

                c for c in contacts

                if search in (
                    contact_name(c)
                    + " "
                    + str(c.get("position") or "")
                    + " "
                    + str(c.get("email") or "")
                ).casefold()

            ]

            # Les conversations recentes
            # apparaissent en premier.

            visible.sort(

                key=lambda c: (

                    previews.get(
                        c["user_id"], {}
                    ).get("date", ""),

                    int(c.get("unread") or 0)

                ),

                reverse=True

            )

            with st.container(height=420, border=False):

                if not visible:

                    st.caption("Aucun collaborateur trouvé.")

                for contact in visible:

                    render_contact_card(
                        contact,
                        org_id,
                        peer,
                        previews
                    )

    with right:

        if peer is None:

            empty_conversation()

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

        with st.container(key="af961_composer"):

            with st.form(
                "af96_send_" + thread,
                border=False
            ):

                text_column, send_column = st.columns(
                    [4, 1.4]
                )

                with text_column:

                    content = st.text_area(

                        "Votre message",

                        placeholder="Écrire un message...",

                        label_visibility="collapsed",

                        max_chars=4000,

                        key=draft_key,

                        height=80

                    )

                with send_column:

                    submit = st.form_submit_button(

                        "Envoyer",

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

