import streamlit as st
import pandas as pd
import re
import hashlib
import math

from io import BytesIO
from pypdf import PdfReader
from ocr_engine import extraire_document

from classification_v104 import (
    TYPES,
    enrich_document,
    alerts,
    suggested_folder,
    safe_csv_cell
)


def extraire_texte(contenu):
    reader = PdfReader(BytesIO(contenu))

    if reader.is_encrypted:
        raise ValueError("PDF protégé par mot de passe.")

    if len(reader.pages) > 50:
        raise ValueError("Limite de 50 pages par document.")

    return "\n".join(
        page.extract_text() or ""
        for page in reader.pages
    )


def rechercher(texte, expression):
    resultat = re.search(expression, texte, re.I | re.M)
    return resultat.group(1).strip() if resultat else ""


def analyser_document(nom, texte):
    type_document = "À identifier"

    if re.search(r"^\s*facture\b", texte, re.I | re.M):
        type_document = "Facture"

    elif re.search(
        r"bon d.intervention|rapport d.intervention",
        texte,
        re.I
    ):
        type_document = "Intervention"

    reference = rechercher(
        texte,
        r"^[ \t]*(?:référence intervention|"
        r"reference intervention|réf\.? intervention|"
        r"intervention n[°ºo])"
        r"[ \t]*[:#]?[ \t]*([A-Z0-9][A-Z0-9/_-]*)"
    )

    client = rechercher(
        texte,
        r"^[ \t]*(?:client|raison sociale)"
        r"[ \t]*:[ \t]*([^\r\n]+)"
    )

    montant_brut = rechercher(
        texte,
        r"^[ \t]*(?:total HT|montant HT)"
        r"[ \t]*:?[ \t]*([0-9][0-9 .,  ]*)"
    )

    montant = None

    if montant_brut:
        valeur = re.sub(r"\s+", "", montant_brut)

        if "," in valeur:
            valeur = valeur.replace(".", "").replace(",", ".")

        try:
            candidat = float(valeur)

            if (
                math.isfinite(candidat)
                and candidat >= 0
                and round(candidat, 2) == candidat
            ):
                montant = candidat

        except ValueError:
            pass

    return {
        "document": nom,
        "numero_facture": rechercher(
            texte,
            r"^[ \t]*facture[ \t]*(?:n[°ºo]\.?[ \t]*)?:[ \t]*([A-Z0-9][A-Z0-9/_-]*)"
        ) if type_document == "Facture" else "",
        "type": type_document,
        "reference": reference,
        "client": client,
        "montant": montant
    }


def afficher_documents():

    st.markdown("""
    <div class="hero">
        <p>ADMINFLOW / DOCUMENT CENTER</p>
        <h1>Vos documents, sans ressaisie.</h1>
        <p>Importez, analysez et vérifiez vos documents
        administratifs depuis un espace unique.</p>
    </div>
    """, unsafe_allow_html=True)

    st.caption(
        "Prototype documentaire • Utilisez uniquement "
        "des documents fictifs ou anonymisés."
    )

    with st.container(border=True):

        st.subheader("Importer des documents")

        fichiers = st.file_uploader(
            "Factures, devis, contrats et autres documents",
            type=["pdf", "jpg", "jpeg", "png"],
            accept_multiple_files=True,
            key="pdf_upload",
            help="PDF, JPG, JPEG, PNG. 5 documents maximum."
        )


    # IMPORT MESSAGERIE V06

    from mail_v6 import fichiers_importes

    documents_mail = fichiers_importes()

    if documents_mail:

        st.success(
            f"{len(documents_mail)} document(s) "
            "disponible(s) depuis la messagerie."
        )

        source_document = st.radio(
            "Source des documents",
            ["Messagerie", "Import manuel"],
            horizontal=True,
            key="v6_source_document"
        )

        if source_document == "Messagerie":

            fichiers = documents_mail

    forcer_ocr = st.toggle(
        "Forcer la reconnaissance OCR des PDF",
        value=False,
        help="Utile si un PDF contient des images et du texte."
    )

    st.caption(
        "Reconnaissance français / anglais. "
        "Les scans sont détectés automatiquement."
    )

    if not fichiers:
        st.session_state.pop("adminflow_ocr_cache", None)
        a, b, c = st.columns(3)
        a.metric("Documents importés", 0)
        b.metric("Documents analysés", 0)
        c.metric("À vérifier", 0)

        st.info("Ajoutez vos premiers documents PDF.")
        return

    if len(fichiers) > 5:
        st.error("Importez 5 documents maximum à la fois.")
        return

    resultats = []
    textes = []
    erreurs = []
    empreintes = []
    vus = set()

    ancien_cache = st.session_state.get(
        "adminflow_ocr_cache", {}
    )
    nouveau_cache = {}

    with st.spinner("Analyse des documents en cours..."):

        for fichier in fichiers:

            contenu = fichier.getvalue()

            if len(contenu) > 10 * 1024 * 1024:
                erreurs.append(f"{fichier.name} : fichier trop volumineux.")
                continue

            empreinte = hashlib.sha256(contenu).hexdigest()

            if empreinte in vus:
                erreurs.append(f"{fichier.name} : doublon ignoré.")
                continue

            vus.add(empreinte)

            try:
                cle = (
                    empreinte,
                    fichier.name.rsplit(".", 1)[-1].lower(),
                    forcer_ocr
                )

                if cle in ancien_cache:
                    texte, methode = ancien_cache[cle]
                else:
                    texte, methode = extraire_document(
                        fichier.name,
                        contenu,
                        forcer_ocr
                    )

                nouveau_cache[cle] = (texte, methode)

                if not texte.strip():
                    erreurs.append(
                        f"{fichier.name} : aucun texte détecté. "
                        "Un traitement OCR sera nécessaire."
                    )
                    continue

                analyse = analyser_document(
                    fichier.name, texte
                )
                analyse.update(
                    enrich_document(fichier.name, texte)
                )

                if analyse["type"] == "Facture":

                    if not analyse["numero_facture"]:

                        analyse["numero_facture"] = (
                            analyse["numero_document"]
                        )

                else:

                    analyse["numero_facture"] = ""

                analyse["lecture"] = methode
                resultats.append(analyse)

                textes.append((fichier.name, texte))
                empreintes.append(empreinte)

            except ValueError as e:
                erreurs.append(f"{fichier.name} : {e}")

            except Exception:
                erreurs.append(
                    f"{fichier.name} : lecture impossible. Vérifiez le format et le moteur OCR."
                )

    st.session_state["adminflow_ocr_cache"] = nouveau_cache

    c1, c2, c3 = st.columns(3)

    c1.metric("Documents importés", len(fichiers))
    c2.metric("Documents analysés", len(resultats))
    c3.metric("À vérifier", len(resultats))

    for erreur in erreurs:
        st.warning(erreur)

    if not resultats:
        return

    st.divider()

    st.subheader("Résultats de l'extraction")

    st.caption(
        "Vérifiez et corrigez les informations directement "
        "dans le tableau avant de les exporter."
    )

    df = pd.DataFrame(resultats)
    for column in (
        "montant", "tva", "total_ttc", "montant_du"
    ):

        df[column] = pd.to_numeric(
            df[column], errors="coerce"
        ).astype(float)

    identifiant = hashlib.sha256(
        ("|".join(empreintes) + str(forcer_ocr)).encode()
    ).hexdigest()

    resultat = st.data_editor(
        df,
        hide_index=True,
        use_container_width=True,
        disabled=[
            "document",
            "lecture",
            "indice_initial"
        ],
        key=f"document_editor_{identifiant}",
        column_config={
            "lecture": st.column_config.TextColumn(
                "Mode de lecture"
            ),
            "document": st.column_config.TextColumn(
                "Document source"
            ),
            "type": st.column_config.SelectboxColumn(
                "Type de document",
                options=TYPES,
                required=True
            ),
            "reference": st.column_config.TextColumn(
                "Référence intervention"
            ),
            "client": st.column_config.TextColumn(
                "Entreprise cliente"
            ),
            "montant": st.column_config.NumberColumn(
                "Montant HT",
                format="%.2f"
            ),
            "tva": st.column_config.NumberColumn(
                "TVA", format="%.2f"
            ),
            "total_ttc": st.column_config.NumberColumn(
                "Total TTC", format="%.2f"
            ),
            "montant_du": st.column_config.NumberColumn(
                "Montant dû", format="%.2f"
            ),
            "numero_document": "N° document",
            "numero_facture": "N° facture",
            "emetteur": "Émetteur / fournisseur",
            "date_document": "Date (AAAA-MM-JJ)",
            "echeance": "Échéance (AAAA-MM-JJ)",
            "validite": "Validité (AAAA-MM-JJ)",
            "devise": "Devise",
            "indice_initial": "Indice initial"
        }
    )

    with st.expander("Consulter le texte extrait des documents"):

        for nom, texte in textes:
            st.write(nom)
            st.text(texte[:30000])
            st.divider()

    st.divider()

    st.subheader("Classement intelligent")

    st.caption(
        "Vérifiez les types et les informations "
        "dans le tableau précédent. Les classements "
        "sont des suggestions, pas des déplacements "
        "automatiques de fichiers."
    )

    from personal_v98 import today

    catalogue = resultat[
        resultat["type"] != "Ignorer"
    ].copy().fillna("")

    if not catalogue.empty:

        catalogue["classement"] = (
            catalogue["type"].map(suggested_folder)
        )

        catalogue["alertes"] = [

            alerts(row, today())

            for row in catalogue.to_dict("records")

        ]

        unknown = int(
            catalogue["type"].eq("À identifier").sum()
        )

        flagged = int(
            catalogue["alertes"].ne("").sum()
        )

        x, y, z = st.columns(3)

        x.metric(
            "Documents identifiés",
            len(catalogue) - unknown
        )

        y.metric("À identifier", unknown)

        z.metric("Avec signalement", flagged)

        st.dataframe(

            catalogue[[
                "document",
                "type",
                "emetteur",
                "date_document",
                "echeance",
                "validite",
                "classement",
                "alertes"
            ]],

            hide_index=True,

            use_container_width=True

        )

        for row in catalogue.to_dict("records"):

            if row["alertes"]:

                st.warning(
                    row["document"]
                    + " : "
                    + row["alertes"]
                )

        st.caption(
            "Une échéance dépassée ne prouve pas "
            "qu'une facture est impayée."
        )

        safe = catalogue.apply(
            lambda column: column.map(safe_csv_cell)
        )

        payload = safe.to_csv(
            index=False
        ).encode("utf-8-sig")

        catalogue_id = hashlib.sha256(
            payload
        ).hexdigest()

        reviewed = st.checkbox(

            "J'ai vérifié le catalogue documentaire.",

            key="af104_review_" + catalogue_id

        )

        st.download_button(

            "Exporter le catalogue documentaire",

            data=payload,

            file_name="catalogue_adminflow.csv",

            mime="text/csv",

            disabled=not reviewed,

            use_container_width=True

        )

    st.divider()

    st.subheader(
        "Exports spécifiques au contrôle de facturation"
    )

    st.caption(
        "Seules les factures et interventions "
        "sont concernées par ces exports."
    )

    donnees = resultat[
        resultat["type"].isin([
            "Facture", "Intervention"
        ])
    ].copy()

    for colonne in ["reference", "client"]:
        donnees[colonne] = (
            donnees[colonne].fillna("").astype(str).str.strip()
        )

    interventions = donnees[
        donnees["type"] == "Intervention"
    ]

    factures = donnees[
        donnees["type"] == "Facture"
    ]

    if donnees.empty:
        st.info("Aucun document sélectionné pour l'export.")
        return

    if (
        donnees["montant"].dropna().lt(0).any()
    ):

        st.warning(
            "Montant négatif incompatible avec "
            "le contrôle de facturation existant."
        )

        return

    if not donnees["devise"].isin(
        ["EUR", "Non précisée"]
    ).all():

        st.warning(
            "Le contrôle existant utilise des euros. "
            "Vérifiez les devises avant export."
        )

        return

    st.caption(
        "Confirmez que les montants exportés "
        "sont exprimés en euros."
    )

    if (donnees["reference"] == "").any():
        st.warning("Renseignez toutes les références d'intervention.")
        return

    if (
        interventions["client"].eq("").any()
        or interventions["montant"].isna().any()
    ):
        st.warning(
            "Chaque intervention doit avoir un client "
            "et un montant HT."
        )
        return

    if interventions["reference"].duplicated().any():
        st.warning("Des références d'intervention sont en double.")
        return

    for colonne in ["reference", "client"]:
        if donnees[colonne].str.match(r"^[=+\-@\t\r\n]").any():
            st.warning("Caractère initial incompatible avec l'export CSV.")
            return

    export_id = hashlib.sha256(
        donnees.to_csv(index=False).encode()
    ).hexdigest()

    confirmation = st.checkbox(
        "Je confirme avoir vérifié les informations extraites.",
        key=f"validation_{export_id}"
    )

    if not confirmation:
        st.info("Validez les informations pour débloquer les exports.")
        return

    st.success(f"{len(donnees)} document(s) vérifié(s) manuellement.")

    a, b = st.columns(2)

    with a:

        if not interventions.empty:
            st.download_button(
                "Exporter les interventions",
                data=interventions[
                    ["reference", "client", "montant"]
                ].to_csv(index=False).encode("utf-8-sig"),
                file_name="interventions.csv",
                mime="text/csv",
                type="primary"
            )

    with b:

        if not factures.empty:
            st.download_button(
                "Exporter les factures",
                data=factures[
                    ["reference"]
                ].to_csv(index=False).encode("utf-8-sig"),
                file_name="factures.csv",
                mime="text/csv",
                type="primary"
            )

    st.caption(
        "Réimportez ces fichiers dans le module de contrôle "
        "de facturation. Une référence retrouvée ne prouve "
        "pas que le montant a été intégralement facturé."
    )

    # EXPORT V04

    from controle_v4 import csv_sur

    st.divider()

    st.subheader("Exports pour le contrôle avancé")

    st.caption(
        "Complétez les champs facturable, justificatif, "
        "paiement et échéance selon les informations réelles."
    )

    if not interventions.empty:

        v4_i = interventions[
            ["reference", "client", "montant"]
        ].copy()

        v4_i["facturable"] = ""
        v4_i["justificatif"] = ""

        st.download_button(
            "Interventions — V0.4",
            csv_sur(v4_i),
            "interventions_v4.csv",
            "text/csv",
            key="pdf_export_i_v4"
        )

    if not factures.empty:

        v4_f = factures[
            ["numero_facture", "reference", "montant"]
        ].copy()

        v4_f["numero_facture"] = (
            v4_f["numero_facture"]
            .fillna("")
            .astype(str)
            .str.strip()
        )

        if (
            v4_f["numero_facture"].eq("").any()
            or v4_f["montant"].isna().any()
        ):

            st.warning(
                "Renseignez le numéro et le montant HT "
                "de chaque facture, puis validez à nouveau."
            )

        else:

            v4_f["paiement"] = ""
            v4_f["echeance"] = ""

            st.download_button(
                "Factures — V0.4",
                csv_sur(v4_f),
                "factures_v4.csv",
                "text/csv",
                key="pdf_export_f_v4"
            )
