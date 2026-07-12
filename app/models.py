from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime

# Auth Models
class UserLogin(BaseModel):
    username: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    username: Optional[str] = None
    role: Optional[str] = None

class UserResponse(BaseModel):
    username: str
    name: str
    role: str

# Patient Demographics
class Demographics(BaseModel):
    name: str
    dob: str
    mrn: str

# AI NER Entities
class EncounterEntity(BaseModel):
    type: str  # SYMPTOM, DIAGNOSIS, MEDICATION, DOSAGE, FREQUENCY
    text: str
    confidence: float
    confirmed_by_clinician: bool = False

# Prescriptions
class Prescription(BaseModel):
    medication: str
    dosage: str
    frequency: str
    confirmed_by_clinician: bool = False

# SOAP Notes
class SoapSummary(BaseModel):
    subjective: str = ""
    objective: str = ""
    assessment: str = ""
    plan: str = ""

# Past Encounters
class Encounter(BaseModel):
    encounter_id: str
    date: datetime
    clinician_id: str
    transcript_ref: Optional[str] = None
    soap_summary: SoapSummary
    entities: List[EncounterEntity] = []
    prescriptions: List[Prescription] = []

# Audit Log Entry
class AuditLog(BaseModel):
    actor: str
    action: str
    timestamp: datetime
    patient_id: Optional[str] = None
    details: Optional[str] = None

# Patient Main Model
class Patient(BaseModel):
    patient_id: str
    demographics: Demographics
    encounters: List[Encounter] = []
    audit_log: List[AuditLog] = []

# Request Models
class PatientCreate(BaseModel):
    patient_id: str
    demographics: Demographics

class EncounterFinalize(BaseModel):
    soap_summary: SoapSummary
    entities: List[EncounterEntity]
    prescriptions: List[Prescription]
