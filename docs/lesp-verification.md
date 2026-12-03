# Legal Ethical Social and Professional Verification - Sprint 3

Author: Leonard

Verifies the rules in [lesp-evaluation.md](lesp-evaluation.md) against our BPMN models and forms documents and worker code.

Each LESP Rule will be given a result, Pass Partial and Fail. 

Pass = Rule is enforced by model/form/worker

Partial = Enforced but may be unclear or partly completed

Fail = Rule is not enforced

## LESP Verification Table
| Ref | Category | LESP Rule | Expected Behaviour | Documents Checked | Result | Notes/Annotations |
|---|---|---|---|---|---|---|
| 1 | Legal | All 14 allergens must be listed; submission rejected if missing | Form has all 14 allergens, validation rejects missing ones | SubmitProductDetails.form, validation.bpmn gateway/worker | | |
| 2 | Legal | Audit records link listing to producer, creation time, allergen declarations | Those fields are stored | Validation worker, catalogue DB | | |
| 3 | Legal | Traceability for recalls | Product linked to producer | Catalogue DB / workers | | |
| 4 | Legal | Form collects only necessary data | No unnecessary fields | All forms | Pass | All fields from all forms collect only necessary data |
| 5 | Legal | Postcode used only for 20-mile boundary, not displayed | Postcode not exposed in listing output | Workers / catalogue | | |
| 6 | Ethical | Organic claim requires licence number, checked with certifier | Licence field required when organic ticked /verify called | SubmitProductDetails.form, certification-verification.bpmn | | |
| 7 | Ethical | Verification service down then listing stays unpublished | Error boundary / timer on verify call, no path to "published" without success | validation.bpmn | | |
| 8 | Ethical | Stock 0 keeps product hidden | Gateway/worker hides product at 0 | inventory.bpmn, inventory worker | | |
| 9 | Legal | Manual review records reviewer, decision, time, reason | Fields on form and stored as variables | ManualCertificationReview.form | | |
| 10 | Social | Forms are usable for producers with low digital experience | Clear Labels with minimal inputs/typing | All Forms | Pass | Labels are clear and easy to understand, inputs are often checkboxes and date pickers instead of text input |
| 11 | Professional | Validation rules can't be bypassed (BCS Public Interest) | Checks done in the process/worker, not only the form | validation.bpmn, workers | | |
| 12 | Legal | Food safety, listings accurate and not misleading (Food Safety Act 1990) | Product details (description, use-by/best-before) validated before publishing | SubmitProductDetails.form, validation.bpmn | | |
| 13 | Legal | Manual review data handled per UK GDPR | Review form collects only needed data; records kept for a defined period, not forever | ManualCertificationReview.form | | |

### Issues Found