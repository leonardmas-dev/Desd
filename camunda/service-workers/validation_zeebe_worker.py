"""Run the Case 1 Validation and Certification jobs through PyZeebe."""

import asyncio
import logging
import os

from pyzeebe import Job, JobController, ZeebeWorker, create_camunda_cloud_channel, create_insecure_channel
from pyzeebe.errors import JobAlreadyDeactivatedError

from validation_worker import BusinessError, CamundaClient, Catalogue, JOB_TYPES, ValidationWorker

LOG = logging.getLogger(__name__)


async def report_error(error: Exception, job: Job, controller: JobController):
    try:
        if isinstance(error, BusinessError):
            await controller.set_error_status(message=str(error), error_code=error.code)
        else:
            LOG.warning("Job %s (%s) failed: %s", job.key, job.type, error)
            await controller.set_failure_status(str(error), retry_back_off_ms=1000)
    except JobAlreadyDeactivatedError:
        LOG.info("Job %s was already deactivated, for example by a BPMN timeout", job.key)


def register_jobs(worker, validation):
    async def handle(job: Job):
        # The shared business logic uses blocking HTTP and SQLite calls.
        # Keep Zeebe activation and other jobs responsive while those run.
        return await asyncio.to_thread(validation.handle, {
            "type": job.type,
            "jobKey": job.key,
            "processInstanceKey": job.process_instance_key,
            "variables": job.variables,
        })

    for job_type in JOB_TYPES:
        worker.task(task_type=job_type, timeout_ms=60000)(handle)


async def main():
    names = ("ZEEBE_CLIENT_ID", "ZEEBE_CLIENT_SECRET", "ZEEBE_CLUSTER_ID")
    cloud = [os.environ.get(name) for name in names]
    if any(cloud) and not all(cloud):
        raise ValueError("Set all three ZEEBE cloud settings or use a local gateway")
    if all(cloud):
        client_id, client_secret, cluster_id = cloud
        channel = create_camunda_cloud_channel(
            client_id=client_id, client_secret=client_secret, cluster_id=cluster_id,
            region=os.environ.get("ZEEBE_REGION", "bru-2"))
    else:
        channel = create_insecure_channel(grpc_address=os.environ.get("ZEEBE_ADDRESS", "localhost:26500"))
    tenant = os.environ.get("CAMUNDA_TENANT_ID")
    worker = ZeebeWorker(channel, name="brfn-validation-sprint3",
                         tenant_ids=[tenant] if tenant else None, exception_handler=report_error)
    validation = ValidationWorker(
        CamundaClient(os.environ["CAMUNDA_REST_URL"]),
        os.environ.get("CERTIFICATION_URL", "http://127.0.0.1:8090/verify"),
        Catalogue(os.environ.get("CATALOGUE_DB", "camunda/runtime/catalogue.sqlite3")),
    )
    register_jobs(worker, validation)
    LOG.info("Listening for %s", ", ".join(JOB_TYPES))
    await worker.work()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    asyncio.run(main())
