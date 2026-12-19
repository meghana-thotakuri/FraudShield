import json
import joblib
import pandas as pd
from xgboost import XGBClassifier
from sklearn.metrics import (accuracy_score, precision_score,
                             recall_score, f1_score, confusion_matrix)
from app.config import BASE_DIR, DATA_DIR

PROCESSED_DIR = DATA_DIR / "processed"
MODEL_DIR = BASE_DIR / "app" / "ml" / "saved_model"
TARGET = "fraud_reported"


def main():
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    train = pd.read_csv(PROCESSED_DIR / "train.csv")
    test = pd.read_csv(PROCESSED_DIR / "test.csv")

    X_train, y_train = train.drop(columns=[TARGET]), train[TARGET]
    X_test, y_test = test.drop(columns=[TARGET]), test[TARGET]

    # Fraud is rarer than genuine claims, so we give fraud cases more weight
    genuine = (y_train == 0).sum()
    fraud = (y_train == 1).sum()
    weight = genuine / fraud
    print(f"Genuine: {genuine}, Fraud: {fraud}, class weight: {weight:.2f}")

    model = XGBClassifier(
        n_estimators=200,
        max_depth=3,
        learning_rate=0.05,
        subsample=0.8,
        colsample_bytree=0.8,
        scale_pos_weight=weight,
        eval_metric="logloss",
        random_state=42,
    )
    model.fit(X_train, y_train)   # learns ONLY from training data

    # Test on unseen data
    proba = model.predict_proba(X_test)[:, 1]
    pred = (proba >= 0.5).astype(int)

    metrics = {
        "accuracy": round(accuracy_score(y_test, pred), 3),
        "precision": round(precision_score(y_test, pred, zero_division=0), 3),
        "recall": round(recall_score(y_test, pred), 3),
        "f1_score": round(f1_score(y_test, pred), 3),
    }
    cm = confusion_matrix(y_test, pred)

    print("\n--- Test results ---")
    for name, value in metrics.items():
        print(f"{name}: {value}")
    print("\nConfusion matrix:")
    print("                 Predicted genuine | Predicted fraud")
    print(f"Actual genuine:  {cm[0][0]:>10}        | {cm[0][1]:>8}")
    print(f"Actual fraud:    {cm[1][0]:>10}        | {cm[1][1]:>8}")

    # Save model and results
    joblib.dump(model, MODEL_DIR / "xgb_fraud_model.joblib")
    with open(MODEL_DIR / "metrics.json", "w") as f:
        json.dump(metrics, f, indent=2)
    print("\nModel saved in app/ml/saved_model/")


if __name__ == "__main__":
    main()