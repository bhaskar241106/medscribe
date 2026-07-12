import json
import os
import asyncio
import logging
from datetime import datetime
from typing import List, Optional, Dict, Any
from motor.motor_asyncio import AsyncIOMotorClient
from app.config import MONGODB_URL, DATABASE_NAME, FALLBACK_DB_PATH
from app.models import Patient, Encounter, AuditLog, Demographics

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("medscribe.database")

class DatabaseAdapter:
    def __init__(self):
        self.client = None
        self.db = None
        self.use_fallback = False
        self.fallback_data: Dict[str, Any] = {"patients": [], "audit_logs": []}

    async def connect(self):
        try:
            # Attempt connection to MongoDB with a 2-second timeout
            self.client = AsyncIOMotorClient(MONGODB_URL, serverSelectionTimeoutMS=2000)
            # Try to trigger a command to check if server is reachable
            await self.client.admin.command('ping')
            self.db = self.client[DATABASE_NAME]
            self.use_fallback = False
            logger.info("Successfully connected to MongoDB.")
            
            # Initialize collections / indexes if needed
            await self.db.patients.create_index("patient_id", unique=True)
            await self.db.patients.create_index("encounters.date")
            
            # Seed database if empty
            count = await self.db.patients.count_documents({})
            if count == 0:
                await self._seed_db()
        except Exception as e:
            logger.warning(f"MongoDB connection failed: {e}. Falling back to local JSON database.")
            self.use_fallback = True
            self._load_fallback_db()
            if not self.fallback_data.get("patients"):
                await self._seed_db()

    def _load_fallback_db(self):
        if os.path.exists(FALLBACK_DB_PATH):
            try:
                with open(FALLBACK_DB_PATH, "r") as f:
                    self.fallback_data = json.load(f)
                logger.info(f"Loaded fallback database from {FALLBACK_DB_PATH}")
            except Exception as e:
                logger.error(f"Error reading fallback database: {e}")
                self.fallback_data = {"patients": [], "audit_logs": []}
        else:
            self.fallback_data = {"patients": [], "audit_logs": []}
            self._save_fallback_db()

    def _save_fallback_db(self):
        try:
            with open(FALLBACK_DB_PATH, "w") as f:
                json.dump(self.fallback_data, f, indent=2, default=str)
            logger.info("Saved fallback database state.")
        except Exception as e:
            logger.error(f"Failed to write to fallback database: {e}")

    async def _seed_db(self):
        logger.info("Seeding database with initial clinical demo records...")
        
        # Simple default clinical patient profiles
        initial_patients = [
            Patient(
                patient_id="P1001",
                demographics=Demographics(name="Eleanor Vance", dob="1968-04-12", mrn="MRN-88402-A"),
                encounters=[
                    Encounter(
                        encounter_id="e1b8a209-6bc8-43d9-95e3-057d2fb8df3d",
                        date=datetime(2026, 5, 10, 10, 30),
                        clinician_id="dr_jones",
                        transcript_ref="Local Storage Pointer",
                        soap_summary={
                            "subjective": "Patient Eleanor Vance, 58-year-old female, presents for a follow-up on hypertension. She reports mild fatigue but denies chest pain or headaches.",
                            "objective": "BP: 138/85 mmHg, Pulse: 72 bpm, Resp: 16 bpm, Temp: 98.6 F. Cardiac exam reveals normal S1/S2 without murmurs.",
                            "assessment": "1. Essential hypertension - moderately controlled. 2. Fatigue, subjective.",
                            "plan": "1. Continue Lisinopril 20mg daily. 2. Counsel on low sodium diet and regular exercise. 3. Return in 3 months for blood pressure check."
                        },
                        entities=[
                            {"type": "DIAGNOSIS", "text": "hypertension", "confidence": 0.98, "confirmed_by_clinician": True},
                            {"type": "MEDICATION", "text": "Lisinopril", "confidence": 0.95, "confirmed_by_clinician": True},
                            {"type": "DOSAGE", "text": "20mg", "confidence": 0.96, "confirmed_by_clinician": True},
                            {"type": "FREQUENCY", "text": "daily", "confidence": 0.97, "confirmed_by_clinician": True},
                            {"type": "SYMPTOM", "text": "fatigue", "confidence": 0.92, "confirmed_by_clinician": True}
                        ],
                        prescriptions=[
                            {"medication": "Lisinopril", "dosage": "20mg", "frequency": "daily", "confirmed_by_clinician": True}
                        ]
                    )
                ],
                audit_log=[
                    AuditLog(actor="dr_jones", action="Record Created", timestamp=datetime(2026, 5, 10, 10, 0), patient_id="P1001"),
                    AuditLog(actor="dr_jones", action="Encounter Committed", timestamp=datetime(2026, 5, 10, 11, 0), patient_id="P1001")
                ]
            ),
            Patient(
                patient_id="P1002",
                demographics=Demographics(name="Marcus Sterling", dob="1982-11-23", mrn="MRN-44910-B"),
                encounters=[],
                audit_log=[
                    AuditLog(actor="dr_jones", action="Record Created", timestamp=datetime(2026, 6, 1, 9, 15), patient_id="P1002")
                ]
            ),
            Patient(
                patient_id="P1003",
                demographics=Demographics(name="Amira Kanaan", dob="1995-07-08", mrn="MRN-10294-C"),
                encounters=[],
                audit_log=[
                    AuditLog(actor="dr_jones", action="Record Created", timestamp=datetime(2026, 7, 10, 14, 00), patient_id="P1003")
                ]
            )
        ]

        if not self.use_fallback:
            for patient in initial_patients:
                # Motor insert
                await self.db.patients.insert_one(patient.model_dump())
        else:
            self.fallback_data["patients"] = [p.model_dump() for p in initial_patients]
            # Create default system audit log entries
            for patient in initial_patients:
                for audit in patient.audit_log:
                    self.fallback_data["audit_logs"].append(audit.model_dump())
            self._save_fallback_db()

    def get_status(self) -> str:
        if self.use_fallback:
            return "Local JSON File Database"
        return "MongoDB (Connected)"

    async def list_patients(self) -> List[Dict[str, Any]]:
        if not self.use_fallback:
            cursor = self.db.patients.find({}, {"patient_id": 1, "demographics": 1})
            patients = await cursor.to_list(length=100)
            return patients
        else:
            return [
                {"patient_id": p["patient_id"], "demographics": p["demographics"]}
                for p in self.fallback_data["patients"]
            ]

    async def get_patient(self, patient_id: str) -> Optional[Dict[str, Any]]:
        if not self.use_fallback:
            patient = await self.db.patients.find_one({"patient_id": patient_id})
            return patient
        else:
            for p in self.fallback_data["patients"]:
                if p["patient_id"] == patient_id:
                    return p
            return None

    async def create_patient(self, patient: Patient) -> bool:
        if not self.use_fallback:
            try:
                await self.db.patients.insert_one(patient.model_dump())
                return True
            except Exception as e:
                logger.error(f"Error creating patient: {e}")
                return False
        else:
            # Check duplicates
            for p in self.fallback_data["patients"]:
                if p["patient_id"] == patient.patient_id:
                    return False
            self.fallback_data["patients"].append(patient.model_dump())
            self._save_fallback_db()
            return True

    async def add_encounter(self, patient_id: str, encounter: Encounter) -> bool:
        if not self.use_fallback:
            try:
                result = await self.db.patients.update_one(
                    {"patient_id": patient_id},
                    {"$push": {"encounters": encounter.model_dump()}}
                )
                return result.modified_count > 0
            except Exception as e:
                logger.error(f"Error adding encounter to MongoDB: {e}")
                return False
        else:
            for p in self.fallback_data["patients"]:
                if p["patient_id"] == patient_id:
                    p["encounters"].append(encounter.model_dump())
                    self._save_fallback_db()
                    return True
            return False

    async def add_audit_log(self, audit: AuditLog) -> bool:
        audit_dump = audit.model_dump()
        # Convert timestamp to string if writing to fallback JSON to avoid serialization errors
        if self.use_fallback:
            audit_dump["timestamp"] = audit_dump["timestamp"].isoformat()
            self.fallback_data["audit_logs"].append(audit_dump)
            
            # Also append to the patient's individual audit trail
            for p in self.fallback_data["patients"]:
                if p["patient_id"] == audit.patient_id:
                    p["audit_log"].append(audit_dump)
                    
            self._save_fallback_db()
            return True
        else:
            try:
                # Add to global audit_logs collection (optional, let's keep one)
                if "audit_logs" not in await self.db.list_collection_names():
                    await self.db.create_collection("audit_logs")
                await self.db.audit_logs.insert_one(audit_dump)
                
                # Also append to the specific patient's document audit array
                await self.db.patients.update_one(
                    {"patient_id": audit.patient_id},
                    {"$push": {"audit_log": audit_dump}}
                )
                return True
            except Exception as e:
                logger.error(f"Error writing audit log: {e}")
                return False

    async def get_all_audit_logs(self) -> List[Dict[str, Any]]:
        if not self.use_fallback:
            try:
                cursor = self.db.audit_logs.find().sort("timestamp", -1)
                logs = await cursor.to_list(length=1000)
                # Normalize _id to string
                for l in logs:
                    if "_id" in l:
                        l["_id"] = str(l["_id"])
                return logs
            except Exception as e:
                logger.error(f"Error fetching audit logs from MongoDB: {e}")
                return []
        else:
            logs = sorted(
                self.fallback_data.get("audit_logs", []),
                key=lambda x: x["timestamp"],
                reverse=True
            )
            return logs

# Instantiate a single database manager
db = DatabaseAdapter()
