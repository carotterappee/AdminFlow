
import calendar
import base64
import io
import json
import re
import time
import uuid
import mimetypes

from datetime import date, datetime, timedelta
from datetime import time as clock_time
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import quote
from html import escape

import requests
import streamlit as st

from PIL import Image, ImageOps

from archive_v8 import AUTH, api, CloudError, configuration


DOSSIERS = "/rest/v1/af98_dossiers"
EVENTS = "/rest/v1/af98_events"
AVATARS = "/rest/v1/af98_avatars"

BUCKET = "af98-personal"
MAX_FILE = 10 * 1024 * 1024

STATUSES = {

    "todo": "À faire",

    "doing": "En cours",

    "waiting": "En attente",

    "done": "Terminé"

}

EXTENSIONS = [

    "pdf", "doc", "docx", "xls", "xlsx",
    "ppt", "pptx", "txt", "csv",
    "png", "jpg", "jpeg", "webp",
    "odt", "ods"

]

MONTHS = [

    "", "Janvier", "Février", "Mars",
    "Avril", "Mai", "Juin", "Juillet",
    "Août", "Septembre", "Octobre",
    "Novembre", "Décembre"

]


# ==========================================
# IDENTITE ET PREFERENCES
# ==========================================

def account():

    return st.session_state.get(AUTH, {})


def uid():

    return str(uuid.UUID(account()["id"]))


def preferences():

    value = account().get(
        "profile", {}
    ).get("af98_preferences", {})

    return value if isinstance(value, dict) else {}


def today():

    zone = preferences().get(
        "timezone", "Europe/Paris"
    )

    try:

        return datetime.now(
            ZoneInfo(zone)
        ).date()

    except Exception:

        return datetime.now(
            ZoneInfo("UTC")
        ).date()


def reminder_days():

    value = preferences().get("reminder_days", 3)

    return value if value in (1, 3, 7, 14) else 3


def heading(title, subtitle):

    st.html(f"""
<div style="color:#14263D;font-size:30px;font-weight:800;">
    {escape(title)}
</div>
<div style="color:#64748B;margin-bottom:16px;">
    {escape(subtitle)}
</div>
""")


# ==========================================
# DOSSIERS PERSONNELS
# ==========================================

def get_dossiers():

    return api(

        "GET",

        DOSSIERS,

        params={

            "select": (
                "id,title,description,work_on,"
                "due_on,priority,status,steps,created_at"
            ),

            "order": "created_at.desc",

            "limit": 500

        }

    ) or []


def overdue(dossier):

    return (

        dossier["status"] != "done"

        and bool(dossier.get("due_on"))

        and dossier["due_on"] < today().isoformat()

    )


def urgent(dossier):

    return (

        dossier["status"] != "done"

        and (
            overdue(dossier)
            or dossier.get("priority") == "high"
        )

    )


def date_value(value):

    return date.fromisoformat(value) if value else None


def date_label(value):

    return (
        date_value(value).strftime("%d/%m/%Y")
        if value else "Non définie"
    )


def normalize_steps(value):

    if not isinstance(value, list):

        return []

    return [

        {
            "text": str(item["text"])[:180],
            "done": item.get("done") is True
        }

        for item in value[:40]

        if isinstance(item, dict)
        and item.get("text")

    ]


def new_steps(text):

    return [

        {
            "text": line.strip()[:180],
            "done": False
        }

        for line in text.splitlines()

        if line.strip()

    ][:40]


def save_dossier(data, dossier_id=None):

    if not data["title"].strip():

        raise ValueError(
            "Renseignez le nom du dossier."
        )

    if (

        data["status"] == "done"

        and any(
            not step["done"]
            for step in data["steps"]
        )

    ):

        raise ValueError(
            "Terminez toutes les étapes avant "
            "de clôturer le dossier."
        )

    if dossier_id:

        result = api(

            "PATCH",

            DOSSIERS,

            params={"id": "eq." + dossier_id},

            body=data,

            prefer="return=representation"

        )

    else:

        result = api(

            "POST",

            DOSSIERS,

            body=data,

            prefer="return=representation"

        )

    if not result:

        raise CloudError(
            "Enregistrement non confirmé."
        )

    return result[0]


def dossier_form(dossier=None):

    dossier = dossier or {}

    editing = bool(dossier.get("id"))

    old_steps = normalize_steps(
        dossier.get("steps", [])
    )

    with st.form(

        "af98_dossier_" + dossier.get("id", "new"),

        clear_on_submit=False

    ):

        title = st.text_input(

            "Nom du dossier",

            value=dossier.get("title", ""),

            max_chars=150

        )

        description = st.text_area(

            "Description et instructions",

            value=dossier.get("description", ""),

            placeholder=(
                "Ce que je dois faire, les consignes, "
                "les personnes à contacter..."
            ),

            max_chars=5000

        )

        a, b = st.columns(2)

        work = a.date_input(

            "Date de travail prévue",

            value=date_value(dossier.get("work_on")),

            format="DD/MM/YYYY"

        )

        due = b.date_input(

            "Date limite de remise",

            value=date_value(dossier.get("due_on")),

            format="DD/MM/YYYY"

        )

        priority = st.selectbox(

            "Priorité",

            ["normal", "high"],

            index=(
                1 if dossier.get("priority") == "high"
                else 0
            ),

            format_func=lambda k: (

                "Haute" if k == "high"
                else "Normale"

            )

        )

        status = st.selectbox(

            "Statut",

            list(STATUSES),

            index=list(STATUSES).index(
                dossier.get("status", "todo")
            ),

            format_func=lambda k: STATUSES[k]

        )

        st.markdown("#### Étapes à réaliser")

        steps = []

        for i, step in enumerate(old_steps):

            checked = st.checkbox(

                step["text"],

                value=step["done"],

                key=(
                    "af98_step_"
                    + dossier.get("id", "new")
                    + "_" + str(i)
                )

            )

            steps.append({

                "text": step["text"],
                "done": checked

            })

        more = st.text_area(

            "Ajouter des étapes",

            placeholder=(
                "Une étape par ligne :\n"
                "Vérifier le document\n"
                "Obtenir la signature\n"
                "Envoyer le dossier"
            ),

            max_chars=4000

        )

        save = st.form_submit_button(

            "Enregistrer" if editing
            else "Créer le dossier",

            type="primary",

            use_container_width=True

        )

        finish = False

        if editing and dossier.get("status") != "done":

            finish = st.form_submit_button(

                "Marquer comme terminé",

                use_container_width=True

            )

    if save or finish:

        data = {

            "title": title.strip(),

            "description": description,

            "work_on": (
                work.isoformat() if work else None
            ),

            "due_on": (
                due.isoformat() if due else None
            ),

            "priority": priority,

            "status": "done" if finish else status,

            "steps": (
                steps + new_steps(more)
            )[:40]

        }

        try:

            result = save_dossier(
                data, dossier.get("id")
            )

            st.session_state["af98_open"] = result["id"]

            st.session_state["af98_flash"] = (
                "Dossier enregistré."
            )

            st.rerun()

        except (ValueError, CloudError) as error:

            st.error(str(error))


# ==========================================
# STOCKAGE PRIVE DES DOCUMENTS
# ==========================================

def folder(dossier_id):

    return uid() + "/" + str(
        uuid.UUID(dossier_id)
    )


def clean_filename(name):

    name = str(name).replace("\\", "/").split("/")[-1]

    suffix = Path(name).suffix.lower()

    stem = re.sub(
        r"[^A-Za-z0-9_-]",
        "_",
        Path(name).stem
    )[:90]

    return (stem or "document") + suffix


def storage_upload(path, data, mime):

    config = configuration()

    session = account()

    if (

        not config

        or not session.get("token")

        or session.get("expires", 0) <= time.time()

    ):

        raise CloudError("Session expirée.")

    url, key = config

    try:

        response = requests.post(

            url + "/storage/v1/object/"
            + BUCKET + "/" + quote(path, safe="/"),

            headers={

                "apikey": key,

                "Authorization": (
                    "Bearer " + session["token"]
                ),

                "Content-Type": mime,

                "x-upsert": "false"

            },

            data=data,

            timeout=(8, 40),

            allow_redirects=False

        )

    except requests.RequestException:

        raise CloudError(
            "Transfert interrompu."
        )

    if not 200 <= response.status_code < 300:

        raise CloudError(
            "Le document n'a pas été enregistré."
        )


def signed_download(path):

    result = api(

        "POST",

        "/storage/v1/object/sign/"
        + BUCKET + "/" + quote(path, safe="/"),

        body={"expiresIn": 60}

    )

    relative = result.get("signedURL", "")

    if not relative.startswith(
        "/object/sign/" + BUCKET + "/"
    ):

        raise CloudError(
            "Lien de téléchargement invalide."
        )

    url, _ = configuration()

    return url + "/storage/v1" + relative + "&download="


def document_panel(dossier_id):

    prefix = folder(dossier_id)

    st.markdown("### Documents du dossier")

    upload_key = "af98_upload_counter_" + dossier_id

    counter = st.session_state.get(upload_key, 0)

    uploads = st.file_uploader(

        "Ajouter des documents",

        type=EXTENSIONS,

        accept_multiple_files=True,

        key=(
            "af98_upload_" + dossier_id
            + "_" + str(counter)
        )

    )

    st.caption(
        "Documents privés · 10 Mio maximum par fichier."
    )

    if st.button(

        "Déposer les documents",

        icon=":material/upload:",

        key="af98_deposit_" + dossier_id,

        disabled=not uploads,

        use_container_width=True

    ):

        successes = 0

        errors = []

        for upload in uploads:

            try:

                data = upload.getvalue()

                if not 1 <= len(data) <= MAX_FILE:

                    raise ValueError(
                        "Taille non autorisée."
                    )

                filename = clean_filename(upload.name)

                extension = Path(
                    filename
                ).suffix.lower().lstrip(".")

                if extension not in EXTENSIONS:

                    raise ValueError(
                        "Format non autorisé."
                    )

                path = (

                    prefix + "/"
                    + uuid.uuid4().hex
                    + "__" + filename

                )

                mime = (
                    mimetypes.guess_type(filename)[0]
                    or "application/octet-stream"
                )

                storage_upload(path, data, mime)

                successes += 1

            except (ValueError, CloudError) as error:

                errors.append(
                    upload.name + " : " + str(error)
                )

        st.session_state[upload_key] = counter + 1

        st.session_state["af98_flash"] = (
            f"{successes} document(s) enregistré(s)."
        )

        st.session_state["af98_file_errors"] = errors

        st.rerun()

    for error in st.session_state.pop(
        "af98_file_errors", []
    ):

        st.warning(error)

    try:

        files = api(

            "POST",

            "/storage/v1/object/list/" + BUCKET,

            body={

                "prefix": prefix,

                "limit": 100,

                "offset": 0,

                "sortBy": {
                    "column": "name",
                    "order": "asc"
                }

            }

        ) or []

    except CloudError as error:

        st.error(str(error))
        return

    if not files:

        st.caption(
            "Aucun document dans ce dossier."
        )

    for item in files:

        name = item.get("name", "")

        if not item.get("id") or "/" in name:

            continue

        filename = name.split("__", 1)[-1]

        path = prefix + "/" + name

        key = item["id"]

        with st.container(border=True):

            st.text(filename)

            a, b = st.columns(2)

            if a.button(

                "Préparer le téléchargement",

                icon=":material/download:",

                key="af98_get_" + key,

                use_container_width=True

            ):

                try:

                    link = signed_download(path)

                    st.link_button(
                        "Télécharger — lien valable 60 s",
                        link
                    )

                except CloudError as error:

                    st.error(str(error))

            confirm = b.checkbox(

                "Confirmer la suppression",

                key="af98_confirm_" + key

            )

            if b.button(

                "Supprimer",

                key="af98_delete_" + key,

                disabled=not confirm

            ):

                try:

                    api(

                        "DELETE",

                        "/storage/v1/object/" + BUCKET,

                        body={"prefixes": [path]}

                    )

                    st.rerun()

                except CloudError as error:

                    st.error(str(error))


# ==========================================
# INTERFACE MES DOSSIERS
# ==========================================

def render_dossier_card(dossier):

    from messaging_v96 import safe_button_text

    steps = normalize_steps(dossier.get("steps"))

    done = sum(step["done"] for step in steps)

    with st.container(border=True):

        a, b = st.columns([3, 1])

        a.markdown(
            "**" + safe_button_text(dossier["title"]) + "**"
        )

        if overdue(dossier):

            delay = (
                today()
                - date_value(dossier["due_on"])
            ).days

            b.error(f"{delay} j de retard")

        else:

            b.caption(
                STATUSES[dossier["status"]]
            )

        if dossier.get("description"):

            st.text(dossier["description"][:220])

        st.caption(

            "Travail : "
            + date_label(dossier.get("work_on"))

            + " · Remise : "
            + date_label(dossier.get("due_on"))

        )

        if steps:

            st.progress(done / len(steps))

            st.caption(
                f"{done}/{len(steps)} étapes terminées"
            )

        if st.button(

            "Ouvrir le dossier",

            icon=":material/folder_open:",

            key="af98_open_" + dossier["id"],

            use_container_width=True

        ):

            st.session_state["af98_open"] = dossier["id"]

            st.rerun()


def afficher_dossiers():

    heading(

        "Mes dossiers",

        "Organisez votre travail et vos documents."

    )

    if "af98_flash" in st.session_state:

        st.success(
            st.session_state.pop("af98_flash")
        )

    try:

        dossiers = get_dossiers()

    except CloudError as error:

        st.error(str(error))
        return

    index = {
        d["id"]: d for d in dossiers
    }

    opened = st.session_state.get("af98_open")

    if opened in index:

        if st.button(

            "Retour à mes dossiers",

            icon=":material/arrow_back:"

        ):

            st.session_state.pop("af98_open", None)

            st.rerun()

        dossier = index[opened]

        if overdue(dossier):

            st.error("Ce dossier est en retard.")

        dossier_form(dossier)

        st.divider()

        document_panel(opened)

        return

    a, b, c, d = st.columns(4)

    a.metric(
        "En retard",
        sum(overdue(x) for x in dossiers)
    )

    b.metric(
        "À faire",
        sum(x["status"] == "todo" for x in dossiers)
    )

    c.metric(
        "En cours",
        sum(x["status"] == "doing" for x in dossiers)
    )

    d.metric(
        "Terminés",
        sum(x["status"] == "done" for x in dossiers)
    )

    with st.expander("Nouveau dossier"):

        dossier_form()

    search = st.text_input(

        "Rechercher dans mes dossiers",

        placeholder="Nom, description...",

        label_visibility="collapsed"

    ).strip().casefold()

    visible = [

        item for item in dossiers

        if search in (
            item["title"]
            + " " + item["description"]
        ).casefold()

    ]

    visible.sort(

        key=lambda item: (

            item.get("due_on") or "9999-12-31"

        )

    )

    sections = [

        (
            "Urgent et en retard",
            [x for x in visible if urgent(x)]
        ),

        (
            "À faire",
            [
                x for x in visible
                if x["status"] == "todo"
                and not urgent(x)
            ]
        ),

        (
            "En cours",
            [
                x for x in visible
                if x["status"] == "doing"
                and not urgent(x)
            ]
        ),

        (
            "En attente",
            [
                x for x in visible
                if x["status"] == "waiting"
                and not urgent(x)
            ]
        ),

        (
            "Terminés",
            [x for x in visible if x["status"] == "done"]
        )

    ]

    for title, items in sections:

        if not items:
            continue

        with st.expander(

            title + f" ({len(items)})",

            expanded=title != "Terminés"

        ):

            for item in items:

                render_dossier_card(item)

    if not visible:

        st.info("Aucun dossier à afficher.")


# ==========================================
# CALENDRIER PROFESSIONNEL
# ==========================================

def afficher_calendrier():

    heading(

        "Mon calendrier",

        "Rendez-vous, travail prévu et échéances."

    )

    selected = st.date_input(

        "Choisir un mois ou un jour",

        value=today(),

        format="DD/MM/YYYY"

    )

    with st.expander("Ajouter un rendez-vous"):

        with st.form("af98_event_create"):

            title = st.text_input(

                "Titre",

                max_chars=150

            )

            a, b = st.columns(2)

            day = a.date_input(
                "Date",
                value=selected
            )

            hour = b.time_input(

                "Heure",

                value=clock_time(9, 0)

            )

            description = st.text_area(

                "Informations complémentaires",

                max_chars=2000

            )

            add = st.form_submit_button(

                "Ajouter au calendrier",

                type="primary"

            )

        if add:

            if not title.strip():

                st.warning("Renseignez le titre.")

            else:

                try:

                    api(

                        "POST",

                        EVENTS,

                        body={

                            "title": title.strip(),

                            "description": description,

                            "event_on": day.isoformat(),

                            "event_time": hour.isoformat()

                        }

                    )

                    st.rerun()

                except CloudError as error:

                    st.error(str(error))

    start = selected.replace(day=1)

    end = (

        start.replace(year=start.year + 1, month=1)

        if start.month == 12

        else start.replace(month=start.month + 1)

    )

    try:

        dossiers = get_dossiers()

        events = api(

            "GET",

            EVENTS,

            params={

                "and": (
                    "(event_on.gte."
                    + start.isoformat()
                    + ",event_on.lt."
                    + end.isoformat()
                    + ")"
                ),

                "order": "event_on.asc,event_time.asc",

                "limit": 500

            }

        ) or []

    except CloudError as error:

        st.error(str(error))
        return

    agenda = {}

    def add_entry(day, label, color):

        if day:

            agenda.setdefault(day, []).append(
                (label, color)
            )

    for item in dossiers:

        if item["status"] == "done":

            continue

        add_entry(

            item.get("work_on"),

            "Travail : " + item["title"],

            "#047857"

        )

        add_entry(

            item.get("due_on"),

            "Remise : " + item["title"],

            "#B91C1C" if overdue(item)
            else "#B45309"

        )

    from management_v99 import add_assignment_dates

    add_assignment_dates(add_entry)

    for event in events:

        add_entry(

            event["event_on"],

            event["event_time"][:5]
            + " " + event["title"],

            "#2563EB"

        )

    st.subheader(
        MONTHS[selected.month] + " " + str(selected.year)
    )

    cells = []

    for week in calendar.Calendar().monthdatescalendar(

        selected.year,
        selected.month

    ):

        row = []

        for day in week:

            if day.month != selected.month:

                row.append(
                    '<td style="background:#f8fafc"></td>'
                )

                continue

            background = (

                "#DDF2E9"

                if day == today()

                else "#FFFFFF"

            )

            labels = agenda.get(day.isoformat(), [])

            lines = "".join(

                f'<div style="font-size:11px;color:{color};'
                f'overflow-wrap:anywhere;margin-top:5px">'
                f'{escape(label[:45])}</div>'

                for label, color in labels[:3]

            )

            if len(labels) > 3:

                lines += (
                    "<small>+"
                    + str(len(labels) - 3)
                    + " événements</small>"
                )

            row.append(

                f'<td style="background:{background}">'
                f'<strong>{day.day}</strong>{lines}</td>'

            )

        cells.append(
            "<tr>" + "".join(row) + "</tr>"
        )

    st.html("""

<style>
.af98-calendar {
    width:100%;
    table-layout:fixed;
    border-collapse:collapse;
}
.af98-calendar td {
    border:1px solid #E2E8F0;
    height:96px;
    vertical-align:top;
    padding:8px;
    color:#14263D;
}
.af98-calendar th {
    padding:8px;
    background:#F1F5F9;
    color:#64748B;
    font-size:12px;
}
</style>

<table class="af98-calendar">
<thead><tr>
<th>Lun</th><th>Mar</th><th>Mer</th><th>Jeu</th>
<th>Ven</th><th>Sam</th><th>Dim</th>
</tr></thead>
<tbody>
""" + "".join(cells) + "</tbody></table>")

    st.caption(
        "Vert : travail prévu · Orange : remise · "
        "Rouge : retard · Bleu : rendez-vous"
    )

    st.markdown("### Programme du jour")

    for label, color in agenda.get(
        selected.isoformat(), []
    ):

        st.text(label)

    if not agenda.get(selected.isoformat()):

        st.caption("Aucun événement prévu.")

    with st.expander("Gérer les rendez-vous du mois"):

        for event in events:

            st.text(

                date_label(event["event_on"])

                + " · " + event["event_time"][:5]

                + " · " + event["title"]

            )

            if event["description"]:

                st.caption(event["description"])

            confirm = st.checkbox(

                "Confirmer la suppression",

                key="af98_event_confirm_" + event["id"]

            )

            if st.button(

                "Supprimer le rendez-vous",

                disabled=not confirm,

                key="af98_event_delete_" + event["id"]

            ):

                try:

                    api(

                        "DELETE",

                        EVENTS,

                        params={
                            "id": "eq." + event["id"]
                        }

                    )

                    st.rerun()

                except CloudError as error:

                    st.error(str(error))


# ==========================================
# CENTRE DE NOTIFICATIONS
# ==========================================

@st.fragment(run_every="15s")
def message_nav(active):

    from collaboration_v97 import rpc, count_label

    try:

        counts = rpc("af97_unread") or {}

        count = counts.get("direct", 0)

    except CloudError:

        count = None

    suffix = (

        count_label(count)

        if preferences().get(
            "show_message_count", True
        )

        else ""

    )

    if st.button(

        "Messagerie interne" + suffix,

        icon=":material/chat:",

        key="af98_nav_messages",

        type=(
            "primary"
            if active == "Messagerie interne"
            else "secondary"
        ),

        use_container_width=True

    ):

        st.session_state["af_ui_page"] = (
            "Messagerie interne"
        )

        st.rerun()


def open_from_notification(dossier_id):

    st.session_state["af98_open"] = dossier_id

    st.session_state["af_ui_page"] = "Mes dossiers"


@st.fragment(run_every="30s")
def afficher_notifications():

    from collaboration_v97 import rpc

    heading(

        "Mes notifications",

        "Retrouvez les informations qui nécessitent votre attention."

    )

    try:

        counts = rpc("af97_unread") or {}

        direct = int(counts.get("direct", 0))

        groups = int(counts.get("groups", 0))

        if direct:

            if st.button(

                f"{direct} message(s) individuel(s) non lu(s)",

                icon=":material/chat:",

                use_container_width=True,

                key="af98_notif_messages"

            ):

                st.session_state["af_ui_page"] = (
                    "Messagerie interne"
                )

                st.rerun()

        if groups:

            st.info(

                f"{groups} message(s) non lu(s) dans vos groupes "
                "et canaux. Consultez votre espace entreprise."

            )

        dossiers = get_dossiers()

    except CloudError as error:

        st.error(str(error))
        return

    current = today()

    horizon = current + timedelta(
        days=reminder_days()
    )

    active = [

        item for item in dossiers

        if item["status"] != "done"

    ]

    delayed = [

        item for item in active

        if overdue(item)

    ]

    upcoming = [

        item for item in active

        if item.get("due_on")

        and current <= date_value(
            item["due_on"]
        ) <= horizon

    ]

    scheduled = [

        item for item in active

        if item.get("work_on")
        == current.isoformat()

    ]

    for label, items in [

        ("Dossiers en retard", delayed),

        ("Échéances proches", upcoming),

        ("Travail prévu aujourd'hui", scheduled)

    ]:

        st.markdown("#### " + label)

        if not items:

            st.caption("Aucun dossier.")

        for item in items:

            with st.container(border=True):

                st.text(item["title"])

                st.caption(

                    "Remise : "
                    + date_label(item.get("due_on"))

                )

                if st.button(

                    "Ouvrir",

                    key=(
                        "af98_notif_"
                        + label + item["id"]
                    )

                ):

                    open_from_notification(item["id"])

                    st.rerun()

    from management_v99 import assignment_notifications

    assignment_notifications()

    st.caption(
        "Les alertes de dossiers disparaissent "
        "lorsque le dossier est terminé."
    )


# ==========================================
# PHOTO DE PROFIL
# ==========================================

def get_avatar():

    if "af98_avatar" in st.session_state:

        return st.session_state["af98_avatar"]

    try:

        rows = api(

            "GET",

            AVATARS,

            params={

                "select": "image_data",

                "limit": 1

            }

        ) or []

        photo = rows[0]["image_data"] if rows else ""

        if (

            len(photo) > 100000

            or not re.fullmatch(
                r"[A-Za-z0-9+/=]*",
                photo
            )

        ):

            photo = ""

        st.session_state["af98_avatar"] = photo

        return photo

    except CloudError:

        return ""


def avatar_markup(initials):

    photo = get_avatar()

    if not photo:

        return initials

    return (

        '<img alt="Photo de profil" '
        'style="width:100%;height:100%;'
        'border-radius:50%;object-fit:cover;" '
        'src="data:image/jpeg;base64,'
        + photo + '">'

    )


def afficher_profil():

    from onboarding_v92 import edit_profile

    heading(

        "Mon profil",

        "Personnalisez votre compte AdminFlow."

    )

    photo = get_avatar()

    if photo:

        try:

            st.image(
                base64.b64decode(photo, validate=True),
                width=110
            )

        except Exception:

            pass

    else:

        st.caption(
            "Aucune photo de profil."
        )

    uploaded = st.file_uploader(

        "Choisir une photo",

        type=["jpg", "jpeg", "png", "webp"],

        key="af98_photo_upload"

    )

    if st.button(

        "Enregistrer ma photo",

        disabled=uploaded is None,

        type="primary"

    ):

        try:

            if uploaded.size > 5 * 1024 * 1024:

                raise ValueError(
                    "Photo trop volumineuse (5 Mio maximum)."
                )

            with Image.open(
                io.BytesIO(uploaded.getvalue())
            ) as source:

                if source.width * source.height > 20000000:

                    raise ValueError(
                        "Dimensions de photo trop importantes."
                    )

                source = ImageOps.exif_transpose(source)

                image = ImageOps.fit(

                    source.convert("RGB"),

                    (160, 160)

                )

                buffer = io.BytesIO()

                image.save(
                    buffer,
                    format="JPEG",
                    quality=85
                )

            encoded = base64.b64encode(

                buffer.getvalue()

            ).decode("ascii")

            if photo:

                api(

                    "PATCH",

                    AVATARS,

                    params={
                        "user_id": "eq." + uid()
                    },

                    body={"image_data": encoded},

                    prefer="return=representation"

                )

            else:

                api(

                    "POST",

                    AVATARS,

                    body={"image_data": encoded}

                )

            st.session_state.pop("af98_avatar", None)

            st.rerun()

        except (ValueError, OSError, CloudError) as error:

            st.error(str(error))

    if photo and st.button("Retirer ma photo"):

        try:

            api(

                "DELETE",

                AVATARS,

                params={
                    "user_id": "eq." + uid()
                }

            )

            st.session_state.pop("af98_avatar", None)

            st.rerun()

        except CloudError as error:

            st.error(str(error))

    st.divider()

    st.caption(account().get("email", ""))

    edit_profile()


# ==========================================
# PREFERENCES PERSONNELLES
# ==========================================

def afficher_preferences():

    from guide_v94 import save_preference

    heading(

        "Mes préférences",

        "Adaptez AdminFlow à votre organisation."

    )

    prefs = preferences()

    zones = [

        "Europe/Paris",

        "Europe/London",

        "America/Montreal",

        "UTC"

    ]

    current_zone = prefs.get(
        "timezone", "Europe/Paris"
    )

    if current_zone not in zones:

        current_zone = "Europe/Paris"

    with st.form("af98_preferences_form"):

        timezone = st.selectbox(

            "Fuseau horaire",

            zones,

            index=zones.index(current_zone)

        )

        days = st.selectbox(

            "Afficher les échéances à venir",

            [1, 3, 7, 14],

            index=[1, 3, 7, 14].index(
                reminder_days()
            ),

            format_func=lambda k: (
                f"{k} jour(s) avant la remise"
            )

        )

        show_count = st.checkbox(

            "Afficher le nombre de messages non lus",

            value=prefs.get(
                "show_message_count", True
            ) is True

        )

        save = st.form_submit_button(

            "Enregistrer mes préférences",

            type="primary",

            use_container_width=True

        )

    if save:

        if save_preference(

            "af98_preferences",

            {

                "timezone": timezone,

                "reminder_days": days,

                "show_message_count": show_count

            }

        ):

            st.rerun()

    st.divider()

    if st.button("Consulter mes anciennes sauvegardes"):

        st.session_state["af_ui_page"] = (
            "Anciennes sauvegardes"
        )

        st.rerun()


def afficher_anciennes_sauvegardes():

    from archive_v8 import (
        lister_archives, charger_archive
    )

    heading(

        "Anciennes sauvegardes",

        "Retrouvez vos archives personnelles des versions précédentes."

    )

    try:

        archives = lister_archives()

        index = {
            item["id"]: item for item in archives
        }

        if not index:

            st.info("Aucune sauvegarde personnelle.")
            return

        selected = st.selectbox(

            "Archive",

            list(index),

            format_func=lambda k: index[k]["label"]

        )

        archive = charger_archive(selected)

        st.download_button(

            "Exporter la sauvegarde JSON",

            data=json.dumps(
                archive,
                ensure_ascii=False
            ).encode("utf-8"),

            file_name="ancienne-sauvegarde.json",

            mime="application/json"

        )

    except CloudError as error:

        st.error(str(error))


# ==========================================
# MENU DE L'ESPACE PERSONNEL
# ==========================================

def afficher_personal_v98():

    from enterprise_v9 import (

        user, context, ROLE_LABELS,
        logout, afficher_enterprise_v9

    )

    from ui_sidebar import render_account

    from guide_v94 import (

        prepare_guide,
        afficher_guide_v94

    )

    from messaging_v96 import afficher_messaging_v96

    from management_v99 import afficher_mes_dossiers

    from gmail_v101 import afficher_gmail_v101
    from documents import afficher_documents

    routes = {

        "Mes e-mails": afficher_gmail_v101,

        "Mes documents": afficher_documents,

        "Mes dossiers": afficher_mes_dossiers,

        "Mon calendrier": afficher_calendrier,

        "Messagerie interne": afficher_messaging_v96,

        "Mes notifications": afficher_notifications,

        "Mon profil": afficher_profil,

        "Mes préférences": afficher_preferences,

        "Mes entreprises": afficher_enterprise_v9,

        "Guide de démarrage": afficher_guide_v94,

        "Anciennes sauvegardes":
            afficher_anciennes_sauvegardes

    }

    prepare_guide()

    if st.session_state.get(
        "af_ui_page"
    ) not in routes:

        st.session_state["af_ui_page"] = "Mes dossiers"

    active = st.session_state["af_ui_page"]

    def navigate(route):

        st.session_state["af_ui_page"] = route

    with st.sidebar:

        with st.container(key="af_ui_nav"):

            sections = [

                ("MON ORGANISATION", [

                    ("Mes dossiers", "folder_open", "dossiers"),

                    ("Mon calendrier", "calendar_month", "calendar"),

                    ("Messagerie interne", "chat", "messages"),

                    ("Mes e-mails", "mail", "emails"),

                    ("Mes documents", "description", "documents"),

                    ("Mes notifications", "notifications", "notifications")

                ]),

                ("MON COMPTE", [

                    ("Mon profil", "person", "profile"),

                    ("Mes préférences", "settings", "settings"),

                    ("Mes entreprises", "apartment", "companies")

                ]),

                ("ASSISTANCE", [

                    ("Guide de démarrage", "menu_book", "guide")

                ])

            ]

            for section, items in sections:

                st.markdown(

                    f'<div class="af-menu-title">'
                    f'{section}</div>',

                    unsafe_allow_html=True

                )

                for route, icon, key in items:

                    if route == "Messagerie interne":

                        message_nav(active)

                        continue

                    st.button(

                        route,

                        icon=f":material/{icon}:",

                        key="af98_nav_" + key,

                        type=(
                            "primary"
                            if active == route
                            else "secondary"
                        ),

                        use_container_width=True,

                        on_click=navigate,

                        args=(route,)

                    )

        st.divider()

        render_account(

            user(), context(),
            ROLE_LABELS, logout

        )

        st.caption("AdminFlow • Version 0.10.4")

    routes[active]()

