import uuid

import pandas as pd
import streamlit as st


# ==========================================
# ADMINFLOW V0.9 - ENTERPRISE WORKSPACE
# ==========================================

ORG_TABLE = "/rest/v1/af9_organizations"
MEMBER_TABLE = "/rest/v1/af9_members"
ARCHIVE_TABLE = "/rest/v1/af9_org_archives"

CONTEXT = "af9_context"

ROLE_LABELS = {
    "owner": "Administrateur",
    "manager": "Gestionnaire",
    "viewer": "Lecteur",
    "personal": "Personnel"
}


def user():

    from archive_v8 import AUTH

    return st.session_state.get(AUTH, {})


def context():

    return st.session_state.get(
        CONTEXT,
        {"id": None, "role": "personal"}
    )


def is_owner():

    return context()["role"] == "owner"


def live_connections_allowed():

    # Les connecteurs avec des jetons globaux
    # restent désactivés jusqu'à la V0.10.

    return False


# ==========================================
# ENTREPRISES ET PERMISSIONS
# ==========================================

def list_organizations():

    from archive_v8 import api

    uid = user()["id"]

    organizations = api(
        "GET",
        ORG_TABLE,
        params={
            "select": "id,name,owner_id,created_at",
            "order": "name.asc",
            "limit": 100
        }
    ) or []

    memberships = api(
        "GET",
        MEMBER_TABLE,
        params={
            "user_id": "eq." + uid,
            "select": "organization_id,role",
            "limit": 100
        }
    ) or []

    roles = {
        m["organization_id"]: m["role"]
        for m in memberships
    }

    result = []

    for org in organizations:

        if org["owner_id"] == uid:

            role = "owner"

        else:

            role = roles.get(org["id"])

        if role not in (
            "owner", "manager", "viewer"
        ):
            continue

        result.append({
            **org,
            "role": role
        })

    return result


def create_organization(name):

    from archive_v8 import api, CloudError

    name = name.strip()

    if not 2 <= len(name) <= 120:

        raise CloudError(
            "Le nom doit contenir 2 à 120 caractères."
        )

    result = api(
        "POST",
        ORG_TABLE,
        body={"name": name},
        prefer="return=representation",
        params={
            "select": "id,name,owner_id"
        }
    )

    if not result:

        raise CloudError(
            "Création non confirmée."
        )

    return result[0]


def list_members(org_id):

    from archive_v8 import api

    return api(
        "GET",
        MEMBER_TABLE,
        params={
            "organization_id": "eq." + org_id,
            "select": "user_id,role,created_at",
            "order": "created_at.asc",
            "limit": 100
        }
    ) or []


def valid_uuid(value):

    return str(uuid.UUID(value.strip()))


def add_member(uid, role):

    from archive_v8 import api, CloudError

    if not is_owner():

        raise CloudError("Accès administrateur requis.")

    try:

        uid = valid_uuid(uid)

    except ValueError:

        raise CloudError("Identifiant utilisateur invalide.")

    if uid == user()["id"]:

        raise CloudError(
            "Vous êtes déjà administrateur."
        )

    if role not in ("manager", "viewer"):

        raise CloudError("Rôle invalide.")

    result = api(
        "POST",
        MEMBER_TABLE,
        body={
            "organization_id": context()["id"],
            "owner_id": user()["id"],
            "user_id": uid,
            "role": role
        },
        prefer="return=representation"
    )

    if not result:

        raise CloudError(
            "Ajout du collaborateur non confirmé."
        )


def change_member_role(uid, role):

    from archive_v8 import api, CloudError

    if not is_owner():

        raise CloudError("Accès administrateur requis.")

    if role not in ("manager", "viewer"):

        raise CloudError("Rôle invalide.")

    result = api(
        "PATCH",
        MEMBER_TABLE,
        params={
            "organization_id":
                "eq." + context()["id"],
            "user_id":
                "eq." + valid_uuid(uid)
        },
        body={"role": role},
        prefer="return=representation"
    )

    if not result:

        raise CloudError(
            "Modification non confirmée."
        )


def remove_member(uid):

    from archive_v8 import api, CloudError

    if not is_owner():

        raise CloudError("Accès administrateur requis.")

    result = api(
        "DELETE",
        MEMBER_TABLE,
        params={
            "organization_id":
                "eq." + context()["id"],
            "user_id":
                "eq." + valid_uuid(uid)
        },
        prefer="return=representation"
    )

    if not result:

        raise CloudError(
            "Suppression non confirmée."
        )


# ==========================================
# ISOLATION DES ESPACES DE TRAVAIL
# ==========================================

def switch_workspace(org):

    from archive_v8 import AUTH

    auth = st.session_state.get(AUTH)

    # Supprimer les documents, rapports et dossiers
    # temporaires de l'espace précédent.

    st.session_state.clear()

    if auth:
        st.session_state[AUTH] = auth

    if org is None:

        st.session_state[CONTEXT] = {
            "id": None,
            "name": "Espace personnel",
            "role": "personal"
        }

    else:

        st.session_state[CONTEXT] = {
            "id": org["id"],
            "name": org["name"],
            "role": org["role"]
        }

    st.rerun()


def logout():

    from archive_v8 import deconnexion

    deconnexion()
    st.rerun()


# ==========================================
# ROUTAGE DES ARCHIVES
# ==========================================

def scope_request(
    workspace,
    method,
    path,
    body=None,
    params=None
):

    method = method.upper()

    body = dict(body or {})
    params = dict(params or {})

    org_id = workspace.get("id")
    role = workspace.get("role")

    if not org_id:

        if role != "personal":
            raise PermissionError("Espace invalide.")

        return path, body, params

    if role not in ("owner", "manager", "viewer"):

        raise PermissionError("Accès non autorisé.")

    if method == "POST":

        if role not in ("owner", "manager"):

            raise PermissionError(
                "Le lecteur ne peut pas créer d'archives."
            )

        body["organization_id"] = org_id

    elif method == "DELETE":

        if role != "owner":

            raise PermissionError(
                "Seul l'administrateur peut supprimer."
            )

        params["organization_id"] = "eq." + org_id

    elif method == "GET":

        params["organization_id"] = "eq." + org_id

    else:

        raise PermissionError(
            "Opération non autorisée."
        )

    return ARCHIVE_TABLE, body, params


def archive_api(
    method,
    path,
    body=None,
    params=None,
    authenticated=True,
    prefer=None
):

    from archive_v8 import api, CloudError

    if not user():

        raise CloudError(
            "Connexion utilisateur requise."
        )

    try:

        path, body, params = scope_request(
            context(),
            method,
            path,
            body,
            params
        )

    except PermissionError as error:

        raise CloudError(str(error))

    return api(
        method,
        path,
        body=body if method == "POST" else None,
        params=params,
        authenticated=True,
        prefer=prefer
    )


def can_delete_archives():

    return context()["role"] in (
        "owner", "personal"
    )


# ==========================================
# PAGE DE CONNEXION GENERALE
# ==========================================

def require_workspace():

    from archive_v8 import (
        afficher_archive_v8,
        CloudError
    )

    if not user():

        from onboarding_v92 import afficher_auth

        afficher_auth()
        st.stop()

    try:

        organizations = list_organizations()

    except CloudError as error:

        st.error(str(error))

        if st.button("Se déconnecter"):

            logout()

        st.stop()

    from onboarding_v92 import first_company

    first_company(organizations)

    index = {
        org["id"]: org
        for org in organizations
    }

    current = context()

    active = current.get("id")

    if active is not None:

        org = index.get(active)

        # Recontrôle des permissions côté serveur.

        if (
            org is None
            or org["role"] != current["role"]
        ):

            switch_workspace(None)

    else:

        st.session_state[CONTEXT] = {
            "id": None,
            "name": "Espace personnel",
            "role": "personal"
        }

    with st.sidebar:

        from ui_sidebar import render_header
        render_header(context())

        options = [None] + list(index)

        names = [
            org["name"]
            for org in index.values()
        ] + ["Espace personnel"]

        def workspace_label(k):

            if k is None:
                return "Espace personnel"

            name = index[k]["name"]

            if names.count(name) > 1:
                return name + " · " + k[:6]

            return name

        selected = st.selectbox(

            "Espace de travail",

            options=options,

            index=options.index(active),

            format_func=workspace_label,

            label_visibility="collapsed",

            key="af9_workspace_selector"
        )

        if selected != active:

            st.warning(
                "Sauvegardez vos modifications avant "
                "de changer d'espace."
            )

            if st.button(
                "Changer d'espace",
                use_container_width=True
            ):

                switch_workspace(
                    index.get(selected)
                )

    # Les lecteurs disposent exclusivement
    # d'une interface de consultation.

    if context()["role"] == "personal":

        from personal_v98 import afficher_personal_v98

        afficher_personal_v98()

        st.stop()

    if context()["role"] == "viewer":

        from ui_sidebar import render_account

        with st.sidebar:
            st.divider()
            render_account(
                user(),
                context(),
                ROLE_LABELS,
                logout
            )

        from guide_v94 import (
            reader_navigation,
            afficher_guide_v94
        )

        if reader_navigation():

            afficher_guide_v94()

        elif st.session_state.get(
            "af94_reader_page"
        ) == "messages":

            from messaging_v96 import afficher_messaging_v96

            afficher_messaging_v96()

        elif st.session_state.get(
            "af94_reader_page"
        ) == "groups":

            from collaboration_v97 import afficher_collaboration_v97

            afficher_collaboration_v97()

        elif st.session_state.get(
            "af94_reader_page"
        ) == "company":

            from management_v99 import afficher_company_v99

            afficher_company_v99()

        else:

            reader_workspace()

        st.stop()


# ==========================================
# ESPACE LECTEUR
# ==========================================

def reader_workspace():

    from archive_v8 import (
        lister_archives,
        charger_archive,
        unpack_frame,
        CloudError
    )

    st.title(context().get("name", "Entreprise"))

    st.caption(
        "Espace de consultation • Lecture seule"
    )

    try:

        archives = lister_archives()

    except CloudError as error:

        st.error(str(error))
        return

    st.metric(
        "Archives récentes",
        len(archives)
    )

    if not archives:

        st.info("Aucune archive disponible.")
        return

    index = {
        a["id"]: a for a in archives
    }

    selected = st.selectbox(

        "Sélectionner une archive",

        list(index),

        format_func=lambda k: (
            index[k]["label"]
            + " [" + k[:6] + "]"
        )
    )

    try:

        archive = charger_archive(selected)
        payload = archive["payload"]

        if archive["kind"] == "finance":

            st.subheader("Contrôle financier")

            st.dataframe(
                unpack_frame(payload["rapport"]),
                hide_index=True,
                use_container_width=True
            )

            with st.expander("Interventions"):

                st.dataframe(
                    unpack_frame(
                        payload["interventions"]
                    )
                )

            with st.expander("Factures"):

                st.dataframe(
                    unpack_frame(
                        payload["factures"]
                    )
                )

        elif archive["kind"] == "operations":

            st.subheader("Dossiers opérationnels")

            dossiers = pd.DataFrame(
                payload["dossiers"]
            )

            colonnes = [
                "Client", "Référence", "Anomalie",
                "statut", "priorite", "responsable",
                "echeance", "notes"
            ]

            st.dataframe(
                dossiers.reindex(columns=colonnes),
                hide_index=True,
                use_container_width=True
            )

    except (CloudError, ValueError, KeyError) as error:

        st.error(str(error))


# ==========================================
# INTERFACE ENTERPRISE WORKSPACE
# ==========================================

def afficher_enterprise_v9():

    if context().get("id"):

        from management_v99 import afficher_company_v99

        afficher_company_v99()

        return

    from archive_v8 import CloudError

    st.markdown("""
    <div class="hero">
        <p>ADMINFLOW / ENTERPRISE WORKSPACE</p>
        <h1>Votre entreprise. Votre espace.</h1>
        <p>
            Gérez vos collaborateurs et centralisez
            vos opérations administratives.
        </p>
    </div>
    """, unsafe_allow_html=True)

    current = context()

    a, b = st.columns(2)

    with a:

        with st.container(border=True):

            st.caption("ESPACE ACTIF")

            st.subheader(
                current.get(
                    "name", "Espace personnel"
                )
            )

    with b:

        with st.container(border=True):

            st.caption("NIVEAU D'ACCÈS")

            st.subheader(
                ROLE_LABELS[current["role"]]
            )

    st.divider()

    # PROFIL UTILISATEUR

    with st.expander("Mon profil"):

        st.write(user().get("email", ""))

        from onboarding_v92 import edit_profile

        edit_profile()

        st.caption(
            "Identifiant technique de votre compte."
        )

        st.code(
            user()["id"],
            language=None
        )

    if current["id"] is None:

        from invitations_v93 import join_form

        join_form()

    # CREATION D'UNE ENTREPRISE

    if current["id"] is None:

        with st.container(border=True):

            st.subheader(
                "Créer un espace entreprise"
            )

            st.write(
                "Chaque entreprise possède son propre "
                "espace de sauvegarde et ses collaborateurs."
            )

            with st.form("af9_create_org"):

                name = st.text_input(
                    "Nom de l'entreprise",
                    max_chars=120,
                    placeholder="Ex. Nova Énergie"
                )

                create = st.form_submit_button(
                    "Créer mon entreprise",
                    type="primary",
                    use_container_width=True
                )

            if create:

                try:

                    org = create_organization(name)

                    st.session_state["af9_flash"] = (
                        "Entreprise créée : "
                        + org["name"]
                        + ". Sélectionnez-la dans le menu."
                    )

                    st.rerun()

                except CloudError as error:

                    st.error(str(error))

    if "af9_flash" in st.session_state:

        st.success(
            st.session_state.pop("af9_flash")
        )

    if current["id"] is None:

        st.info(
            "Vos sauvegardes personnelles V0.8 "
            "restent accessibles dans cet espace."
        )

        return

    # ESPACE ENTREPRISE

    if st.button(

        "Ouvrir les conversations de mon entreprise",

        icon=":material/groups:",

        use_container_width=True

    ):

        st.session_state["af97_org"] = current["id"]

        st.session_state["af_ui_page"] = (
            "Collaboration entreprise"
        )

        st.rerun()

    st.caption(
        "Les nouvelles sauvegardes sont partagées "
        "uniquement avec les membres autorisés "
        "de l'entreprise active."
    )

    if not is_owner():

        st.info(
            "Vous disposez du rôle Gestionnaire. "
            "La gestion des collaborateurs est "
            "réservée à l'administrateur."
        )

        return

    # GESTION DE L'EQUIPE

    try:

        members = list_members(
            current["id"]
        )

    except CloudError as error:

        st.error(str(error))
        return

    st.subheader("Gestion de l'équipe")

    a, b, c = st.columns(3)

    a.metric(
        "Collaborateurs",
        len(members) + 1
    )

    b.metric(
        "Gestionnaires",
        sum(
            m["role"] == "manager"
            for m in members
        )
    )

    c.metric(
        "Lecteurs",
        sum(
            m["role"] == "viewer"
            for m in members
        )
    )

    rows = [{

        "Utilisateur": user()["id"],

        "Rôle": "Administrateur"

    }] + [{

        "Utilisateur": m["user_id"],

        "Rôle": ROLE_LABELS[m["role"]]

    } for m in members]

    st.dataframe(
        pd.DataFrame(rows),
        hide_index=True,
        use_container_width=True
    )

    from invitations_v93 import invitation_panel

    invitation_panel()

    # MODIFIER LES PERMISSIONS

    if members:

        with st.container(border=True):

            st.subheader("Modifier les permissions")

            index = {
                m["user_id"]: m
                for m in members
            }

            selected = st.selectbox(
                "Collaborateur",
                list(index)
            )

            roles = ["manager", "viewer"]

            role = st.selectbox(

                "Nouveau rôle",

                roles,

                index=roles.index(
                    index[selected]["role"]
                ),

                format_func=lambda r: ROLE_LABELS[r],

                key="af9_edit_role_" + selected
            )

            if st.button(
                "Enregistrer les permissions"
            ):

                try:

                    change_member_role(
                        selected, role
                    )

                    st.session_state["af9_flash"] = (
                        "Permissions mises à jour."
                    )

                    st.rerun()

                except CloudError as error:

                    st.error(str(error))

            with st.expander(
                "Retirer ce collaborateur"
            ):

                confirm = st.checkbox(
                    "Je confirme le retrait de ses accès.",
                    key="af9_remove_" + selected
                )

                if st.button(
                    "Retirer le collaborateur",
                    disabled=not confirm
                ):

                    try:

                        remove_member(selected)

                        st.session_state["af9_flash"] = (
                            "Accès du collaborateur retiré."
                        )

                        st.rerun()

                    except CloudError as error:

                        st.error(str(error))

    st.divider()

    st.caption(
        "AdminFlow V0.9 • Enterprise Workspace • "
        "Les permissions des archives sont contrôlées "
        "par la base de données."
    )

