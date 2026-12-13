"""User administration page (FR1.4, FR11.1). Administrator only."""
import streamlit as st

import api_client as api

ROLES = ["investigator", "supervisor", "administrator"]


def render() -> None:
    st.title("Users")
    if one_time := st.session_state.pop("temp_password_notice", None):
        st.warning("Temporary password (shown once, must be changed at next sign-in) for:")
        st.text(one_time["username"])
        st.code(one_time["password"], language=None)

    with st.expander("Create user"):
        with st.form("create_user", clear_on_submit=True):
            username = st.text_input("Email address")
            role = st.selectbox("Role", ROLES)
            if st.form_submit_button("Create", type="primary"):
                try:
                    created = api.post("/users", json={"username": username, "role": role})
                except api.ApiError as exc:
                    st.error(exc.detail)
                else:
                    st.session_state["temp_password_notice"] = {
                        "username": created["username"],
                        "password": created["temporary_password"],
                    }
                    st.rerun()

    try:
        users = api.get("/users")
    except api.ApiError as exc:
        st.error(exc.detail)
        return
    me = st.session_state.get("username")
    for user in users:
        with st.container(border=True):
            c1, c2, c3, c4 = st.columns([3, 2.2, 2, 2])
            c1.text(user["username"])
            if not user["is_active"]:
                c1.caption("Deactivated")
            new_role = c2.selectbox(
                "Role", ROLES, index=ROLES.index(user["role"]), key=f"role_{user['user_id']}",
                label_visibility="collapsed", disabled=user["username"] == me,
            )
            if new_role != user["role"]:
                _update(user["user_id"], {"role": new_role})
            if user["username"] != me:
                label = "Deactivate" if user["is_active"] else "Reactivate"
                if c3.button(label, key=f"active_{user['user_id']}"):
                    _update(user["user_id"], {"is_active": not user["is_active"]})
            if c4.button(
                "Reset", key=f"reset_{user['user_id']}", help="Reset password: issue a one-time temporary password"
            ):
                try:
                    res = api.post(f"/users/{user['user_id']}/reset-password")
                except api.ApiError as exc:
                    st.error(exc.detail)
                else:
                    st.session_state["temp_password_notice"] = {
                        "username": user["username"],
                        "password": res["temporary_password"],
                    }
                    st.rerun()


def _update(user_id: int, body: dict) -> None:
    try:
        api.patch(f"/users/{user_id}", json=body)
    except api.ApiError as exc:
        st.error(exc.detail)
    else:
        st.rerun()
