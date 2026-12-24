from fastapi import APIRouter, HTTPException, Depends, Response

from app.core.security import require_admin

from app.services.report_generator import (
    generate_evidence_report,
    generate_evidence_pdf,
)

router = APIRouter(
    prefix="/reports",
    tags=["Evidence Reports"],
)


@router.get("/{request_id}")
def get_evidence_report(
    request_id: str,
    current_user=Depends(require_admin),
):
    report, error = generate_evidence_report(request_id)

    if error:
        raise HTTPException(
            status_code=404,
            detail=error,
        )

    return report


@router.get("/{request_id}/pdf")
def download_evidence_report_pdf(
    request_id: str,
    current_user=Depends(require_admin),
):
    pdf_bytes, error = generate_evidence_pdf(request_id)

    if error:
        raise HTTPException(
            status_code=404,
            detail=error,
        )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="lethexa-evidence-{request_id}.pdf"'
            )
        },
    )
