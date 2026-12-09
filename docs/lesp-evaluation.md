# Legal, Ethical, Social, and Professional (LESP) Evaluation

**Project:** Bristol Regional Food Network (BRFN) Digital Marketplace  
**Document:** `docs/lesp-evaluation.md`  
**Focus:** LESP Evaluation for Use Case 1 (Producer Product Listing & Inventory Management)  
**Authors:** Thierno (initial LESP analysis), Leonard (Sprint 3 verification), reviewed by Team  

---

## 1. Introduction

Use Case 1 (*Producer Product Listing and Inventory Management*) processes food-safety declarations, organic certification claims, producer listing data, and live stock availability across 40 small-to-medium enterprise (SME) producers within a 20-mile radius of Bristol. This document critically evaluates the Legal, Ethical, Social, and Professional (LESP) implications of our socio-technical models, BPMN/DMN processes, Camunda Forms, and Python service workers, explicitly linking each consideration to our implemented controls and planned Task 2 refinements. See [lesp-verification.md](lesp-verification.md) for the rule-by-rule verification against the repository artefacts.

---

## 2. Legal Compliance Framework

### 2.1 Food Safety & Allergen Labelling Legislation
* **Food Safety Act 1990:** Producers and the marketplace share legal duties to ensure food listings are accurate, safe, and not misleading. In `models/validation.bpmn` and `camunda/service-workers/validation_worker.py`, mandatory product details (`productName`, `description`, `productCategory`, `productOrigin`, `productPrice`, `stockQuantity`, `availableStart`, `availableEnd`) and date consistency (`harvestDate <= bestBeforeDate`, `availableStart <= availableEnd`) are enforced server-side before any product can be published. The submission and correction forms (`SubmitProductDetails.form`, `CorrectProductDetails.form`) also capture an explicit producer food-hygiene declaration (`hygieneConfirmed`).
* **Natasha's Law — Food Information (Amendment) (England) Regulations 2021:** Prepacked-for-direct-sale food requires clear declaration of the 14 major UK allergens (celery, cereals containing gluten, crustaceans, eggs, fish, lupin, milk, molluscs, mustard, nuts, peanuts, sesame, soya, sulphur dioxide).
  * *Current Task 1 Control:* `SubmitProductDetails.form` and `CorrectProductDetails.form` include `productAllergen` with explicit guidance naming all 14 UK allergens, and `validation_worker.py` preserves allergen declarations in the catalogue record.
  * *Task 2 Enforcement Upgrade:* Upgrade `productAllergen` from an optional free-text field to a mandatory structured 14-allergen multi-select checklist (including an explicit "Contains none of the 14 major allergens" attestation) enforced in Django serializers.

### 2.2 Shared Liability, Traceability & Bounded Retention
* **Audit Traceability:** `Catalogue.publish()` in `camunda/service-workers/validation_worker.py` persists `product_id`, `submission_id`, `createdAt` (UTC ISO-8601 timestamp), and the full validated listing payload (including allergen and hygiene declarations) inside an atomic SQLite transaction (`BEGIN IMMEDIATE`). In Task 2, `producerId` will be derived automatically from the authenticated Django producer account rather than optional input, enabling end-to-end recall traceability across Use Case 3.
* **Defined Retention Period (Avoids Indefinite Storage):** Audit records are **not** retained permanently; in line with UK GDPR Storage Limitation, listing and verification audit logs are designed for a bounded statutory retention period aligned with UK food safety traceability and tax accounting requirements, after which personal producer identifiers are purged or anonymised.

### 2.3 Data Protection & Privacy by Design (UK GDPR & Data Protection Act 2018)
Applying the **7 UK GDPR Principles** and **Privacy by Design and by Default** (ICO, 2024):
1. **Lawfulness, Fairness & Transparency:** Producers submit listing data on a clear contractual/onboarding basis and receive explicit, actionable correction feedback (`validationMessage`) when a submission is rejected or requires amendment.
2. **Purpose Limitation:** Workflow variables in `Process_ProductValidation` and `Process_InventoryManagement` are scoped strictly to listing validation, certification verification, and stock availability — no unrelated marketing or profiling occurs.
3. **Data Minimisation:** `PRODUCT_FIELDS` in `validation_worker.py` explicitly whitelists only listing attributes needed for Use Case 1. Financial/payout details and private residential addresses are kept outside Use Case 1 workflow payloads. (Postcode-based 20-mile radius and food-miles calculation are scoped to producer onboarding and the Task 2 Django backend so private farm addresses are never exposed in public catalogue listings.)
4. **Accuracy:** Automated validation (`validate-product-details`), producer correction loops (`CorrectProductDetails.form`), automated zero-stock unpublishing (`Task_UnpublishOutOfStockProduct`), and DMN seasonal availability checks (`product_availability`) keep published listings accurate.
5. **Storage Limitation:** Task 1 uses synthetic demonstration data only; Task 2 implements explicit retention schedules for expired listings and manual review notes (`certRevNotes`, `adminNotes`).
6. **Integrity & Confidentiality:** Server-side workers enforce validation independently of browser UI rules, reject spoofed control variables (`validationPassed`, `certificationResult`, `certificationFailures`), use HTTPS/OAuth 2.0 for Camunda SaaS API calls, and restrict manual certification review to the `marketplace-reviewers` candidate group.
7. **Accountability:** Camunda Operate execution histories, unit/E2E test logs (`camunda/tests/evidence/sprint3/`), and `docs/lesp-verification.md` provide auditable evidence of compliance decisions.

---

## 3. Ethical Standards & Design Choices

### 3.1 Preventing Misleading ("Greenwashing") Organic Claims
* **Simulated External Verification Interface:** Any producer ticking `organicClaimed` must supply `organicCertNum`. `Process_ProductValidation` invokes `Process_ExternalCertification` via a Call Activity (`Task_VerifyCertification`), which queries our **local simulated HTTP certification registry** (`mock_certification.py`) representing an external authority such as the Soil Association UK. No live third-party certification API or real producer credentials are used in academic development.
* **Fail-Closed Verification Policy:** Missing or unknown certificates return `invalid` and route to producer correction — the system **never** defaults an unknown certificate to valid. If the verification service returns HTTP 503 (`unavailable`), throws BPMN error `SERVICE_UNAVAILABLE`, or times out (`Boundary_CertificationTimeout`), the process runs bounded exponential-backoff retries (maximum 3 attempts) and then escalates to human admin review (`Task_ReviewCertification`). Even if a reviewer approves a retry (`reviewApproved = true`), the workflow triggers a fresh verification attempt rather than bypassing verification; `Catalogue.publish()` independently enforces `certificationResult == "valid"` before setting `organicBadge = true`.

### 3.2 Fair Small-Producer Protection
* **Preventing Overselling Harm:** Automatic unpublishing at `stockQuantity <= 0` (`Gateway_StockDepleted` → `Task_UnpublishOutOfStockProduct`) and transactional stock updates (`InventoryStore.apply()` with `BEGIN IMMEDIATE` and `inventory_jobs` idempotency) protect small producers from double-deduction errors, overselling disputes, and reputational harm.
* **Transparent Platform Economics:** At the enterprise level (Case Study & Strategic BPMN), the network operates on a fixed 5% commission (95% retained by SME producers) with transparent weekly settlements (implemented in Task 2 / Use Case 2).

---

## 4. Social Impact, Inclusivity & Accessibility (WCAG 2.2)

### 4.1 Supporting Rural SMEs with Varied Digital Literacy
* **Context:** The 40 local producers currently spend up to ~15 hours/week managing manual phone and email orders and may operate on basic mobile devices with intermittent rural broadband.
* **WCAG 2.2 Alignment (Perceivable, Operable, Understandable, Robust — Level AA):**
  * *Perceivable & Understandable:* Camunda Forms (`SubmitProductDetails`, `CorrectProductDetails`, `ProducerRestockForm`) use plain-language labels, native date pickers, dropdown selectors, and checkboxes to minimise manual typing and date-format errors.
  * *Actionable Error Identification:* Rather than generic failures, `validate-product-details` and `check-restock-details` return human-readable `validationMessage` prompts directly inside the correction and restock forms explaining exactly how to fix each field.
  * *Resilience to Variable Connectivity:* Idempotent worker writes and message deduplication (`messageId` + HTTP 409 handling) ensure duplicate form submissions or retries on slow rural connections do not corrupt inventory counts.

---

## 5. Professional Standards, BCS Code of Conduct & Algorithmic Intent

### 5.1 Alignment with the BCS Code of Conduct
| BCS Code Pillar | Application to BRFN Use Case 1 | Concrete Engineering Control |
| :--- | :--- | :--- |
| **1. Public Interest** | Protecting consumers from misleading organic claims, expired seasonal items, and incomplete safety information. | Server-side validation in `validation_worker.py` (independent of form UI), fail-closed organic badge guard, automatic zero-stock unpublishing. |
| **2. Professional Competence & Integrity** | Safe handling of partial distributed failures (API downtime, timeouts, DB write errors) and honest reporting of prototype boundaries. | Bounded exponential retries, BPMN error/timer boundaries, SQLite rollback + admin investigation, explicit distinction between Task 1 mocks and Task 2 production services. |
| **3. Duty to Relevant Authority** | Respecting UK food safety regulations, UK GDPR data minimisation/retention, and academic integrity rules (sandbox/synthetic data only). | Synthetic test fixtures (`camunda/examples/`), zero committed credentials (`.gitignore`), documented LESP verification table (`docs/lesp-verification.md`). |
| **4. Duty to the Profession** | Maintaining clean, verifiable, reproducible software engineering artefacts and transparent team collaboration. | Version-controlled GitHub workflow (PRs & reviews), automated unit + E2E tests (`test_validation.py`, `sprint3_e2e.py`), and Task 2 interface contract (`docs/task-2-integration.md`). |

### 5.2 Algorithmic Intent & Verification (UAT)
As Baxter (2021) highlights, algorithmic intent is easily lost when translating business policies into executable rules unless thoroughly verified. Our group mitigated this risk through **multi-layer verification**:
* **340 FEEL expression evaluations** (`docs/validation-feel-tests.md`) checking boundary values, `null`s, and wrong types.
* **41 automated Python regression tests** (`camunda/tests/test_validation.py`) covering validation rules, certification failure modes, BPMN/DMN/form XML contracts, and SQLite idempotency.
* **11 end-to-end Camunda engine checks** (`camunda/tests/sprint3_e2e.py`) proving happy paths, correction loops, expiry timers, DB rollback, and incident isolation in Operate and Tasklist.

---

## 6. References (UWE Harvard)

* Baxter, K. (2021) *What is Algorithmic Intent?* Salesforce AI Research / Ethics Blog. (Cited in UFCFTR-30-3 Guest Lecture: Ethical and Legal Responsibilities).
* BCS, The Chartered Institute for IT (2022) *BCS Code of Conduct*. Available from: https://www.bcs.org/membership-and-registrations/become-a-member/bcs-code-of-conduct/ [Accessed 8 December 2026].
* *Data Protection Act 2018*, c. 12. Available from: https://www.legislation.gov.uk/ukpga/2018/12/contents [Accessed 8 December 2026].
* *Food Information (Amendment) (England) Regulations 2021* (SI 2021/618) (Natasha's Law). Available from: https://www.legislation.gov.uk/uksi/2021/618/contents [Accessed 8 December 2026].
* *Food Safety Act 1990*, c. 16. Available from: https://www.legislation.gov.uk/ukpga/1990/16/contents [Accessed 8 December 2026].
* Information Commissioner's Office (ICO) (2024) *Guide to the UK General Data Protection Regulation (UK GDPR)*. Available from: https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/ [Accessed 8 December 2026].
* World Wide Web Consortium (W3C) (2023) *Web Content Accessibility Guidelines (WCAG) 2.2*. Available from: https://www.w3.org/TR/WCAG22/ [Accessed 8 December 2026].
