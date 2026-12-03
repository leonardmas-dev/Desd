# Task 1 to Task 2 integration contract

This contract covers Bristol Regional Food Network Use Case 1. The current Camunda processes validate submissions, verify claimed organic certification, publish listings and update inventory. The contract gives the future Orders component a way to consume availability and report a confirmed purchase. See [Trello Card 49](https://trello.com/c/UVHOI1er/49-document-task-1-to-task-2-integration-interfaces-and-event-contracts) and the [executable models](../models/).

## Running Task 1 interfaces

The registered Producer and the Marketplace exchange messages because they are separate BPMN participants. Within Validation, the Marketplace calls `Process_ExternalCertification` as a reusable child process. Publication hands off to Inventory through a message start event. Each Inventory request starts an independent execution while the SQLite catalogue retains the stock record between instances.

| Zeebe message | Correlation key | Sender and receiver | Variables |
| --- | --- | --- | --- |
| `brfn.product.submitted` | `submissionId` | Producer or submission adapter starts `Process_ProductValidation` | `submissionId` and the listing fields below |
| `brfn.product.correction-requested` | `submissionId` | Validation to Producer's correction catch | `validationErrors` array, `validationMessage` string, `correctionRequested` Boolean |
| `brfn.product.corrected` | `submissionId` | Producer to the waiting Validation instance | Same `submissionId` and resubmitted listing fields |
| `brfn.product.published` | `submissionId` | Validation to Producer on publication | `productId`, `published: true` |
| `brfn.product.rejected` | `submissionId` | Validation to Producer after the correction deadline | `rejected: true`, `published: false`, `validationMessage` |
| `brfn.inventory.product-listed` | `productId` | Validation starts Inventory after catalogue publication | `productId`, `submissionId`, `productName`, `producerId` if available, `stockQuantity`, `availableStart`, `availableEnd`, mirrored `seasonalStartDate` and `seasonalEndDate` |
| `brfn.inventory.customer-order` | `productId` | Purchase event starts Inventory deduction | `productId`, positive integer `orderQuantity` |
| `brfn.inventory.restock-started` | `productId` | Producer adapter starts Inventory restock | `productId`, positive integer `restockQuantity` (form alias `restockAmount`), `seasonalStartDate`, `seasonalEndDate` |
| `brfn.inventory.zero-stock-notice` | `productId` | Inventory publishes producer notice | `productId`, `stockQuantity: 0`, `available: false` |
| `brfn.inventory.restock-correction-requested` | `productId` | Inventory publishes restock error feedback | `productId`, `validationMessage` |
| `brfn.inventory.stock-update-confirmed` | `productId` | Inventory publishes in-season restock confirmation | `productId`, `stockQuantity`, `available` |
| `brfn.inventory.update-failed` | `productId` | Inventory publishes a producer notice after staff investigate a failed write | `productId`, `inventoryUpdateFailed: true`, `message` |

Use the same key in the message envelope and its corresponding variable. A start event uses the key to correlate and buffer the initial message. The ID in the JSON is also needed as a workflow variable for downstream tasks. A waiting catch event compares the incoming key with its subscription expression. Validation subscribes using `= submissionId`. The Inventory Producer model uses `= productId`, and its current deployment exercises notices at the broker and starts restock through the event interface. Inventory's Producer collaboration is descriptive.

The wrappers publish to Camunda's `POST /v2/messages/publication` or equivalent Zeebe method. A positive TTL buffers a message while the receiving instance creates its subscription. The current workers use 300,000 ms and use the Zeebe job key to deduplicate repeated sends within that window. Task 2 should provide enduring idempotency for external events identified by `eventId` or an order-line ID. Supply business data through a server-side adapter that whitelists input, authorises the producer and maps trusted test and engine settings separately.

Example message envelope for an already published listing with ten units in stock.

```json
{
  "name": "brfn.inventory.customer-order",
  "correlationKey": "PROD-001",
  "messageId": "confirmed-order-line-017",
  "timeToLive": 300000,
  "variables": {
    "productId": "PROD-001",
    "orderQuantity": 3
  }
}
```

The verification worker calls the local simulated registry with `POST /verify`, sending `certificateNumber` and `farmOrigin`. It returns `certificationResult` as `valid`, `invalid` or `unavailable`. The explicit business error code is `SERVICE_UNAVAILABLE`. The Validation gateway permits only `valid` for a claimed organic listing. Staff can approve another attempt by setting `reviewApproved` to true. Products still waiting for a successful check stay unpublished. A technical job failure can exhaust job retries and produce an incident for Operations to investigate.

## Shared data

| Entity | Contract |
| --- | --- |
| Producer | Text `producerId` is the stable partner identifier when available. For Task 2, derive it from the authenticated producer account. Keep contact and other account data behind the producer interface. |
| Product listing input | Text `productId`, `productName`, `description`, `productCategory`, `productOrigin`. Numeric `productPrice` is non-negative. Initial `stockQuantity` is a positive whole number. `availableStart` and `availableEnd` are inclusive ISO dates in chronological order. `organicClaimed` is a JSON Boolean and a true value requires the text `organicCertNum`. |
| Additional declarations | `harvestDate`, `bestBeforeDate`, `productAllergen` and Boolean `hygieneConfirmed` carry producer declarations when supplied. The hygiene control comes from Card 40. |
| Availability | `productId`, non-negative integer `stockQuantity`, start/end dates, Boolean `available`, `catalogueStatus` in `ACTIVE`, `UNAVAILABLE_OUT_OF_STOCK` or `UNAVAILABLE_OFF_SEASON`. `published` records a listing outcome. `available` expresses whether it can accept new orders. |
| Listing workflow | `submissionId` identifies a single submission and its correction loop. The worker validates both date naming conventions and rejects contradictory values. When changing dates over the message interface, resubmit the complete date pair or mirror both alias pairs. |

Inventory writes the stock quantity, date bounds and availability in the same catalogue transaction. It reads the current quantity from the catalogue when deducting stock. The quantity sent by a future Orders client is the requested change. Orders should use a current availability read for display and handle a failed deduction when stock changes concurrently.

## Proposed Task 2 REST interfaces

These routes define the integration target for Task 2. The current prototype exposes the Camunda messaging interface and the simulated certification endpoint.

| Proposed endpoint | Behaviour |
| --- | --- |
| `POST /api/v1/listing-submissions` | Product Validation accepts an authorised producer submission, returns HTTP 202 with a `submissionId`, and starts Validation through `brfn.product.submitted`. |
| `POST /api/v1/listing-submissions/{submissionId}/corrections` | Product Validation accepts replacement listing data from the same producer for an open correction, returns HTTP 202 and sends `brfn.product.corrected`. Return a conflict if the correction window has closed. |
| `GET /api/v1/products/{productId}/availability` | Inventory returns the current stock and seasonal availability state to Orders, including the current-date check. |
| `POST /api/v1/inventory/{productId}/restocks` | Inventory accepts an authorised restock with quantity and dates and returns HTTP 202. Outcome is delivered through the relevant Inventory notice. |
| `POST /internal/v1/inventory/purchase-events` | The Orders adapter supplies a confirmed order-line identifier, product ID and quantity. Map it to `brfn.inventory.customer-order` and expose the deduction outcome to Orders so a stale availability check can be resolved. |

The listed-product event always follows successful catalogue publication. Order and restock events belong to the transport contract at the edge of this case. The separate Case 2 checkout and payment workflow and the Case 3 recall workflow belong to their respective designs.

## Verification

The [Sprint 3 setup instructions](../camunda/README.md#sprint-3-integrated-deployment) and [test evidence](../camunda/tests/evidence/sprint3/) cover the current branch handoff. The live team environment needs the same resource versions and worker settings for its demonstration.


Made by Ahmed and Yaseen.