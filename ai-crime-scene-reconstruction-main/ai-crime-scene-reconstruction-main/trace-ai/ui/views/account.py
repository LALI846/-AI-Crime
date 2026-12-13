import streamlit as st

import api_client as api


def render(forced: bool = False) -> None:
    st.title("Change password")
    if forced:
        st.warning("You must choose a new password before continuing.")
    st.caption(
        "At least 10 characters with an uppercase letter, a lowercase letter, a digit and a symbol."
    )
    with st.form("change_password", clear_on_submit=True):
        current = st.text_input("Current password", type="password")
        new = st.text_input("New password", type="password")
        confirm = st.text_input("Confirm new password", type="password")
        submitted = st.form_submit_button("Update password", type="primary")
    if submitted:
        if new != confirm:
            st.error("The new passwords do not match.")
            return
        try:
            api.post("/auth/change-password", json={"current_password": current, "new_password": new})
        except api.ApiError as exc:
            st.error(exc.detail)
            return
        st.session_state["must_change_password"] = False
        st.success("Password updated.")
        if forced:
            st.rerun()
    if forced and st.button("Sign out"):
        st.session_state.clear()
        st.rerun()
