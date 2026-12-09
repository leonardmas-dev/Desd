# BRFN Database Setup (MySQL 8.0)

1. Open **MySQL Workbench 8.0** and connect to your local MySQL server.
2. Go to **File -> Open SQL Script...**, select `database/schema.sql`, and click the **Execute** (lightning bolt) icon to create `brfn_db`, all 8 normalised tables (3NF), and the demo seed data.
3. Copy `.env.example` in the repo root to `.env` and fill in your local `DB_PASSWORD`. (`.env` is gitignored and must never be committed.)
4. See `database/erd.png` (or open `database/brfn_erd.mwb` in MySQL Workbench) for the Entity-Relationship Diagram.