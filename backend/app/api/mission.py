from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.schemas.live_schemas import InvestigationReportRequest, MissionRequest, MissionResponse
from app.services.mission_service import run_mission
from app.services.report_service import generate_investigation_report

router = APIRouter()


@router.post("/mission/investigate", response_model=MissionResponse)
async def mission_investigate(payload: MissionRequest):
    try:
        result = await run_mission(payload.objective, payload.latitude, payload.longitude)
        return MissionResponse(**result)
    except Exception as e:
        raise HTTPException(status_code=503, detail=str(e)) from e


@router.post("/mission/report")
def mission_report(payload: InvestigationReportRequest):
    import uuid

    report_id = uuid.uuid4().hex[:10]
    output_path = f"../reports/satquery-investigation-{report_id}.pdf"

    generate_investigation_report(
        output_path=output_path,
        objective=payload.objective,
        location_label=payload.location.get("label"),
        latitude=payload.location.get("latitude", 0.0),
        longitude=payload.location.get("longitude", 0.0),
        summary=payload.summary,
        evidence=payload.evidence,
        change_index=payload.change_index,
        is_demo=payload.is_demo,
    )

    return FileResponse(
        output_path,
        media_type="application/pdf",
        filename=f"SatQueryAI-Investigation-{report_id}.pdf",
    )
