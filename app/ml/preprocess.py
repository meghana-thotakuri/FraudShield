import json
import pandas as pd
from sklearn.model_selection import train_test_split
from app.config import DATA_DIR

RAW_FILE = DATA_DIR / "raw" / "insurance_claims.csv"
PROCESSED_DIR = DATA_DIR / "processed"
TARGET = "fraud_reported"

# Columns that identify a claim but don't help predict fraud
DROP_COLUMNS = ["policy_number", "incident_location", "insured_zip"]


def clean_data(df):
    print("Starting rows:", len(df))

    # 1. Remove columns that are completely empty
    df = df.dropna(axis=1, how="all")

    # 2. In this dataset '?' means "not recorded". Treat it as missing.
    df = df.replace("?", pd.NA)

    # 3. Remove duplicate rows
    before = len(df)
    df = df.drop_duplicates()
    print("Duplicates removed:", before - len(df))

    # 4. Handle missing values (no random values!)
    for col in df.columns:
        if col == TARGET:
            continue
        n_missing = df[col].isna().sum()
        if n_missing == 0:
            continue
        if pd.api.types.is_numeric_dtype(df[col]):
            df[col] = df[col].fillna(df[col].median())
        else:
            df[col] = df[col].fillna("Unknown")   # clear label for 'not recorded'
        print(f"Filled {n_missing} missing values in '{col}'")

    # 5. Turn two date columns into one useful number:
    #    how many days the policy was active before the accident
    if "policy_bind_date" in df.columns and "incident_date" in df.columns:
        bind = pd.to_datetime(df["policy_bind_date"], errors="coerce")
        incident = pd.to_datetime(df["incident_date"], errors="coerce")
        df["policy_age_days"] = (incident - bind).dt.days
        df["policy_age_days"] = df["policy_age_days"].fillna(df["policy_age_days"].median())
        df = df.drop(columns=["policy_bind_date", "incident_date"])

    # 6. Drop ID-style columns
    df = df.drop(columns=DROP_COLUMNS, errors="ignore")

    # 7. Convert the target: Y -> 1 (fraud), N -> 0 (genuine)
    df[TARGET] = df[TARGET].map({"Y": 1, "N": 0})
    if df[TARGET].isna().any():
        raise ValueError("Target column has values other than Y/N. Please check the dataset.")

    return df


def main():
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(RAW_FILE)
    df = clean_data(df)

    # 8. Convert text columns into numbers (one-hot encoding)
    y = df[TARGET]
    X = pd.get_dummies(df.drop(columns=[TARGET]), dtype=int)
    print("Total input features after encoding:", X.shape[1])

    # 9. Split: 80% training, 20% testing (keeps same fraud ratio in both)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    # 10. Save everything
    train = X_train.copy()
    train[TARGET] = y_train
    test = X_test.copy()
    test[TARGET] = y_test

    train.to_csv(PROCESSED_DIR / "train.csv", index=False)
    test.to_csv(PROCESSED_DIR / "test.csv", index=False)

    with open(PROCESSED_DIR / "feature_columns.json", "w") as f:
        json.dump(list(X.columns), f, indent=2)

    print("\nSaved files in data/processed:")
    print(" train.csv:", train.shape)
    print(" test.csv :", test.shape)
    print(" feature_columns.json")
    print("Fraud ratio in train:", round(y_train.mean(), 3))
    print("Fraud ratio in test :", round(y_test.mean(), 3))


if __name__ == "__main__":
    main()