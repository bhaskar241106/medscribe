import sys
import os

# Append app folder to path to run locally
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.nlp import extract_clinical_entities, parse_soap_note, build_prescriptions

def run_tests():
    print("==================================================")
    print("RUNNING NLP CLINICAL PARSER TEST CASE")
    print("==================================================")
    
    dictation = (
        "Subjective: Patient presents with chest pain and severe fatigue. "
        "Objective: Blood pressure is 140/90 bp is elevated, pulse 82. "
        "Assessment: Confirmed acute bronchitis and essential hypertension. "
        "Plan: Start Lisinopril 10mg daily and Albuterol 2 puffs every 4 hours as needed. "
        "Follow up in three weeks."
    )
    
    print("\n--- Raw Dictation Text ---")
    print(dictation)
    
    # 1. Test SOAP Parse
    print("\n--- Testing SOAP Note Parsing ---")
    soap = parse_soap_note(dictation)
    print(f"Subjective: {soap.subjective}")
    print(f"Objective:  {soap.objective}")
    print(f"Assessment: {soap.assessment}")
    print(f"Plan:       {soap.plan}")
    
    assert "chest pain" in soap.subjective or "fatigue" in soap.subjective
    assert "bronchitis" in soap.assessment or "hypertension" in soap.assessment
    assert "Lisinopril" in soap.plan
    print("[PASS] SOAP parsing successfully separated clinical fields.")

    # 2. Test Entity Extraction
    print("\n--- Testing Entity Extraction ---")
    entities = extract_clinical_entities(dictation)
    
    print("Extracted Entities:")
    for e in entities:
        print(f" - [{e.type}] {e.text} (Confidence: {e.confidence})")
        
    entity_types = [e.type for e in entities]
    entity_texts = [e.text.lower() for e in entities]
    
    assert "chest pain" in entity_texts
    assert "fatigue" in entity_texts
    assert "bronchitis" in entity_texts
    assert "hypertension" in entity_texts
    assert "lisinopril" in entity_texts
    assert "10mg" in entity_texts
    assert "daily" in entity_texts
    
    print("[PASS] Entity extraction accurately matched vocab and regex rules.")

    # 3. Test Prescription Generation
    print("\n--- Testing Prescription Linking ---")
    prescriptions = build_prescriptions(entities)
    print("Generated Prescriptions:")
    for p in prescriptions:
        print(f" - Med: {p.medication} | Dose: {p.dosage} | Freq: {p.frequency}")
        
    assert len(prescriptions) >= 2
    assert prescriptions[0].medication.lower() == "lisinopril"
    assert prescriptions[0].dosage.lower() == "10mg"
    assert prescriptions[0].frequency.lower() == "daily"
    
    print("[PASS] Prescription builder successfully linked medications with dosage and frequency.")
    print("\n==================================================")
    print("ALL NLP UNIT TESTS PASSED SUCCESSFULLY!")
    print("==================================================")

if __name__ == "__main__":
    run_tests()
