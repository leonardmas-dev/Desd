# Sprint 3 local Camunda evidence

The checks ran on **2 December 2026**, on local Camunda Run 8.9.28 with synthetic data, the Python workers, a simulated HTTP certificate registry and one shared SQLite test catalogue. Deployment `2251799813687781` produced version 2 of the four processes. [The machine-readable run](engine-results.json) contains eleven connected checks. The existing regression suite passed all 38 tests. See the [run instructions](../../../../camunda/README.md#sprint-3-integrated-deployment).

## Card 40 Tasklist forms

On the first local deployment I started the Producer process, completed submission task `2251799813685431` with an unknown test certificate and received a correction task. I entered the known test certificate and completed correction task `2251799813685741`. The process published the listing and initialised its Inventory record. I also completed manual review task `2251799813687161` with **Approve Retry** unchecked after three simulated service errors. The resulting Marketplace instance requested correction and stayed unpublished. The same form IDs, content and bindings were used by the final deployment.

- [Submission form](tasklist-submit.jpg)
- [Correction form](tasklist-correction.jpg)
- [Completed correction with feedback](tasklist-correction-feedback.jpg)
- [Manual certification review](tasklist-manual-review.jpg)

## Card 46 connected paths

| Check | Result | Operate screenshot |
| --- | --- | --- |
| Verified organic listing | Verification returned `valid`, publication completed, and the listed-product message started Inventory. | [Certified listing](operate-certified-listing.jpg) |
| Correction loop | Missing description generated feedback. The corrected message correlated to the same submission and both validation visits are in its history. | [Correction loop](operate-correction-loop.jpg) |
| Depletion and restock | Stock changed from 10 to 7 to 0. Zero stock changed the catalogue to unavailable and triggered a producer notice. A restock of 5 restored availability within the season. A later off-season update left the listing unavailable. | [Zero stock](operate-zero-stock.jpg) · [In-season restock](operate-restock.jpg) · [Off-season restock](operate-out-of-season.jpg) |

## Card 47 exception paths

| Check | Result | Operate screenshot |
| --- | --- | --- |
| Correction deadline | A two-second test deadline expired and the listing ended rejected. No matching catalogue entry was created. | [Timer expiry](operate-correction-expiry.jpg) |
| Certification error boundary | The registry sent the handled `SERVICE_UNAVAILABLE` error three times. The BPMN boundary led to manual review, and the review rejection requested correction. | [Certification error and review](operate-certification-review.jpg) |
| Inventory write failure | A temporary test trigger made SQLite reject the stock write. The transaction preserved quantity and visibility. After investigation, Camunda accepted the producer notice and returned message key `2251799813688506`. | [Inventory failure path](operate-inventory-write-error.jpg) |
| Technical incident | A separate test deliberately supplied an unsupported simulator scenario, which returned HTTP 400 and exhausted certification job retries. The screenshot captures an expected technical incident on the isolated engine. | [Incident in Operate](operate-technical-incident.jpg) |
