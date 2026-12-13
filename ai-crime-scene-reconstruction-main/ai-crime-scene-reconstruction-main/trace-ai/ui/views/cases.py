"""Dashboard, case management and evidence upload with integrity panel (FR2, FR3, SR4)."""
import streamlit as st

import api_client as api

PRIORITIES = ["low", "medium", "high", "critical"]
STATUS_LABEL = {"open": "Open", "closed": "Closed"}


def _when(stamp: str) -> str:
    return f"{stamp[:19].replace('T', ' ')} UTC"


def _error(exc: api.ApiError) -> None:
    st.error(exc.detail)


def _list_cases() -> list:
    c1, c2, c3 = st.columns([2, 1, 1])
    q = c1.text_input("Search by title", key="case_q")
    status = c2.selectbox("Status", ["all", "open", "closed"], key="case_status")
    priority = c3.selectbox("Priority", ["all"] + PRIORITIES, key="case_priority")
    params = {}
    if q:
        params["q"] = q
    if status != "all":
        params["status"] = status
    if priority != "all":
        params["priority"] = priority
    try:
        return api.get("/cases", params=params)
    except api.ApiError as exc:
        _error(exc)
        return []


def _create_form() -> None:
    with st.expander("Create case"):
        with st.form("create_case", clear_on_submit=True):
            title = st.text_input("Title", max_chars=200)
            priority = st.selectbox("Priority", PRIORITIES, index=1)
            if st.form_submit_button("Create", type="primary"):
                try:
                    case = api.post("/cases", json={"title": title, "priority": priority})
                except api.ApiError as exc:
                    _error(exc)
                else:
                    st.session_state["selected_case"] = case["case_id"]
                    st.rerun()


def _case_detail(case_id: int, can_edit: bool) -> None:
    try:
        case = api.get(f"/cases/{case_id}")
    except api.ApiError as exc:
        _error(exc)
        return
    st.subheader(f"{case['title']}  ·  #{case['case_id']}")
    st.caption(
        f"Status: **{STATUS_LABEL[case['status']]}**  ·  Priority: **{case['priority'].capitalize()}**  ·  "
        f"Created {_when(case['created_at'])}  ·  Last update {_when(case['last_updated_at'])}"
    )
    is_open = case["status"] == "open"
    if can_edit:
        c1, c2 = st.columns(2)
        if is_open and c1.button("Close case"):
            _call(f"/cases/{case_id}/close")
        if not is_open and c1.button("Reopen case"):
            _call(f"/cases/{case_id}/reopen")
        if is_open:
            with st.expander("Edit case"):
                with st.form(f"edit_{case_id}"):
                    title = st.text_input("Title", value=case["title"], max_chars=200)
                    priority = st.selectbox("Priority", PRIORITIES, index=PRIORITIES.index(case["priority"]))
                    if st.form_submit_button("Save"):
                        try:
                            api.patch(f"/cases/{case_id}", json={"title": title, "priority": priority})
                        except api.ApiError as exc:
                            _error(exc)
                        else:
                            st.rerun()
    _evidence_panel(case_id, can_edit and is_open)


def _call(path: str) -> None:
    try:
        api.post(path)
    except api.ApiError as exc:
        _error(exc)
    else:
        st.rerun()


def _upload_form(case_id: int) -> None:
    nonce = st.session_state.get(f"upload_nonce_{case_id}", 0)
    uploads = st.file_uploader(
        "Upload CSV, JSON or JPG evidence (max 250 MB per file)",
        type=["csv", "json", "jpg", "jpeg"],
        accept_multiple_files=True,
        key=f"uploader_{case_id}_{nonce}",
    )
    if uploads and st.button("Store evidence", type="primary"):
        results = []
        progress = st.progress(0.0)
        for index, upload in enumerate(uploads, start=1):
            progress.progress((index - 1) / len(uploads), text=f"Storing {upload.name}")
            try:
                item = api.post(
                    f"/cases/{case_id}/evidence",
                    files={"file": (upload.name, upload.getvalue(), upload.type or "application/octet-stream")},
                )
            except api.ApiError as exc:
                # One bad file must not stop the others (SR8).
                results.append((upload.name, False, exc.detail))
            else:
                results.append((upload.name, True, item["sha256_hash"]))
        st.session_state[f"upload_results_{case_id}"] = results
        st.session_state[f"upload_nonce_{case_id}"] = nonce + 1
        st.rerun()
    for name, stored, detail in st.session_state.get(f"upload_results_{case_id}", []):
        if stored:
            st.success(f"{name}: stored · SHA-256 {detail}")
        else:
            st.error(f"{name}: rejected · {detail}")


def _evidence_panel(case_id: int, can_upload: bool) -> None:
    st.markdown("#### Evidence")
    if can_upload:
        _upload_form(case_id)
    try:
        items = api.get(f"/cases/{case_id}/evidence")
    except api.ApiError as exc:
        _error(exc)
        return
    if not items:
        st.info("No evidence has been uploaded to this case yet.")
        return
    for item in items:
        with st.container(border=True):
            a, b = st.columns([4, 1])
            a.markdown(f"**{item['file_name']}**  \nUploaded {_when(item['uploaded_at'])}")
            a.code(item["sha256_hash"], language=None)
            if b.button("Verify integrity", key=f"verify_{item['evidence_id']}"):
                try:
                    result = api.post(f"/evidence/{item['evidence_id']}/verify")
                except api.ApiError as exc:
                    _error(exc)
                else:
                    if result["verified"]:
                        a.success("Verified: the stored file matches its upload hash.")
                    elif result["status"] == "missing":
                        a.error("The stored file could not be found.")
                    else:
                        a.error(f"MISMATCH: computed {result['computed_hash']}")


def render() -> None:
    role = st.session_state["role"]
    can_edit = role == "investigator"
    st.title("Cases")
    if role == "supervisor":
        st.caption("Read-only access to all cases.")
    if can_edit:
        _create_form()
    cases = _list_cases()
    if not cases:
        st.info("No cases to show.")
        return
    left, right = st.columns([1, 2])
    with left:
        selected = st.session_state.get("selected_case")
        for case in cases:
            label = (
                f"#{case['case_id']} · {case['title']}  [{case['priority']}, {case['status']}]"
                f"  ·  updated {case['last_updated_at'][:10]}"
            )
            if st.button(label, key=f"pick_{case['case_id']}", type="primary" if case["case_id"] == selected else "secondary", width="stretch"):
                st.session_state["selected_case"] = case["case_id"]
                st.rerun()
    with right:
        selected = st.session_state.get("selected_case")
        if selected is None:
            st.info("Select a case to see its details.")
        else:
            _case_detail(selected, can_edit)
