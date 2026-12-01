"""
demand_module.py
------------------
1) LSTM Blood Demand Prediction
2) Blood Shortage Early-Warning System (built on top of the LSTM prediction)

Since a real hospital won't have months of history on Day 1, this module
also includes a function to generate realistic SYNTHETIC demand history
so the LSTM has data to train on for your demo/presentation.
"""

import numpy as np
import pandas as pd
from datetime import date, timedelta
from database import get_connection

BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "O+", "O-", "AB+", "AB-"]

# Different average daily demand per blood group (O+ and A+ are most common)
BASE_DEMAND = {
    "O+": 6, "A+": 5, "B+": 4, "AB+": 2,
    "O-": 3, "A-": 2, "B-": 2, "AB-": 1
}


# ---------------------------------------------------
# STEP 1: Generate synthetic demand history (for demo)
# ---------------------------------------------------
def generate_synthetic_demand_data(days: int = 180):
    """
    Fills demand_history table with `days` days of realistic-looking
    daily demand data for every blood group (with weekly pattern + noise).
    Safe to re-run — clears old synthetic data first.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM demand_history")

    start = date.today() - timedelta(days=days)
    rng = np.random.default_rng(42)

    for bg in BLOOD_GROUPS:
        base = BASE_DEMAND[bg]
        for i in range(days):
            current_day = start + timedelta(days=i)
            weekday_factor = 1.3 if current_day.weekday() in [5, 6] else 1.0  # weekend spike
            noise = rng.normal(0, 1)
            demand = max(0, round(base * weekday_factor + noise))
            cursor.execute("""
                INSERT INTO demand_history (record_date, blood_group, units_demanded)
                VALUES (?, ?, ?)
            """, (current_day.isoformat(), bg, demand))

    conn.commit()
    conn.close()


# ---------------------------------------------------
# STEP 2: Build & train a small LSTM per blood group
# ---------------------------------------------------
def _make_sequences(series: np.ndarray, window: int = 7):
    X, y = [], []
    for i in range(len(series) - window):
        X.append(series[i:i + window])
        y.append(series[i + window])
    return np.array(X), np.array(y)


def train_and_predict_demand(blood_group: str, window: int = 7, forecast_days: int = 7):
    """
    Trains a lightweight NumPy-based LSTM on the demand_history for one
    blood group and forecasts total demand for the next `forecast_days` days.
    Returns: predicted_total_units (int), daily_predictions (list)
    """
    from lstm_numpy import SimpleLSTM

    conn = get_connection()
    df = pd.read_sql_query("""
        SELECT record_date, units_demanded FROM demand_history
        WHERE blood_group = ? ORDER BY record_date ASC
    """, conn, params=(blood_group,))
    conn.close()

    if len(df) < window + 5:
        return None, []  # not enough data yet

    series = df["units_demanded"].values.astype("float64")
    series_max = series.max() if series.max() > 0 else 1
    norm_series = series / series_max  # simple normalization

    X, y = _make_sequences(norm_series, window)

    model = SimpleLSTM(hidden_size=8, seed=hash(blood_group) % (2**31))
    model.fit(X, y)

    # Roll forward to forecast `forecast_days` future values
    last_window = norm_series[-window:].tolist()
    daily_predictions = []
    for _ in range(forecast_days):
        next_val = model.predict_one(last_window[-window:])
        next_val = max(0, next_val)
        daily_predictions.append(round(next_val * series_max, 1))
        last_window.append(next_val)

    predicted_total = int(round(sum(daily_predictions)))
    return predicted_total, daily_predictions


# ---------------------------------------------------
# STEP 3: Blood Shortage Early-Warning
# ---------------------------------------------------
def get_current_stock(blood_group: str) -> int:
    conn = get_connection()
    df = pd.read_sql_query("""
        SELECT SUM(units_available) as total FROM inventory
        WHERE blood_group = ? AND status = 'available'
    """, conn, params=(blood_group,))
    conn.close()
    total = df["total"][0]
    return int(total) if total else 0


def get_shortage_report(forecast_days: int = 7):
    """
    For every blood group: current stock vs predicted demand for next N days.
    Returns a DataFrame with a Shortage Risk label + suggested units to collect.
    """
    rows = []
    for bg in BLOOD_GROUPS:
        predicted_total, _ = train_and_predict_demand(bg, forecast_days=forecast_days)
        current_stock = get_current_stock(bg)

        if predicted_total is None:
            rows.append({
                "blood_group": bg, "current_stock": current_stock,
                "predicted_demand_next_7d": "No data",
                "shortage_risk": "N/A", "suggested_units_to_collect": "N/A"
            })
            continue

        deficit = predicted_total - current_stock
        if deficit > predicted_total * 0.5:
            risk = "🔴 HIGH"
        elif deficit > 0:
            risk = "🟠 MEDIUM"
        else:
            risk = "🟢 LOW"

        rows.append({
            "blood_group": bg,
            "current_stock": current_stock,
            "predicted_demand_next_7d": predicted_total,
            "shortage_risk": risk,
            "suggested_units_to_collect": max(0, deficit)
        })

    return pd.DataFrame(rows)