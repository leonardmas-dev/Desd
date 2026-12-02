"""Inventory updates to the same local catalogue used by Validation."""

from contextlib import closing
from datetime import date
import json
import sqlite3

from validation_worker import Catalogue


class InventoryStore:
    def __init__(self, path):
        self.path = Catalogue(path).filename
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS inventory_jobs "
                       "(job_key TEXT PRIMARY KEY, result TEXT NOT NULL)")

    @staticmethod
    def load_product(db, product_id):
        row = db.execute("SELECT payload FROM products WHERE product_id = ?", (product_id,)).fetchone()
        if row is None:
            raise ValueError("Inventory requires a product previously published by Validation")
        return json.loads(row[0])

    def read(self, product_id):
        with closing(sqlite3.connect(self.path)) as db:
            return self.load_product(db, product_id)

    def apply(self, key, product_id, change):
        # Save the transition and its result together. A retried Zeebe job
        # returns the recorded result instead of changing stock twice.
        with closing(sqlite3.connect(self.path, timeout=15)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT result FROM inventory_jobs WHERE job_key = ?",
                                  (str(key),)).fetchone()
            if previous:
                return json.loads(previous[0])
            product = self.load_product(db, product_id)
            result = change(product)
            db.execute("UPDATE products SET payload = ? WHERE product_id = ?",
                       (json.dumps(product), product_id))
            db.execute("INSERT INTO inventory_jobs VALUES (?, ?)", (str(key), json.dumps(result)))
            return result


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
