import streamlit as st
import pandas as pd
import altair as alt
import hashlib
import json
import math

from collections import Counter
from datetime import date, datetime
from controle_v4 import demonstration, analyser, csv_sur


# ==========================================
# ADMINFLOW V0.5 - OPERATIONS CENTER
# ==========================================

STATUTS = [
    "À traiter",
    "En cours",
    "En attente",
    "Résolu"
]

PRIORITES = [
    "Urgente",
    "Haute",
    "Normale",
    "Basse"
]

COULEURS = {
    "À traiter": "#D97706",
    "En cours": "#3979B8",
    "En attente": "#94A3B8",
    "Résolu": "#059669"
}

COLONNES = [
    "Priorité",
    "Anomalie",
    "Référence",
    "Client",
    "Détail",
    "Montant concerné HT (€)"
]


def horodatage():
    return datetime.now().strftime(
        "%d/%m/%Y %H:%M:%S"
    )


def texte(v):
    return "" if pd.isna(v) else str(v).strip()


def empreinte(v):
    return hashlib.sha256(
        json.dumps(
            v,
            ensure_ascii=False,
            sort_keys=True
        ).encode("utf-8")
    ).hexdigest()


def montant_lu(v):

    s = texte(v)

    if not s:
        return None

    try:

        n = float(
            s.replace(" ", "")
            .replace("\u202f", "")
            .replace(",", ".")
        )

    except ValueError:
        raise ValueError(f"Montant invalide : {s}")

    if not math.isfinite(n) or n < 0:
        raise ValueError("Montant invalide.")

    return n


def euros(v):

    if v is None or pd.isna(v):
        return "—"

    return (
        f"{v:,.2f}"
        .replace(",", " ")
        .replace(".", ",") + " €"
    )


# ==========================================
# TRANSFORMATION DES ALERTES EN TACHES
# ==========================================

def creer_dossiers(rapport):

    if not set(COLONNES).issubset(rapport.columns):
        raise ValueError(
            "Le fichier ne correspond pas au rapport V0.4."
        )

    if len(rapport) > 5000:
        raise ValueError(
            "Limite de 5 000 alertes par rapport."
        )

    dossiers = []
    occurrences = Counter()

    for _, ligne in rapport.iterrows():

        base = {
            c: texte(ligne[c])
            for c in COLONNES
            if c != "Montant concerné HT (€)"
        }

        base["Montant concerné HT (€)"] = montant_lu(
            ligne["Montant concerné HT (€)"]
        )

        if not base["Anomalie"]:
            raise ValueError("Anomalie sans intitulé.")

        identifiant = empreinte(base)

        occurrences[identifiant] += 1

        identifiant = (
            identifiant
            + "-"
            + str(occurrences[identifiant])
        )

        priorite = (
            "Urgente"
            if base["Priorité"] == "Prioritaire"
            else "Normale"
        )

        dossier = {
            **base,
            "id": identifiant,
            "priorite": priorite,
            "statut": "À traiter",
            "responsable": "",
            "echeance": "",
            "notes": "",
            "creation": horodatage(),
            "modification": horodatage(),
            "historique": [
                horodatage() + " — Dossier créé."
            ]
        }

        dossiers.append(dossier)

    return dossiers


def est_en_retard(dossier):

    if dossier["statut"] == "Résolu":
        return False

    if not dossier["echeance"]:
        return False

    try:

        limite = date.fromisoformat(
            dossier["echeance"]
        )

        return limite < date.today()

    except ValueError:
        return False


def modifier_dossier(dossier, changements):

    modifies = [
        k for k, v in changements.items()
        if dossier.get(k) != v
    ]

    if not modifies:
        return False

    ancien = dossier["statut"]

    dossier.update(changements)
    dossier["modification"] = horodatage()

    labels = {
        "statut": "Statut",
        "priorite": "Priorité",
        "responsable": "Responsable",
        "echeance": "Échéance",
        "notes": "Notes"
    }

    evenement = (
        horodatage()
        + " — Modification : "
        + ", ".join(
            labels.get(k, k)
            for k in modifies
        )
    )

    if ancien != dossier["statut"]:
        evenement += (
            f" ({ancien} → {dossier['statut']})"
        )

    dossier["historique"].append(evenement)

    return True


# ==========================================
# GENERATION DES BROUILLONS
# ==========================================

def generer_brouillon(dossier, externe=False):

    client = dossier["Client"] or "votre entreprise"

    reference = dossier["Référence"] or "à confirmer"

    anomalie = dossier["Anomalie"]

    if externe and anomalie == "Paiement en retard déclaré":

        sujet = f"Suivi du règlement — {reference}"

        message = f"""Bonjour,

Nous revenons vers vous concernant le dossier de
référence {reference} pour {client}.

Sauf erreur de notre part, un règlement pourrait
rester en attente.

Pourriez-vous nous confirmer la situation du paiement
ou nous indiquer sa date prévisionnelle ?

Si le règlement a déjà été effectué, nous vous
remercions de ne pas tenir compte de ce message.

Bien cordialement,

Le service administratif
"""
        return sujet, message

    sujet = f"Contrôle administratif — {reference}"

    message = f"""Bonjour,

Un dossier nécessite une vérification administrative.

Client : {client}
Référence : {reference}
Anomalie : {anomalie}

Observation :
{dossier['Détail']}

Merci de vérifier les pièces justificatives et les
informations disponibles avant toute action.

Merci également de mettre à jour le statut du dossier
après traitement.

Bien cordialement,

Le service administratif
"""

    return sujet, message


# ==========================================
# EXPORTATION DU SUIVI
# ==========================================

def exporter_dossiers(dossiers):

    lignes = []

    for d in dossiers:

        lignes.append({
            "Référence": d["Référence"],
            "Client": d["Client"],
            "Anomalie": d["Anomalie"],
            "Détail": d["Détail"],
            "Montant concerné HT (€)":
                d["Montant concerné HT (€)"],
            "Priorité": d["priorite"],
            "Statut": d["statut"],
            "Responsable": d["responsable"],
            "Échéance": d["echeance"],
            "Notes": d["notes"],
            "Création": d["creation"],
            "Dernière modification": d["modification"],
            "Historique": " | ".join(d["historique"])
        })

    return csv_sur(pd.DataFrame(lignes))


# ==========================================
# INTERFACE PRINCIPALE
# ==========================================

def afficher_operations_v5():

    st.markdown("""
    <div class="hero">
        <p>ADMINFLOW / OPERATIONS CENTER</p>
        <h1>Chaque anomalie mérite une action.</h1>
        <p>
            Pilotez vos dossiers, vos priorités et
            vos relances depuis un espace unique.
        </p>
    </div>
    """, unsafe_allow_html=True)

    st.caption(
        "Operations Center • V0.5 • "
        "Prototype de gestion administrative"
    )

    st.markdown("""
    <style>
    .operation-label {
        font-size: 11px;
        color: #64748b;
        letter-spacing: 1.5px;
        font-weight: 600;
    }
    </style>
    """, unsafe_allow_html=True)

    # ======================================
    # SOURCES DES DONNEES
    # ======================================

    sources = ["Démonstration"]

    transmission = st.session_state.get(
        "adminflow_v5_rapport"
    )

    if transmission is not None:

        sources.insert(
            0, "Dernier contrôle transmis"
        )

    sources.append("Importer un rapport V0.4")

    if "af8_restored_operations" in st.session_state:
        sources.insert(0, "Archive restaurée")

    source = st.radio(
        "Espace de travail",
        sources,
        horizontal=True
    )

    if source == "Archive restaurée":

        archive = st.session_state["af8_restored_operations"]

        rapport = pd.DataFrame(
            archive["dossiers"],
            columns=COLONNES
        )

    elif source == "Démonstration":

        I, F = demonstration()
        rapport, _ = analyser(I, F)

        st.caption(
            "Vous travaillez sur des données fictives."
        )

    elif source == "Dernier contrôle transmis":

        rapport = transmission["rapport"].copy()

        st.caption(
            "Rapport transmis depuis le contrôle avancé. "
            + transmission["mode"]
        )

    else:

        fichier = st.file_uploader(
            "Importer le rapport CSV du contrôle avancé",
            type=["csv"],
            key="v5_import_rapport"
        )

        if fichier is None:

            st.info(
                "Exportez d'abord un rapport depuis "
                "le contrôle avancé V0.4."
            )

            return

        if fichier.size > 5 * 1024 * 1024:
            st.error("Limite de 5 Mo par rapport.")
            return

        try:

            rapport = pd.read_csv(
                fichier,
                sep=";",
                dtype=str,
                keep_default_na=False,
                encoding="utf-8-sig"
            )

        except Exception:

            st.error("Impossible de lire le rapport.")
            return

    try:
        nouveaux = creer_dossiers(rapport)

    except ValueError as e:

        st.error(str(e))
        return

    # Les dossiers restent en mémoire durant
    # la session utilisateur uniquement.

    espace_id = empreinte([
        source,
        sorted(d["id"] for d in nouveaux)
    ])

    if source == "Archive restaurée":
        espace_id = "archive:" + archive["id"]

    espaces = st.session_state.setdefault(
        "adminflow_v5_espaces",
        {}
    )

    if espace_id not in espaces:

        if source == "Archive restaurée":

            from copy import deepcopy

            espaces[espace_id] = deepcopy(
                archive["dossiers"]
            )

        else:

            espaces[espace_id] = nouveaux

    dossiers = espaces[espace_id]

    st.session_state["af8_operations"] = dossiers

    # ======================================
    # INDICATEURS
    # ======================================

    compteurs = Counter(
        d["statut"] for d in dossiers
    )

    urgents = [
        d for d in dossiers
        if d["priorite"] == "Urgente"
        and d["statut"] != "Résolu"
    ]

    retards = [
        d for d in dossiers
        if est_en_retard(d)
    ]

    total = len(dossiers)

    resolus = compteurs["Résolu"]

    taux = resolus / total if total else 0

    a, b, c, d = st.columns(4)

    a.metric("À traiter", compteurs["À traiter"])
    b.metric("En cours", compteurs["En cours"])
    c.metric("En attente", compteurs["En attente"])
    d.metric("Résolus", resolus)

    st.divider()

    # ======================================
    # NOTIFICATIONS INTERNES
    # ======================================

    gauche, droite = st.columns([3, 2])

    with gauche:

        with st.container(border=True):

            st.subheader("Suivi des dossiers")

            stats = pd.DataFrame({
                "Statut": STATUTS,
                "Nombre": [
                    compteurs[s] for s in STATUTS
                ]
            })

            chart = alt.Chart(stats).mark_bar(
                cornerRadiusEnd=6,
                height=22
            ).encode(

                x=alt.X(
                    "Nombre:Q",
                    title=None,
                    axis=alt.Axis(tickMinStep=1)
                ),

                y=alt.Y(
                    "Statut:N",
                    sort=STATUTS,
                    title=None
                ),

                color=alt.Color(
                    "Statut:N",
                    scale=alt.Scale(
                        domain=STATUTS,
                        range=[
                            COULEURS[s]
                            for s in STATUTS
                        ]
                    ),
                    legend=None
                ),

                tooltip=["Statut:N", "Nombre:Q"]

            ).properties(
                height=200
            ).configure_view(
                stroke=None
            ).configure_axis(
                grid=False
            )

            st.altair_chart(
                chart,
                use_container_width=True
            )

            st.caption(
                f"Taux de résolution : {taux * 100:.0f} %"
            )

            st.progress(taux)

    with droite:

        with st.container(border=True):

            st.subheader("Centre de notifications")

            st.metric(
                "Dossiers urgents ouverts",
                len(urgents)
            )

            if urgents:

                st.warning(
                    f"{len(urgents)} dossier(s) urgent(s) "
                    "nécessitent votre attention."
                )

            if retards:

                st.error(
                    f"{len(retards)} échéance(s) dépassée(s)."
                )

            if not urgents and not retards:

                st.success(
                    "Aucune urgence ouverte ni échéance dépassée."
                )

    if not dossiers:

        st.success(
            "Aucun dossier à traiter dans ce rapport."
        )

        return

    # ======================================
    # FILTRES ET TABLEAU DES DOSSIERS
    # ======================================

    st.subheader("Espace de travail")

    a, b, c = st.columns([2, 1, 1])

    recherche = a.text_input(
        "Rechercher un dossier",
        placeholder="Client, référence, anomalie..."
    )

    filtre_statut = b.selectbox(
        "Statut",
        ["Tous"] + STATUTS
    )

    filtre_priorite = c.selectbox(
        "Priorité",
        ["Toutes"] + PRIORITES
    )

    visibles = []

    for dossier in dossiers:

        if (
            filtre_statut != "Tous"
            and dossier["statut"] != filtre_statut
        ):
            continue

        if (
            filtre_priorite != "Toutes"
            and dossier["priorite"] != filtre_priorite
        ):
            continue

        contenu = " ".join([
            dossier["Client"],
            dossier["Référence"],
            dossier["Anomalie"],
            dossier["responsable"]
        ]).lower()

        if recherche.lower() not in contenu:
            continue

        visibles.append(dossier)

    visibles.sort(
        key=lambda d: (
            d["statut"] == "Résolu",
            PRIORITES.index(d["priorite"])
        )
    )

    st.caption(
        f"{len(visibles)} dossier(s) affiché(s)"
    )

    if visibles:

        tableau = pd.DataFrame([{
            "Priorité": d["priorite"],
            "Client": d["Client"],
            "Référence": d["Référence"],
            "Anomalie": d["Anomalie"],
            "Montant HT": euros(
                d["Montant concerné HT (€)"]
            ),
            "Statut": d["statut"],
            "Responsable": d["responsable"],
            "Échéance": d["echeance"]
        } for d in visibles])

        st.dataframe(
            tableau,
            hide_index=True,
            use_container_width=True
        )

        # ==================================
        # FICHE INDIVIDUELLE
        # ==================================

        st.divider()
        st.subheader("Gérer un dossier")

        index = {
            d["id"]: d for d in visibles
        }

        selection = st.selectbox(
            "Sélectionner un dossier",
            options=list(index),
            format_func=lambda k: (
                index[k]["Référence"]
                + " — "
                + index[k]["Client"]
                + " — "
                + index[k]["Anomalie"]
                + " ["
                + k[:6]
                + "]"
            ),
            key="v5_selection_" + espace_id
        )

        dossier = index[selection]

        cle = espace_id + "_" + selection

        with st.container(border=True):

            st.markdown(
                '<div class="operation-label">'
                'FICHE OPÉRATIONNELLE</div>',
                unsafe_allow_html=True
            )

            st.subheader(
                dossier["Client"] or "Client à identifier"
            )

            st.caption(dossier["Référence"])

            st.write(dossier["Anomalie"])
            st.info(dossier["Détail"])

            st.metric(
                "Montant concerné HT",
                euros(
                    dossier["Montant concerné HT (€)"]
                )
            )

            if est_en_retard(dossier):
                st.warning("Échéance dépassée.")

            with st.form("v5_form_" + cle):

                a, b = st.columns(2)

                statut = a.selectbox(
                    "Statut du dossier",
                    STATUTS,
                    index=STATUTS.index(
                        dossier["statut"]
                    )
                )

                priorite = b.selectbox(
                    "Niveau de priorité",
                    PRIORITES,
                    index=PRIORITES.index(
                        dossier["priorite"]
                    )
                )

                responsable = st.text_input(
                    "Responsable",
                    value=dossier["responsable"],
                    max_chars=120,
                    placeholder="Nom du collaborateur"
                )

                echeance = st.date_input(
                    "Date limite de traitement",
                    value=(
                        date.fromisoformat(
                            dossier["echeance"]
                        )
                        if dossier["echeance"]
                        else None
                    ),
                    format="DD/MM/YYYY"
                )

                notes = st.text_area(
                    "Notes internes",
                    value=dossier["notes"],
                    height=140,
                    max_chars=5000,
                    placeholder=(
                        "Actions réalisées, documents "
                        "manquants, observations..."
                    )
                )

                sauvegarder = st.form_submit_button(
                    "Enregistrer les modifications",
                    type="primary",
                    use_container_width=True
                )

            if sauvegarder:

                modifier_dossier(dossier, {
                    "statut": statut,
                    "priorite": priorite,
                    "responsable": responsable.strip(),
                    "echeance": (
                        echeance.isoformat()
                        if echeance else ""
                    ),
                    "notes": notes
                })

                st.rerun()

        # ==================================
        # HISTORIQUE
        # ==================================

        with st.expander("Historique du dossier"):

            for evenement in reversed(
                dossier["historique"]
            ):
                st.write(evenement)

        # ==================================
        # ASSISTANT DE RELANCE
        # ==================================

        st.subheader("Assistant de communication")

        with st.container(border=True):

            st.caption(
                "Préparez vos messages sans quitter AdminFlow."
            )

            options = ["Message interne"]

            if (
                dossier["Anomalie"]
                == "Paiement en retard déclaré"
                and dossier["statut"] != "Résolu"
            ):

                options.append(
                    "Relance de paiement au client"
                )

            type_message = st.radio(
                "Type de communication",
                options,
                key="v5_type_message_" + cle
            )

            externe = (
                type_message
                == "Relance de paiement au client"
            )

            sujet, message = generer_brouillon(
                dossier, externe
            )

            if externe:

                st.warning(
                    "Vérifiez le solde TTC restant dû, "
                    "le destinataire et le statut réel "
                    "du paiement avant toute relance."
                )

            identifiant_message = empreinte([
                cle, type_message
            ])

            objet = st.text_input(
                "Objet",
                value=sujet,
                key="v5_objet_" + identifiant_message
            )

            brouillon = st.text_area(
                "Message généré",
                value=message,
                height=320,
                key="v5_brouillon_" + identifiant_message
            )

            validation = st.checkbox(
                "J'ai vérifié le contenu du message.",
                key="v5_validation_" + empreinte([
                    identifiant_message,
                    objet,
                    brouillon
                ])
            )

            st.download_button(
                "Télécharger le brouillon",
                "Objet : " + objet + "\n\n" + brouillon,
                "brouillon_adminflow.txt",
                "text/plain",
                disabled=not validation,
                type="primary"
            )

            st.caption(
                "Aucun e-mail n'est envoyé automatiquement."
            )

    else:

        st.info(
            "Aucun dossier ne correspond aux filtres."
        )

    # ======================================
    # EXPORTATION GENERALE
    # ======================================

    st.divider()

    with st.container(border=True):

        st.subheader("Rapport opérationnel")

        st.write(
            "Exportez vos dossiers, leurs statuts, "
            "les responsables, les échéances et les notes."
        )

        st.download_button(
            "Exporter le suivi complet",
            exporter_dossiers(dossiers),
            "adminflow_operations_v5.csv",
            "text/csv",
            type="primary"
        )

    st.caption(
        "AdminFlow V0.5 • Les modifications sont "
        "conservées uniquement pendant la session. "
        "Exportez votre travail avant de quitter."
    )

