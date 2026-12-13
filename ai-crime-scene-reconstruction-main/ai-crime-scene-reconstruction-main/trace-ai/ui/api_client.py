"""Thin client for the FastAPI backend. The UI never touches the database (Section 3.1)."""
from __future__ import annotations

import os

import requests
import streamlit as st

API_URL = os.environ.get("API_URL", "http://localhost:8000").rstrip("/")
TIMEOUT = 60


class ApiError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _headers() -> dict:
    token = st.session_state.get("token")
    return {"Authorization": f"Bearer {token}"} if token else {}


def _detail(resp: requests.Response) -> str:
    try:
        detail = resp.json().get("detail", "Request failed")
    except ValueError:
        return "Request failed"
    if isinstance(detail, list):  # validation errors
        return "; ".join(str(d.get("msg", "invalid value")) for d in detail)
    return str(detail)


def request(method: str, path: str, **kwargs):
    try:
        resp = requests.request(
            method, API_URL + path, headers=_headers(), timeout=TIMEOUT, **kwargs
        )
    except requests.RequestException:
        raise ApiError(0, "The service is unreachable. Please try again shortly.")
    if resp.status_code == 401 and st.session_state.get("token"):
        # Expired or revoked session: return to the login screen (FR1.3).
        for key in ("token", "role", "must_change_password", "username"):
            st.session_state.pop(key, None)
        st.session_state["notice"] = "Your session has ended. Please sign in again."
        st.rerun()
    if resp.status_code >= 400:
        raise ApiError(resp.status_code, _detail(resp))
    if resp.status_code == 204 or not resp.content:
        return None
    return resp.json()


def get(path, **kw):
    return request("GET", path, **kw)


def post(path, **kw):
    return request("POST", path, **kw)


def patch(path, **kw):
    return request("PATCH", path, **kw)
