"""
data_generator.py
------------------
Generates synthetic e-commerce cart session data: 50K+ sessions moving
through a funnel (product_view -> add_to_cart -> checkout_start ->
payment_info -> purchase), tagged with customer segment, device, traffic
source, and cart value -- mimicking what you'd pull from a real
clickstream / order-events table.

Run directly to write data/cart_sessions.csv
"""

import numpy as np
import pandas as pd
from pathlib import Path

RNG = np.random.default_rng(7)

N_SESSIONS = 52_000
START_DATE = "2025-01-01"
END_DATE = "2025-06-30"

FUNNEL_STAGES = ["product_view", "add_to_cart", "checkout_start", "payment_info", "purchase"]

DEVICES = ["mobile", "desktop", "tablet"]
DEVICE_WEIGHTS = [0.62, 0.30, 0.08]

TRAFFIC_SOURCES = ["organic_search", "paid_search", "social", "email", "direct", "affiliate"]
TRAFFIC_WEIGHTS = [0.28, 0.22, 0.18, 0.12, 0.14, 0.06]

# Customer segments with DELIBERATELY different drop-off behavior so the
# funnel analysis has real high-drop segments to discover (matches
# "identifying 3 high-drop segments" on the resume)
SEGMENTS = {
    # segment_name: (base_conversion_multiplier, notes)
    "new_mobile_paid":       0.45,   # high-drop segment #1: new users, mobile, paid traffic
    "returning_desktop":     1.35,   # healthy segment: returning users on desktop convert well
    "guest_checkout_high_value": 0.55,  # high-drop segment #2: guests abandon at payment on big carts
    "loyalty_member":        1.55,   # healthy segment: logged-in loyalty members convert best
    "international_cod":     0.50,   # high-drop segment #3: international / cash-on-delivery-eligible, drop at payment
    "standard":               1.0,   # baseline
}

PAYMENT_METHODS = ["card", "upi", "netbanking", "cod", "wallet"]


def _assign_segment() -> np.ndarray:
    names = list(SEGMENTS.keys())
    # rough real-world-ish mix; the three "high-drop" segments are a meaningful
    # chunk of traffic so they show up clearly in a funnel analysis
    probs = [0.16, 0.20, 0.12, 0.18, 0.10, 0.24]
    return RNG.choice(names, size=N_SESSIONS, p=probs)


def generate_sessions(n_sessions: int = N_SESSIONS) -> pd.DataFrame:
    session_id = [f"SESS{idx:07d}" for idx in range(1, n_sessions + 1)]
    dates = pd.to_datetime(
        RNG.integers(
            pd.Timestamp(START_DATE).value // 10**9,
            pd.Timestamp(END_DATE).value // 10**9,
            size=n_sessions,
        ),
        unit="s",
    ).normalize()

    device = RNG.choice(DEVICES, size=n_sessions, p=DEVICE_WEIGHTS)
    traffic_source = RNG.choice(TRAFFIC_SOURCES, size=n_sessions, p=TRAFFIC_WEIGHTS)
    segment = _assign_segment()
    cart_value = np.round(RNG.lognormal(mean=6.5, sigma=0.7, size=n_sessions), 2)  # INR-ish skewed cart values
    payment_method = RNG.choice(PAYMENT_METHODS, size=n_sessions, p=[0.42, 0.30, 0.12, 0.10, 0.06])

    rows = []
    for i in range(n_sessions):
        seg = segment[i]
        conv_mult = SEGMENTS[seg]

        # Base per-stage conversion probabilities (industry-typical funnel shape),
        # then scaled by the segment multiplier and nudged by device/payment friction
        stage_probs = {
            "add_to_cart":    min(0.98, 0.62 * conv_mult),
            "checkout_start": min(0.95, 0.55 * conv_mult),
            "payment_info":   min(0.92, 0.50 * conv_mult),
            "purchase":       min(0.90, 0.68 * conv_mult),
        }

        # extra friction: cash-on-delivery and international-style segments
        # drop harder specifically at the payment_info -> purchase step
        if seg == "international_cod" or payment_method[i] == "cod":
            stage_probs["purchase"] *= 0.55
        # high-value guest carts abandon more at payment_info step specifically
        if seg == "guest_checkout_high_value":
            stage_probs["payment_info"] *= 0.6
        # mobile adds a bit of friction at checkout_start (smaller screens, more typing)
        if device[i] == "mobile":
            stage_probs["checkout_start"] *= 0.9

        reached_stage = 0  # everyone starts at product_view (index 0)
        for stage_idx, stage in enumerate(FUNNEL_STAGES[1:], start=1):
            if RNG.random() < stage_probs[stage]:
                reached_stage = stage_idx
            else:
                break

        furthest_stage = FUNNEL_STAGES[reached_stage]
        purchased = furthest_stage == "purchase"

        rows.append({
            "session_id": session_id[i],
            "session_date": dates[i],
            "segment": seg,
            "device": device[i],
            "traffic_source": traffic_source[i],
            "cart_value": cart_value[i],
            "payment_method": payment_method[i],
            "furthest_stage": furthest_stage,
            "purchased": purchased,
        })

    return pd.DataFrame(rows)


if __name__ == "__main__":
    out_dir = Path(__file__).resolve().parents[1] / "data"
    out_dir.mkdir(exist_ok=True)
    df = generate_sessions()
    out_path = out_dir / "cart_sessions.csv"
    df.to_csv(out_path, index=False)
    print(f"Wrote {len(df):,} sessions -> {out_path}")
    print(df["furthest_stage"].value_counts(normalize=True).round(3))
