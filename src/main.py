"""
main.py
--------
Runs the full analysis pipeline (no dashboard -- use dashboard.py separately
for the interactive Dash app) and writes CSV reports to outputs/:

  1. Funnel analysis: overall funnel, segment conversion, 3 high-drop
     segments, revenue leakage, monthly recovery opportunity
  2. A/B testing: sample size requirement + simulated results for the
     3 retention strategies

Usage:
    python src/main.py
"""

from pathlib import Path

from funnel_analysis import (
    load_sessions,
    overall_funnel,
    segment_funnel,
    identify_high_drop_segments,
    drop_off_points_for_segments,
    monthly_recovery_opportunity,
)
from ab_testing import run_full_ab_test_suite

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def main():
    data_path = ROOT / "data" / "cart_sessions.csv"
    if not data_path.exists():
        from data_generator import generate_sessions
        data_path.parent.mkdir(exist_ok=True)
        generate_sessions().to_csv(data_path, index=False)

    df = load_sessions(str(data_path))
    out_dir = ROOT / "outputs"
    out_dir.mkdir(exist_ok=True)

    print("=" * 70)
    print("FUNNEL ANALYSIS")
    print("=" * 70)

    funnel = overall_funnel(df)
    print(funnel.to_string(index=False))
    funnel.to_csv(out_dir / "overall_funnel.csv", index=False)

    seg = segment_funnel(df)
    seg.to_csv(out_dir / "segment_funnel.csv", index=False)

    high_drop = identify_high_drop_segments(df, n=3)
    print("\n3 high-drop segments:")
    print(high_drop.to_string(index=False))
    high_drop.to_csv(out_dir / "high_drop_segments.csv", index=False)
    combined_leakage_pct = high_drop["pct_of_total_leakage"].sum()
    print(f"\nCombined revenue-leakage share from these 3 segments: {combined_leakage_pct:.1f}%")

    dropoff = drop_off_points_for_segments(df, high_drop["segment"].tolist())
    dropoff.to_csv(out_dir / "high_drop_segment_dropoff_points.csv", index=False)

    recovery = monthly_recovery_opportunity(df)
    print(f"\nEstimated monthly recovery opportunity: ₹{recovery['monthly_recovery_opportunity']:,.0f}")
    pd.DataFrame([recovery]).to_csv(out_dir / "monthly_recovery_opportunity.csv", index=False)

    print("\n" + "=" * 70)
    print("A/B TEST FRAMEWORK -- 3 RETENTION STRATEGIES")
    print("=" * 70)
    overall_conversion = seg["overall_conversion_pct"].iloc[0] / 100
    ab_results = run_full_ab_test_suite(baseline_rate=overall_conversion, mde=0.02)
    ab_df = pd.DataFrame([r.__dict__ for r in ab_results])
    ab_df.to_csv(out_dir / "ab_test_results.csv", index=False)

    print(f"\nAll reports written to {out_dir}/")


if __name__ == "__main__":
    main()
