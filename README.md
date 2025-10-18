# Healthcare Payer Risk Scoring System

### Assignment Objective
The goal of this project is to design a simple, interpretable **rule-based scoring system** that helps healthcare providers identify payers (insurance companies) who are likely to delay or default on payments.  
The same framework can later evolve into a **data-driven ML-based risk model** as historical data grows.

---

## Business Context
Healthcare organizations often manage payments from multiple insurers, each with different claim processing behaviors.  
Some pay reliably, others are slower or more prone to denials. The idea here is to analyze basic payer metrics—**balances, payments, billings, and denials**—and generate a **monthly risk score (0–100)** that flags potentially risky payers.


| Column         | Type          | Description              |
| -------------- | ------------- | ------------------------ |
| Payor_Name     | VARCHAR(100)  | Insurance company name   |
| Balance_Amount | DECIMAL(12,2) | Outstanding balance owed |
| Payments       | DECIMAL(12,2) | Payments received        |
| Billing        | DECIMAL(12,2) | Total billed amount      |
| Denials        | DECIMAL(12,2) | Amount of denied claims  |
| Month          | DATE          | Reporting month          |

---

## Part A — Scoring Logic

Each payer’s risk score is built from four equally-weighted components (25% each).
Each payer gets a risk score from 0 to 100 each month. Higher means riskier.
| Factor       | Weight | Impact on Risk             | Why It Matters                           |
| ------------ | ------ | -------------------------- | ---------------------------------------- |
| **Balance**  | 25%    | More balance = more risk   | High unpaid amounts = slower collections |
| **Payments** | 25%    | Less payment = more risk   | If they’re not paying, that’s a red flag |
| **Billing**  | 25%    | Higher billing = more risk | Bigger exposure = more potential loss    |
| **Denials**  | 25%    | More denials = more risk   | Denied claims delay or reduce payments   |

### Derived Ratios
We normalize data by computing:
```
payment_ratio = Payments / Billing
denial_rate   = Denials  / Billing
```
` If Billing is 0 or negative, we treat it as missing — no division errors allowed.`

We also clip outliers so one weird payer doesn’t throw everything off:
- payment_ratio maxes out at 2.0
- denial_rate maxes out at 1.0

### Normalization

We convert each component into a percentile ranking within that month — basically asking: “How does this payer compare to others?”

* Higher balance? Higher score.
* Lower payment ratio? Higher score.
* Higher billing and denial rate? Also higher score.

Then we average the four:
```
risk_score = 0.25 * (balance_score + payments_score + billing_score + denials_score)
```

### Risk Categories

| Score Range | Category              | Meaning                  |
| ----------- | --------------------- | ------------------------ |
| > 80        | **At Risk**           | High likelihood of delay |
| 60–80       | **Possible Risk**     | Needs attention          |
| ≤ 60        | **Expected Payments** | Normal behavior          |

---

## Folder Structure

```
healthcare-payer-risk-scoring/
├── README.md
├── requirements.txt
├── .gitignore
├── data/
│   └── payer_metrics_sample.csv
├── utils/
│   ├── generate_payer_metrics_data.py
│   ├── risk_model.sql
│   ├── risk_score.py
└── main.py
```

---

## Data Generation (Synthetic)

This script generates a 3-month synthetic dataset that simulates different payers payment behaviors.

```python
# utils/generate_payer_metrics_data.py
import pandas as pd
import numpy as np
np.random.seed(42)

payers = ['Aetna', 'BlueCross', 'Cigna', 'Humana', 'UnitedHealth', 'Kaiser',
          'Anthem', 'Centene', 'Oscar Health', 'Amerigroup', 'Health Net', 'CareSource']
months = pd.date_range('2025-07-01', periods=3, freq='MS')

rows = []
for m in months:
    for p in payers:
        billing  = np.random.randint(50_000, 300_000)
        payments = np.random.randint(int(billing*0.4), int(billing*1.1))
        balance  = max(billing - payments, 0) + np.random.randint(0, 20_000)
        denials  = np.random.randint(0, int(billing*0.15))
        rows.append([p, balance, payments, billing, denials, m])

df = pd.DataFrame(rows, columns=['Payor_Name','Balance_Amount','Payments','Billing','Denials','Month'])
df.to_csv('./data/payer_metrics_sample.csv', index=False)
print("payer_metrics_sample.csv saved to ./data/")
```

Run:

```bash
python utils/generate_payer_metrics_data.py
```

---

## Part B — SQL Scoring Logic

We also built a full SQL version of the scoring system. It:

* Cleans inputs
* Calculates ratios
* Converts to percentiles
* Assigns scores + risk labels

All in a **single query** using CTEs for clarity.

```sql
WITH base AS (
  SELECT
    Payor_Name, Balance_Amount, Payments, Billing, Denials, Month,
    CASE WHEN Billing > 0 THEN Billing ELSE NULL END AS Billing_clean
  FROM payer_metrics
),
ratios AS (
  SELECT *,
    LEAST(GREATEST(Payments / NULLIF(Billing_clean,0), 0), 2.0) AS payment_ratio,
    LEAST(GREATEST(Denials  / NULLIF(Billing_clean,0), 0), 1.0) AS denial_rate
  FROM base
),
pcts AS (
  SELECT r.*,
    PERCENT_RANK() OVER (PARTITION BY Month ORDER BY Balance_Amount) AS balance_pct,
    PERCENT_RANK() OVER (PARTITION BY Month ORDER BY payment_ratio)   AS payratio_pct,
    PERCENT_RANK() OVER (PARTITION BY Month ORDER BY Billing)         AS billing_pct,
    PERCENT_RANK() OVER (PARTITION BY Month ORDER BY denial_rate)     AS denial_pct
  FROM ratios r
),
scores AS (
  SELECT *,
    ROUND(100 * COALESCE(balance_pct,0.5),2)        AS balance_score,
    ROUND(100 * (1 - COALESCE(payratio_pct,0.5)),2) AS payments_score,
    ROUND(100 * COALESCE(billing_pct,0.5),2)        AS billing_score,
    ROUND(100 * COALESCE(denial_pct,0.5),2)         AS denials_score
  FROM pcts
)
SELECT
  Month, Payor_Name, Billing, Payments, Denials, Balance_Amount,
  payment_ratio, denial_rate,
  balance_score, payments_score, billing_score, denials_score,
  ROUND(0.25*(balance_score + payments_score + billing_score + denials_score), 2) AS risk_score,
  CASE
    WHEN risk_score > 80 THEN 'At Risk'
    WHEN risk_score > 60 THEN 'Possible Risk'
    ELSE 'Expected Payments'
  END AS risk_category
FROM scores
ORDER BY Month, risk_score DESC;
```

**Notes:**

* Uses `NULLIF` to prevent division by zero.
* Missing or invalid ratios default to a neutral percentile (0.5).
* Runs as a single optimized query; CTEs just make it easier to follow.

---

## Part C — Business Rule Validation

### 1) Does It Make Sense?

* Payers with high balances or denials consistently show higher risk scores.
* High payment ratios reduce risk as expected.
* Month-over-month stability checked using **Population Stability Index (PSI)**.

### 2️) Test Cases

You’d test edge and sanity cases (billing=0, overpayments, high denials, single-payer month, etc.) to confirm logical outputs.

### 3) Outliers

Outliers aren't dropped — they're capped, flagged, and reviewed.
`payment_ratio` is capped at 2.0, `denial_rate` at 1.0.
Outlier flags (IQR or MAD) can be added to detect abnormal ratios per month.

---

## Python Implementation

```python
from utils.risk_score import score_payers

records = [
  {"Payor_Name":"Aetna","Balance_Amount":88240,"Payments":84578,"Billing":171958,"Denials":5390,"Month":"2025-07-01"},
  {"Payor_Name":"BlueCross","Balance_Amount":11284,"Payments":178219,"Billing":169879,"Denials":22118,"Month":"2025-07-01"},
  {"Payor_Name":"Cigna","Balance_Amount":39328,"Payments":162432,"Billing":187337,"Denials":28020,"Month":"2025-07-01"}
]

print(score_payers(records))
```

---

## FastAPI Service

```python
from fastapi import FastAPI
from utils.risk_score import score_payers

app = FastAPI(title="Payer Risk Scoring API", version="1.0.0")

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/score")
def score_endpoint(records: list[dict]):
    return score_payers(records)
```

Run locally:

```bash
uvicorn main:app --reload --port 8000
```

---

## ML Approach — Predictive Extension

The rule-based version is transparent and fast, but as historical data grows, an ML model can capture complex interactions and trends.

### Problem Framing

**Goal:** Predict whether a payer will delay payments in the next 30–60 days.
**Target:**

```python
is_delayed = 1 if Days_To_Payment > 60 else 0
```

Predict `P(is_delayed = 1 | payer_features)` → probability of delay (0–1).

### Feature Engineering

| Type            | Examples                                   | Purpose                |
| --------------- | ------------------------------------------ | ---------------------- |
| Monthly metrics | Balance_Amount, Payments, Billing, Denials | Base inputs            |
| Ratios          | payment_ratio, denial_rate, balance_ratio  | Normalize by exposure  |
| Rolling trends  | 3-month average, % change                  | Consistency of payer   |
| History         | avg_days_to_pay, late_payment_count        | Behavioral patterns    |
| Categorical     | payer_type, region                         | Structural differences |
| Temporal        | Month, Quarter                             | Seasonality            |
| Hybrid          | Rule-based risk_score                      | Acts as prior feature  |

### Model Choices

| Model               | Pros                                     | When to Use      |
| ------------------- | ---------------------------------------- | ---------------- |
| Logistic Regression | Interpretable baseline                   | Small/clean data |
| Random Forest       | Stable and simple                        | Medium data      |
| XGBoost / LightGBM  | Handles non-linearity and missing values | Most cases       |
| CatBoost            | Native categorical support               | Complex inputs   |

Monitor: AUC ≥ 0.8, Precision@Top10%, KS ≥ 0.3.

### Training Pipeline

1. Ingest 6–12 months of payer data
2. Engineer features and labels
3. Split by time (train / validation)
4. Train and tune model (XGBoost recommended)
5. Evaluate (AUC, precision@k)
6. Explain via SHAP for transparency
7. Combine with rule-based score:

```python
final_score = 0.6 * ML_Score + 0.4 * Rule_Based_Score
```

8. Deploy via API and monitor monthly drift.

### Business Value

* Detects risky payers earlier
* Adapts to behavior changes over time
* Improves collections and cash flow predictability
* Maintains explainability and auditing via hybrid approach