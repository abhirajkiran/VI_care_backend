from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


class DoctorBase(BaseModel):
    id: str
    name: str
    specialization: str
    qualifications: str
    qualification: Optional[str] = None
    experience_years: int = Field(default=5, alias="experienceYears")
    department: str
    languages: List[str] = ["English"]
    consultation_fee: float = Field(default=500.0, alias="consultationFee")
    hospital_id: str = Field(alias="hospitalId")
    hospital_name: str = Field(default="", alias="hospitalName")
    distance_km: float = Field(default=0.0, alias="distanceKm")
    hospital_location: str = Field(default="OPD Room 101", alias="hospitalLocation")
    room: Optional[str] = "OPD Room 101"
    available_schedule: str = Field(default="Mon - Fri (09:00 AM - 01:00 PM)", alias="availableSchedule")
    available_days: List[str] = Field(default=["Mon", "Tue", "Wed", "Thu", "Fri"], alias="availableDays")
    rating: float = 4.8
    review_count: int = Field(default=0, alias="reviewCount")
    photo_url: Optional[str] = Field(default="", alias="photoUrl")
    next_available_slot: str = Field(default="Today • 10:00 AM", alias="nextAvailableSlot")
    email: Optional[str] = ""
    phone: Optional[str] = ""
    is_available_today: bool = Field(default=True, alias="isAvailableToday")
    emergency_leave_reason: Optional[str] = Field(default=None, alias="emergencyLeaveReason")
    availability: str = "Available"

    model_config = ConfigDict(populate_by_name=True, from_attributes=True)

    @model_validator(mode="before")
    @classmethod
    def enrich_fields(cls, data):
        if hasattr(data, "is_available_today"):
            avail_flag = getattr(data, "is_available_today", True)
            return {
                "id": data.id,
                "name": data.name,
                "specialization": data.specialization,
                "qualifications": data.qualifications,
                "qualification": data.qualifications,
                "experienceYears": data.experience_years,
                "department": data.department,
                "languages": data.languages or ["English"],
                "consultationFee": data.consultation_fee,
                "hospitalId": data.hospital_id,
                "hospitalLocation": data.hospital_location or "OPD Room 101",
                "room": data.hospital_location or "OPD Room 101",
                "availableSchedule": data.available_schedule,
                "availableDays": data.available_days or ["Mon", "Tue", "Wed", "Thu", "Fri"],
                "rating": data.rating or 4.8,
                "reviewCount": data.review_count or 0,
                "photoUrl": data.photo_url or "",
                "nextAvailableSlot": data.next_available_slot or "Today • 10:00 AM",
                "email": getattr(data, "email", "") or "",
                "phone": getattr(data, "phone", "") or "",
                "isAvailableToday": bool(avail_flag),
                "emergencyLeaveReason": getattr(data, "emergency_leave_reason", None),
                "availability": "Available" if avail_flag else "On Emergency Leave",
            }
        return data


class DoctorResponse(DoctorBase):
    pass


class DoctorSlotsResponse(BaseModel):
    doctor_id: str
    date: str
    slots: List[str]
