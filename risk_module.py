"""
risk_module.py
----------------
3) Blood Expiry Risk Prediction
4) Emergency Priority Score
"""

import pandas as pd
from datetime import date
from database import get_connection


# ---------------------------------------------------
# 3. BLOOD EXPIRY RISK PREDICTION
# ---------------------------------------------------
def get_expiry_risk_report():
    """
    Looks at every available inventory batch and classifies expiry risk:
      HIGH   -> expires within 3 days
      MEDIUM -> expires within 7 days
      LOW    -> more than 7 days left
    Also flags already-expired stock separately.
    """
    conn = get_connection()
    df = pd.read_sql_query("""
        SELECT * FROM inventory WHERE status = 'available'
    """, conn)
    conn.close()

    if df.empty:
        return df

    today = pd.Timestamp(date.today())
    df["expiry_date"] = pd.to_datetime(df["expiry_date"])
    df["days_to_expiry"] = (df["expiry_date"] - today).dt.days

    def classify(days):
        if days < 0:
            return "⚫ EXPIRED"
        elif days <= 3:
            return "🔴 HIGH"
        elif days <= 7:
            return "🟠 MEDIUM"
        else:
            return "🟢 LOW"

    df["expiry_risk"] = df["days_to_expiry"].apply(classify)
    df["recommendation"] = df["expiry_risk"].map({
        "⚫ EXPIRED": "Discard immediately (follow hospital disposal policy)",
        "🔴 HIGH": "Use immediately / redistribute to nearby hospitals",
        "🟠 MEDIUM": "Prioritize for upcoming requests",
        "🟢 LOW": "No action needed"
    })

    return df[["unit_id", "blood_group", "units_available", "collected_date",
               "expiry_date", "days_to_expiry", "expiry_risk", "recommendation"]] \
        .sort_values("days_to_expiry")


def mark_expired_units():
    """Updates status='expired' for any inventory batch whose expiry_date has passed."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE inventory SET status = 'expired'
        WHERE status = 'available' AND date(expiry_date) < date('now')
    """)
    conn.commit()
    conn.close()


# ---------------------------------------------------
# 4. EMERGENCY PRIORITY SCORE
# ---------------------------------------------------
# Rarer blood groups get a slightly higher weight since they're harder to replace
RARITY_WEIGHT = {
    "O-": 20, "AB-": 20, "AB+": 15, "B-": 15,
    "A-": 12, "B+": 10, "A+": 8, "O+": 8
}

URGENCY_WEIGHT = {"Critical": 60, "High": 35, "Normal": 15}


def calculate_priority_score(urgency_level: str, blood_group: str, units_needed: int) -> int:
    """
    Combines urgency + blood-group rarity + quantity needed into a 0-100 score.
    Higher score = more urgent = should be served first.
    """
    urgency_score = URGENCY_WEIGHT.get(urgency_level, 15)
    rarity_score = RARITY_WEIGHT.get(blood_group, 8)
    quantity_score = min(units_needed * 2, 20)  # capped so it doesn't dominate

    total = urgency_score + rarity_score + quantity_score
    return min(100, total)


def get_prioritized_requests():
    """
    Fetches all Pending blood requests, calculates a priority score for each,
    and returns them sorted highest priority first.
    """
    conn = get_connection()
    df = pd.read_sql_query("""
        SELECT * FROM blood_requests WHERE status = 'Pending'
    """, conn)
    conn.close()

    if df.empty:
        return df

    df["priority_score"] = df.apply(
        lambda row: calculate_priority_score(
            row["urgency_level"], row["blood_group"], row["units_needed"]
        ), axis=1
    )

    def label(score):
        if score >= 70:
            return "🔴 HIGH PRIORITY"
        elif score >= 40:
            return "🟠 MEDIUM PRIORITY"
        else:
            return "🟢 NORMAL"

    df["priority_label"] = df["priority_score"].apply(label)

    return df[["request_id", "patient_name", "blood_group", "units_needed",
               "hospital_name", "urgency_level", "priority_score", "priority_label"]] \
        .sort_values("priority_score", ascending=False)