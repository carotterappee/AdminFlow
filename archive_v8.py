import os
import re
import time
import json

from copy import deepcopy

import requests
import pandas as pd
import streamlit as st


# ==========================================
# ADMINFLOW V0.8 - CLOUD DATABASE
# ==========================================

AUTH = "af8_auth"
TABLE = "/rest/v1/adminflow_archives"


class CloudError(Exception):
    pass


def configuration():

    url = os.environ.get("SUPABASE_URL", "")
    key = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "")

    if not url or not key:

        try:
            config = st.secrets["adminflow"]
            url = config["SUPABASE_URL"]
            key = config["SUPABASE_PUBLISHABLE_KEY"]

        except Exception:
            return None

    url = str(url).strip().rstrip("/")
    key = str(key).strip()

    if not re.fullmatch(
        r"https://[a-z0-9]+\.supabase\.co", url
    ):
        return None

    if not key.startswith("sb_publishable_"):
        return None

    return url, key


# ==========================================
# SUPABASE REST API
# ==========================================

def api(
    method,
    path,
    body=None,
    params=None,
    authenticated=True,
    prefer=None
):

    config = configuration()

    if not config:
        raise CloudError("Supabase non configuré.")

    url, key = config

    headers = {
        "apikey": key,
        "Content-Type": "application/json",
        "Accept": "application/json"
    }

    if authenticated:

        session = st.session_state.get(AUTH)

        if not session or session["expires"] <= time.time():
            raise CloudError(
                "Session expirée. Reconnectez-vous."
            )

        headers["Authorization"] = (
            "Bearer " + session["token"]
        )

    if prefer:
        headers["Prefer"] = prefer

    try:

        response = requests.request(
            method,
            url + path,
            headers=headers,
            json=body,
            params=params,
            timeout=(8, 25),
            allow_redirects=False
        )

    except requests.RequestException:

        raise CloudError(
            "Connexion à Supabase impossible."
        )

    erreurs = {
        400: "Identifiants ou données invalides.",
        401: "Identifiants invalides ou session expirée.",
        403: "Accès refusé par Supabase.",
        404: "Ressource introuvable. Vérifiez la Data API.",
        429: "Trop de requêtes. Réessayez plus tard."
    }

    if not 200 <= response.status_code < 300:

        raise CloudError(
            erreurs.get(
                response.status_code,
                f"Erreur Supabase : HTTP {response.status_code}"
            )
        )

    if not response.content:
        return None

    try:
        return response.json()

    except ValueError:
        raise CloudError("Réponse Supabase illisible.")


# ==========================================
# AUTHENTIFICATION
# ==========================================

def connexion(email, password):

    data = api(
        "POST",
        "/auth/v1/token",
        body={
            "email": email.strip(),
            "password": password
        },
        params={"grant_type": "password"},
        authenticated=False
    )

    if not data or not data.get("access_token"):
        raise CloudError("Connexion non confirmée.")

    user = data.get("user", {})

    if not user.get("id"):
        raise CloudError("Utilisateur non identifié.")

    # Nettoyer les données temporaires avant
    # de démarrer une nouvelle session utilisateur.

    pending_oauth = st.session_state.get(
        "af101_callback"
    )

    st.session_state.clear()

    if pending_oauth:
        st.session_state["af101_callback"] = pending_oauth

    st.session_state[AUTH] = {
        "token": data["access_token"],
        "id": user["id"],
        "email": user.get("email", email),
        "profile": user.get("user_metadata") or {},
        "expires": time.time() + min(
            int(data.get("expires_in", 3600)),
            3600
        ) - 10
    }


def deconnexion():

    try:

        if st.session_state.get(AUTH):

            api(
                "POST",
                "/auth/v1/logout",
                params={"scope": "local"}
            )

    except CloudError:
        pass

    st.session_state.clear()


def verifier_session():

    session = st.session_state.get(AUTH)

    if session and session["expires"] <= time.time():

        st.session_state.clear()

        st.warning(
            "Session expirée. Reconnectez-vous au Cloud."
        )


# ==========================================
# SERIALISATION
# ==========================================

def pack_frame(df):

    return json.loads(
        df.to_json(
            orient="split",
            date_format="iso"
        )
    )


def unpack_frame(data):

    return pd.DataFrame(
        data=data["data"],
        columns=data["columns"]
    )


def sauvegarde_finance(interventions, factures, rapport):

    st.session_state["af8_control"] = {
        "version": 1,
        "interventions": pack_frame(interventions),
        "factures": pack_frame(factures),
        "rapport": pack_frame(rapport)
    }


# ==========================================
# GESTION DES ARCHIVES
# ==========================================

def sauvegarder(label, kind, payload):
    from enterprise_v9 import archive_api

    label = label.strip()

    if not label or len(label) > 120:
        raise CloudError("Nom de sauvegarde invalide.")

    contenu = json.dumps(
        payload,
        ensure_ascii=False,
        allow_nan=False
    ).encode("utf-8")

    if len(contenu) > 1800000:
        raise CloudError("Sauvegarde trop volumineuse.")

    resultat = archive_api(
        "POST",
        TABLE,
        body={
            "label": label,
            "kind": kind,
            "payload": payload
        },
        prefer="return=representation",
        params={
            "select": "id,label,kind,created_at"
        }
    )

    if not isinstance(resultat, list) or not resultat:
        raise CloudError("Sauvegarde non confirmée.")

    return resultat[0]


def lister_archives():
    from enterprise_v9 import archive_api

    return archive_api(
        "GET",
        TABLE,
        params={
            "select": "id,label,kind,created_at",
            "order": "created_at.desc",
            "limit": 50
        }
    ) or []


def charger_archive(archive_id):
    from enterprise_v9 import archive_api

    resultat = archive_api(
        "GET",
        TABLE,
        params={
            "id": "eq." + archive_id,
            "select": "id,label,kind,payload"
        }
    )

    if not resultat:
        raise CloudError("Archive introuvable.")

    return resultat[0]


def supprimer_archive(archive_id):
    from enterprise_v9 import archive_api

    resultat = archive_api(
        "DELETE",
        TABLE,
        params={
            "id": "eq." + archive_id,
            "select": "id"
        },
        prefer="return=representation"
    )

    if not resultat:
        raise CloudError("Suppression non confirmée.")


def restaurer(archive):

    payload = archive["payload"]

    if payload.get("version") != 1:
        raise CloudError("Format non compatible.")

    if archive["kind"] == "finance":

        try:

            from controle_v4 import analyser

            I = unpack_frame(payload["interventions"])
            F = unpack_frame(payload["factures"])

            analyser(I, F)

        except Exception:
            raise CloudError(
                "Archive financière incompatible."
            )

        st.session_state["af8_restored_control"] = (
            deepcopy(payload)
        )

    elif archive["kind"] == "operations":

        from operations_v5 import (
            COLONNES, STATUTS, PRIORITES
        )

        dossiers = payload.get("dossiers")

        if not isinstance(dossiers, list):
            raise CloudError("Archive invalide.")

        required = set(COLONNES) | {
            "id", "statut", "priorite",
            "responsable", "echeance", "notes",
            "creation", "modification", "historique"
        }

        for dossier in dossiers:

            if (
                not isinstance(dossier, dict)
                or not required.issubset(dossier)
                or dossier["statut"] not in STATUTS
                or dossier["priorite"] not in PRIORITES
                or not isinstance(dossier["historique"], list)
            ):
                raise CloudError("Dossier incompatible.")

        espace = "archive:" + archive["id"]

        st.session_state.get(
            "adminflow_v5_espaces", {}
        ).pop(espace, None)

        st.session_state["af8_restored_operations"] = {
            "id": archive["id"],
            "dossiers": deepcopy(dossiers)
        }

    else:
        raise CloudError("Type d'archive inconnu.")


# ==========================================
# INTERFACE CLOUD
# ==========================================

def afficher_archive_v8():

    st.markdown("""
    <div class="hero">
        <p>ADMINFLOW / CLOUD DATABASE</p>
        <h1>Votre activité, sauvegardée.</h1>
        <p>Conservez vos contrôles financiers et
        retrouvez vos dossiers à tout moment.</p>
    </div>
    """, unsafe_allow_html=True)

    st.caption(
        "Cloud Database • V0.8 • Espace personnel"
    )

    if not configuration():

        st.warning("Supabase n'est pas encore configuré.")

        st.info(
            "Renseignez SUPABASE_URL et "
            "SUPABASE_PUBLISHABLE_KEY "
            "dans les Secrets Streamlit."
        )

        st.link_button(
            "Ouvrir Supabase",
            "https://supabase.com/dashboard"
        )

        return

    # PAGE DE CONNEXION

    if not st.session_state.get(AUTH):

        gauche, centre, droite = st.columns([1, 2, 1])

        with centre:

            with st.container(border=True):

                st.subheader("Bienvenue sur AdminFlow")

                st.caption(
                    "Connectez-vous à votre espace personnel."
                )

                with st.form(
                    "af8_login",
                    clear_on_submit=True
                ):

                    email = st.text_input(
                        "Adresse e-mail"
                    )

                    password = st.text_input(
                        "Mot de passe",
                        type="password"
                    )

                    submit = st.form_submit_button(
                        "Se connecter",
                        type="primary",
                        use_container_width=True
                    )

                if submit:

                    if not email or not password:

                        st.warning(
                            "Renseignez vos identifiants."
                        )

                    else:

                        try:
                            connexion(email, password)
                            st.rerun()

                        except CloudError as error:
                            st.error(str(error))

        return

    # UTILISATEUR CONNECTE

    from enterprise_v9 import (
        context,
        can_delete_archives
    )

    session = st.session_state[AUTH]

    st.caption(
        "Espace actif : "
        + context().get(
            "name", "Espace personnel"
        )
    )

    a, b = st.columns([4, 1])

    a.success("Connecté : " + session["email"])

    if b.button("Déconnexion"):

        deconnexion()
        st.rerun()

    st.caption(
        "Sauvegardez vos modifications avant de quitter."
    )

    try:
        archives = lister_archives()

    except CloudError as error:
        st.error(str(error))
        return

    # INDICATEURS

    a, b, c = st.columns(3)

    a.metric("Archives récentes", len(archives))

    b.metric(
        "Contrôles financiers",
        sum(x["kind"] == "finance" for x in archives)
    )

    c.metric(
        "Suivis opérationnels",
        sum(x["kind"] == "operations" for x in archives)
    )

    st.divider()

    # SAUVEGARDE

    with st.container(border=True):

        st.subheader("Nouvelle sauvegarde")

        disponibles = {}

        if "af8_control" in st.session_state:

            disponibles["Dernier contrôle financier"] = (
                "finance",
                st.session_state["af8_control"]
            )

        if "af8_operations" in st.session_state:

            disponibles["Dossiers opérationnels"] = (
                "operations",
                {
                    "version": 1,
                    "dossiers": st.session_state["af8_operations"]
                }
            )

        if not disponibles:

            st.info(
                "Ouvrez Contrôle avancé et transmettez "
                "les anomalies au Centre opérationnel."
            )

        else:

            source = st.selectbox(
                "Données à sauvegarder",
                list(disponibles)
            )

            label = st.text_input(
                "Nom de la sauvegarde",
                max_chars=120,
                placeholder="Ex. Contrôle décembre 2026"
            )

            if st.button(
                "Sauvegarder dans le Cloud",
                type="primary",
                disabled=not label.strip(),
                use_container_width=True
            ):

                kind, payload = disponibles[source]

                try:

                    result = sauvegarder(label, kind, payload)

                    st.session_state["af8_flash"] = (
                        "Sauvegarde confirmée : "
                        + result["label"]
                    )

                    st.rerun()

                except (CloudError, ValueError, TypeError) as error:
                    st.error(str(error))

    if "af8_flash" in st.session_state:

        st.success(
            st.session_state.pop("af8_flash")
        )

    # HISTORIQUE

    st.subheader("Historique des sauvegardes")

    if not archives:

        st.info("Aucune sauvegarde disponible.")
        return

    tableau = pd.DataFrame([{
        "Nom": a["label"],
        "Type": (
            "Contrôle financier"
            if a["kind"] == "finance"
            else "Suivi opérationnel"
        ),
        "Créée le (UTC)": (
            a["created_at"][:16].replace("T", " ")
        )
    } for a in archives])

    st.dataframe(
        tableau,
        hide_index=True,
        use_container_width=True
    )

    st.caption("50 sauvegardes les plus récentes.")

    index = {a["id"]: a for a in archives}

    selection = st.selectbox(
        "Sélectionner une sauvegarde",
        list(index),
        format_func=lambda k: (
            index[k]["label"]
            + " — "
            + index[k]["created_at"][:16]
            + " [" + k[:6] + "]"
        )
    )

    with st.container(border=True):

        st.subheader("Restaurer votre travail")

        st.caption(
            "Sauvegardez d'abord vos modifications en cours."
        )

        if st.button(
            "Restaurer cette sauvegarde",
            type="primary",
            use_container_width=True
        ):

            try:

                archive = charger_archive(selection)
                restaurer(archive)

                destination = (
                    "Contrôle avancé"
                    if archive["kind"] == "finance"
                    else "Centre opérationnel"
                )

                st.success(
                    "Archive restaurée. Ouvrez "
                    + destination
                    + " puis sélectionnez Archive restaurée."
                )

            except CloudError as error:
                st.error(str(error))

    # SUPPRESSION

    with st.expander("Supprimer une sauvegarde"):

        confirmation = st.checkbox(
            "Je confirme la suppression définitive.",
            key="af8_delete_" + selection
        )

        if st.button(
            "Supprimer",
            disabled=(not confirmation or not can_delete_archives())
        ):

            try:

                supprimer_archive(selection)
                st.rerun()

            except CloudError as error:
                st.error(str(error))

    st.divider()

    st.caption(
        "AdminFlow V0.8 • Archives personnelles • "
        "Aucun mot de passe ni jeton de messagerie archivé."
    )

