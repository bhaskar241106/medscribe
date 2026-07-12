// MedScribe Frontend Application Controller

// State Management
let state = {
    token: localStorage.getItem("medscribe_token") || null,
    user: null,
    patients: [],
    activePatient: null,
    recording: false,
    secondsRecorded: 0,
    timerInterval: null,
    accumulatedTranscript: "",
    entities: [],
    prescriptions: [],
    websocket: null,
    // Web Audio visualizer variables
    audioContext: null,
    analyser: null,
    audioStream: null,
    animationFrameId: null,
    speechRecognition: null
};

// API Endpoint Base Url
const API_URL = window.location.origin;

// DOM Elements
const authOverlay = document.getElementById("auth-overlay");
const loginForm = document.getElementById("login-form");
const authError = document.getElementById("auth-error");
const appContainer = document.getElementById("app-container");
const userDisplayName = document.getElementById("user-display-name");
const patientList = document.getElementById("patient-list");
const btnLogout = document.getElementById("btn-logout");

// Workspace Banner Elements
const bannerPatientName = document.getElementById("banner-patient-name");
const bannerPatientMrn = document.getElementById("banner-patient-mrn");
const bannerPatientDob = document.getElementById("banner-patient-dob");
const btnNewPatient = document.getElementById("btn-new-patient");

// Navigation Views
const navWorkspace = document.getElementById("nav-workspace");
const navAudit = document.getElementById("nav-audit");
const workspaceView = document.getElementById("workspace-view");
const auditView = document.getElementById("audit-view");

// Recording Elements
const btnRecord = document.getElementById("btn-record");
const btnStop = document.getElementById("btn-stop");
const recordingBadge = document.getElementById("recording-badge");
const recordingStatusText = document.getElementById("recording-status-text");
const recordingTimer = document.getElementById("recording-timer");
const waveformCanvas = document.getElementById("waveform-canvas");
const btnClearTranscript = document.getElementById("btn-clear-transcript");
const transcriptContent = document.getElementById("transcript-content");

// SOAP Editor & Tab Elements
const soapSubjective = document.getElementById("soap-subjective");
const soapObjective = document.getElementById("soap-objective");
const soapAssessment = document.getElementById("soap-assessment");
const soapPlan = document.getElementById("soap-plan");
const soapPreviewMode = document.getElementById("soap-preview-mode");
const soapEditMode = document.getElementById("soap-edit-mode");
const tabButtons = document.querySelectorAll(".tab-btn");

// Entity Review UI Elements
const entitySymptoms = document.getElementById("entity-list-symptoms");
const entityDiagnoses = document.getElementById("entity-list-diagnoses");
const entityRx = document.getElementById("entity-list-rx");
const btnCommitEhr = document.getElementById("btn-commit-ehr");

// Audit Trails Table
const auditTbody = document.getElementById("audit-tbody");
const btnRefreshAudit = document.getElementById("btn-refresh-audit");

// Patient Modal Elements
const patientModal = document.getElementById("patient-modal");
const newPatientForm = document.getElementById("new-patient-form");
const btnCloseModal = document.getElementById("btn-close-modal");
const btnCancelPatient = document.getElementById("btn-cancel-patient");

// System Badges
const dbStatusBadge = document.getElementById("db-status-badge");

// Initialize application on load
window.addEventListener("DOMContentLoaded", () => {
    initApp();
});

// Setup Initial Application States & Event Listeners
async function initApp() {
    setupEventListeners();
    setupCanvas();
    await checkSystemStatus();
    
    if (state.token) {
        const authenticated = await fetchUserDetails();
        if (authenticated) {
            showWorkstation();
        } else {
            showLogin();
        }
    } else {
        showLogin();
    }
}

// Check backend DB status
async function checkSystemStatus() {
    try {
        const res = await fetch(`${API_URL}/system-status`);
        if (res.ok) {
            const data = await res.json();
            dbStatusBadge.innerHTML = `<i class="fa-solid fa-database"></i> Database: ${data.database_status}`;
        }
    } catch (e) {
        dbStatusBadge.innerHTML = `<i class="fa-solid fa-database"></i> Database: Connecting...`;
    }
}

// Bind Element Listeners
function setupEventListeners() {
    // Auth Form
    loginForm.addEventListener("submit", handleLogin);
    btnLogout.addEventListener("click", handleLogout);
    
    // Sidebar Tabs
    navWorkspace.addEventListener("click", () => switchView("workspace"));
    navAudit.addEventListener("click", () => switchView("audit"));
    
    // Modal controls
    btnNewPatient.addEventListener("click", () => patientModal.classList.remove("hidden"));
    btnCloseModal.addEventListener("click", () => patientModal.classList.add("hidden"));
    btnCancelPatient.addEventListener("click", () => patientModal.classList.add("hidden"));
    newPatientForm.addEventListener("submit", handleCreatePatient);
    
    // Recording controls
    btnRecord.addEventListener("click", startRecording);
    btnStop.addEventListener("click", stopRecording);
    btnClearTranscript.addEventListener("click", clearWorkspace);
    
    // SOAP Editor Textareas Real-time Markdown sync
    [soapSubjective, soapObjective, soapAssessment, soapPlan].forEach(textarea => {
        textarea.addEventListener("input", updateSoapPreview);
    });
    
    // SOAP Tabs Toggle (Edit vs Preview)
    tabButtons.forEach(btn => {
        btn.addEventListener("click", (e) => {
            tabButtons.forEach(t => t.classList.remove("active"));
            e.currentTarget.classList.add("active");
            
            const targetTab = e.currentTarget.getAttribute("data-tab");
            if (targetTab === "edit-mode") {
                soapEditMode.classList.add("active");
                soapPreviewMode.classList.remove("active");
            } else {
                soapEditMode.classList.remove("active");
                soapPreviewMode.classList.add("active");
                updateSoapPreview();
            }
        });
    });
    
    // Commit EHR summary
    btnCommitEhr.addEventListener("click", commitEncounterToEhr);
    
    // Refresh admin audits
    btnRefreshAudit.addEventListener("click", fetchAuditLogs);
}

// Handle Login Form Submissions
async function handleLogin(e) {
    e.preventDefault();
    authError.classList.add("hidden");
    
    const usernameInput = document.getElementById("username").value;
    const passwordInput = document.getElementById("password").value;
    
    try {
        const response = await fetch(`${API_URL}/auth/login`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username: usernameInput, password: passwordInput })
        });
        
        if (!response.ok) {
            const err = await response.json();
            throw new Error(err.detail || "Authentication Failed");
        }
        
        const data = await response.json();
        state.token = data.access_token;
        localStorage.setItem("medscribe_token", data.access_token);
        
        const authenticated = await fetchUserDetails();
        if (authenticated) {
            showWorkstation();
        }
    } catch (err) {
        authError.innerText = err.message;
        authError.classList.remove("hidden");
    }
}

// Fetch user profile and confirm role access
async function fetchUserDetails() {
    try {
        const response = await fetch(`${API_URL}/auth/me`, {
            headers: { "Authorization": `Bearer ${state.token}` }
        });
        
        if (!response.ok) {
            throw new Error("Invalid session token");
        }
        
        state.user = await response.json();
        userDisplayName.innerText = state.user.name;
        
        // Show/Hide administrator pathways
        if (state.user.role === "admin") {
            navAudit.classList.remove("admin-only");
        } else {
            navAudit.classList.add("admin-only");
        }
        
        return true;
    } catch (e) {
        handleLogout();
        return false;
    }
}

// User Logouts
function handleLogout() {
    state.token = null;
    state.user = null;
    localStorage.removeItem("medscribe_token");
    
    // Clean inputs
    document.getElementById("username").value = "";
    document.getElementById("password").value = "";
    
    appContainer.classList.add("hidden");
    authOverlay.classList.remove("hidden");
}

// Transition into workstation view
async function showWorkstation() {
    authOverlay.classList.add("hidden");
    appContainer.classList.remove("hidden");
    switchView("workspace");
    await fetchPatientsList();
}

// Show auth overlays
function showLogin() {
    appContainer.classList.add("hidden");
    authOverlay.classList.remove("hidden");
}

// Switch view tabs
function switchView(viewName) {
    if (viewName === "workspace") {
        navWorkspace.classList.add("active");
        navAudit.classList.remove("active");
        workspaceView.classList.remove("hidden");
        auditView.classList.add("hidden");
    } else {
        navWorkspace.classList.remove("active");
        navAudit.classList.add("active");
        workspaceView.classList.add("hidden");
        auditView.classList.remove("hidden");
        fetchAuditLogs();
    }
}

// Load patient index from server
async function fetchPatientsList() {
    try {
        const res = await fetch(`${API_URL}/patients`, {
            headers: { "Authorization": `Bearer ${state.token}` }
        });
        
        if (res.ok) {
            state.patients = await res.json();
            renderPatientsList();
        }
    } catch (e) {
        console.error("Error loading patients directory: ", e);
    }
}

// Render Patients sidebar directory list
function renderPatientsList() {
    patientList.innerHTML = "";
    
    if (state.patients.length === 0) {
        patientList.innerHTML = `<li style="font-style:italic;color:var(--text-muted);">No patients loaded</li>`;
        return;
    }
    
    state.patients.forEach(p => {
        const li = document.createElement("li");
        li.setAttribute("data-id", p.patient_id);
        
        if (state.activePatient && state.activePatient.patient_id === p.patient_id) {
            li.classList.add("active");
        }
        
        li.innerHTML = `
            <span>${p.demographics.name}</span>
            <span class="mrn-tag">${p.demographics.mrn}</span>
        `;
        
        li.addEventListener("click", () => selectPatient(p.patient_id));
        patientList.appendChild(li);
    });
}

// Load patient detail
async function selectPatient(patientId) {
    try {
        const res = await fetch(`${API_URL}/patients/${patientId}`, {
            headers: { "Authorization": `Bearer ${state.token}` }
        });
        
        if (res.ok) {
            state.activePatient = await res.json();
            
            // Re-render sidebar active highlight
            document.querySelectorAll("#patient-list li").forEach(li => {
                if (li.getAttribute("data-id") === patientId) {
                    li.classList.add("active");
                } else {
                    li.classList.remove("active");
                }
            });
            
            // Populate workspace banner
            bannerPatientName.innerText = state.activePatient.demographics.name;
            bannerPatientMrn.innerText = state.activePatient.demographics.mrn;
            bannerPatientDob.innerText = state.activePatient.demographics.dob;
            
            // Enable Commit button if data is loaded, else leave disabled until we record/edit
            clearWorkspace(false); // Clear inputs but keep patient info active
        }
    } catch (e) {
        console.error("Error loading patient file: ", e);
    }
}

// Create new patient
async function handleCreatePatient(e) {
    e.preventDefault();
    
    const pId = document.getElementById("new-patient-id").value;
    const pName = document.getElementById("new-patient-name").value;
    const pDob = document.getElementById("new-patient-dob").value;
    const pMrn = document.getElementById("new-patient-mrn").value;
    
    const payload = {
        patient_id: pId,
        demographics: { name: pName, dob: pDob, mrn: pMrn }
    };
    
    try {
        const res = await fetch(`${API_URL}/patients`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": `Bearer ${state.token}`
            },
            body: JSON.stringify(payload)
        });
        
        if (res.ok) {
            patientModal.classList.add("hidden");
            newPatientForm.reset();
            await fetchPatientsList();
            await selectPatient(pId);
        } else {
            const err = await res.json();
            alert(err.detail || "Failed to create patient");
        }
    } catch (e) {
        alert("Network error creating patient");
    }
}

// Set up waveform canvas parameters
function setupCanvas() {
    const dpr = window.devicePixelRatio || 1;
    const rect = waveformCanvas.getBoundingClientRect();
    waveformCanvas.width = rect.width * dpr;
    waveformCanvas.height = rect.height * dpr;
    
    state.canvasCtx = waveformCanvas.getContext("2d");
    state.canvasCtx.scale(dpr, dpr);
    
    drawWaveformStatic();
}

// Draw static placeholder wave
function drawWaveformStatic() {
    const ctx = state.canvasCtx;
    const width = waveformCanvas.width / (window.devicePixelRatio || 1);
    const height = waveformCanvas.height / (window.devicePixelRatio || 1);
    
    ctx.clearRect(0, 0, width, height);
    ctx.strokeStyle = "#dfddd7"; // Subtle color
    ctx.lineWidth = 1;
    
    ctx.beginPath();
    ctx.moveTo(0, height / 2);
    ctx.lineTo(width, height / 2);
    ctx.stroke();
}

// Initialize real-time audio visualization
async function startVisualizer(stream) {
    state.audioContext = new (window.AudioContext || window.webkitAudioContext)();
    state.analyser = state.audioContext.createAnalyser();
    const source = state.audioContext.createMediaStreamSource(stream);
    source.connect(state.analyser);
    state.analyser.fftSize = 256;
    
    const bufferLength = state.analyser.frequencyBinCount;
    const dataArray = new Uint8Array(bufferLength);
    
    const ctx = state.canvasCtx;
    const width = waveformCanvas.width / (window.devicePixelRatio || 1);
    const height = waveformCanvas.height / (window.devicePixelRatio || 1);
    
    function draw() {
        if (!state.recording) return;
        
        state.animationFrameId = requestAnimationFrame(draw);
        state.analyser.getByteFrequencyData(dataArray);
        
        ctx.clearRect(0, 0, width, height);
        
        // Solid white background
        ctx.fillStyle = "#faf9f6";
        ctx.fillRect(0, 0, width, height);
        
        // Draw Awwwards-style editorial fine wave
        ctx.beginPath();
        ctx.strokeStyle = "#566851"; // Sage green accent line
        ctx.lineWidth = 1.5;
        
        const sliceWidth = width / bufferLength;
        let x = 0;
        
        for (let i = 0; i < bufferLength; i++) {
            const v = dataArray[i] / 128.0;
            // Map amplitude symmetrically
            const y = (v * height / 2) - (height / 4) + (Math.sin(i * 0.15 + Date.now() * 0.01) * 3);
            
            if (i === 0) {
                ctx.moveTo(x, y);
            } else {
                ctx.lineTo(x, y);
            }
            
            x += sliceWidth;
        }
        
        // Draw standard flat center line
        ctx.lineTo(width, height / 2);
        ctx.stroke();
    }
    
    draw();
}

// Open WebSockets connection for transcription session
function openWebSocketSession(sessionId) {
    // Protocol matches wss:// for TLS or ws:// for dev
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const socketUrl = `${protocol}//${window.location.host}/ws/encounter/${sessionId}`;
    
    state.websocket = new WebSocket(socketUrl);
    
    state.websocket.onopen = () => {
        console.log("WebSocket dictation pipeline active: ", sessionId);
    };
    
    state.websocket.onmessage = (event) => {
        const payload = JSON.parse(event.data);
        if (payload.error) {
            console.error("WS Engine error: ", payload.error);
            return;
        }
        
        // Update parsing content from backend NLP results
        updateClinicalWorkspace(payload);
    };
    
    state.websocket.onclose = () => {
        console.log("WebSocket dictation pipeline closed.");
    };
}

// Start recording clinician encounter
async function startRecording() {
    if (!state.activePatient) {
        alert("Please select a patient from the list before starting the dictation summarizer.");
        return;
    }
    
    try {
        state.audioStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
        console.warn("Microphone access blocked. Activating clinical Dictation Mock demo mode.");
        startMockDictationDemo();
        return;
    }
    
    // Set Recording States
    state.recording = true;
    btnRecord.classList.add("hidden");
    btnStop.classList.remove("hidden");
    
    recordingBadge.classList.add("active");
    recordingBadge.classList.remove("inactive");
    recordingStatusText.innerText = "Ambient Listening";
    
    // Reset inputs
    clearWorkspace(false);
    
    // Create socket session ID
    const sessionId = uuidv4();
    openWebSocketSession(sessionId);
    
    // Start canvas wave visualizer
    await startVisualizer(state.audioStream);
    
    // Start stopwatch timer
    state.secondsRecorded = 0;
    recordingTimer.innerText = "00:00";
    state.timerInterval = setInterval(() => {
        state.secondsRecorded++;
        const mins = String(Math.floor(state.secondsRecorded / 60)).padStart(2, "0");
        const secs = String(state.secondsRecorded % 60).padStart(2, "0");
        recordingTimer.innerText = `${mins}:${secs}`;
    }, 1000);
    
    // Standard Speech recognition setup (Client-side streaming backup)
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SpeechRecognition) {
        state.speechRecognition = new SpeechRecognition();
        state.speechRecognition.continuous = true;
        state.speechRecognition.interimResults = true;
        state.speechRecognition.lang = "en-US";
        
        state.speechRecognition.onresult = (event) => {
            let interimTranscript = "";
            let finalTranscript = "";
            
            for (let i = event.resultIndex; i < event.results.length; ++i) {
                if (event.results[i].isFinal) {
                    finalTranscript += event.results[i][0].transcript;
                } else {
                    interimTranscript += event.results[i][0].transcript;
                }
            }
            
            if (finalTranscript) {
                state.accumulatedTranscript += " " + finalTranscript;
            }
            
            const currentFullText = state.accumulatedTranscript + " " + interimTranscript;
            
            // Push text chunk via WebSocket to backend NLP pipeline
            if (state.websocket && state.websocket.readyState === WebSocket.OPEN) {
                state.websocket.send(JSON.stringify({
                    type: "transcript_chunk",
                    text: currentFullText
                }));
            }
        };
        
        state.speechRecognition.onerror = (e) => {
            console.error("Speech Recognition Error: ", e);
        };
        
        state.speechRecognition.onend = () => {
            // Keep speech recognition listening during the recording duration
            if (state.recording) {
                try {
                    state.speechRecognition.start();
                } catch (e) {}
            }
        };
        
        state.speechRecognition.start();
    } else {
        console.warn("Web Speech API not supported in this browser. Dictate using typing or mock mode.");
        // We can display a custom banner or allow input
        transcriptContent.innerHTML = `<span style="color:var(--text-muted);font-style:italic;">Speech API unsupported on browser. Simulating clinical encounter...</span>`;
        // Inject a simulated transcript
        setTimeout(startMockDictationDemo, 1000);
    }
}

// Stop ambient session recording
function stopRecording() {
    state.recording = false;
    
    // Stop timers
    clearInterval(state.timerInterval);
    
    // Clean DOM buttons
    btnRecord.classList.remove("hidden");
    btnStop.classList.add("hidden");
    
    recordingBadge.classList.remove("active");
    recordingBadge.classList.add("inactive");
    recordingStatusText.innerText = "Finalizing Analysis";
    
    // Stop microphone stream
    if (state.audioStream) {
        state.audioStream.getTracks().forEach(track => track.stop());
    }
    
    // Stop visualizer loop
    if (state.animationFrameId) {
        cancelAnimationFrame(state.animationFrameId);
    }
    
    // Close Web Audio context
    if (state.audioContext && state.audioContext.state !== "closed") {
        state.audioContext.close();
    }
    
    // Stop Speech recognizer
    if (state.speechRecognition) {
        state.speechRecognition.onend = null;
        state.speechRecognition.stop();
    }
    
    // Send final check packet to socket
    if (state.websocket && state.websocket.readyState === WebSocket.OPEN) {
        state.websocket.send(JSON.stringify({
            type: "final_transcript",
            text: state.accumulatedTranscript
        }));
        
        // Wait a second for final NLP packet before closing
        setTimeout(() => {
            if (state.websocket) {
                state.websocket.close();
            }
            recordingStatusText.innerText = "Completed";
        }, 1000);
    } else {
        recordingStatusText.innerText = "Completed";
    }
    
    drawWaveformStatic();
    btnCommitEhr.removeAttribute("disabled");
}

// Fallback Mock Clinical Encounter generator for demo purposes
function startMockDictationDemo() {
    state.recording = true;
    btnRecord.classList.add("hidden");
    btnStop.classList.remove("hidden");
    recordingBadge.classList.add("active");
    recordingBadge.classList.remove("inactive");
    recordingStatusText.innerText = "Mock Ambient Summarizing";
    
    clearWorkspace(false);
    
    // Open WebSocket
    const sessionId = uuidv4();
    openWebSocketSession(sessionId);
    
    // Simple mock waveform pulsing lines
    const ctx = state.canvasCtx;
    const width = waveformCanvas.width / (window.devicePixelRatio || 1);
    const height = waveformCanvas.height / (window.devicePixelRatio || 1);
    
    function drawMock() {
        if (!state.recording) return;
        state.animationFrameId = requestAnimationFrame(drawMock);
        
        ctx.clearRect(0, 0, width, height);
        ctx.fillStyle = "#faf9f6";
        ctx.fillRect(0, 0, width, height);
        
        ctx.beginPath();
        ctx.strokeStyle = "#566851";
        ctx.lineWidth = 1;
        
        ctx.moveTo(0, height / 2);
        for (let i = 0; i < width; i++) {
            const y = height / 2 + Math.sin(i * 0.05 + Date.now() * 0.015) * (Math.sin(Date.now() * 0.003) * 12);
            ctx.lineTo(i, y);
        }
        ctx.stroke();
    }
    drawMock();

    // Steps of standard clinical phrases
    const demoTexts = [
        "Patient Eleanor Vance presents today complaining of severe cough and headaches for five days.",
        "She also notes occasional subjective fever and fatigue during the day.",
        "BP was measured in clinic at 142/90 which is slightly elevated.",
        "Clinician assessment: confirmed mild acute bronchitis and hypertension.",
        "Plan is to prescribe Lisinopril 20mg daily for blood pressure control, and Albuterol 2 puffs every 4 hours for cough relief."
    ];
    
    let currentStep = 0;
    state.accumulatedTranscript = "";
    
    state.secondsRecorded = 0;
    recordingTimer.innerText = "00:00";
    state.timerInterval = setInterval(() => {
        state.secondsRecorded++;
        const mins = String(Math.floor(state.secondsRecorded / 60)).padStart(2, "0");
        const secs = String(state.secondsRecorded % 60).padStart(2, "0");
        recordingTimer.innerText = `${mins}:${secs}`;
    }, 1000);

    const textInterval = setInterval(() => {
        if (currentStep >= demoTexts.length || !state.recording) {
            clearInterval(textInterval);
            if (state.recording) {
                stopRecording();
            }
            return;
        }
        
        state.accumulatedTranscript += (state.accumulatedTranscript ? " " : "") + demoTexts[currentStep];
        
        // Push fake transcription chunk to WebSocket
        if (state.websocket && state.websocket.readyState === WebSocket.OPEN) {
            state.websocket.send(JSON.stringify({
                type: "transcript_chunk",
                text: state.accumulatedTranscript
            }));
        }
        
        currentStep++;
    }, 3000);
}

// Receive WebSocket packet and update UI panel
function updateClinicalWorkspace(payload) {
    if (!payload) return;
    
    // 1. Render Transcript Text
    transcriptContent.innerText = payload.text;
    transcriptContent.classList.remove("transcript-placeholder");
    
    // 2. Populate SOAP Note editors
    if (payload.soap_summary) {
        soapSubjective.value = payload.soap_summary.subjective;
        soapObjective.value = payload.soap_summary.objective;
        soapAssessment.value = payload.soap_summary.assessment;
        soapPlan.value = payload.soap_summary.plan;
        
        updateSoapPreview();
    }
    
    // 3. Build AI Entities Chips
    if (payload.entities) {
        state.entities = payload.entities;
        renderSymptomAndDiagnosisChips();
    }
    
    if (payload.prescriptions) {
        state.prescriptions = payload.prescriptions;
        renderPrescriptionCards();
    }
}

// Render Symptom and Diagnosis Tags
function renderSymptomAndDiagnosisChips() {
    // Clear lists
    entitySymptoms.innerHTML = "";
    entityDiagnoses.innerHTML = "";
    
    const symptoms = state.entities.filter(e => e.type === "SYMPTOM");
    const diagnoses = state.entities.filter(e => e.type === "DIAGNOSIS");
    
    if (symptoms.length === 0) {
        entitySymptoms.innerHTML = `<p class="entity-empty-placeholder">No symptoms extracted</p>`;
    } else {
        symptoms.forEach((item, index) => {
            const chip = createEntityChip(item, "SYMPTOM", index);
            entitySymptoms.appendChild(chip);
        });
    }
    
    if (diagnoses.length === 0) {
        entityDiagnoses.innerHTML = `<p class="entity-empty-placeholder">No diagnoses extracted</p>`;
    } else {
        diagnoses.forEach((item, index) => {
            const chip = createEntityChip(item, "DIAGNOSIS", index);
            entityDiagnoses.appendChild(chip);
        });
    }
}

// Create editable entity chip
function createEntityChip(item, type, index) {
    const chip = document.createElement("div");
    chip.className = `clinical-chip ${item.confirmed_by_clinician ? 'confirmed' : 'suggested'}`;
    
    const confidencePercent = Math.round(item.confidence * 100);
    
    chip.innerHTML = `
        <span class="chip-text">${escapeHtml(item.text)}</span>
        <span class="chip-confidence">${confidencePercent}%</span>
        ${item.confirmed_by_clinician ? '<i class="fa-solid fa-check"></i>' : '<i class="fa-solid fa-triangle-exclamation" style="font-size:0.7rem;"></i>'}
    `;
    
    // Add Click listener to toggle confirmation
    chip.addEventListener("click", () => {
        // Toggle state
        item.confirmed_by_clinician = !item.confirmed_by_clinician;
        renderSymptomAndDiagnosisChips();
    });
    
    return chip;
}

// Render Prescriptions in Rx column
function renderPrescriptionCards() {
    entityRx.innerHTML = "";
    
    if (state.prescriptions.length === 0) {
        entityRx.innerHTML = `<p class="entity-empty-placeholder">No prescriptions matched</p>`;
        return;
    }
    
    state.prescriptions.forEach((rx, index) => {
        const card = document.createElement("div");
        card.className = `rx-card ${rx.confirmed_by_clinician ? 'confirmed' : 'suggested'}`;
        
        card.innerHTML = `
            <div class="rx-row-name">${escapeHtml(rx.medication)}</div>
            <div class="rx-row-details">
                <span>Dose: ${escapeHtml(rx.dosage || "—")}</span>
                <span>Freq: ${escapeHtml(rx.frequency || "—")}</span>
            </div>
            <div style="align-self: flex-end; font-size: 0.75rem; color: ${rx.confirmed_by_clinician ? 'var(--accent-sage)' : 'var(--accent-rust)'}">
                ${rx.confirmed_by_clinician ? 'Verified <i class="fa-solid fa-circle-check"></i>' : 'Review suggested <i class="fa-solid fa-circle-question"></i>'}
            </div>
        `;
        
        card.addEventListener("click", () => {
            rx.confirmed_by_clinician = !rx.confirmed_by_clinician;
            renderPrescriptionCards();
        });
        
        entityRx.appendChild(card);
    });
}

// Sync values to markdown body
function updateSoapPreview() {
    const mdContent = `
### Subjective
${soapSubjective.value || "*No subjective history noted.*"}

### Objective
${soapObjective.value || "*Physical exam measurements deferred.*"}

### Assessment
${soapAssessment.value || "*Impression details deferred.*"}

### Plan
${soapPlan.value || "*No follow-up action planned.*"}
    `;
    
    // Render Markdown using marked.js
    soapPreviewMode.innerHTML = marked.parse(mdContent);
}

// Clear active workspace settings
function clearWorkspace(clearPatient = true) {
    if (clearPatient) {
        state.activePatient = null;
        bannerPatientName.innerText = "Select a patient";
        bannerPatientMrn.innerText = "—";
        bannerPatientDob.innerText = "—";
        
        document.querySelectorAll("#patient-list li").forEach(li => li.classList.remove("active"));
    }
    
    state.accumulatedTranscript = "";
    state.entities = [];
    state.prescriptions = [];
    
    transcriptContent.innerText = "Ambient clinical audio transcription will render here in real-time as spoken...";
    transcriptContent.classList.add("transcript-placeholder");
    
    soapSubjective.value = "";
    soapObjective.value = "";
    soapAssessment.value = "";
    soapPlan.value = "";
    soapPreviewMode.innerHTML = "";
    
    renderSymptomAndDiagnosisChips();
    renderPrescriptionCards();
    
    btnCommitEhr.setAttribute("disabled", "disabled");
}

// Commit finalized SOAP summary & entities to database
async function commitEncounterToEhr() {
    if (!state.activePatient) return;
    
    const payload = {
        soap_summary: {
            subjective: soapSubjective.value,
            objective: soapObjective.value,
            assessment: soapAssessment.value,
            plan: soapPlan.value
        },
        entities: state.entities,
        prescriptions: state.prescriptions
    };
    
    try {
        const res = await fetch(`${API_URL}/patients/${state.activePatient.patient_id}/encounters/finalize`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": `Bearer ${state.token}`
            },
            body: JSON.stringify(payload)
        });
        
        if (res.ok) {
            alert("Clinical encounter committed successfully to EHR.");
            
            // Reload patient history logs
            await selectPatient(state.activePatient.patient_id);
        } else {
            const err = await res.json();
            alert(err.detail || "Finalization failed.");
        }
    } catch (e) {
        alert("Network error finalising encounter");
    }
}

// Fetch Admin Audit Log Trail reports
async function fetchAuditLogs() {
    if (!state.token || (state.user && state.user.role !== "admin")) return;
    
    auditTbody.innerHTML = `<tr><td colspan="5" style="text-align:center;">Loading audit trails...</td></tr>`;
    
    try {
        const res = await fetch(`${API_URL}/audit-logs`, {
            headers: { "Authorization": `Bearer ${state.token}` }
        });
        
        if (res.ok) {
            const logs = await res.json();
            renderAuditLogs(logs);
        } else {
            auditTbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--accent-rust);">Unauthorized Access. Restricted to administrators.</td></tr>`;
        }
    } catch (e) {
        auditTbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--accent-rust);">Failed to fetch security logs.</td></tr>`;
    }
}

// Render logs rows
function renderAuditLogs(logs) {
    auditTbody.innerHTML = "";
    
    if (logs.length === 0) {
        auditTbody.innerHTML = `<tr><td colspan="5" style="text-align:center;">No audit records recorded</td></tr>`;
        return;
    }
    
    logs.forEach(log => {
        const row = document.createElement("tr");
        
        // Format ISO Date to readable structure
        const d = new Date(log.timestamp);
        const formattedDate = d.toISOString().replace("T", " ").substring(0, 19);
        
        row.innerHTML = `
            <td>${formattedDate}</td>
            <td>${escapeHtml(log.actor)}</td>
            <td><span class="badge-action">${escapeHtml(log.action)}</span></td>
            <td>${escapeHtml(log.patient_id || "—")}</td>
            <td>${escapeHtml(log.details || "—")}</td>
        `;
        
        auditTbody.appendChild(row);
    });
}

// Helper: Escape HTML strings to block client-side injection
function escapeHtml(str) {
    if (!str) return "";
    return str
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

// Helper: UUID v4 generator
function uuidv4() {
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function(c) {
        var r = Math.random() * 16 | 0, v = c == 'x' ? r : (r & 0x3 | 0x8);
        return v.toString(16);
    });
}
