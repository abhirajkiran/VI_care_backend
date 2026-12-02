from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class HospitalBase(BaseModel):
    id: str
    slug: Optional[str] = None
    name: str
    legal_name: Optional[str] = Field(default=None, alias="legalName")
    tagline: Optional[str] = None
    logo_url: str = Field(default="assets/images/logo.png", alias="logoUrl")
    address: str
    city: str
    state: Optional[str] = ""
    country: Optional[str] = "India"
    pincode: Optional[str] = ""
    latitude: float
    longitude: float
    distance_km: float = Field(default=0.0, alias="distanceKm")
    is_open_now: bool = Field(default=True, alias="isOpenNow")
    is_active: bool = Field(default=True, alias="isActive")
    status: str = "Active"
    working_hours: str = Field(default="Open 24/7", alias="workingHours")
    working_hours_config: Optional[Dict[str, Any]] = Field(default=None, alias="workingHoursConfig")
    phone: str
    emergency_phone: str = Field(default="", alias="emergencyPhone")
    email: str
    website: Optional[str] = None
    gstin: Optional[str] = None
    pan: Optional[str] = None
    registration_number: Optional[str] = Field(default=None, alias="registrationNumber")
    about: Optional[str] = ""
    departments: List[str] = []
    branches: List[str] = []
    branches_config: Optional[List[Dict[str, Any]]] = Field(default=None, alias="branchesConfig")
    subscription: Optional[Dict[str, Any]] = None
    department_count: int = Field(default=0, alias="departmentCount")
    rating: float = 0.0
    review_count: int = Field(default=0, alias="reviewCount")

    model_config = ConfigDict(populate_by_name=True, from_attributes=True)


class HospitalResponse(HospitalBase):
    pass


class HospitalListResponse(BaseModel):
    hospitals: List[HospitalResponse]
    total: int


class HospitalServiceResponse(BaseModel):
    id: str
    hospital_id: Optional[str] = Field(default=None, alias="hospitalId")
    name: str
    description: Optional[str] = ""
    category: str
    price: Optional[float] = None
    is_available: bool = Field(default=True, alias="isAvailable")

    model_config = ConfigDict(populate_by_name=True, from_attributes=True)
