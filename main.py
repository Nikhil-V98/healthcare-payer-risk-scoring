from fastapi import FastAPI
from pydantic import BaseModel, Field
from typing import List
from utils.risk_score import score_payers

app = FastAPI(title="Payer Risk Scoring API", version="1.0.0")

class PayerRecord(BaseModel):
    Payor_Name: str
    Balance_Amount: float
    Payments: float
    Billing: float
    Denials: float
    Month: str

class ScoreRequest(BaseModel):
    records: List[PayerRecord] = Field(default_factory=list)

@app.get("/health")
def health():
    return {"status": "Okay"}

@app.post("/score")
def score_endpoint(req: ScoreRequest):
    # Convert to list of dicts
    records = [r.dict() for r in req.records]
    results = score_payers(records)
    return results

# Run helper:
# uvicorn main:app --reload --port 8000