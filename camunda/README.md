# Validation integration and demonstration

This folder contains the Camunda workers, demo scripts and test suite. Form
definitions are grouped in the repository-level `forms/` directory.

## Sprint 3 integrated deployment

This setup uses Camunda Run 8.9.28 and Python 3.13 with the same resource versions
that were tested for Cards 40, 43, 46 and 47. It runs the current Inventory and
Validation workers together. The [Case 1 review](../docs/sprint-3-case1-review.md)
and [Task 2 integration contract](../docs/task-2-integration.md) explain the design.

Start a local Camunda engine and export its REST URL and Zeebe address. Adjust the
ports to your local engine. Run the following from the repository root.

```sh
mkdir -p camunda/runtime
python3.13 -m venv camunda/runtime/sprint3-venv
source camunda/runtime/sprint3-venv/bin/activate
python -m pip install -r camunda/requirements.txt
export CAMUNDA_REST_URL=http://127.0.0.1:8080
export ZEEBE_ADDRESS=127.0.0.1:26500
export CERTIFICATION_URL=http://127.0.0.1:8090/verify
export CATALOGUE_DB="$PWD/camunda/runtime/sprint3-catalogue.sqlite3"

curl --fail-with-body "$CAMUNDA_REST_URL/v2/deployments" \
  -F 'resources=@models/validation.bpmn' \
  -F 'resources=@models/certification-verification.bpmn' \
  -F 'resources=@models/inventory.bpmn' \
  -F 'resources=@dmn/product_availability.dmn' \
  -F 'resources=@forms/integrated/SubmitProductDetails.form' \
  -F 'resources=@forms/integrated/CorrectProductDetails.form' \
  -F 'resources=@forms/integrated/ManualCertificationReview.form' \
  -F 'resources=@forms/integrated/InvestigateInventoryError.form' \
  -F 'resources=@forms/integrated/ProducerRestockForm.form'
```

Deploy all five integrated forms and the active DMN with the BPMN resources in the
same deployment so deployment bindings resolve. Original form exports are retained
under `forms/original-team/`; superseded BPMN/DMN sources are under `archive/`.
Use a separate catalogue for each fresh test engine.

Run these three commands in separate terminals with the same environment and
virtual environment from above. Enable scenario overrides only on an isolated
local registry for synthetic tests.

```sh
python camunda/service-workers/mock_certification.py --allow-scenarios
python camunda/service-workers/validation_zeebe_worker.py
python camunda/service-workers/inventory_worker.py
```

For **Camunda 8 SaaS** deployments, export `ZEEBE_CLIENT_ID`, `ZEEBE_CLIENT_SECRET`,
`ZEEBE_CLUSTER_ID`, `ZEEBE_REGION`, and `CAMUNDA_REST_URL`. Both workers automatically
reuse the `ZEEBE_CLIENT_ID` / `ZEEBE_CLIENT_SECRET` OAuth credentials (defaulting the
token endpoint to `https://login.cloud.camunda.io/oauth/token` unless `CAMUNDA_TOKEN_URL`
is explicitly set).

Open Tasklist and start **Producer submission and corrections** from Processes.
Assign **Submit product details** to yourself. For a valid organic synthetic listing
use `BRFN-VALID-001`. For a correction demonstration, use an unknown certificate
number and replace it in **Correct product details**. Watch the resulting Marketplace
and Inventory executions in Operate. A non-organic submission needs valid product
data and skips the certificate call.

Run the connected validation, stock and exception checks on the local engine.
This test creates synthetic products and briefly injects a SQLite write failure
scoped to one test product.

```sh
python -m unittest discover -s camunda/tests
python camunda/tests/sprint3_e2e.py --engine "$CAMUNDA_REST_URL" \
  --db "$CATALOGUE_DB" --output camunda/runtime/sprint3-results.json
```

Pass `--ui-review` to leave the certification review open in Tasklist. The runner
prints that task's link. Leaving **Approve Retry** unchecked submits the review for
producer correction. Checking it requests a fresh verification attempt. Stock
tests use the Inventory message interface. The scripted incident fixture is
isolated to the test engine and visible in Operate.

See [verified results and screenshots](tests/evidence/sprint3/) for the local run.
For the class environment use an authorised connection, align the deployed resource
versions and reviewer groups, and supply a catalogue shared by the Validation and
Inventory workers.

## Sprint 2 connected demo (historical)

The following sections describe the Sprint 2 resource set and rehearsal.

Run `./camunda/demo/start-local.sh` from the repository root. It expects Camunda Run
8.9.28 and Java 21 in the local workshop installation, or at the locations set in
`DESD_CAMUNDA_HOME` and `DESD_JAVA_HOME`. It starts an isolated Camunda instance,
deploys both operational processes, the certification child and their forms, connects
the workers and runs the rehearsal. Keep the terminal open to use Operate and Tasklist
on `127.0.0.1:18080`. The `--check-only` option stops the demo after the checks.

The Validation worker sends `brfn.inventory.product-listed` after publication.
Inventory maps the two availability dates and initialises the same product.
The launcher generates a local Inventory copy from the reviewed source, wiring the
stock update to the demo worker and correcting the copied restock form's ID.
`models/inventory.bpmn` and `forms/original-team/` retain the team's original files. See the
[connected evidence](../docs/evidence/sprint2/connected-rehearsal.json) for the tested
publication, initialisation, zero stock, seasonal restock and exception outcomes.
The local results support the shared rollout, which needs a shared worker and
catalogue configuration and its own engine verification.

## Source of truth

- `models/validation.bpmn`: executable Marketplace process; descriptive external Producer pool.
- `models/certification-verification.bpmn`: executable certification adapter called by validation.
- `forms/integrated/*.form`: submission, correction and executable manual-review forms.
- `camunda/service-workers/validation_worker.py`: all five job types defined in the models.
- `camunda/service-workers/mock_certification.py`: simulated external HTTP verifier.

Do not replace the merged caller with the older Camunda script-task snapshot. The
captured shared forms have been retained, with description and relevant date inputs
added to submission/correction and their existing field names used by the worker.

The team's later forms on `main` use `seasonalStartDate` / `seasonalEndDate`.
The Validation worker also accepts these names and normalises them to
`availableStart` / `availableEnd` for the existing publication contract. If both
pairs are supplied, they must agree; conflicting dates request correction.
The original team forms under `forms/original-team/` are not modified by this compatibility
change. They still need a description input to meet Case 1's mandatory data
contract; the integrated form copies in this folder already include it.

## Deploy

1. Import the three `.form` files into the shared Camunda project. Keep IDs
   `SubmitProductDetails`, `CorrectProductDetails`, `ManualCertificationReview`.
2. Import and deploy `models/certification-verification.bpmn` first. Its process ID is
   `Process_ExternalCertification`.
3. Import and deploy `models/validation.bpmn` to the same cluster and tenant.
4. Check the manual-review task assignment to `marketplace-reviewers` with the team.
   The checkbox returns Boolean `reviewApproved`: checked retries verification;
   unchecked requests correction. It never grants publication directly.

Producer submission/correction tasks remain descriptive, as in the agreed model.
Attaching forms does not make a non-executable pool run in Tasklist. The commands
below act as the external producer interface using JSON with the same form keys.
The manual-review user task runs in Tasklist. An actual producer-facing web interface
is not supplied by these commands.

## Run the simulated service

From the repository root:

```sh
mkdir -p camunda/runtime
cp camunda/examples/certification-registry.json camunda/runtime/registry.json
python3 camunda/service-workers/mock_certification.py --allow-scenarios --state-file camunda/runtime/registry.json
```

The service listens only on `127.0.0.1:8090`. Without a scenario override it looks up
the supplied certificate number in the explicit local registry. Unknown or missing
certificates are invalid; missing simulation input never implies success.
`--allow-scenarios` enables controlled demonstration outcomes only. Leave it off for
a plain fixture-registry test. This is a mock service, not an official certifier API.

## Run the workers

In a second terminal, configure an **existing** API client authorised for the same
cluster and tenant. Use the REST URL and OAuth settings provided for that client:

```sh
export CAMUNDA_REST_URL='https://YOUR-CLUSTER-REST-ENDPOINT'
export CAMUNDA_TOKEN_URL='https://YOUR-EXISTING-OAUTH-TOKEN-ENDPOINT'
export CAMUNDA_CLIENT_ID='YOUR-EXISTING-CLIENT-ID'
export CAMUNDA_CLIENT_SECRET='YOUR-EXISTING-CLIENT-SECRET'
export CAMUNDA_TOKEN_AUDIENCE='zeebe.camunda.io'
# Set CAMUNDA_TENANT_ID too if the cluster uses a non-default tenant.
python3 camunda/service-workers/validation_worker.py worker
```

Alternatively supply an existing `CAMUNDA_BEARER_TOKEN`. It must remain valid while
the workers run; use OAuth settings above when automatic refresh is needed. Do not
commit credentials. The worker uses `/v2` automatically if it is absent from the URL.
No API client, permissions or credentials are created by this implementation.

The worker activates the exact job types `validate-product-details`,
`verify-organic-cert`, `publish-product`, `request-product-correction`, and
`notify-product-published`. Verification calls the local HTTP service. An explicit
service error becomes BPMN `SERVICE_UNAVAILABLE`; an unavailable result is completed
as `certificationResult = "unavailable"`. A slow request can be cancelled by the
parent timer; later completion of a cancelled job is handled without recreating it.

Publication writes to `camunda/runtime/catalogue.sqlite3` by default and is
idempotent by product ID. It checks validated data and successful certification
before storing an organic badge. The local demo sets an explicit shared SQLite path
for its Validation and Inventory workers. Hosted integration requires a shared,
durable catalogue selected by the team.

## Submit and correct

With the same API settings, send the example's form-shaped data:

```sh
python3 camunda/service-workers/validation_worker.py submit --file camunda/examples/submission.json
```

Save the printed `submissionId`. For a correction, create a JSON file containing the
updated form fields **and that same submissionId**, then run:

```sh
python3 camunda/service-workers/validation_worker.py correct --file camunda/runtime/correction.json --submission-id YOUR-SAVED-SUBMISSION-ID
```

The commands publish `brfn.product.submitted` or `brfn.product.corrected` with matching
correlation. They whitelist product fields so a producer cannot inject
`validationPassed`, `certificationResult`, `certificationFailures` or `reviewApproved`.
Correction feedback includes `validationMessage`, which the correction form displays.
Review and notification commands are engine messages; no email or chat is sent.

## Card 36 engine scenarios

For quick controlled tests, add `certificationTimeout: "PT2S"` and
`certificationRetrySeconds: 0.1` to a copy of the example JSON. These are demonstration
settings, not case-study requirements. Use `simulatedCertification` only with the
mock service's `--allow-scenarios` flag:

| Input / situation | Expected result |
| --- | --- |
| No override and certificate `BRFN-VALID-001` | Registry verification succeeds, then publication |
| Unknown certificate / `invalid` | Producer correction, no publication |
| `unavailable` | One failure counted after each delay; third failed attempt reaches review |
| `error` | Parent error boundary catches SERVICE_UNAVAILABLE and uses the same retry path |
| `timeout` with PT2S parent timeout | Parent cancels the child before the delayed HTTP reply; third failure reaches review |
| Missing/wrongly typed mandatory data or organic flag | Clear correction feedback, no publication |
| Review checkbox unchecked | Requests correction |
| Review checkbox checked after service recovery | New verification occurs before publication |

To demonstrate recovery without changing process variables, omit a scenario override
and set `available` to false in the local registry JSON. After three failures, change
it back to true and approve retry in Tasklist. The next request re-reads the registry
and verifies the certificate again. Keep the original product and submission IDs.

Only the retry timer output mapping increments `certificationFailures`. Neither the
verification worker nor the called process increments it. The parent clears each
attempt's result and only maps `certificationResult` back from the child.

Capture new Operate and Tasklist evidence for these deployed resources. The earlier
version-2 engine screenshots do not prove this integration has run.

## Local checks

```sh
python3 -m unittest discover -s camunda/tests -v
```

These tests use loopback HTTP servers and temporary SQLite files, not a live Camunda
cluster. They cover real mock-verifier HTTP outcomes, message/API contracts, form
field alignment, publication guards, catalogue persistence, cancellation handling and
the single retry-counter owner. Live deployment, user assignment and timeout/error
propagation still require the engine scenarios above.

API references: [activate jobs](https://docs.camunda.io/docs/8.9/apis-tools/orchestration-cluster-api-rest/specifications/activate-jobs/),
[complete job](https://docs.camunda.io/docs/8.9/apis-tools/orchestration-cluster-api-rest/specifications/complete-job/),
[publish message](https://docs.camunda.io/docs/8.9/apis-tools/orchestration-cluster-api-rest/specifications/publish-message/).
