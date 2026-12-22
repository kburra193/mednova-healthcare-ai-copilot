"""Fictional reference data. Every name here is invented; no real organisations are represented."""

HOSPITALS = [
    # id, name, region, facility_type, claim-volume weight, denial-risk multiplier
    ("H01", "MedNova Riverside Medical Center", "North", "Academic Medical Center", 0.28, 1.00),
    ("H02", "MedNova Lakeshore Hospital", "East", "Community Hospital", 0.24, 0.90),
    ("H03", "MedNova Summit General Hospital", "West", "General Hospital", 0.20, 1.05),
    ("H04", "MedNova Valley Community Hospital", "South", "Community Hospital", 0.16, 1.25),
    ("H05", "MedNova Harbor Specialty Hospital", "Central", "Specialty Hospital", 0.12, 0.85),
]

PAYERS = [
    # id, name, type, timely filing days, volume weight, denial-risk multiplier
    ("P01", "Northwind Health Plan", "Commercial", 90, 0.24, 1.00),
    ("P02", "Evergreen Mutual", "Commercial", 120, 0.20, 0.85),
    ("P03", "Summit Care Alliance", "Commercial", 60, 0.16, 1.20),
    ("P04", "Pioneer Senior Advantage", "Medicare Advantage (fictional)", 90, 0.16, 1.15),
    ("P05", "Harbor State Medicaid", "Medicaid (fictional)", 180, 0.14, 1.30),
    ("P06", "Unity Employer Choice", "Commercial", 90, 0.10, 0.90),
]

# Codes are SYNTHETIC (PRC-xxxx). They are not CPT/HCPCS codes.
PROCEDURES = [
    # code, description, category, requires_auth, min_usd, max_usd, volume weight, denial multiplier
    ("PRC-1001", "Emergency department visit, moderate severity", "Emergency", False, 600, 2500, 12, 0.7),
    ("PRC-1002", "Emergency department visit, high severity", "Emergency", False, 1800, 6500, 6, 0.8),
    ("PRC-1101", "Primary care office visit, established", "Primary Care", False, 120, 380, 16, 0.5),
    ("PRC-1102", "Annual wellness examination", "Primary Care", False, 150, 420, 8, 0.4),
    ("PRC-1201", "Routine blood panel", "Laboratory", False, 40, 260, 12, 0.5),
    ("PRC-1202", "Specialty pathology analysis", "Laboratory", False, 220, 1400, 4, 1.0),
    ("PRC-1301", "Chest X-ray, two views", "Imaging", False, 150, 520, 8, 0.6),
    ("PRC-1302", "MRI, brain without contrast", "Imaging", True, 1400, 4200, 4, 1.4),
    ("PRC-1303", "CT scan, abdomen with contrast", "Imaging", True, 1200, 3800, 4, 1.3),
    ("PRC-1304", "MRI, lower extremity joint", "Imaging", True, 1300, 3900, 3, 1.4),
    ("PRC-1401", "Echocardiogram, complete", "Cardiology", False, 700, 2200, 3, 1.0),
    ("PRC-1402", "Cardiac stress test", "Cardiology", True, 900, 3000, 2, 1.3),
    ("PRC-1403", "Cardiac catheterization", "Cardiology", True, 9000, 28000, 1, 1.6),
    ("PRC-1501", "Knee arthroscopy", "Surgery", True, 7500, 19000, 1.5, 1.5),
    ("PRC-1502", "Laparoscopic cholecystectomy", "Surgery", True, 9500, 24000, 1.2, 1.4),
    ("PRC-1503", "Total hip replacement", "Surgery", True, 21000, 52000, 0.8, 1.7),
    ("PRC-1504", "Hernia repair, outpatient", "Surgery", True, 6500, 16000, 1.2, 1.3),
    ("PRC-1601", "Physical therapy session", "Rehabilitation", False, 90, 280, 7, 0.9),
    ("PRC-1602", "Occupational therapy evaluation", "Rehabilitation", False, 140, 420, 2, 0.9),
    ("PRC-1701", "Chemotherapy infusion, initial hour", "Oncology", True, 1800, 7500, 1.5, 1.5),
    ("PRC-1702", "Radiation therapy planning", "Oncology", True, 2500, 9000, 0.8, 1.4),
    ("PRC-1801", "Inpatient stay, medical, per day", "Inpatient", True, 3500, 11000, 3, 1.2),
    ("PRC-1802", "Inpatient stay, surgical, per day", "Inpatient", True, 5500, 16000, 2, 1.3),
    ("PRC-1901", "Outpatient behavioral health session", "Behavioral Health", False, 110, 340, 4, 1.1),
]

DENIAL_REASONS = [
    ("AUTH_MISSING", "Prior authorization missing or invalid", "Authorization"),
    ("MED_NECESSITY", "Service not medically necessary per payer criteria", "Clinical"),
    ("CODING_ERROR", "Procedure/diagnosis coding error or mismatch", "Coding"),
    ("ELIGIBILITY", "Patient not eligible or coverage inactive on date of service", "Eligibility"),
    ("TIMELY_FILING", "Claim submitted after payer filing deadline", "Timeliness"),
    ("DUPLICATE_CLAIM", "Duplicate of a previously submitted claim", "Administrative"),
    ("MISSING_DOCS", "Required supporting documentation not provided", "Documentation"),
    ("COORD_BENEFITS", "Coordination of benefits: another payer is primary", "Eligibility"),
]

PLACES_OF_SERVICE = [
    ("Inpatient Hospital", 0.18), ("Outpatient Hospital", 0.42),
    ("Emergency Room", 0.18), ("Physician Office", 0.17), ("Ambulatory Surgery Center", 0.05),
]

AGE_BANDS = [("0-17", 0.12), ("18-34", 0.2), ("35-49", 0.2), ("50-64", 0.26), ("65+", 0.22)]

# Synthetic diagnosis-code stems (DX-xxx), mapped loosely to service category.
DIAGNOSIS_CODES = [f"DX-{n}" for n in range(100, 160)]
