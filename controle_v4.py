import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

import pandas as pd


# ==========================================
# ADMINFLOW V0.4 - FINANCIAL RISK CONTROL
# ==========================================

def normaliser(v):
    s = unicodedata.normalize(
        "NFKD", str(v).strip().lower()
    )
    return "".join(
        c for c in s
        if not unicodedata.combining(c)
    )


def centimes(v):
    s = re.sub(
        r"[\s€]", "", str(v)
    ).replace(",", ".")

    if not re.fullmatch(r"\d+(?:\.\d{1,2})?", s):
        raise ValueError(
            f"Montant HT invalide : {v!r}. Avoirs exclus."
        )

    return int(Decimal(s) * 100)


def euros(c):
    return (
        f"{c / 100:,.2f}"
        .replace(",", " ")
        .replace(".", ",") + " €"
    )


def date_lue(v):

    s = str(v).strip()

    if not s:
        return None

    for fmt in (
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%Y-%m-%d %H:%M:%S"
    ):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass

    return None


def preparer(df, champs):

    df = df.copy().fillna("").astype(str)

    df.columns = [
        normaliser(c) for c in df.columns
    ]

    if df.columns.duplicated().any():
        raise ValueError("Noms de colonnes en double.")

    if not set(champs).issubset(df.columns):
        raise ValueError(
            "Colonnes requises : " + ", ".join(champs)
        )

    for c in champs:

        if df[c].str.strip().eq("").any():
            raise ValueError(
                f"Valeur manquante dans la colonne {c}."
            )

    for c in ("reference", "numero_facture"):

        if c in df:
            df[c] = df[c].str.strip().str.upper()

    df["centimes"] = df["montant"].map(centimes)

    return df.to_dict("records")


# ==========================================
# MOTEUR D'ANALYSE
# ==========================================

def analyser(interventions, factures, aujourd_hui=None):

    aujourd_hui = aujourd_hui or date.today()

    I = preparer(
        interventions,
        ["reference", "client", "montant"]
    )

    F = preparer(
        factures,
        ["numero_facture", "reference", "montant"]
    )

    anomalies = []
    manque = 0

    def alerte(
        type_,
        ref,
        client,
        detail,
        montant=None,
        priorite="À vérifier"
    ):

        anomalies.append({
            "Priorité": priorite,
            "Anomalie": type_,
            "Référence": ref,
            "Client": client,
            "Détail": detail,
            "Montant concerné HT (€)": (
                None if montant is None else montant / 100
            )
        })

    refs = Counter(
        i["reference"] for i in I
    )

    numeros = Counter(
        f["numero_facture"] for f in F
    )

    groupes = defaultdict(list)

    bloques = set()

    clients = {
        i["reference"]: i["client"] for i in I
    }

    # INTERVENTIONS EN DOUBLE

    for ref, n in refs.items():

        if n > 1:

            bloques.add(ref)

            alerte(
                "Intervention en double",
                ref,
                clients[ref],
                f"{n} lignes. Rapprochement suspendu."
            )

    for f in F:
        groupes[f["reference"]].append(f)

    # FACTURES EN DOUBLE

    for num, n in numeros.items():

        if n > 1:

            doublons = [
                f for f in F
                if f["numero_facture"] == num
            ]

            for ref in sorted({
                f["reference"] for f in doublons
            }):

                bloques.add(ref)

                alerte(
                    "Numéro de facture répété",
                    ref,
                    clients.get(ref, ""),
                    f"{num} : {n} lignes. "
                    "Doublon ou facture groupée à contrôler."
                )

    # FACTURES SANS INTERVENTION
    # ET INCOHERENCES CLIENTS

    for f in F:

        ref = f["reference"]

        if numeros[f["numero_facture"]] > 1:
            continue

        if ref not in refs:

            alerte(
                "Facture sans intervention",
                ref,
                f.get("client", ""),
                f["numero_facture"]
                + " : référence absente des interventions.",
                f["centimes"]
            )

        elif (
            f.get("client", "").strip()
            and normaliser(f["client"])
            != normaliser(clients[ref])
        ):

            bloques.add(ref)

            alerte(
                "Client incohérent",
                ref,
                clients[ref],
                f["numero_facture"]
                + " : noms différents."
            )

        # RETARDS DE PAIEMENT

        paiement = normaliser(
            f.get("paiement", "")
        )

        echeance = date_lue(
            f.get("echeance", "")
        )

        if paiement in (
            "impaye", "impayee", "partiel"
        ):

            if echeance is None:

                alerte(
                    "Échéance inconnue",
                    ref,
                    clients.get(ref, ""),
                    f["numero_facture"]
                    + " : date manquante ou invalide."
                )

            elif echeance < aujourd_hui:

                retard = (
                    aujourd_hui - echeance
                ).days

                alerte(
                    "Paiement en retard déclaré",
                    ref,
                    clients.get(ref, ""),
                    f"{f['numero_facture']} : "
                    f"{retard} jour(s). "
                    "Solde restant non calculé.",
                    priorite="Prioritaire"
                )

    # CONTROLE DES INTERVENTIONS

    for i in I:

        ref = i["reference"]
        client = i["client"]
        attendu = i["centimes"]

        if ref in bloques:
            continue

        if normaliser(
            i.get("justificatif", "")
        ) == "manquant":

            alerte(
                "Justificatif manquant",
                ref,
                client,
                "Document requis déclaré manquant."
            )

        eligible = normaliser(
            i.get("facturable", "")
        )

        if eligible == "non":
            continue

        if eligible != "oui":

            alerte(
                "Facturabilité à confirmer",
                ref,
                client,
                "Confirmer que la prestation est "
                "terminée et facturable."
            )

            continue

        retrouve = sum(
            f["centimes"] for f in groupes[ref]
        )

        ecart = attendu - retrouve

        # SOUS-FACTURATION

        if ecart > 0:

            manque += ecart

            alerte(
                "Prestation sans facture"
                if not groupes[ref]
                else "Facturation partielle possible",
                ref,
                client,
                "Montant attendu moins factures retrouvées.",
                ecart,
                "Prioritaire"
            )

        # SURFACTURATION POTENTIELLE

        elif ecart < 0:

            alerte(
                "Écart de facturation",
                ref,
                client,
                "Montant facturé supérieur "
                "au montant attendu.",
                -ecart
            )

    colonnes = [
        "Priorité",
        "Anomalie",
        "Référence",
        "Client",
        "Détail",
        "Montant concerné HT (€)"
    ]

    return pd.DataFrame(
        anomalies,
        columns=colonnes
    ), manque


# ==========================================
# DONNEES DE DEMONSTRATION
# ==========================================

def demonstration():

    d = (
        date.today() - timedelta(days=12)
    ).isoformat()

    I = pd.DataFrame([

        ["INT001", "Martin Industrie",
         1800, "oui", "present"],

        ["INT002", "Horizon Services",
         2450, "oui", "present"],

        ["INT003", "Alpha Maintenance",
         890, "oui", "present"],

        ["INT004", "Groupe Victor",
         3200, "oui", "present"],

        ["INT005", "Technibat",
         650, "oui", "manquant"],

        ["INT006", "Nova Energie",
         4100, "oui", "present"]

    ], columns=[
        "reference",
        "client",
        "montant",
        "facturable",
        "justificatif"
    ])

    F = pd.DataFrame([

        ["FAC001", "INT001", 1800, "payee", d],

        ["FAC003", "INT003", 890, "impayee", d],

        ["FAC004", "INT004", 2000, "payee", d],

        ["FAC006", "INT006", 4100, "payee", d],

        ["FAC006", "INT006", 4100, "payee", d],

        ["FAC999", "INT999", 500, "", ""]

    ], columns=[
        "numero_facture",
        "reference",
        "montant",
        "paiement",
        "echeance"
    ])

    return I, F


def lire(f):

    if f.name.lower().endswith(".xlsx"):

        return pd.read_excel(
            f,
            dtype=str,
            keep_default_na=False
        )

    return pd.read_csv(
        f,
        sep=None,
        engine="python",
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig"
    )


def csv_sur(df):

    df = df.copy()

    for c in df.select_dtypes(
        include=["object", "string"]
    ):

        df[c] = df[c].map(
            lambda v: "'" + v
            if isinstance(v, str) and (
                v.lstrip().startswith(
                    ("=", "+", "-", "@")
                )
                or v.startswith(("\t", "\r", "\n"))
            )
            else v
        )

    return df.to_csv(
        index=False,
        sep=";"
    ).encode("utf-8-sig")


# ==========================================
# INTERFACE STREAMLIT
# ==========================================

def afficher_controle_v4():

    import streamlit as st
    import altair as alt

    st.markdown("""
    <div class="hero">
        <p>ADMINFLOW / RISK CONTROL</p>
        <h1>Gardez le contrôle de vos finances.</h1>
        <p>
            Identifiez les écarts de facturation,
            les dossiers incomplets et les risques
            administratifs.
        </p>
    </div>
    """, unsafe_allow_html=True)

    st.caption(
        "Financial Risk Control • V0.4 • "
        "Données fictives ou anonymisées uniquement."
    )

    I, F = demonstration()

    mode = st.radio(
        "Source des données",
        ["Démonstration", "Mes fichiers"]
        + (
            ["Archive restaurée"]
            if "af8_restored_control" in st.session_state
            else []
        ),
        horizontal=True,
        key="v4_source"
    )

    with st.expander(
        "Formats et modèles de fichiers",
        expanded=mode == "Mes fichiers"
    ):

        st.write(
            "Montants HT en euros. Une référence par "
            "intervention et par facture. "
            "Les avoirs et factures groupées "
            "sont hors périmètre."
        )

        st.caption(
            "Interventions : reference, client, montant. "
            "Champs facultatifs : facturable (oui/non), "
            "justificatif (present/manquant)."
        )

        st.caption(
            "Factures : numero_facture, reference, montant. "
            "Champs facultatifs : client, paiement "
            "(payee/impayee/partiel), echeance (AAAA-MM-JJ)."
        )

        a, b = st.columns(2)

        a.download_button(
            "Modèle interventions",
            csv_sur(I),
            "interventions_v4.csv",
            "text/csv"
        )

        b.download_button(
            "Modèle factures",
            csv_sur(F),
            "factures_v4.csv",
            "text/csv"
        )

    if mode == "Mes fichiers":

        a, b = st.columns(2)

        fi = a.file_uploader(
            "Interventions",
            type=["csv", "xlsx"],
            key="v4_i"
        )

        ff = b.file_uploader(
            "Factures",
            type=["csv", "xlsx"],
            key="v4_f"
        )

        if fi is None or ff is None:

            st.info(
                "Importez les deux fichiers "
                "pour lancer le contrôle."
            )

            return

        if not st.checkbox(
            "Je confirme que les deux exports couvrent "
            "les mêmes prestations et toutes les "
            "factures associées.",
            key="v4_perimetre"
        ):

            st.info(
                "Vérifiez le périmètre des exports."
            )

            return

        try:

            I, F = lire(fi), lire(ff)

        except Exception:

            st.error(
                "Lecture impossible. Vérifiez le format "
                "et l'encodage UTF-8."
            )

            return

    if mode == "Archive restaurée":

        from archive_v8 import unpack_frame

        restored = st.session_state["af8_restored_control"]

        I = unpack_frame(restored["interventions"])
        F = unpack_frame(restored["factures"])

        st.caption(
            "Archive restaurée. Contrôle recalculé."
        )

    try:

        if len(I) > 5000 or len(F) > 5000:
            raise ValueError(
                "Limite : 5 000 lignes par fichier."
            )

        rapport, manque = analyser(I, F)

    except (ValueError, KeyError) as e:

        st.error(f"Contrôle interrompu : {e}")

        return

    # INDICATEURS FINANCIERS

    a, b, c = st.columns(3)

    a.metric(
        "Écart HT positif à vérifier",
        euros(manque)
    )

    b.metric(
        "Alertes prioritaires",
        int(
            (rapport["Priorité"] == "Prioritaire").sum()
        )
    )

    c.metric(
        "Alertes totales",
        len(rapport)
    )

    st.caption(
        "Montant calculé sur les prestations déclarées "
        "facturables et non ambiguës. "
        "Il ne représente pas une créance certaine. "
        "Les retards sont contrôlés uniquement lorsque "
        "le statut du paiement est renseigné."
    )

    st.divider()


    # TRANSMISSION V05

    if st.button(
        "Transmettre au centre opérationnel",
        type="primary",
        key="transmission_v05"
    ):

        from archive_v8 import sauvegarde_finance

        sauvegarde_finance(I, F, rapport)

        st.session_state["adminflow_v5_rapport"] = {
            "rapport": rapport.copy(),
            "mode": mode
        }

        st.success(
            "Rapport transmis. Ouvrez le menu "
            "Centre opérationnel."
        )

    if rapport.empty:

        st.success(
            "Aucune anomalie détectée "
            "par les règles disponibles."
        )

        return

    # GRAPHIQUE MODERNE

    with st.container(border=True):

        st.subheader("Répartition des alertes")

        st.caption(
            "Analyse des risques administratifs détectés."
        )

        stats = (
            rapport["Anomalie"]
            .value_counts()
            .rename_axis("Type")
            .reset_index(name="Nombre")
        )

        chart = alt.Chart(stats).mark_bar(
            cornerRadiusEnd=6,
            color="#059669"
        ).encode(

            x=alt.X(
                "Nombre:Q",
                title=None,
                axis=alt.Axis(tickMinStep=1)
            ),

            y=alt.Y(
                "Type:N",
                sort="-x",
                title=None
            ),

            tooltip=[
                alt.Tooltip("Type:N", title="Anomalie"),
                alt.Tooltip("Nombre:Q", title="Nombre")
            ]

        ).properties(
            height=max(170, 35 * len(stats))
        )

        chart = (
            chart.configure_view(stroke=None)
            .configure_axis(
                grid=False,
                labelLimit=260
            )
        )

        st.altair_chart(
            chart,
            use_container_width=True
        )

    # TABLEAU DES ALERTES

    st.subheader("Dossiers à traiter")

    a, b = st.columns(2)

    choix = a.selectbox(
        "Niveau de priorité",
        ["Toutes", "Prioritaire", "À vérifier"],
        key="v4_priorite"
    )

    recherche = b.text_input(
        "Rechercher un client, une référence ou une anomalie",
        key="v4_recherche"
    )

    vue = rapport.copy()

    if choix != "Toutes":

        vue = vue[
            vue["Priorité"] == choix
        ]

    if recherche:

        masque = vue[
            ["Client", "Référence", "Anomalie"]
        ].apply(
            lambda s: s.str.contains(
                recherche,
                case=False,
                regex=False
            )
        ).any(axis=1)

        vue = vue[masque]

    st.dataframe(
        vue,
        hide_index=True,
        use_container_width=True,
        column_config={
            "Montant concerné HT (€)":
                st.column_config.NumberColumn(
                    "Montant concerné HT",
                    format="%.2f €"
                )
        }
    )

    st.divider()

    st.download_button(
        "Exporter le rapport complet",
        csv_sur(rapport),
        "adminflow_controle_v4.csv",
        "text/csv",
        type="primary"
    )

    st.caption(
        "Les montants des différentes alertes "
        "ne sont pas additionnables. "
        "Contrôle en lecture seule : "
        "aucune facture ni relance créée."
    )

