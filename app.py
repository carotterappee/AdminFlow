import streamlit as st
import pandas as pd
import math

st.set_page_config(
    page_title="AdminFlow | Business Intelligence",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

from archive_v8 import verifier_session
verifier_session()

from gmail_v101 import (
    capture_callback,
    finish_callback
)

capture_callback()
finish_callback()

# DESIGN
st.markdown("""
<style>
.block-container {
    padding-top: 2rem;
    max-width: 1400px;
}
[data-testid="stSidebar"] {
    background: #e8eef5;
}
[data-testid="stMetric"] {
    background: white;
    border: 1px solid #e2e8f0;
    padding: 22px;
    border-radius: 16px;
    box-shadow: 0 4px 16px rgba(15,23,42,.04);
}
.hero {
    background: linear-gradient(120deg,#101e30,#204b55);
    padding: 32px;
    border-radius: 20px;
    margin-bottom: 24px;
    color: white;
}
.hero h1 {
    color: white;
    margin: 0;
    font-size: 32px;
}
.hero p {
    color: #b7d5d4;
    margin-top: 10px;
}
.brand {
    font-size: 32px;
    font-weight: 800;
    letter-spacing: -2px;
    color: #14263D;
}
.brand span {
    color: #059669;
}
.subtitle {
    color: #64748b;
    font-size: 12px;
    letter-spacing: 2px;
}
.stButton button {
    border-radius: 10px;
    font-weight: 600;
    min-height: 44px;
}
</style>
""", unsafe_allow_html=True)

from enterprise_v9 import require_workspace
require_workspace()

# DONNEES DE DEMONSTRATION
demo_interventions = pd.DataFrame({
    "reference": ["INT001", "INT002", "INT003",
                  "INT004", "INT005", "INT006"],
    "client": ["Martin Industrie", "Horizon Services",
               "Alpha Maintenance", "Groupe Victor",
               "Technibat", "Nova Energie"],
    "montant": [1800, 2450, 890, 3200, 650, 4100]
})

demo_factures = pd.DataFrame({
    "reference": ["INT001", "INT003", "INT004", "INT006"]
})

def euro(value):
    return f"{value:,.2f}".replace(",", " ").replace(".", ",") + " €"

def lire_fichier(fichier):
    if fichier.name.lower().endswith(".xlsx"):
        df = pd.read_excel(fichier, dtype=str)
    else:
        df = pd.read_csv(
            fichier,
            sep=None,
            engine="python",
            dtype=str,
            encoding="utf-8-sig"
        )

    df.columns = df.columns.str.strip().str.lower()
    return df

def preparer_donnees(interventions, factures):
    interventions = interventions.copy()
    factures = factures.copy()

    if not {"reference", "client", "montant"}.issubset(
        interventions.columns
    ):
        raise ValueError(
            "Interventions : colonnes reference, client et montant requises."
        )

    if "reference" not in factures.columns:
        raise ValueError(
            "Factures : colonne reference requise."
        )

    for df in [interventions, factures]:
        df["reference"] = (
            df["reference"].fillna("").astype(str).str.strip()
        )
        if (df["reference"] == "").any():
            raise ValueError("Une reference est manquante.")

    if interventions["reference"].duplicated().any():
        raise ValueError(
            "Des references d'intervention sont en double."
        )

    interventions["montant"] = pd.to_numeric(
        interventions["montant"].astype(str)
        .str.replace(" ", "", regex=False)
        .str.replace(",", ".", regex=False),
        errors="raise"
    )

    if not interventions["montant"].map(math.isfinite).all():
        raise ValueError("Un montant est invalide.")

    if (interventions["montant"] < 0).any():
        raise ValueError("Les montants negatifs ne sont pas pris en charge.")

    interventions["statut"] = interventions["reference"].map(
        lambda ref: "Facture retrouvee"
        if ref in set(factures["reference"])
        else "A verifier"
    )

    return interventions

# MENU LATERAL
with st.sidebar:

    from ui_sidebar import render_navigation, render_account
    from enterprise_v9 import user, context, ROLE_LABELS, logout

    from guide_v94 import prepare_guide

    prepare_guide()

    page = render_navigation()

    st.divider()

    st.markdown("""
    <style>
    .st-key-af_ui_source button {
        border-radius: 10px;
        min-height: 46px;
        font-size: 13px;
        background: #FFFFFF;
        color: #334155;
        border: 1px solid #E2E8F0;
    }

    .st-key-af_ui_source button[kind="primary"],
    .st-key-af_ui_source button[data-testid="stBaseButton-primary"] {
        background: #DDF2E9 !important;
        color: #047857 !important;
        border: 1px solid #A7DCC4 !important;
        font-weight: 700;
    }

    .st-key-af_ui_source button:hover {
        background: #E8EEF5;
        border-color: #A7DCC4;
    }
    </style>
    """, unsafe_allow_html=True)

    st.markdown(
        '<div class="af-menu-title">SOURCE DES DONNÉES</div>',
        unsafe_allow_html=True
    )

    st.session_state.setdefault(
        "af_source_mode", "Demonstration"
    )

    def select_source(value):
        st.session_state["af_source_mode"] = value

    mode = st.session_state["af_source_mode"]

    with st.container(key="af_ui_source"):

        c1, c2 = st.columns(2)

        c1.button(
            "Démo",
            icon=":material/storage:",
            key="af_demo",
            type="primary" if mode == "Demonstration" else "secondary",
            use_container_width=True,
            on_click=select_source,
            args=("Demonstration",)
        )

        c2.button(
            "Mes fichiers",
            icon=":material/folder_open:",
            key="af_files",
            type="primary" if mode == "Mes fichiers" else "secondary",
            use_container_width=True,
            on_click=select_source,
            args=("Mes fichiers",)
        )

    st.caption(
        "Données fictives de démonstration"
        if mode == "Demonstration"
        else "Utilisation de vos propres fichiers"
    )

    st.divider()

    render_account(
        user(),
        context(),
        ROLE_LABELS,
        logout
    )

    st.caption("AdminFlow • Version 0.10.1")
    st.caption("Prototype de controle administratif")

if page == "Centre documentaire":
    from documents import afficher_documents
    afficher_documents()
    st.stop()

if page == "Contrôle avancé":
    from controle_v4 import afficher_controle_v4
    afficher_controle_v4()
    st.stop()

if page == "Centre opérationnel":
    from operations_v5 import afficher_operations_v5
    afficher_operations_v5()
    st.stop()

if page == "Centre de messagerie":
    from gmail_v101 import afficher_gmail_v101
    afficher_gmail_v101()
    st.stop()

if page == "Connexions comptables":
    from accounting_v7 import afficher_accounting_v7
    afficher_accounting_v7()
    st.stop()

if page == "Sauvegardes Cloud":
    from archive_v8 import afficher_archive_v8
    afficher_archive_v8()
    st.stop()

if page == "Mon entreprise":
    from enterprise_v9 import afficher_enterprise_v9
    afficher_enterprise_v9()
    st.stop()

if page == "Messagerie interne":

    from messaging_v96 import afficher_messaging_v96

    afficher_messaging_v96()
    st.stop()

if page == "Missions d'équipe":

    from management_v99 import afficher_team_assignments

    afficher_team_assignments()
    st.stop()

if page == "Collaboration entreprise":

    from collaboration_v97 import afficher_collaboration_v97

    afficher_collaboration_v97()
    st.stop()

if page == "Guide de démarrage":

    from guide_v94 import afficher_guide_v94

    afficher_guide_v94()
    st.stop()

# IMPORTATION
if page == "Importer des donnees" or mode == "Mes fichiers":
    with st.expander("Importer vos fichiers", expanded=True):
        st.info(
            "Utilisez les modeles fournis pour respecter "
            "le format attendu."
        )

        a, b = st.columns(2)

        with a:
            st.download_button(
                "Telecharger le modele interventions",
                demo_interventions.to_csv(index=False),
                "interventions.csv",
                "text/csv"
            )
            fichier_interventions = st.file_uploader(
                "Fichier des interventions",
                type=["csv", "xlsx"]
            )

        with b:
            st.download_button(
                "Telecharger le modele factures",
                demo_factures.to_csv(index=False),
                "factures.csv",
                "text/csv"
            )
            fichier_factures = st.file_uploader(
                "Fichier des factures",
                type=["csv", "xlsx"]
            )

if mode == "Mes fichiers":
    if not fichier_interventions or not fichier_factures:
        st.warning("Importez les deux fichiers pour commencer.")
        st.stop()

    try:
        interventions = lire_fichier(fichier_interventions)
        factures = lire_fichier(fichier_factures)
    except Exception as e:
        st.error(f"Erreur de lecture : {e}")
        st.stop()
else:
    interventions = demo_interventions
    factures = demo_factures

try:
    data = preparer_donnees(interventions, factures)
except Exception as e:
    st.error(f"Controle impossible : {e}")
    st.stop()

# MOTEUR DE CONTROLE
anomalies = data[data["statut"] == "A verifier"]
facturees = data[data["statut"] == "Facture retrouvee"]

total = data["montant"].sum()
montant_facture = facturees["montant"].sum()
montant_anomalies = anomalies["montant"].sum()

taux = len(facturees) / len(data) * 100 if len(data) else 0

def afficher_tableau(df):
    st.dataframe(
        df,
        hide_index=True,
        use_container_width=True,
        column_config={
            "reference": "Reference",
            "client": "Entreprise cliente",
            "montant": st.column_config.NumberColumn(
                "Montant prestation",
                format="%.2f €"
            ),
            "statut": "Statut du controle"
        }
    )

# TABLEAU DE BORD
if page == "Vue d'ensemble":

    st.markdown("""
    <div class="hero">
        <p>ADMINFLOW / TABLEAU DE BORD</p>
        <h1>Reprenez le controle de votre activite.</h1>
        <p>Identifiez les dossiers a verifier et simplifiez
        votre gestion administrative.</p>
    </div>
    """, unsafe_allow_html=True)

    if mode == "Demonstration":
        st.caption("Espace de demonstration - donnees fictives")

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Total prestations", euro(total))
    c2.metric("Montant rapproche", euro(montant_facture))
    c3.metric("Montant a verifier", euro(montant_anomalies))
    c4.metric("Dossiers a verifier", len(anomalies))

    st.divider()

    gauche, droite = st.columns([3, 2])

    with gauche:
        st.subheader("Répartition des prestations")

        graphique = pd.DataFrame({
            "Statut": ["Facture retrouvee", "A verifier"],
            "Montant": [montant_facture, montant_anomalies]
        }).set_index("Statut")


        import altair as alt

        part_facturee = (
            montant_facture / total * 100 if total else 0
        )
        part_anomalies = (
            montant_anomalies / total * 100 if total else 0
        )

        chart_data = pd.DataFrame({
            "Statut": [
                "Factures retrouvées",
                "Prestations à vérifier"
            ],
            "Montant": [
                montant_facture,
                montant_anomalies
            ],
            "Valeur": [
                euro(montant_facture),
                euro(montant_anomalies)
            ],
            "Part": [
                f"{part_facturee:.1f} %",
                f"{part_anomalies:.1f} %"
            ],
            "Ordre": [0, 1]
        })

        anneau = alt.Chart(chart_data).mark_arc(
            innerRadius=82,
            outerRadius=112,
            cornerRadius=7,
            padAngle=0.035
        ).encode(
            theta=alt.Theta(
                "Montant:Q",
                stack=True
            ),
            color=alt.Color(
                "Statut:N",
                scale=alt.Scale(
                    domain=[
                        "Factures retrouvées",
                        "Prestations à vérifier"
                    ],
                    range=["#059669", "#F59E0B"]
                ),
                legend=None
            ),
            order=alt.Order("Ordre:Q"),
            tooltip=[
                alt.Tooltip("Statut:N", title="Statut"),
                alt.Tooltip("Valeur:N", title="Montant"),
                alt.Tooltip("Part:N", title="Proportion")
            ]
        )

        centre = alt.Chart(pd.DataFrame({
            "titre": ["MONTANT TOTAL"],
            "total": [euro(total)],
            "part": [
                f"{part_facturee:.1f} % rapprochés"
                if total else "Aucun montant"
            ]
        }))

        titre = centre.mark_text(
            dy=-30,
            fontSize=11,
            fontWeight=500,
            color="#64748B"
        ).encode(
            text="titre:N"
        )

        montant = centre.mark_text(
            dy=0,
            fontSize=26,
            fontWeight="bold",
            color="#14263D"
        ).encode(
            text="total:N"
        )

        pourcentage = centre.mark_text(
            dy=28,
            fontSize=12,
            fontWeight=600,
            color="#059669"
        ).encode(
            text="part:N"
        )

        if total > 0:
            graphique_final = alt.layer(
                anneau, titre, montant, pourcentage
            )
        else:
            graphique_final = alt.layer(
                titre, montant, pourcentage
            )

        graphique_final = graphique_final.properties(
            height=270
        ).configure_view(
            stroke=None
        ).configure(
            background="transparent"
        )

        with st.container(border=True):

            st.altair_chart(
                graphique_final,
                use_container_width=True
            )

            st.markdown(f"""
            <div style="
                display:flex;
                align-items:center;
                justify-content:space-between;
                padding:16px 4px;
                border-bottom:1px solid #E2E8F0;
                gap:12px;
            ">
                <div>
                    <span style="color:#059669;">●</span>
                    <strong>Factures retrouvées</strong>
                    <br>
                    <small style="color:#64748B;">
                        {part_facturee:.1f} % du montant total
                    </small>
                </div>
                <strong style="
                    color:#059669;
                    font-size:19px;
                ">
                    {euro(montant_facture)}
                </strong>
            </div>

            <div style="
                display:flex;
                align-items:center;
                justify-content:space-between;
                padding:16px 4px;
                gap:12px;
            ">
                <div>
                    <span style="color:#F59E0B;">●</span>
                    <strong>Prestations à vérifier</strong>
                    <br>
                    <small style="color:#64748B;">
                        {part_anomalies:.1f} % du montant total
                    </small>
                </div>
                <strong style="
                    color:#B7791F;
                    font-size:19px;
                ">
                    {euro(montant_anomalies)}
                </strong>
            </div>
            """, unsafe_allow_html=True)


    with droite:
        st.subheader("Performance administrative")
        st.metric("Taux de rapprochement", f"{taux:.1f} %")
        st.progress(taux / 100)

        if len(anomalies):
            st.warning(
                f"{len(anomalies)} dossier(s) necessitent une verification."
            )
        else:
            st.success("Toutes les references ont ete rapprochees.")

    st.subheader("Dossiers prioritaires")
    afficher_tableau(anomalies)

# CONTROLE DETAILLE
elif page == "Controle de facturation":

    st.title("Controle de facturation")
    st.caption("Rapprochement des interventions et des factures.")

    recherche = st.text_input(
        "Rechercher un client ou une reference"
    )

    filtre = st.selectbox(
        "Statut",
        ["Tous", "Facture retrouvee", "A verifier"]
    )

    resultat = data.copy()

    if filtre != "Tous":
        resultat = resultat[resultat["statut"] == filtre]

    if recherche:
        masque = (
            resultat["client"].astype(str).str.contains(
                recherche, case=False, regex=False
            )
            | resultat["reference"].str.contains(
                recherche, case=False, regex=False
            )
        )
        resultat = resultat[masque]

    afficher_tableau(resultat)

# IMPORT
elif page == "Importer des donnees":

    st.title("Centre d'importation")
    st.write("Formats acceptes : CSV et Excel.")

    st.subheader("Interventions")
    st.dataframe(interventions, use_container_width=True)

    st.subheader("Factures")
    st.dataframe(factures, use_container_width=True)

# RAPPORTS
elif page == "Rapports":

    st.title("Rapports administratifs")
    st.caption("Exportez les resultats de votre controle.")

    st.metric("Montant a verifier", euro(montant_anomalies))

    afficher_tableau(anomalies)

    st.download_button(
        "Exporter le rapport CSV",
        anomalies.to_csv(index=False).encode("utf-8-sig"),
        "rapport_adminflow.csv",
        "text/csv",
        type="primary"
    )

st.divider()
st.caption(
    "AdminFlow 2026 | Prototype. "
    "Une correspondance de reference ne prouve pas "
    "qu'une prestation a ete integralement facturee ou payee."
)
