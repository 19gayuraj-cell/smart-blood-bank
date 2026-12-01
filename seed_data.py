"""
seed_data.py
--------------
Quickly fills the database with realistic sample donors + inventory
so you don't have to type 20+ donors by hand before your demo.

Run this ONCE after database.py:
    python seed_data.py

Safe to re-run — it clears old sample data first.
"""

import random
from datetime import date, timedelta
from database import get_connection, create_tables

FIRST_NAMES = [
    "Arun", "Priya", "Karthik", "Divya", "Suresh", "Meena", "Vignesh", "Kavya",
    "Ramesh", "Lakshmi", "Sanjay", "Anitha", "Praveen", "Deepa", "Manoj", "Shalini",
    "Vijay", "Nithya", "Ajay", "Swetha", "Bala", "Revathi", "Gokul", "Pooja",
    "Harish", "Sindhu", "Naveen", "Keerthi", "Dinesh", "Aishwarya"
]
LAST_NAMES = ["Kumar", "Raj", "Prasad", "Murthy", "Iyer", "Pillai", "Nair", "Reddy", "Venkatesh", "Krishnan"]
CITIES = ["Chennai", "Coimbatore", "Madurai", "Trichy", "Salem", "Tirunelveli", "Erode", "Vellore"]
BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "O+", "O-", "AB+", "AB-"]
# Weighted so O+ and A+ are more common (realistic distribution)
BLOOD_WEIGHTS = [18, 6, 15, 5, 25, 8, 6, 3]


def seed_donors(count: int = 30):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM donors")

    for i in range(count):
        name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
        age = random.randint(19, 55)
        gender = random.choice(["Male", "Female"])
        blood_group = random.choices(BLOOD_GROUPS, weights=BLOOD_WEIGHTS, k=1)[0]
        phone = f"9{random.randint(100000000, 999999999)}"
        email = f"{name.split()[0].lower()}{random.randint(1,99)}@example.com"
        city = random.choice(CITIES)
        days_ago = random.randint(10, 300)
        last_donation = date.today() - timedelta(days=days_ago)
        is_available = random.choices([1, 0], weights=[85, 15], k=1)[0]
        response_rate = round(random.uniform(55, 99), 1)
        total_donations = random.randint(0, 12)

        cursor.execute("""
            INSERT INTO donors
            (name, age, gender, blood_group, phone, email, city,
             last_donation_date, is_available, response_rate, total_donations)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (name, age, gender, blood_group, phone, email, city,
              last_donation, is_available, response_rate, total_donations))

    conn.commit()
    conn.close()
    print(f"✅ {count} sample donors added.")


def seed_inventory():
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM inventory")

    for bg in BLOOD_GROUPS:
        # Add 2-3 batches per blood group with different collection dates
        for _ in range(random.randint(2, 3)):
            units = random.randint(2, 10)
            days_ago = random.randint(0, 35)  # some batches close to expiry, some fresh
            collected_date = date.today() - timedelta(days=days_ago)
            expiry_date = collected_date + timedelta(days=42)

            cursor.execute("""
                INSERT INTO inventory (blood_group, units_available, collected_date, expiry_date)
                VALUES (?, ?, ?, ?)
            """, (bg, units, collected_date, expiry_date))

    conn.commit()
    conn.close()
    print("✅ Sample inventory added (with some batches near expiry for demo).")


if __name__ == "__main__":
    create_tables()
    seed_donors(30)
    seed_inventory()
    print("\n🎉 Demo data ready! Open the app and check Donor Management / Inventory / Dashboard.")