
import re
import requests
import streamlit as st

from archive_v8 import (
    AUTH, api, connexion, configuration, CloudError
)

# ==========================================
# ADMINFLOW V0.9.2 - SMART ONBOARDING
# ==========================================

STYLE = """
<style>
.af-auth-brand {
    text-align: center;
    font-size: 46px;
    font-weight: 850;
    letter-spacing: -3px;
    color: #14263D;
}
.af-auth-brand span {
    color: #059669;
}
.af-auth-subtitle {
    text-align: center;
    font-size: 11px;
    letter-spacing: 3px;
    color: #64748B;
    margin-bottom: 25px;
}
.af-auth-title {
    text-align: center;
    color: #14263D;
    font-size: 24px;
    font-weight: 700;
}
.af-auth-description {
    text-align: center;
    color: #64748B;
    font-size: 14px;
    margin-bottom: 20px;
}
</style>
"""


def change_view(view):

    st.session_state["af_auth_view"] = view


def go(view):

    change_view(view)
    st.rerun()


def valid_email(email):

    return (
        len(email) <= 254
        and bool(re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            email
        ))
    )


def valid_password(password):

    return 12 <= len(password) <= 72 and (
        len(password.encode("utf-8")) <= 72
    )


def title(name, description):

    st.markdown(
        f'<div class="af-auth-title">{name}</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        f'<div class="af-auth-description">{description}</div>',
        unsafe_allow_html=True
    )


# ==========================================
# CREATION D'UN COMPTE
# ==========================================

def register(first, last, position, email, password, intent='create'):

    first = first.strip()
    last = last.strip()
    position = position.strip()
    email = email.strip().lower()

    if not first or not last:

        raise ValueError(
            "Renseignez votre prénom et votre nom."
        )

    if max(len(first), len(last), len(position)) > 100:

        raise ValueError(
            "Les champs sont trop longs."
        )

    if not valid_email(email):

        raise ValueError(
            "Adresse e-mail invalide."
        )

    if not valid_password(password):

        raise ValueError(
            "Choisissez un mot de passe de 12 caractères minimum."
        )

    # Métadonnées de profil uniquement.
    # Aucun rôle informatique n'est attribué ici.

    result = api(
        "POST",
        "/auth/v1/signup",
        body={
            "email": email,
            "password": password,
            "data": {
                "first_name": first,
                "last_name": last,
                "position": position,
                "af_create_company": intent == "create",
                "af_join_company": intent == "join"
            }
        },
        authenticated=False
    )

    if isinstance(result, dict) and result.get("access_token"):

        revoke_temporary_session(result)

        raise CloudError(
            "La confirmation e-mail doit être activée "
            "dans Supabase avant les inscriptions."
        )

    st.session_state["af_pending_email"] = email


# ==========================================
# SESSIONS TEMPORAIRES
# ==========================================

def token_request(method, path, token, body=None):

    config = configuration()

    if not config or not token:

        raise CloudError(
            "Session de vérification indisponible."
        )

    url, key = config

    try:

        response = requests.request(
            method,
            url + path,
            headers={
                "apikey": key,
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json"
            },
            json=body,
            timeout=(8, 25),
            allow_redirects=False
        )

    except requests.RequestException:

        raise CloudError(
            "Connexion au service impossible."
        )

    if not 200 <= response.status_code < 300:

        raise CloudError(
            "Opération refusée ou session expirée."
        )


def revoke_temporary_session(result):

    token = (result or {}).get("access_token")

    if token:

        try:

            token_request(
                "POST",
                "/auth/v1/logout?scope=local",
                token
            )

        except CloudError:

            pass


def verify_code(email, code, purpose):

    email = email.strip().lower()
    code = code.strip()

    if not valid_email(email):

        raise ValueError("Adresse e-mail invalide.")

    if not re.fullmatch(r"[0-9]{6,10}", code):

        raise ValueError("Code de vérification invalide.")

    if purpose not in ("email", "recovery"):

        raise ValueError("Vérification invalide.")

    result = api(
        "POST",
        "/auth/v1/verify",
        body={
            "email": email,
            "token": code,
            "type": purpose
        },
        authenticated=False
    )

    if not isinstance(result, dict) or not result.get("access_token"):

        raise CloudError(
            "La vérification n'a pas été confirmée."
        )

    return result


# ==========================================
# PAGE DE CONNEXION
# ==========================================

def login_form():

    title(
        "Bienvenue sur AdminFlow",
        "Votre gestion administrative, simplifiée."
    )

    with st.form("af92_login", clear_on_submit=True):

        email = st.text_input("Adresse e-mail")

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

        try:

            connexion(email.strip(), password)
            st.rerun()

        except CloudError:

            st.error(
                "Connexion impossible. Vérifiez vos "
                "identifiants et la confirmation de votre e-mail."
            )

    st.button(
        "Mot de passe oublié ?",
        on_click=change_view,
        args=("recover",),
        use_container_width=True
    )

    st.divider()

    st.caption("Vous découvrez AdminFlow ?")

    st.button(
        "Créer un compte",
        icon=":material/person_add:",
        on_click=change_view,
        args=("signup",),
        use_container_width=True
    )

    st.button(
        "J'ai déjà reçu un code de confirmation",
        on_click=change_view,
        args=("confirm",),
        use_container_width=True
    )


# ==========================================
# FORMULAIRE D'INSCRIPTION
# ==========================================

def signup_form():

    st.caption("ÉTAPE 1 SUR 3")

    st.progress(33)

    title(
        "Créez votre compte",
        "Commencez par vos informations personnelles."
    )

    with st.form("af92_signup", clear_on_submit=True):

        intent = st.radio(
            "Comment souhaitez-vous utiliser AdminFlow ?",
            ["create", "join"],
            format_func=lambda k: (
                "Créer mon entreprise"
                if k == "create"
                else "Rejoindre une entreprise existante"
            )
        )

        c1, c2 = st.columns(2)

        first = c1.text_input("Prénom", max_chars=100)
        last = c2.text_input("Nom", max_chars=100)

        position = st.text_input(
            "Fonction professionnelle",
            placeholder="Ex. Responsable administratif",
            max_chars=100
        )

        email = st.text_input(
            "Adresse e-mail",
            placeholder="vous@entreprise.fr"
        )

        st.caption(
            "Une adresse professionnelle est recommandée."
        )

        password = st.text_input(
            "Mot de passe",
            type="password",
            help="12 caractères minimum"
        )

        confirm = st.text_input(
            "Confirmer le mot de passe",
            type="password"
        )

        submit = st.form_submit_button(
            "Créer mon compte",
            type="primary",
            use_container_width=True
        )

    if submit:

        try:

            if password != confirm:

                raise ValueError(
                    "Les mots de passe ne correspondent pas."
                )

            register(
                first,
                last,
                position,
                email,
                password,
                intent
            )

            go("confirm")

        except (ValueError, CloudError) as error:

            st.error(str(error))

    st.caption(
        "Confirmez votre adresse e-mail, puis "
        "créez ou rejoignez votre entreprise."
    )

    st.button(
        "Retour à la connexion",
        on_click=change_view,
        args=("login",),
        use_container_width=True
    )


# ==========================================
# CONFIRMATION DE L'ADRESSE E-MAIL
# ==========================================

def confirmation_form():

    st.caption("ÉTAPE 2 SUR 3")
    st.progress(66)

    title(
        "Confirmez votre adresse e-mail",
        "Saisissez le code reçu dans votre messagerie."
    )

    with st.form("af92_confirm"):

        email = st.text_input(
            "Adresse e-mail",
            value=st.session_state.get(
                "af_pending_email", ""
            )
        )

        code = st.text_input(
            "Code de confirmation",
            max_chars=10
        )

        submit = st.form_submit_button(
            "Confirmer mon adresse",
            type="primary",
            use_container_width=True
        )

        resend = st.form_submit_button(
            "Renvoyer le code de confirmation",
            use_container_width=True
        )

    if submit:

        try:

            result = verify_code(email, code, "email")

            revoke_temporary_session(result)

            st.session_state.pop("af_pending_email", None)

            st.session_state["af_auth_flash"] = (
                "Adresse confirmée. Connectez-vous "
                "pour accéder à votre espace."
            )

            go("login")

        except (CloudError, ValueError):

            st.error(
                "Code invalide ou expiré."
            )

    if resend:

        if valid_email(email.strip()):

            try:

                api(
                    "POST",
                    "/auth/v1/resend",
                    body={
                        "email": email.strip().lower(),
                        "type": "signup"
                    },
                    authenticated=False
                )

                st.success(
                    "Si une confirmation est nécessaire, "
                    "un nouveau code sera envoyé."
                )

            except CloudError:

                st.warning(
                    "Envoi indisponible. Réessayez plus tard."
                )

        else:

            st.warning("Saisissez votre adresse e-mail.")

    st.button(
        "Retour à la connexion",
        on_click=change_view,
        args=("login",),
        use_container_width=True
    )


# ==========================================
# MOT DE PASSE OUBLIE
# ==========================================

def recovery_form():

    title(
        "Mot de passe oublié ?",
        "Recevez un code pour sécuriser votre compte."
    )

    with st.form("af92_recover", clear_on_submit=True):

        email = st.text_input("Votre adresse e-mail")

        submit = st.form_submit_button(
            "Envoyer un code",
            type="primary",
            use_container_width=True
        )

    if submit:

        email = email.strip().lower()

        if not valid_email(email):

            st.error("Adresse e-mail invalide.")

        else:

            try:

                api(
                    "POST",
                    "/auth/v1/recover",
                    body={"email": email},
                    authenticated=False
                )

            except CloudError:

                pass

            st.session_state["af_pending_email"] = email

            go("reset")

    st.button(
        "J'ai déjà un code de récupération",
        on_click=change_view,
        args=("reset",),
        use_container_width=True
    )

    st.button(
        "Retour à la connexion",
        on_click=change_view,
        args=("login",),
        use_container_width=True
    )


def reset_form():

    title(
        "Nouveau mot de passe",
        "Si votre compte est éligible, un code vous a été envoyé."
    )

    with st.form("af92_reset", clear_on_submit=True):

        email = st.text_input(
            "Adresse e-mail",
            value=st.session_state.get(
                "af_pending_email", ""
            )
        )

        code = st.text_input(
            "Code de récupération",
            max_chars=10,
            type="password"
        )

        password = st.text_input(
            "Nouveau mot de passe",
            type="password"
        )

        confirm = st.text_input(
            "Confirmer le mot de passe",
            type="password"
        )

        submit = st.form_submit_button(
            "Modifier mon mot de passe",
            type="primary",
            use_container_width=True
        )

    if submit:

        result = None
        success = False

        try:

            if not valid_password(password):

                raise ValueError(
                    "12 caractères minimum sont requis."
                )

            if password != confirm:

                raise ValueError(
                    "Les mots de passe ne correspondent pas."
                )

            result = verify_code(
                email, code, "recovery"
            )

            token_request(
                "PUT",
                "/auth/v1/user",
                result["access_token"],
                body={"password": password}
            )

            success = True

        except (CloudError, ValueError) as error:

            st.error(str(error))

        finally:

            if result:

                revoke_temporary_session(result)

        if success:

            st.session_state.pop(
                "af_pending_email", None
            )

            st.session_state["af_auth_flash"] = (
                "Mot de passe modifié. Reconnectez-vous."
            )

            go("login")

    st.button(
        "Demander un nouveau code",
        on_click=change_view,
        args=("recover",),
        use_container_width=True
    )

    st.button(
        "Retour à la connexion",
        on_click=change_view,
        args=("login",),
        use_container_width=True
    )


# ==========================================
# INTERFACE AUTHENTIFICATION
# ==========================================

def afficher_auth():

    st.markdown(
        STYLE,
        unsafe_allow_html=True
    )

    left, center, right = st.columns([1, 2, 1])

    with center:

        st.markdown("""
<div class="af-auth-brand">admin<span>flow.</span></div>
<div class="af-auth-subtitle">BUSINESS AUTOMATION</div>
""", unsafe_allow_html=True)

        if not configuration():

            st.error("Supabase n'est pas configuré.")
            return

        if "af_auth_flash" in st.session_state:

            st.success(
                st.session_state.pop("af_auth_flash")
            )

        view = st.session_state.get(
            "af_auth_view", "login"
        )

        pages = {
            "login": login_form,
            "signup": signup_form,
            "confirm": confirmation_form,
            "recover": recovery_form,
            "reset": reset_form
        }

        with st.container(border=True):

            pages.get(view, login_form)()

        st.caption(
            "AdminFlow • Espace de démonstration"
        )


# ==========================================
# PREMIERE CREATION D'ENTREPRISE
# ==========================================

def first_company(organizations):

    from enterprise_v9 import (
        user,
        create_organization,
        switch_workspace,
        logout
    )

    account = user()

    profile = account.get("profile", {})

    if (
        profile.get("af_join_company")
        and not organizations
        and not st.session_state.get("af93_skip_join")
    ):

        from invitations_v93 import join_form

        st.title("Bienvenue dans votre équipe")
        st.caption("ÉTAPE 3 SUR 3")
        st.progress(100)

        join_form()

        if st.button("Passer pour le moment"):

            st.session_state["af93_skip_join"] = True
            st.rerun()

        if st.button(
            "Se déconnecter",
            key="af93_join_logout"
        ):

            logout()

        st.stop()

    if not profile.get("af_create_company"):

        return

    if organizations:

        return

    st.markdown("""
    <div class="hero">
        <p>ADMINFLOW / SMART ONBOARDING</p>
        <h1>Créons votre entreprise.</h1>
        <p>Votre espace de travail vous attend.</p>
    </div>
    """, unsafe_allow_html=True)

    st.caption("ÉTAPE 3 SUR 3")
    st.progress(100)

    first = profile.get("first_name", "")

    st.write(f"Bienvenue {first} !")

    with st.container(border=True):

        with st.form("af92_first_company"):

            name = st.text_input(
                "Nom de votre entreprise",
                max_chars=120
            )

            st.caption(
                "Vous deviendrez administrateur de cet espace."
            )

            submit = st.form_submit_button(
                "Créer mon entreprise",
                type="primary",
                use_container_width=True
            )

        if submit:

            try:

                org = create_organization(name)

                org["role"] = "owner"

                switch_workspace(org)

            except CloudError as error:

                st.error(str(error))

    st.caption(
        "Vous pourrez inviter vos collaborateurs "
        "depuis Mon entreprise."
    )

    if st.button(
        "Se déconnecter",
        key="af92_first_logout"
    ):

        logout()

    st.stop()


# ==========================================
# MODIFICATION DU PROFIL
# ==========================================

def edit_profile():

    account = st.session_state.get(AUTH, {})

    profile = account.get("profile", {})

    with st.form("af92_profile"):

        a, b = st.columns(2)

        first = a.text_input(
            "Prénom",
            value=str(profile.get("first_name") or ""),
            max_chars=100
        )

        last = b.text_input(
            "Nom",
            value=str(profile.get("last_name") or ""),
            max_chars=100
        )

        position = st.text_input(
            "Fonction professionnelle",
            value=str(profile.get("position") or ""),
            max_chars=100
        )

        st.caption(
            "La fonction professionnelle ne modifie "
            "pas vos permissions AdminFlow."
        )

        save = st.form_submit_button(
            "Enregistrer mon profil"
        )

    if save:

        if not first.strip() or not last.strip():

            st.warning("Renseignez votre prénom et votre nom.")
            return

        fields = {
            "first_name": first.strip(),
            "last_name": last.strip(),
            "position": position.strip()
        }

        try:

            api(
                "PUT",
                "/auth/v1/user",
                body={"data": fields}
            )

            account["profile"] = {
                **profile,
                **fields
            }

            st.session_state[AUTH] = account

            st.rerun()

        except CloudError as error:

            st.error(str(error))
