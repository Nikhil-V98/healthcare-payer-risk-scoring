import pandas as pd
import numpy as np
np.random.seed(742)

payers = ['Aetna', 'BlueCross', 'Cigna', 'Humana', 'UnitedHealth', 'Kaiser', 'Anthem', 'Centene', 'Oscar Health', 'Amerigroup', 'Health Net', 'CareSource']
months = pd.date_range('2025-07-01', periods=3, freq='MS')

rows=[]
for m in months:
    for p in payers:
        billing  = np.random.randint(50_000, 300_000)
        payments = np.random.randint(int(billing*0.4), int(billing*1.1))
        balance  = max(billing - payments, 0) + np.random.randint(0,20_000)
        denials  = np.random.randint(0, int(billing*0.15))
        rows.append([p,balance,payments,billing,denials,m])
df = pd.DataFrame(rows, columns=['Payor_Name','Balance_Amount','Payments','Billing','Denials','Month'])
df.to_csv('./data/payer_metrics_sample.csv', index=False)

print("payer_metrics_sample.csv generated under ./data/")