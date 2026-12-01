from flask import Blueprint, render_template, request, redirect, url_for, session
import sqlite3
import hashlib
import pandas as pd

main = Blueprint("main", __name__)

DB_NAME = "blood_bank.db"


def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


# ================= HOME =================

@main.route("/")
def home():
    return render_template("index.html")


# ================= STAFF LOGIN =================

@main.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        password_hash = hashlib.sha256(
            password.encode()
        ).hexdigest()

        conn = get_db()

        staff = conn.execute(
            """
            SELECT username, hospital_name
            FROM staff
            WHERE username = ?
            AND password_hash = ?
            """,
            (username, password_hash)
        ).fetchone()

        conn.close()

        if staff:

            session["logged_in"] = True
            session["username"] = staff["username"]
            session["hospital_name"] = staff["hospital_name"]

            return redirect(url_for("main.dashboard"))

        return render_template(
            "login.html",
            error="Invalid username or password"
        )

    return render_template("login.html")


# ================= LOGOUT =================

@main.route("/logout")
def logout():

    session.clear()

    return redirect(url_for("main.login"))


# ================= DASHBOARD =================

@main.route("/dashboard")
def dashboard():

    if not session.get("logged_in"):
        return redirect(url_for("main.login"))

    return render_template(
        "admin_dashboard.html",
        username=session.get("username"),
        hospital_name=session.get("hospital_name")
    )


# ================= SHORTAGE WARNING =================

@main.route("/shortage-warning")
def shortage_warning():

    if not session.get("logged_in"):
        return redirect(url_for("main.login"))

    conn = get_db()

    query = """
        SELECT
            bi.blood_group,
            bi.current_stock,
            dp.predicted_demand
        FROM blood_inventory bi
        JOIN demand_prediction dp
        ON bi.blood_group = dp.blood_group
    """

    rows = conn.execute(query).fetchall()

    conn.close()

    shortage_data = []

    for row in rows:

        blood_group = row["blood_group"]
        stock = row["current_stock"]
        demand = row["predicted_demand"]

        if demand == 0:

            risk = "LOW"
            units_to_collect = 0

        else:

            ratio = stock / demand

            if ratio < 0.85:
                risk = "HIGH"

            elif ratio < 1.0:
                risk = "MEDIUM"

            else:
                risk = "LOW"

            units_to_collect = max(demand - stock, 0)

        shortage_data.append({
            "blood_group": blood_group,
            "current_stock": stock,
            "predicted_demand": demand,
            "shortage_risk": risk,
            "units_to_collect": units_to_collect
        })

    return render_template(
        "shortage_warning.html",
        shortage_data=shortage_data
    )