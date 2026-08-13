"""
ab_testing.py
--------------
A/B testing framework for evaluating cart-recovery retention strategies --
matches the resume bullet "Designed an A/B testing framework for 3 retention
strategies, estimating measurable improvements using statistical [testing]".

Covers the full statistical workflow:
  1. Sample size / power calculation (how many sessions per variant you need
     before running the test, so results aren't underpowered)
  2. Two-proportion z-test (control vs. treatment conversion rate)
  3. Confidence interval on the lift
  4. Simulated A/B test runs for 3 candidate retention strategies, so the
     framework can be demonstrated end-to-end without waiting for a real
     live experiment
"""

from __future__ import annotations
from dataclasses import dataclass

import numpy as np
from scipy import stats

RNG = np.random.default_rng(11)


# --------------------------------------------------------------------------- #
# 1. Sample size / power calculation
# --------------------------------------------------------------------------- #
def required_sample_size(
    baseline_rate: float,
    minimum_detectable_effect: float,
    alpha: float = 0.05,
    power: float = 0.8,
) -> int:
    """
    Sample size needed PER VARIANT to detect a given absolute lift in
    conversion rate, using the standard two-proportion z-test power formula.

    baseline_rate: current conversion rate (e.g. 0.186 for 18.6%)
    minimum_detectable_effect: smallest absolute lift worth detecting
                                (e.g. 0.02 for a +2 percentage point lift)
    """
    p1 = baseline_rate
    p2 = baseline_rate + minimum_detectable_effect
    p_bar = (p1 + p2) / 2

    z_alpha = stats.norm.ppf(1 - alpha / 2)  # two-sided
    z_beta = stats.norm.ppf(power)

    numerator = (z_alpha * np.sqrt(2 * p_bar * (1 - p_bar)) + z_beta * np.sqrt(
        p1 * (1 - p1) + p2 * (1 - p2)
    )) ** 2
    denominator = (p2 - p1) ** 2

    n = numerator / denominator
    return int(np.ceil(n))


# --------------------------------------------------------------------------- #
# 2 & 3. Two-proportion z-test + confidence interval on the lift
# --------------------------------------------------------------------------- #
@dataclass
class ABTestResult:
    strategy_name: str
    control_n: int
    control_conversions: int
    treatment_n: int
    treatment_conversions: int
    control_rate: float
    treatment_rate: float
    absolute_lift: float
    relative_lift_pct: float
    z_statistic: float
    p_value: float
    is_significant: bool
    ci_95_lower: float
    ci_95_upper: float

    def summary(self) -> str:
        sig = "SIGNIFICANT" if self.is_significant else "not significant"
        return (
            f"{self.strategy_name}: control={self.control_rate:.2%} "
            f"treatment={self.treatment_rate:.2%} "
            f"(+{self.absolute_lift:.2%} abs / {self.relative_lift_pct:+.1f}% rel), "
            f"p={self.p_value:.4f} [{sig}], "
            f"95% CI on lift: [{self.ci_95_lower:.2%}, {self.ci_95_upper:.2%}]"
        )


def two_proportion_ztest(
    strategy_name: str,
    control_n: int,
    control_conversions: int,
    treatment_n: int,
    treatment_conversions: int,
    alpha: float = 0.05,
) -> ABTestResult:
    p1 = control_conversions / control_n
    p2 = treatment_conversions / treatment_n
    p_pool = (control_conversions + treatment_conversions) / (control_n + treatment_n)

    se_pooled = np.sqrt(p_pool * (1 - p_pool) * (1 / control_n + 1 / treatment_n))
    z_stat = (p2 - p1) / se_pooled if se_pooled > 0 else 0.0
    p_value = 2 * (1 - stats.norm.cdf(abs(z_stat)))  # two-sided

    # CI on the lift itself uses the UNPOOLED standard error (standard practice
    # for a confidence interval, vs. the pooled SE used for the hypothesis test)
    se_unpooled = np.sqrt(p1 * (1 - p1) / control_n + p2 * (1 - p2) / treatment_n)
    z_crit = stats.norm.ppf(1 - alpha / 2)
    lift = p2 - p1
    ci_lower = lift - z_crit * se_unpooled
    ci_upper = lift + z_crit * se_unpooled

    return ABTestResult(
        strategy_name=strategy_name,
        control_n=control_n,
        control_conversions=control_conversions,
        treatment_n=treatment_n,
        treatment_conversions=treatment_conversions,
        control_rate=p1,
        treatment_rate=p2,
        absolute_lift=lift,
        relative_lift_pct=(lift / p1 * 100) if p1 > 0 else float("nan"),
        z_statistic=z_stat,
        p_value=p_value,
        is_significant=p_value < alpha,
        ci_95_lower=ci_lower,
        ci_95_upper=ci_upper,
    )


# --------------------------------------------------------------------------- #
# 4. Simulated experiments for the 3 candidate retention strategies
# --------------------------------------------------------------------------- #
# These represent 3 realistic cart-recovery interventions you'd actually
# A/B test against the high-drop segments identified in funnel_analysis.py:
RETENTION_STRATEGIES = {
    "exit_intent_discount": {
        "description": "10% discount popup triggered on exit-intent during checkout",
        "true_lift": 0.025,   # ground-truth lift used only for the simulation
    },
    "cart_recovery_email": {
        "description": "Automated email 1 hour after abandonment with cart contents",
        "true_lift": 0.015,
    },
    "simplified_guest_checkout": {
        "description": "Remove mandatory account creation; allow 1-click guest checkout",
        "true_lift": 0.035,
    },
}


def simulate_ab_test(
    strategy_name: str,
    baseline_rate: float,
    true_lift: float,
    n_per_variant: int,
) -> ABTestResult:
    """Simulates a real experiment run: draws control/treatment conversion
    counts from binomial distributions around the baseline and true lift,
    then runs the same z-test a real experiment's results would go through.
    This lets the framework be demonstrated without waiting for live traffic."""
    control_conversions = RNG.binomial(n_per_variant, baseline_rate)
    treatment_conversions = RNG.binomial(n_per_variant, baseline_rate + true_lift)

    return two_proportion_ztest(
        strategy_name=strategy_name,
        control_n=n_per_variant,
        control_conversions=control_conversions,
        treatment_n=n_per_variant,
        treatment_conversions=treatment_conversions,
    )


def run_full_ab_test_suite(baseline_rate: float = 0.186, mde: float = 0.02) -> list[ABTestResult]:
    """Runs the sample-size calc + simulated experiment for all 3 strategies."""
    n_needed = required_sample_size(baseline_rate, mde)
    print(f"Baseline conversion rate: {baseline_rate:.1%}")
    print(f"Minimum detectable effect: +{mde:.1%} absolute")
    print(f"Required sample size per variant: {n_needed:,} (at 80% power, alpha=0.05)\n")

    results = []
    for name, cfg in RETENTION_STRATEGIES.items():
        result = simulate_ab_test(
            strategy_name=name,
            baseline_rate=baseline_rate,
            true_lift=cfg["true_lift"],
            n_per_variant=n_needed,
        )
        results.append(result)
        print(f"[{cfg['description']}]")
        print("  " + result.summary())
        print()

    return results


if __name__ == "__main__":
    run_full_ab_test_suite()
