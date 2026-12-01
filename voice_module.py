"""
voice_module.py
-----------------
Voice-based Emergency Blood Request Detection (Tamil + English + Thanglish)

Flow:
1. Nurse/staff records ONE voice sentence containing patient name, blood group and units.
2. Speech is automatically transcribed using Tamil/English recognition — no language selector in the UI.
3. AI analysis extracts patient name, blood group, units needed and urgency.
4. UI shows the transcript + detected details for review. Nothing is saved yet.
5. Staff taps "Continue" -> emergency request is created and matching donors are recommended/notified.
"""

import re
import speech_recognition as sr
from database import get_connection
from email_module import notify_donor_assignment
from sms_module import notify_donor_sms, notify_donor_confirmation_sms


# ---------------------------------------------------
# 1. BLOOD GROUP KEYWORD DICTIONARY (Tamil + English + Thanglish)
# ---------------------------------------------------
BLOOD_GROUP_KEYWORDS = {
    "A+":  ["a positive", "a+", "ஏ பாசிட்டிவ்", "ஏ போசிட்டிவ்", "a group positive"],
    "A-":  ["a negative", "a-", "ஏ நெகடிவ்", "a group negative"],
    "B+":  ["b positive", "b+", "பி பாசிட்டிவ்", "பி போசிட்டிவ்"],
    "B-":  ["b negative", "b-", "பி நெகடிவ்"],
    "O+":  ["o positive", "o+", "ஓ பாசிட்டிவ்", "ஓ போசிட்டிவ்"],
    "O-":  ["o negative", "o-", "ஓ நெகடிவ்"],
    "AB+": ["ab positive", "ab+", "ஏபி பாசிட்டிவ்"],
    "AB-": ["ab negative", "ab-", "ஏபி நெகடிவ்"],
    # Generic mentions without +/- -> default handled separately (assume + as fallback)
    "A":   ["a group", "a grp", "ஏ குரூப்", "ஏ ரத்தம்"],
    "B":   ["b group", "b grp", "பி குரூப்", "பி ரத்தம்"],
    "O":   ["o group", "o grp", "ஓ குரூப்", "ஓ ரத்தம்"],
    "AB":  ["ab group", "ab grp", "ஏபி குரூப்"],
}

# ---------------------------------------------------
# 2. URGENCY KEYWORD DICTIONARY (Tamil + English)
# ---------------------------------------------------
URGENCY_KEYWORDS = {
    "Critical": ["accident", "விபத்து", "emergency", "எமர்ஜென்சி", "critical",
                 "உடனடியா", "immediately", "life threatening", "உயிருக்கு ஆபத்து"],
    "High":     ["urgent", "அவசரம்", "soon", "விரைவில்", "high priority"],
    "Normal":   ["planned", "scheduled", "வழக்கமான", "later", "பிறகு"],
}

# ---------------------------------------------------
# 3. UNITS NEEDED — digit + spoken-number keywords (Tamil + English)
# ---------------------------------------------------
NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "ஒன்று": 1, "இரண்டு": 2, "மூன்று": 3, "நான்கு": 4, "ஐந்து": 5,
    "ஆறு": 6, "ஏழு": 7, "எட்டு": 8, "ஒன்பது": 9, "பத்து": 10,
}

# ---------------------------------------------------
# 4. PATIENT NAME — trigger phrases that usually precede the name
# ---------------------------------------------------
PATIENT_NAME_TRIGGERS = [
    "patient name", "patient's name", "patient", "for patient", "on behalf of",
    "பேஷன்ட் பெயர்", "பேஷன்ட்", "பெயர்", "நோயாளியின் பெயர்", "நோயாளி",
]
# Words that should never be captured as part of a name
_NAME_STOPWORDS = {
    "is", "ku", "for", "the", "a", "an", "blood", "group", "grp", "positive",
    "negative", "units", "unit", "venum", "வேணும்", "வேண்டும்", "தேவை", "ரத்தம்",
    "குரூப்", "பெயர்", "name"
}


def _recognize(audio_data, language: str) -> str:
    """Run Google recognition for one locale and return plain text."""
    recognizer = sr.Recognizer()
    try:
        return recognizer.recognize_google(audio_data, language=language)
    except sr.UnknownValueError:
        return ""
    except sr.RequestError as e:
        return f"ERROR: {e}"


def transcribe_audio(audio_file_path: str, language: str = "ta-IN") -> str:
    """Transcribe using the requested locale (kept for backward compatibility)."""
    recognizer = sr.Recognizer()
    with sr.AudioFile(audio_file_path) as source:
        audio_data = recognizer.record(source)
    return _recognize(audio_data, language)


def transcribe_audio_auto(audio_file_path: str) -> str:
    """Automatically try Tamil and Indian English; no UI language selector needed."""
    recognizer = sr.Recognizer()
    with sr.AudioFile(audio_file_path) as source:
        audio_data = recognizer.record(source)

    candidates = []
    for language in ("ta-IN", "en-IN"):
        text = _recognize(audio_data, language)
        if text and not text.startswith("ERROR:"):
            candidates.append(text.strip())

    if not candidates:
        return ""

    def score(text: str) -> float:
        value = 0
        if extract_blood_group(text) != "Unknown":
            value += 10
        if extract_units_needed(text, default=None) is not None:
            value += 5
        if extract_patient_name(text) != "Unknown":
            value += 5
        if extract_urgency(text) == "Critical":
            value += 2
        return value + min(len(text), 120) / 1000

    return max(candidates, key=score)


def extract_blood_group(text: str) -> str:
    """Detects blood group mentioned in the transcribed text."""
    text_lower = text.lower()

    # First check exact +/- matches (more specific)
    for group, keywords in BLOOD_GROUP_KEYWORDS.items():
        if "+" in group or "-" in group:
            for kw in keywords:
                if kw in text_lower:
                    return group

    # Fallback: generic group mentioned without +/- -> default to positive
    for group, keywords in BLOOD_GROUP_KEYWORDS.items():
        if group in ["A", "B", "O", "AB"]:
            for kw in keywords:
                if kw in text_lower:
                    return group + "+"  # default assumption

    return "Unknown"


def extract_urgency(text: str) -> str:
    """Detects urgency level from the transcribed text."""
    text_lower = text.lower()

    for level in ["Critical", "High", "Normal"]:
        for kw in URGENCY_KEYWORDS[level]:
            if kw in text_lower:
                return level

    return "Normal"  # default if nothing matches


def extract_units_needed(text: str, default: int = None):
    """Detect units from digits or spoken English/Tamil number words."""
    text_lower = text.lower()

    match = re.search(r'(\d+)\s*(units?|bottles?|பாட்டில்|யூனிட்)?', text_lower)
    if match:
        return int(match.group(1))

    for word, num in NUMBER_WORDS.items():
        if word in text_lower:
            return num

    return default


def extract_patient_name(text: str) -> str:
    """
    Heuristic extraction of the patient's name from the spoken sentence.
    Looks for a trigger phrase ("patient name", "பேஷன்ட்", "for patient", etc.)
    and takes the next 1-2 words as the name, stopping at digits or common
    filler words.

    Accuracy depends on how the sentence is phrased — for best results staff
    should say something like:
    "patient name Ramesh, A positive blood grp venum, 2 units"
    If no trigger phrase is found, returns "Unknown" and the UI should let
    staff type/edit the name before confirming.
    """
    words = text.split()
    lower_words = [w.lower() for w in words]

    for trigger in PATIENT_NAME_TRIGGERS:
        trigger_words = trigger.split()
        tlen = len(trigger_words)
        for i in range(len(lower_words) - tlen + 1):
            if lower_words[i:i + tlen] == trigger_words:
                name_parts = []
                for w in words[i + tlen: i + tlen + 2]:
                    w_clean = w.strip(",.")
                    if not w_clean or w_clean.lower() in _NAME_STOPWORDS:
                        break
                    if re.match(r'^\d', w_clean):
                        break
                    name_parts.append(w_clean)
                if name_parts:
                    return " ".join(name_parts)

    return "Unknown"


def create_emergency_request(patient_name: str, blood_group: str,
                              units_needed: int, hospital_name: str,
                              urgency_level: str, hospital_contact: str = "") -> int:
    """Inserts the detected emergency request into blood_requests table."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO blood_requests
        (patient_name, blood_group, units_needed, hospital_name, hospital_contact, urgency_level, status)
        VALUES (?, ?, ?, ?, ?, ?, 'Pending')
    """, (patient_name, blood_group, units_needed, hospital_name, hospital_contact, urgency_level))
    conn.commit()
    request_id = cursor.lastrowid
    conn.close()
    return request_id


def recommend_donors_for_request(blood_group: str, hospital_city: str = None, top_n: int = 5):
    """
    Donor ranking for the detected blood group.
    Scores donors using: SAME CITY AS HOSPITAL (highest priority) + availability +
    response_rate + recency of last donation.
    """
    import pandas as pd
    from datetime import date

    conn = get_connection()
    df = pd.read_sql_query(
        "SELECT * FROM donors WHERE blood_group = ? AND is_available = 1",
        conn, params=(blood_group,)
    )
    conn.close()

    if df.empty:
        return df

    today = date.today()
    df["last_donation_date"] = pd.to_datetime(df["last_donation_date"])
    df["days_since_donation"] = (pd.Timestamp(today) - df["last_donation_date"]).dt.days

    if hospital_city:
        df["same_city_bonus"] = df["city"].str.strip().str.lower().apply(
            lambda c: 60 if c == hospital_city.strip().lower() else 0
        )
    else:
        df["same_city_bonus"] = 0

    df["eligible_gap"] = df["days_since_donation"].apply(lambda d: 1 if d >= 90 else 0)
    df["suitability_score"] = (
        df["same_city_bonus"] +
        (df["response_rate"] * 0.3) +
        (df["eligible_gap"] * 15) +
        (df["is_available"] * 5)
    ).round(2)

    df = df.sort_values("suitability_score", ascending=False).head(top_n)
    return df[["donor_id", "name", "phone", "city", "response_rate",
               "days_since_donation", "suitability_score"]]


def assign_primary_and_backup_donors(request_id: int, donors_df) -> None:
    """
    Saves the ranked donor list for a request into request_assignments.
    Rank 1 = Primary donor, rest = Backup donors (in priority order).
    Also sends an email AND an SMS notification to each assigned donor.
    """
    if donors_df is None or donors_df.empty:
        return

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT blood_group, hospital_name, urgency_level, hospital_contact FROM blood_requests
        WHERE request_id = ?
    """, (request_id,))
    req_row = cursor.fetchone()
    blood_group, hospital_name, urgency, hospital_contact = req_row if req_row else ("Unknown", "", "Normal", "")

    for rank, (_, row) in enumerate(donors_df.iterrows(), start=1):
        cursor.execute("""
            INSERT INTO request_assignments (request_id, donor_id, donor_rank, status)
            VALUES (?, ?, ?, 'Waiting')
        """, (request_id, int(row["donor_id"]), rank))

        cursor.execute("SELECT email, phone FROM donors WHERE donor_id = ?", (int(row["donor_id"]),))
        donor_row = cursor.fetchone()
        donor_email = donor_row[0] if donor_row else None
        donor_phone = donor_row[1] if donor_row else None

        role = "Primary" if rank == 1 else "Backup"
        try:
            notify_donor_assignment(donor_email, row["name"], blood_group,
                                     hospital_name, urgency, role=role)
        except Exception as e:
            print(f"[EMAIL SKIP] {e}")
        try:
            notify_donor_sms(donor_phone, row["name"], blood_group,
                              hospital_name, hospital_contact, urgency, role=role)
        except Exception as e:
            print(f"[SMS SKIP] {e}")

    conn.commit()
    conn.close()


def get_assignments_for_request(request_id: int):
    """Returns Primary + Backup donor list (with names/phone) for a request, ordered by rank."""
    import pandas as pd
    conn = get_connection()
    df = pd.read_sql_query("""
        SELECT ra.assignment_id, ra.donor_rank, ra.status,
               d.donor_id, d.name, d.phone, d.city
        FROM request_assignments ra
        JOIN donors d ON ra.donor_id = d.donor_id
        WHERE ra.request_id = ?
        ORDER BY ra.donor_rank ASC
    """, conn, params=(request_id,))
    conn.close()
    return df


def mark_donor_unavailable(assignment_id: int):
    """
    Call this when a donor says they can't come.
    Marks that donor 'Unavailable' and returns the assignment_id of the
    next backup donor in line (so the UI can highlight them as the new Primary).
    """
    assignment_id = int(assignment_id)

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT request_id FROM request_assignments WHERE assignment_id = ?",
                    (assignment_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return None
    request_id = row[0]

    cursor.execute("UPDATE request_assignments SET status = 'Unavailable' WHERE assignment_id = ?",
                    (assignment_id,))
    conn.commit()

    cursor.execute("""
        SELECT assignment_id FROM request_assignments
        WHERE request_id = ? AND status = 'Waiting'
        ORDER BY donor_rank ASC LIMIT 1
    """, (request_id,))
    next_row = cursor.fetchone()

    if next_row:
        next_assignment_id = next_row[0]

        cursor.execute("UPDATE request_assignments SET donor_rank = 9999 WHERE assignment_id = ?",
                        (assignment_id,))
        cursor.execute("UPDATE request_assignments SET donor_rank = 1 WHERE assignment_id = ?",
                        (next_assignment_id,))
        conn.commit()

        cursor.execute("""
            SELECT d.name, d.email, d.phone, br.blood_group, br.hospital_name,
                   br.urgency_level, br.hospital_contact
            FROM request_assignments ra
            JOIN donors d ON ra.donor_id = d.donor_id
            JOIN blood_requests br ON ra.request_id = br.request_id
            WHERE ra.assignment_id = ?
        """, (next_assignment_id,))
        info = cursor.fetchone()
        conn.close()

        if info:
            name, email, phone, blood_group, hospital_name, urgency, hospital_contact = info
            try:
                notify_donor_assignment(email, name, blood_group, hospital_name, urgency, role="Primary")
            except Exception as e:
                print(f"[EMAIL SKIP] {e}")
            try:
                notify_donor_sms(phone, name, blood_group, hospital_name, hospital_contact, urgency, role="Primary")
            except Exception as e:
                print(f"[SMS SKIP] {e}")
        return next_assignment_id

    conn.close()
    return None


def mark_donor_confirmed(assignment_id: int):
    """
    Call this when a donor confirms they are coming to donate.
    Also sends a confirmation SMS to that donor's phone number.
    Returns (sms_success, sms_info_message) so the UI can show the real result.
    """
    assignment_id = int(assignment_id)

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("UPDATE request_assignments SET status = 'Confirmed' WHERE assignment_id = ?",
                    (assignment_id,))
    conn.commit()

    cursor.execute("""
        SELECT d.name, d.phone, br.blood_group, br.hospital_name, br.hospital_contact
        FROM request_assignments ra
        JOIN donors d ON ra.donor_id = d.donor_id
        JOIN blood_requests br ON ra.request_id = br.request_id
        WHERE ra.assignment_id = ?
    """, (assignment_id,))
    info = cursor.fetchone()
    conn.close()

    if info:
        donor_name, donor_phone, blood_group, hospital_name, hospital_contact = info
        try:
            return notify_donor_confirmation_sms(donor_phone, donor_name, blood_group,
                                                  hospital_name, hospital_contact)
        except Exception as e:
            return False, f"SMS error: {e}"
    return False, "Donor/request details not found."


def resend_invite_sms(assignment_id: int):
    """
    Manually (re)sends the initial 'blood needed' invite SMS to this donor.
    Returns (success, info_message).
    """
    assignment_id = int(assignment_id)

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT d.name, d.phone, br.blood_group, br.hospital_name, br.hospital_contact,
               br.urgency_level, ra.donor_rank
        FROM request_assignments ra
        JOIN donors d ON ra.donor_id = d.donor_id
        JOIN blood_requests br ON ra.request_id = br.request_id
        WHERE ra.assignment_id = ?
    """, (assignment_id,))
    info = cursor.fetchone()
    conn.close()

    if not info:
        return False, "Donor/request details not found."

    donor_name, donor_phone, blood_group, hospital_name, hospital_contact, urgency, rank = info
    role = "Primary" if rank == 1 else "Backup"
    return notify_donor_sms(donor_phone, donor_name, blood_group,
                             hospital_name, hospital_contact, urgency, role=role)


def mark_donor_donated(assignment_id: int) -> None:
    """
    Call this once the donor has actually completed the donation at the hospital.
    """
    assignment_id = int(assignment_id)

    from datetime import date
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT donor_id, request_id FROM request_assignments WHERE assignment_id = ?",
                    (assignment_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return
    donor_id, request_id = row

    cursor.execute("UPDATE request_assignments SET status = 'Donated' WHERE assignment_id = ?",
                    (assignment_id,))
    cursor.execute("""
        UPDATE donors SET total_donations = total_donations + 1, last_donation_date = ?
        WHERE donor_id = ?
    """, (date.today().isoformat(), donor_id))
    cursor.execute("UPDATE blood_requests SET status = 'Fulfilled' WHERE request_id = ?",
                    (request_id,))
    conn.commit()
    conn.close()


def get_donation_history():
    """Returns a table of every completed donation, for traceability."""
    import pandas as pd
    conn = get_connection()
    df = pd.read_sql_query("""
        SELECT br.request_id, br.patient_name, br.blood_group, br.hospital_name,
               d.name AS donor_name, d.phone AS donor_phone, ra.assigned_at
        FROM request_assignments ra
        JOIN donors d ON ra.donor_id = d.donor_id
        JOIN blood_requests br ON ra.request_id = br.request_id
        WHERE ra.status = 'Donated'
        ORDER BY ra.assigned_at DESC
    """, conn)
    conn.close()
    return df


# ---------------------------------------------------
# NEW 2-STEP FLOW for the Voice Emergency Request page
# ---------------------------------------------------

def analyze_voice_request(audio_file_path: str, language: str = None) -> dict:
    """STEP 1: transcribe and analyze only. No database write happens here."""
    text = transcribe_audio_auto(audio_file_path) if not language else transcribe_audio(audio_file_path, language)
    return {
        "transcribed_text": text,
        "detected_patient_name": extract_patient_name(text),
        "detected_blood_group": extract_blood_group(text),
        "detected_units_needed": extract_units_needed(text),
        "detected_urgency": extract_urgency(text),
    }


def confirm_voice_request(analysis: dict, hospital_name: str,
                          hospital_contact: str = "", hospital_city: str = None) -> dict:
    """STEP 2: create request, recommend donors and send notifications."""
    patient_name = analysis.get("detected_patient_name", "Unknown")
    blood_group = analysis.get("detected_blood_group", "Unknown")
    units_needed = analysis.get("detected_units_needed")
    urgency = analysis.get("detected_urgency", "Normal")

    result = {**analysis, "request_id": None, "recommended_donors": None}

    if patient_name == "Unknown" or blood_group == "Unknown" or units_needed is None:
        result["error"] = "Patient name, blood group and units must be detected before continuing."
        return result

    request_id = create_emergency_request(
        patient_name, blood_group, int(units_needed),
        hospital_name, urgency, hospital_contact
    )
    result["request_id"] = request_id

    donors_df = recommend_donors_for_request(blood_group, hospital_city)
    result["recommended_donors"] = donors_df
    assign_primary_and_backup_donors(request_id, donors_df)
    return result


def process_voice_request(audio_file_path: str, hospital_name: str,
                          patient_name: str = None, units_needed: int = None,
                          language: str = None, hospital_contact: str = "",
                          hospital_city: str = None):
    """Legacy one-shot wrapper. New UI should use analyze -> confirm."""
    analysis = analyze_voice_request(audio_file_path, language=language)
    if patient_name:
        analysis["detected_patient_name"] = patient_name
    if units_needed:
        analysis["detected_units_needed"] = units_needed
    return confirm_voice_request(analysis, hospital_name, hospital_contact, hospital_city)
