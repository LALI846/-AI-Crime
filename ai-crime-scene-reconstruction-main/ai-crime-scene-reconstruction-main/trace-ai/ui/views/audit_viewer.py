"""Read-only audit-log viewer (FR11.2)."""
import streamlit as st

import api_client as api


def render() -> None:
    st.title("Audit log")
    st.caption("Append-only record of material actions. Read-only.")
    c1, c2, c3 = st.columns(3)
    action = c1.text_input("Action (e.g. LOGIN, EVIDENCE_UPLOADED)")
    case_id = c2.number_input("Case ID", min_value=0, step=1, value=0)
    user_id = c3.number_input("User ID", min_value=0, step=1, value=0)
    params = {"limit": 200}
    if action:
        params["action"] = action.strip().upper()
    if case_id:
        params["case_id"] = int(case_id)
    if user_id:
        params["user_id"] = int(user_id)
    try:
        rows = api.get("/audit", params=params)
    except api.ApiError as exc:
        st.error(exc.detail)
        return
    st.dataframe(rows, width="stretch", hide_index=True)
