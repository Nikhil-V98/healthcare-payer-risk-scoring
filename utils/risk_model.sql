WITH base AS (
  SELECT
    Payor_Name,
    Balance_Amount,
    Payments,
    Billing,
    Denials,
    CAST(Month AS DATE) AS Month,
    CASE WHEN Billing > 0 THEN Billing ELSE NULL END AS Billing_clean
  FROM payer_metrics
),
ratios AS (
  SELECT
    *,
    LEAST(GREATEST(Payments / NULLIF(Billing_clean, 0), 0), 2.0) AS payment_ratio,
    LEAST(GREATEST(Denials  / NULLIF(Billing_clean, 0), 0), 1.0) AS denial_rate
  FROM base
),
pcts AS (
  SELECT
    r.*,
    CASE WHEN COUNT(*) OVER (PARTITION BY Month) > 1
         THEN PERCENT_RANK() OVER (PARTITION BY Month ORDER BY Balance_Amount)
         ELSE NULL END AS balance_pct,
    CASE WHEN COUNT(*) OVER (PARTITION BY Month) > 1
         THEN PERCENT_RANK() OVER (PARTITION BY Month ORDER BY payment_ratio)
         ELSE NULL END AS payratio_pct,
    CASE WHEN COUNT(*) OVER (PARTITION BY Month) > 1
         THEN PERCENT_RANK() OVER (PARTITION BY Month ORDER BY Billing)
         ELSE NULL END AS billing_pct,
    CASE WHEN COUNT(*) OVER (PARTITION BY Month) > 1
         THEN PERCENT_RANK() OVER (PARTITION BY Month ORDER BY denial_rate)
         ELSE NULL END AS denial_pct
  FROM ratios r
),
scores AS (
  SELECT
    *,
    ROUND(100 * COALESCE(balance_pct, 0.5), 2)          AS balance_score,
    ROUND(100 * (1 - COALESCE(payratio_pct, 0.5)), 2)   AS payments_score,
    ROUND(100 * COALESCE(billing_pct, 0.5), 2)          AS billing_score,
    ROUND(100 * COALESCE(denial_pct, 0.5), 2)           AS denials_score
  FROM pcts
)
SELECT
  Month,
  Payor_Name,
  Billing,
  Payments,
  Denials,
  Balance_Amount,
  payment_ratio,
  denial_rate,
  balance_score,
  payments_score,
  billing_score,
  denials_score,
  ROUND(
    0.25*balance_score + 0.25*payments_score + 0.25*billing_score + 0.25*denials_score, 2
  ) AS risk_score,
  CASE
    WHEN (0.25*balance_score + 0.25*payments_score + 0.25*billing_score + 0.25*denials_score) > 80 THEN 'At Risk'
    WHEN (0.25*balance_score + 0.25*payments_score + 0.25*billing_score + 0.25*denials_score) > 60 THEN 'Possible Risk'
    ELSE 'Expected Payments'
  END AS risk_category
FROM scores
ORDER BY Month, risk_score DESC;