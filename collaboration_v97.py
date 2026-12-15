
import base64
import json
import re
from pathlib import Path

import streamlit as st

from archive_v8 import api, CloudError, unpack_frame


DIRECT = "/rest/v1/af96_messages"
GROUP = "/rest/v1/af97_room_messages"
ARCHIVES = "/rest/v1/af9_org_archives"

MAX_FILE = 1024 * 1024
PAGE_SIZE = 50

FORMATS = {
    ".pdf", ".png", ".jpg",
    ".jpeg", ".csv", ".xlsx"
}


# ==========================================
# NOTIFICATIONS AUTOMATIQUES
# ==========================================

def rpc(name, body=None):

    return api(
        "POST",
        "/rest/v1/rpc/" + name,
        body=body or {}
    )


def count_label(count):

    if count is None:
        return " · ?"

    count = int(count)

    if count <= 0:
        return ""

    return " · " + (
        "99+" if count > 99 else str(count)
    )


@st.fragment(run_every="15s")
def render_message_nav(active, reader=False, scope="both"):

    try:

        counts = rpc("af97_unread") or {}

    except CloudError:

        counts = {
            "direct": None,
            "groups": None
        }

    routes = [

        (
            "Messagerie interne",
            "messages",
            "chat",
            counts.get("direct", 0)
        ),

        (
            "Collaboration entreprise",
            "groups",
            "groups",
            counts.get("groups", 0)
        )

    ]

    for name, reader_route, icon, unread in routes:

        if scope == "groups" and reader_route != "groups":

            continue

        if scope == "direct" and reader_route != "messages":

            continue

        route = reader_route if reader else name

        key = (
            "af97_reader_" + icon
            if reader
            else "af_nav_" + icon
        )

        if st.button(

            name + count_label(unread),

            icon=f":material/{icon}:",

            key=key,

            type=(
                "primary"
                if active == route
                else "secondary"
            ),

            use_container_width=True

        ):

            state_key = (
                "af94_reader_page"
                if reader
                else "af_ui_page"
            )

            st.session_state[state_key] = route

            st.rerun()


# ==========================================
# IDENTIFIANTS DES CONVERSATIONS
# ==========================================

def thread_id(kind, org, target):

    return kind + "_" + org + "_" + target


def page_key(kind, org, target):

    if kind == "direct":

        return "af96_page_" + org + "_" + target

    return "af97_page_" + org + "_" + target


def message_filters(kind, org, uid, target):

    if kind == "group":

        return {
            "room_id": "eq." + target
        }

    return {

        "organization_id": "eq." + org,

        "or": (
            f"(and(sender_id.eq.{uid},"
            f"recipient_id.eq.{target}),"
            f"and(sender_id.eq.{target},"
            f"recipient_id.eq.{uid}))"
        )

    }


def table_for(kind):

    return GROUP if kind == "group" else DIRECT


# ==========================================
# LISTE AUTOMATIQUE DES CONTACTS
# ==========================================

@st.fragment(run_every="10s")
def direct_contacts(org, uid, selected):

    from messaging_v96 import (
        directory,
        contact_name,
        recent_previews,
        render_contact_card
    )

    key = "af961_selected_" + org

    if st.session_state.get(key) != selected:

        st.rerun()

    try:

        contacts = directory(org)
        previews = recent_previews(org, uid)

    except CloudError:

        st.warning(
            "Actualisation des contacts indisponible."
        )

        return

    index = {
        c["user_id"]: c for c in contacts
    }

    if selected and selected not in index:

        st.session_state[key] = None

        st.rerun()

    with st.container(key="af961_contacts"):

        st.markdown("#### Conversations")

        search = st.text_input(

            "Rechercher un collaborateur",

            placeholder="Rechercher...",

            label_visibility="collapsed",

            key="af97_contact_search_" + org

        ).strip().casefold()

        visible = [

            c for c in contacts

            if search in (
                contact_name(c)
                + " " + str(c.get("email") or "")
                + " " + str(c.get("position") or "")
            ).casefold()

        ]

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

                st.caption(
                    "Aucun collaborateur trouvé."
                )

            for contact in visible:

                render_contact_card(
                    contact,
                    org,
                    selected,
                    previews
                )


# ==========================================
# HISTORIQUE AUTOMATIQUE
# ==========================================

def history_rows(kind, org, uid, target, page):

    params = message_filters(
        kind, org, uid, target
    )

    fields = (
        "id,sender_id,content,created_at,"
        "file_name,archive_id"
    )

    if kind == "direct":

        fields += ",recipient_id,read_at"

    params.update({

        "select": fields,

        "order": "created_at.desc,id.desc",

        "limit": PAGE_SIZE,

        "offset": page * PAGE_SIZE

    })

    return api(
        "GET",
        table_for(kind),
        params=params
    ) or []


def change_page(key, value):

    st.session_state[key] = max(0, value)


@st.fragment(run_every="5s")
def show_history(
    kind, org, uid, target, names=None
):

    from messaging_v96 import (
        render_messages,
        mark_read,
        safe_button_text
    )

    thread = thread_id(kind, org, target)

    key = page_key(kind, org, target)

    page = st.session_state.get(key, 0)

    try:

        rows = history_rows(
            kind, org, uid, target, page
        )

    except CloudError:

        st.warning(
            "Messages indisponibles. "
            "Vérifiez votre connexion."
        )

        return

    nav1, nav2 = st.columns(2)

    nav1.button(

        "Messages récents",

        key="af97_recent_" + thread,

        disabled=page == 0,

        use_container_width=True,

        on_click=change_page,

        args=(key, 0)

    )

    nav2.button(

        "Messages plus anciens",

        key="af97_older_" + thread,

        disabled=len(rows) < PAGE_SIZE,

        use_container_width=True,

        on_click=change_page,

        args=(key, page + 1)

    )

    displayed = []

    for row in rows:

        item = dict(row)

        if (
            kind == "group"
            and row["sender_id"] != uid
        ):

            name = (names or {}).get(
                row["sender_id"],
                "Collaborateur"
            )

            item["content"] = (
                name + "\n" + row["content"]
            )

        displayed.append(item)

    render_messages(displayed, uid)


    # Accuses de lecture.

    try:

        if kind == "direct":

            mark_read(org, target, rows, uid)

        else:

            ids = [

                r["id"]

                for r in rows

                if r["sender_id"] != uid

            ]

            read_key = "af97_read_" + thread

            if ids and st.session_state.get(
                read_key
            ) != ids:

                rpc(

                    "af97_mark_room_read",

                    {
                        "p_room": target,
                        "p_ids": ids
                    }

                )

                st.session_state[read_key] = ids

    except CloudError:

        st.caption(
            "Accusés de lecture indisponibles."
        )


    # Documents presents dans l'historique.

    attachments = [

        row for row in rows

        if row.get("file_name")
        or row.get("archive_id")

    ]

    if attachments:

        with st.expander(
            "Documents et rapports de cette page"
        ):

            for row in attachments:

                label = (
                    row.get("file_name")
                    or row["content"]
                )

                if st.button(

                    safe_button_text(label[:120]),

                    icon=":material/description:",

                    key="af97_attach_" + row["id"],

                    use_container_width=True

                ):

                    st.session_state[
                        "af97_download_" + thread
                    ] = row["id"]

                    st.rerun()

    st.caption(
        "Actualisation automatique toutes les 5 secondes."
    )


# ==========================================
# ENVOI DE MESSAGES ET DE DOCUMENTS
# ==========================================

def send_payload(kind, org, target, content, **extra):

    content = content.strip()

    if not 1 <= len(content) <= 4000:

        raise ValueError(
            "Message vide ou trop long."
        )

    body = {"content": content}

    if kind == "group":

        body["room_id"] = target

    else:

        body["organization_id"] = org
        body["recipient_id"] = target

    body.update(extra)

    api(

        "POST",

        table_for(kind),

        body=body,

        prefer="return=minimal"

    )


def clean_filename(name):

    name = str(name).replace("\\", "/").split("/")[-1]

    name = re.sub(
        r"[\x00-\x1f\x7f]",
        "_",
        name
    )

    suffix = Path(name).suffix.lower()

    stem = Path(name).stem[:100].strip()

    return (stem or "document") + suffix


def check_file(upload):

    name = clean_filename(upload.name)

    data = upload.getvalue()

    suffix = Path(name).suffix.lower()

    if suffix not in FORMATS:

        raise ValueError(
            "Format de document non autorisé."
        )

    if not 1 <= len(data) <= MAX_FILE:

        raise ValueError(
            "Le fichier doit faire au maximum 1 Mio."
        )

    signatures = {

        ".pdf": b"%PDF-",
        ".png": b"\x89PNG\r\n\x1a\n",
        ".jpg": b"\xff\xd8\xff",
        ".jpeg": b"\xff\xd8\xff",
        ".xlsx": b"PK\x03\x04"

    }

    signature = signatures.get(suffix)

    if signature and not data.startswith(signature):

        raise ValueError(
            "Le contenu ne correspond pas au format."
        )

    return name, data


def available_reports(org):

    return api(

        "GET",

        ARCHIVES,

        params={

            "organization_id": "eq." + org,

            "select": "id,label,kind,created_at",

            "order": "created_at.desc",

            "limit": 100

        }

    ) or []


def share_panel(kind, org, target):

    thread = thread_id(kind, org, target)

    with st.expander(
        "Partager un document ou un rapport"
    ):

        st.caption(
            "Le partage concerne uniquement "
            "cette conversation."
        )

        with st.form(

            "af97_upload_" + thread,

            clear_on_submit=True

        ):

            uploaded = st.file_uploader(

                "Choisir un document",

                type=[
                    "pdf", "png", "jpg",
                    "jpeg", "csv", "xlsx"
                ],

                key="af97_file_" + thread

            )

            st.caption(
                "PDF, images, CSV ou Excel — 1 Mio maximum."
            )

            send_file = st.form_submit_button(

                "Partager le document",

                use_container_width=True

            )

        if send_file:

            if uploaded is None:

                st.warning(
                    "Choisissez un document."
                )

            else:

                try:

                    name, data = check_file(uploaded)

                    send_payload(

                        kind,
                        org,
                        target,
                        "Document : " + name,

                        file_name=name,

                        file_data=base64.b64encode(
                            data
                        ).decode("ascii")

                    )

                    st.session_state[
                        page_key(kind, org, target)
                    ] = 0

                    st.rerun()

                except (ValueError, CloudError) as error:

                    st.error(str(error))

        st.divider()

        st.markdown("#### Rapports AdminFlow")

        try:

            reports = available_reports(org)

        except CloudError:

            st.warning(
                "Archives de l'entreprise indisponibles."
            )

            return

        if not reports:

            st.caption(
                "Aucun rapport sauvegardé "
                "dans cette entreprise."
            )

            return

        index = {
            r["id"]: r for r in reports
        }

        with st.form(
            "af97_report_" + thread
        ):

            report = st.selectbox(

                "Rapport à partager",

                list(index),

                format_func=lambda k: (
                    index[k]["label"]
                )

            )

            send_report = st.form_submit_button(

                "Partager le rapport",

                use_container_width=True

            )

        if send_report:

            try:

                send_payload(

                    kind,
                    org,
                    target,

                    "Rapport : " + index[report]["label"],

                    archive_id=report

                )

                st.session_state[
                    page_key(kind, org, target)
                ] = 0

                st.rerun()

            except (ValueError, CloudError) as error:

                st.error(str(error))


# ==========================================
# CONSULTATION DES FICHIERS ET RAPPORTS
# ==========================================

def download_panel(kind, org, uid, target):

    thread = thread_id(kind, org, target)

    key = "af97_download_" + thread

    message_id = st.session_state.get(key)

    if not message_id:

        return

    with st.container(border=True):

        st.subheader("Document partagé")

        if st.button(
            "Fermer le document",
            key="af97_close_" + thread
        ):

            st.session_state.pop(key, None)

            st.rerun()

        params = message_filters(
            kind, org, uid, target
        )

        params.update({

            "id": "eq." + message_id,

            "select": (
                "id,file_name,file_data,archive_id"
            ),

            "limit": 1

        })

        try:

            rows = api(

                "GET",

                table_for(kind),

                params=params

            ) or []

            if not rows:

                raise CloudError(
                    "Document indisponible ou accès retiré."
                )

            row = rows[0]

            if row.get("file_data"):

                data = base64.b64decode(
                    row["file_data"],
                    validate=True
                )

                if len(data) > MAX_FILE:

                    raise ValueError(
                        "Document trop volumineux."
                    )

                filename = clean_filename(
                    row["file_name"]
                )

                st.write(filename)

                st.download_button(

                    "Télécharger le document",

                    data=data,

                    file_name=filename,

                    mime="application/octet-stream",

                    on_click="ignore",

                    key="af97_dl_" + thread

                )

                st.caption(
                    "N'ouvrez que les documents "
                    "provenant de sources de confiance."
                )

            elif row.get("archive_id"):

                archives = api(

                    "GET",

                    ARCHIVES,

                    params={

                        "organization_id": "eq." + org,

                        "id": "eq." + row["archive_id"],

                        "select": "id,label,kind,payload",

                        "limit": 1

                    }

                ) or []

                if not archives:

                    raise CloudError(
                        "Ce rapport n'est plus disponible."
                    )

                archive = archives[0]

                st.subheader(archive["label"])

                payload = archive["payload"]

                if (
                    archive["kind"] == "finance"
                    and "rapport" in payload
                ):

                    st.dataframe(

                        unpack_frame(payload["rapport"]),

                        use_container_width=True,

                        hide_index=True

                    )

                elif archive["kind"] == "operations":

                    st.dataframe(

                        payload.get("dossiers", []),

                        use_container_width=True,

                        hide_index=True

                    )

                st.download_button(

                    "Télécharger l'archive JSON",

                    data=json.dumps(
                        archive,
                        ensure_ascii=False
                    ).encode("utf-8"),

                    file_name="rapport-adminflow.json",

                    mime="application/json",

                    on_click="ignore",

                    key="af97_archive_dl_" + thread

                )

        except (CloudError, ValueError, KeyError) as error:

            st.error(
                "Impossible de consulter ce document."
            )


# ==========================================
# GROUPES ET CANAUX
# ==========================================

def room_list(org):

    return rpc(

        "af97_room_list",

        {"p_org": org}

    ) or []


@st.fragment(run_every="10s")
def render_room_list(org, selected):

    from messaging_v96 import safe_button_text

    key = "af97_selected_" + org

    if st.session_state.get(key) != selected:

        st.rerun()

    try:

        rooms = room_list(org)

    except CloudError:

        st.warning(
            "Conversations indisponibles."
        )

        return

    valid_ids = {
        r["id"] for r in rooms
    }

    if selected and selected not in valid_ids:

        st.session_state[key] = None

        st.rerun()

    with st.container(
        key="af961_contacts"
    ):

        for kind, title, icon in [

            ("channel", "CANAUX PAR SERVICE", "tag"),

            ("group", "CONVERSATIONS DE GROUPE", "groups")

        ]:

            st.caption(title)

            matching = [
                r for r in rooms
                if r["kind"] == kind
            ]

            if not matching:

                st.caption(
                    "Aucune conversation."
                )

            for room in matching:

                name = safe_button_text(room["name"])

                label = (
                    name
                    + count_label(room.get("unread"))
                )

                if st.button(

                    label,

                    icon=f":material/{icon}:",

                    type=(
                        "primary"
                        if selected == room["id"]
                        else "secondary"
                    ),

                    key="af97_room_" + room["id"],

                    use_container_width=True

                ):

                    st.session_state[key] = room["id"]

                    st.rerun()


def create_room_panel(org, contacts, role):

    from messaging_v96 import contact_name

    with st.expander(
        "Créer un groupe ou un canal"
    ):

        if not contacts:

            st.info(
                "Invitez d'abord des collaborateurs."
            )

            return

        index = {
            c["user_id"]: c
            for c in contacts
        }

        kinds = ["group"]

        if role == "owner":

            kinds.append("channel")

        with st.form(
            "af97_create_" + org
        ):

            kind = st.selectbox(

                "Type de conversation",

                kinds,

                format_func=lambda k: (
                    "Canal par service"
                    if k == "channel"
                    else "Conversation de groupe"
                )

            )

            name = st.text_input(

                "Nom",

                placeholder="Ex. Comptabilité",

                max_chars=80

            )

            members = st.multiselect(

                "Participants autorisés",

                list(index),

                format_func=lambda k: (
                    contact_name(index[k])
                ),

                max_selections=49

            )

            st.caption(
                "Vous serez également membre "
                "de la conversation."
            )

            create = st.form_submit_button(

                "Créer la conversation",

                type="primary",

                use_container_width=True

            )

        if create:

            if not 2 <= len(name.strip()) <= 80:

                st.warning(
                    "Renseignez le nom de la conversation."
                )

                return

            if not members:

                st.warning(
                    "Sélectionnez au moins un collègue."
                )

                return

            try:

                room = rpc(

                    "af97_create_room",

                    {

                        "p_org": org,
                        "p_name": name.strip(),
                        "p_kind": kind,
                        "p_members": members

                    }

                )

                if not room:

                    raise CloudError(
                        "Création non confirmée."
                    )

                st.session_state[
                    "af97_selected_" + org
                ] = room

                st.rerun()

            except CloudError as error:

                st.error(str(error))


# ==========================================
# PAGE COLLABORATION ENTREPRISE
# ==========================================

def afficher_collaboration_v97():

    from enterprise_v9 import (
        user,
        context,
        list_organizations
    )

    from messaging_v96 import (
        STYLE,
        PREMIUM_STYLE,
        directory,
        contact_name,
        empty_conversation
    )

    uid = user().get("id")

    if not uid:

        st.error("Connexion requise.")
        return

    st.html(STYLE + PREMIUM_STYLE)

    st.html("""
<div class="af961-title">
    Collaboration entreprise
</div>
<div class="af961-subtitle">
    Groupes de travail, services et documents partagés.
</div>
""")

    try:

        orgs = {

            org["id"]: org

            for org in list_organizations()

        }

    except CloudError as error:

        st.error(str(error))
        return

    if not orgs:

        st.info(
            "Rejoignez une entreprise "
            "pour collaborer avec votre équipe."
        )

        return

    options = list(orgs)

    active_org = context().get("id")

    if st.session_state.get(
        "af97_org"
    ) not in options:

        st.session_state["af97_org"] = (
            active_org if active_org in options
            else options[0]
        )

    org = st.selectbox(

        "Entreprise",

        options,

        format_func=lambda k: (
            orgs[k]["name"]
        ),

        key="af97_org"

    )

    try:

        contacts = directory(org)

        rooms = room_list(org)

    except CloudError as error:

        st.error(str(error))
        return

    create_room_panel(

        org,

        contacts,

        orgs[org]["role"]

    )

    index = {
        r["id"]: r for r in rooms
    }

    selected_key = "af97_selected_" + org

    selected = st.session_state.get(
        selected_key
    )

    if selected not in index:

        selected = None

        st.session_state[selected_key] = None

    names = {

        c["user_id"]: contact_name(c)

        for c in contacts

    }

    left, right = st.columns([1, 2.2])

    with left:

        render_room_list(org, selected)

    with right:

        if not selected:

            empty_conversation()

            return

        room = index[selected]

        st.subheader(

            (
                "# " if room["kind"] == "channel"
                else ""
            ) + room["name"]

        )

        st.caption(

            "Canal privé du service"

            if room["kind"] == "channel"

            else "Conversation privée de groupe"

        )

        show_history(

            "group",

            org,

            uid,

            selected,

            names

        )

        thread = thread_id(
            "group", org, selected
        )

        draft_key = "af97_draft_" + thread

        if st.session_state.get(
            "af97_clear"
        ) == draft_key:

            st.session_state[draft_key] = ""

            st.session_state.pop(
                "af97_clear", None
            )

        with st.form(
            "af97_send_" + thread,
            border=False
        ):

            col1, col2 = st.columns([4, 1.4])

            with col1:

                content = st.text_area(

                    "Message",

                    placeholder="Écrire un message...",

                    key=draft_key,

                    max_chars=4000,

                    height=80,

                    label_visibility="collapsed"

                )

            with col2:

                send = st.form_submit_button(

                    "Envoyer",

                    type="primary",

                    use_container_width=True

                )

        if send:

            try:

                send_payload(
                    "group",
                    org,
                    selected,
                    content
                )

                st.session_state[
                    "af97_clear"
                ] = draft_key

                st.session_state[
                    page_key("group", org, selected)
                ] = 0

                st.rerun()

            except (ValueError, CloudError) as error:

                st.error(str(error))

        share_panel(
            "group", org, selected
        )

        download_panel(
            "group", org, uid, selected
        )

