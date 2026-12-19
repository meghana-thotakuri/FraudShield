import pandas as pd
from app.config import DATA_DIR
from app.ml.predict import predict_claim

df = pd.read_csv(DATA_DIR / "raw" / "insurance_claims.csv")
sample = df.sample(5, random_state=1)

for _, row in sample.iterrows():
    result = predict_claim(row.to_dict())
    print("Actual:", row["fraud_reported"], "| Model says:", result)