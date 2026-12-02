"""Exercise the current Sprint 3 deployment with synthetic data on a local engine."""

import argparse
from contextlib import closing
from datetime import date, timedelta
import json
from pathlib import Path
import sqlite3
import sys
from urllib.parse import urlparse
from urllib.request import urlopen
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "camunda/demo"))
from rehearse import CamundaClient, complete_at, find, instance_key, scope, wait_for

VALIDATION = "Process_ProductValidation"
INVENTORY = "Process_InventoryManagement"


def run(client, catalogue, ui_review=False):
    today = date.today()
    run_id = "S3-" + uuid.uuid4().hex[:8]
    base = json.loads((ROOT / "camunda/examples/submission.json").read_text())
    base.update(availableStart=(today - timedelta(days=2)).isoformat(),
                availableEnd=(today + timedelta(days=7)).isoformat(), stockQuantity=10,
                producerId="DEMO-PRODUCER", hygieneConfirmed=True)
    results = []

    def stored(product):
        with closing(sqlite3.connect(catalogue)) as db:
            row = db.execute("SELECT payload FROM products WHERE product_id = ?", (product,)).fetchone()
        return json.loads(row[0]) if row else None

    def record(step, instance, product, incident=False, **facts):
        incidents = client.post(f"/process-instances/{instance}/incidents/search", {})["items"]
        if incident:
            assert incidents, step
        else:
            assert not incidents, (step, incidents)
        row = {"step": step, "processInstanceKey": instance, "productId": product, **facts}
        results.append(row)
        print(json.dumps(row), flush=True)

    def publish(name, key, variables):
        client.publish(name, key, variables, str(uuid.uuid4()))

    def submit(label, **changes):
        product = f"{run_id}-{label}"
        values = {**base, **changes, "productId": product, "submissionId": product}
        publish("brfn.product.submitted", product, values)
        return instance_key(client, product, VALIDATION), product

    def stock_event(name, product, **variables):
        event_id = str(uuid.uuid4())
        publish(name, product, {"productId": product, "demoEventId": event_id, **variables})

        def locate():
            rows = find(client, "variables", name="demoEventId", value=json.dumps(event_id))
            return next((row["processInstanceKey"] for row in rows
                         if row["scopeKey"] == row["processInstanceKey"]), None)

        return wait_for(locate, name)

    def complete_ui_task(instance, element, variables, interact=False):
        task = wait_for(lambda: find(client, "user-tasks", processInstanceKey=instance,
                                     elementId=element, state="CREATED"), element)[0]
        key = task["userTaskKey"]
        if interact:
            print(f"Tasklist review ready at {client.base.removesuffix('/v2')}/tasklist/{key}", flush=True)
        else:
            client.post(f"/user-tasks/{key}/completion", {"variables": variables})
        return key

    key, product = submit("certified")
    complete_at(client, key, "End_ProductPublished")
    assert scope(client, key)["certificationResult"] == "valid"
    assert stored(product)["organicBadge"] is True
    record("Valid organic certificate and published listing", key, product,
           certificationResult="valid", published=True)
    inventory_key = instance_key(client, product, INVENTORY)
    complete_at(client, inventory_key, "End_InventoryRecordInitialised")
    assert scope(client, inventory_key)["availability"] == "available"
    assert stored(product)["inventoryInitialised"] is True
    record("Publication started Inventory and evaluated the DMN", inventory_key, product,
           availability="available")

    key, correction = submit("correction", description=None, organicClaimed=False)
    complete_at(client, key, "Task_RequestCorrection")
    assert "Description is required" in scope(client, key)["validationMessage"]
    assert stored(correction) is None
    publish("brfn.product.corrected", correction, {"submissionId": correction,
                                                 "description": base["description"]})
    complete_at(client, key, "End_ProductPublished")
    visits = find(client, "element-instances", processInstanceKey=key,
                  elementId="Task_ValidateDetails", state="COMPLETED")
    assert len(visits) == 2 and stored(correction)["organicBadge"] is False
    record("Invalid submission, matching correction and revalidation", key, correction,
           validationVisits=len(visits))

    key = stock_event("brfn.inventory.customer-order", product, orderQuantity=3)
    complete_at(client, key, "End_ProductStillAvailable")
    assert stored(product)["stockQuantity"] == 7 and stored(product)["available"] is True
    record("Purchase event leaves stock available", key, product, stockQuantity=7, available=True)

    key = stock_event("brfn.inventory.customer-order", product, orderQuantity=7)
    complete_at(client, key, "End_ProductOutOfStock")
    assert stored(product)["stockQuantity"] == 0 and stored(product)["available"] is False
    assert scope(client, key)["zeroStockNotified"] is True
    record("Zero stock hides listing and publishes producer notice", key, product,
           stockQuantity=0, available=False)

    season = {"seasonalStartDate": base["availableStart"], "seasonalEndDate": base["availableEnd"]}
    key = stock_event("brfn.inventory.restock-started", product, restockAmount=5, **season)
    complete_at(client, key, "End_ProductAvailable")
    assert stored(product)["stockQuantity"] == 5 and stored(product)["available"] is True
    record("In-season replenishment restores availability", key, product, stockQuantity=5, available=True)

    key = stock_event("brfn.inventory.restock-started", product, restockQuantity=2,
                      seasonalStartDate=(today - timedelta(days=14)).isoformat(),
                      seasonalEndDate=(today - timedelta(days=7)).isoformat())
    complete_at(client, key, "End_SeasonalProductArchived")
    assert stored(product)["stockQuantity"] == 7 and stored(product)["available"] is False
    record("Out-of-season replenishment stays unavailable", key, product, stockQuantity=7, available=False)

    key, expired = submit("expired", description=None, correctionTimeout="PT2S")
    complete_at(client, key, "Catch_CorrectionExpired")
    complete_at(client, key, "End_ListingRejected")
    assert scope(client, key)["rejected"] is True and stored(expired) is None
    record("Correction expiration rejects unpublished listing", key, expired, published=False)

    # Force a real SQLite write failure for one synthetic product. The
    # transaction must roll back before the BPMN investigation and notice.
    trigger = run_id.replace("-", "_") + "_reject_update"
    with closing(sqlite3.connect(catalogue)) as db, db:
        db.execute(f"CREATE TRIGGER {trigger} BEFORE UPDATE ON products "
                   f"WHEN NEW.product_id = '{product}' "
                   "BEGIN SELECT RAISE(ABORT, 'Sprint 3 test write failure'); END")
    try:
        previous = stored(product)
        key = stock_event("brfn.inventory.restock-started", product, restockQuantity=1, **season)
        complete_at(client, key, "Boundary_StockRecordUpdateFailed")
        task = complete_ui_task(key, "Task_InvestigateInventoryError",
                                {"resolution": "escalated", "adminNotes": "Synthetic persistence failure."})
        complete_at(client, key, "End_InventoryErrorHandled")
        state = scope(client, key)
        assert state["inventoryFailureNotified"] is True and state["inventoryFailureMessageKey"].isdigit()
        assert stored(product) == previous
        record("Database rollback, Inventory investigation and producer notice", key, product,
               stockQuantity=previous["stockQuantity"], available=previous["available"],
               taskKey=task, messageKey=state["inventoryFailureMessageKey"])
    finally:
        with closing(sqlite3.connect(catalogue)) as db, db:
            db.execute(f"DROP TRIGGER {trigger}")

    key, incident = submit("incident", simulatedCertification="unsupported-test-scenario",
                           certificationTimeout="PT2H")

    def certification_incident():
        children = find(client, "process-instances", parentProcessInstanceKey=key)
        return next((child["processInstanceKey"] for child in children if child["hasIncident"]), None)

    child = wait_for(certification_incident, "the expected certification worker technical incident")
    assert stored(incident) is None
    record("Expected technical incident after job retries", child, incident,
           incident=True, validationParentKey=key)

    key, review = submit("review", simulatedCertification="error")
    complete_at(client, key, "Task_ReviewCertification", "ACTIVE")
    attempts = find(client, "element-instances", processInstanceKey=key,
                    elementId="Boundary_CertificationUnavailable", state="COMPLETED")
    assert len(attempts) == 3 and scope(client, key)["certificationFailures"] == 3
    assert stored(review) is None
    task = complete_ui_task(key, "Task_ReviewCertification",
                            {"reviewApproved": False, "certRevNotes": "Synthetic boundary test."}, ui_review)
    if ui_review:
        # Leave the form for Tasklist so UI submission can be captured.
        record("Three handled certification errors reached manual review", key, review,
               attempts=3, taskKey=task, awaitingTasklist=True)
    else:
        complete_at(client, key, "Task_RequestCorrection")
        assert stored(review) is None and scope(client, key)["reviewApproved"] is False
        record("Three handled certification errors and review requested correction", key, review,
               attempts=3, taskKey=task)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", default="http://127.0.0.1:18180")
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ui-review", action="store_true")
    args = parser.parse_args()
    if urlparse(args.engine).hostname not in ("localhost", "127.0.0.1", "::1"):
        parser.error("Use a local Camunda engine for these synthetic scenarios.")
    if not args.db.is_file():
        parser.error("Use the same local catalogue database as both workers.")
    with urlopen(args.engine.rstrip("/") + "/v2/topology", timeout=5) as response:
        topology = json.load(response)
    checked = run(CamundaClient(args.engine), args.db, args.ui_review)
    args.output.write_text(json.dumps({"gatewayVersion": topology["gatewayVersion"],
                                      "checks": checked}, indent=2) + "\n")
