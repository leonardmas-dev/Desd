# Traceability Summary: i* Models, Strategic BPMN, Operational BPMNs, and Live Code

## 1. Overview
This document checks that all our project models and live code match each other. It covers **Use Case 1 (Product Listing and Stock Management)** and shows how we also included key parts of **Use Case 2 (Customer Orders)** and **Use Case 3 (Food Safety and Traceability)**:

1. **i* Strategic Dependency (SD) Model** (`SD-01` to `SD-19`)
2. **i* Strategic Rationale (SR) Model** (`SR_Marketplace` / `BRFN Platform` goals, tasks, and quality goals)
3. **Strategic BPMN Model** (`Task_Listings`, `Task_Catalogue`, `Task_Inventory`)
4. **Operational BPMN Models** (`validation.bpmn`, `certification-verification.bpmn`, and `inventory.bpmn`)
5. **Live Python Workers** (`camunda/service-workers/` using `pyzeebe` and a shared SQLite database `camunda/runtime/catalogue.sqlite3`)

---

## 2. Actors and Swimlanes
Every actor in the i* models matches a pool or lane in our BPMN diagrams and has a clear role in the live system:

| i* Actor (SD / SR) | Strategic BPMN | Operational BPMN Pools & Lanes | Live System Role |
| :--- | :--- | :--- | :--- |
| **BRFN Platform** (`SR_Marketplace`: *Marketplace System*) | BRFN Platform Pool (`Task_Listings`, `Task_Catalogue`, `Task_Inventory`) | `validation.bpmn` (`Pool_Marketplace`), `certification-verification.bpmn` (`Pool_CertificationAdapter`), `inventory.bpmn` (`Pool_BRFNPlatform` → `Lane_InventoryManagement`) | Python workers (`validation_worker.py`, `inventory_worker.py`), DMN (`product_availability`), and `Process_ExternalCertification` |
| **Producer** | Producer Pool | `validation.bpmn` (`Pool_Producer`: `Process_ProducerSubmission`), `inventory.bpmn` (`Pool_Producer`: `Process_ProducerStockUpdate`) | Submits new products (`SubmitProductDetails`), fixes mistakes (`CorrectProductDetails`), updates stock (`ProducerRestockForm`), and gets alerts |
| **Customer** | Customer Pool | `inventory.bpmn` (`Pool_Customer`) | Places orders (`brfn.inventory.customer-order`) and sees accurate stock and product info (`SD-16`, `SD-17`, `SD-18`) |
| **Marketplace Admin** | Admin Review Lane | `validation.bpmn` (`Task_ReviewCertification` for `marketplace-reviewers`), `inventory.bpmn` (`Pool_BRFNPlatform` → `Lane_MarketplaceAdmin`: `Task_InvestigateInventoryError`) | Reviews failed organic checks (`ManualCertificationReview`) and fixes stock errors (`InvestigateInventoryError`) |
| **External Organic Certification Verification Service** | External Certification Service | `certification-verification.bpmn` (`Pool_ExternalCertification`) | Checks organic certificates (`verify-organic-cert`) through `Process_ExternalCertification` |

---

## 3. i* SR and SD Models to Operational BPMNs

### 3.1 SR Goals, Tasks, and Quality Goals (`SR_Marketplace`)
| SR ID | Type | SR Name | SD Links | BPMN Match |
| :--- | :--- | :--- | :--- | :--- |
| **G_Main** | Goal | *Products listed accurately and available* | `SD-01`, `SD-05`, `SD-11`, `SD-17` | Strategic `Task_Listings`, `Task_Catalogue`, `Task_Inventory`; End events `End_ProductPublished` (`validation.bpmn`), `End_InventoryRecordInitialised`, and `End_ProductAvailable` (`inventory.bpmn`) |
| **T_Manage** | Task | *Manage product listing and availability* | `SD-01`, `SD-05`, `SD-11`, `SD-17` | Full flow across `Process_ProductValidation`, `Process_ExternalCertification`, and `Process_InventoryManagement` |
| **G_Details** | Goal | *Product details validated* | `SD-02`, `SD-03`, `SD-04`, `SD-05`, `SD-16` | `validation.bpmn`: `Task_ValidateDetails`, `Gateway_DetailsValid`, `Task_RequestCorrection`; `inventory.bpmn`: `Task_CheckRestockDetails`, `Gateway_RestockDetailsValid` |
| **T_Check** | Task | *Validate details and request corrections when invalid* | `SD-02`, `SD-03`, `SD-04` | `validation.bpmn`: `Task_ValidateDetails` (`validate-product-details`) → `Task_RequestCorrection` (`request-product-correction`) → `Catch_CorrectedDetails` (`brfn.product.corrected`) |
| **G_Cert** | Goal | *Certification verified when claimed* | `SD-06`, `SD-07`, `SD-08`, `SD-10` | `validation.bpmn`: `Gateway_OrganicClaim` → `Task_VerifyCertification` (`Process_ExternalCertification`) → `Gateway_CertificationResult` |
| **T_Verify** | Task | *Check claimed certification with external or simulated service* | `SD-06`, `SD-07`, `SD-08`, `SD-10` | `certification-verification.bpmn`: `Task_ExternalCertificationCheck` (`verify-organic-cert`) with retries (`Catch_RetryDelay`) and manual review (`Task_ReviewCertification`) |
| **T_Publish** | Task | *Publish product after required checks* | `SD-01`, `SD-05`, `SD-10` | `validation.bpmn`: `Gateway_PublicationJoin` → `Task_PublishProduct` (`publish-product`) → `Task_NotifyPublished` (`notify-product-published`) |
| **G_Availability** | Goal | *Availability kept up to date* | `SD-11`, `SD-12`, `SD-13`, `SD-14`, `SD-15`, `SD-17` | `inventory.bpmn`: `Start_ProductListed` → `Activity_0s14gu1` (DMN `product_availability`) → `Task_InitialiseInventoryRecord` (`initialise-inventory`) + order and restock flows |
| **T_Inventory** | Task | *Maintain stock and seasonal availability* | `SD-11`, `SD-12`, `SD-13`, `SD-14`, `SD-15`, `SD-17` | `Process_InventoryManagement` (`initialise-inventory`, `deduct-inventory`, `update-stock-record`) |
| **T_Apply** | Task | *Apply producer quantity and availability updates* | `SD-11`, `SD-12` | `inventory.bpmn`: `Start_RestockRequested` (`brfn.inventory.restock-started`) → `Task_CheckRestockDetails` → `Task_UpdateStockRecord` (`update-stock-record`) |
| **T_Zero** | Task | *Make products unavailable when stock reaches zero* | `SD-13`, `SD-17` | `inventory.bpmn`: `Gateway_StockDepleted` (`=stockQuantity <= 0`) → `Task_UnpublishOutOfStockProduct` (`unpublish-product`) → `Task_NotifyProducerZeroStock` (`notify-producer`) |
| **T_Reopen** | Task | *Restore replenished stock within its availability period* | `SD-14`, `SD-17` | `inventory.bpmn`: `Gateway_SeasonalCheck` (`=inSeason = true`) → `Task_RepublishProduct` (`republish-product`) → `Task_ConfirmStockUpdate` (`confirm-stock-update`) |
| **Softgoal 1** | Quality | *Data quality* (`make` from `T_Check`, `help` from `T_Verify`) | `SD-02`, `SD-03`, `SD-04`, `SD-05`, `SD-16` | Protected by strict input checks (`validate-product-details`), fix loops, and safe database writes |
| **Softgoal 2** | Quality | *Customer trust* (`make` from `T_Verify`, `make` from `T_Publish`) | `SD-06`, `SD-10`, `SD-17`, `SD-18` | Protected by only showing organic labels after checks (`SD-10`) and hiding out-of-stock or off-season items |

### 3.2 All SD Dependencies (`SD-01` to `SD-19`)
| SD ID | Dependency Name | Who Depends on Whom | How It Works in BPMN & Code |
| :--- | :--- | :--- | :--- |
| **SD-01** | Product Successfully Listed | Producer → BRFN Platform | `validation.bpmn`: `Task_NotifyPublished` (`brfn.product.published`) → `Catch_Published` → `End_ProducerPublished` |
| **SD-02** | Complete Product Submission Data | BRFN Platform → Producer | `validation.bpmn`: `Task_SubmitDetails` (`SubmitProductDetails`) → `Task_SendSubmission` (`brfn.product.submitted`) |
| **SD-03** | Clear Validation Feedback | Producer → BRFN Platform | `validation.bpmn`: `Task_RequestCorrection` (`brfn.product.correction-requested` with `validationMessage` & `validationErrors`) |
| **SD-04** | Corrected Product Information | BRFN Platform → Producer | `validation.bpmn`: `Task_CorrectDetails` (`CorrectProductDetails`) → `Task_SendCorrections` (`brfn.product.corrected`) |
| **SD-05** | Accurate And Compliant Product Catalogue | Marketplace Admin → BRFN Platform | Shared SQLite `products` table (`Catalogue` in `validation_worker.py`) updated only after checks pass |
| **SD-06** | Organic Claim Checked | BRFN Platform → External Cert Service | `certification-verification.bpmn`: `Task_ExternalCertificationCheck` (`verify-organic-cert`) |
| **SD-07** | Certification Verification Result | BRFN Platform → External Cert Service | `certificationResult` (`valid`, `invalid`, `unavailable`) sent back to `Gateway_CertificationResult` |
| **SD-08** | Certification Details Submitted For Checking | External Cert Service → BRFN Platform | `organicClaimed` & `organicCertNum` checked in `Task_ValidateDetails` and sent to `Task_VerifyCertification` |
| **SD-09** | Unresolved Verification Case Reviewed | BRFN Platform → Marketplace Admin | `validation.bpmn`: `Task_ReviewCertification` (`ManualCertificationReview`) & `inventory.bpmn`: `Task_InvestigateInventoryError` (`InvestigateInventoryError`) |
| **SD-10** | Only Show Organic Status When Verified | Producer → BRFN Platform | `Gateway_OrganicClaim` (`= organicClaimed = true`) blocks publishing until `Gateway_CertificationResult` gets `= certificationResult = "valid"` |
| **SD-11** | Product Stock And Seasonal Availability Maintained | Producer → BRFN Platform | `Process_InventoryManagement` tracks stock counts and seasonal dates across orders and restocks |
| **SD-12** | Updated Quantity And Seasonal Dates | BRFN Platform → Producer | `inventory.bpmn`: `Task_UpdateQuantityAndAvailability` (`ProducerRestockForm`) → `Task_SendStockUpdate` (`brfn.inventory.restock-started`) |
| **SD-13** | Out Of Stock Products Made Unavailable | Producer → BRFN Platform | `inventory.bpmn`: `Task_UnpublishOutOfStockProduct` (`catalogueStatus = "UNAVAILABLE_OUT_OF_STOCK"`, `available = false`) |
| **SD-14** | Eligible Replenished Products Made Available Again | Producer → BRFN Platform | `inventory.bpmn`: `Task_RepublishProduct` (`catalogueStatus = "ACTIVE"`, `available = true` when in season) |
| **SD-15** | Reliable Inventory And Seasonal Status | Customer → BRFN Platform | `inventory_store.py`: `refresh_availability()` sets `ACTIVE`, `UNAVAILABLE_OUT_OF_STOCK`, or `UNAVAILABLE_OFF_SEASON` |
| **SD-16** | Accurate Product Information | Customer → BRFN Platform | Product details (`productName`, `description`, `productCategory`, `productPrice`, `productOrigin`) saved in `catalogue.sqlite3` |
| **SD-17** | Current Product Availability | Customer → BRFN Platform | `available` (`true`/`false`) and `stockQuantity` updated right away on every listing, order, and restock |
| **SD-18** | Trustworthy Food Safety And Provenance Information | Customer → BRFN Platform | `harvestDate`, `bestBeforeDate`, `productAllergen`, and `organicCertNum` saved in the database (supports Use Case 3) |
| **SD-19** | Easy To Use Product Management | Producer → BRFN Platform | Simple forms (`SubmitProductDetails`, `CorrectProductDetails`, `ProducerRestockForm`) and automatic alerts |

---

## 4. Matching Strategic BPMN, Operational BPMNs, and Live Code

### 4.1 How the Processes Connect
1. **Validation to Certification (`validation.bpmn` → `certification-verification.bpmn`):**
   * `Task_VerifyCertification` calls `Process_ExternalCertification`. It clears old results (`certificationResult = null`) before each check and catches `SERVICE_UNAVAILABLE` (`Boundary_CertificationUnavailable`) or timeouts (`Boundary_CertificationTimeout`, `PT30S`).
2. **Validation to Inventory (`validation.bpmn` → `inventory.bpmn`):**
   * `Task_PublishProduct` (`publish-product`) saves the approved product into `camunda/runtime/catalogue.sqlite3` (`products` table) and sends `brfn.inventory.product-listed`.
   * `Start_ProductListed` in `inventory.bpmn` receives that message, runs the `product_availability` DMN table (`Activity_0s14gu1`), and sets up the starting stock record (`initialise-inventory`) on the same SQLite row.

### 4.2 Operational BPMNs to Live Python Workers
| Operational BPMN | Task or Event Name & ID | Zeebe Job / Message / Error | What the Live Code Does |
| :--- | :--- | :--- | :--- |
| **validation.bpmn** | Validate product details (`Task_ValidateDetails`) | `validate-product-details` | Checks all required fields, types, and `organicClaimed`; returns `validationPassed`, `validationErrors`, `validationMessage` |
| **validation.bpmn** | Verify organic certification (`Task_VerifyCertification`) | Call Activity → `Process_ExternalCertification` (`verify-organic-cert`) | Calls the certification service; returns `valid`, `invalid`, or `unavailable` (or throws `SERVICE_UNAVAILABLE`) |
| **validation.bpmn** | Request product corrections (`Task_RequestCorrection`) | `request-product-correction` | Sends `brfn.product.correction-requested` (`submissionId`) back to the Producer |
| **validation.bpmn** | Reject listing and notify producer (`Task_RejectExpiredSubmission`) | `reject-expired-submission` | Runs if the Producer misses the `P1D` deadline (`Catch_CorrectionExpired`) and sends `brfn.product.rejected` |
| **validation.bpmn** | Publish validated product (`Task_PublishProduct`) | `publish-product` | Saves the product to `catalogue.sqlite3` and triggers inventory setup |
| **validation.bpmn** | Confirm product publication (`Task_NotifyPublished`) | `notify-product-published` | Sends `brfn.product.published` to finish `Process_ProducerSubmission` |
| **inventory.bpmn** | Check Product Availability (`Activity_0s14gu1`) | DMN `product_availability` (`resultVariable: availability`) | Checks if today's date is between `availableStart` and `availableEnd` |
| **inventory.bpmn** | Initialise Inventory Record (`Task_InitialiseInventoryRecord`) | `initialise-inventory` | Sets `inventoryInitialised = True`, `available`, and `catalogueStatus` (`ACTIVE` or `UNAVAILABLE_OFF_SEASON`) in SQLite |
| **inventory.bpmn** | Deduct Inventory (`Task_DeductInventory`) | `deduct-inventory` | Checks that the product is in season and has enough stock, then subtracts `orderQuantity` using `InventoryStore.apply` |
| **inventory.bpmn** | Stock Update Failed (`Boundary_StockDeductionFailed`) | Error `INVENTORY_DEDUCTION_FAILED` | Throws `BusinessError("INVENTORY_DEDUCTION_FAILED")` and sends the case to `Lane_MarketplaceAdmin` |
| **inventory.bpmn** | Make products unavailable... (`Task_UnpublishOutOfStockProduct`) | `unpublish-product` | Confirms `available = False` and `UNAVAILABLE_OUT_OF_STOCK` when `stockQuantity <= 0` |
| **inventory.bpmn** | Notify Producer of Zero Stock (`Task_NotifyProducerZeroStock`) | `notify-producer` → `brfn.inventory.zero-stock-notice` | Sends a single alert (`message_id="inventory-{job.key}"`) to the Producer |
| **inventory.bpmn** | Check Restock Details (`Task_CheckRestockDetails`) | `check-restock-details` | Uses `restock_details()` to check that `restockQuantity` is a positive whole number and `seasonalStartDate <= seasonalEndDate` |
| **inventory.bpmn** | Request Corrected Details (`Task_RequestCorrectedDetails`) | `request-check-details` → `brfn.inventory.restock-correction-requested` | Sends `validationMessage` back to the Producer (`Catch_StockCorrectionRequested`) |
| **inventory.bpmn** | Update Stock Record (`Task_UpdateStockRecord`) | `update-stock-record` | Adds `restockQuantity` and updates seasonal dates in SQLite |
| **inventory.bpmn** | Record Update Failed (`Boundary_StockRecordUpdateFailed`) | Error `INVENTORY_UPDATE_FAILED` | Throws `BusinessError("INVENTORY_UPDATE_FAILED")` and sends missing/bad updates to `Lane_MarketplaceAdmin` |
| **inventory.bpmn** | Restore Replenished Stock (`Task_RepublishProduct`) | `republish-product` | Sets `available = True` and `ACTIVE` if the product is within its seasonal dates (`=inSeason = true`) |
| **inventory.bpmn** | Confirm Stock Updated (`Task_ConfirmStockUpdate`) | `confirm-stock-update` → `brfn.inventory.stock-update-confirmed` | Sends a restock confirmation message to the Producer (`Catch_StockUpdateConfirmed`) |
| **inventory.bpmn** | Investigate Inventory Error (`Task_InvestigateInventoryError`) | User Task (`InvestigateInventoryError`) | Admin reviews the error in `Lane_MarketplaceAdmin` and enters `resolution` and `adminNotes` |
| **inventory.bpmn** | Notify Producer of Failed Stock Change (`Task_NotifyInventoryUpdateFailure`) | `notify-inventory-update-failure` → `brfn.inventory.update-failed` | Alerts the Producer (`inventoryUpdateFailed: True`) after the admin finishes reviewing the error |

---

## 5. How We Fulfil Use Case 1 and Support Use Cases 2 & 3

### 5.1 Use Case 1: Producer Product Listing and Inventory Management
Our system covers every step of Use Case 1:
* **Submitting & Checking Product Details:** A producer submits the product name, description, category, price, quantity, seasonal dates, farm origin, and optional food-safety info (`harvestDate`, `bestBeforeDate`, `productAllergen`, `organicClaimed`, `organicCertNum`) using `SubmitProductDetails` (`validation.bpmn`). `Task_ValidateDetails` checks for missing or wrong values and sends invalid entries back to the producer (`Task_RequestCorrection` / `CorrectProductDetails`).
* **Checking Organic Claims & Handling Service Errors:** If `organicClaimed` is `true`, `Task_VerifyCertification` runs `Process_ExternalCertification` (`verify-organic-cert`). Invalid certificates go back to the producer to fix (`F_CertInvalid`). If the external service is down (`SERVICE_UNAVAILABLE`) or times out (`PT30S`), the process waits and retries up to 3 times (`Catch_RetryDelay`) before sending the case to a human reviewer (`Task_ReviewCertification`).
* **Publishing, Zero-Stock Hiding & Restocking:** Approved products are published (`Task_PublishProduct`) and set up in `Process_InventoryManagement` (`Task_InitialiseInventoryRecord`). When stock hits zero (`Gateway_StockDepleted`), the product is hidden (`available = false`, `UNAVAILABLE_OUT_OF_STOCK`) and the producer is alerted (`notify-producer`). When the producer adds more stock (`Start_RestockRequested`), `Task_UpdateStockRecord` saves the new amount and dates, and `Gateway_SeasonalCheck` (`=inSeason = true`) makes the product available again (`Task_RepublishProduct`) only if it is in season.

### 5.2 Built-In Features from Use Case 2 (Customer Orders & Stock Updates)
Even though Use Case 2 focuses on multi-vendor checkout and payments, our live workers already handle the stock checks, order deductions, and error paths that Use Case 2 relies on:
* **Checking Stock Before Checkout:** `refresh_availability()` in `inventory_store.py` keeps `available` (`true`/`false`), `stockQuantity`, and `catalogueStatus` up to date in `catalogue.sqlite3`, so checkout can immediately check if enough stock is available.
* **Updating Stock After Payment:** `Start_CustomerOrderReceived` (`brfn.inventory.customer-order`) and `Task_DeductInventory` (`deduct-inventory`) subtract `orderQuantity` for each `productId` when an order is confirmed and alert the producer if stock hits zero.
* **Handling Out-of-Stock or Bad Orders:** If an order asks for more items than are in stock (or for an off-season item), `deduct-inventory` stops negative stock by throwing `BusinessError("INVENTORY_DEDUCTION_FAILED")`, sending the error to `Lane_MarketplaceAdmin` (`Task_InvestigateInventoryError`), and notifying the producer (`Task_NotifyInventoryUpdateFailure`).

### 5.3 Built-In Features from Use Case 3 (Food Safety & Customer Traceability)
Use Case 3 requires clear links between products, producers, allergens, and best-before dates, plus a fast way to take unsafe products off sale:
* **Saving Food-Safety & Producer Records:** `Task_ValidateDetails` (`validation.bpmn`) and `Catalogue` (`catalogue.sqlite3`) store `productId`, `productOrigin`, `harvestDate`, `bestBeforeDate`, `productAllergen`, and `organicCertNum` together with the producer's details. This gives the marketplace the exact records needed to trace undeclared allergens, wrong best-before dates, or contamination back to the producer.
* **Taking Products Off Sale & Keeping Logs:** The status controls in `inventory.bpmn` and `inventory_store.py` (`available: false` and `catalogueStatus`) can immediately block new orders (`deduct-inventory` rejects any order when `available` is `false`). At the same time, the `inventory_jobs` table (`job_key` log) and admin tasks (`InvestigateInventoryError` and `ManualCertificationReview`) keep a record of actions taken and messages sent.[cite: 1, 4, 5]