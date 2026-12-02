import datetime as dt
from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


class AppointmentCreate(BaseModel):
    doctor_id: str = Field(alias="doctorId")
    doctor_name: Optional[str] = Field(default=None, alias="doctorName")
    doctor_specialization: Optional[str] = Field(default=None, alias="doctorSpecialization")
    department: Optional[str] = None
    hospital_id: str = Field(alias="hospitalId")
    hospital_name: Optional[str] = Field(default=None, alias="hospitalName")
    appointment_date: Optional[dt.date] = Field(default=None, alias="appointmentDate")
    date: Optional[Any] = None
    time_slot: Optional[str] = Field(default=None, alias="timeSlot")
    time: Optional[str] = None
    room_number: Optional[str] = Field(default=None, alias="roomNumber")
    notes: Optional[str] = None
    reason: Optional[str] = None
    patient_id: Optional[str] = Field(default=None, alias="patientId")
    patient_name: Optional[str] = Field(default=None, alias="patientName")
    patient_uhid: Optional[str] = Field(default=None, alias="patientUHID")

    model_config = ConfigDict(populate_by_name=True)

    @model_validator(mode="before")
    @classmethod
    def harmonize_inputs(cls, data: Any) -> Any:
        if isinstance(data, dict):
            # Resolve date vs appointmentDate
            if not data.get("appointmentDate") and not data.get("appointment_date"):
                d_val = data.get("date")
                if d_val:
                    if isinstance(d_val, str) and "T" in d_val:
                        data["appointmentDate"] = d_val.split("T")[0]
                    else:
                        data["appointmentDate"] = d_val
            # Resolve time vs timeSlot
            if not data.get("timeSlot") and not data.get("time_slot"):
                if data.get("time"):
                    data["timeSlot"] = data["time"]
            # Notes vs reason
            if not data.get("notes") and data.get("reason"):
                data["notes"] = data.get("reason")
            elif not data.get("reason") and data.get("notes"):
                data["reason"] = data.get("notes")
        return data


class AppointmentResponse(BaseModel):
    id: str
    patient_id: str = Field(alias="patientId")
    patient_name: str = Field(alias="patientName")
    patient_uhid: Optional[str] = Field(default="PT-10284", alias="patientUHID")
    doctor_id: str = Field(alias="doctorId")
    doctor_name: str = Field(alias="doctorName")
    doctor_specialization: str = Field(alias="doctorSpecialization")
    department: str
    hospital_id: str = Field(alias="hospitalId")
    hospital_name: str = Field(alias="hospitalName")
    appointment_date: Optional[Any] = Field(default=None, alias="appointmentDate")
    date: Optional[str] = None
    time_slot: str = Field(alias="timeSlot")
    time: Optional[str] = None
    status: str
    token_number: str = Field(alias="tokenNumber")
    now_serving_token: str = Field(default="A-01", alias="nowServingToken")
    patients_ahead: int = Field(default=0, alias="patientsAhead")
    estimated_wait_minutes: int = Field(default=15, alias="estimatedWaitMinutes")
    room_number: Optional[str] = Field(default="OPD 101", alias="roomNumber")
    booking_date: Optional[datetime] = Field(default=None, alias="bookingDate")
    notes: Optional[str] = None
    reason: Optional[str] = None
    booking_source: str = Field(default="Patient Mobile App", alias="bookingSource")

    model_config = ConfigDict(populate_by_name=True, from_attributes=True)

    @model_validator(mode="before")
    @classmethod
    def populate_aliases(cls, data: Any) -> Any:
        if hasattr(data, "appointment_date"):
            appt_date_str = str(data.appointment_date)
            stat = getattr(data, "status", "scheduled")
            stat_display = stat.capitalize() if stat else "Scheduled"
            return {
                "id": data.id,
                "patientId": data.patient_id,
                "patientName": data.patient_name,
                "patientUHID": getattr(data, "patient_uhid", None) or "PT-10284",
                "doctorId": data.doctor_id,
                "doctorName": data.doctor_name,
                "doctorSpecialization": data.doctor_specialization,
                "department": data.department,
                "hospitalId": data.hospital_id,
                "hospitalName": data.hospital_name,
                "appointmentDate": data.appointment_date,
                "date": appt_date_str,
                "timeSlot": data.time_slot,
                "time": data.time_slot,
                "status": stat_display,
                "tokenNumber": data.token_number,
                "nowServingToken": getattr(data, "now_serving_token", None) or "A-01",
                "patientsAhead": getattr(data, "patients_ahead", 0) or 0,
                "estimatedWaitMinutes": getattr(data, "estimated_wait_minutes", 15) or 15,
                "roomNumber": getattr(data, "room_number", None) or "OPD 101",
                "bookingDate": getattr(data, "booking_date", None),
                "notes": getattr(data, "notes", None),
                "reason": getattr(data, "notes", None) or "Doctor Consultation",
                "bookingSource": "Patient Mobile App",
            }
        elif isinstance(data, dict):
            if "date" not in data and "appointmentDate" in data:
                data["date"] = str(data["appointmentDate"])
            if "reason" not in data and "notes" in data:
                data["reason"] = data["notes"]
            if "patientUHID" not in data:
                data["patientUHID"] = data.get("patient_uhid") or data.get("patientUhid") or "PT-10284"
        return data


class QueueStatusResponse(BaseModel):
    appointment_id: str = Field(alias="appointmentId")
    token_number: str = Field(alias="tokenNumber")
    now_serving_token: str = Field(alias="nowServingToken")
    patients_ahead: int = Field(alias="patientsAhead")
    estimated_wait_minutes: int = Field(alias="estimatedWaitMinutes")

    model_config = ConfigDict(populate_by_name=True)


class CancelAppointmentRequest(BaseModel):
    reason: Optional[str] = "Patient request"


class RescheduleAppointmentRequest(BaseModel):
    date: dt.date
    time_slot: str = Field(alias="timeSlot")

    model_config = ConfigDict(populate_by_name=True)

    @model_validator(mode="before")
    @classmethod
    def parse_iso_date(cls, data: Any) -> Any:
        if isinstance(data, dict):
            d = dict(data)
            v = d.get("date")
            if isinstance(v, str) and "T" in v:
                d["date"] = v.split("T")[0]
            return d
        return data


class CheckInRequest(BaseModel):
    appointment_id: str = Field(alias="appointmentId")

    model_config = ConfigDict(populate_by_name=True)


class UpdateAppointmentStatusRequest(BaseModel):
    status: str
