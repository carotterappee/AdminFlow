
import base64
import io
import re

from datetime import date
from pathlib import Path
from html import escape

import pandas as pd
import streamlit as st

from PIL import Image, ImageOps

from archive_v8 import api, CloudError


COMPANY = "/rest/v1/af99_company_profiles"
DEPARTMENTS = "/rest/v1/af99_departments"
STAFF = "/rest/v1/af99_staff"
ASSIGNMENTS = "/rest/v1/af99_assignments"
AUDIT = "/rest/v1/af99_audit"

MAX_FILE = 1024 * 1024

FORMATS = [
    "pdf", "docx", "xlsx", "pptx", "txt",
    "csv", "png", "jpg", "jpeg", "odt", "ods"
]

STATES = {
    "todo": "À faire",
    "doing": "En cours",
    "waiting": "En attente",
    "done": "Rendu",
    "cancelled": "Annulé"
}

ROLES = {
    "owner": "Administrateur",
    "manager": "Gestionnaire",
    "viewer": "Lecteur"
}

MISSION_FIELDS = (
    "id,organization_id,assigned_by,assignee_id,"
    "title,instructions,work_on,due_on,priority,"
    "state,response,file_name,result_name,"
    "created_at,updated_at"
)


# ==========================================
# FONCTIONS COMMUNES
# ==========================================

def identity():

    from enterprise_v9 import user

    return user()["id"]


def owner():

    from enterprise_v9 import is_owner

    return is_owner()


def current_org():

    from enterprise_v9 import context

    return context().get("id")


def heading(title, description):

    from personal_v98 import heading as render_heading

    render_heading(title, description)


def get_rows(table, org, fields="*", limit=500):

    return api(
        "GET",
        table,
        params={
            "organization_id": "eq." + org,
            "select": fields,
            "limit": limit
        }
    ) or []


def save_record(table, filters, body, exists):

    if exists:

        result = api(
            "PATCH",
            table,
            params=filters,
            body=body,
            prefer="return=representation"
        )

    else:

        result = api(
            "POST",
            table,
            body=body,
            prefer="return=representation"
        )

    if not result:

        raise CloudError(
            "Enregistrement non confirmé."
        )

    return result[0]


def flash(message):

    st.session_state["af99_flash"] = message

    st.rerun()


def show_flash():

    if "af99_flash" in st.session_state:

        st.success(
            st.session_state.pop("af99_flash")
        )


def safe_name(value):

    from messaging_v96 import safe_button_text

    return safe_button_text(str(value))


# ==========================================
# FICHE ENTREPRISE ET LOGO
# ==========================================

def company_profile(org):

    rows = get_rows(COMPANY, org, limit=1)

    return rows[0] if rows else {}


def valid_logo(value):

    return (
        isinstance(value, str)
        and 0 < len(value) <= 100000
        and re.fullmatch(
            r"[A-Za-z0-9+/=]+", value
        )
    )


def logo_markup(org):

    if not org:

        return ""

    try:

        data = company_profile(org).get("logo_data")

        if not valid_logo(data):

            return ""

        return (
            '<img alt="Logo entreprise" '
            'style="width:48px;height:48px;'
            'object-fit:contain;background:white;'
            'border-radius:10px;padding:4px;'
            'margin-bottom:10px;" '
            'src="data:image/jpeg;base64,'
            + data + '">'
        )

    except CloudError:

        return ""


def prepare_logo(upload):

    if upload.size > 5 * 1024 * 1024:

        raise ValueError(
            "Le logo doit faire moins de 5 Mio."
        )

    with Image.open(
        io.BytesIO(upload.getvalue())
    ) as source:

        if source.width * source.height > 20000000:

            raise ValueError(
                "Dimensions trop importantes."
            )

        image = ImageOps.exif_transpose(source)
        image.thumbnail((220, 220))

        image = image.convert("RGBA")

        background = Image.new(
            "RGBA", image.size, "white"
        )

        background.alpha_composite(image)

        buffer = io.BytesIO()

        background.convert("RGB").save(
            buffer,
            format="JPEG",
            quality=85
        )

        result = base64.b64encode(
            buffer.getvalue()
        ).decode("ascii")

        if not valid_logo(result):

            raise ValueError("Logo trop volumineux.")

        return result


def company_panel(org):

    info = company_profile(org)

    logo = info.get("logo_data")

    if valid_logo(logo):

        st.image(
            base64.b64decode(logo),
            width=100
        )

    fields = [
        ("siren", "SIREN"),
        ("sector", "Secteur d'activité"),
        ("address", "Adresse du siège"),
        ("phone", "Téléphone"),
        ("email", "Adresse e-mail"),
        ("website", "Site Internet")
    ]

    if not owner():

        for key, label in fields:

            st.caption(label)

            st.text(
                info.get(key) or "Non renseigné"
            )

        return

    with st.container(border=True):

        with st.form("af99_company_" + org):

            uploaded = st.file_uploader(

                "Logo de l'entreprise",

                type=["png", "jpg", "jpeg", "webp"]

            )

            remove_logo = st.checkbox(
                "Retirer le logo actuel"
            )

            data = {}

            for key, label in fields:

                data[key] = st.text_input(

                    label,

                    value=info.get(key, ""),

                    max_chars={
                        "siren": 12,
                        "sector": 150,
                        "address": 500,
                        "phone": 50,
                        "email": 254,
                        "website": 300
                    }[key]

                ).strip()

            submit = st.form_submit_button(

                "Enregistrer la fiche entreprise",

                type="primary",

                use_container_width=True

            )

        if submit:

            try:

                data["siren"] = re.sub(
                    r"\s", "", data["siren"]
                )

                if data["siren"] and not re.fullmatch(
                    r"[0-9]{9}", data["siren"]
                ):

                    raise ValueError(
                        "Le SIREN doit comporter 9 chiffres."
                    )

                if remove_logo:

                    data["logo_data"] = None

                elif uploaded:

                    data["logo_data"] = prepare_logo(
                        uploaded
                    )

                if not info:

                    data["organization_id"] = org

                save_record(

                    COMPANY,

                    {"organization_id": "eq." + org},

                    data,

                    bool(info)

                )

                flash("Fiche entreprise enregistrée.")

            except (ValueError, OSError, CloudError) as error:

                st.error(str(error))


# ==========================================
# ANNUAIRE
# ==========================================

def coworkers(org):

    from messaging_v96 import directory, contact_name

    from enterprise_v9 import (
        user, list_organizations
    )

    people = [

        {
            **c,
            "name": contact_name(c)
        }

        for c in directory(org)

    ]

    me = user()

    profile = me.get("profile") or {}

    organization = next(
        (
            o for o in list_organizations()
            if o["id"] == org
        ),
        {}
    )

    name = " ".join(
        str(profile.get(k) or "").strip()
        for k in ["first_name", "last_name"]
    ).strip()

    people.append({

        "user_id": me["id"],

        "name": name or contact_name({
            "email": me.get("email", "")
        }),

        "email": me.get("email", ""),

        "position": profile.get("position", ""),

        "role": organization.get("role")

    })

    return people


def organization_data(org):

    departments = get_rows(DEPARTMENTS, org)

    staff = get_rows(STAFF, org)

    return (
        {d["id"]: d for d in departments},
        {m["user_id"]: m for m in staff}
    )


def directory_panel(org):

    people = coworkers(org)

    departments, staff = organization_data(org)

    search = st.text_input(

        "Rechercher un salarié",

        placeholder="Nom, fonction, service..."

    ).strip().casefold()

    grouped = {}

    for person in people:

        data = staff.get(person["user_id"], {})

        department = departments.get(
            data.get("department_id"), {}
        ).get("name", "Non affecté")

        if person.get("role") == "owner":

            department = "Direction"

        job = (

            data.get("job_title")

            or person.get("position")

            or ROLES.get(person.get("role"), "")

        )

        if search not in (
            person["name"] + " "
            + str(job) + " "
            + department
        ).casefold():

            continue

        grouped.setdefault(department, []).append(
            (person, job)
        )

    for service, members in grouped.items():

        st.subheader(service)

        cols = st.columns(2)

        for i, (person, job) in enumerate(members):

            with cols[i % 2]:

                with st.container(border=True):

                    st.markdown(
                        "**" + safe_name(person["name"]) + "**"
                    )

                    st.text(job)

                    st.caption(person.get("email", ""))

                    st.caption(
                        ROLES.get(person.get("role"), "")
                    )


# ==========================================
# SERVICES ET PERMISSIONS
# ==========================================

def services_panel(org):

    departments, staff = organization_data(org)

    if owner():

        with st.expander("Créer un service"):

            with st.form("af99_create_department"):

                name = st.text_input(
                    "Nom du service",
                    max_chars=80
                )

                description = st.text_area(
                    "Description",
                    max_chars=1000
                )

                submit = st.form_submit_button(
                    "Créer le service",
                    type="primary"
                )

            if submit:

                if len(name.strip()) < 2:

                    st.warning("Nom du service invalide.")

                else:

                    try:

                        save_record(

                            DEPARTMENTS,

                            {},

                            {
                                "organization_id": org,
                                "name": name.strip(),
                                "description": description
                            },

                            False

                        )

                        flash("Service créé.")

                    except CloudError as error:

                        st.error(str(error))

    if not departments:

        st.info("Aucun service créé.")

    for department in departments.values():

        count = sum(
            m.get("department_id") == department["id"]
            for m in staff.values()
        )

        with st.container(border=True):

            st.subheader(department["name"])

            st.text(department["description"])

            st.caption(
                f"{count} collaborateur(s)"
            )

            if owner():

                with st.expander("Modifier le service"):

                    with st.form(
                        "af99_department_" + department["id"]
                    ):

                        name = st.text_input(
                            "Nom",
                            department["name"],
                            max_chars=80
                        )

                        description = st.text_area(
                            "Description",
                            department["description"],
                            max_chars=1000
                        )

                        save = st.form_submit_button(
                            "Enregistrer"
                        )

                    if save:

                        try:

                            save_record(
                                DEPARTMENTS,
                                {"id": "eq." + department["id"]},
                                {
                                    "name": name.strip(),
                                    "description": description
                                },
                                True
                            )

                            flash("Service modifié.")

                        except CloudError as error:

                            st.error(str(error))


def permissions_panel(org):

    if not owner():

        return

    from enterprise_v9 import (
        change_member_role, remove_member
    )

    from invitations_v93 import invitation_panel

    people = {

        c["user_id"]: c

        for c in coworkers(org)

        if c["user_id"] != identity()

    }

    departments, staff = organization_data(org)

    invitation_panel()

    if not people:

        st.info(
            "Invitez un collaborateur pour "
            "configurer ses permissions."
        )

        return

    selected = st.selectbox(

        "Collaborateur à configurer",

        list(people),

        format_func=lambda k: people[k]["name"]

    )

    person = people[selected]

    existing = staff.get(selected, {})

    roles = ["manager", "viewer"]

    st.markdown("#### Niveau d'accès")

    with st.form("af99_role_" + selected):

        role = st.selectbox(

            "Rôle",

            roles,

            index=roles.index(person["role"]),

            format_func=lambda k: ROLES[k]

        )

        save_role = st.form_submit_button(
            "Enregistrer le rôle"
        )

    if save_role:

        try:

            change_member_role(selected, role)

            flash("Rôle mis à jour.")

        except CloudError as error:

            st.error(str(error))

    st.markdown("#### Service et permissions individuelles")

    options = [None] + list(departments)

    service = existing.get("department_id")

    if service not in options:

        service = None

    with st.form("af99_permissions_" + selected):

        department = st.selectbox(

            "Service",

            options,

            index=options.index(service),

            format_func=lambda k: (
                departments[k]["name"]
                if k else "Non affecté"
            )

        )

        job = st.text_input(

            "Fonction",

            existing.get("job_title", ""),

            max_chars=120

        )

        save_archives = st.checkbox(

            "Autoriser les sauvegardes professionnelles",

            value=existing.get(
                "can_save_archives", True
            ),

            disabled=person["role"] == "viewer"

        )

        share_files = st.checkbox(

            "Autoriser le partage de documents",

            value=existing.get(
                "can_share_files", True
            )

        )

        share_reports = st.checkbox(

            "Autoriser le partage de rapports",

            value=existing.get(
                "can_share_reports", True
            )

        )

        save = st.form_submit_button(

            "Enregistrer les permissions",

            type="primary",

            use_container_width=True

        )

    if save:

        data = {

            "department_id": department,

            "job_title": job.strip(),

            "can_save_archives": save_archives,

            "can_share_files": share_files,

            "can_share_reports": share_reports

        }

        if not existing:

            data.update({

                "organization_id": org,

                "user_id": selected

            })

        try:

            save_record(

                STAFF,

                {
                    "organization_id": "eq." + org,
                    "user_id": "eq." + selected
                },

                data,

                bool(existing)

            )

            flash("Permissions enregistrées.")

        except CloudError as error:

            st.error(str(error))

    st.caption(
        "Le rôle Lecteur ne permet jamais "
        "de créer des sauvegardes professionnelles."
    )

    with st.expander("Retirer le collaborateur"):

        confirm = st.checkbox(

            "Je confirme le retrait de ses accès.",

            key="af99_remove_confirm_" + selected

        )

        if st.button(

            "Retirer de l'entreprise",

            disabled=not confirm,

            key="af99_remove_" + selected

        ):

            try:

                remove_member(selected)

                flash("Accès retirés.")

            except CloudError as error:

                st.error(str(error))


# ==========================================
# HISTORIQUE DES ACTIONS
# ==========================================

def audit_panel(org):

    if not owner():

        return

    labels = {

        "af99_company_profiles":
            "Fiche entreprise",

        "af99_departments":
            "Service",

        "af99_staff":
            "Permissions individuelles",

        "af99_assignments":
            "Mission",

        "af9_members":
            "Collaborateur",

        "af93_invitations":
            "Invitation"

    }

    actions = {

        "INSERT": "Création",

        "UPDATE": "Modification",

        "DELETE": "Suppression"

    }

    people = {

        c["user_id"]: c["name"]

        for c in coworkers(org)

    }

    rows = api(

        "GET",

        AUDIT,

        params={

            "organization_id": "eq." + org,

            "order": "created_at.desc",

            "limit": 200

        }

    ) or []

    data = []

    for row in rows:

        table, action = row["action"].split(":", 1)

        old = row.get("previous_state") or ""

        new = row.get("new_state") or ""

        data.append({

            "Date UTC":
                row["created_at"][:19].replace("T", " "),

            "Utilisateur": people.get(
                row.get("actor_id"),
                "Ancien membre / système"
            ),

            "Rubrique": labels.get(table, table),

            "Action": actions.get(action, action),

            "Ancien état": STATES.get(
                old, ROLES.get(old, old)
            ),

            "Nouvel état": STATES.get(
                new, ROLES.get(new, new)
            )

        })

    if not data:

        st.info(
            "Aucune action enregistrée pour le moment."
        )

        return

    st.dataframe(
        pd.DataFrame(data),
        hide_index=True,
        use_container_width=True
    )

    st.caption(
        "200 dernières actions administratives. "
        "Les messages et contenus des documents "
        "ne sont pas enregistrés dans ce journal."
    )


# ==========================================
# NOUVELLE PAGE MON ENTREPRISE
# ==========================================

def afficher_company_v99():

    from enterprise_v9 import context

    org = current_org()

    if not org:

        st.error("Sélectionnez une entreprise.")
        return

    heading(

        context().get("name", "Mon entreprise"),

        "Fiche entreprise, organisation et collaborateurs."

    )

    show_flash()

    options = [

        "Fiche entreprise",

        "Annuaire",

        "Services"

    ]

    if owner():

        options.extend([

            "Permissions",

            "Historique"

        ])

    section = st.segmented_control(

        "Rubrique",

        options,

        default=options[0],

        selection_mode="single",

        label_visibility="collapsed"

    ) or options[0]

    try:

        if section == "Fiche entreprise":

            company_panel(org)

        elif section == "Annuaire":

            directory_panel(org)

        elif section == "Services":

            services_panel(org)

        elif section == "Permissions":

            permissions_panel(org)

        elif section == "Historique":

            audit_panel(org)

    except CloudError as error:

        st.error(str(error))


# ==========================================
# DOCUMENTS DES MISSIONS
# ==========================================

def encode_file(upload):

    name = str(upload.name).replace(
        "\\", "/"
    ).split("/")[-1]

    suffix = Path(name).suffix.lower()

    stem = re.sub(
        r"[^A-Za-z0-9_-]",
        "_",
        Path(name).stem
    )[:100]

    name = (stem or "document") + suffix

    data = upload.getvalue()

    if suffix.lstrip(".") not in FORMATS:

        raise ValueError("Format non autorisé.")

    if not 1 <= len(data) <= MAX_FILE:

        raise ValueError(
            "Le fichier est limité à 1 Mio."
        )

    return (

        name,

        base64.b64encode(data).decode("ascii")

    )


def file_download(mission, result=False):

    name_key = (
        "result_name" if result else "file_name"
    )

    data_key = (
        "result_data" if result else "file_data"
    )

    if not mission.get(name_key):

        return

    key = (
        "af99_file_open_"
        + mission["id"]
        + "_" + name_key
    )

    if st.button(

        "Préparer : "
        + safe_name(mission[name_key]),

        icon=":material/download:",

        key=key

    ):

        try:

            rows = api(

                "GET",

                ASSIGNMENTS,

                params={

                    "id": "eq." + mission["id"],

                    "select": name_key + "," + data_key

                }

            ) or []

            if not rows:

                raise CloudError(
                    "Document indisponible."
                )

            row = rows[0]

            data = base64.b64decode(

                row[data_key],

                validate=True

            )

            if len(data) > MAX_FILE:

                raise ValueError(
                    "Document trop volumineux."
                )

            st.download_button(

                "Télécharger le document",

                data=data,

                file_name=row[name_key],

                mime="application/octet-stream",

                key=key + "_download",

                on_click="ignore"

            )

        except (ValueError, CloudError, TypeError) as error:

            st.error(str(error))


# ==========================================
# MISSIONS ET ECHEANCES
# ==========================================

def mission_overdue(mission):

    from personal_v98 import today

    return (

        mission["state"] not in ("done", "cancelled")

        and mission["due_on"] < today().isoformat()

    )


def received_assignments():

    return api(

        "GET",

        ASSIGNMENTS,

        params={

            "assignee_id": "eq." + identity(),

            "select": MISSION_FIELDS,

            "order": "due_on.asc",

            "limit": 500

        }

    ) or []


def mission_label(mission):

    from personal_v98 import today, date_value

    if mission_overdue(mission):

        days = (
            today() - date_value(mission["due_on"])
        ).days

        return f"En retard · {days} j"

    if (

        mission["priority"] == "high"

        and mission["state"] not in ("done", "cancelled")

    ):

        return "Priorité haute · " + STATES[
            mission["state"]
        ]

    return STATES[mission["state"]]


def mission_card(mission, person, selection_key):

    from personal_v98 import date_label

    with st.container(border=True):

        a, b = st.columns([3, 1])

        a.markdown(
            "**" + safe_name(mission["title"]) + "**"
        )

        if mission_overdue(mission):

            b.error(mission_label(mission))

        else:

            b.caption(mission_label(mission))

        st.caption(person)

        st.caption(

            "Remise : "

            + date_label(mission["due_on"])

        )

        if mission.get("file_name"):

            st.caption(
                "Document joint : " + mission["file_name"]
            )

        if st.button(

            "Ouvrir la mission",

            icon=":material/folder_open:",

            key=selection_key + "_" + mission["id"],

            use_container_width=True

        ):

            st.session_state[selection_key] = mission["id"]

            st.rerun()


def mission_list(missions, names, selection_key):

    groups = [

        (
            "Urgent et en retard",
            [
                m for m in missions
                if mission_overdue(m)
                or (
                    m["priority"] == "high"
                    and m["state"] not in (
                        "done", "cancelled"
                    )
                )
            ]
        )

    ]

    urgent_ids = {
        m["id"] for m in groups[0][1]
    }

    for state, label in STATES.items():

        groups.append((

            label,

            [
                m for m in missions
                if m["state"] == state
                and m["id"] not in urgent_ids
            ]

        ))

    for label, rows in groups:

        if not rows:

            continue

        with st.expander(

            f"{label} ({len(rows)})",

            expanded=label not in ("Rendu", "Annulé")

        ):

            for mission in rows:

                mission_card(

                    mission,

                    names.get(mission["id"], ""),

                    selection_key

                )

    if not missions:

        st.info("Aucune mission pour le moment.")


# ==========================================
# ATTRIBUER UNE MISSION
# ==========================================

def assignment_form(org, people):

    from personal_v98 import today

    if not people:

        st.info(
            "Invitez d'abord des collaborateurs."
        )

        return

    with st.form(

        "af99_create_assignment",

        clear_on_submit=False

    ):

        assignee = st.selectbox(

            "Collaborateur destinataire",

            list(people),

            format_func=lambda k: people[k]

        )

        title = st.text_input(

            "Nom de la mission",

            max_chars=150

        )

        instructions = st.text_area(

            "Instructions et résultat attendu",

            max_chars=5000,

            placeholder=(
                "Travail demandé, documents à vérifier, "
                "résultat à remettre..."
            )

        )

        a, b = st.columns(2)

        work = a.date_input(

            "Date de travail prévue",

            value=None,

            format="DD/MM/YYYY"

        )

        due = b.date_input(

            "Date limite de remise",

            value=today(),

            format="DD/MM/YYYY"

        )

        priority = st.selectbox(

            "Priorité",

            ["normal", "high"],

            format_func=lambda k: (
                "Haute" if k == "high" else "Normale"
            )

        )

        document = st.file_uploader(

            "Document de travail",

            type=FORMATS

        )

        st.caption(
            "Document facultatif · 1 Mio maximum"
        )

        submit = st.form_submit_button(

            "Attribuer la mission",

            type="primary",

            use_container_width=True

        )

    if submit:

        try:

            if not title.strip():

                raise ValueError(
                    "Renseignez le nom de la mission."
                )

            if not due or (work and work > due):

                raise ValueError(
                    "Vérifiez les dates de la mission."
                )

            data = {

                "organization_id": org,

                "assignee_id": assignee,

                "title": title.strip(),

                "instructions": instructions,

                "work_on": (
                    work.isoformat() if work else None
                ),

                "due_on": due.isoformat(),

                "priority": priority

            }

            if document:

                name, content = encode_file(document)

                data.update({

                    "file_name": name,

                    "file_data": content

                })

            save_record(

                ASSIGNMENTS,

                {},

                data,

                False

            )

            flash(
                "Mission attribuée à " + people[assignee]
            )

        except (ValueError, CloudError) as error:

            st.error(str(error))


# ==========================================
# SUIVI PAR LE RESPONSABLE
# ==========================================

def owner_mission_detail(mission):

    from personal_v98 import date_value

    st.subheader(mission["title"])

    st.caption(mission_label(mission))

    st.text(mission["instructions"])

    file_download(mission)

    st.markdown("#### Réponse du collaborateur")

    st.text(
        mission.get("response")
        or "Aucune réponse pour le moment."
    )

    file_download(mission, result=True)

    if mission["state"] in ("done", "cancelled"):

        return

    with st.expander("Modifier ou annuler la mission"):

        with st.form("af99_edit_" + mission["id"]):

            title = st.text_input(
                "Nom",
                mission["title"],
                max_chars=150
            )

            instructions = st.text_area(
                "Instructions",
                mission["instructions"],
                max_chars=5000
            )

            work = st.date_input(

                "Date de travail",

                value=date_value(mission["work_on"]),

                format="DD/MM/YYYY"

            )

            due = st.date_input(

                "Date de remise",

                value=date_value(mission["due_on"]),

                format="DD/MM/YYYY"

            )

            priority = st.selectbox(

                "Priorité",

                ["normal", "high"],

                index=int(
                    mission["priority"] == "high"
                ),

                format_func=lambda k: (
                    "Haute" if k == "high" else "Normale"
                )

            )

            cancel = st.checkbox(
                "Annuler définitivement cette mission"
            )

            save = st.form_submit_button(
                "Enregistrer"
            )

        if save:

            if not title.strip() or not due:

                st.warning("Informations invalides.")
                return

            if work and work > due:

                st.warning("Dates incompatibles.")
                return

            try:

                api(

                    "POST",

                    "/rest/v1/rpc/af99_manage_assignment",

                    body={

                        "p_id": mission["id"],

                        "p_title": title.strip(),

                        "p_instructions": instructions,

                        "p_work": (
                            work.isoformat()
                            if work else None
                        ),

                        "p_due": due.isoformat(),

                        "p_priority": priority,

                        "p_cancel": cancel

                    }

                )

                flash("Mission mise à jour.")

            except CloudError as error:

                st.error(str(error))


def afficher_team_assignments():

    if not owner():

        st.error(
            "Accès réservé à l'administrateur."
        )

        return

    org = current_org()

    heading(

        "Missions d'équipe",

        "Distribuez le travail et suivez les échéances."

    )

    show_flash()

    try:

        people = {

            c["user_id"]: c["name"]

            for c in coworkers(org)

            if c["user_id"] != identity()

        }

        missions = get_rows(

            ASSIGNMENTS,

            org,

            MISSION_FIELDS

        )

    except CloudError as error:

        st.error(str(error))
        return

    missions.sort(key=lambda m: m["due_on"])

    a, b, c = st.columns(3)

    a.metric(

        "Missions actives",

        sum(
            m["state"] not in ("done", "cancelled")
            for m in missions
        )

    )

    b.metric(

        "En retard",

        sum(mission_overdue(m) for m in missions)

    )

    c.metric(

        "Rendues",

        sum(m["state"] == "done" for m in missions)

    )

    index = {m["id"]: m for m in missions}

    selection_key = "af99_owner_open"

    selected = st.session_state.get(selection_key)

    if selected in index:

        if st.button(

            "Retour aux missions",

            icon=":material/arrow_back:"

        ):

            st.session_state.pop(selection_key, None)

            st.rerun()

        mission = index[selected]

        st.caption(

            "Attribuée à : "

            + people.get(
                mission["assignee_id"], "Ancien membre"
            )

        )

        owner_mission_detail(mission)

        return

    with st.expander("Attribuer une nouvelle mission"):

        assignment_form(org, people)

    filter_people = st.selectbox(

        "Filtrer par collaborateur",

        [None] + list(people),

        format_func=lambda k: (
            people[k] if k else "Tous les collaborateurs"
        )

    )

    if filter_people:

        missions = [

            m for m in missions

            if m["assignee_id"] == filter_people

        ]

    names = {

        m["id"]: people.get(
            m["assignee_id"], "Ancien membre"
        )

        for m in missions

    }

    mission_list(missions, names, selection_key)


# ==========================================
# MISSION RECUE PAR LE SALARIE
# ==========================================

def recipient_detail(mission):

    from personal_v98 import date_label

    st.subheader(mission["title"])

    st.caption(mission_label(mission))

    st.markdown("#### Instructions")

    st.text(mission["instructions"])

    st.caption(

        "Travail prévu : "

        + date_label(mission.get("work_on"))

        + " · Remise : "

        + date_label(mission["due_on"])

    )

    file_download(mission)

    st.divider()

    if mission["state"] == "cancelled":

        st.info(
            "Cette mission a été annulée par le responsable."
        )

        return

    states = ["todo", "doing", "waiting", "done"]

    if mission.get("result_name"):

        file_download(mission, result=True)

    with st.form("af99_recipient_" + mission["id"]):

        state = st.selectbox(

            "Avancement",

            states,

            index=states.index(mission["state"]),

            format_func=lambda k: STATES[k]

        )

        response = st.text_area(

            "Commentaire pour votre responsable",

            value=mission.get("response", ""),

            max_chars=5000

        )

        result = st.file_uploader(

            "Joindre le travail réalisé",

            type=FORMATS

        )

        save = st.form_submit_button(

            "Enregistrer mon avancement",

            use_container_width=True

        )

        finish = st.form_submit_button(

            "Rendre la mission",

            type="primary",

            use_container_width=True

        )

    if save or finish:

        try:

            data = {

                "state": "done" if finish else state,

                "response": response

            }

            if result:

                name, content = encode_file(result)

                data.update({

                    "result_name": name,

                    "result_data": content

                })

            save_record(

                ASSIGNMENTS,

                {"id": "eq." + mission["id"]},

                data,

                True

            )

            flash("Avancement transmis au responsable.")

        except (ValueError, CloudError) as error:

            st.error(str(error))


def afficher_received_assignments():

    from enterprise_v9 import list_organizations

    show_flash()

    try:

        missions = received_assignments()

        companies = {

            org["id"]: org["name"]

            for org in list_organizations()

        }

    except CloudError as error:

        st.error(str(error))
        return

    selection_key = "af99_received_open"

    selected = st.session_state.get(selection_key)

    index = {m["id"]: m for m in missions}

    if selected in index:

        if st.button(

            "Retour aux dossiers reçus",

            icon=":material/arrow_back:"

        ):

            st.session_state.pop(selection_key, None)

            st.rerun()

        mission = index[selected]

        st.caption(

            "Entreprise : "

            + companies.get(
                mission["organization_id"], "Entreprise"
            )

        )

        recipient_detail(mission)

        return

    names = {

        m["id"]: companies.get(
            m["organization_id"], "Entreprise"
        )

        for m in missions

    }

    mission_list(missions, names, selection_key)


# ==========================================
# INTEGRATION DANS MES DOSSIERS
# ==========================================

def afficher_mes_dossiers():

    from personal_v98 import afficher_dossiers

    section = st.segmented_control(

        "Type de dossiers",

        ["Mes dossiers privés", "Dossiers reçus"],

        default="Mes dossiers privés",

        key="af99_dossier_section",

        selection_mode="single",

        label_visibility="collapsed"

    )

    if section == "Dossiers reçus":

        heading(

            "Dossiers reçus",

            "Travail confié par votre responsable."

        )

        afficher_received_assignments()

    else:

        afficher_dossiers()


# ==========================================
# INTEGRATION AU CALENDRIER
# ==========================================

def add_assignment_dates(add_entry):

    try:

        missions = received_assignments()

    except CloudError:

        st.warning(
            "Les échéances des missions sont indisponibles."
        )

        return

    for mission in missions:

        if mission["state"] in ("done", "cancelled"):

            continue

        add_entry(

            mission.get("work_on"),

            "Mission : " + mission["title"],

            "#2563EB"

        )

        add_entry(

            mission["due_on"],

            "Remise : " + mission["title"],

            "#B91C1C" if mission_overdue(mission)
            else "#B45309"

        )


# ==========================================
# NOTIFICATIONS DE MISSIONS
# ==========================================

def assignment_notifications():

    from personal_v98 import today, reminder_days

    from datetime import timedelta

    try:

        missions = received_assignments()

    except CloudError:

        st.caption(
            "Notifications de missions indisponibles."
        )

        return

    horizon = (
        today() + timedelta(days=reminder_days())
    ).isoformat()

    relevant = [

        m for m in missions

        if m["state"] not in ("done", "cancelled")

        and (

            m["state"] == "todo"

            or m["due_on"] <= horizon

            or m.get("work_on") == today().isoformat()

        )

    ]

    st.markdown("#### Missions confiées")

    if not relevant:

        st.caption("Aucune nouvelle mission ou échéance.")

    for mission in relevant:

        with st.container(border=True):

            st.text(mission["title"])

            st.caption(mission_label(mission))

            if st.button(

                "Ouvrir la mission",

                key="af99_notif_" + mission["id"]

            ):

                st.session_state["af99_received_open"] = (
                    mission["id"]
                )

                st.session_state["af99_dossier_section"] = (
                    "Dossiers reçus"
                )

                st.session_state["af_ui_page"] = (
                    "Mes dossiers"
                )

                st.rerun()

