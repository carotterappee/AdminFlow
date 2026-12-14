
import re
import hashlib
import secrets

from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from archive_v8 import api, CloudError


TABLE = "/rest/v1/af93_invitations"

FIELDS = (
    "id,email,role,created_at,"
    "expires_at,used_at,revoked_at"
)

ROLES = {
    "manager": "Gestionnaire",
    "viewer": "Lecteur"
}


# ==========================================
# GENERATION DU CODE
# ==========================================

def generate_code():

    raw = secrets.token_hex(16).upper()

    display = "-".join(
        raw[i:i+8]
        for i in range(0, 32, 8)
    )

    digest = hashlib.sha256(
        raw.encode("utf-8")
    ).hexdigest()

    return display, digest


def normalize_code(value):

    raw = re.sub(
        r"[\s-]", "", value
    ).upper()

    if not re.fullmatch(
        r"[0-9A-F]{32}", raw
    ):

        raise ValueError(
            "Le format du code est incorrect."
        )

    return raw


# ==========================================
# CREATION D'UNE INVITATION
# ==========================================

def create_invitation(email, role):

    from enterprise_v9 import context, is_owner
    from onboarding_v92 import valid_email

    if not is_owner():

        raise CloudError(
            "Accès administrateur requis."
        )

    email = email.strip().lower()

    if not valid_email(email):

        raise ValueError(
            "Adresse e-mail invalide."
        )

    if role not in ROLES:

        raise ValueError(
            "Permission invalide."
        )

    display, digest = generate_code()

    result = api(
        "POST",
        "/rest/v1/rpc/af93_issue_invitation",
        body={
            "p_org": context()["id"],
            "p_email": email,
            "p_role": role,
            "p_hash": digest
        }
    )

    if not result:

        raise CloudError(
            "Création non confirmée."
        )

    return display


def list_invitations():

    from enterprise_v9 import context

    return api(
        "GET",
        TABLE,
        params={
            "organization_id":
                "eq." + context()["id"],
            "select": FIELDS,
            "order": "created_at.desc",
            "limit": 100
        }
    ) or []


def revoke_invitation(invitation_id):

    from enterprise_v9 import context, is_owner

    if not is_owner():

        raise CloudError(
            "Accès administrateur requis."
        )

    result = api(
        "PATCH",
        TABLE,
        params={
            "id": "eq." + invitation_id,
            "organization_id":
                "eq." + context()["id"],
            "select": FIELDS
        },
        body={
            "revoked_at": datetime.now(
                timezone.utc
            ).isoformat()
        },
        prefer="return=representation"
    )

    if not result:

        raise CloudError(
            "Annulation non confirmée."
        )


# ==========================================
# REJOINDRE UNE ENTREPRISE
# ==========================================

def join_company(code):

    result = api(
        "POST",
        "/rest/v1/rpc/af93_redeem_invitation",
        body={
            "p_code": normalize_code(code)
        }
    )

    if not result:

        raise CloudError(
            "Invitation non confirmée."
        )

    return result


def join_form():

    from enterprise_v9 import (
        user,
        list_organizations,
        switch_workspace
    )

    with st.container(border=True):

        st.subheader(
            "Rejoindre une entreprise"
        )

        st.caption(
            "Saisissez le code transmis par "
            "votre responsable."
        )

        st.write(
            "Compte connecté : "
            + user().get("email", "")
        )

        st.caption(
            "L'adresse e-mail doit correspondre "
            "à celle de l'invitation."
        )

        with st.form(
            "af93_join",
            clear_on_submit=True
        ):

            code = st.text_input(
                "Code d'invitation",
                placeholder="XXXX-XXXX-XXXX-XXXX",
                type="password",
                max_chars=64
            )

            submit = st.form_submit_button(
                "Rejoindre mon équipe",
                type="primary",
                use_container_width=True
            )

        if submit:

            try:

                org_id = join_company(code)

            except (ValueError, CloudError):

                st.error(
                    "Invitation invalide, expirée, "
                    "déjà utilisée ou associée à "
                    "une autre adresse e-mail."
                )

                return

            try:

                organizations = list_organizations()

            except CloudError:

                st.success(
                    "Invitation acceptée. "
                    "Reconnectez-vous pour "
                    "accéder à l'entreprise."
                )

                return

            for org in organizations:

                if org["id"] == org_id:

                    switch_workspace(org)

            st.success(
                "Invitation acceptée. "
                "Reconnectez-vous pour "
                "accéder à l'entreprise."
            )


# ==========================================
# ETATS DES INVITATIONS
# ==========================================

def invitation_status(invite):

    if invite.get("used_at"):

        return "Acceptée"

    if invite.get("revoked_at"):

        return "Annulée"

    expiry = datetime.fromisoformat(
        invite["expires_at"].replace(
            "Z", "+00:00"
        )
    )

    if expiry <= datetime.now(timezone.utc):

        return "Expirée"

    return "En attente"


# ==========================================
# INTERFACE ADMINISTRATEUR
# ==========================================

def invitation_panel():

    from enterprise_v9 import (
        context,
        is_owner
    )

    if not is_owner():
        return

    with st.container(border=True):

        st.subheader(
            "Inviter un collaborateur"
        )

        st.caption(
            "Les invitations sont individuelles, "
            "valables 48 heures et à usage unique."
        )

        with st.form(
            "af93_create",
            clear_on_submit=True
        ):

            email = st.text_input(
                "Adresse e-mail du collaborateur",
                placeholder="collegue@entreprise.fr"
            )

            role = st.selectbox(
                "Rôle du collaborateur",
                ["manager", "viewer"],
                format_func=lambda r: ROLES[r]
            )

            submit = st.form_submit_button(
                "Générer une invitation",
                type="primary",
                use_container_width=True
            )

        if submit:

            try:

                code = create_invitation(
                    email, role
                )

                st.session_state["af93_new_code"] = {
                    "org_id": context()["id"],
                    "email": email.strip().lower(),
                    "role": role,
                    "code": code
                }

                st.rerun()

            except ValueError as error:

                st.error(str(error))

            except CloudError:

                st.error(
                    "Création impossible. Vérifiez "
                    "qu'une invitation n'est pas "
                    "déjà en attente pour cette adresse "
                    "et que la personne n'est pas membre."
                )


    # Affichage unique du code.

    invite = st.session_state.pop(
        "af93_new_code", None
    )

    if (
        invite
        and invite["org_id"] == context()["id"]
    ):

        with st.container(border=True):

            st.success(
                "Invitation créée."
            )

            st.write(
                "Destinataire : " + invite["email"]
            )

            st.write(
                "Permission : "
                + ROLES[invite["role"]]
            )

            st.code(
                invite["code"],
                language=None
            )

            st.warning(
                "Copiez le code maintenant : "
                "il ne sera plus affiché après "
                "avoir quitté cette page."
            )

            st.caption(
                "Transmettez-le uniquement au "
                "collaborateur concerné."
            )


    # HISTORIQUE DES INVITATIONS

    st.subheader(
        "Suivi des invitations"
    )

    try:

        invites = list_invitations()

    except CloudError as error:

        st.error(str(error))
        return

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "En attente",
        sum(
            invitation_status(i) == "En attente"
            for i in invites
        )
    )

    c2.metric(
        "Acceptées",
        sum(
            invitation_status(i) == "Acceptée"
            for i in invites
        )
    )

    c3.metric(
        "Expirées ou annulées",
        sum(
            invitation_status(i) in (
                "Expirée", "Annulée"
            )
            for i in invites
        )
    )

    if not invites:

        st.info("Aucune invitation créée.")
        return

    rows = [{

        "Adresse e-mail": i["email"],

        "Permission": ROLES[i["role"]],

        "Statut": invitation_status(i),

        "Expiration (UTC)":
            i["expires_at"][:16].replace("T", " ")

    } for i in invites]

    st.dataframe(
        pd.DataFrame(rows),
        hide_index=True,
        use_container_width=True
    )


    # ANNULATION

    pending = {

        i["id"]: i

        for i in invites

        if invitation_status(i) == "En attente"

    }

    if pending:

        with st.expander(
            "Annuler une invitation"
        ):

            selected = st.selectbox(
                "Invitation",
                list(pending),
                format_func=lambda k: (
                    pending[k]["email"]
                    + " — "
                    + ROLES[pending[k]["role"]]
                ),
                key="af93_revoke_select"
            )

            confirm = st.checkbox(
                "Je confirme l'annulation.",
                key="af93_revoke_confirm_" + selected
            )

            if st.button(
                "Annuler cette invitation",
                disabled=not confirm,
                key="af93_revoke_" + selected
            ):

                try:

                    revoke_invitation(selected)
                    st.rerun()

                except CloudError as error:

                    st.error(str(error))

    st.caption(
        "Les 100 invitations les plus récentes "
        "sont affichées."
    )

