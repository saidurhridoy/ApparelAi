"""Fabric consumption and FOB costing.

These two endpoints are public on purpose: a merchandiser should be able to check a
consumption figure or an FOB price without creating an account. Nothing is stored
here — the deterministic engine only sees the numbers posted in the request.
Saving a result, exporting a document or attaching it to a tech pack still requires
a signed-in account (see the documents router).
"""
from fastapi import APIRouter, Depends, HTTPException
from .. import schemas
from ..calculators import calculate_fabric_consumption, calculate_costing

router = APIRouter(prefix="/api/calculators", tags=["calculators"])


@router.post("/fabric", summary="Fabric consumption (no account needed)")
def fabric(payload: schemas.FabricCalcRequest):
    try:
        return calculate_fabric_consumption(
            garment_type=payload.garment_type, workflow=payload.workflow, gsm=payload.gsm,
            fabric_width_cm=payload.fabric_width_cm,
            size_breakdown=[s.model_dump() for s in payload.size_breakdown],
            marker_efficiency_pct=payload.marker_efficiency_pct, wastage_pct=payload.wastage_pct,
            body_length_cm=payload.body_length_cm, chest_width_cm=payload.chest_width_cm,
            sleeve_length_cm=payload.sleeve_length_cm, sleeve_width_cm=payload.sleeve_width_cm,
        )
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/costing", summary="Costing & FOB (no account needed)")
def costing(payload: schemas.CostingRequest):
    try:
        return calculate_costing(**payload.model_dump())
    except ValueError as e:
        raise HTTPException(400, str(e))
