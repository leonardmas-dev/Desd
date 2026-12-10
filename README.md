# Bristol Regional Food Network

**UFCFTR-30-3 Distributed & Enterprise Software Development · Task 1**
**Use Case 1: Producer Product Listing and Inventory Management**

This repository contains the analysis, process models, prototype workers, tests,
database design, and demonstration evidence for a Bristol Regional Food Network
(BRFN) digital marketplace. The prototype follows a product listing from producer
submission through validation and optional organic certification, then hands a
published listing to inventory and seasonal-availability processes.

## Start here

| I want to... | Go to... |
| --- | --- |
| Understand the scope and design | [Case study analysis](docs/case-study-analysis.md) · [Functionality justification](docs/functionalities-justification.md) |
| Review the business and operational processes | [Strategic BPMN](models/strategic-enterprise.bpmn) · [Validation BPMN](models/validation.bpmn) · [Certification process](models/certification-verification.bpmn) · [Inventory BPMN](models/inventory.bpmn) |
| See the current runtime setup | [Camunda setup and run guide](camunda/README.md) |
| Run the automated checks | [Test suite](camunda/tests/) |
| Set up the MySQL database design | [Database setup](database/README.md) · [Schema and seed data](database/schema.sql) · [ERD](database/erd.png) |
| Review test evidence and traceability | [Sprint 3 evidence](camunda/tests/evidence/sprint3/README.md) · [Traceability matrix](docs/traceability-matrix.md) |
| Review assessment contributions | [Contribution matrix](docs/contribution-matrix.md) |

## Scope and implementation

The prototype focuses on Use Case 1, not the complete marketplace. It covers:

- Product submissions, server-side data validation, and a producer correction path.
- Optional organic-claim checks through a local certification-service simulator.
- Publication only after the applicable checks pass.
- Inventory initialisation, stock updates, zero-stock handling, restocking, and
  seasonal availability decisions.
- Staff review and error paths, with tests and demonstration evidence.

Camunda 8 / Zeebe runs the BPMN processes and Python workers. The integrated worker
demo persists its catalogue in a local SQLite database. The MySQL 8.0 schema and
ERD in `database/` are a separate database-design deliverable; the current workers
do not connect to that MySQL schema. The certification endpoint is simulated, and
there is no production producer-facing web application, checkout, or payment flow.
See the [case review](docs/sprint-3-case1-review.md) for implementation boundaries
and evidence.

## Architecture

```mermaid
flowchart LR
    Producer["Producer submission"]
    Engine["Camunda 8 / Zeebe"]
    Validation["Validation BPMN"]
    Certification["Certification BPMN"]
    ValidationWorker["Validation worker"]
    Registry["Local certification simulator"]
    Inventory["Inventory BPMN"]
    Decision["Availability DMN"]
    InventoryWorker["Inventory worker"]
    SQLite[("Local SQLite catalogue")]

    Producer --> Engine
    Engine --> Validation
    Validation --> Certification
    Engine --> ValidationWorker
    ValidationWorker --> Registry
    Validation -->|"published listing"| Inventory
    Inventory --> Decision
    Engine --> InventoryWorker
    InventoryWorker --> SQLite
```

The MySQL design is documented separately in [Database setup](database/README.md)
and [schema.sql](database/schema.sql).

## Repository guide

| Path | Contents |
| --- | --- |
| [`models/`](models/) | Current strategic and operational BPMN source models. |
| [`dmn/`](dmn/) | Active product-availability decision model. |
| [`forms/integrated/`](forms/integrated/) | Current forms used by the integrated processes. |
| [`forms/original-team/`](forms/original-team/) | Original team form exports, retained for reference and specific demo paths. |
| [`camunda/service-workers/`](camunda/service-workers/) | Validation and inventory workers, local catalogue support, and certification simulator. |
| [`camunda/tests/`](camunda/tests/) | Automated tests, connected end-to-end runner, and Sprint 3 evidence. |
| [`camunda/demo/`](camunda/demo/) | Local Camunda demonstration scripts. |
| [`camunda/examples/`](camunda/examples/) | Synthetic submission and certification fixtures. |
| [`diagrams/`](diagrams/) | BPMN and i* rendered diagrams and source material. |
| [`database/`](database/) | MySQL 8.0 schema, seed data, ERD, and setup instructions. |
| [`docs/`](docs/) | Analysis, design rationale, LESP, traceability, sprint reviews, and evidence. |
| [`archive/`](archive/) | Superseded BPMN and DMN assets retained for historical reference. |

For diagrams, edit the BPMN, DMN, or other source model first; rendered images are
exports and may need to be regenerated after model changes.

## Run the automated tests

The unit and contract tests use local fixtures, temporary SQLite databases, and
loopback HTTP. They do not require a live Camunda cluster or MySQL server.

Requirements: Python 3.13 and the packages in [`camunda/requirements.txt`](camunda/requirements.txt).

**Windows PowerShell**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r camunda/requirements.txt
python -m unittest discover -s camunda/tests -v
```

**macOS / Linux**

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r camunda/requirements.txt
python -m unittest discover -s camunda/tests -v
```

## Optional: run the Camunda demonstration

For an integrated engine run, use Camunda Run **8.9.28** and Java **21**. The
[Camunda guide](camunda/README.md#sprint-3-integrated-deployment) documents engine
configuration, resource deployment, workers, Tasklist/Operate, and connected checks.
Use synthetic data and keep credentials out of the repository. The local demo
launcher is documented for a Unix-like shell.

## Optional: set up the MySQL database

1. Install or connect to MySQL 8.0 and open `database/schema.sql` in MySQL Workbench.
2. Execute the script to create `brfn_db`, its eight tables, and demo seed data.
3. Copy `.env.example` to `.env` and set your local `DB_PASSWORD`.
4. Open [`database/erd.png`](database/erd.png) or `database/brfn_erd.mwb` to inspect
   the ERD.

The `.env` file is gitignored. Never put a real password in `.env.example` or commit
`.env`. See the [database setup guide](database/README.md) for details.

## Project documentation

- [Case study analysis](docs/case-study-analysis.md)
- [Functionality selection and justification](docs/functionalities-justification.md)
- [Stakeholder matrix](docs/stakeholder-matrix.md)
- [LESP evaluation](docs/lesp-evaluation.md) · [LESP verification](docs/lesp-verification.md)
- [Task 1–Task 2 integration contract](docs/task-2-integration.md)
- [Validation and FEEL test notes](docs/validation-feel-tests.md)
- [Sprint 2 evidence](docs/evidence/sprint2/README.md)
- [Trello project board](https://trello.com/b/2z8zw6nL/desd-bristol-regional-food-network)

The [contribution matrix](docs/contribution-matrix.md) still requires each team
member to verify and personally sign or confirm their own entry and date before
submission.
