"""
sms_module.py
---------------
Sends SMS notifications to donors when assigned to an emergency request,
using Fast2SMS (an India-focused SMS API — works for Indian phone numbers
without needing the DLT/template registration that Twilio requires for India).

⚠️ SETUP REQUIRED before this sends real SMS:
   1. Create a free account: https://www.fast2sms.com
   2. Go to "Dev API" in the dashboard, copy your API Key.
   3. pip install requests   (usually already installed)
   4. Fill in FAST2SMS_API_KEY below.

If not configured, the app will NOT crash — it prints the SMS to the
terminal instead (safe fallback for demo/no-internet situations).

NOTE ON THE FREE "Quick SMS" ROUTE (route=q):
Fast2SMS's free-credit route sends plain custom text (no template needed),
but it only works for the mobile number registered on YOUR Fast2SMS account
(i.e. your own number) until you add paid wallet balance. This is similar to
Twilio's "trial account" restriction — for a real multi-donor demo, add a
small amount of wallet balance on Fast2SMS (as low as ₹10-50 works) to
unlock sending to any Indian number.
"""

import requests

FAST2SMS_API_KEY = "RObNvIU8L9GzStW3Japs61eCBEQdfurZ527YkVMH0wlxgmXATcRIgSTa4ef75trHuChicxoWEkbvsK10"

SMS_CONFIGURED = (FAST2SMS_API_KEY != "your_fast2sms_api_key_here" and FAST2SMS_API_KEY.strip() != "")


def send_sms(to_phone: str, message: str) -> tuple[bool, str]:
    """
    Sends an SMS via Fast2SMS. Returns (success, info_message).
    info_message is shown directly in the Streamlit app (not just the terminal)
    so you can see the REAL reason it failed.
    """
    if not to_phone:
        return False, "No phone number on file for this donor."

    if not SMS_CONFIGURED:
        print(f"[SMS SIMULATED] To: {to_phone}\n{message}\n")
        return False, "SMS not sent — FAST2SMS_API_KEY is not filled in sms_module.py yet."

    # Fast2SMS expects a plain 10-digit Indian number, no +91 / country code
    digits = "".join(ch for ch in to_phone if ch.isdigit())
    clean_number = digits[-10:] if len(digits) >= 10 else digits

    try:
        response = requests.post(
            "https://www.fast2sms.com/dev/bulkV2",
            headers={"authorization": FAST2SMS_API_KEY},
            data={
                "route": "q",          # Quick SMS — free-credit route, no DLT template needed
                "message": message,
                "language": "english",
                "flash": 0,
                "numbers": clean_number,
            },
            timeout=15,
        )
        result = response.json()
        if result.get("return") is True:
            return True, f"SMS sent to {clean_number}"
        else:
            # Fast2SMS puts the real failure reason in "message" (a list of strings)
            reason = result.get("message", result)
            return False, f"Fast2SMS error: {reason}"
    except ModuleNotFoundError:
        return False, "The 'requests' package isn't installed. Run: pip install requests"
    except Exception as e:
        return False, f"Fast2SMS error: {e}"


def notify_donor_sms(donor_phone: str, donor_name: str, blood_group: str,
                      hospital_name: str, hospital_contact: str, urgency: str,
                      role: str = "Primary") -> tuple[bool, str]:
    """Builds and sends a short SMS alert to a donor (Primary or Backup)."""
    hospital_line = hospital_name or "the hospital"
    contact_line = f" Contact: {hospital_contact}" if hospital_contact else ""

    if role == "Primary":
        message = (
            f"URGENT: {blood_group} blood needed at {hospital_line} "
            f"(Urgency: {urgency}). You are the PRIMARY donor. "
            f"Please respond ASAP.{contact_line} - Smart Blood Bank"
        )
    else:
        message = (
            f"{blood_group} blood needed soon at {hospital_line}. "
            f"You are on the BACKUP list, may be contacted shortly.{contact_line} "
            f"- Smart Blood Bank"
        )
    return send_sms(donor_phone, message)


def notify_donor_confirmation_sms(donor_phone: str, donor_name: str, blood_group: str,
                                   hospital_name: str, hospital_contact: str) -> tuple[bool, str]:
    """
    Sent to a donor's phone the moment staff clicks
    '✅ Confirmed - Donor is coming' in the app, thanking them and
    reminding them of where to go.
    """
    hospital_line = hospital_name or "the hospital"
    contact_line = f" Contact: {hospital_contact}" if hospital_contact else ""
    message = (
        f"Thank you {donor_name}! You've been confirmed as the {blood_group} "
        f"blood donor for {hospital_line}.{contact_line} Please reach the "
        f"hospital blood bank counter at your earliest. - Smart Blood Bank"
    )
    return send_sms(donor_phone, message)