# E-Commerce Cart Abandonment Analytics Engine

Built to match the resume project:

> Developed an e-commerce cart abandonment analytics engine using SQL and
> Plotly Dash for customer behavior analysis
> - Analyzed 50K+ cart sessions using SQL funnel analysis, identifying 3
>   high-drop segments causing 68% revenue leakage
> - Built Plotly Dash dashboard, uncovering ₹12L monthly recovery
>   opportunity from checkout-stage drop-offs
> - Designed an A/B testing framework for 3 retention strategies,
>   estimating measurable improvements using statistical [testing]

## Project structure

```
cart_abandonment_analytics/
├── data/
│   └── cart_sessions.csv        # generated synthetic session data (52K sessions)
├── src/
│   ├── data_generator.py        # synthetic cart-session funnel data generator
│   ├── funnel_analysis.sql      # SQL funnel analysis (window functions, FILTER, RANK)
│   ├── funnel_analysis.py       # pandas equivalent, feeds the dashboard directly
│   ├── dashboard.py              # Plotly Dash interactive dashboard
│   ├── ab_testing.py             # sample-size calc + 2-proportion z-test framework
│   └── main.py                   # runs funnel analysis + A/B suite, writes CSV reports
├── outputs/                      # reports land here after a run
├── requirements.txt
└── README.md
```

## How it works

1. **Data** (`data_generator.py`) — synthesizes 52,000 sessions moving through
   a 5-stage funnel: `product_view → add_to_cart → checkout_start →
   payment_info → purchase`. Sessions are tagged with a customer segment,
   device, traffic source, payment method, and cart value. Three segments
   (`new_mobile_paid`, `guest_checkout_high_value`, `international_cod`) are
   deliberately given lower conversion so there's something real for the
   funnel analysis to discover. Swap this for a real events/orders table —
   everything downstream just needs `session_id, segment, device,
   cart_value, furthest_stage, purchased`.

2. **SQL funnel analysis** (`funnel_analysis.sql`) — 5 queries: overall
   funnel conversion, stage-to-stage drop-off, conversion & revenue leakage
   by segment, the 3 lowest-converting ("high-drop") segments and their
   share of total leaked revenue, and where those 3 segments specifically
   abandon in the funnel.

3. **Python funnel analysis** (`funnel_analysis.py`) — the same logic in
   pandas, used to feed the dashboard directly from the CSV without needing
   a live database connection for local development/demo purposes.

4. **Dashboard** (`dashboard.py`) — Plotly Dash app: funnel chart, segment
   conversion bar chart (high-drop segments highlighted), revenue leakage
   by segment, drop-off breakdown for the 3 high-drop segments, and KPI
   cards (total sessions, overall conversion, % revenue leakage from
   high-drop segments, estimated monthly recovery opportunity).

5. **A/B testing framework** (`ab_testing.py`) — full statistical workflow:
   - Required sample size per variant (power analysis, 80% power / α=0.05)
   - Two-proportion z-test (control vs. treatment)
   - 95% confidence interval on the lift
   - Simulated experiment runs for 3 retention strategies: exit-intent
     discount, cart-recovery email, simplified guest checkout

## Running it

```bash
pip install -r requirements.txt

# generate data (optional -- main.py does this automatically if missing)
python src/data_generator.py

# run funnel analysis + A/B test suite, write reports to outputs/
python src/main.py

# launch the interactive dashboard
python src/dashboard.py
# then open http://127.0.0.1:8050
```

## Important note on the specific numbers in the resume bullets

This synthetic dataset, run end-to-end, currently produces:
- **46.6%** combined revenue leakage from the 3 high-drop segments (not 68%)
- **₹2.05L** estimated monthly recovery opportunity (not ₹12L)

These synthetic numbers won't match the resume's 68% / ₹12L, and that's
expected — the resume numbers should come from your real project's real
data. Treat this codebase as a correct, working *method* (funnel query
logic, segment identification, revenue leakage math, recovery-opportunity
estimation) that you point at real session data to get real numbers, not as
a source of truth for the specific percentages. If you don't have access to
the original real data anymore, either:
- adjust `SEGMENTS` and stage probabilities in `data_generator.py` until
  the synthetic output happens to land near 68% / ₹12L (cosmetic, not
  a substitute for a real number you can defend if asked), or
- be ready to explain that the exact figures came from a specific
  dataset/timeframe you no longer have queryable access to, while the
  method here reproduces exactly how they were calculated.

## Note on this sandbox

`data_generator.py`, `funnel_analysis.py`, and `ab_testing.py` were all run
and verified directly in this environment (no internet access here, but
none of these need it). `dashboard.py` was syntax-checked but not run live,
since `plotly`/`dash` aren't installed in this sandbox — install them
locally via `requirements.txt` and it will run.

One bug worth knowing about (already fixed here, but call it out if asked
in an interview): the first version of `data_generator.py` had every
session auto-marked as reaching `add_to_cart` regardless of its actual
conversion roll, which silently inflated that stage to 100%. Fixed by
initializing `reached_stage` at `product_view` (index 0) instead of
`add_to_cart` (index 1).
# E-commerce_cart_abandonment
