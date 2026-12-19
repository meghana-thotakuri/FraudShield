# FraudShield test report
Run on 2026-11-23 16:49. Everything in the first table comes from a real run. Full outputs are in the test_logs folder.

## 1. Automatic tests

| Test | Result | Checks passed | Checks failed | Time | Notes |
|---|---|---|---|---|---|
| Project health check | **PASS** | 34 | 0 | 9s |  |
| Model predictions (XGBoost) | **PASS** | - | - | 2s |  |
| Risk levels on unseen data | **PASS** | - | - | 2s |  |
| OCR documents | **PASS** | - | - | 1s |  |
| YOLO images | **PASS** | - | - | 8s |  |
| SHAP and risk assessment | **PASS** | - | - | 4s |  |
| Database | **PASS** | - | - | 12s |  |
| API endpoints | **PASS** | 35 | 0 | 15s |  |
| Extra cases (batch, PDF, JPG, big files, unsafe text) | **PASS** | 32 | 0 | 12s |  |
| Full workflow end to end | **PASS** | 137 | 0 | 21s |  |

**10 of 10 automatic tests passed.**

## 2. Model quality (measured on unseen test data)

```
{
  "accuracy": 0.825,
  "precision": 0.617,
  "recall": 0.755,
  "f1_score": 0.679
}
```

## 3. Manual browser tests

Each row was done in the browser and marked PASS or FAIL.

| # | Page | Do this | Expect | Result |
|---|---|---|---|---|
| 1 | Submit page | Open http://127.0.0.1:8000/app/ | Form with 7 sections, no red banner, no red errors in the F12 Console | PASS |
| 2 | Submit page | Look at the dropdowns | They contain values such as Police, Major Damage | PASS |
| 3 | Submit page | Click 'Load sample (genuine)' 3 times | A different name, policy number and amounts each time | PASS |
| 4 | Submit page | Click 'Load sample (suspicious)' | Form fills, and the repair bill is lower than the vehicle claim | PASS |
| 5 | Submit page | Change injury, property or vehicle claim | Total claim updates by itself | PASS |
| 6 | Submit page | Clear one required field and click Submit | The browser asks you to fill it | PASS |
| 7 | Submit page | Type age 500, then Submit | The browser blocks it (age must be 16 to 100) | PASS |
| 8 | Submit page | Try a future accident date | The date picker does not allow it | PASS |
| 9 | Submit page | Click '+ Add another document', then the X on that row | A new row appears, then it is removed | PASS |
| 10 | Submit page | Choose a .txt file in a document row | Red message: file type not allowed | PASS |
| 11 | Submit page | Choose a photo | A preview appears next to the row | PASS |
| 12 | Submit page | Click '+ Add another photo' | A second photo row appears | PASS |
| 13 | Submit page | Submit with no photo | Red message asking for at least one photo | PASS |
| 14 | Submit page | Pick 'I don't have documents' | Upload area hides, garage and notes appear, repair amount becomes required | PASS |
| 15 | Submit page | Click 'Download matching sample bill' on an empty form | Red message: fill the form first | PASS |
| 16 | Submit page | Load a sample, then 'Download matching sample bill' | A PNG bill is downloaded | PASS |
| 17 | Submit page | Click 'Clear form' | Everything resets to one document row and one photo row | PASS |
| 18 | Submit flow | Genuine sample + matching bill + damaged photo, then Submit | Progress list with green ticks, then the result page opens | PASS |
| 19 | Submit flow | Suspicious sample + matching bill + photo | A warning that the vehicle claim is higher than the repair bill | PASS |
| 20 | Submit flow | Manual mode (no documents) + photo | Flag: 'No supporting documents were provided' | PASS |
| 21 | Submit flow | Upload data/samples/blank.png as the document + photo | A warning for that document, but the claim is still processed | PASS |
| 22 | Submit flow | Stop the server (Ctrl + C), then click Submit | Red message: Cannot reach the backend. Nothing crashes | PASS |
| 23 | Result page | Look at a processed claim | Probability, risk badge, plain-English card, SHAP reasons, flags, OCR table and annotated photo | PASS |
| 24 | Result page | Open /app/result.html with no id | Message: No claim selected yet | PASS |
| 25 | Result page | Open /app/result.html?id=999999 | Red message: claim not found | PASS |
| 26 | Result page | Press F5 on a result page | The same result is shown again (it is read from the database) | PASS |
| 27 | Dashboard | Open the Investigator Dashboard | Claims listed, counts at the top match the table | PASS |
| 28 | Dashboard | Look at the order | High risk first, then Medium, then Low | PASS |
| 29 | Dashboard | Use the risk filter | Only the chosen level is shown | PASS |
| 30 | Dashboard | Type a customer name in the search box | Only matching claims remain | PASS |
| 31 | Dashboard | Click View on a claim | Result page opens with the 'Investigator actions' card | PASS |
| 32 | Dashboard | Click 'Mark: Under review', then Refresh on the dashboard | The status changes in the table | PASS |
| 33 | Dashboard | Click 'Re-run assessment' on an old claim | The plain-English summary appears | PASS |

**33 of 33 manual browser tests passed.**

## 4. Errors found and fixed during development

| Problem | Fix |
|---|---|
| YOLO rejected close-up damage photos as 'no vehicle' | Larger vehicle model, lower threshold; a missing full vehicle is now a note, not a failure |
| Risk levels did not rise from Low to Medium to High | Thresholds tuned with cross-validation (Medium from 0.15, High from 0.75) |
| Sample button always showed 'Ravi Kumar', which looked like one person with different risks | Random name and policy number on every sample load |
| Explanation was only technical SHAP numbers | Plain-English summary: amounts, repair bill, deductible, estimated payout, fact checks |
| Security check flagged `claim-form.js` for `innerHTML` (false positive: it only clears a section) | Rewrote the check to inspect line by line and show the exact line |
| Plain-English summary was empty for claims with a document (summary was built only when an extra warning existed) | Moved the `build_summary` call out of the `if extra:` block in `assess` in `app/api/claims.py` |
| `IndentationError` in `claims.py` after pasting the Part 11 code | Fixed the indentation of `if not claim.documents:` in the `assess` function |

## 5. Known limits and incomplete features

- No login. The investigator view is only a link parameter, so anyone could open it.
- The document type picked on the form (policy, repair bill...) is a label only and is not stored.
- There is no 'delete claim' feature in the website.
- OCR and YOLO results are review flags. They do not change the XGBoost score.
- The damage model finds only the damage types in its training data and misses some damage.
- The claims dataset is small (about 1,000 claims), so accuracy is limited.