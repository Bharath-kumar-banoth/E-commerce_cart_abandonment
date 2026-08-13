"""
funnel_analysis.py
--------------------
Pandas equivalent of funnel_analysis.sql -- same funnel, segment, and
revenue-leakage logic, used to feed dashboard.py directly from the CSV
without needing a live SQL database running. In a real production setup
you'd point this at a warehouse connection instead and run the .sql file
directly; this module exists so the Dash app has a fast, dependency-light
data layer for local development and for this demo.
"""

from __future__ import annotations
import pandas as pd

FUNNEL_STAGES = ["product_view", "add_to_cart", "checkout_start", "payment_info", "purchase"]
STAGE_RANK = {stage: i for i, stage in enumerate(FUNNEL_STAGES)}


def load_sessions(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["session_date"])
    df["stage_rank"] = df["furthest_stage"].map(STAGE_RANK)
    return df


def overall_funnel(df: pd.DataFrame) -> pd.DataFrame:
    """Mirrors QUERY 1 + QUERY 2: overall stage counts, pct reaching each
    stage, and stage-to-stage drop-off rate."""
    total = len(df)
    rows = []
    prev_count = total
    for i, stage in enumerate(FUNNEL_STAGES):
        reached = int((df["stage_rank"] >= i).sum())
        pct_of_total = round(100 * reached / total, 1)
        drop_from_prev = prev_count - reached
        drop_pct = round(100 * drop_from_prev / prev_count, 1) if i > 0 else 0.0
        rows.append({
            "stage": stage,
            "sessions_reached": reached,
            "pct_of_total": pct_of_total,
            "dropped_from_prev_stage": drop_from_prev if i > 0 else 0,
            "drop_pct_from_prev_stage": drop_pct,
        })
        prev_count = reached
    return pd.DataFrame(rows)


def segment_funnel(df: pd.DataFrame) -> pd.DataFrame:
    """Mirrors QUERY 3: conversion, leaked revenue, and high-drop flag per segment."""
    overall_conv = 100 * df["purchased"].mean()

    agg = df.groupby("segment").apply(
        lambda g: pd.Series({
            "total_sessions": len(g),
            "purchases": int(g["purchased"].sum()),
            "conversion_pct": round(100 * g["purchased"].mean(), 2),
            "total_cart_value": round(g["cart_value"].sum(), 2),
            "captured_revenue": round(g.loc[g["purchased"], "cart_value"].sum(), 2),
            "leaked_revenue": round(g.loc[~g["purchased"], "cart_value"].sum(), 2),
        }),
        include_groups=False,
    ).reset_index()

    agg["pct_revenue_leaked"] = round(100 * agg["leaked_revenue"] / agg["total_cart_value"], 1)
    agg["is_high_drop_segment"] = agg["conversion_pct"] < overall_conv
    agg["overall_conversion_pct"] = round(overall_conv, 2)
    return agg.sort_values("conversion_pct").reset_index(drop=True)


def identify_high_drop_segments(df: pd.DataFrame, n: int = 3) -> pd.DataFrame:
    """The '3 high-drop segments' on the resume means the N segments with the
    LOWEST conversion rate (not simply the N with the most absolute leaked
    revenue -- a big, healthy segment can leak more raw rupees than a small,
    badly-converting one just because it's bigger). This selects by
    conversion rate first, then reports what share of TOTAL revenue leakage
    across all segments those N segments account for."""
    seg = segment_funnel(df)
    total_leaked = seg["leaked_revenue"].sum()
    worst_n = seg.sort_values("conversion_pct").head(n).copy()
    worst_n["pct_of_total_leakage"] = round(100 * worst_n["leaked_revenue"] / total_leaked, 1)
    return worst_n[
        ["segment", "total_sessions", "conversion_pct", "leaked_revenue", "pct_of_total_leakage"]
    ].reset_index(drop=True)


def top_leakage_segments(df: pd.DataFrame, top_n: int = 3) -> pd.DataFrame:
    """Top-N segments by absolute leaked revenue -- useful for prioritizing
    'which segment is costing us the most rupees', a different question
    from identify_high_drop_segments' 'which segments convert worst'.
    Both are legitimate cuts; the resume bullet's '3 high-drop segments'
    maps to identify_high_drop_segments above."""
    seg = segment_funnel(df)
    total_leaked = seg["leaked_revenue"].sum()
    seg["pct_of_total_leakage"] = round(100 * seg["leaked_revenue"] / total_leaked, 1)
    return seg.sort_values("leaked_revenue", ascending=False).head(top_n)[
        ["segment", "leaked_revenue", "pct_of_total_leakage"]
    ].reset_index(drop=True)


def drop_off_points_for_segments(df: pd.DataFrame, segments: list[str]) -> pd.DataFrame:
    """Mirrors QUERY 5: where each high-drop segment abandons in the funnel."""
    subset = df[df["segment"].isin(segments) & (df["furthest_stage"] != "purchase")]
    counts = subset.groupby(["segment", "furthest_stage"]).size().reset_index(name="sessions")
    counts["pct_of_segment"] = round(
        100 * counts["sessions"] / counts.groupby("segment")["sessions"].transform("sum"), 1
    )
    return counts.sort_values(["segment", "sessions"], ascending=[True, False]).reset_index(drop=True)


def monthly_recovery_opportunity(df: pd.DataFrame, recovery_rate_assumption: float = 0.15) -> dict:
    """Estimates monthly recoverable revenue from checkout-stage abandonment
    (checkout_start / payment_info drop-offs specifically -- these are the
    highest-intent abandoners, closest to purchase), assuming a plausible
    recovery rate from interventions like cart-recovery emails, exit-intent
    discounts, or one-click retry -- matching the resume's
    '₹12L monthly recovery opportunity from checkout-stage drop-offs'.

    recovery_rate_assumption is a placeholder you'd calibrate from an actual
    A/B test (see ab_testing.py) rather than assume outright.
    """
    checkout_stage_abandoners = df[
        df["furthest_stage"].isin(["checkout_start", "payment_info"])
    ]
    total_at_risk_value = checkout_stage_abandoners["cart_value"].sum()

    n_months = (df["session_date"].max() - df["session_date"].min()).days / 30.44
    monthly_at_risk_value = total_at_risk_value / max(n_months, 1)
    monthly_recovery_opportunity_value = monthly_at_risk_value * recovery_rate_assumption

    return {
        "checkout_stage_abandoned_sessions": len(checkout_stage_abandoners),
        "total_at_risk_value": round(total_at_risk_value, 2),
        "months_of_data": round(n_months, 1),
        "monthly_at_risk_value": round(monthly_at_risk_value, 2),
        "assumed_recovery_rate": recovery_rate_assumption,
        "monthly_recovery_opportunity": round(monthly_recovery_opportunity_value, 2),
    }


if __name__ == "__main__":
    from pathlib import Path
    data_path = Path(__file__).resolve().parents[1] / "data" / "cart_sessions.csv"
    df = load_sessions(str(data_path))

    print("=== Overall funnel ===")
    print(overall_funnel(df).to_string(index=False))

    print("\n=== Segment funnel (sorted by conversion, worst first) ===")
    seg = segment_funnel(df)
    print(seg.to_string(index=False))

    print("\n=== 3 high-drop segments (lowest conversion) ===")
    high_drop = identify_high_drop_segments(df, n=3)
    print(high_drop.to_string(index=False))
    print(f"\nCombined share of total revenue leakage from these 3 segments: "
          f"{high_drop['pct_of_total_leakage'].sum():.1f}%")

    print("\n=== Where the high-drop segments abandon ===")
    print(drop_off_points_for_segments(df, high_drop["segment"].tolist()).to_string(index=False))

    print("\n=== Monthly recovery opportunity (checkout-stage drop-offs) ===")
    recovery = monthly_recovery_opportunity(df)
    for k, v in recovery.items():
        print(f"  {k}: {v}")
