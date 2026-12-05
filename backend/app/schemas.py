from pydantic import BaseModel, EmailStr, ConfigDict
from typing import Optional, List, Dict, Any
from datetime import datetime

class UserCreate(BaseModel):
    email: EmailStr
    password: str
    full_name: Optional[str] = None
    role: str = "individual"
    organization_name: Optional[str] = None
    organization_type: str = "factory"

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserOut(BaseModel):
    id: int
    email: str
    full_name: Optional[str]
    role: str
    organization_id: Optional[int]
    locale: str = "en"
    model_config = ConfigDict(from_attributes=True)

class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    locale: Optional[str] = None

class ProductCreate(BaseModel):
    name: str
    garment_type: Optional[str] = None
    description: Optional[str] = None
    status: str = "draft"

class ProductUpdate(BaseModel):
    name: Optional[str] = None
    garment_type: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None

class ProductOut(BaseModel):
    id: int
    name: str
    garment_type: Optional[str]
    description: Optional[str]
    status: str
    revision: int
    owner_id: int
    organization_id: Optional[int]
    ai_analysis: Optional[Dict[str, Any]]
    techpack: Optional[Dict[str, Any]] = None
    model_config = ConfigDict(from_attributes=True)


# --- Tech pack ---------------------------------------------------------------
class TechpackSave(BaseModel):
    """Full structured tech pack. Free-form on purpose: the renderers read known
    keys and pass anything else through, so a factory can add its own fields."""
    techpack: Dict[str, Any]


class TechpackTemplateRequest(BaseModel):
    garment_type: Optional[str] = "polo"
    quantity: int = 1000
    overwrite: bool = False

class MeasurementCreate(BaseModel):
    point_of_measure: str
    size: Optional[str] = None
    value_cm: Optional[float] = None
    tolerance_cm: Optional[float] = None
    notes: Optional[str] = None

class MeasurementOut(MeasurementCreate):
    id: int
    product_id: int
    model_config = ConfigDict(from_attributes=True)

class BOMCreate(BaseModel):
    item_type: str
    name: str
    specification: Optional[str] = None
    quantity_per_unit: Optional[float] = None
    unit: Optional[str] = None

class BOMOut(BOMCreate):
    id: int
    product_id: int
    model_config = ConfigDict(from_attributes=True)

class SizeBreakdown(BaseModel):
    size: str
    quantity: int
    body_length_cm: Optional[float] = None
    chest_width_cm: Optional[float] = None
    sleeve_length_cm: Optional[float] = None
    sleeve_width_cm: Optional[float] = None

class FabricCalcRequest(BaseModel):
    garment_type: str = "tshirt"
    workflow: str = "knit"
    gsm: float = 180
    fabric_width_cm: float = 150
    size_breakdown: List[SizeBreakdown]
    marker_efficiency_pct: float = 85
    wastage_pct: float = 3
    body_length_cm: float = 70
    chest_width_cm: float = 50
    sleeve_length_cm: float = 20
    sleeve_width_cm: float = 18

class CostingRequest(BaseModel):
    fabric_cost_per_kg: float = 0
    fabric_cost_per_meter: float = 0
    fabric_kg: float = 0
    fabric_meters: float = 0
    trims_cost: float = 0
    cutting_cost: float = 0
    sewing_cost: float = 0
    cm_cost: float = 0
    printing_cost: float = 0
    embroidery_cost: float = 0
    washing_cost: float = 0
    finishing_cost: float = 0
    packing_cost: float = 0
    commercial_pct: float = 5
    wastage_pct: float = 3
    profit_pct: float = 10
    quantity: int = 1
    currency: str = "USD"
    exchange_rate_bdt_per_usd: float = 120

class DocumentGenerateRequest(BaseModel):
    product_id: Optional[int] = None
    doc_type: str  # techpack_pdf, techpack_excel, costing_excel, bom_excel, measurement_excel
    # Raw (unsaved) calculator inputs. The server re-runs the deterministic engine on
    # them so a document can never contain figures the engine did not produce.
    costing: Optional[CostingRequest] = None
    fabric: Optional[FabricCalcRequest] = None
