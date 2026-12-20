
import base64
import hashlib
import hmac
import re
import secrets
import time

from datetime import datetime, timezone
from urllib.parse import urlencode, urlsplit

import requests
import pandas as pd
import streamlit as st

from archive_v8 import AUTH, api, CloudError

from mail_v6 import (
    GMAIL,
    QUEUE,
    MAX_FILE,
    ApiError,
    requete,
    scanner_gmail,
    telecharger_gmail,
    signature_valide,
    deconnexion as clear_old_mail
)


# ==========================================
# ADMINFLOW V0.10.1 - GMAIL SECURE CONNECT
# ==========================================

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"

AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"

TOKEN_URL = "https://oauth2.googleapis.com/token"

TABLE = "/rest/v1/af101_oauth_pending"

CALLBACK = "af101_callback"
CONNECTION = "af101_connection"
LINK = "af101_link"
CATALOGUE = "af101_catalogue"

MAX_DOCUMENTS = 5


# ==========================================
# CONFIGURATION GOOGLE
# ==========================================

def config():

    try:

        section = st.secrets["gmail"]

        client_id = str(section["CLIENT_ID"]).strip()

        secret = str(section["CLIENT_SECRET"]).strip()

        redirect = str(section["REDIRECT_URI"]).strip()

    except Exception:

        raise CloudError(
            "Configurez les identifiants Gmail "
            "dans les Secrets Streamlit."
        )

    parsed = urlsplit(redirect)

    if (
        not client_id.endswith(
            ".apps.googleusercontent.com"
        )
        or not secret
        or parsed.scheme != "https"
        or not parsed.hostname
        or not parsed.hostname.endswith(".streamlit.app")
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in ("", "/")
    ):

        raise CloudError(
            "Configuration OAuth invalide."
        )

    return client_id, secret, redirect


# ==========================================
# PROTECTION OAUTH ET PKCE
# ==========================================

def b64url(data):

    return base64.urlsafe_b64encode(
        data
    ).decode("ascii").rstrip("=")


def state_hash(state):

    return hashlib.sha256(
        state.encode("ascii")
    ).hexdigest()


def pkce_verifier(state, secret):

    return b64url(
        hmac.new(
            secret.encode("utf-8"),
            ("adminflow-gmail-pkce:" + state).encode(),
            hashlib.sha256
        ).digest()
    )


def pkce_challenge(verifier):

    return b64url(
        hashlib.sha256(
            verifier.encode("ascii")
        ).digest()
    )


# ==========================================
# PREPARER LA CONNEXION
# ==========================================

def scope_allowed():

    from enterprise_v9 import user, context

    if not user():
        return False

    workspace = context()

    return (
        (
            workspace.get("id") is None
            and workspace.get("role") == "personal"
        )
        or (
            workspace.get("id") is not None
            and workspace.get("role") == "owner"
        )
    )


def personal_scope():

    from enterprise_v9 import context

    return (
        context().get("role") == "personal"
        and context().get("id") is None
    )


def create_authorization():

    from enterprise_v9 import (
        user,
        context,
        list_organizations
    )

    account = user()

    org_id = context().get("id")

    if not scope_allowed():

        raise CloudError(
            "Connexion non autorisée dans cet espace."
        )

    if org_id is not None:

        allowed = any(
            item["id"] == org_id
            and item["role"] == "owner"
            for item in list_organizations()
        )

        if not allowed:

            raise CloudError(
                "Connexion réservée à l'administrateur."
            )

    client_id, secret, redirect = config()

    state = secrets.token_urlsafe(32)

    verifier = pkce_verifier(state, secret)

    challenge = pkce_challenge(verifier)

    # Une seule demande active par utilisateur.

    api(
        "DELETE",
        TABLE,
        params={
            "user_id": "eq." + account["id"]
        }
    )

    api(
        "POST",
        TABLE,
        body={
            "organization_id": org_id,
            "state_hash": state_hash(state)
        },
        prefer="return=minimal"
    )

    url = AUTHORIZE + "?" + urlencode({

        "client_id": client_id,

        "redirect_uri": redirect,

        "response_type": "code",

        "scope": SCOPE,

        "access_type": "online",

        "include_granted_scopes": "false",

        "prompt": "select_account consent",

        "state": state,

        "code_challenge": challenge,

        "code_challenge_method": "S256"

    })

    st.session_state[LINK] = {

        "url": url,

        "org": org_id,

        "expires": time.time() + 600

    }


# ==========================================
# CAPTURER LE RETOUR GOOGLE
# ==========================================

def capture_callback():

    params = st.query_params

    if "state" not in params:

        return

    if "code" not in params and "error" not in params:

        return

    state_values = params.get_all("state")

    code_values = params.get_all("code")

    cancelled = "error" in params

    # Retirer rapidement le code OAuth de l'URL.

    params.clear()

    if cancelled:

        st.session_state.pop(CALLBACK, None)

        st.warning(
            "Connexion Google annulée ou refusée."
        )

        return

    if len(state_values) != 1 or len(code_values) != 1:

        st.error("Retour OAuth invalide.")
        return

    state = state_values[0]

    code = code_values[0]

    if (
        not re.fullmatch(
            r"[A-Za-z0-9_-]{43}", state
        )
        or not 1 <= len(code) <= 4096
        or any(ord(char) < 33 for char in code)
    ):

        st.error("Retour OAuth invalide.")
        return

    st.session_state[CALLBACK] = {

        "state": state,

        "code": code,

        "expires": time.time() + 600

    }


# ==========================================
# ECHANGE DU CODE CONTRE LE JETON
# ==========================================

def exchange_code(code, state):

    client_id, secret, redirect = config()

    try:

        response = requests.post(

            TOKEN_URL,

            data={

                "client_id": client_id,

                "client_secret": secret,

                "code": code,

                "code_verifier": pkce_verifier(
                    state, secret
                ),

                "grant_type": "authorization_code",

                "redirect_uri": redirect

            },

            timeout=(8, 25),

            allow_redirects=False

        )

    except requests.RequestException:

        raise CloudError(
            "Connexion au serveur Google impossible."
        )

    if response.status_code != 200:

        try:
            error = response.json().get("error", "")
        except (ValueError, AttributeError):
            error = ""

        if error not in {
            "invalid_client",
            "invalid_grant",
            "redirect_uri_mismatch",
            "invalid_request",
            "unauthorized_client",
            "invalid_scope"
        }:
            error = "unknown_error"

        raise CloudError(
            f"Erreur OAuth Google : {error} "
            f"(HTTP {response.status_code})"
        )

    try:

        data = response.json()

        token = data["access_token"]

        duration = min(
            int(data["expires_in"]), 3600
        )

        granted = set(
            str(data.get("scope", "")).split()
        )

        if (

            not isinstance(token, str)

            or not token

            or duration <= 20

            or str(data.get("token_type", "")).lower()
                != "bearer"

            or granted != {SCOPE}

        ):

            raise ValueError()

    except (ValueError, KeyError, TypeError):

        raise CloudError(
            "Autorisation Gmail non conforme."
        )

    return token, time.time() + duration - 20


# ==========================================
# VALIDER LA CONNEXION
# ==========================================

def finish_callback():

    from enterprise_v9 import (
        user,
        list_organizations,
        CONTEXT
    )

    pending = st.session_state.get(CALLBACK)

    if not pending:

        return

    if pending["expires"] <= time.time():

        st.session_state.pop(CALLBACK, None)

        st.warning(
            "Demande expirée. Relancez la connexion Gmail."
        )

        return

    account = user()

    if not account:

        st.info(
            "Reconnectez-vous à AdminFlow avec le "
            "compte administrateur qui a lancé "
            "la connexion Gmail."
        )

        return

    st.session_state.pop(CALLBACK, None)

    try:

        # Consommation atomique de la demande.
        # Les règles RLS vérifient le propriétaire.

        rows = api(

            "DELETE",

            TABLE,

            params={

                "user_id": "eq." + account["id"],

                "state_hash": (
                    "eq." + state_hash(pending["state"])
                ),

                "expires_at": (
                    "gt." + datetime.now(
                        timezone.utc
                    ).isoformat()
                ),

                "select": "organization_id"

            },

            prefer="return=representation"

        ) or []

        if len(rows) != 1:

            raise CloudError(
                "Demande invalide, expirée ou "
                "associée à un autre compte AdminFlow."
            )

        org_id = rows[0]["organization_id"]

        if org_id is None:

            organization = {
                "id": None,
                "name": "Espace personnel",
                "role": "personal"
            }

        else:

            organization = next(

                (
                    org for org in list_organizations()
                    if org["id"] == org_id
                    and org["role"] == "owner"
                ),

                None

            )

            if not organization:

                raise CloudError(
                    "Accès à l'entreprise refusé."
                )

        token, expiry = exchange_code(

            pending["code"],

            pending["state"]

        )

        profile = requete(
            GMAIL + "/profile",
            token
        )

        email = profile.get("emailAddress")

        if not isinstance(email, str) or not email:

            raise CloudError(
                "Compte Gmail non identifié."
            )

        # Isoler la nouvelle session de l'ancien espace.

        auth = st.session_state[AUTH]

        st.session_state.clear()

        st.session_state[AUTH] = auth

        st.session_state[CONTEXT] = {

            "id": organization["id"],

            "name": organization["name"],

            "role": organization["role"]

        }

        st.session_state[CONNECTION] = {

            "uid": account["id"],

            "organization_id": org_id,

            "email": email,

            "token": token,

            "expires": expiry

        }

        # Revenir directement au connecteur,
        # sans rouvrir le guide durant cette session.

        if org_id is None:

            st.session_state[
                "af98_session_seen_personal"
            ] = True

            st.session_state["af_ui_page"] = (
                "Mes e-mails"
            )

        else:

            st.session_state[
                "af94_session_seen_owner"
            ] = True

            st.session_state["af_ui_page"] = (
                "Centre de messagerie"
            )

        st.session_state["af101_flash"] = (
            "Connexion Gmail réussie."
        )

    except (CloudError, ApiError) as error:

        st.error(str(error))

        st.caption(
            "Relancez la connexion depuis "
            "le Centre de messagerie."
        )


# ==========================================
# CONTROLE DE LA SESSION GMAIL
# ==========================================

def disconnect():

    for key in [
        CONNECTION,
        LINK,
        CATALOGUE,
        CALLBACK
    ]:

        st.session_state.pop(key, None)

    clear_old_mail()


def active_connection():

    from enterprise_v9 import user, context

    connection = st.session_state.get(CONNECTION)

    if not connection:

        return None

    if (

        connection["uid"] != user().get("id")

        or connection["organization_id"]
            != context().get("id")

        or not scope_allowed()

        or connection["expires"] <= time.time()

    ):

        disconnect()

        return None

    return connection


# ==========================================
# RECHERCHE ET IMPORTATION DES FACTURES
# ==========================================

def scan_documents(connection, invoices_only):

    rows, scanned = scanner_gmail(

        connection["token"],

        invoices_only=invoices_only

    )

    st.session_state[CATALOGUE] = {

        "rows": rows,

        "scanned": scanned,

        "revision": secrets.token_hex(8)

    }


def transfer_documents(connection, rows, selected):

    if not selected:

        raise ValueError(
            "Sélectionnez au moins un document."
        )

    queue = list(
        st.session_state.get(QUEUE, [])
    )

    if len(queue) + len(selected) > MAX_DOCUMENTS:

        raise ValueError(
            "Cinq documents maximum dans la file. "
            "Videz les anciens documents si nécessaire."
        )

    hashes = {

        hashlib.sha256(
            doc["contenu"]
        ).hexdigest()

        for doc in queue

    }

    added = 0

    errors = []

    for index in selected:

        document = rows[index]

        try:

            content = telecharger_gmail(

                connection["token"],

                document

            )

            if not 1 <= len(content) <= MAX_FILE:

                raise ApiError(
                    "Document trop volumineux."
                )

            if not signature_valide(
                document["nom"], content
            ):

                raise ApiError(
                    "Format de fichier non conforme."
                )

            digest = hashlib.sha256(
                content
            ).hexdigest()

            if digest in hashes:

                continue

            hashes.add(digest)

            queue.append({

                "nom": document["nom"],

                "contenu": content

            })

            added += 1

        except (ApiError, ValueError, TypeError):

            errors.append(document["nom"])

    st.session_state[QUEUE] = queue

    return added, errors


# ==========================================
# INTERFACE DU CENTRE DE MESSAGERIE
# ==========================================

def save_private_queue(queue):

    if not personal_scope():
        return

    import uuid
    import mimetypes

    from personal_v98 import (
        get_dossiers,
        folder,
        clean_filename,
        storage_upload
    )

    with st.container(border=True):

        st.subheader(
            "Enregistrer dans un dossier privé"
        )

        st.caption(
            "Ces documents ne sont pas transmis "
            "à votre entreprise."
        )

        try:

            dossiers = get_dossiers()

        except CloudError as error:

            st.error(str(error))
            return

        if not dossiers:

            st.info(
                "Créez d'abord un dossier dans "
                "Mes dossiers."
            )

            return

        index = {
            item["id"]: item["title"]
            for item in dossiers
        }

        selected = st.selectbox(

            "Choisir un dossier",

            options=list(index),

            index=None,

            format_func=lambda key: index[key],

            placeholder="Sélectionner un dossier",

            key="af102_destination"

        )

        if st.button(

            "Enregistrer les documents transférés",

            disabled=selected is None,

            icon=":material/save:",

            type="primary",

            use_container_width=True,

            key="af102_save_private"

        ):

            if not personal_scope():
                return

            saved = set(
                st.session_state.get(
                    "af102_saved", []
                )
            )

            successes = 0

            for document in queue:

                content = document["contenu"]

                digest = hashlib.sha256(
                    content
                ).hexdigest()

                marker = selected + ":" + digest

                if marker in saved:
                    continue

                try:

                    filename = clean_filename(
                        document["nom"]
                    )

                    if not signature_valide(
                        filename, content
                    ):

                        raise ValueError(
                            "Format invalide."
                        )

                    if not 1 <= len(content) <= MAX_FILE:

                        raise ValueError(
                            "Taille non autorisée."
                        )

                    path = (
                        folder(selected)
                        + "/"
                        + uuid.uuid4().hex
                        + "__"
                        + filename
                    )

                    mime = (
                        mimetypes.guess_type(filename)[0]
                        or "application/octet-stream"
                    )

                    storage_upload(
                        path, content, mime
                    )

                    saved.add(marker)
                    successes += 1

                except (CloudError, ValueError):

                    st.warning(
                        "Enregistrement impossible : "
                        + document["nom"]
                    )

            st.session_state["af102_saved"] = list(saved)

            if successes:

                st.success(
                    f"{successes} document(s) "
                    "enregistré(s) dans votre dossier."
                )

            else:

                st.info(
                    "Aucun nouveau document enregistré."
                )


def afficher_gmail_v101():

    from enterprise_v9 import context

    from personal_v98 import heading

    if not scope_allowed():

        st.info(
            "La connexion de la messagerie entreprise "
            "est réservée à l'administrateur."
        )

        return

    private = personal_scope()

    heading(

        "Mes e-mails"
        if private
        else "Centre de messagerie",

        "Importez et classez vos pièces jointes privées."
        if private
        else "Importez les factures reçues par e-mail."

    )

    if private:

        st.info(
            "Espace privé : votre messagerie et vos "
            "documents ne sont pas accessibles "
            "aux administrateurs de votre entreprise."
        )

    if "af101_flash" in st.session_state:

        st.success(
            st.session_state.pop("af101_flash")
        )

    st.html("""
<style>

.af101-provider {
    display:flex;
    align-items:center;
    gap:16px;
    margin-bottom:15px;
}

.af101-logo {
    background:#F8FAFC;
    width:55px;
    height:55px;
    border-radius:14px;
    display:flex;
    align-items:center;
    justify-content:center;
    font-size:32px;
    font-weight:800;
    color:#EA4335;
}

.af101-name {
    font-size:20px;
    color:#14263D;
    font-weight:750;
}

.af101-caption {
    font-size:12px;
    color:#64748B;
}

</style>
""")

    connection = active_connection()

    with st.container(border=True):

        st.html("""
<div class="af101-provider">
    <div class="af101-logo">M</div>
    <div>
        <div class="af101-name">Gmail</div>
        <div class="af101-caption">
            OAuth 2.0 · Lecture seule
        </div>
    </div>
</div>
""")

        if connection:

            st.success("Gmail connecté")

            st.text(connection["email"])

            if st.button(

                "Déconnecter Gmail",

                icon=":material/link_off:",

                key="af101_disconnect"

            ):

                disconnect()

                st.rerun()

        else:

            st.caption(
                "AdminFlow ne peut ni envoyer, "
                "ni modifier, ni supprimer vos e-mails."
            )

            if st.button(

                "Connecter mon compte Google",

                icon=":material/link:",

                type="primary",

                use_container_width=True

            ):

                try:

                    create_authorization()

                except CloudError as error:

                    st.error(str(error))

            link = st.session_state.get(LINK)

            if (

                link

                and link["expires"] > time.time()

                and link["org"] == context()["id"]

            ):

                st.link_button(

                    "Continuer avec Google",

                    link["url"],

                    type="primary",

                    use_container_width=True

                )

                st.caption(
                    "Vous serez redirigé vers Google. "
                    "Une nouvelle connexion AdminFlow "
                    "peut être nécessaire au retour."
                )

    if not connection:

        with st.container(border=True):

            st.subheader("Microsoft Outlook")

            st.caption(
                "Connexion prévue dans la V0.10.3."
            )

        return

    st.markdown(
        "### Rechercher les pièces jointes"
        if private
        else "### Rechercher les factures"
    )

    invoices_only = st.toggle(

        "Privilégier les e-mails de facturation",

        value=not private

    )

    st.caption(
        "Recherche limitée aux pièces jointes "
        "de la boîte de réception des 30 derniers jours. "
        "Jusqu'à 10 messages par recherche."
    )

    if st.button(

        "Rechercher les documents",

        icon=":material/search:",

        type="primary",

        use_container_width=True

    ):

        try:

            with st.spinner(
                "Recherche des pièces jointes..."
            ):

                scan_documents(
                    connection,
                    invoices_only
                )

        except ApiError as error:

            st.session_state.pop(CATALOGUE, None)

            st.error(str(error))

    catalogue = st.session_state.get(CATALOGUE)

    if catalogue:

        rows = catalogue["rows"]

        st.caption(

            f"{catalogue['scanned']} message(s) consulté(s)"
            f" · {len(rows)} document(s) compatible(s)"

        )

        if rows:

            data = [

                {

                    "N°": i + 1,

                    "Document": item["nom"],

                    "Expéditeur": item["expediteur"],

                    "Objet": item["objet"],

                    "Taille (Ko)": round(
                        item["taille"] / 1024, 1
                    )

                }

                for i, item in enumerate(rows)

            ]

            st.dataframe(

                pd.DataFrame(data),

                hide_index=True,

                use_container_width=True

            )

            selected = st.multiselect(

                "Documents à importer",

                list(range(len(rows))),

                format_func=lambda i: (
                    str(i + 1) + " — " + rows[i]["nom"]
                ),

                max_selections=MAX_DOCUMENTS,

                key=(
                    "af101_select_"
                    + catalogue["revision"]
                )

            )

            if st.button(

                (
                    "Importer dans Mes documents"
                    if private
                    else "Transférer au Centre documentaire"
                ),

                icon=":material/folder_open:",

                type="primary",

                disabled=not selected,

                use_container_width=True

            ):

                try:

                    with st.spinner(
                        "Importation des documents..."
                    ):

                        added, errors = transfer_documents(

                            connection,

                            rows,

                            selected

                        )

                    st.success(
                        f"{added} document(s) transféré(s)."
                    )

                    for name in errors:

                        st.warning(
                            "Import impossible : " + name
                        )

                except ValueError as error:

                    st.error(str(error))

        else:

            st.info(
                "Aucun document compatible trouvé. "
                "Essayez une recherche plus large."
            )

    st.divider()

    st.markdown("### Documents transférés")

    queue = st.session_state.get(QUEUE, [])

    for document in queue:

        st.text(document["nom"])

    if queue:

        if private:
            save_private_queue(queue)

        a, b = st.columns(2)

        if a.button(

            (
                "Ouvrir Mes documents"
                if private
                else "Ouvrir le Centre documentaire"
            ),

            type="primary",

            use_container_width=True

        ):

            st.session_state["af_ui_page"] = (
                "Mes documents"
                if private
                else "Centre documentaire"
            )

            st.rerun()

        if b.button(

            "Vider les documents",

            use_container_width=True

        ):

            st.session_state.pop(QUEUE, None)

            st.session_state.pop(
                "adminflow_ocr_cache", None
            )

            st.rerun()

    else:

        st.caption(
            "Aucun document en attente."
        )

    st.caption(
        "Connexion temporaire. Aucun jeton Gmail "
        "n'est enregistré dans la base de données. "
        "Déconnecter Gmail efface les documents "
        "temporaires importés."
    )

    st.link_button(

        "Gérer les autorisations dans Google",

        "https://myaccount.google.com/connections"

    )

