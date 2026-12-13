"""Sign-in screen, following the Figma mockup (Figure 3 of the proposal)."""
import streamlit as st

import api_client as api

# Static markup only: nothing typed by a user is ever placed in this HTML.
STYLE = """
<style>
[data-testid="stMainBlockContainer"] { padding: 0; max-width: 100%; }
[data-testid="stHeader"] { background: transparent; }
.trace-hero { background: #081421; min-height: 100vh; padding: 0 3.5rem;
  display: flex; flex-direction: column; justify-content: center; }
.trace-hero .mark { width: 64px; height: 64px; border-radius: 16px; background: #14B8A6; }
.trace-hero .brand, .trace-hero .card-title { color: #14B8A6; font-size: .75rem;
  font-weight: 700; letter-spacing: .08em; }
.trace-hero .brand { margin: 1.5rem 0 1rem; }
.trace-hero .headline { color: #FFFFFF; font-size: 2rem; font-weight: 700; line-height: 1.25; }
.trace-hero .sub { color: #9FB0C3; font-size: 1.05rem; margin-top: 1.25rem; }
.trace-hero .card { background: #13314F; border-radius: 14px; padding: 1.25rem; margin-top: 2rem; }
.trace-hero .card-body { color: #E6EDF5; font-size: .9rem; margin-top: .6rem; }
.trace-spacer { height: 18vh; }
[data-testid="stForm"] { background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 16px;
  padding: 2.5rem; box-shadow: 0 12px 30px rgba(15, 23, 42, .10); }
</style>
"""

HERO = """
<div class="trace-hero">
  <div class="mark"></div>
  <div class="brand">TRACE AI</div>
  <div class="headline">Reconstruct the truth<br>from digital evidence.</div>
  <div class="sub">Secure evidence intake, timeline reconstruction,
    relationship mapping and explainable AI analysis.</div>
  <div class="card">
    <div class="card-title">CHAIN OF CUSTODY</div>
    <div class="card-body">Every action is logged. Every file is hashed.<br>
      Every finding links back to its source evidence.</div>
  </div>
</div>
"""


def render() -> None:
    st.markdown(STYLE, unsafe_allow_html=True)
    left, right = st.columns([43, 57], gap=None)
    left.markdown(HERO, unsafe_allow_html=True)
    with right:
        st.markdown('<div class="trace-spacer"></div>', unsafe_allow_html=True)
        _, middle, _ = st.columns([1, 4, 1])
        with middle:
            if notice := st.session_state.pop("notice", None):
                st.info(notice)
            with st.form("login"):
                st.subheader("Welcome back", anchor=False)
                st.caption("Sign in to continue to the investigation workspace.")
                username = st.text_input("Email address")
                password = st.text_input("Password", type="password")  # masked field
                submitted = st.form_submit_button("Sign in securely", type="primary", width="stretch")
                st.caption("Protected by role-based access control and session expiry.")
            if submitted:
                _sign_in(username, password)


def _sign_in(username: str, password: str) -> None:
    try:
        data = api.post("/auth/login", json={"username": username, "password": password})
    except api.ApiError as exc:
        st.error(exc.detail)
        return
    st.session_state.update(
        token=data["access_token"],
        role=data["role"],
        must_change_password=data["must_change_password"],
        username=username.strip().lower(),
    )
    st.rerun()
