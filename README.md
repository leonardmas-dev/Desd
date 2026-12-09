# UFCFTR-30-3 — Distributed & Enterprise Software Development
### Task 1: Socio-Technical Modelling, BPMN & Process Automation

> **University:** UWE Bristol  
> **Module:** UFCFTR-30-3 Distributed & Enterprise Software Development (2026–27)  
> **Case Study:** Bristol Regional Food Network — Digital Marketplace  
> **Selected Use Case:** **Use Case 1 — Producer Product Listing and Inventory Management**  
> **Submission Deadline:** **10th December 2026, before 14:00 UK** (via GitHub repository — no 48-hour late window)  
> **Project Management Board (Trello):** [DESD — Bristol Regional Food Network](https://trello.com/b/2z8zw6nL/desd-bristol-regional-food-network)

**Quick Navigation:** [Sprint 3 Setup & Run Guide](camunda/README.md#sprint-3-integrated-deployment) · [Sprint 3 Test Evidence](camunda/tests/evidence/sprint3/README.md) · [End-to-End Traceability](docs/traceability-matrix.md) · [LESP Evaluation](docs/lesp-evaluation.md) · [LESP Verification](docs/lesp-verification.md) · [Task 2 Integration Contract](docs/task-2-integration.md) · [Contribution Matrix](docs/contribution-matrix.md)

---

## Team Members & Sprint Roles

| Name | Sprint 1 (Strategic & Setup) | Sprint 2 (Operational & Initial Automation) | Sprint 3 (Integration & Demo) |
| :--- | :--- | :--- | :--- |
| **Ahmed** | **Scrum Master** | Developer | Developer |
| **Yaseen** | **Product Owner** | Developer | **Scrum Master** |
| **Taha** | Developer | **Product Owner** | Developer |
| **Leonard** | Developer | **Scrum Master** | Developer |
| **Thierno** | Developer | Developer | **Product Owner** |

---

## Project Overview: Bristol Regional Food Network

The **Bristol Regional Food Network (BRFN)** is a digital marketplace connecting 40 local small-to-medium food producers (within a 20-mile radius of Bristol) with local consumers, community catering groups, and independent restaurants.

Our team is responsible for end-to-end socio-technical analysis, strategic & operational BPMN/DMN modelling, and Camunda 8 process automation for **Use Case 1: Producer Product Listing and Inventory Management**.

### The Two Agreed Major Functionalities

1. **Functionality A (Operational BPMN #1): Product Submission, Validation & External Organic Certification** (`models/validation.bpmn` + `models/certification-verification.bpmn`)
   - Producer submits listing details via Camunda Form (`SubmitProductDetails.form`) including product description, pricing, initial stock, seasonal availability dates, harvest/best-before dates, farm origin, allergen details, hygiene confirmation, and optional organic claim.
   - Server-side validation worker checks mandatory fields and date rules independently of UI constraints, routing invalid submissions into a producer correction loop (`CorrectProductDetails.form`) with a 24-hour correction deadline (`Catch_CorrectionExpired`).
   - Claimed organic listings invoke `Process_ExternalCertification` via a Call Activity (`Task_VerifyCertification`) querying our simulated HTTP certification registry (`mock_certification.py`).
   - Robust exception handling: HTTP 503 (`unavailable`), BPMN error (`SERVICE_UNAVAILABLE`), and boundary timer (`Boundary_CertificationTimeout`) trigger bounded exponential-backoff retries (max 3 attempts) before escalating to human review (`ManualCertificationReview.form`). No claimed organic product publishes without a `valid` check.
   - Publication persists the listing atomically to the shared SQLite catalogue and publishes `brfn.inventory.product-listed` to start Inventory.

2. **Functionality B (Operational BPMN #2): Dynamic Inventory Tracking & Seasonal Lifecycle Management** (`models/inventory.bpmn` + `models/Product availability.dmn`)
   - Listing publication triggers `Start_ProductListed`, evaluates initial stock and seasonal window via the `product_availability` DMN decision table, and initialises the inventory record.
   - Confirmed customer orders (`brfn.inventory.customer-order`) atomically deduct stock (`deduct-inventory`). When stock reaches `<= 0`, the product is automatically marked unavailable (`UNAVAILABLE_OUT_OF_STOCK`) and the producer receives `brfn.inventory.zero-stock-notice`.
   - Producers replenish stock via `Process_ProducerStockUpdate` (`ProducerRestockForm.form` → `send-stock-update`), validated by `check-restock-details`, updated transactionally, and republished only if within the seasonal availability window (`Gateway_SeasonalCheck`).
   - Persistence/stock errors trigger BPMN error boundaries (`INVENTORY_DEDUCTION_FAILED` / `INVENTORY_UPDATE_FAILED`), rolling back the transaction, opening `InvestigateInventoryError.form` for Marketplace Admin, and notifying the producer (`brfn.inventory.update-failed`).

---

## Task 1 Assessed Deliverables

*Per the assessment brief, there is **no written report**. Assessment is based on the **auditable GitHub repository evidence**, **weekly stand-ups (20%)**, and **live in-class sprint demonstrations + Q&A (80% group mark scaled by the Signed Contribution Matrix)**.*

| # | Deliverable | Status | Location in Repo |
|---:|---|---|---|
| 1 | **i\* Socio-Technical Models (SD & SR)** | Complete | [`diagrams/IStar-SD-Image.png`](diagrams/IStar-SD-Image.png), [`diagrams/istar-sr-marketplace.png`](diagrams/istar-sr-marketplace.png), [`docs/i-star-actors+dependencies-SD`](docs/i-star-actors+dependencies-SD) |
| 2 | **Strategic-Level Enterprise BPMN** | Complete | [`bpmn/strategic-enterprise.bpmn`](bpmn/strategic-enterprise.bpmn), [`bpmn/strategic-enterprise.png`](bpmn/strategic-enterprise.png) |
| 3 | **Selection & Justification of 2 Major Functionalities** | Complete | [`docs/functionalities-justification.md`](docs/functionalities-justification.md), [`docs/stakeholder-matrix.md`](docs/stakeholder-matrix.md), [`docs/case-study-analysis.md`](docs/case-study-analysis.md) |
| 4 | **End-to-End Operational BPMN & DMN Models** | Complete | [`models/validation.bpmn`](models/validation.bpmn), [`models/certification-verification.bpmn`](models/certification-verification.bpmn), [`models/inventory.bpmn`](models/inventory.bpmn), [`models/Product availability.dmn`](models/Product%20availability.dmn) |
| 5 | **Camunda 8 Process Automation (Forms, Workers, Tests & Evidence)** | Complete | [`camunda/forms/`](camunda/forms/), [`camunda/service-workers/`](camunda/service-workers/), [`camunda/tests/`](camunda/tests/), [`camunda/README.md`](camunda/README.md) |
| 6 | **LESP Evaluation & Verification** | Complete | [`docs/lesp-evaluation.md`](docs/lesp-evaluation.md), [`docs/lesp-verification.md`](docs/lesp-verification.md) |
| 7 | **Model Consistency & Task 2 Integration Contract** | Complete | [`docs/traceability-matrix.md`](docs/traceability-matrix.md), [`docs/task-2-integration.md`](docs/task-2-integration.md), [`docs/sprint-3-case1-review.md`](docs/sprint-3-case1-review.md) |
| 8 | **Signed Contribution Matrix** | Ready for Final Signatures | [`docs/contribution-matrix.md`](docs/contribution-matrix.md) |

---

## Sprint Schedule & Assessment Milestones

| Sprint / Milestone | Focus | Weighting | Schedule (Module Schedule 2026–27) |
| :--- | :--- | :---: | :--- |
| **Sprint 1 Review** | Strategic Process Analysis, Enterprise BPMN & Setup | 20% | w/c 26 October 2026 (Week 11) |
| **Sprint 2 Review** | i\* SD/SR Models, 2 Operational BPMNs, Initial Camunda Automation | 30% | w/c 16 November 2026 (Week 14) |
| **Sprint 3 Final Demo & Q&A** | Full End-to-End Camunda Automation, Forms, Workers, LESP & Live Demo | 50% | w/c 7 Dec 2026 (Week 17) / Exam Week 22 |
| **Final Repo Submission** | Code freeze and auditable repository submission | — | **10 December 2026, before 14:00 (UK)** |

---

## Repository Structure

```text
/
├── README.md                                  # Project overview, deliverables, roles & links
├── .gitignore                                 # Ignores credentials, venvs, local runtime DBs & OS files
├── /models                                    # Canonical executable Sprint 3 BPMN 2.0 & DMN models
│   ├── validation.bpmn                        # Operational BPMN #1 (Producer + Marketplace Validation)
│   ├── certification-verification.bpmn        # Reusable Call Activity child process (Organic Check)
│   ├── inventory.bpmn                         # Operational BPMN #2 (Inventory + Producer Restock)
│   └── Product availability.dmn               # DMN decision table (product_availability)
├── /camunda                                   # Executable Camunda 8 forms, workers, demo & test suites
│   ├── README.md                              # Step-by-step deployment & run guide (Local & SaaS)
│   ├── requirements.txt                       # Python dependencies (pyzeebe==4.7.0)
│   ├── /forms                                 # All 5 canonical Camunda Forms
│   │   ├── SubmitProductDetails.form
│   │   ├── CorrectProductDetails.form
│   │   ├── ManualCertificationReview.form
│   │   ├── ProducerRestockForm.form
│   │   └── InvestigateInventoryError.form
│   ├── /service-workers                       # Python job workers & simulated external verifier
│   │   ├── validation_worker.py               # Validation, publication & REST client logic
│   │   ├── validation_zeebe_worker.py         # PyZeebe worker for Validation & Certification jobs
│   │   ├── inventory_worker.py                # PyZeebe worker for Inventory & Restock jobs
│   │   ├── inventory_store.py                 # Transactional SQLite stock store & idempotency
│   │   └── mock_certification.py              # Local simulated HTTP organic certification registry
│   ├── /examples                              # Synthetic test payloads & mock registry fixture
│   ├── /demo                                  # Local Camunda 8.9 launcher & rehearsal scripts
│   └── /tests                                 # Unit/contract tests, E2E harness & Sprint 3 Operate/Tasklist evidence
├── /diagrams                                  # i* Socio-Technical Models (SD & SR sources + PNG/SVG)
│   ├── IStar-SD-Image.png / .svg / Istar_SD_Code.txt
│   └── istar-sr-marketplace.png / .svg / .json
├── /bpmn                                      # Strategic Enterprise BPMN & descriptive visual exports
│   ├── strategic-enterprise.bpmn / .png
│   ├── certification-verification.png / .svg
│   └── BPMN Low Detail USE CASE 1.png
└── /docs                                      # Analysis, LESP, Traceability, Task 2 Contract & Evidence
    ├── functionalities-justification.md
    ├── stakeholder-matrix.md
    ├── case-study-analysis.md
    ├── i-star-actors+dependencies-SD
    ├── traceability-matrix.md
    ├── validation-feel-tests.md
    ├── sprint-3-case1-review.md
    ├── task-2-integration.md
    ├── lesp-evaluation.md
    ├── lesp-verification.md
    ├── contribution-matrix.md
    └── /evidence                              # Historical Sprint 2 & Validation Operate screenshots
```

---

## Tools & Technologies

| Tool | Purpose |
| :--- | :--- |
| **Camunda 8 Web Modeler & Zeebe 8.9** | BPMN 2.0 / DMN 1.3 modelling, Camunda Forms, Operate & Tasklist execution |
| **Python 3 + `pyzeebe` + SQLite** | Job workers, transactional demo catalogue (`BEGIN IMMEDIATE`), and simulated HTTP certification registry |
| **piStar / Classic i\* Notation** | Socio-technical Strategic Dependency (SD) and Strategic Rationale (SR) diagrams |
| **Git / GitHub & Trello** | Branch/PR version control, sprint backlog tracking, and auditable contribution history |

---

## Quick Verification Commands

```sh
# 1. Run all unit & BPMN/DMN/Form XML contract tests
python3 -m unittest discover -s camunda/tests -v

# 2. See camunda/README.md for full Local Camunda Run or Camunda 8 SaaS deployment and E2E checks
```
