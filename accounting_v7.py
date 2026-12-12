import os
import time
import json
import hashlib
from decimal import Decimal, InvalidOperation

import requests
import pandas as pd
import streamlit as st
import altair as alt

from controle_v4 import csv_sur


# ==========================================
# ADMINFLOW V0.7 - ACCOUNTING CONNECT
# ==========================================

API_URL = (
    "https://app.pennylane.com"
    "/api/external/v2/customer_invoices"
)

MAX_PAGES = 10
PAGE_SIZE = 100

ACTIVE_STATUSES = {
    "paid",
    "partially_paid",
    "upcoming",
    "late"
}

EXCLUDED_STATUSES = {
    "draft",
    "proforma",
    "estimate_pending",
    "estimate_accepted",
    "estimate_denied",
    "estimate_invoiced",
    "shipping_order",
    "purchasing_order"
}


class AccountingError(Exception):
    pass


def text(value):

    if value is None:
        return ""

    return str(value).strip()


def money(value):

    try:

        number = Decimal(
            text(value)
            .replace(" ", "")
            .replace("\u202f", "")
            .replace(",", ".")
        )

    except InvalidOperation:

        raise AccountingError(
            "Montant invalide ou manquant."
        )

    if not number.is_finite():

        raise AccountingError(
            "Montant non valide."
        )

    if number != number.quantize(
        Decimal("0.01")
    ):

        raise AccountingError(
            "Montant avec plus de deux décimales."
        )

    return number


def euros(value):

    return (
        f"{value:,.2f}"
        .replace(",", " ")
        .replace(".", ",") + " €"
    )


# ==========================================
# CONNECTEUR PENNYLANE
# ==========================================

def fetch_pennylane(token):

    invoices = []
    cursor = None
    seen = set()

    for page in range(MAX_PAGES):

        params = {
            "limit": PAGE_SIZE,
            "sort": "-id",
            "include_invoices_created_from_ledger_entries":
                "true"
        }

        if cursor:
            params["cursor"] = cursor

        try:

            response = requests.get(
                API_URL,
                headers={
                    "Authorization": "Bearer " + token,
                    "Accept": "application/json"
                },
                params=params,
                timeout=(8, 30),
                allow_redirects=False
            )

        except requests.RequestException:

            raise AccountingError(
                "Connexion à Pennylane impossible."
            )

        if response.status_code == 401:

            raise AccountingError(
                "Jeton invalide ou expiré."
            )

        if response.status_code == 403:

            raise AccountingError(
                "Accès refusé. Vérifiez les permissions "
                "et l'abonnement Pennylane."
            )

        if response.status_code == 429:

            raise AccountingError(
                "Quota API atteint. "
                "Réessayez ultérieurement."
            )

        if response.status_code != 200:

            raise AccountingError(
                f"Erreur Pennylane : "
                f"HTTP {response.status_code}"
            )

        try:

            data = response.json()

        except ValueError:

            raise AccountingError(
                "Réponse API illisible."
            )

        items = data.get("items")

        if not isinstance(items, list):

            raise AccountingError(
                "Format de réponse inattendu."
            )

        for invoice in items:

            invoice_id = text(
                invoice.get("id")
            )

            if not invoice_id or invoice_id in seen:

                raise AccountingError(
                    "Identifiant manquant ou répété. "
                    "Synchronisation interrompue."
                )

            seen.add(invoice_id)
            invoices.append(invoice)

        if data.get("has_more") is False:

            return invoices

        next_cursor = data.get("next_cursor")

        if (
            data.get("has_more") is not True
            or not next_cursor
            or next_cursor == cursor
        ):

            raise AccountingError(
                "Pagination invalide. "
                "Import incomplet."
            )

        cursor = next_cursor

        time.sleep(0.25)

    raise AccountingError(
        "Plus de 1 000 factures disponibles. "
        "Import interrompu pour éviter un contrôle "
        "sur des données incomplètes."
    )


# ==========================================
# NORMALISATION DES FACTURES
# ==========================================

def normalise_invoices(invoices):

    rows = []
    blocked = []
    excluded = 0

    for invoice in invoices:

        number = text(
            invoice.get("invoice_number")
        )

        status = text(
            invoice.get("status")
        ).lower()

        currency = text(
            invoice.get("currency")
        ).upper()

        if (
            invoice.get("draft") is True
            or status in EXCLUDED_STATUSES
        ):

            excluded += 1
            continue

        if (
            status not in ACTIVE_STATUSES
            or currency != "EUR"
            or not number
        ):

            blocked.append(
                number or "Facture sans numéro"
            )

            continue

        try:

            amount = money(
                invoice.get(
                    "currency_amount_before_tax"
                )
            )

            total_ttc = money(
                invoice.get("currency_amount")
            )

            if amount < 0 or total_ttc < 0:
                raise AccountingError("Avoir détecté.")

            remaining = invoice.get(
                "remaining_amount_with_tax"
            )

            balance = (
                money(remaining)
                if text(remaining)
                else None
            )

            if balance is not None:

                if balance < 0 or balance > total_ttc:

                    raise AccountingError(
                        "Solde incohérent."
                    )

            if (
                status == "paid"
                and balance not in (None, Decimal("0"))
            ):

                raise AccountingError(
                    "Statut de paiement incohérent."
                )

        except AccountingError:

            blocked.append(number)
            continue

        payment = {
            "paid": "payee",
            "partially_paid": "partiel",
            "upcoming": "impayee",
            "late": "impayee"
        }[status]

        rows.append({

            "numero_facture": number,

            # La référence d'intervention doit être
            # confirmée par l'utilisateur.

            "reference": text(
                invoice.get("reference_intervention")
            ),

            "montant": format(amount, ".2f"),

            "montant_ttc": format(
                total_ttc, ".2f"
            ),

            "solde_ttc": (
                format(balance, ".2f")
                if balance is not None
                else ""
            ),

            "date": text(invoice.get("date")),

            "echeance": text(
                invoice.get("deadline")
            ),

            "paiement": payment,

            "statut_source": status
        })

    columns = [
        "numero_facture",
        "reference",
        "montant",
        "montant_ttc",
        "solde_ttc",
        "date",
        "echeance",
        "paiement",
        "statut_source"
    ]

    return (
        pd.DataFrame(rows, columns=columns),
        blocked,
        excluded
    )


# ==========================================
# DONNEES FICTIVES
# ==========================================

def demonstration_v7():

    from datetime import date, timedelta

    today = date.today()

    old = (
        today - timedelta(days=12)
    ).isoformat()

    future = (
        today + timedelta(days=20)
    ).isoformat()

    data = [

        ("FAC001", "INT001",
         "1800.00", "2160.00",
         "0.00", "paid", old),

        ("FAC003", "INT003",
         "890.00", "1068.00",
         "1068.00", "late", old),

        ("FAC004", "INT004",
         "2000.00", "2400.00",
         "2400.00", "upcoming", future)

    ]

    return [{

        "invoice_number": n,

        "reference_intervention": ref,

        "currency": "EUR",

        "currency_amount_before_tax": ht,

        "currency_amount": ttc,

        "remaining_amount_with_tax": balance,

        "status": status,

        "draft": False,

        "date": today.isoformat(),

        "deadline": deadline

    } for n, ref, ht, ttc, balance, status, deadline
      in data]


# ==========================================
# CONNECTEUR EXCEL / CSV
# ==========================================

def lire_export(fichier):

    if fichier.size > 5 * 1024 * 1024:

        raise AccountingError(
            "Fichier limité à 5 Mo."
        )

    try:

        if fichier.name.lower().endswith(".xlsx"):

            df = pd.read_excel(
                fichier,
                dtype=str,
                keep_default_na=False
            )

        else:

            df = pd.read_csv(
                fichier,
                sep=None,
                engine="python",
                dtype=str,
                keep_default_na=False,
                encoding="utf-8-sig"
            )

    except Exception:

        raise AccountingError(
            "Impossible de lire le fichier."
        )

    df.columns = (
        df.columns.str.strip().str.lower()
    )

    if df.columns.duplicated().any():

        raise AccountingError(
            "Colonnes en double."
        )

    if len(df) > 5000:

        raise AccountingError(
            "Limite de 5 000 lignes."
        )

    required = {
        "invoice_number",
        "currency",
        "currency_amount_before_tax",
        "currency_amount",
        "status"
    }

    if not required.issubset(df.columns):

        raise AccountingError(
            "Adaptez les colonnes de votre export "
            "au modèle AdminFlow."
        )

    return df.to_dict("records")


# ==========================================
# VALIDATION AVANT EXPORT
# ==========================================

def preparer_export(df):

    result = df.copy()

    for col in [
        "numero_facture",
        "reference"
    ]:

        result[col] = (
            result[col].fillna("")
            .astype(str)
            .str.strip()
        )

        if result[col].eq("").any():

            raise AccountingError(
                f"Champ manquant : {col}"
            )

        if result[col].str.match(
            r"^[=+\-@\t\r\n]"
        ).any():

            raise AccountingError(
                "Caractère initial incompatible "
                "avec l'export."
            )

    if (
        result["numero_facture"]
        .str.upper()
        .duplicated()
        .any()
    ):

        raise AccountingError(
            "Numéros de facture répétés. "
            "Vérifiez les doublons."
        )

    return result[[
        "numero_facture",
        "reference",
        "montant",
        "paiement",
        "echeance"
    ]]


# ==========================================
# INTERFACE STREAMLIT
# ==========================================

def afficher_accounting_v7():

    st.markdown("""
    <div class="hero">
        <p>ADMINFLOW / ACCOUNTING CONNECT</p>
        <h1>Tous vos logiciels. Un seul espace.</h1>
        <p>
            Connectez vos données de facturation
            et simplifiez vos contrôles financiers.
        </p>
    </div>
    """, unsafe_allow_html=True)

    st.caption(
        "Accounting Connect • V0.7 • Lecture seule"
    )

    # CARTES DES CONNECTEURS

    logiciels = [
        ("Pennylane", "API V2"),
        ("Sellsy", "Import Excel / CSV"),
        ("Odoo", "Import Excel / CSV"),
        ("Universel", "Sage, EBP et autres")
    ]

    cols = st.columns(4)

    for col, (nom, description) in zip(
        cols, logiciels
    ):

        with col:

            with st.container(border=True):

                st.subheader(nom)
                st.caption(description)

    st.divider()

    source = st.radio(
        "Source des données",
        [
            "Démonstration",
            "Pennylane API",
            "Import universel"
        ],
        horizontal=True,
        key="v7_source"
    )

    invoices = None

    # MODE DEMONSTRATION

    if source == "Démonstration":

        invoices = demonstration_v7()

        st.info(
            "Mode démonstration : données fictives."
        )

    # MODE API

    elif source == "Pennylane API":

        st.subheader("Connexion Pennylane")

        st.link_button(
            "Documentation officielle",
            "https://pennylane.readme.io/"
            "reference/getcustomerinvoices"
        )

        enabled = (
            os.environ.get(
                "ADMINFLOW_ENABLE_LIVE"
            ) == "1"
        )

        token = os.environ.get(
            "ADMINFLOW_PENNYLANE_TOKEN", ""
        ).strip()

        from enterprise_v9 import live_connections_allowed

        if (
            not enabled
            or not token
            or not live_connections_allowed()
        ):

            st.warning(
                "Connexion désactivée. "
                "Les tests API doivent être "
                "effectués dans un Codespace privé."
            )

            st.info(
                "Configurez un jeton Entreprise "
                "customer_invoices:readonly "
                "dans l'environnement privé."
            )

            return

        st.caption(
            "Accès de développement. "
            "Utilisez uniquement une sandbox."
        )

        token_id = hashlib.sha256(
            token.encode()
        ).hexdigest()

        stored = st.session_state.get(
            "v7_pennylane"
        )

        if stored and stored["token_id"] != token_id:

            st.session_state.pop(
                "v7_pennylane", None
            )

        a, b = st.columns(2)

        sync = a.button(
            "Synchroniser les factures",
            type="primary"
        )

        clear = b.button(
            "Effacer les données importées"
        )

        if clear:

            st.session_state.pop(
                "v7_pennylane", None
            )

        if sync:

            st.session_state.pop(
                "v7_pennylane", None
            )

            try:

                with st.spinner(
                    "Connexion à Pennylane..."
                ):

                    raw = fetch_pennylane(token)

                    # Conserver uniquement les champs
                    # utiles au contrôle.

                    allowed = {
                        "invoice_number",
                        "currency",
                        "currency_amount_before_tax",
                        "currency_amount",
                        "remaining_amount_with_tax",
                        "status",
                        "draft",
                        "date",
                        "deadline"
                    }

                    raw = [
                        {
                            k: v
                            for k, v in invoice.items()
                            if k in allowed
                        }
                        for invoice in raw
                    ]

                st.session_state[
                    "v7_pennylane"
                ] = {
                    "token_id": token_id,
                    "invoices": raw
                }

                st.success(
                    f"{len(raw)} document(s) récupéré(s)."
                )

            except AccountingError as error:

                st.error(str(error))

        stored = st.session_state.get(
            "v7_pennylane"
        )

        if stored:

            invoices = stored["invoices"]

    # MODE IMPORT UNIVERSEL

    else:

        st.subheader("Connecteur universel")

        st.write(
            "Exportez les factures depuis votre logiciel "
            "et adaptez les colonnes au modèle fourni."
        )

        template = pd.DataFrame(
            demonstration_v7()
        )

        st.download_button(
            "Télécharger le modèle universel",
            csv_sur(template),
            "modele_accounting_v7.csv",
            "text/csv"
        )

        with st.expander(
            "Correspondance des colonnes"
        ):

            st.markdown("""
            - `invoice_number` : numéro de facture
            - `reference_intervention` : référence métier
            - `currency` : EUR
            - `currency_amount_before_tax` : montant HT
            - `currency_amount` : montant TTC
            - `remaining_amount_with_tax` : solde TTC
            - `date` : date de facture
            - `deadline` : échéance
            - `status` : statut source

            Statuts compatibles :
            `paid`, `partially_paid`, `upcoming`,
            `late`, `draft`, `credit_note`.

            Les avoirs et documents atypiques
            bloquent l'export financier.
            """)

        fichier = st.file_uploader(
            "Importer un export comptable",
            type=["xlsx", "csv"],
            key="v7_upload"
        )

        if fichier is not None:

            try:

                invoices = lire_export(fichier)

            except AccountingError as error:

                st.error(str(error))
                return

    if invoices is None:

        st.info(
            "Importez ou synchronisez vos données."
        )

        return

    try:

        df, blocked, excluded = normalise_invoices(
            invoices
        )

    except AccountingError as error:

        st.error(str(error))
        return

    # ======================================
    # TABLEAU DE BORD FINANCIER
    # ======================================

    total_ht = sum(
        (money(v) for v in df["montant"]),
        Decimal("0")
    )

    paid = df[
        df["paiement"] == "payee"
    ]

    late = df[
        df["statut_source"] == "late"
    ]

    a, b, c, d = st.columns(4)

    a.metric("Factures analysables", len(df))
    b.metric("Total HT", euros(total_ht))
    c.metric("Factures payées", len(paid))
    d.metric("Retards déclarés", len(late))

    st.caption(
        "Indicateurs calculés sur les factures "
        "compatibles avec le prototype."
    )

    if excluded:

        st.info(
            f"{excluded} brouillon(s), devis ou "
            "document(s) non facturable(s) ignoré(s)."
        )

    if blocked:

        st.warning(
            f"{len(blocked)} document(s) hors périmètre : "
            "avoirs, devises, statuts ou montants atypiques. "
            "L'export financier est bloqué."
        )

        with st.expander(
            "Consulter les documents bloquants"
        ):

            for numero in blocked[:100]:

                st.text(numero)

    if df.empty:

        st.info("Aucune facture analysable.")
        return

    # ======================================
    # GRAPHIQUE EN ANNEAU
    # ======================================

    labels = {
        "paid": "Payée",
        "partially_paid": "Paiement partiel",
        "upcoming": "À payer",
        "late": "En retard"
    }

    stats = (
        df["statut_source"]
        .map(labels)
        .value_counts()
        .rename_axis("Statut")
        .reset_index(name="Nombre")
    )

    chart = alt.Chart(stats).mark_arc(
        innerRadius=65,
        outerRadius=100,
        cornerRadius=5,
        padAngle=0.035
    ).encode(

        theta=alt.Theta("Nombre:Q"),

        color=alt.Color(
            "Statut:N",
            scale=alt.Scale(
                domain=[
                    "Payée",
                    "Paiement partiel",
                    "À payer",
                    "En retard"
                ],
                range=[
                    "#059669",
                    "#3979B8",
                    "#94A3B8",
                    "#F59E0B"
                ]
            ),
            legend=alt.Legend(
                orient="bottom",
                title=None
            )
        ),

        tooltip=[
            "Statut:N",
            "Nombre:Q"
        ]

    ).properties(
        height=260
    )

    centre = alt.Chart(
        pd.DataFrame({
            "Nombre": [str(len(df))]
        })
    ).mark_text(
        fontSize=30,
        fontWeight="bold",
        color="#14263D"
    ).encode(
        text="Nombre:N"
    )

    gauche, droite = st.columns([1, 1])

    with gauche:

        with st.container(border=True):

            st.subheader(
                "État des règlements"
            )

            st.altair_chart(
                alt.layer(
                    chart, centre
                ).configure_view(
                    stroke=None
                ),
                use_container_width=True
            )

    with droite:

        with st.container(border=True):

            st.subheader(
                "Factures en retard"
            )

            balances = [
                money(v)
                for v in late["solde_ttc"]
                if text(v)
            ]

            st.metric(
                "Solde TTC connu",
                euros(
                    sum(
                        balances,
                        Decimal("0")
                    )
                )
            )

            st.caption(
                "Soldes déclarés par le logiciel source."
            )

            if len(balances) != len(late):

                st.warning(
                    "Certains soldes sont inconnus."
                )

            st.metric(
                "Factures avec retard déclaré",
                len(late)
            )

    # ======================================
    # RAPPROCHEMENT DES REFERENCES
    # ======================================

    st.divider()

    st.subheader(
        "Rapprochement des factures"
    )

    st.caption(
        "Complétez la référence d'intervention. "
        "Ne confondez pas cette référence "
        "avec le numéro de facture."
    )

    identifiant = hashlib.sha256(
        (
            source + df.to_csv(index=False)
        ).encode()
    ).hexdigest()

    edited = st.data_editor(
        df,
        hide_index=True,
        use_container_width=True,

        disabled=[
            col for col in df.columns
            if col != "reference"
        ],

        key="v7_editor_" + identifiant,

        column_config={

            "numero_facture":
                "Numéro de facture",

            "reference":
                "Référence intervention",

            "montant":
                "Montant HT (€)",

            "montant_ttc":
                "Montant TTC (€)",

            "solde_ttc":
                "Solde TTC (€)",

            "date":
                "Date",

            "echeance":
                "Échéance",

            "paiement":
                "Paiement",

            "statut_source":
                "Statut source"
        }
    )

    # ======================================
    # EXPORT VERS FINANCIAL RISK CONTROL
    # ======================================

    st.divider()

    with st.container(border=True):

        st.subheader(
            "Préparer le contrôle financier"
        )

        if blocked:

            st.warning(
                "Résolvez les documents hors "
                "périmètre avant le rapprochement."
            )

            return

        try:

            export = preparer_export(edited)

        except AccountingError as error:

            st.info(str(error))
            return

        confirmation_id = hashlib.sha256(
            export.to_csv(index=False).encode()
        ).hexdigest()

        confirm = st.checkbox(
            "Je confirme les références et le "
            "périmètre complet des factures, "
            "sans avoir ni facture groupée.",
            key="v7_confirm_" + confirmation_id
        )

        st.download_button(
            "Exporter vers le contrôle avancé",
            csv_sur(export),
            "factures_v7.csv",
            "text/csv",
            type="primary",
            disabled=not confirm,
            use_container_width=True
        )

        st.caption(
            "Importez ensuite ce fichier dans "
            "Contrôle avancé, avec les interventions "
            "correspondantes."
        )

    st.divider()

    st.caption(
        "AdminFlow V0.7 • Accès en lecture seule. "
        "Aucune modification dans le logiciel source. "
        "Les données sont conservées en session."
    )

