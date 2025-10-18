import pandas as pd
import numpy as np
from typing import List, Dict, Any

def percentile_rank_within_group(values: pd.Series, group: pd.Series) -> pd.Series:
    """Return percentile ranks scaled to [0,1] within each group.
    If a group has <=1 non-null entries or zero variance, default to 0.5.
    """
    def _rank(s: pd.Series) -> pd.Series:
        n = s.notna().sum()
        if n <= 1:
            return pd.Series(np.full(len(s), 0.5), index=s.index, dtype=float)
        r = s.rank(method="min", pct=True)
        rmin, rmax = r.min(), r.max()
        if pd.isna(rmin) or pd.isna(rmax) or rmax == rmin:
            return pd.Series(np.full(len(s), 0.5), index=s.index, dtype=float)
        return (r - rmin) / (rmax - rmin)
    return values.groupby(group).transform(_rank)

def compute_scores(df: pd.DataFrame) -> pd.DataFrame:
    """Compute ratios, percentiles, component scores, total score, and category.
    Expects columns: Payor_Name, Balance_Amount, Payments, Billing, Denials, Month
    Month can be str or datetime-like.
    """
    out = df.copy()
    out["Month"] = pd.to_datetime(out["Month"]).dt.date

    # Clean billing
    out["Billing_clean"] = out["Billing"].where(out["Billing"] > 0, np.nan)

    # Ratios with caps
    out["payment_ratio"] = (out["Payments"] / out["Billing_clean"]).clip(lower=0, upper=2)
    out["denial_rate"]   = (out["Denials"]  / out["Billing_clean"]).clip(lower=0, upper=1)

    # Percentiles per month
    out["balance_pct"]  = percentile_rank_within_group(out["Balance_Amount"], out["Month"])
    out["payratio_pct"] = percentile_rank_within_group(out["payment_ratio"], out["Month"])
    out["billing_pct"]  = percentile_rank_within_group(out["Billing"], out["Month"])
    out["denial_pct"]   = percentile_rank_within_group(out["denial_rate"], out["Month"])

    # Component scores 0..100
    out["balance_score"]  = (out["balance_pct"] * 100).round(2)
    out["payments_score"] = ((1 - out["payratio_pct"]) * 100).round(2)
    out["billing_score"]  = (out["billing_pct"] * 100).round(2)
    out["denials_score"]  = (out["denial_pct"] * 100).round(2)

    # Overall score
    out["risk_score"] = (
        0.25*out["balance_score"] +
        0.25*out["payments_score"] +
        0.25*out["billing_score"] +
        0.25*out["denials_score"]
    ).round(2)

    # Category
    def _cat(x: float) -> str:
        if x > 80:
            return "At Risk"
        elif x > 60:
            return "Possible Risk"
        return "Expected Payments"

    out["risk_category"] = out["risk_score"].apply(_cat)

    # Optional QA flags
    out["dq_billing_le_zero"]   = out["Billing"].le(0) | out["Billing"].isna()
    out["dq_pay_gt_150pct_bill"] = out["Payments"] > (1.5 * out["Billing"].fillna(0))
    out["dq_denial_gt_bill"]     = out["Denials"]  > out["Billing"].fillna(0)
    out["dq_negative_balance"]   = out["Balance_Amount"] < 0

    # Final ordering of columns
    cols = [
        "Month","Payor_Name","Billing","Payments","Denials","Balance_Amount",
        "payment_ratio","denial_rate",
        "balance_score","payments_score","billing_score","denials_score",
        "risk_score","risk_category",
        "dq_billing_le_zero","dq_pay_gt_150pct_bill","dq_denial_gt_bill","dq_negative_balance"
    ]
    # Keep any that exist
    cols = [c for c in cols if c in out.columns]
    out = out[cols].sort_values(["Month","risk_score"], ascending=[True, False]).reset_index(drop=True)
    return out

def score_payers(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Public API: take a list of dicts (records), return enriched list with scores."""
    if not isinstance(records, list):
        raise ValueError("records must be a list of dicts")
    if len(records) == 0:
        return []
    df = pd.DataFrame.from_records(records)
    required = {"Payor_Name","Balance_Amount","Payments","Billing","Denials","Month"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing required fields: {sorted(missing)}")
    scored = compute_scores(df)
    return scored.to_dict(orient="records")