
import streamlit as st

from archive_v8 import AUTH, api, CloudError


# ==========================================
# ADMINFLOW V0.9.4 - INTERACTIVE ONBOARDING
# ==========================================

STYLE = """
<style>
.af-guide-label {
    color: #64748B;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.6px;
}
.af-guide-icon {
    width: 64px;
    height: 64px;
    background: #DDF2E9;
    color: #047857;
    border-radius: 17px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 32px;
    margin-bottom: 14px;
}
.af-guide-title {
    color: #14263D;
    font-size: 27px;
    font-weight: 750;
    margin-bottom: 12px;
}
.af-guide-text {
    color: #475569;
    font-size: 16px;
    line-height: 1.7;
}
.af-guide-tip {
    background: #F1F5F9;
    color: #334155;
    border-left: 3px solid #059669;
    border-radius: 8px;
    padding: 14px;
    margin-top: 20px;
}
</style>
"""


# ==========================================
# CONTEXTE ET PREFERENCES
# ==========================================

def current_role():

    from enterprise_v9 import context

    role = context().get("role", "personal")

    if role not in (
        "owner", "manager", "viewer", "personal"
    ):

        return "personal"

    return role


def account():

    return st.session_state.get(AUTH, {})


def profile():

    data = account().get("profile")

    return data if isinstance(data, dict) else {}


def preference_key(section):

    role = current_role()

    if role == "personal" and section in (
        "tour", "session_seen"
    ):

        return "af98_" + section + "_personal"

    return "af94_" + section + "_" + role


def save_preference(key, value):

    # Preferences personnelles uniquement.
    # Aucun droit d'accès ne dépend de ces données.

    try:

        result = api(
            "PUT",
            "/auth/v1/user",
            body={
                "data": {
                    key: value
                }
            }
        )

        if not isinstance(result, dict):

            raise CloudError(
                "Enregistrement non confirmé."
            )

        updated = result.get("user_metadata")

        if not isinstance(updated, dict):

            raise CloudError(
                "Profil non confirmé."
            )

        if updated.get(key) != value:

            raise CloudError(
                "Progression non confirmée."
            )

        user = dict(account())

        user["profile"] = updated

        st.session_state[AUTH] = user

        return True

    except CloudError as error:

        st.error(
            "Impossible d'enregistrer la progression : "
            + str(error)
        )

        return False


# ==========================================
# CONTENU DU GUIDE
# ==========================================

WELCOME = (
    "👋",
    "Bienvenue sur AdminFlow",
    "Découvrez votre espace de travail et les outils "
    "qui simplifient votre gestion administrative.",
    "Ce guide est facultatif. Vous pourrez le reprendre "
    "à tout moment depuis le menu Assistance."
)

WORKSPACE = (
    "🏢",
    "Votre espace actif",
    "Ce cartouche indique dans quel espace vous "
    "travaillez actuellement. Les sauvegardes "
    "seront enregistrées dans cet espace.",
    "L'espace personnel est privé. Dans un espace "
    "entreprise, les sauvegardes sont accessibles "
    "aux collaborateurs autorisés."
)

WORKSPACE_CHOICE = (
    "🔄",
    "Choisir votre espace de travail",
    "Sélectionnez Espace personnel pour travailler "
    "en privé ou choisissez votre entreprise pour "
    "partager vos sauvegardes avec votre équipe. "
    "Cliquez ensuite sur Changer d'espace.",
    "Sauvegardez votre travail avant de changer "
    "d'espace : les données temporaires sont "
    "effacées lors du changement. Le choix Démo "
    "ou Mes fichiers concerne uniquement la "
    "source des données."
)

TEAM = (
    "👥",
    "Invitez votre équipe",
    "Dans Mon entreprise, générez des invitations "
    "individuelles pour vos collaborateurs.",
    "Chaque invitation est liée à une adresse e-mail "
    "et à un rôle. Le code expire après 48 heures."
)

DASHBOARD = (
    "📊",
    "Votre tableau de bord",
    "La Vue d'ensemble présente vos indicateurs "
    "financiers et les anomalies détectées.",
    "Utilisez les données fictives de démonstration "
    "pour découvrir les fonctionnalités."
)

IMPORT = (
    "📥",
    "Importer des données",
    "Importez vos tableaux Excel ou CSV pour "
    "comparer les interventions et les factures.",
    "Téléchargez les modèles proposés par AdminFlow "
    "pour respecter le format attendu."
)

DOCUMENTS = (
    "📁",
    "Centre documentaire",
    "Importez des PDF ou des images. AdminFlow "
    "tente d'en extraire les informations utiles "
    "grâce à la lecture automatique et à l'OCR.",
    "Relisez les données extraites avant validation."
)

CONTROL = (
    "🛡️",
    "Contrôler votre facturation",
    "Le Contrôle avancé identifie les factures "
    "manquantes, les écarts et certaines anomalies "
    "administratives.",
    "Les résultats doivent être vérifiés avant "
    "toute décision financière."
)

OPERATIONS = (
    "📋",
    "Centre opérationnel",
    "Transformez les anomalies détectées en dossiers, "
    "attribuez un responsable et suivez leur résolution.",
    "Utilisez les priorités, les statuts "
    "et les notes de suivi."
)

CONNECTORS = (
    "🔗",
    "Connecter vos outils",
    "AdminFlow possède des modules de messagerie "
    "et de comptabilité.",
    "Les connexions réelles sécurisées sont encore "
    "en développement. N'entrez aucun jeton secret."
)

ARCHIVES = (
    "☁️",
    "Sauvegardes Cloud",
    "Conservez vos contrôles financiers et vos "
    "dossiers opérationnels dans vos archives.",
    "La sauvegarde est manuelle. Vérifiez "
    "toujours l'espace de travail actif."
)

READ_ARCHIVES = (
    "📖",
    "Consulter les archives",
    "Votre rôle Lecteur permet de consulter les "
    "archives partagées de votre entreprise.",
    "Vous ne pouvez pas créer ni supprimer "
    "les sauvegardes partagées."
)

PRIVACY = (
    "🔒",
    "Confidentialité",
    "Vos permissions déterminent les données "
    "auxquelles vous avez accès.",
    "Ne transmettez jamais votre mot de passe "
    "ou vos codes de vérification."
)

FINISH = (
    "✓",
    "Vous êtes prêt !",
    "Vous connaissez maintenant les principales "
    "fonctionnalités disponibles dans votre espace.",
    "Vous pouvez retrouver ce guide dans la "
    "rubrique Assistance."
)


def guide_steps():

    role = current_role()

    if role == "personal":

        return [

            WELCOME,

            WORKSPACE,

            WORKSPACE_CHOICE,

            (
                "📁",
                "Mes dossiers personnels",
                "Organisez vos documents, consignes et "
                "étapes de travail dans vos dossiers privés.",
                "Une échéance dépassée place automatiquement "
                "le dossier non terminé dans les urgences."
            ),

            (
                "📅",
                "Mon calendrier professionnel",
                "Retrouvez vos rendez-vous et les dates "
                "de travail et de remise de vos dossiers.",
                "Les échéances de dossiers apparaissent "
                "automatiquement dans le calendrier."
            ),

            (
                "💬",
                "Votre messagerie personnelle",
                "Échangez individuellement avec les "
                "membres de vos entreprises.",
                "Les conversations restent séparées "
                "par entreprise."
            ),

            (
                "🔔",
                "Mes notifications",
                "Retrouvez vos messages non lus et "
                "vos échéances importantes.",
                "Les alertes sont consultables "
                "dans votre espace personnel."
            ),

            PRIVACY,

            FINISH

        ]

    if role == "viewer":

        return [
            WELCOME,
            WORKSPACE,
            WORKSPACE_CHOICE,
            READ_ARCHIVES,
            PRIVACY,
            FINISH
        ]

    steps = [
        WELCOME,
        WORKSPACE,
        WORKSPACE_CHOICE
    ]

    if role == "owner":

        steps.append(TEAM)

    steps.extend([
        DASHBOARD,
        IMPORT,
        DOCUMENTS,
        CONTROL,
        OPERATIONS,
        CONNECTORS,
        ARCHIVES,
        PRIVACY,
        FINISH
    ])

    return steps


# ==========================================
# PROGRESSION DU GUIDE
# ==========================================

def tour_state():

    steps = guide_steps()

    value = profile().get(
        preference_key("tour"), {}
    )

    if not isinstance(value, dict):

        value = {}

    position = value.get("step", 0)

    if type(position) is not int:

        position = 0

    # Adapter les anciennes positions du guide
    # à l'insertion de la nouvelle étape.
    if value.get("revision") != 2 and position >= 2:

        position += 1

    position = max(
        0,
        min(position, len(steps) - 1)
    )

    status = value.get(
        "status", "in_progress"
    )

    if status not in (
        "in_progress", "completed", "skipped"
    ):

        status = "in_progress"

    return {
        "step": position,
        "status": status
    }


def save_tour(position, status):

    return save_preference(
        preference_key("tour"),
        {
            "step": position,
            "status": status,
            "revision": 2
        }
    )


def prepare_guide():

    marker = preference_key("session_seen")

    if st.session_state.get(marker):

        return

    st.session_state[marker] = True

    if tour_state()["status"] == "in_progress":

        if current_role() == "viewer":

            st.session_state[
                "af94_reader_page"
            ] = "guide"

        else:

            st.session_state[
                "af_ui_page"
            ] = "Guide de démarrage"


def leave_guide():

    if current_role() == "viewer":

        st.session_state[
            "af94_reader_page"
        ] = "archives"

    else:

        st.session_state[
            "af_ui_page"
        ] = (
            "Mes dossiers"
            if current_role() == "personal"
            else "Vue d'ensemble"
        )

    st.rerun()


# ==========================================
# CHECKLIST DE DEMARRAGE
# ==========================================

def checklist_items():

    from enterprise_v9 import context

    p = profile()

    workspace = context()

    role = current_role()

    completed_profile = bool(
        str(p.get("first_name") or "").strip()
        and str(p.get("last_name") or "").strip()
    )

    automatic = [
        (
            "profile",
            "Compléter votre profil",
            completed_profile
        ),
        (
            "company",
            "Créer ou rejoindre une entreprise",
            bool(workspace.get("id"))
        ),
        (
            "tour",
            "Terminer le guide de démarrage",
            tour_state()["status"] == "completed"
        )
    ]

    if role == "viewer":

        manual = [
            (
                "read",
                "Consulter une archive de votre entreprise"
            ),
            (
                "permissions",
                "Comprendre vos permissions"
            )
        ]

    else:

        manual = [
            (
                "demo",
                "Découvrir les données de démonstration"
            ),
            (
                "import",
                "Importer un premier fichier de test"
            ),
            (
                "control",
                "Effectuer un premier contrôle"
            ),
            (
                "operations",
                "Découvrir le Centre opérationnel"
            )
        ]

        if role == "owner":

            manual.append((
                "team",
                "Découvrir la gestion des invitations"
            ))

        from archive_v8 import lister_archives

        try:

            has_archive = bool(lister_archives())

        except CloudError:

            has_archive = None

        automatic.append((
            "archive",
            "Créer une première sauvegarde "
            "dans l'espace actif",
            has_archive
        ))

    return automatic, manual


def render_checklist(expanded=False):

    automatic, manual = checklist_items()

    key = preference_key("checklist")

    stored = profile().get(key, {})

    if not isinstance(stored, dict):

        stored = {}

    auto_done = sum(
        value is True
        for _, _, value in automatic
    )

    manual_done = sum(
        stored.get(k) is True
        for k, _ in manual
    )

    total = len(automatic) + len(manual)

    percentage = round(
        100 * (auto_done + manual_done) / total
    )

    with st.expander(
        f"Votre checklist de démarrage · {percentage} %",
        expanded=expanded
    ):

        st.progress(percentage)

        st.caption(
            "Vos étapes de découverte sont enregistrées "
            "dans votre profil."
        )

        st.markdown("#### Étapes détectées automatiquement")

        for _, label, value in automatic:

            if value is True:

                st.markdown("✅ " + label)

            elif value is None:

                st.caption(
                    "Non vérifié : " + label
                )

            else:

                st.markdown("◻ " + label)

        st.markdown("#### Vos étapes de découverte")

        with st.form(
            "af94_checklist_" + current_role()
        ):

            values = {}

            for k, label in manual:

                values[k] = st.checkbox(
                    label,
                    value=stored.get(k) is True,
                    key="af94_check_" + current_role() + "_" + k
                )

            submit = st.form_submit_button(
                "Enregistrer ma progression",
                use_container_width=True
            )

        if submit:

            if save_preference(key, values):

                st.rerun()

        st.caption(
            "Les étapes de découverte sont personnelles. "
            "L'état de l'entreprise et des archives "
            "dépend de votre espace actif."
        )


# ==========================================
# INTERFACE DU GUIDE
# ==========================================

def afficher_guide_v94():

    from html import escape

    st.markdown(
        STYLE,
        unsafe_allow_html=True
    )

    steps = guide_steps()

    state = tour_state()

    position = state["step"]

    status = state["status"]

    st.markdown("""
<div class="hero">
    <p>ADMINFLOW / GUIDE DE DÉMARRAGE</p>
    <h1>Découvrez votre nouvel espace.</h1>
    <p>Apprenez à utiliser AdminFlow à votre rythme.</p>
</div>
""", unsafe_allow_html=True)

    if status in ("completed", "skipped"):

        if status == "completed":

            st.success(
                "Vous avez terminé le guide de démarrage."
            )

        else:

            st.info(
                "Vous avez choisi de passer le guide. "
                "Vous pouvez le relancer à tout moment."
            )

        a, b = st.columns(2)

        if a.button(
            "Recommencer le guide",
            icon=":material/replay:",
            use_container_width=True
        ):

            if save_tour(0, "in_progress"):

                st.rerun()

        if b.button(
            "Retour à mon espace",
            type="primary",
            use_container_width=True
        ):

            leave_guide()

        return


    with st.container(key="af941_stage"):

        # PROGRESSION

        st.caption(
            f"ÉTAPE {position + 1} SUR {len(steps)}"
        )

        st.progress(
            (position + 1) / len(steps)
        )

        icon, title, description, tip = steps[position]

        from spotlight_v941 import render_card

        render_card(
            icon,
            title,
            description,
            tip
        )

        previous, skip, forward = st.columns([1, 1, 1])

        if previous.button(
            "Précédent",
            icon=":material/arrow_back:",
            disabled=position == 0,
            use_container_width=True
        ):

            if save_tour(
                position - 1, "in_progress"
            ):

                st.rerun()

        if skip.button(
            "Passer le guide",
            use_container_width=True
        ):

            if save_tour(position, "skipped"):

                leave_guide()

        final = position == len(steps) - 1

        if forward.button(
            "Terminer" if final else "Suivant",
            icon=(
                ":material/check:"
                if final
                else ":material/arrow_forward:"
            ),
            type="primary",
            use_container_width=True
        ):

            if final:

                if save_tour(
                    position, "completed"
                ):

                    leave_guide()

            else:

                if save_tour(
                    position + 1, "in_progress"
                ):

                    st.rerun()

        st.caption(
            "Votre progression est sauvegardée "
            "à chaque changement d'étape."
        )

        from spotlight_v941 import render_spotlight

        render_spotlight(title)




# ==========================================
# NAVIGATION SPECIALE LECTEURS
# ==========================================

def reader_navigation():

    prepare_guide()

    current = st.session_state.get(
        "af94_reader_page", "archives"
    )

    with st.sidebar:

        st.caption("CONSULTATION")

        if st.button(
            "Archives de l'entreprise",
            icon=":material/cloud:",
            key="af94_reader_archives",
            type=(
                "primary"
                if current == "archives"
                else "secondary"
            ),
            use_container_width=True
        ):

            st.session_state[
                "af94_reader_page"
            ] = "archives"

            st.rerun()

        st.caption("MON ESPACE")

        from collaboration_v97 import render_message_nav

        render_message_nav(
            current,
            reader=True,
            scope="groups"
        )

        st.caption("ENTREPRISE")

        if st.button(

            "Mon entreprise",

            icon=":material/apartment:",

            key="af99_reader_company",

            type=(
                "primary" if current == "company"
                else "secondary"
            ),

            use_container_width=True

        ):

            st.session_state[
                "af94_reader_page"
            ] = "company"

            st.rerun()

        st.caption("ASSISTANCE")

        if st.button(
            "Guide de démarrage",
            icon=":material/menu_book:",
            key="af94_reader_guide",
            type=(
                "primary"
                if current == "guide"
                else "secondary"
            ),
            use_container_width=True
        ):

            st.session_state[
                "af94_reader_page"
            ] = "guide"

            st.rerun()

    return current == "guide"

