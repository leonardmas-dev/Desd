"""Use Case 1 job workers and external-producer message commands (Python stdlib)."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timezone
import json
import logging
import math
import os
from pathlib import Path
import sqlite3
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
import uuid
from db import get_connection

LOG = logging.getLogger(__name__)
JOB_TYPES = (
    "validate-product-details", "verify-organic-cert", "publish-product",
    "request-product-correction", "notify-product-published",
    "send-product-submission", "send-corrected-details", "reject-expired-submission",
)
PRODUCT_FIELDS = (
    "productId", "productName", "description", "productCategory", "productPrice",
    "stockQuantity", "availableStart", "availableEnd", "productOrigin",
    "productAllergen", "organicClaimed", "organicCertNum", "harvestDate", "bestBeforeDate",
    "seasonalStartDate", "seasonalEndDate", "hygieneConfirmed", "producerId",
)
TEST_FIELDS = ("simulatedCertification", "certificationTimeout", "certificationRetrySeconds",
               "correctionTimeout")


class ApiError(Exception):
    def __init__(self, status, path):
        self.status = status
        super().__init__(f"HTTP {status} at {path}")


class BusinessError(Exception):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def post_json(url, payload, headers=None, timeout=40):
    request = Request(url, data=json.dumps(payload).encode(), method="POST",
                      headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urlopen(request, timeout=timeout) as response:
            body = response.read()
            return json.loads(body) if body else {}
    except HTTPError as error:
        error.close()
        raise ApiError(error.code, urlparse(url).path) from error


class TokenProvider:
    """Use an existing bearer token, or refresh existing OAuth client credentials."""

    def __init__(self):
        self.token = os.environ.get("CAMUNDA_BEARER_TOKEN", "")
        self.expires = float("inf") if self.token else 0
        self.lock = threading.Lock()

    def get(self):
        with self.lock:
            if self.token and self.expires > time.time() + 30:
                return self.token
            client_id = os.environ.get("CAMUNDA_CLIENT_ID") or os.environ.get("ZEEBE_CLIENT_ID")
            client_secret = os.environ.get("CAMUNDA_CLIENT_SECRET") or os.environ.get("ZEEBE_CLIENT_SECRET")
            token_url = os.environ.get("CAMUNDA_TOKEN_URL") or (
                "https://login.cloud.camunda.io/oauth/token" if client_id and client_secret else ""
            )
            if not all((token_url, client_id, client_secret)):
                return ""
            if urlparse(token_url).scheme != "https":
                raise ValueError("CAMUNDA_TOKEN_URL must use HTTPS")
            data = post_json(token_url, {
                "grant_type": "client_credentials",
                "client_id": client_id,
                "client_secret": client_secret,
                "audience": os.environ.get("CAMUNDA_TOKEN_AUDIENCE", "zeebe.camunda.io"),
            })
            self.token = data["access_token"]
            self.expires = time.time() + data.get("expires_in", 300)
            return self.token


class CamundaClient:
    def __init__(self, base_url, token_provider=None):
        self.base = base_url.rstrip("/")
        if not self.base.endswith("/v2"):
            self.base += "/v2"
        parsed = urlparse(self.base)
        self.local = parsed.hostname in ("localhost", "127.0.0.1", "::1")
        if parsed.scheme != "https" and not self.local:
            raise ValueError("The cluster API must use HTTPS")
        self.tokens = token_provider or TokenProvider()
        self.tenant = os.environ.get("CAMUNDA_TENANT_ID", "")

    def post(self, path, payload):
        token = self.tokens.get()
        if not token and not self.local:
            raise ValueError("Configure an existing Camunda bearer token or OAuth client")
        headers = {"Authorization": "Bearer " + token} if token else {}
        return post_json(self.base + path, payload, headers)

    def activate(self, job_type, maximum):
        payload = {"type": job_type, "worker": "brfn-validation", "timeout": 60000,
                   "maxJobsToActivate": maximum, "requestTimeout": -1}
        if self.tenant:
            payload["tenantIds"] = [self.tenant]
        return self.post("/jobs/activation", payload).get("jobs", [])

    def complete(self, job, variables):
        return self.post(f"/jobs/{job['jobKey']}/completion", {"variables": variables})

    def throw(self, job, error):
        return self.post(f"/jobs/{job['jobKey']}/error", {
            "errorCode": error.code, "errorMessage": str(error)})

    def fail(self, job, error):
        return self.post(f"/jobs/{job['jobKey']}/failure", {
            "retries": max(0, job.get("retries", 1) - 1),
            "errorMessage": str(error), "retryBackOff": 1000})

    def publish(self, name, correlation, variables, message_id):
        payload = {"name": name, "correlationKey": correlation, "variables": variables,
                   "messageId": message_id, "timeToLive": 300000}
        if self.tenant:
            payload["tenantId"] = self.tenant
        try:
            return self.post("/messages/publication", payload)
        except ApiError as error:
            # Camunda returns a conflict for an already buffered message ID.
            # A retried send job has already completed its delivery in this case.
            if error.status != 409:
                raise


def normalise_product_dates(values):
    """Accept both team date contracts without silently choosing conflicting data."""
    normalised = dict(values)
    errors = []
    for original, seasonal in (("availableStart", "seasonalStartDate"),
                               ("availableEnd", "seasonalEndDate")):
        old_value, new_value = values.get(original), values.get(seasonal)
        old_present, new_present = old_value not in (None, ""), new_value not in (None, "")
        if old_present and new_present and old_value != new_value:
            errors.append(f"{original} and {seasonal} must describe the same date.")
        chosen = old_value if old_present else new_value
        if original in values or seasonal in values:
            normalised[original] = chosen
            normalised[seasonal] = chosen
    return normalised, errors


def validate_product(values):
    """Use the shared form keys; keep policy independent of UI field validation."""
    values, errors = normalise_product_dates(values)
    for key, label in (
        ("productId", "Product ID"), ("productName", "Product name"),
        ("description", "Description"), ("productCategory", "Category"),
        ("productOrigin", "Farm origin"),
    ):
        if not isinstance(values.get(key), str) or not values[key].strip():
            errors.append(f"{label} is required.")
    price = values.get("productPrice")
    if type(price) not in (int, float) or not math.isfinite(price) or price < 0:
        errors.append("Price must be a non-negative number.")
    quantity = values.get("stockQuantity")
    if (type(quantity) not in (int, float) or not math.isfinite(quantity)
            or quantity <= 0 or quantity != int(quantity)):
        errors.append("Initial quantity must be a positive whole number.")
    dates = {}
    for key, required in (("availableStart", True), ("availableEnd", True),
                          ("harvestDate", False), ("bestBeforeDate", False)):
        value = values.get(key)
        if value in (None, "") and not required:
            continue
        try:
            if not isinstance(value, str):
                raise ValueError
            dates[key] = date.fromisoformat(value)
            if dates[key].isoformat() != value:
                raise ValueError
        except ValueError:
            errors.append(f"{key} must be a date in YYYY-MM-DD format.")
    if ("availableStart" in dates and "availableEnd" in dates
            and dates["availableStart"] > dates["availableEnd"]):
        errors.append("Availability end must not precede its start.")
    if ("harvestDate" in dates and "bestBeforeDate" in dates
            and dates["harvestDate"] > dates["bestBeforeDate"]):
        errors.append("Best-before date must not precede harvest date.")
    organic = values.get("organicClaimed")
    if type(organic) is not bool:
        errors.append("Organic claimed must be a Boolean.")
    if organic is True and (not isinstance(values.get("organicCertNum"), str)
                            or not values["organicCertNum"].strip()):
        errors.append("An organic certification number is required for an organic claim.")
    if values.get("hygieneConfirmed") is not None and type(values["hygieneConfirmed"]) is not bool:
        errors.append("The hygiene declaration must be a Boolean.")
    return {"validationPassed": not errors, "validationErrors": errors,
            "validationMessage": "\n".join(errors),
            "organicClaimed": organic if type(organic) is bool else None}


class Catalogue:
    """MySQL-backed catalogue (brfn_db.products) shared by Validation and Inventory."""

    def __init__(self, filename=None):
        self.filename = str(filename) if filename else None

    def publish(self, values, today=None):
        checked = validate_product(values)
        if values.get("validationPassed") is not True or not checked["validationPassed"]:
            raise BusinessError("VALIDATION_REQUIRED", "Publication requires validated product data")
        if values["organicClaimed"] and values.get("certificationResult") != "valid":
            raise BusinessError("CERTIFICATION_REQUIRED", "The organic claim has not been verified")

        values, _ = normalise_product_dates(values)
        today = today or date.today()
        available = (
            date.fromisoformat(values["availableStart"])
            <= today
            <= date.fromisoformat(values["availableEnd"])
        )
        catalogue_status = "ACTIVE" if available else "UNAVAILABLE_OFF_SEASON"
        organic_badge = bool(values["organicClaimed"])

        conn = get_connection()
        try:
            cur = conn.cursor(dictionary=True)

            # Resolve category_id by name; fall back to 'Other' if the form sends a placeholder
            cat_name = values.get("productCategory") or "Other"
            cur.execute(
                "SELECT category_id FROM categories WHERE category_name = %s",
                (cat_name,),
            )
            cat_row = cur.fetchone()
            if not cat_row:
                cur.execute("SELECT category_id FROM categories WHERE category_name = 'Other'")
                cat_row = cur.fetchone()
            category_id = cat_row["category_id"]

            # Default producer_id to seeded FARM-001 if missing from the form
            producer_id = values.get("producerId") or "FARM-001"

            cur.execute(
                """
                INSERT INTO products (
                    product_id, producer_id, category_id, product_name, description,
                    product_price, stock_quantity, available_start, available_end,
                    harvest_date, best_before_date, product_origin, product_allergen,
                    hygiene_confirmed, organic_claimed, organic_cert_num, organic_badge,
                    published, inventory_initialised, available, catalogue_status
                ) VALUES (
                    %s, %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    1, 0, %s, %s
                )
                ON DUPLICATE KEY UPDATE
                    category_id = VALUES(category_id),
                    product_name = VALUES(product_name),
                    description = VALUES(description),
                    product_price = VALUES(product_price),
                    stock_quantity = VALUES(stock_quantity),
                    available_start = VALUES(available_start),
                    available_end = VALUES(available_end),
                    harvest_date = VALUES(harvest_date),
                    best_before_date = VALUES(best_before_date),
                    product_origin = VALUES(product_origin),
                    product_allergen = VALUES(product_allergen),
                    hygiene_confirmed = VALUES(hygiene_confirmed),
                    organic_claimed = VALUES(organic_claimed),
                    organic_cert_num = VALUES(organic_cert_num),
                    organic_badge = VALUES(organic_badge),
                    published = 1,
                    available = VALUES(available),
                    catalogue_status = VALUES(catalogue_status)
                """,
                (
                    values["productId"],
                    producer_id,
                    category_id,
                    values["productName"],
                    values["description"],
                    float(values["productPrice"]),
                    int(values["stockQuantity"]),
                    values["availableStart"],
                    values["availableEnd"],
                    values.get("harvestDate") or None,
                    values.get("bestBeforeDate") or None,
                    values["productOrigin"],
                    values.get("productAllergen") or "None",
                    int(bool(values.get("hygieneConfirmed", True))),
                    int(bool(values["organicClaimed"])),
                    values.get("organicCertNum") or None,
                    int(organic_badge),
                    int(available),
                    catalogue_status,
                ),
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

        return {
            "published": True,
            "available": available,
            "organicBadge": organic_badge,
            "catalogueStatus": catalogue_status,
        }

class ValidationWorker:
    def __init__(self, client, verifier_url, catalogue, verifier_timeout=35):
        self.client = client
        self.verifier_url = verifier_url
        self.catalogue = catalogue
        self.verifier_timeout = verifier_timeout

    def verify(self, values):
        certificate = values.get("organicCertNum")
        if not isinstance(certificate, str) or not certificate.strip():
            return {"certificationResult": "invalid"}
        payload = {"certificateNumber": certificate, "farmOrigin": values.get("productOrigin")}
        # Scenario overrides are honoured only when the local mock is explicitly
        # started with --allow-scenarios. Absence never implies success.
        if values.get("simulatedCertification") is not None:
            payload["scenario"] = values["simulatedCertification"]
        try:
            response = post_json(self.verifier_url, payload, timeout=self.verifier_timeout)
        except ApiError as error:
            if error.status == 503:
                return {"certificationResult": "unavailable"}
            raise
        except (URLError, TimeoutError, ConnectionError):
            return {"certificationResult": "unavailable"}
        if response.get("errorCode") == "SERVICE_UNAVAILABLE":
            raise BusinessError("SERVICE_UNAVAILABLE", "Verification service unavailable")
        result = response.get("result")
        if result not in ("valid", "invalid", "unavailable"):
            # The parent default route requires review for an unrecognised result.
            result = "unexpected"
        return {"certificationResult": result}

    def handle(self, job):
        values = job["variables"]
        job_type = job["type"]
        if job_type in ("send-product-submission", "send-corrected-details"):
            submitting = job_type == "send-product-submission"
            correlation = (f"producer-{job['processInstanceKey']}" if submitting
                           else values["submissionId"])
            payload = {key: values.get(key) for key in PRODUCT_FIELDS}
            # The form uses availableStart/End. Send both partner aliases from
            # those fields so a correction replaces the dates together.
            payload.update(submissionId=correlation,
                           seasonalStartDate=values.get("availableStart"),
                           seasonalEndDate=values.get("availableEnd"))
            name = "brfn.product.submitted" if submitting else "brfn.product.corrected"
            self.client.publish(name, correlation, payload, f"{name}-{job['jobKey']}")
            return {"submissionId": correlation}
        if job_type == "validate-product-details":
            return validate_product(values)
        if job_type == "verify-organic-cert":
            return self.verify(values)
        if job_type == "publish-product":
            return self.catalogue.publish(values)
        if job_type == "request-product-correction":
            errors = values.get("validationErrors") or []
            if not errors and values.get("certificationResult") == "invalid":
                errors = ["Organic certification is invalid. Correct the certificate or explicitly "
                          "change the claim, then resubmit for validation."]
            if not errors:
                errors = ["Verification was unresolved or a retry was not approved. Review and correct the submission."]
            feedback = {"validationErrors": errors, "validationMessage": "\n".join(errors),
                        "correctionRequested": True}
            self.client.publish("brfn.product.correction-requested", values["submissionId"],
                                feedback, "correction-" + str(job["jobKey"]))
            return feedback
        if job_type == "reject-expired-submission":
            outcome = {"rejected": True, "published": False,
                       "validationMessage": "The correction deadline expired."}
            self.client.publish("brfn.product.rejected", values["submissionId"],
                                outcome, "rejected-" + str(job["jobKey"]))
            return outcome
        if job_type == "notify-product-published":
            if values.get("published") is not True:
                raise BusinessError("PUBLICATION_REQUIRED", "Notify only after successful publication")
            product, _ = normalise_product_dates(values)
            handoff = {key: product[key] for key in (
                "productId", "submissionId", "stockQuantity", "availableStart", "availableEnd")}
            handoff.update(productName=product.get("productName"),
                           producerId=product.get("producerId"),
                           seasonalStartDate=product["availableStart"],
                           seasonalEndDate=product["availableEnd"])
            self.client.publish("brfn.inventory.product-listed", product["productId"],
                                handoff, "inventory-listed-" + str(job["jobKey"]))
            self.client.publish("brfn.product.published", values["submissionId"],
                                {"productId": values["productId"], "published": True},
                                "published-" + str(job["jobKey"]))
            return {"publicationConfirmed": True}
        raise ValueError("Unsupported job type: " + job_type)

    def process(self, job):
        try:
            self.client.complete(job, self.handle(job))
        except BusinessError as error:
            self._finish(self.client.throw, job, error)
        except ApiError as error:
            if error.status in (404, 409):
                LOG.info("Job %s no longer active; parent may have cancelled it", job["jobKey"])
            else:
                self._finish(self.client.fail, job, error)
        except Exception as error:
            self._finish(self.client.fail, job, error)

    @staticmethod
    def _finish(command, job, error):
        try:
            command(job, error)
        except ApiError as finish_error:
            if finish_error.status not in (404, 409):
                LOG.error("Could not report job %s: %s", job["jobKey"], finish_error)
        except (URLError, TimeoutError, ConnectionError) as finish_error:
            LOG.warning("Could not report job %s; its activation lease will expire: %s",
                        job["jobKey"], finish_error)

    def run(self, concurrency=8):
        # A slow verification request must not prevent other retries/jobs from running.
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            pending = set()
            while True:
                pending = {future for future in pending if not future.done()}
                for job_type in JOB_TYPES:
                    free = concurrency - len(pending)
                    if free <= 0:
                        break
                    try:
                        jobs = self.client.activate(job_type, free)
                    except ApiError as error:
                        if error.status in (401, 403):
                            raise
                        LOG.warning("Activation failed: %s", error)
                        jobs = []
                    except (URLError, TimeoutError, ConnectionError) as error:
                        LOG.warning("Cluster temporarily unreachable: %s", error)
                        jobs = []
                    for job in jobs:
                        pending.add(pool.submit(self.process, job))
                time.sleep(0.25)


def producer_message(client, filename, correlation=None):
    """Publish whitelisted form fields; never overwrite Marketplace control state."""
    supplied = json.loads(Path(filename).read_text())
    correlation = correlation or str(uuid.uuid4())
    values = {key: supplied[key] for key in PRODUCT_FIELDS + TEST_FIELDS if key in supplied}
    values, _ = normalise_product_dates(values)
    values["submissionId"] = correlation
    name = "brfn.product.corrected" if supplied.get("submissionId") else "brfn.product.submitted"
    if supplied.get("submissionId") and supplied["submissionId"] != correlation:
        raise ValueError("Correction submissionId must match the supplied correlation key")
    # Identical corrections may be intentional new submissions. Give each CLI
    # submission its own event ID rather than deduplicating by product contents.
    client.publish(name, correlation, values, name + "-" + str(uuid.uuid4()))
    return correlation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("worker", "submit", "correct"))
    parser.add_argument("--file")
    parser.add_argument("--submission-id")
    args = parser.parse_args()
    client = CamundaClient(os.environ["CAMUNDA_REST_URL"])
    if args.command == "worker":
        worker = ValidationWorker(client, os.environ.get("CERTIFICATION_URL", "http://127.0.0.1:8090/verify"),
                                  Catalogue(os.environ.get("CATALOGUE_DB", "camunda/runtime/catalogue.sqlite3")))
        worker.run()
    else:
        if not args.file:
            parser.error("--file is required")
        data = json.loads(Path(args.file).read_text())
        if args.command == "correct":
            if not args.submission_id or data.get("submissionId") != args.submission_id:
                parser.error("A correction needs --submission-id and the same submissionId in the JSON")
        elif data.get("submissionId"):
            parser.error("Initial submission JSON must not contain submissionId")
        print(producer_message(client, args.file, args.submission_id))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    main()
