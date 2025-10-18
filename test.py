from utils.risk_score import score_payers

records = [
    {"Payor_Name":"Aetna","Balance_Amount":88240,"Payments":84578,"Billing":171958,"Denials":5390,"Month":"2025-07-01"},
    {"Payor_Name":"BlueCross","Balance_Amount":11284,"Payments":178219,"Billing":169879,"Denials":22118,"Month":"2025-07-01"},
    {"Payor_Name":"Cigna","Balance_Amount":39328,"Payments":162432,"Billing":187337,"Denials":28020,"Month":"2025-07-01"}
]

scored = score_payers(records)
print(scored)