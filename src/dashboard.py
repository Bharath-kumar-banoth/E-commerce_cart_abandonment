"""
dashboard.py
-------------
Plotly Dash dashboard for cart abandonment analysis -- matches the resume
bullet "Built Plotly Dash dashboard, uncovering ₹12L monthly recovery
opportunity from checkout-stage drop-offs".

Panels:
  1. Overall funnel (Plotly funnel chart)
  2. Conversion rate by segment (bar chart, high-drop segments highlighted)
  3. Revenue leakage by segment
  4. Drop-off point breakdown for the 3 high-drop segments
  5. KPI cards: total sessions, overall conversion, monthly recovery opportunity

Run with:
    python src/dashboard.py
Then open http://127.0.0.1:8050 in your browser.
"""

from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from dash import Dash, dcc, html
from dash.dependencies import Input, Output

from funnel_analysis import (
    FUNNEL_STAGES,
    load_sessions,
    overall_funnel,
    segment_funnel,
    identify_high_drop_segments,
    drop_off_points_for_segments,
    monthly_recovery_opportunity,
)

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "cart_sessions.csv"

INR_CRORE = 10_000_000
INR_LAKH = 100_000


def format_inr_lakh(value: float) -> str:
    return f"₹{value / INR_LAKH:.1f}L"


def build_app() -> Dash:
    df = load_sessions(str(DATA_PATH))

    funnel_df = overall_funnel(df)
    seg_df = segment_funnel(df)
    high_drop_df = identify_high_drop_segments(df, n=3)
    dropoff_df = drop_off_points_for_segments(df, high_drop_df["segment"].tolist())
    recovery = monthly_recovery_opportunity(df)

    app = Dash(__name__)
    app.title = "Cart Abandonment Analytics"

    # ---- Figure 1: overall funnel ----
    fig_funnel = go.Figure(
        go.Funnel(
            y=funnel_df["stage"],
            x=funnel_df["sessions_reached"],
            textinfo="value+percent initial",
        )
    )
    fig_funnel.update_layout(title="Overall Session Funnel", margin=dict(l=80, r=40, t=60, b=40))

    # ---- Figure 2: conversion by segment ----
    seg_sorted = seg_df.sort_values("conversion_pct")
    fig_segment_conv = px.bar(
        seg_sorted,
        x="segment",
        y="conversion_pct",
        color="is_high_drop_segment",
        color_discrete_map={True: "#d62728", False: "#2ca02c"},
        labels={"conversion_pct": "Conversion %", "is_high_drop_segment": "High-drop segment"},
        title="Conversion Rate by Segment (red = below-average, high-drop)",
    )
    fig_segment_conv.add_hline(
        y=seg_df["overall_conversion_pct"].iloc[0],
        line_dash="dash",
        annotation_text="overall avg",
    )

    # ---- Figure 3: revenue leakage by segment ----
    fig_leakage = px.bar(
        seg_df.sort_values("leaked_revenue", ascending=False),
        x="segment",
        y="leaked_revenue",
        labels={"leaked_revenue": "Leaked revenue (₹)"},
        title="Revenue Leakage by Segment",
    )

    # ---- Figure 4: drop-off points within the 3 high-drop segments ----
    fig_dropoff = px.bar(
        dropoff_df,
        x="segment",
        y="pct_of_segment",
        color="furthest_stage",
        category_orders={"furthest_stage": FUNNEL_STAGES},
        barmode="stack",
        labels={"pct_of_segment": "% of segment's non-purchasers"},
        title="Where the 3 High-Drop Segments Abandon",
    )

    # ---- KPI cards ----
    def kpi_card(label: str, value: str) -> html.Div:
        return html.Div(
            [html.Div(label, className="kpi-label"), html.Div(value, className="kpi-value")],
            className="kpi-card",
        )

    kpi_row = html.Div(
        [
            kpi_card("Total sessions analyzed", f"{len(df):,}"),
            kpi_card("Overall conversion rate", f"{seg_df['overall_conversion_pct'].iloc[0]:.1f}%"),
            kpi_card(
                "Revenue leakage from top-3 high-drop segments",
                f"{high_drop_df['pct_of_total_leakage'].sum():.1f}%",
            ),
            kpi_card(
                "Est. monthly recovery opportunity",
                format_inr_lakh(recovery["monthly_recovery_opportunity"]),
            ),
        ],
        className="kpi-row",
    )

    app.layout = html.Div(
        [
            html.H1("E-Commerce Cart Abandonment Analytics"),
            kpi_row,
            dcc.Graph(figure=fig_funnel),
            dcc.Graph(figure=fig_segment_conv),
            dcc.Graph(figure=fig_leakage),
            dcc.Graph(figure=fig_dropoff),
            html.Div(
                [
                    html.H3("3 High-Drop Segments"),
                    dcc.Graph(
                        figure=px.bar(
                            high_drop_df,
                            x="segment",
                            y="conversion_pct",
                            text="conversion_pct",
                            title="Lowest-Converting Segments",
                        )
                    ),
                ]
            ),
        ],
        style={"fontFamily": "Arial, sans-serif", "margin": "0 40px"},
    )

    # Minimal inline CSS for the KPI cards, since this is a single-file demo
    app.index_string = app.index_string.replace(
        "</head>",
        """
        <style>
            .kpi-row { display: flex; gap: 20px; margin: 20px 0 40px 0; }
            .kpi-card { background: #f5f5f7; border-radius: 12px; padding: 16px 24px; flex: 1; }
            .kpi-label { font-size: 13px; color: #555; margin-bottom: 6px; }
            .kpi-value { font-size: 26px; font-weight: 700; color: #111; }
        </style>
        </head>
        """,
    )

    return app


if __name__ == "__main__":
    app = build_app()
    app.run(debug=True, port=8050)
