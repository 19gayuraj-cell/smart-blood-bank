"""
database.py
------------
Blood Bank Management System - Database Setup
This file creates the SQLite database and all required tables.
Run this file ONCE first: python database.py
"""

import sqlite3
import hashlib
import os

DB_NAME = "blood_bank.db"


def hash_password(password: str, salt: str = None) -> str:
    """
    Hashes a password using PBKDF2-HMAC-SHA256 (built into Python, no extra
    library needed). Returns "salt$hash" so it can be verified later.
    """
    if salt is None:
        salt = os.urandom(16).hex()
    pw_hash = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000
    ).hex()
    return f"{salt}${pw_hash}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Checks a plain-text password against a stored 'salt$hash' value."""
    try:
        salt, _ = stored_hash.split("$")
    except ValueError:
        return False  # malformed / legacy plain-text hash
    return hash_password(password, salt) == stored_hash


def get_connection():
    """Returns a connection object to the SQLite database."""
    conn = sqlite3.connect(DB_NAME, check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_tables():
    conn = get_connection()
    cursor = conn.cursor()

    # 1. Hospital Staff Login Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS staff (
            staff_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'admin',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 2. Donor Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS donors (
            donor_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            age INTEGER NOT NULL,
            gender TEXT,
            blood_group TEXT NOT NULL,
            phone TEXT NOT NULL,
            email TEXT,
            city TEXT,
            last_donation_date DATE,
            is_available INTEGER DEFAULT 1,        -- 1 = available, 0 = not available
            response_rate REAL DEFAULT 100.0,       -- % of times donor responded when contacted
            total_donations INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 3. Blood Inventory Table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS inventory (
            unit_id INTEGER PRIMARY KEY AUTOINCREMENT,
            blood_group TEXT NOT NULL,
            units_available INTEGER NOT NULL,
            collected_date DATE NOT NULL,
            expiry_date DATE NOT NULL,
            status TEXT DEFAULT 'available'         -- available / used / expired
        )
    """)

    # 4. Blood Request Table (Emergency Requests)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS blood_requests (
            request_id INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_name TEXT NOT NULL,
            blood_group TEXT NOT NULL,
            units_needed INTEGER NOT NULL,
            hospital_name TEXT,
            urgency_level TEXT DEFAULT 'Normal',    -- Normal / High / Critical
            request_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'Pending'           -- Pending / Fulfilled / Rejected
        )
    """)

    # 5. Demand History Table (used later for LSTM training data)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS demand_history (
            record_id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_date DATE NOT NULL,
            blood_group TEXT NOT NULL,
            units_demanded INTEGER NOT NULL
        )
    """)

    # 6. Request-Donor Assignment Table (Primary + Backup donors per request)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS request_assignments (
            assignment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            request_id INTEGER NOT NULL,
            donor_id INTEGER NOT NULL,
            donor_rank INTEGER NOT NULL,            -- 1 = Primary, 2,3,4.. = Backup
            status TEXT DEFAULT 'Waiting',          -- Waiting / Confirmed / Unavailable / Donated
            assigned_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (request_id) REFERENCES blood_requests(request_id),
            FOREIGN KEY (donor_id) REFERENCES donors(donor_id)
        )
    """)

    conn.commit()

    # Create a default admin login (username: admin, password: admin123)
    cursor.execute("SELECT * FROM staff WHERE username = 'admin'")
    if not cursor.fetchone():
        cursor.execute(
            "INSERT INTO staff (name, username, password, role) VALUES (?, ?, ?, ?)",
            ("Administrator", "admin", hash_password("admin123"), "admin")
        )
        conn.commit()

    conn.close()
    print("✅ Database and tables created successfully!")
    print("✅ Default login -> username: admin | password: admin123")


if __name__ == "__main__":
    create_tables()