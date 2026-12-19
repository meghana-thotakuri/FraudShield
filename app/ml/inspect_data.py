import pandas as pd
from app.config import DATA_DIR

RAW_FILE = DATA_DIR / "raw" / "insurance_claims.csv"

df = pd.read_csv(RAW_FILE)

print("Rows, Columns:", df.shape)
print("\nColumn names and types:")
print(df.dtypes)

print("\nMissing values (real empty cells):")
missing = df.isna().sum()
print(missing[missing > 0] if missing.sum() > 0 else "None")

print("\nColumns containing '?' (unknown values):")
question_marks = (df == "?").sum()
print(question_marks[question_marks > 0] if question_marks.sum() > 0 else "None")

print("\nDuplicate rows:", df.duplicated().sum())

if "fraud_reported" in df.columns:
    print("\nFraud label counts (Y = fraud, N = genuine):")
    print(df["fraud_reported"].value_counts())
else:
    print("\nCould not find 'fraud_reported' column. Send me the column names above.")