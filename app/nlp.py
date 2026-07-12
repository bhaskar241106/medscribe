import spacy
import re
import logging
from typing import List, Dict, Any, Tuple
from app.models import EncounterEntity, Prescription, SoapSummary

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("medscribe.nlp")

# Load spaCy. Try to load en_core_web_sm. Fallback to blank model if not available.
nlp = None
try:
    nlp = spacy.load("en_core_web_sm")
    logger.info("Loaded spaCy en_core_web_sm model.")
except Exception as e:
    logger.warning(f"Could not load en_core_web_sm: {e}. Loading blank english spaCy model.")
    nlp = spacy.blank("en")

# Ensure sentence boundaries are set by adding the sentencizer component if not present
if "sentencizer" not in nlp.pipe_names:
    nlp.add_pipe("sentencizer")

# Define Clinical Reference Vocabulary dictionaries
CLINICAL_VOCAB = {
    "SYMPTOM": [
        "cough", "fever", "headache", "nausea", "fatigue", "chest pain", 
        "shortness of breath", "dyspnea", "sore throat", "congestion", 
        "joint pain", "abdominal pain", "dizziness", "chills", "vomiting", 
        "diarrhea", "rash", "wheezing", "back pain", "myalgia", "weakness"
    ],
    "DIAGNOSIS": [
        "hypertension", "type 2 diabetes", "bronchitis", "asthma", "pneumonia", 
        "anxiety", "depression", "hyperlipidemia", "osteoarthritis", 
        "sinus infection", "covid-19", "flu", "migraine", "gerd", "acid reflux",
        "otitis media", "strep throat", "gout", "hypothyroidism"
    ],
    "MEDICATION": [
        "lisinopril", "metformin", "albuterol", "amoxicillin", "ibuprofen", 
        "aspirin", "atorvastatin", "omeprazole", "levothyroxine", "gabapentin",
        "acetaminophen", "tylenol", "advil", "lipitor", "synthroid", 
        "ventolin", "zithromax", "azithromycin", "prednisone", "losartan"
    ]
}

# Patterns for DOSAGE and FREQUENCY
DOSAGE_REGEX = re.compile(
    r'\b(\d+\s*(?:mg|mg/ml|mcg|ml|grams?|g|puffs?|tablets?|capsules?|units?|drops?|micrograms?|milligrams?|milliliters?))\b',
    re.IGNORECASE
)
FREQUENCY_REGEX = re.compile(
    r'\b(daily|twice\s+(?:a\s+day|daily)|three\s+times\s+(?:a\s+day|daily)|every\s+\d+\s+hours?|at\s+bedtime|q\.?d\.?|b\.?i\.?d\.?|t\.?i\.?d\.?|q\.?i\.?d\.?|p\.?r\.?n\.?|as\s+needed|weekly|once\s+a\s+week)\b',
    re.IGNORECASE
)

def clean_text(text: str) -> str:
    # Clean redundant whitespace
    return " ".join(text.split())

def extract_clinical_entities(text: str) -> List[EncounterEntity]:
    """
    Extracts symptoms, diagnoses, medications, dosages, and frequencies from clinical dictation.
    Returns a list of EncounterEntity objects.
    """
    if not text:
        return []
        
    doc = nlp(text)
    entities: List[EncounterEntity] = []
    
    # 1. Dictionary matches (Symptom, Diagnosis, Medication)
    # We do simple token/phrase matching to keep it light and robust
    text_lower = text.lower()
    
    # Track which spans we have extracted to prevent overlapping/duplicate entities
    extracted_spans: List[Tuple[int, int]] = []

    def is_already_extracted(start: int, end: int) -> bool:
        for s, e in extracted_spans:
            # Overlap check
            if not (end <= s or start >= e):
                return True
        return False

    # Extract dictionary entities
    for category, terms in CLINICAL_VOCAB.items():
        for term in terms:
            # Match word boundaries
            pattern = re.compile(rf'\b{re.escape(term)}\b', re.IGNORECASE)
            for match in pattern.finditer(text):
                start, end = match.span()
                if not is_already_extracted(start, end):
                    entities.append(EncounterEntity(
                        type=category,
                        text=text[start:end],
                        confidence=0.98,
                        confirmed_by_clinician=False
                    ))
                    extracted_spans.append((start, end))

    # 2. Dosage Regex Match
    for match in DOSAGE_REGEX.finditer(text):
        start, end = match.span()
        if not is_already_extracted(start, end):
            entities.append(EncounterEntity(
                type="DOSAGE",
                text=text[start:end],
                confidence=0.95,
                confirmed_by_clinician=False
            ))
            extracted_spans.append((start, end))

    # 3. Frequency Regex Match
    for match in FREQUENCY_REGEX.finditer(text):
        start, end = match.span()
        if not is_already_extracted(start, end):
            entities.append(EncounterEntity(
                type="FREQUENCY",
                text=text[start:end],
                confidence=0.95,
                confirmed_by_clinician=False
            ))
            extracted_spans.append((start, end))

    return entities

def build_prescriptions(entities: List[EncounterEntity]) -> List[Prescription]:
    """
    Tries to link Medication, Dosage, and Frequency entities that occur close together.
    If links aren't clear, lists the Medication with dosage/frequency as editable.
    """
    prescriptions: List[Prescription] = []
    
    # Get all medications
    medications = [e for e in entities if e.type == "MEDICATION"]
    
    # For a simple local v1, let's group adjacent DOSAGE and FREQUENCY tags to medications.
    # Alternatively, list each medication, and look for any dosage/frequency anywhere in the session, 
    # letting the user refine it.
    dosages = [e for e in entities if e.type == "DOSAGE"]
    frequencies = [e for e in entities if e.type == "FREQUENCY"]
    
    # Match by order or simple proximity
    for i, med in enumerate(medications):
        dosage_text = dosages[i].text if i < len(dosages) else ""
        freq_text = frequencies[i].text if i < len(frequencies) else ""
        
        prescriptions.append(Prescription(
            medication=med.text,
            dosage=dosage_text,
            frequency=freq_text,
            confirmed_by_clinician=False
        ))
        
    return prescriptions

def parse_soap_note(text: str) -> SoapSummary:
    """
    Analyzes the dictation text and splits it into SOAP sections:
    - Subjective (Patient symptoms, histories, complaints)
    - Objective (Measurements, Vitals, Physical findings)
    - Assessment (Diagnoses, Clinician impressions)
    - Plan (Next steps, Prescriptions, Referrals)
    """
    if not text:
        return SoapSummary()

    # Normalize newlines and structure
    lines = text.split('\n')
    
    # Track state if clinician explicitly said sections
    subjective_lines = []
    objective_lines = []
    assessment_lines = []
    plan_lines = []
    
    current_section = "subjective" # Default
    
    section_patterns = {
        "subjective": re.compile(r'\b(subjective|history\s+of\s+present\s+illness|hpi|chief\s+complaint|s:)\b', re.IGNORECASE),
        "objective": re.compile(r'\b(objective|physical\s+exam|vitals|o:)\b', re.IGNORECASE),
        "assessment": re.compile(r'\b(assessment|diagnosis|impression|a:)\b', re.IGNORECASE),
        "plan": re.compile(r'\b(plan|treatment|recommendations|p:)\b', re.IGNORECASE)
    }

    for line in lines:
        cleaned_line = line.strip()
        if not cleaned_line:
            continue
            
        # Check if line marks a section transition
        transitioned = False
        for section, pattern in section_patterns.items():
            if pattern.match(cleaned_line):
                current_section = section
                # Remove the section header from the text
                cleaned_line = pattern.sub("", cleaned_line).strip(" :")
                transitioned = True
                break
                
        if transitioned and not cleaned_line:
            continue
            
        if current_section == "subjective":
            subjective_lines.append(cleaned_line)
        elif current_section == "objective":
            objective_lines.append(cleaned_line)
        elif current_section == "assessment":
            assessment_lines.append(cleaned_line)
        elif current_section == "plan":
            plan_lines.append(cleaned_line)

    # If no explicit sections were detected (i.e. all text went to subjective),
    # let's run a heuristic sentence parser to build a smart SOAP note!
    if len(subjective_lines) > 0 and len(objective_lines) == 0 and len(assessment_lines) == 0 and len(plan_lines) == 0:
        full_text = " ".join(subjective_lines)
        # Parse using spaCy sentences
        doc = nlp(full_text)
        
        subjective_lines = []
        objective_lines = []
        assessment_lines = []
        plan_lines = []
        
        # Simple clinical keyword categorizer per sentence
        for sent in doc.sents:
            sent_text = sent.text.strip()
            sent_lower = sent_text.lower()
            
            # Objective markers (vitals, measurements, clinical exam phrases)
            objective_markers = ["bp", "blood pressure", "bpm", "pulse", "temp", "grade", "clear to", "exam", "rhythm", "murmur", "kg", "lbs", "physical", "auscultation"]
            # Assessment markers
            assessment_markers = ["diagnosed with", "assessment", "impression", "stable", "bronchitis", "hypertension", "diabetes", "infection", "chronic", "acute"]
            # Plan markers
            plan_markers = ["prescribed", "prescribe", "take", "referred", "refer", "follow up", "return in", "mg", "daily", "twice a day", "should start"]
            
            if any(marker in sent_lower for marker in objective_markers):
                objective_lines.append(sent_text)
            elif any(marker in sent_lower for marker in plan_markers):
                plan_lines.append(sent_text)
            elif any(marker in sent_lower for marker in assessment_markers):
                assessment_lines.append(sent_text)
            else:
                subjective_lines.append(sent_text)

    return SoapSummary(
        subjective=" ".join(subjective_lines) if subjective_lines else "No subjective complaints noted.",
        objective=" ".join(objective_lines) if objective_lines else "Physical exam normal / Vitals deferred.",
        assessment=" ".join(assessment_lines) if assessment_lines else "Impression deferred.",
        plan=" ".join(plan_lines) if plan_lines else "No specific follow-up plan scheduled."
    )
