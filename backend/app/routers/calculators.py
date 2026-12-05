from fastapi import APIRouter, Depends, HTTPException
from .. import schemas
from ..calculators import calculate_fabric_consumption, calculate_costing
from ..auth import get_optional_user

# Public on purpose: a merchandiser should be able to check a consumption or FOB
# figure without creating an account. Nothing is stored, and the inputs are the only
# thing the deterministic engine sees.
router = APIRouter(prefix="/api/calculators", tags=["calculators"])

@router.post("/fabric")
def fabric(payload: schemas.FabricCalcRequest, current_user = Depends(get_optional_user)):
    try:
        result = calculate_fabric_consumption(
            garment_type=payload.garment_type, workflow=payload.workflow, gsm=payload.gsm,
            fabric_width_cm=payload.fabric_width_cm,
            size_breakdown=[s.model_dump() for s in payload.size_breakdown],
            marker_efficiency_pct=payload.marker_efficiency_pct, wastage_pct=payload.wastage_pct,
            body_length_cm=payload.body_length_cm, chest_width_cm=payload.chest_width_cm,
            sleeve_length_cm=payload.sleeve_length_cm, sleeve_width_cm=payload.sleeve_width_cm,
        )
        return result
    except ValueError as e:
        raise HTTPException(400, str(e))

@router.post("/costing")
def costing(payload: schemas.CostingRequest, current_user = Depends(get_optional_user)):
    try:
        result = calculate_costing(**payload.model_dump())
        return result
    except ValueError as e:
        raise HTTPException(400, str(e))
