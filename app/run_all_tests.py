"""Runs every test and writes TEST_REPORT.md from the REAL results.
Run:  python -m app.run_all_tests"""
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime

from app.config import BASE_DIR

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
LOG_DIR = BASE_DIR / "test_logs"
LOG_DIR.mkdir(exist_ok=True)

# (name, module, text that must appear in the output, must print a "Result: N passed, M failed" line)
TESTS = [
    ("Project health check", "app.final_check", [], True),
    ("Model predictions (XGBoost)", "app.ml.test_predict", ["Model says:"], False),
    ("Risk levels on unseen data", "app.ml.check_thresholds", ["Overall real fraud rate"], False),
    ("OCR documents", "app.ocr.test_ocr", ["Result: Verified", "Result: Needs review",
                                           "Correctly rejected", "'success': False"], False),
    ("YOLO images", "app.vision.test_vision", ["Correctly rejected", "Vehicle detected: False"], False),
    ("SHAP and risk assessment", "app.ml.test_assess", ["Low example", "High example",
                                                        "Correctly rejected: Claim details are empty."], False),
    ("Database", "app.db.test_db", ["Done.", "Correctly rejected"], False),
    ("API endpoints", "app.api.test_api", [], True),
    ("Extra cases (batch, PDF, JPG, big files, unsafe text)", "app.test_extra", [], True),
    ("Full workflow end to end", "app.e2e_full", [], True),
]

MANUAL = [
    ("Submit page", "Open http://127.0.0.1:8000/app/", "Form with 7 sections, no red banner, no red errors in the F12 Console"),
    ("Submit page", "Look at the dropdowns", "They contain values such as Police, Major Damage"),
    ("Submit page", "Click 'Load sample (genuine)' 3 times", "A different name, policy number and amounts each time"),
    ("Submit page", "Click 'Load sample (suspicious)'", "Form fills, and the repair bill is lower than the vehicle claim"),
    ("Submit page", "Change injury, property or vehicle claim", "Total claim updates by itself"),
    ("Submit page", "Clear one required field and click Submit", "The browser asks you to fill it"),
    ("Submit page", "Type age 500, then Submit", "The browser blocks it (age must be 16 to 100)"),
    ("Submit page", "Try a future accident date", "The date picker does not allow it"),
    ("Submit page", "Click '+ Add another document', then the X on that row", "A new row appears, then it is removed"),
    ("Submit page", "Choose a .txt file in a document row", "Red message: file type not allowed"),
    ("Submit page", "Choose a photo", "A preview appears next to the row"),
    ("Submit page", "Click '+ Add another photo'", "A second photo row appears"),
    ("Submit page", "Submit with no photo", "Red message asking for at least one photo"),
    ("Submit page", "Pick 'I don't have documents'", "Upload area hides, garage and notes appear, repair amount becomes required"),
    ("Submit page", "Click 'Download matching sample bill' on an empty form", "Red message: fill the form first"),
    ("Submit page", "Load a sample, then 'Download matching sample bill'", "A PNG bill is downloaded"),
    ("Submit page", "Click 'Clear form'", "Everything resets to one document row and one photo row"),
    ("Submit flow", "Genuine sample + matching bill + damaged photo, then Submit", "Progress list with green ticks, then the result page opens"),
    ("Submit flow", "Suspicious sample + matching bill + photo", "A warning that the vehicle claim is higher than the repair bill"),
    ("Submit flow", "Manual mode (no documents) + photo", "Flag: 'No supporting documents were provided'"),
    ("Submit flow", "Upload data/samples/blank.png as the document + photo", "A warning for that document, but the claim is still processed"),
    ("Submit flow", "Stop the server (Ctrl + C), then click Submit", "Red message: Cannot reach the backend. Nothing crashes"),
    ("Result page", "Look at a processed claim", "Probability, risk badge, plain-English card, SHAP reasons, flags, OCR table and annotated photo"),
    ("Result page", "Open /app/result.html with no id", "Message: No claim selected yet"),
    ("Result page", "Open /app/result.html?id=999999", "Red message: claim not found"),
    ("Result page", "Press F5 on a result page", "The same result is shown again (it is read from the database)"),
    ("Dashboard", "Open the Investigator Dashboard", "Claims listed, counts at the top match the table"),
    ("Dashboard", "Look at the order", "High risk first, then Medium, then Low"),
    ("Dashboard", "Use the risk filter", "Only the chosen level is shown"),
    ("Dashboard", "Type a customer name in the search box", "Only matching claims remain"),
    ("Dashboard", "Click View on a claim", "Result page opens with the 'Investigator actions' card"),
    ("Dashboard", "Click 'Mark: Under review', then Refresh on the dashboard", "The status changes in the table"),
    ("Dashboard", "Click 'Re-run assessment' on an old claim", "The plain-English summary appears"),
]

KNOWN_FIXED = [
    ("YOLO rejected close-up damage photos as 'no vehicle'", "Larger vehicle model, lower threshold; a missing full vehicle is now a note, not a failure"),
    ("Risk levels did not rise from Low to Medium to High", "Thresholds tuned with cross-validation (Medium from 0.15, High from 0.75)"),
    ("Sample button always showed 'Ravi Kumar', which looked like one person with different risks", "Random name and policy number on every sample load"),
    ("Explanation was only technical SHAP numbers", "Plain-English summary: amounts, repair bill, deductible, estimated payout, fact checks"),
]

LIMITS = [
    "No login. The investigator view is only a link parameter, so anyone could open it.",
    "The document type picked on the form (policy, repair bill...) is a label only and is not stored.",
    "There is no 'delete claim' feature in the website.",
    "OCR and YOLO results are review flags. They do not change the XGBoost score.",
    "The damage model finds only the damage types in its training data and misses some damage.",
    "The claims dataset is small (about 1,000 claims), so accuracy is limited.",
]


def evaluate(out, code, expects, needs_result):
    status, notes = "PASS", []
    if code != 0:
        status = "FAIL"
        notes.append(f"exit code {code}")
    if "Traceback" in out:
        status = "FAIL"
        notes.append("Python error in the output")
    m = re.search(r"Result:\s*(\d+) passed,\s*(\d+) failed", out)
    passed = failed = None
    if m:
        passed, failed = int(m.group(1)), int(m.group(2))
    if needs_result:
        if not m:
            status = "FAIL"
            notes.append("no result line printed")
        elif failed:
            status = "FAIL"
            notes.append(f"{failed} check(s) failed")
        elif passed == 0:
            status = "FAIL"
            notes.append("no checks ran")
    missing = [e for e in expects if e not in out]
    if missing:
        status = "FAIL"
        notes.append("expected output missing: " + "; ".join(missing))
    if status == "PASS" and re.search(r"SKIPPED|skipping", out, re.I):
        status = "INCOMPLETE"
        notes.append("part of the test was skipped (a sample file is missing)")
    return status, passed, failed, notes


def main():
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    rows = []
    print("Running every test. This takes about 5 to 10 minutes.\n")
    for name, module, expects, needs_result in TESTS:
        print(f"-> {name} ...", flush=True)
        start = time.time()
        try:
            p = subprocess.run([sys.executable, "-m", module], cwd=BASE_DIR, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", env=env, timeout=1500)
            out, code = (p.stdout or "") + (p.stderr or ""), p.returncode
        except subprocess.TimeoutExpired:
            out, code = "Timed out", 1
        seconds = time.time() - start
        (LOG_DIR / (module.replace(".", "_") + ".txt")).write_text(out, encoding="utf-8")
        status, passed, failed, notes = evaluate(out, code, expects, needs_result)
        rows.append((name, module, status, passed, failed, seconds, notes))
        print(f"   {status} ({seconds:.0f}s)" + (": " + "; ".join(notes) if notes else ""))

    metrics_file = BASE_DIR / "app" / "ml" / "saved_model" / "metrics.json"
    metrics = json.loads(metrics_file.read_text()) if metrics_file.exists() else {}

    out = [f"# FraudShield test report", f"Run on {datetime.now():%Y-%m-%d %H:%M}. "
           "Everything in the first table comes from a real run. Full outputs are in the test_logs folder.", "",
           "## 1. Automatic tests", "", "| Test | Result | Checks passed | Checks failed | Time | Notes |",
           "|---|---|---|---|---|---|"]
    for name, module, status, passed, failed, seconds, notes in rows:
        out.append(f"| {name} | **{status}** | {passed if passed is not None else '-'} | "
                   f"{failed if failed is not None else '-'} | {seconds:.0f}s | {'; '.join(notes)} |")
    ok = sum(1 for r in rows if r[2] == "PASS")
    out += ["", f"**{ok} of {len(rows)} automatic tests passed.**", "",
            "## 2. Model quality (measured on unseen test data)", "",
            "```", json.dumps(metrics, indent=2), "```", "",
            "## 3. Manual browser tests", "",
            "Do each row in the browser, then change NOT TESTED to PASS or FAIL. "
            "Leave NOT TESTED for anything you did not do.", "",
            "| # | Page | Do this | Expect | Result |", "|---|---|---|---|---|"]
    for i, (page, do, expect) in enumerate(MANUAL, 1):
        out.append(f"| {i} | {page} | {do} | {expect} | NOT TESTED |")
    out += ["", "## 4. Errors found and fixed during development", "", "| Problem | Fix |", "|---|---|"]
    out += [f"| {a} | {b} |" for a, b in KNOWN_FIXED]
    out += ["", "Add any new error you fix during Part 13 to this table.", "",
            "## 5. Known limits and incomplete features", ""]
    out += [f"- {x}" for x in LIMITS]
    (BASE_DIR / "TEST_REPORT.md").write_text("\n".join(out) + "\n", encoding="utf-8")

    print(f"\n{ok} of {len(rows)} automatic tests passed.")
    print("Report saved: TEST_REPORT.md  (full outputs are in the test_logs folder)")
    sys.exit(0 if ok == len(rows) else 1)


if __name__ == "__main__":
    main()