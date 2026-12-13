"""Evidence upload, listing and integrity verification (FR3, SR4, SR8)."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import audit, storage
from ..config import Settings
from ..deps import current_user, get_case_for, get_db, get_settings
from ..models import CaseStatus, Evidence, User
from ..schemas import EvidenceOut, VerifyOut

router = APIRouter(tags=["evidence"])
log = logging.getLogger("trace_ai.evidence")


@router.post(
    "/cases/{case_id}/evidence",
    response_model=EvidenceOut,
    status_code=status.HTTP_201_CREATED,
)
def upload_evidence(
    case_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    settings: Settings = Depends(get_settings),
):
    case = get_case_for(db, user, case_id, write=True)
    if case.status != CaseStatus.OPEN.value:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Case is closed")
    try:
        result = storage.ingest(
            file.file,
            file.filename,
            file.content_type,
            settings.evidence_dir,
            case.case_id,
            settings.max_upload_bytes,
        )
    except storage.UploadRejected as exc:
        # Safe message only; the rejection is audited and other evidence is untouched.
        audit.record(
            db,
            user_id=user.user_id,
            case_id=case.case_id,
            action=audit.EVIDENCE_REJECTED,
            resource_type="evidence",
            commit=True,
        )
        raise HTTPException(exc.status_code, detail=exc.message)
    except OSError:
        log.exception("evidence storage failure")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Evidence could not be stored"
        )
    evidence = Evidence(
        case_id=case.case_id,
        uploader_id=user.user_id,
        file_name=result.display_name,
        storage_uri=result.storage_uri,
        sha256_hash=result.sha256,
    )
    db.add(evidence)
    db.flush()
    audit.record(
        db,
        user_id=user.user_id,
        case_id=case.case_id,
        action=audit.EVIDENCE_UPLOADED,
        resource_type="evidence",
    )
    db.commit()
    return evidence


@router.get("/cases/{case_id}/evidence", response_model=list[EvidenceOut])
def list_evidence(
    case_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    get_case_for(db, user, case_id, write=False)
    return db.scalars(
        select(Evidence).where(Evidence.case_id == case_id).order_by(Evidence.evidence_id)
    ).all()


@router.post("/evidence/{evidence_id}/verify", response_model=VerifyOut)
def verify_evidence(
    evidence_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    settings: Settings = Depends(get_settings),
):
    item = db.get(Evidence, evidence_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Evidence not found")
    get_case_for(db, user, item.case_id, write=False)
    try:
        computed = storage.sha256_of(storage.resolve(settings.evidence_dir, item.storage_uri))
    except ValueError:
        computed = None
    if computed is None:
        outcome = "missing"
    elif computed == item.sha256_hash:
        outcome = "ok"
    else:
        outcome = "mismatch"
    audit.record(
        db,
        user_id=user.user_id,
        case_id=item.case_id,
        action=audit.INTEGRITY_VERIFIED if outcome == "ok" else audit.INTEGRITY_FAILED,
        resource_type="evidence",
    )
    db.commit()
    return VerifyOut(
        evidence_id=item.evidence_id,
        verified=outcome == "ok",
        status=outcome,
        stored_hash=item.sha256_hash,
        computed_hash=computed,
    )
