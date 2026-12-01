"""
app.py
------
Blood Bank Management System - Main Streamlit App
Run using: streamlit run app.py

Make sure you ran database.py once before starting this app.
"""

import streamlit as st
from streamlit_option_menu import option_menu
import pandas as pd
import plotly.express as px
from datetime import date, timedelta
from database import get_connection, create_tables, verify_password
from voice_module import (
    analyze_voice_request, confirm_voice_request,
    get_assignments_for_request, mark_donor_unavailable, mark_donor_confirmed,
    mark_donor_donated, get_donation_history, resend_invite_sms
)
from demand_module import generate_synthetic_demand_data, get_shortage_report
from risk_module import get_expiry_risk_report, mark_expired_units, get_prioritized_requests, calculate_priority_score
from voice_module import recommend_donors_for_request, create_emergency_request, assign_primary_and_backup_donors

# Ensure DB & tables exist every time app starts
create_tables()

# ---------------------------
# LUCIDE ICON HELPERS (real clean-line vector icons, not emoji)
# Icons load from the Lucide CDN at runtime in the browser — needs internet
# access to display; if offline, only the text label shows (safe fallback).
# ---------------------------
def licon(name, size=20, invert=False):
    """Returns an <img> tag for a real Lucide icon. invert=True makes it white
    (for use on the dark red sidebar background)."""
    filt = "filter: brightness(0) invert(1);" if invert else "opacity:0.85;"
    return (f'<img src="https://unpkg.com/lucide-static@latest/icons/{name}.svg" '
            f'width="{size}" height="{size}" '
            f'style="vertical-align:-4px; margin-right:8px; {filt}" />')


def icon_header(icon_name, text, tag="h2"):
    """Renders a header/subheader with a real Lucide icon instead of emoji."""
    st.markdown(
        f'<{tag} style="display:flex; align-items:center; gap:2px; margin:0.2em 0;">'
        f'{licon(icon_name, 24 if tag == "h2" else 20)}<span>{text}</span></{tag}>',
        unsafe_allow_html=True
    )

st.set_page_config(page_title="Smart Blood Bank Management", page_icon="🩸", layout="wide")

# ---------------------------
# CUSTOM CSS (Attractive UI)
# ---------------------------
st.markdown("""
<style>
    /* Overall app background */
    .stApp {
        background: linear-gradient(180deg, #FFF8F7 0%, #FFFFFF 100%);
    }

    /* Sidebar styling */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #B71C1C 0%, #7A0C0C 100%);
    }
    section[data-testid="stSidebar"] * {
        color: #FFFFFF !important;
    }
    section[data-testid="stSidebar"] .stRadio label {
        font-size: 16px;
        padding: 4px 0;
    }

    /* Metric cards */
    div[data-testid="stMetric"] {
        background: #FFFFFF;
        border: 1px solid #F0D6D6;
        border-radius: 14px;
        padding: 18px 14px;
        box-shadow: 0 4px 14px rgba(183, 28, 28, 0.08);
    }
    div[data-testid="stMetricLabel"] {
        font-weight: 600;
        color: #7A0C0C;
    }
    div[data-testid="stMetricValue"] {
        color: #B71C1C;
    }

    /* Buttons */
    .stButton > button {
        background: linear-gradient(90deg, #D62828 0%, #B71C1C 100%);
        color: white;
        border: none;
        border-radius: 10px;
        padding: 8px 20px;
        font-weight: 600;
        transition: transform 0.15s ease;
    }
    .stButton > button:hover {
        transform: translateY(-2px);
        box-shadow: 0 6px 14px rgba(183, 28, 28, 0.35);
    }

    /* Headers */
    h1, h2, h3 {
        color: #7A0C0C;
    }

    /* Tabs */
    .stTabs [data-baseweb="tab"] {
        border-radius: 10px 10px 0 0;
        padding: 8px 18px;
        font-weight: 600;
    }

    /* DataFrames */
    div[data-testid="stDataFrame"] {
        border-radius: 12px;
        overflow: hidden;
        border: 1px solid #F0D6D6;
    }

    /* Form container */
    div[data-testid="stForm"] {
        background: #FFFFFF;
        border-radius: 16px;
        padding: 20px;
        border: 1px solid #F0D6D6;
        box-shadow: 0 4px 14px rgba(0,0,0,0.04);
    }
</style>
""", unsafe_allow_html=True)


# ---------------------------
# SESSION STATE (LOGIN CHECK)
# ---------------------------
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.staff_name = ""
if "hospital_profile_set" not in st.session_state:
    st.session_state.hospital_profile_set = False
    st.session_state.hospital_name = ""
    st.session_state.hospital_city = ""
    st.session_state.hospital_contact = ""


# ---------------------------
# HOSPITAL PROFILE PAGE (shown once after login)
# ---------------------------
def hospital_profile_page():
    st.markdown(
        """
        <div style="text-align:center; padding-top: 20px;">
            <div style="font-size:50px;">🏥</div>
            <h2>Hospital Details</h2>
            <p style="color:#7A0C0C;">This is saved once and auto-filled into every blood request
            and donor SMS/email, so you don't have to re-type it every time.</p>
        </div>
        """,
        unsafe_allow_html=True
    )
    with st.form("hospital_profile_form"):
        h_name = st.text_input("Hospital Name", placeholder="e.g. Government General Hospital")
        h_city = st.text_input("City / Area", placeholder="e.g. Mundiyampakkam")
        h_contact = st.text_input("Hospital Contact Number", placeholder="e.g. 04142-123456")
        submitted = st.form_submit_button("Save & Continue →", use_container_width=True)

    if submitted:
        if h_name and h_contact:
            st.session_state.hospital_name = h_name
            st.session_state.hospital_city = h_city
            st.session_state.hospital_contact = h_contact
            st.session_state.hospital_profile_set = True
            st.rerun()
        else:
            st.warning("Please fill at least Hospital Name and Contact Number.")


# ---------------------------
# LOGIN PAGE
# ---------------------------
def login_page():
    col_left, col_mid, col_right = st.columns([1, 1.4, 1])
    with col_mid:
        st.markdown(
            """
            <div style="text-align:center; padding-top: 30px;">
                <div style="font-size:60px;">🩸</div>
                <h1 style="margin-bottom:0;">Smart Blood Bank</h1>
                <p style="color:#B71C1C; font-weight:600; letter-spacing:1px;">
                    AI-POWERED DONOR & INVENTORY MANAGEMENT
                </p>
            </div>
            """,
            unsafe_allow_html=True
        )

        with st.form("login_form"):
            st.markdown("#### 🔐 Hospital Staff Login")
            username = st.text_input("Username", placeholder="Enter username")
            password = st.text_input("Password", type="password", placeholder="Enter password")
            login_clicked = st.form_submit_button("Login →", use_container_width=True)

        if login_clicked:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM staff WHERE username=?", (username,))
            user = cursor.fetchone()
            conn.close()

            # user columns: staff_id, name, username, password, role, created_at
            if user and verify_password(password, user[3]):
                st.session_state.logged_in = True
                st.session_state.staff_name = user[1]
                st.success(f"Welcome, {user[1]}! Redirecting...")
                st.rerun()
            else:
                st.error("Invalid username or password")

        st.caption("Default login → username: **admin**  |  password: **admin123**")


# ---------------------------
# DONOR MANAGEMENT PAGE
# ---------------------------
def donor_page():
    icon_header("hand-heart", "Donor Management")

    tab1, tab2 = st.tabs(["➕ Add Donor", "📋 View Donors"])

    with tab1:
        with st.form("add_donor_form", clear_on_submit=True):
            col1, col2 = st.columns(2)
            with col1:
                name = st.text_input("Donor Name")
                age = st.number_input("Age", min_value=18, max_value=65, value=25)
                gender = st.selectbox("Gender", ["Male", "Female", "Other"])
                blood_group = st.selectbox(
                    "Blood Group",
                    ["A+", "A-", "B+", "B-", "O+", "O-", "AB+", "AB-"]
                )
            with col2:
                phone = st.text_input("Phone Number")
                email = st.text_input("Email (optional)")
                city = st.text_input("City")
                last_donation = st.date_input(
                    "Last Donation Date", value=date.today() - timedelta(days=120)
                )

            submitted = st.form_submit_button("Add Donor")
            if submitted:
                if name and phone:
                    conn = get_connection()
                    cursor = conn.cursor()
                    cursor.execute("""
                        INSERT INTO donors
                        (name, age, gender, blood_group, phone, email, city, last_donation_date)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (name, age, gender, blood_group, phone, email, city, last_donation))
                    conn.commit()
                    conn.close()
                    st.success(f"✅ Donor '{name}' added successfully!")
                else:
                    st.warning("Please fill at least Name and Phone Number.")

    with tab2:
        conn = get_connection()
        df = pd.read_sql_query("SELECT * FROM donors", conn)
        conn.close()

        if df.empty:
            st.info("No donors added yet.")
        else:
            bg_filter = st.multiselect(
                "Filter by Blood Group", options=df["blood_group"].unique()
            )
            if bg_filter:
                df = df[df["blood_group"].isin(bg_filter)]
            st.dataframe(df, use_container_width=True)


# ---------------------------
# INVENTORY MANAGEMENT PAGE
# ---------------------------
def inventory_page():
    icon_header("boxes", "Blood Inventory Management")

    tab1, tab2 = st.tabs(["➕ Add Stock", "📦 Current Stock"])

    with tab1:
        with st.form("add_stock_form", clear_on_submit=True):
            blood_group = st.selectbox(
                "Blood Group",
                ["A+", "A-", "B+", "B-", "O+", "O-", "AB+", "AB-"]
            )
            units = st.number_input("Units Collected", min_value=1, value=1)
            collected_date = st.date_input("Collected Date", value=date.today())
            expiry_date = collected_date + timedelta(days=42)  # standard shelf life
            st.write(f"Auto-calculated Expiry Date: **{expiry_date}**")

            submitted = st.form_submit_button("Add to Inventory")
            if submitted:
                conn = get_connection()
                cursor = conn.cursor()
                cursor.execute("""
                    INSERT INTO inventory (blood_group, units_available, collected_date, expiry_date)
                    VALUES (?, ?, ?, ?)
                """, (blood_group, units, collected_date, expiry_date))
                conn.commit()
                conn.close()
                st.success(f"✅ Added {units} unit(s) of {blood_group}")

    with tab2:
        conn = get_connection()
        df = pd.read_sql_query("SELECT * FROM inventory WHERE status='available'", conn)
        conn.close()

        if df.empty:
            st.info("No inventory records yet.")
        else:
            st.dataframe(df, use_container_width=True)

            summary = df.groupby("blood_group")["units_available"].sum().reset_index()
            fig = px.bar(
                summary, x="blood_group", y="units_available",
                title="Current Stock by Blood Group", color="blood_group"
            )
            st.plotly_chart(fig, use_container_width=True)


# ---------------------------
# HELPER: Show Primary + Backup donor assignment UI
# ---------------------------
def show_donor_assignments(request_id):
    assignments_df = get_assignments_for_request(request_id)
    if assignments_df.empty:
        st.warning("No available donors found for this blood group right now.")
        return

    icon_header("award", "Primary Donor", tag="h3")
    primary = assignments_df[assignments_df["donor_rank"] == 1].iloc[0]
    st.markdown(
        f"**{primary['name']}** ({primary['city']}) — 📞 {primary['phone']} "
        f"— Status: `{primary['status']}`"
    )

    # Show the SMS result from the "Confirmed" button click that just happened
    # (stored before the rerun so it doesn't flash and disappear).
    feedback_key = f"sms_feedback_{primary['assignment_id']}"
    if feedback_key in st.session_state:
        sms_ok, sms_info = st.session_state.pop(feedback_key)
        if sms_ok:
            st.success(f"✅ Confirmation SMS: {sms_info}")
        else:
            st.warning(f"⚠️ Confirmation SMS not sent: {sms_info}")

    # Manual "Send SMS" button — lets staff (re)send the invite SMS to the donor
    # and see the REAL Twilio result (sent / error) right here, instead of only
    # in the terminal. Useful for testing your Twilio setup.
    if st.button("📩 Send SMS to Donor", key=f"sendsms_{primary['assignment_id']}"):
        sms_ok, sms_info = resend_invite_sms(primary["assignment_id"])
        if sms_ok:
            st.success(f"✅ {sms_info}")
        else:
            st.error(f"❌ {sms_info}")

    col_a, col_b = st.columns(2)
    if primary["status"] != "Confirmed":
        if col_a.button("✅ Confirmed - Donor is coming", key=f"conf_{primary['assignment_id']}"):
            sms_ok, sms_info = mark_donor_confirmed(primary["assignment_id"])
            # Store in session_state so the message survives the st.rerun() below
            # (a rerun happens immediately, so a st.success() shown right before it
            # would otherwise flash and disappear before you could read it).
            st.session_state[f"sms_feedback_{primary['assignment_id']}"] = (sms_ok, sms_info)
            st.rerun()
        if col_b.button("❌ Unavailable - Try backup", key=f"unavail_{primary['assignment_id']}"):
            next_id = mark_donor_unavailable(primary["assignment_id"])
            if next_id:
                st.warning("Primary donor marked unavailable. Next backup donor promoted below ⬇️")
            else:
                st.error("No backup donors left for this blood group!")
            st.rerun()
    else:
        st.success("✅ Donor confirmed and on the way.")
        if st.button("🩸 Mark as Donated (blood collected)", key=f"donated_{primary['assignment_id']}"):
            mark_donor_donated(primary["assignment_id"])
            st.success("🎉 Donation recorded! This donor-patient link is now saved for future reference.")
            st.rerun()

    backups = assignments_df[assignments_df["donor_rank"] > 1]
    # Only reveal the backup donor list once staff has actually clicked
    # "Unavailable - Try backup" at least once for this request (i.e. at least
    # one donor's status is 'Unavailable'). Before that, keep it hidden so the
    # screen isn't cluttered right after creating the request.
    show_backups = (assignments_df["status"] == "Unavailable").any()
    if not backups.empty and show_backups:
        icon_header("life-buoy", "Backup Donors (in priority order)", tag="h3")
        st.dataframe(
            backups[["donor_rank", "name", "phone", "city", "status"]],
            use_container_width=True
        )


# ---------------------------
# VOICE EMERGENCY REQUEST PAGE
# ---------------------------
def voice_request_page():
    icon_header("mic-vocal", "Voice-Based Emergency Blood Request")
    st.caption(
        "Speak the patient name, required blood group and units in one sentence. "
        "Tamil, English or mixed speech is supported. The request is created only after Continue."
    )
    st.caption(
        'Example: "Patient name Ramesh, A positive blood venum, 2 units" / '
        '"பேஷன்ட் பெயர் ரமேஷ், ஏ பாசிட்டிவ் ரத்தம், இரண்டு யூனிட் வேணும்"'
    )

    st.info(
        f"🏥 Requesting on behalf of: **{st.session_state.hospital_name}** "
        f"({st.session_state.hospital_city}) — 📞 {st.session_state.hospital_contact}"
    )

    if st.button("🔄 New Voice Request", key="voice_new_request_top"):
        for key in ("voice_analysis", "voice_result", "voice_audio_path"):
            st.session_state.pop(key, None)
        st.rerun()

    audio_value = st.audio_input("🎤 Record Emergency Request")

    if audio_value is not None:
        temp_path = "temp_voice_request.wav"
        with open(temp_path, "wb") as f:
            f.write(audio_value.getbuffer())
        st.session_state["voice_audio_path"] = temp_path

        if st.button("🔍 Analyze Voice", key="analyze_voice_btn", use_container_width=True):
            with st.spinner("Listening... Analyzing patient name, blood group, units and urgency..."):
                analysis = analyze_voice_request(temp_path)
            st.session_state["voice_analysis"] = analysis
            st.session_state.pop("voice_result", None)
            st.rerun()

    # STEP 1 — AI ANALYSIS
    if "voice_analysis" in st.session_state and "voice_result" not in st.session_state:
        analysis = st.session_state["voice_analysis"]
        icon_header("scan-text", "AI Voice Analysis", tag="h3")
        st.caption("Review what the voice module understood. Nothing is saved to the database yet.")

        transcript = analysis.get("transcribed_text", "").strip()
        if transcript:
            st.markdown(
                f'''<div style="background:#F7FAFC;border:1px solid #DDE7EF;border-radius:14px;padding:16px;margin:8px 0 16px 0;">
                <div style="font-size:13px;color:#64748B;font-weight:600;margin-bottom:6px;">TRANSCRIBED REQUEST</div>
                <div style="font-size:16px;color:#0F172A;line-height:1.55;">{transcript}</div>
                </div>''',
                unsafe_allow_html=True
            )
        else:
            st.error("I couldn't understand the voice recording. Please record again.")

        p_name = analysis.get("detected_patient_name", "Unknown")
        blood_group = analysis.get("detected_blood_group", "Unknown")
        units = analysis.get("detected_units_needed")
        urgency = analysis.get("detected_urgency", "Normal")

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Patient", p_name)
        c2.metric("Blood Group", blood_group)
        c3.metric("Units Needed", units if units is not None else "Not detected")
        c4.metric("Urgency", urgency)

        missing = []
        if p_name == "Unknown":
            missing.append("patient name")
        if blood_group == "Unknown":
            missing.append("blood group")
        if units is None:
            missing.append("units needed")

        if missing:
            st.warning(
                "Could not detect " + ", ".join(missing) + ". Please record the complete request again. "
                "Use the Manual New Request page if you need to enter the details manually."
            )
        else:
            st.success("✓ Voice details detected. Tap Continue to create the emergency request and recommend donors.")
            if st.button("Continue → Create Request & Recommend Donors", key="voice_continue", use_container_width=True):
                with st.spinner("Creating emergency request and finding matching donors..."):
                    result = confirm_voice_request(
                        analysis,
                        st.session_state.hospital_name,
                        st.session_state.hospital_contact,
                        st.session_state.hospital_city,
                    )
                st.session_state["voice_result"] = result
                st.rerun()

    # STEP 2 — REQUEST + DONORS
    if "voice_result" in st.session_state:
        result = st.session_state["voice_result"]
        request_id = result.get("request_id")
        icon_header("circle-check", "Emergency Request Created", tag="h3")
        if request_id:
            st.success(
                f"Request #{request_id} created for {result.get('detected_patient_name', 'Unknown')} "
                f"— {result.get('detected_blood_group', 'Unknown')} — "
                f"{result.get('detected_units_needed', 0)} unit(s)."
            )
            show_donor_assignments(request_id)
        else:
            st.error(result.get("error", "The request could not be created."))


# ---------------------------
# DEMAND PREDICTION & SHORTAGE PAGE
# ---------------------------
def demand_page():
    icon_header("trending-up", "LSTM Blood Demand Prediction & Shortage Warning")
    st.caption("LSTM model predicts next 7 days' demand per blood group and compares it "
               "with current stock to flag shortage risk.")

    if st.button("🧪 Generate Sample History (first time only / demo)"):
        with st.spinner("Generating 180 days of demand history..."):
            generate_synthetic_demand_data(days=180)
        st.success("✅ Sample demand history generated! Now click 'Run Prediction' below.")

    if st.button("▶️ Run Prediction & Shortage Check"):
        with st.spinner("Training LSTM models and predicting demand... (takes ~20-30 sec)"):
            report_df = get_shortage_report()
        st.session_state["shortage_report"] = report_df

    if "shortage_report" in st.session_state:
        df = st.session_state["shortage_report"]
        icon_header("bar-chart-3", "Prediction Results", tag="h3")
        st.dataframe(df, use_container_width=True)

        high_risk = df[df["shortage_risk"] == "🔴 HIGH"]
        if not high_risk.empty:
            st.error(f"⚠️ HIGH shortage risk for: {', '.join(high_risk['blood_group'].tolist())}")


# ---------------------------
# EXPIRY RISK & PRIORITY PAGE
# ---------------------------
def risk_priority_page():
    icon_header("hourglass", "Blood Expiry Risk  +  Emergency Priority Score")

    mark_expired_units()  # auto-update any expired batches

    icon_header("timer", "Blood Expiry Risk", tag="h3")
    expiry_df = get_expiry_risk_report()
    if expiry_df.empty:
        st.info("No inventory records to check.")
    else:
        st.dataframe(expiry_df, use_container_width=True)
        high = expiry_df[expiry_df["expiry_risk"] == "🔴 HIGH"]
        if not high.empty:
            st.warning(f"⚠️ {len(high)} batch(es) expiring within 3 days — use/redistribute urgently.")

    st.divider()

    icon_header("siren", "Emergency Priority Score (Pending Requests)", tag="h3")
    priority_df = get_prioritized_requests()
    if priority_df.empty:
        st.info("No pending blood requests right now.")
    else:
        st.dataframe(priority_df, use_container_width=True)
        st.caption("Higher score = should be served first. "
                   "Score = Urgency + Blood-group rarity + Units needed.")


# ---------------------------
# MANUAL BLOOD REQUEST PAGE
# ---------------------------
def manual_request_page():
    icon_header("clipboard-plus", "New Blood Request (Manual Entry)")
    st.caption("Staff manually enters emergency request details. "
               "Donors are auto-recommended and notified by email + SMS, same as the voice flow.")
    st.info(f"🏥 Requesting on behalf of: **{st.session_state.hospital_name}** "
            f"({st.session_state.hospital_city}) — 📞 {st.session_state.hospital_contact}")

    with st.form("manual_request_form"):
        col1, col2 = st.columns(2)
        with col1:
            patient_name = st.text_input("Patient Name")
            blood_group = st.selectbox(
                "Blood Group Needed", ["A+", "A-", "B+", "B-", "O+", "O-", "AB+", "AB-"]
            )
        with col2:
            units_needed = st.number_input("Units Needed", min_value=1, value=2)
            urgency_level = st.selectbox("Urgency Level", ["Normal", "High", "Critical"])

        submitted = st.form_submit_button("🔎 Create Request & Find Donors")

    if submitted:
        if not patient_name:
            st.warning("Please enter the patient name.")
        else:
            request_id = create_emergency_request(
                patient_name, blood_group, units_needed,
                st.session_state.hospital_name, urgency_level, st.session_state.hospital_contact
            )
            score = calculate_priority_score(urgency_level, blood_group, units_needed)
            donors_df = recommend_donors_for_request(blood_group, st.session_state.hospital_city)
            assign_primary_and_backup_donors(request_id, donors_df)

            st.session_state["manual_request_id"] = request_id
            st.success(f"✅ Request #{request_id} created! Priority Score: {score}/100")

    # Show interactive Primary/Backup donor panel for the most recent manual request
    if "manual_request_id" in st.session_state:
        show_donor_assignments(st.session_state["manual_request_id"])


# ---------------------------
# REQUESTS HISTORY PAGE
# ---------------------------
def history_page():
    icon_header("scroll-text", "All Blood Requests History")

    conn = get_connection()
    df = pd.read_sql_query("SELECT * FROM blood_requests ORDER BY request_date DESC", conn)
    conn.close()

    if df.empty:
        st.info("No requests have been made yet.")
        return

    col1, col2 = st.columns(2)
    with col1:
        status_filter = st.multiselect("Filter by Status", options=df["status"].unique())
    with col2:
        bg_filter = st.multiselect("Filter by Blood Group", options=df["blood_group"].unique())

    filtered = df.copy()
    if status_filter:
        filtered = filtered[filtered["status"].isin(status_filter)]
    if bg_filter:
        filtered = filtered[filtered["blood_group"].isin(bg_filter)]

    st.dataframe(filtered, use_container_width=True)

    colA, colB, colC = st.columns(3)
    colA.metric("Total Requests", len(df))
    colB.metric("Pending", len(df[df["status"] == "Pending"]))
    colC.metric("Fulfilled", len(df[df["status"] == "Fulfilled"]))

    # Allow staff to mark a request as fulfilled
    st.divider()
    icon_header("circle-check", "Update Request Status", tag="h3")
    pending_ids = df[df["status"] == "Pending"]["request_id"].tolist()
    if pending_ids:
        sel_id = st.selectbox("Select Request ID to mark Fulfilled", pending_ids)
        if st.button("Mark as Fulfilled"):
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE blood_requests SET status='Fulfilled' WHERE request_id=?", (sel_id,))
            conn.commit()
            conn.close()
            st.success(f"Request #{sel_id} marked as Fulfilled!")
            st.rerun()
    else:
        st.info("No pending requests to update.")

    # Donor <-> Patient traceability record
    st.divider()
    icon_header("heart-handshake", "Donation History (Donor ↔ Patient Record)", tag="h3")
    st.caption("Permanent record of which donor donated blood for which patient — "
               "useful for future traceability if any blood-safety issue needs investigation.")
    donation_df = get_donation_history()
    if donation_df.empty:
        st.info("No completed donations recorded yet. Mark a confirmed donor as "
                "'Donated' from the Voice/Manual request page once they've given blood.")
    else:
        st.dataframe(donation_df, use_container_width=True)


# ---------------------------
# DASHBOARD (HOME) PAGE
# ---------------------------
def dashboard_page():
    icon_header("chart-no-axes-combined", "Dashboard Overview")

    conn = get_connection()
    donors_count = pd.read_sql_query("SELECT COUNT(*) as c FROM donors", conn)["c"][0]
    inventory_df = pd.read_sql_query("SELECT * FROM inventory WHERE status='available'", conn)
    requests_count = pd.read_sql_query(
        "SELECT COUNT(*) as c FROM blood_requests WHERE status='Pending'", conn
    )["c"][0]
    conn.close()

    total_units = inventory_df["units_available"].sum() if not inventory_df.empty else 0

    col1, col2, col3 = st.columns(3)
    col1.metric("Total Donors", donors_count)
    col2.metric("Total Blood Units in Stock", int(total_units))
    col3.metric("Pending Requests", requests_count)

    if not inventory_df.empty:
        summary = inventory_df.groupby("blood_group")["units_available"].sum().reset_index()
        fig = px.pie(
            summary, names="blood_group", values="units_available",
            title="Blood Stock Distribution"
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Add inventory to see stock charts here.")


# ---------------------------
# MAIN APP NAVIGATION
# ---------------------------
def main_app():
    st.sidebar.markdown(
        f"""
        <div style="text-align:center; padding: 6px 10px 14px 10px;">
            <div style="font-size:40px; line-height:1;">🩸</div>
            <h3 style="color:white; margin:4px 0 10px 0; letter-spacing:0.5px;">Blood Bank</h3>
            <div style="background: rgba(255,255,255,0.08); border-radius:12px; padding:10px 12px;">
                <p style="color:#FFFFFF; margin:0; font-size:16px; font-weight:600; display:flex;
                           align-items:center; justify-content:center; gap:8px;">
                    {licon("user-cog", 18, invert=True)}<span>{st.session_state.staff_name}</span>
                </p>
                <p style="color:#FFE4E4; margin:6px 0 0 0; font-size:16px; font-weight:600;
                           display:flex; align-items:center; justify-content:center; gap:8px;">
                    {licon("hospital", 18, invert=True)}<span>{st.session_state.hospital_name}</span>
                </p>
            </div>
        </div>
        <hr style="border-color: rgba(255,255,255,0.2); margin: 4px 0 10px 0;">
        """,
        unsafe_allow_html=True
    )
    if st.sidebar.button("✏️ Edit Hospital Details"):
        st.session_state.hospital_profile_set = False
        st.rerun()

    with st.sidebar:
        page = option_menu(
            menu_title="Navigate",
            options=["Dashboard", "Donor Management", "Inventory Management",
                     "Voice Emergency Request", "New Request (Manual)", "Requests History",
                     "Demand Prediction", "Expiry & Priority"],
            icons=["bar-chart-line", "heart", "boxes",
                   "mic", "pencil-square", "journal-text",
                   "graph-up-arrow", "hourglass-split"],
            menu_icon="person-gear",
            default_index=0,
            styles={
                "container": {"padding": "0!important", "background-color": "#B71C1C"},
                "menu-title": {"color": "white", "font-weight": "500", "font-size": "14px"},
                "menu-icon": {"color": "white", "font-size": "14px"},
                "icon": {"color": "white", "font-size": "18px"},
                "nav-link": {
                    "color": "white",
                    "font-size": "15px",
                    "text-align": "left",
                    "margin": "2px 0px",
                    "border-radius": "8px",
                    "background-color": "#B71C1C",
                    "--hover-color": "#961818",
                },
                "nav-link-selected": {"background-color": "#7A0C0C", "color": "white"},
            }
        )

    if st.sidebar.button("Logout"):
        st.session_state.logged_in = False
        st.rerun()

    if page == "Dashboard":
        dashboard_page()
    elif page == "Donor Management":
        donor_page()
    elif page == "Inventory Management":
        inventory_page()
    elif page == "Voice Emergency Request":
        voice_request_page()
    elif page == "New Request (Manual)":
        manual_request_page()
    elif page == "Requests History":
        history_page()
    elif page == "Demand Prediction":
        demand_page()
    elif page == "Expiry & Priority":
        risk_priority_page()


# ---------------------------
# APP ENTRY POINT
# ---------------------------
if not st.session_state.logged_in:
    login_page()
elif not st.session_state.hospital_profile_set:
    hospital_profile_page()
else:
    main_app()