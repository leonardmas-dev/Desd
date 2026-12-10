import asyncio
import logging
import os
from datetime import date
from pathlib import Path
import mysql.connector
import sys
from pyzeebe import (
    ZeebeWorker,
    ZeebeClient,
    Job,
    JobController,
    create_camunda_cloud_channel,
    create_insecure_channel,
)
from pyzeebe.errors import BusinessError, MessageAlreadyExistsError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inventory_demo_worker import restock_details
from inventory_store import InventoryStore, refresh_availability

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("inventory-worker")

def get_zeebe_channel():
    """Connects to Camunda Cloud if credentials are set, otherwise falls back to local Zeebe."""
    client_id = os.getenv("ZEEBE_CLIENT_ID")
    client_secret = os.getenv("ZEEBE_CLIENT_SECRET")
    cluster_id = os.getenv("ZEEBE_CLUSTER_ID")
    region = os.getenv("ZEEBE_REGION", "bru-2")

    if client_id and client_secret and cluster_id:
        logger.info("Connecting to Camunda Cloud cluster: %s", cluster_id)
        return create_camunda_cloud_channel(
            client_id=client_id,
            client_secret=client_secret,
            cluster_id=cluster_id,
            region=region,
        )

    address = os.getenv("ZEEBE_ADDRESS", "localhost:26500")
    logger.info("Connecting to local Zeebe broker at: %s", address)
    return create_insecure_channel(grpc_address=address)


async def on_task_error(exception: Exception, job: Job, job_controller: JobController):
    """Throws a BPMN error for BusinessError, or fails the job for unexpected exceptions."""
    if isinstance(exception, BusinessError):
        logger.info("Sending BPMN error '%s' for job %s (%s)", exception.error_code, job.key, job.type)
        await job_controller.set_error_status(message=str(exception), error_code=exception.error_code)
        return

    logger.error("Unhandled error in job %s (%s): %s", job.key, job.type, exception)
    await job_controller.set_failure_status(f"Worker exception: {exception}")


def create_worker(channel, store) -> ZeebeWorker:
    tenant = os.getenv("CAMUNDA_TENANT_ID")
    worker = ZeebeWorker(channel, name="brfn-inventory-sprint3",
                         tenant_ids=[tenant] if tenant else None, exception_handler=on_task_error)
    client = ZeebeClient(channel)

    async def send_notice(job, name, variables):
        try:
            result = await client.publish_message(
                name=name, correlation_key=variables["productId"], variables=variables,
                time_to_live_in_milliseconds=300000, message_id=f"inventory-{job.key}", tenant_id=tenant)
            return str(result.key)
        except MessageAlreadyExistsError:
            # A retry can repeat a message already accepted by the broker.
            return None

    async def change_stock(job, product_id, change, error_code=None):
        try:
            return await asyncio.to_thread(store.apply, job.key, product_id, change, job.type)
        except (ValueError, mysql.connector.Error) as error:
            if error_code:
                raise BusinessError(error_code, str(error)) from error
            raise

    @worker.task(task_type="initialise-inventory", timeout_ms=60000)
    async def initialise_inventory(job: Job, **variables) -> dict:
        """Confirm the listing decision and initialise the existing published record."""
        def initialise(product):
            if variables["availability"] not in ("available", "unavailable"):
                raise ValueError("Expected the product availability DMN result")
            if not product.get("inventoryInitialised"):
                product["inventoryInitialised"] = True
                product["available"] = variables["availability"] == "available"
                product["catalogueStatus"] = ("ACTIVE" if product["available"]
                                                else "UNAVAILABLE_OFF_SEASON")
            return {"inventoryStatus": "initialised", "available": product["available"]}

        return await change_stock(job, variables["productId"], initialise)

    @worker.task(task_type="deduct-inventory", timeout_ms=60000)
    async def deduct_inventory(job: Job, **variables) -> dict:
        """Deduct only from the current in-season, available stock."""
        order_qty = variables.get("orderQuantity")

        def deduct(product):
            if (type(order_qty) is not int or order_qty <= 0
                    or not refresh_availability(product)["available"]
                    or product["stockQuantity"] < order_qty):
                raise ValueError("Order quantity exceeds available stock or is invalid")
            product["stockQuantity"] -= order_qty
            return refresh_availability(product)

        return await change_stock(job, variables["productId"], deduct, "INVENTORY_DEDUCTION_FAILED")

    @worker.task(task_type="unpublish-product")
    async def unpublish_product(job: Job, **variables) -> dict:
        """Report the visibility set in the same transaction as the last deduction."""
        product = await asyncio.to_thread(store.read, variables["productId"])
        return refresh_availability(product)

    @worker.task(task_type="check-restock-details")
    async def check_restock_details(job: Job, **variables) -> dict:
        """Check the stock amount and ordered seasonal dates before writing."""
        try:
            quantity, start, end = restock_details(variables)
        except (TypeError, ValueError):
            return {"validationPassed": False, "validationMessage":
                    "Enter a positive whole quantity and valid seasonal dates in order."}
        return {"validationPassed": True, "validationMessage": "",
                "restockQuantity": quantity, "seasonalStartDate": start, "seasonalEndDate": end}

    @worker.task(task_type="update-stock-record", timeout_ms=60000)
    async def update_stock_record(job: Job, **variables) -> dict:
        """Update stock, season and visibility together or leave the record untouched."""
        def update(product):
            quantity, start, end = restock_details(variables)
            product.update(stockQuantity=product["stockQuantity"] + quantity,
                           seasonalStartDate=start, seasonalEndDate=end,
                           availableStart=start, availableEnd=end)
            state = refresh_availability(product)
            today = date.today().isoformat()
            return {**state, "inSeason": start <= today <= end}

        return await change_stock(job, variables["productId"], update, "INVENTORY_UPDATE_FAILED")

    @worker.task(task_type="republish-product")
    async def republish_product(job: Job, **variables) -> dict:
        """Report whether replenished stock is visible for new orders."""
        product = await asyncio.to_thread(store.read, variables["productId"])
        return refresh_availability(product)

    @worker.task(task_type="notify-producer")
    async def notify_producer_zero_stock(job: Job, **variables) -> dict:
        product_id = variables["productId"]
        product = await asyncio.to_thread(store.read, product_id)
        if product["stockQuantity"] != 0:
            return {"zeroStockNotified": False}
        await send_notice(job, "brfn.inventory.zero-stock-notice",
                          {"productId": product_id, "stockQuantity": 0, "available": False})
        return {"zeroStockNotified": True}

    @worker.task(task_type="request-check-details")
    async def request_corrected_details(job: Job, **variables) -> dict:
        await send_notice(job, "brfn.inventory.restock-correction-requested",
                          {"productId": variables["productId"],
                           "validationMessage": variables["validationMessage"]})
        return {"correctionRequested": True}

    @worker.task(task_type="confirm-stock-update")
    async def confirm_stock_update(job: Job, **variables) -> dict:
        payload = {key: variables[key] for key in ("productId", "stockQuantity", "available")}
        await send_notice(job, "brfn.inventory.stock-update-confirmed", payload)
        return {"stockUpdateConfirmed": True}

    @worker.task(task_type="send-stock-update", timeout_ms=60000)
    async def send_stock_update(job: Job, **variables) -> dict:
        """Forward a producer's Tasklist restock submission to the Inventory process."""
        payload = {
            "productId": variables["productId"],
            "restockAmount": variables.get("restockAmount", variables.get("restockQuantity")),
            "seasonalStartDate": variables.get("seasonalStartDate"),
            "seasonalEndDate": variables.get("seasonalEndDate"),
        }
        await send_notice(job, "brfn.inventory.restock-started", payload)
        return {"stockUpdateSubmitted": True}

    @worker.task(task_type="notify-inventory-update-failure")
    async def notify_inventory_update_failure(job: Job, **variables) -> dict:
        message_key = await send_notice(job, "brfn.inventory.update-failed", {
            "productId": variables["productId"],
            "inventoryUpdateFailed": True,
            "message": "The stock change could not be saved. Review the update before trying again.",
        })
        return {"inventoryFailureNotified": True, "inventoryFailureMessageKey": message_key}

    return worker


async def main():
    channel = get_zeebe_channel()
    store = InventoryStore(os.getenv("CATALOGUE_DB", "camunda/runtime/catalogue.sqlite3"))
    worker = create_worker(channel, store)
    logger.info("Starting BRFN Inventory and notification workers")
    await worker.work()


if __name__ == "__main__":
    asyncio.run(main())