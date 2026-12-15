
import re
from html import escape
import streamlit as st

STYLE = """
<style>
[data-testid="stSidebar"] {
    background: #F8FAFC;
    border-right: 1px solid #E2E8F0;
}
.af-brand {
    font-size: 32px;
    font-weight: 850;
    letter-spacing: -2px;
    color: #14263D;
}
.af-brand span {
    color: #059669;
}
.af-subtitle {
    font-size: 10px;
    letter-spacing: 2px;
    color: #64748B;
    margin-bottom: 20px;
}
.af-company {
    background: linear-gradient(135deg,#14263D,#204B55);
    padding: 18px;
    border-radius: 15px;
    color: white;
}
.af-company-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 10px;
    letter-spacing: 1px;
    color: #B5CFD3;
}
.af-dot {
    height: 9px;
    width: 9px;
    border-radius: 50%;
    background: #34D399;
    box-shadow: 0 0 0 4px rgba(52,211,153,.15);
}
.af-company-name {
    font-size: 19px;
    font-weight: 700;
    margin-top: 12px;
    overflow-wrap: anywhere;
}
.af-company-detail {
    font-size: 12px;
    color: #B5CFD3;
}
.af-menu-title {
    font-size: 10px;
    font-weight: 750;
    letter-spacing: 1.4px;
    color: #64748B;
    margin-top: 12px;
}
.st-key-af_ui_nav [data-testid="stVerticalBlock"] {
    gap: 3px;
}
.st-key-af_ui_nav button {
    justify-content: flex-start !important;
    text-align: left !important;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 9px;
    color: #334155;
    min-height: 38px;
    padding: 7px 12px;
    font-weight: 500;
}
.st-key-af_ui_nav button:hover {
    background: #E8EEF5;
    color: #14263D;
}
.st-key-af_ui_nav button[kind="primary"],
.st-key-af_ui_nav button[data-testid="stBaseButton-primary"] {
    background: #DDF2E9 !important;
    border-color: #C5E7D7 !important;
    color: #047857 !important;
    font-weight: 700;
}
.af-profile {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 13px;
    background: white;
    border: 1px solid #E2E8F0;
    border-radius: 13px;
}
.af-avatar {
    display: flex;
    align-items: center;
    justify-content: center;
    height: 43px;
    min-width: 43px;
    border-radius: 50%;
    background: linear-gradient(135deg,#14263D,#059669);
    color: white;
    font-weight: 700;
}
.af-profile-info {
    min-width: 0;
}
.af-connected {
    font-size: 10px;
    color: #64748B;
}
.af-email {
    font-size: 12px;
    font-weight: 650;
    color: #14263D;
    overflow-wrap: anywhere;
}
.af-role {
    display: inline-block;
    background: #ECFDF5;
    color: #047857;
    border-radius: 20px;
    padding: 3px 8px;
    font-size: 10px;
    margin-top: 6px;
}
.st-key-af9_logout button {
    background: #FFF5F5 !important;
    color: #B91C1C !important;
    border: 1px solid #FECACA !important;
    border-radius: 10px;
}
.st-key-af9_logout button:hover {
    background: #FEE2E2 !important;
}
</style>
"""


def render_header(workspace):

    st.markdown(STYLE, unsafe_allow_html=True)

    name = escape(str(
        workspace.get("name") or "Espace personnel"
    ))

    from management_v99 import logo_markup

    company_logo = logo_markup(workspace.get("id"))

    detail = (
        "Espace professionnel"
        if workspace.get("id")
        else "Espace personnel"
    )

    st.markdown(
        f"""
<div class="af-brand">admin<span>flow.</span></div>
<div class="af-subtitle">BUSINESS AUTOMATION</div>
<div class="af-company">
    <div class="af-company-top">
        <span>ESPACE ACTIF</span>
        <span class="af-dot"></span>
    </div>
    {company_logo}
    <div class="af-company-name">{name}</div>
    <div class="af-company-detail">{detail}</div>
</div>
""",
        unsafe_allow_html=True
    )


GROUPS = [
    ("PILOTAGE", [
        ("Vue d'ensemble", "Vue d'ensemble", "dashboard"),
        ("Rapports", "Rapports", "bar_chart")
    ]),
    ("OPÉRATIONS", [
        ("Importer des donnees", "Importer des données", "upload"),
        ("Centre documentaire", "Centre documentaire", "folder_open"),
        ("Controle de facturation", "Contrôle de facturation", "receipt_long"),
        ("Contrôle avancé", "Contrôle avancé", "verified_user"),
        ("Centre opérationnel", "Centre opérationnel", "work")
    ]),
    ("INTÉGRATIONS", [
        ("Centre de messagerie", "Centre de messagerie", "mail"),
        ("Connexions comptables", "Connexions comptables", "link"),
        ("Sauvegardes Cloud", "Sauvegardes Cloud", "cloud_upload")
    ]),
    ("COLLABORATION", [
        ("Collaboration entreprise", "Collaboration entreprise", "groups"),
        ("Missions d'équipe", "Missions d'équipe", "assignment")
    ]),
    ("PARAMÈTRES", [
        ("Mon entreprise", "Mon entreprise", "apartment")
    ]),
    ("ASSISTANCE", [
        ("Guide de démarrage", "Guide de démarrage", "menu_book")
    ])
]


def select_page(route):
    st.session_state["af_ui_page"] = route


def render_navigation():

    from enterprise_v9 import is_owner

    groups = [

        (
            title,

            [
                item for item in items
                if item[0] != "Missions d'équipe"
                or is_owner()
            ]
        )

        for title, items in GROUPS

    ]

    routes = {
        route
        for _, items in groups
        for route, _, _ in items
    }

    if st.session_state.get("af_ui_page") not in routes:
        st.session_state["af_ui_page"] = "Vue d'ensemble"

    active = st.session_state["af_ui_page"]

    with st.container(key="af_ui_nav"):

        for title, items in groups:

            st.markdown(
                f'<div class="af-menu-title">{title}</div>',
                unsafe_allow_html=True
            )

            for route, label, icon in items:

                if route == "Collaboration entreprise":

                    from collaboration_v97 import render_message_nav

                    render_message_nav(active, scope="groups")

                    continue

                st.button(
                    label,
                    key="af_nav_" + icon,
                    icon=f":material/{icon}:",
                    type="primary" if active == route else "secondary",
                    use_container_width=True,
                    on_click=select_page,
                    args=(route,)
                )

    return st.session_state["af_ui_page"]


def render_account(account, workspace, roles, logout):

    email = str(account.get("email") or "")

    parts = [
        p for p in re.split(
            r"[^a-zA-Z0-9]+", email.split("@")[0]
        ) if p
    ]

    if len(parts) >= 2:
        initials = (parts[0][0] + parts[1][0]).upper()
    elif parts:
        initials = parts[0][:2].upper()
    else:
        initials = "AF"

    role = roles.get(
        workspace.get("role"), "Utilisateur"
    )

    profile = account.get("profile") or {}

    first = str(profile.get("first_name") or "").strip()
    last = str(profile.get("last_name") or "").strip()

    full_name = " ".join(
        name for name in [first, last] if name
    )

    if first and last:

        initials = (first[0] + last[0]).upper()

    display_name = escape(full_name or email)

    email = escape(email)
    initials = escape(initials)

    from personal_v98 import avatar_markup

    avatar = avatar_markup(initials)
    role = escape(str(role))

    st.markdown(
        f"""
<div class="af-profile">
    <div class="af-avatar">{avatar}</div>
    <div class="af-profile-info">
        <div class="af-connected">Connecté en tant que</div>
        <div class="af-email">{display_name}</div>
        <div class="af-connected">{email}</div>
        <div class="af-role">{role}</div>
    </div>
</div>
""",
        unsafe_allow_html=True
    )

    if st.button(
        "Se déconnecter",
        key="af9_logout",
        icon=":material/logout:",
        use_container_width=True
    ):
        logout()
