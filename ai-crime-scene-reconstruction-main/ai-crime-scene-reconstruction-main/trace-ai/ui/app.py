"""Trace AI: Streamlit entry point (sign-in, forced password change, role-aware menu)."""
import streamlit as st

from views import account, admin_users, audit_viewer, cases, login

st.set_page_config(page_title="Trace AI", page_icon="🔎", layout="wide")


def forced_password_change() -> None:
    account.render(forced=True)


def only_page(render, title: str) -> None:
    """Show a single screen and clear any menu left over from an earlier session."""
    st.navigation([st.Page(render, title=title, default=True)], position="hidden").run()


def main() -> None:
    if not st.session_state.get("token"):
        only_page(login.render, "Sign in")
        return
    if st.session_state.get("must_change_password"):
        only_page(forced_password_change, "Change password")
        return

    role = st.session_state["role"]
    pages = []
    if role in ("investigator", "supervisor"):
        pages.append(st.Page(cases.render, title="Cases", icon="📁", url_path="cases", default=True))
    if role == "administrator":
        pages.append(st.Page(admin_users.render, title="Users", icon="👥", url_path="users", default=True))
    if role in ("administrator", "supervisor"):
        pages.append(st.Page(audit_viewer.render, title="Audit log", icon="🧾", url_path="audit"))
    pages.append(st.Page(account.render, title="Account", icon="⚙️", url_path="account"))

    with st.sidebar:
        st.text(st.session_state.get('username', ''))
        st.caption(role.capitalize())
        if st.button("Sign out"):
            st.session_state.clear()
            st.rerun()
    st.navigation(pages).run()


main()
