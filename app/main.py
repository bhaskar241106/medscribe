import os
import html
import uuid
import logging
from datetime import datetime
from fastapi import FastAPI, Depends, HTTPException, status, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from typing import List, Dict, Any, Optional

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("medscribe.main")


from app.config import DEFAULT_USERS
from app.models import (
    UserLogin, Token, Patient, PatientCreate, Encounter, 
    EncounterFinalize, SoapSummary, AuditLog
)
from app.database import db
from app.auth import (
    verify_password, create_access_token, get_current_user, 
    verify_clinician_role, verify_admin_role, log_clinical_event
)
from app.nlp import extract_clinical_entities, parse_soap_note, build_prescriptions, clean_text

app = FastAPI(
    title="MedScribe API",
    description="Secure medical audio summarizer and structured EHR parser backend.",
    version="1.0.0"
)

# CORS Setup
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Database Connection on Startup
@app.on_event("startup")
async def startup_db_client():
    await db.connect()

# Serve static folders
static_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
os.makedirs(static_dir, exist_ok=True)
os.makedirs(os.path.join(static_dir, "css"), exist_ok=True)
os.makedirs(os.path.join(static_dir, "js"), exist_ok=True)

# Helper to escape HTML tags to prevent stored-XSS in clinical notes
def sanitize_html(text: str) -> str:
    if not text:
        return ""
    # Strip basic dangerous tags and escape standard characters
    escaped = html.escape(text)
    return escaped

# Auth Login Endpoint
@app.post("/auth/login", response_model=Token)
async def login(login_data: UserLogin):
    user = DEFAULT_USERS.get(login_data.username)
    if not user or not verify_password(login_data.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    access_token = create_access_token(data={"sub": user["username"], "role": user["role"]})
    
    # Audit log entry for login action
    await log_clinical_event(
        actor=user["username"], 
        action="Clinician Authentication Successful",
        details=f"User {user['username']} logged in successfully with role '{user['role']}'."
    )
    
    return {"access_token": access_token, "token_type": "bearer"}

# Get Current Authenticated User details
@app.get("/auth/me")
async def get_me(current_user: Dict[str, Any] = Depends(get_current_user)):
    return current_user

# List Patients directory
@app.get("/patients")
async def get_patients(current_user: Dict[str, Any] = Depends(verify_clinician_role)):
    patients = await db.list_patients()
    
    # HIPAA Audit log: record read access
    await log_clinical_event(
        actor=current_user["username"],
        action="List Patients Directory",
        details="Accessed list of patient names and demographics."
    )
    return patients

# Get details of a single Patient including encounter history
@app.get("/patients/{patient_id}")
async def get_patient_detail(patient_id: str, current_user: Dict[str, Any] = Depends(verify_clinician_role)):
    patient = await db.get_patient(patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient profile not found.")
    
    # HIPAA Audit log: sensitive patient read access
    await log_clinical_event(
        actor=current_user["username"],
        action="Access Patient Record",
        patient_id=patient_id,
        details=f"Viewed full record for patient {patient['demographics']['name']} (MRN: {patient['demographics']['mrn']})."
    )
    return patient

# Create a new patient
@app.post("/patients", status_code=201)
async def add_new_patient(patient_data: PatientCreate, current_user: Dict[str, Any] = Depends(verify_clinician_role)):
    existing = await db.get_patient(patient_data.patient_id)
    if existing:
        raise HTTPException(status_code=400, detail="Patient ID already exists.")
        
    new_patient = Patient(
        patient_id=patient_data.patient_id,
        demographics=patient_data.demographics,
        encounters=[],
        audit_log=[]
    )
    
    success = await db.create_patient(new_patient)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to create patient profile.")
        
    # HIPAA Audit log: patient profile modification
    await log_clinical_event(
        actor=current_user["username"],
        action="Create Patient Profile",
        patient_id=patient_data.patient_id,
        details=f"Created record for patient {patient_data.demographics.name} (MRN: {patient_data.demographics.mrn})."
    )
    return {"message": "Patient profile successfully created."}

# Commit finalized SOAP note, confirmed entities and prescriptions to the database
@app.post("/patients/{patient_id}/encounters/finalize")
async def finalize_encounter(
    patient_id: str, 
    finalize_data: EncounterFinalize, 
    current_user: Dict[str, Any] = Depends(verify_clinician_role)
):
    patient = await db.get_patient(patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")
        
    # Prevent mass-assignment / SQL / HTML injection by sanitizing all SOAP text entries
    sanitized_soap = SoapSummary(
        subjective=sanitize_html(finalize_data.soap_summary.subjective),
        objective=sanitize_html(finalize_data.soap_summary.objective),
        assessment=sanitize_html(finalize_data.soap_summary.assessment),
        plan=sanitize_html(finalize_data.soap_summary.plan)
    )

    # Sanitize entities and prescriptions
    sanitized_entities = []
    for e in finalize_data.entities:
        sanitized_entities.append({
            "type": sanitize_html(e.type),
            "text": sanitize_html(e.text),
            "confidence": e.confidence,
            "confirmed_by_clinician": e.confirmed_by_clinician
        })
        
    sanitized_prescriptions = []
    for p in finalize_data.prescriptions:
        sanitized_prescriptions.append({
            "medication": sanitize_html(p.medication),
            "dosage": sanitize_html(p.dosage),
            "frequency": sanitize_html(p.frequency),
            "confirmed_by_clinician": p.confirmed_by_clinician
        })
        
    new_encounter = Encounter(
        encounter_id=str(uuid.uuid4()),
        date=datetime.utcnow(),
        clinician_id=current_user["username"],
        transcript_ref="Local Dictation Session",
        soap_summary=sanitized_soap,
        entities=sanitized_entities,
        prescriptions=sanitized_prescriptions
    )
    
    success = await db.add_encounter(patient_id, new_encounter)
    if not success:
        raise HTTPException(status_code=500, detail="Failed to write encounter details to database.")
        
    # HIPAA Audit log: clinical summary committed
    details_str = f"Committed SOAP note and {len(sanitized_entities)} entities."
    await log_clinical_event(
        actor=current_user["username"],
        action="Encounter Summary Committed",
        patient_id=patient_id,
        details=details_str
    )
    
    return {"message": "Encounter committed to EHR successfully.", "encounter_id": new_encounter.encounter_id}

# Fetch Admin Audit Log Trail (restricted to admins)
@app.get("/audit-logs")
async def get_audit_trail(current_user: Dict[str, Any] = Depends(verify_admin_role)):
    logs = await db.get_all_audit_logs()
    
    # Audit log of the audit-log access itself!
    await log_clinical_event(
        actor=current_user["username"],
        action="View System Audit Trail",
        details="Accessed full system security and data audit log report."
    )
    return logs

# Database & System status indicator
@app.get("/system-status")
async def get_system_status():
    return {
        "database_status": db.get_status(),
        "spacy_model": "en_core_web_sm (clinical rule engine matches loaded)",
        "api_status": "Operational",
        "timestamp": datetime.utcnow().isoformat()
    }

# WebSockets Endpoint for Streaming Transcription text
@app.websocket("/ws/encounter/{session_id}")
async def websocket_encounter_endpoint(websocket: WebSocket, session_id: str):
    await websocket.accept()
    # Log connections inside the websocket lifecycle
    logger.info(f"WebSocket client connected to session: {session_id}")
    
    try:
        while True:
            # We receive text packages from client. 
            # In clinical flow, client voice-to-text API or raw audio streams send transcripts.
            # In our client, we utilize the browser's high-fidelity speech recognition and push
            # text chunks in real-time, or allow simulated test strings.
            # The backend parses the incoming text segments, extracts medical terms (NER),
            # segments them into SOAP structure, and replies with structured data.
            data = await websocket.receive_json()
            
            message_type = data.get("type", "transcript_chunk")
            
            if message_type in ["transcript_chunk", "final_transcript"]:
                raw_text = data.get("text", "")
                cleaned = clean_text(raw_text)
                
                # Perform clinical parsing
                entities = extract_clinical_entities(cleaned)
                soap_sections = parse_soap_note(cleaned)
                prescriptions = build_prescriptions(entities)
                
                # Format response payload
                response_payload = {
                    "session_id": session_id,
                    "status": "processing",
                    "text": cleaned,
                    "soap_summary": {
                        "subjective": soap_sections.subjective,
                        "objective": soap_sections.objective,
                        "assessment": soap_sections.assessment,
                        "plan": soap_sections.plan
                    },
                    "entities": [e.model_dump() for e in entities],
                    "prescriptions": [p.model_dump() for p in prescriptions]
                }
                
                # Stream parsed clinical analysis back
                await websocket.send_json(response_payload)
                
    except WebSocketDisconnect:
        logger.info(f"WebSocket client disconnected from session: {session_id}")
    except Exception as e:
        logger.error(f"WebSocket error in session {session_id}: {e}")
        try:
            await websocket.send_json({"error": "Error processing session transcript."})
        except:
            pass

# Serve static site files
@app.get("/")
async def root():
    index_path = os.path.join(static_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "Welcome to MedScribe. Please place index.html in the static folder."}

app.mount("/", StaticFiles(directory=static_dir), name="static")
