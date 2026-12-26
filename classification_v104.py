
import re
import math
import unicodedata

from datetime import date
from pathlib import Path


# ==========================================
# ADMINFLOW V0.10.4 - SMART CLASSIFICATION
# ==========================================

RULES = {

    "Avoir": r"avoir\b|credit note\b",

    "Relance de paiement": (
        r"relance\b|rappel de paiement\b|"
        r"mise en demeure\b|payment reminder\b"
    ),

    "Facture": r"facture\b|invoice\b",

    "Devis": r"devis\b|quotation\b|estimate\b",

    "Bon de commande": (
        r"bon de commande\b|purchase order\b"
    ),

    "Intervention": (
        r"bon d.intervention\b|"
        r"rapport d.intervention\b"
    ),

    "Contrat": (
        r"contrat\b|convention\b|agreement\b"
    ),

    "Attestation": (
        r"attestation\b|certificat\b|certificate\b"
    ),

    "Courrier administratif": (
        r"notification administrative\b|"
        r"courrier administratif\b|"
        r"avis d.imposition\b|"
        r"decision administrative\b"
    ),

    "Justificatif": (
        r"justificatif\b|preuve de paiement\b|"
        r"proof of payment\b"
    ),

    "Reçu": (
        r"recu\b|receipt\b|ticket de caisse\b"
    )

}


FOLDERS = {

    "Facture": "Comptabilité / Factures",

    "Avoir": "Comptabilité / Avoirs",

    "Devis": "Commercial / Devis",

    "Bon de commande": "Achats / Commandes",

    "Intervention": "Opérations / Interventions",

    "Contrat": "Juridique / Contrats",

    "Attestation": "Administratif / Attestations",

    "Relance de paiement": "Comptabilité / Relances",

    "Courrier administratif": "Administratif / Courriers",

    "Justificatif": "Administratif / Justificatifs",

    "Reçu": "Comptabilité / Reçus",

    "À identifier": "Documents à classer",

    "Ignorer": "Non classé"

}


TYPES = list(FOLDERS)


# ==========================================
# NORMALISATION
# ==========================================

def normalize(value):

    value = unicodedata.normalize(
        "NFKD", str(value)
    )

    return "".join(
        char for char in value
        if not unicodedata.combining(char)
    ).casefold()


# ==========================================
# CLASSIFICATION
# ==========================================

def classify(filename, text):

    lines = [

        normalize(line).strip()

        for line in text.splitlines()

        if line.strip()

    ][:18]

    matches = {

        kind

        for kind, pattern in RULES.items()

        if any(
            re.match(
                r"^(?:" + pattern + r")",
                line
            )
            for line in lines
        )

    }

    if len(matches) == 1:

        return next(iter(matches)), "En-tête détecté"

    if len(matches) > 1:

        return "À identifier", "En-têtes contradictoires"

    name = normalize(Path(filename).stem)

    name = re.sub(r"[_-]+", " ", name)

    matches = {

        kind

        for kind, pattern in RULES.items()

        if re.search(pattern, name)

    }

    if len(matches) == 1:

        return next(iter(matches)), "Nom du fichier"

    return "À identifier", "Indices insuffisants"


# ==========================================
# EXTRACTION DES CHAMPS
# ==========================================

def unique(values, empty=""):

    values = list(dict.fromkeys(
        value for value in values
        if value is not None and value != ""
    ))

    return values[0] if len(values) == 1 else empty


def field(text, labels):

    return unique([

        value.strip()[:240]

        for value in re.findall(

            r"^[ \t]*(?:" + labels
            + r")[ \t]*:[ \t]*([^\r\n]+)",

            text,

            re.I | re.M

        )

    ])


# ==========================================
# EXTRACTION DES DATES
# ==========================================

def parse_date(value):

    value = str(value).strip()

    for pattern in (

        r"(\d{4})-(\d{2})-(\d{2})",

        r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})"

    ):

        match = re.fullmatch(pattern, value)

        if not match:
            continue

        try:

            numbers = list(map(int, match.groups()))

            if pattern.startswith(r"(\d{4})"):

                year, month, day = numbers

            else:

                day, month, year = numbers

            return date(year, month, day).isoformat()

        except ValueError:

            return ""

    return ""


def extract_date(text, labels):

    values = re.findall(

        r"^[ \t]*(?:" + labels + r")"
        r"[ \t]*:?[ \t]*"
        r"(\d{4}-\d{2}-\d{2}|"
        r"\d{1,2}[./-]\d{1,2}[./-]\d{4})\b",

        text,

        re.I | re.M

    )

    return unique([
        parse_date(value)
        for value in values
    ])


# ==========================================
# EXTRACTION DES MONTANTS
# ==========================================

def parse_amount(value):

    value = re.sub(r"\s+", " ", value.strip())

    if " " in value:

        if not re.fullmatch(

            r"[+-]?\d{1,3}(?: \d{3})+"
            r"(?:[.,]\d{1,2})?",

            value

        ):

            return None

        value = value.replace(" ", "")

    if re.fullmatch(
        r"[+-]?\d+(?:[.,]\d{1,2})?",
        value
    ):

        value = value.replace(",", ".")

    elif re.fullmatch(

        r"[+-]?\d{1,3}(?:\.\d{3})+,\d{1,2}",

        value

    ):

        value = value.replace(".", "").replace(",", ".")

    elif re.fullmatch(

        r"[+-]?\d{1,3}(?:,\d{3})+\.\d{1,2}",

        value

    ):

        value = value.replace(",", "")

    else:

        return None

    try:

        result = float(value)

        if math.isfinite(result) and abs(result) <= 1e12:

            return result

    except ValueError:

        pass

    return None


def extract_amount(text, labels):

    # Correction de la lecture dans les colonnes PDF.
    boundary = r"(?:^[ \t]*(?:" + labels + r")[ \t]*:?|"
    boundary += r"(?:[ \t]{2,}|\t+|(?<=%)[ \t]+)(?:" + labels + r")[ \t]*:)"

    values = re.findall(
        boundary
        + r"[ \t]*([+-]?\d[\d., \t]*)"
        + r"[ \t]*(?:€|eur|usd|gbp|chf|[$£])?"
        + r"[ \t]*$",
        text,
        re.I | re.M
    )

    return unique(
        [parse_amount(value) for value in values],
        empty=None
    )


def detect_currency(text):

    currencies = set()

    for currency, pattern in {

        "EUR": r"€|\beur\b|\beuros?\b",

        "USD": r"\busd\b|\bus dollars?\b",

        "GBP": r"£|\bgbp\b",

        "CHF": r"\bchf\b"

    }.items():

        if re.search(pattern, text, re.I):

            currencies.add(currency)

    if len(currencies) > 1:

        return "À vérifier"

    if currencies:

        return next(iter(currencies))

    if "$" in text:

        return "À vérifier"

    return "Non précisée"


# ==========================================
# ANALYSE INTELLIGENTE
# ==========================================

def enrich_document(filename, text):

    kind, evidence = classify(filename, text)

    clean = normalize(text)

    number = field(

        text,

        r"numéro de document|numero de document|"
        r"référence document|"
        r"facture n[°ºo]|"
        r"devis n[°ºo]|"
        r"contrat n[°ºo]|"
        r"invoice number|document number"

    )

    return {

        "type": kind,

        "indice_initial": evidence,

        "numero_document": number,

        "emetteur": field(

            text,

            r"fournisseur|émetteur|emetteur|"
            r"expéditeur|expediteur|organisme|supplier"

        ),

        "date_document": extract_date(

            clean,

            r"date du document|date de facture|"
            r"date d.emission|invoice date|date"

        ),

        "echeance": extract_date(

            clean,

            r"date d.echeance|echeance|"
            r"date limite de paiement|"
            r"a payer avant le|due date"

        ),

        "validite": extract_date(

            clean,

            r"valable jusqu.au|valide jusqu.au|"
            r"date d.expiration|"
            r"date de fin|expiration date"

        ),

        "montant": extract_amount(

            clean,

            r"total ht|montant ht|"
            r"total hors taxes|subtotal"

        ),

        "tva": extract_amount(

            clean,

            r"total tva|montant tva|tva|vat"

        ),

        "total_ttc": extract_amount(

            clean,

            r"total ttc|montant ttc|"
            r"total toutes taxes comprises|"
            r"grand total"

        ),

        "montant_du": extract_amount(

            clean,

            r"net a payer|montant du|"
            r"reste a payer|amount due"

        ),

        "devise": detect_currency(clean)

    }


# ==========================================
# ALERTES ET SUGGESTIONS
# ==========================================

def number(value):

    try:

        value = float(value)

        return value if math.isfinite(value) else None

    except (ValueError, TypeError):

        return None


def alerts(row, today=None):

    today = today or date.today()

    notes = []

    kind = row.get("type")

    if kind == "À identifier":

        notes.append("Type à identifier")

    if kind == "Ignorer":

        return ""

    if kind == "Relance de paiement":

        notes.append("Relance à examiner")

    dates = {}

    for key in ("date_document", "echeance", "validite"):

        value = str(row.get(key) or "").strip()

        if not value:
            continue

        try:

            dates[key] = date.fromisoformat(value)

        except ValueError:

            notes.append(f"Date invalide : {key}")

    issued = dates.get("date_document")

    for key, label in (

        ("echeance", "Échéance"),

        ("validite", "Validité")

    ):

        deadline = dates.get(key)

        if not deadline:
            continue

        days = (deadline - today).days

        if issued and deadline < issued:

            notes.append(
                label + " antérieure au document"
            )

        if days < 0:

            notes.append(
                label + " dépassée, à vérifier"
            )

        elif days <= 7:

            notes.append(
                f"{label} dans {days} j"
            )

    ht = number(row.get("montant"))

    vat = number(row.get("tva"))

    ttc = number(row.get("total_ttc"))

    if kind == "Facture" and ht is None:
        notes.append("Montant HT à vérifier")

    if all(value is not None for value in (ht, vat, ttc)):

        if abs(ht + vat - ttc) > 0.02:

            notes.append("Écart HT + TVA / TTC")

    if kind == "Facture":

        if not str(row.get("numero_facture") or "").strip():

            notes.append("Numéro de facture à renseigner")

    if row.get("devise") == "À vérifier":

        notes.append("Devise à vérifier")

    return " · ".join(notes)


def suggested_folder(kind):

    return FOLDERS.get(
        kind, "Documents à classer"
    )


def safe_csv_cell(value):

    if isinstance(value, str):

        if value.lstrip().startswith(
            ("=", "+", "-", "@")
        ) or value.startswith(("\t", "\r", "\n")):

            return "'" + value

    return value

