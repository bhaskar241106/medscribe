# MedScribe — Ambient Clinical Audio Summarizer & EHR Auto-Parser

MedScribe is a bedside-ready clinical dictation tool that transcribes patient encounters, automatically structures clinical narratives into standard SOAP notes, and parses safety-critical elements (symptoms, diagnoses, medications, dosages, frequencies) using a rule-based spaCy clinical pipeline.

Designed under **editorial minimalism** rules (inspired by Awwwards winners), the UI/UX features high-contrast typography, clear tabular alignments, zero neon elements, and a transparent **Review-before-Commit** safety dashboard.

---

## Technical Stack & Architecture

### 1. Frontend Workstation
- **Interface**: Clean HTML5 semantic layout.
- **Styling**: Vanilla CSS utilizing CSS variables, fine structural borders (`0.5px` charcoal), and fluid layouts focused on clinical clarity.
- **Audio Capture**: Web Audio API with a low-decibel visual wave tracker.
- **Incremental ASR Feed**: Integrates client-side speech recognition streaming text directly to backend WebSocket connections.
- **Markdown SOAP Renderer**: Real-time markdown rendering using `marked.js` in a clean typographic preview panel.

### 2. FastAPI Backend
- **Gateway**: Serves patient demographics, OAuth2 credential validations, and committed SOAP encounters.
- **WebSocket Route (`/ws/encounter/{session_id}`)**: Handles incoming incremental transcripts, processes them through NLP, and returns structured data.
- **HIPAA Audit Trail**: Every patient access, creation, and record commit is logged with actor, timestamp, patient ID, and specific details.
- **Sanitization Filters**: Input values are strictly structured using Pydantic; outputs are sanitized against HTML/XSS injection.

### 3. Database Layer
- **Default Database**: MongoDB async integration (via Motor client).
- **Zero-Dependency Fallback**: Automatically falls back to a thread-safe local JSON database (`db_fallback.json`) if MongoDB is unreachable, ensuring instant local runnability.

### 4. AI Clinical NLP
- **Engine**: Powered by spaCy (`en_core_web_sm`).
- **Entity Extractor**: Rule-based matchers detect:
  - `SYMPTOM` (complaints, pain locations)
  - `DIAGNOSIS` (clinical conclusions)
  - `MEDICATION` (pharmaceutical terms)
  - `DOSAGE` (matching concentrations and unit volumes)
  - `FREQUENCY` (administration intervals)
- **SOAP Divider**: Sentiment/keyword-based segmenter splits freeform speech into Subjective, Objective, Assessment, and Plan text blocks dynamically.

---

## Quick Start Guide

### Setup & Run
To run the server, execute the bootstrap script from the workspace directory. It will automatically check for a Python virtualenv, install dependencies, download the spaCy model, and start the development server.

```powershell
python run.py
```

Open your browser and navigate to: **[http://localhost:8000](http://localhost:8000)**

---

## Demo Credentials & Access Roles

### 1. Clinician (Write & Dictate Encounters)
- **Clinician ID**: `dr_jones`
- **Password**: `clinician123`
- **Permissions**: Full workspace dictation, patient creations, entity validation reviews, and EHR commits.

### 2. Administrator (HIPAA Security Auditor)
- **User ID**: `admin_alex`
- **Password**: `admin123`
- **Permissions**: View full system security logs and access histories.

---

## Security, Compliance & Data Safety

- **Audit Trail Accountability**: In accordance with HIPAA guidelines, every lookup of patient data is audited. Administrators can query these entries directly from the **Audit Trails** workspace tab.
- **Review before Commit UX**: To protect against AI hallucinations, all parsed clinical parameters (e.g. prescription dosages) are visually color-coded as *AI Suggested* (rust-red warning badge) until clicked and checked by the clinician, which sets them to *Confirmed* (sage green check badge). Committed files require confirmation.
- **Stored XSS Protections**: SOAP notes are cleaned, and dangerous tokens are filtered before writing to database collections.
