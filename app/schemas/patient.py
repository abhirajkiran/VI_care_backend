from datetime import date, datetime
from typing import Any, List, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


class FamilyMemberBase(BaseModel):
    id: Optional[str] = None
    name: str
    relation: str
    uhid: Optional[str] = None
    age: Optional[str] = None
    gender: Optional[str] = None

    model_config = ConfigDict(populate_by_name=True, from_attributes=True)

    @model_validator(mode="before")
    @classmethod
    def normalize_family_fields(cls, data: Any) -> Any:
        if isinstance(data, dict):
            d = dict(data)
            if not d.get("relation") and d.get("relationship"):
                d["relation"] = d["relationship"]
            if d.get("age") is not None and not isinstance(d["age"], str):
                d["age"] = str(d["age"])
            if not d.get("age") and d.get("dateOfBirth"):
                d["age"] = str(d["dateOfBirth"])
            return d
        return data


class FamilyMemberCreate(FamilyMemberBase):
    pass


class FamilyMemberResponse(FamilyMemberBase):
    id: str
    uhid: str


class PatientBase(BaseModel):
    id: str
    uhid: str
    name: str
    first_name: Optional[str] = Field(default="", alias="firstName")
    last_name: Optional[str] = Field(default="", alias="lastName")
    date_of_birth: Optional[date] = Field(default=date(1995, 1, 1), alias="dateOfBirth")
    gender: str = "Not Specified"
    blood_group: str = Field(default="Unknown", alias="bloodGroup")
    phone: str
    email: Optional[str] = ""
    address: Optional[str] = ""
    city: Optional[str] = ""
    state: Optional[str] = ""
    country: Optional[str] = "India"
    postal_code: Optional[str] = Field(default="", alias="postalCode")
    department: Optional[str] = "General Medicine"
    status: str = "Active"
    registration_date: Optional[str] = Field(default="", alias="registrationDate")
    avatar_url: Optional[str] = Field(default=None, alias="avatarUrl")
    emergency_contact_name: Optional[str] = Field(default="", alias="emergencyContactName")
    emergency_contact_phone: Optional[str] = Field(default="", alias="emergencyContactPhone")
    emergency_contact_relation: Optional[str] = Field(default="", alias="emergencyContactRelation")
    allergies: Optional[List[str]] = []
    chronic_conditions: Optional[List[str]] = Field(default=[], alias="chronicConditions")
    insurance_provider: Optional[str] = Field(default=None, alias="insuranceProvider")
    policy_number: Optional[str] = Field(default=None, alias="policyNumber")

    model_config = ConfigDict(populate_by_name=True, from_attributes=True)


class PatientUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    gender: Optional[str] = None
    blood_group: Optional[str] = Field(default=None, alias="bloodGroup")
    date_of_birth: Optional[date] = Field(default=None, alias="dateOfBirth")
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    postal_code: Optional[str] = Field(default=None, alias="postalCode")
    department: Optional[str] = None
    status: Optional[str] = None
    avatar_url: Optional[str] = Field(default=None, alias="avatarUrl")
    emergency_contact_name: Optional[str] = Field(default=None, alias="emergencyContactName")
    emergency_contact_phone: Optional[str] = Field(default=None, alias="emergencyContactPhone")
    emergency_contact_relation: Optional[str] = Field(default=None, alias="emergencyContactRelation")
    allergies: Optional[List[str]] = None
    chronic_conditions: Optional[List[str]] = Field(default=None, alias="chronicConditions")
    insurance_provider: Optional[str] = Field(default=None, alias="insuranceProvider")
    policy_number: Optional[str] = Field(default=None, alias="policyNumber")

    model_config = ConfigDict(populate_by_name=True)


class PatientResponse(PatientBase):
    family_members: List[FamilyMemberResponse] = Field(default=[], alias="familyMembers")

    @model_validator(mode="before")
    @classmethod
    def split_name_fields(cls, data: Any) -> Any:
        if hasattr(data, "uhid"):
            full = getattr(data, "name", "") or ""
            parts = full.strip().split(" ", 1)
            first = parts[0] if parts else ""
            last = parts[1] if len(parts) > 1 else ""
            reg_dt = getattr(data, "created_at", None)
            reg_str = reg_dt.strftime("%Y-%m-%d") if isinstance(reg_dt, datetime) else ""
            fams = getattr(data, "family_members", []) or []
            return {
                "id": data.id,
                "uhid": data.uhid,
                "name": full,
                "firstName": first,
                "lastName": last,
                "dateOfBirth": data.date_of_birth,
                "gender": data.gender,
                "bloodGroup": data.blood_group,
                "phone": data.phone,
                "email": data.email or "",
                "address": data.address or "",
                "city": getattr(data, "city", "") or "",
                "state": getattr(data, "state", "") or "",
                "country": getattr(data, "country", "India") or "India",
                "postalCode": getattr(data, "postal_code", "") or "",
                "department": getattr(data, "department", "General Medicine") or "General Medicine",
                "status": getattr(data, "status", "Active") or "Active",
                "registrationDate": reg_str,
                "avatarUrl": data.avatar_url,
                "emergencyContactName": data.emergency_contact_name or "",
                "emergencyContactPhone": data.emergency_contact_phone or "",
                "emergencyContactRelation": data.emergency_contact_relation or "",
                "allergies": data.allergies or [],
                "chronicConditions": data.chronic_conditions or [],
                "insuranceProvider": getattr(data, "insurance_provider", None),
                "policyNumber": getattr(data, "policy_number", None),
                "familyMembers": fams,
            }
        return data
