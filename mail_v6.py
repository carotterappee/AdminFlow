import base64
import hashlib
import json
from io import BytesIO
from pathlib import Path
from urllib.parse import quote

import requests
import pandas as pd
import streamlit as st


# ==========================================
# ADMINFLOW V0.6 - SMART MAIL CENTER
# ==========================================

GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"
GRAPH = "https://graph.microsoft.com/v1.0/me"

MAX_FILE = 10 * 1024 * 1024
MAX_RESPONSE = 24 * 1024 * 1024

FORMATS = {".pdf", ".jpg", ".jpeg", ".png"}

QUEUE = "adminflow_v6_documents"
CATALOGUE = "adminflow_v6_catalogue"
TOKEN = "adminflow_v6_token"


class ApiError(Exception):
    pass


class DocumentImporte(BytesIO):

    def __init__(self, nom, contenu):

        super().__init__(contenu)

        self.name = nom
        self.size = len(contenu)


def fichiers_importes():

    return [
        DocumentImporte(d["nom"], d["contenu"])
        for d in st.session_state.get(QUEUE, [])
    ]


def identifiant(v):
    return quote(str(v), safe="")


def nom_sur(v):

    return Path(
        str(v).replace("\\", "/")
    ).name[:240]


def format_accepte(nom):

    return Path(nom).suffix.lower() in FORMATS


def decoder(v):

    if not isinstance(v, str):
        raise ApiError("Pièce jointe invalide.")

    if len(v) > MAX_RESPONSE:
        raise ApiError("Document trop volumineux.")

    return base64.urlsafe_b64decode(
        v + "=" * (-len(v) % 4)
    )


def empreinte_token(fournisseur, token):

    return hashlib.sha256(
        (fournisseur + ":" + token).encode()
    ).hexdigest()


# ==========================================
# COUCHE API SECURISEE
# ==========================================

def requete(url, token, params=None, brut=False):

    if not (
        url.startswith(GMAIL + "/")
        or url.startswith(GRAPH + "/")
    ):
        raise ApiError("Adresse API non autorisée.")

    limite = MAX_FILE if brut else MAX_RESPONSE

    try:

        with requests.get(
            url,
            headers={
                "Authorization": "Bearer " + token,
                "Accept": "*/*" if brut else "application/json"
            },
            params=params,
            timeout=(8, 25),
            allow_redirects=False,
            stream=True
        ) as reponse:

            if reponse.status_code == 401:

                raise ApiError(
                    "Jeton expiré ou invalide. "
                    "Reconnectez votre messagerie."
                )

            if reponse.status_code == 403:

                raise ApiError(
                    "Accès refusé. Vérifiez les permissions."
                )

            if reponse.status_code == 429:

                raise ApiError(
                    "Limite API atteinte. Réessayez plus tard."
                )

            if reponse.status_code != 200:

                raise ApiError(
                    f"Erreur du fournisseur : "
                    f"HTTP {reponse.status_code}"
                )

            contenu = bytearray()

            for bloc in reponse.iter_content(65536):

                contenu.extend(bloc)

                if len(contenu) > limite:

                    raise ApiError(
                        "Réponse trop volumineuse."
                    )

            if brut:
                return bytes(contenu)

            return json.loads(contenu)

    except requests.RequestException:

        raise ApiError(
            "Connexion au fournisseur impossible."
        )

    except json.JSONDecodeError:

        raise ApiError(
            "Réponse API illisible."
        )


# ==========================================
# CONNECTEUR GMAIL
# ==========================================

def parcourir_parties(partie):

    yield partie

    for enfant in partie.get("parts", []):

        yield from parcourir_parties(enfant)


def message_gmail(token, message_id):

    return requete(
        GMAIL + "/messages/"
        + identifiant(message_id),
        token,
        params={
            "format": "full",
            "fields": "id,payload"
        }
    )


def scanner_gmail(token, invoices_only=False):

    liste = requete(
        GMAIL + "/messages",
        token,
        params={
            "q": (
                "in:inbox has:attachment "
                "newer_than:30d "
                "{filename:pdf filename:jpg "
                "filename:jpeg filename:png}"
                + (
                    " {facture invoice billing "
                    "filename:facture filename:invoice}"
                    if invoices_only else ""
                )
            ),
            "maxResults": 10
        }
    )

    resultats = []
    messages = liste.get("messages", [])

    for element in messages:

        message = message_gmail(
            token, element["id"]
        )

        payload = message.get("payload", {})

        headers = {
            h["name"].lower(): h.get("value", "")
            for h in payload.get("headers", [])
        }

        for partie in parcourir_parties(payload):

            nom = nom_sur(
                partie.get("filename", "")
            )

            if not format_accepte(nom):
                continue

            corps = partie.get("body", {})

            taille = int(corps.get("size", 0))

            if taille <= 0 or taille > MAX_FILE:
                continue

            disposition = next(
                (
                    h.get("value", "")
                    for h in partie.get("headers", [])
                    if h["name"].lower()
                    == "content-disposition"
                ),
                ""
            )

            if disposition.lower().startswith("inline"):
                continue

            resultats.append({
                "nom": nom,
                "message_id": message["id"],
                "piece_id": corps.get(
                    "attachmentId", ""
                ),
                "partie_id": partie.get("partId", ""),
                "objet": headers.get("subject", ""),
                "expediteur": headers.get("from", ""),
                "taille": taille
            })

    return resultats[:50], len(messages)


def telecharger_gmail(token, document):

    message_id = identifiant(
        document["message_id"]
    )

    if document["piece_id"]:

        resultat = requete(
            GMAIL + "/messages/"
            + message_id
            + "/attachments/"
            + identifiant(document["piece_id"]),
            token
        )

        return decoder(resultat.get("data", ""))

    message = message_gmail(
        token,
        document["message_id"]
    )

    for partie in parcourir_parties(
        message.get("payload", {})
    ):

        if (
            partie.get("partId", "")
            == document["partie_id"]
            and nom_sur(
                partie.get("filename", "")
            ) == document["nom"]
        ):

            return decoder(
                partie.get("body", {}).get("data", "")
            )

    raise ApiError("Pièce jointe introuvable.")


# ==========================================
# CONNECTEUR MICROSOFT OUTLOOK
# ==========================================

def scanner_outlook(token):

    liste = requete(
        GRAPH + "/mailFolders/inbox/messages",
        token,
        params={
            "$top": 10,
            "$filter": "hasAttachments eq true",
            "$select": (
                "id,subject,from,"
                "receivedDateTime,hasAttachments"
            )
        }
    )

    messages = liste.get("value", [])
    resultats = []

    for message in messages:

        pieces = requete(
            GRAPH + "/messages/"
            + identifiant(message["id"])
            + "/attachments",
            token,
            params={
                "$select": (
                    "id,name,size,isInline,contentType"
                )
            }
        )

        expediteur = (
            (message.get("from") or {})
            .get("emailAddress", {})
            .get("address", "")
        )

        for piece in pieces.get("value", []):

            if piece.get("isInline"):
                continue

            if (
                piece.get("@odata.type")
                != "#microsoft.graph.fileAttachment"
            ):
                continue

            nom = nom_sur(piece.get("name", ""))
            taille = int(piece.get("size", 0))

            if not format_accepte(nom):
                continue

            if taille <= 0 or taille > MAX_FILE:
                continue

            resultats.append({
                "nom": nom,
                "message_id": message["id"],
                "piece_id": piece["id"],
                "objet": message.get("subject", ""),
                "expediteur": expediteur,
                "taille": taille
            })

    return resultats[:50], len(messages)


def telecharger_outlook(token, document):

    return requete(
        GRAPH + "/messages/"
        + identifiant(document["message_id"])
        + "/attachments/"
        + identifiant(document["piece_id"])
        + "/$value",
        token,
        brut=True
    )


# ==========================================
# VALIDATION DES DOCUMENTS
# ==========================================

def signature_valide(nom, contenu):

    extension = Path(nom).suffix.lower()

    if extension == ".pdf":
        return b"%PDF-" in contenu[:1024]

    if extension in {".jpg", ".jpeg"}:
        return contenu.startswith(b"\xff\xd8\xff")

    if extension == ".png":
        return contenu.startswith(
            b"\x89PNG\r\n\x1a\n"
        )

    return False


def deconnexion():

    for cle in [
        TOKEN,
        CATALOGUE,
        QUEUE,
        "v6_selection",
        "adminflow_ocr_cache"
    ]:

        st.session_state.pop(cle, None)


# ==========================================
# INTERFACE STREAMLIT
# ==========================================

def afficher_mail_v6():

    st.markdown("""
    <div class="hero">
        <p>ADMINFLOW / SMART MAIL CENTER</p>
        <h1>Votre messagerie devient productive.</h1>
        <p>
            Retrouvez les documents administratifs
            de votre messagerie et transmettez-les
            directement au centre documentaire.
        </p>
    </div>
    """, unsafe_allow_html=True)

    st.caption(
        "Smart Mail Center • V0.6 • "
        "Connecteurs API en lecture seule"
    )

    st.warning(
        "Mode développement. Utilisez un Codespace "
        "privé et une messagerie de test. "
        "Ne saisissez aucun jeton sur une "
        "application publique ou partagée."
    )

    st.subheader("Connecter une messagerie")

    a, b = st.columns(2)

    with a:

        with st.container(border=True):

            st.markdown("### Gmail")

            st.caption(
                "Google Workspace • Gmail API"
            )

            st.link_button(
                "Obtenir un jeton de test",
                "https://developers.google.com/oauthplayground/"
            )

    with b:

        with st.container(border=True):

            st.markdown("### Outlook")

            st.caption(
                "Microsoft 365 • Microsoft Graph"
            )

            st.link_button(
                "Obtenir un jeton de test",
                "https://developer.microsoft.com/graph/graph-explorer"
            )

    import os

    from enterprise_v9 import live_connections_allowed

    if not live_connections_allowed():

        st.info(
            "Connexions réelles désactivées "
            "sur cette instance de démonstration."
        )

        return

    fournisseur = st.radio(
        "Fournisseur",
        ["Gmail", "Outlook"],
        horizontal=True,
        key="v6_fournisseur"
    )

    token = st.text_input(
        "Jeton d'accès OAuth temporaire",
        type="password",
        key=TOKEN,
        help=(
            "Ne saisissez jamais votre mot de passe. "
            "Utilisez uniquement un access token OAuth."
        )
    ).strip()

    marque = empreinte_token(
        fournisseur, token
    )

    a, b = st.columns([3, 1])

    scanner = a.button(
        "Rechercher les pièces jointes",
        type="primary",
        use_container_width=True,
        disabled=not token
    )

    b.button(
        "Déconnexion",
        on_click=deconnexion,
        use_container_width=True
    )

    if scanner:

        st.session_state.pop(CATALOGUE, None)
        st.session_state.pop("v6_selection", None)

        try:

            with st.spinner(
                "Recherche des documents..."
            ):

                if fournisseur == "Gmail":

                    documents, nombre = scanner_gmail(token)

                else:

                    documents, nombre = scanner_outlook(token)

            st.session_state[CATALOGUE] = {
                "marque": marque,
                "documents": documents,
                "messages": nombre
            }

        except ApiError as e:

            st.error(str(e))

        except Exception:

            st.error(
                "Analyse impossible. Vérifiez "
                "la connexion et les données API."
            )

    catalogue = st.session_state.get(CATALOGUE)

    if (
        catalogue is not None
        and catalogue["marque"] != marque
    ):

        st.session_state.pop(CATALOGUE, None)
        st.session_state.pop("v6_selection", None)

        catalogue = None

    documents = (
        catalogue["documents"]
        if catalogue else []
    )

    st.divider()

    # ======================================
    # TABLEAU DE BORD
    # ======================================

    a, b, c = st.columns(3)

    a.metric(
        "E-mails consultés",
        catalogue["messages"] if catalogue else 0
    )

    b.metric(
        "Documents détectés",
        len(documents)
    )

    c.metric(
        "Documents transférés",
        len(st.session_state.get(QUEUE, []))
    )

    if catalogue:

        st.subheader("Pièces jointes disponibles")

        st.caption(
            "Recherche limitée à 10 messages "
            "et 50 pièces jointes. "
            "PDF, JPG et PNG de 10 Mo maximum."
        )

        if documents:

            tableau = pd.DataFrame([{
                "Document": d["nom"],
                "Objet": d["objet"],
                "Expéditeur": d["expediteur"],
                "Taille (Ko)": round(d["taille"] / 1024, 1)
            } for d in documents])

            st.dataframe(
                tableau,
                hide_index=True,
                use_container_width=True
            )

            selection = st.multiselect(
                "Documents à transmettre",
                options=list(range(len(documents))),
                format_func=lambda i: (
                    documents[i]["nom"]
                    + " — "
                    + documents[i]["expediteur"]
                    + f" [{i + 1}]"
                ),
                max_selections=5,
                key="v6_selection"
            )

            if st.button(
                "Transmettre au centre documentaire",
                type="primary",
                disabled=not selection,
                use_container_width=True
            ):

                imports = []
                vus = set()

                with st.spinner(
                    "Récupération des documents..."
                ):

                    for i in selection:

                        document = documents[i]

                        try:

                            if fournisseur == "Gmail":

                                contenu = telecharger_gmail(
                                    token, document
                                )

                            else:

                                contenu = telecharger_outlook(
                                    token, document
                                )

                            if (
                                not contenu
                                or len(contenu) > MAX_FILE
                                or not signature_valide(
                                    document["nom"], contenu
                                )
                            ):

                                st.warning(
                                    "Document invalide ou "
                                    "trop volumineux : "
                                    + document["nom"]
                                )

                                continue

                            empreinte = hashlib.sha256(
                                contenu
                            ).hexdigest()

                            if empreinte in vus:
                                continue

                            vus.add(empreinte)

                            imports.append({
                                "nom": document["nom"],
                                "contenu": contenu
                            })

                        except ApiError as e:

                            st.warning(str(e))

                        except Exception:

                            st.warning(
                                "Impossible de récupérer : "
                                + document["nom"]
                            )

                if imports:

                    st.session_state[QUEUE] = imports

                    st.rerun()

        else:

            st.info(
                "Aucune pièce jointe compatible "
                "dans les messages consultés."
            )

    # ======================================
    # FILE D'ATTENTE DOCUMENTAIRE
    # ======================================

    st.subheader("Documents transférés")

    attente = st.session_state.get(QUEUE, [])

    with st.container(border=True):

        if attente:

            for document in attente:

                st.text(
                    document["nom"]
                    + " — "
                    + str(
                        round(
                            len(document["contenu"]) / 1024,
                            1
                        )
                    )
                    + " Ko"
                )

            st.success(
                "Ouvrez le Centre documentaire "
                "pour lancer l'analyse des fichiers."
            )

            if st.button("Vider les documents transférés"):

                st.session_state.pop(QUEUE, None)
                st.session_state.pop(
                    "adminflow_ocr_cache", None
                )

                st.rerun()

        else:

            st.caption(
                "Aucun document en attente."
            )

    st.divider()

    st.caption(
        "Aucun e-mail envoyé, modifié ou supprimé. "
        "Les jetons et documents ne sont pas "
        "enregistrés volontairement sur disque. "
        "Leur traitement s'effectue durant la session."
    )

