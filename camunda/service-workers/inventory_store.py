"""Inventory updates stored in the shared MySQL brfn_db database."""

from datetime import date
import json

from db import get_connection


def _date_to_iso(value):
    if value is None:
        return None
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


class InventoryStore:
    def __init__(self, path=None):
        # Kept optional `path` parameter so existing worker startup calls stay compatible.
        self.path = path

    @staticmethod
    def load_product(cur, product_id, for_update=False):
        lock = " FOR UPDATE" if for_update else ""
        cur.execute(
            f"""
            SELECT product_id, producer_id, product_name, stock_quantity,
                   available_start, available_end, published,
                   inventory_initialised, available, catalogue_status
            FROM products
            WHERE product_id = %s{lock}
            """,
            (product_id,),
        )
        row = cur.fetchone()
        if row is None:
            raise ValueError("Inventory requires a product previously published by Validation")

        start = _date_to_iso(row["available_start"])
        end = _date_to_iso(row["available_end"])
        return {
            "productId": row["product_id"],
            "producerId": row["producer_id"],
            "productName": row["product_name"],
            "stockQuantity": int(row["stock_quantity"]),
            "availableStart": start,
            "availableEnd": end,
            "seasonalStartDate": start,
            "seasonalEndDate": end,
            "published": bool(row["published"]),
            "inventoryInitialised": bool(row["inventory_initialised"]),
            "available": bool(row["available"]),
            "catalogueStatus": row["catalogue_status"],
        }

    def read(self, product_id):
        conn = get_connection()
        try:
            cur = conn.cursor(dictionary=True)
            return self.load_product(cur, product_id)
        finally:
            conn.close()

    def apply(self, key, product_id, change, job_type="inventory-update"):
        # Save the stock update, audit trail, and job result in one transaction.
        # A retried Zeebe job returns the recorded result instead of changing stock twice.
        conn = get_connection()
        try:
            cur = conn.cursor(dictionary=True)
            cur.execute(
                "SELECT result_json FROM processed_zeebe_jobs WHERE job_key = %s",
                (str(key),),
            )
            previous = cur.fetchone()
            if previous:
                val = previous["result_json"]
                return json.loads(val) if isinstance(val, str) else val

            product = self.load_product(cur, product_id, for_update=True)
            old_stock = product["stockQuantity"]

            result = change(product)

            cur.execute(
                """
                UPDATE products
                SET stock_quantity = %s,
                    available_start = %s,
                    available_end = %s,
                    inventory_initialised = %s,
                    available = %s,
                    catalogue_status = %s
                WHERE product_id = %s
                """,
                (
                    int(product["stockQuantity"]),
                    product["availableStart"],
                    product["availableEnd"],
                    int(bool(product.get("inventoryInitialised", False))),
                    int(bool(product["available"])),
                    product["catalogueStatus"],
                    product_id,
                ),
            )

            # Log to stock_movements (verify these 3 ENUM labels match database/schema.sql)
            delta = int(product["stockQuantity"]) - old_stock
            if job_type == "initialise-inventory":
                movement_type = "INITIAL_LISTING"
                qty_change = int(product["stockQuantity"])
            elif delta < 0:
                movement_type = "CUSTOMER_ORDER"
                qty_change = delta
            elif delta > 0:
                movement_type = "PRODUCER_RESTOCK"
                qty_change = delta
            else:
                movement_type = None
                qty_change = 0

            if movement_type:
                cur.execute(
                    """
                    INSERT INTO stock_movements
                        (product_id, movement_type, quantity_change, resulting_stock, reference_id, zeebe_job_key)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        product_id,
                        movement_type,
                        qty_change,
                        int(product["stockQuantity"]),
                        job_type,
                        str(key),
                    ),
                )

            cur.execute(
                """
                INSERT INTO processed_zeebe_jobs (job_key, job_type, product_id, result_json)
                VALUES (%s, %s, %s, %s)
                """,
                (str(key), job_type, product_id, json.dumps(result)),
            )
            conn.commit()
            return result
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def refresh_availability(product):
    today = date.today().isoformat()
    in_season = product["availableStart"] <= today <= product["availableEnd"]
    if not in_season:
        status = "UNAVAILABLE_OFF_SEASON"
    elif product["stockQuantity"] == 0:
        status = "UNAVAILABLE_OUT_OF_STOCK"
    else:
        status = "ACTIVE"
    product.update(available=status == "ACTIVE", catalogueStatus=status)
    return {key: product[key] for key in ("stockQuantity", "available", "catalogueStatus")}