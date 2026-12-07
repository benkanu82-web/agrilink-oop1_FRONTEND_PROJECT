# Physical model - AgriLink Sierra Leone (PostgreSQL)

![Physical model](physical_model.png)

Crow's-foot end = the **many** side, bar end = the **one** side.
(`physical_model.dot` is the Graphviz source; regenerate with `dot -Tpng physical_model.dot -o physical_model.png`.)

(Tables: 13 - the three newest are `sms_messages`, `plantings` and `reviews`.)

## Tables and what they store

| Table | Purpose | Primary key | Foreign keys |
|-------|---------|-------------|--------------|
| `farmers` | Farmer profile (+ `photo`) | `id` | - |
| `buyers` | Customer / business profile (+ `photo` logo) | `id` | - |
| `agents` | Field agents / administrators | `id` | - |
| `users` | Login accounts (password **hash**, role) | `id` | `farmer_id`, `buyer_id`, `agent_id` -> exactly one is set |
| `crops` | Crop catalogue (+ `photo`) | `id` | - |
| `listings` | Produce a farmer offers | `id` | `farmer_id` -> farmers, `crop_id` -> crops |
| `yield_records` | Harvest per farmer / crop / season | `id` | `farmer_id`, `crop_id` |
| `orders` | A customer's order on a listing | `id` | `listing_id` -> listings, `buyer_id` -> buyers |
| `price_history` | Every price a listing had (trigger-filled) | `id` | `listing_id` (SET NULL), `crop_id` |
| `alerts` | Weather / price messages for a province | `id` | - |

## Relationships and business rules

* One farmer has many listings and many yield records; one crop appears in many listings and yield records.
* One listing receives many orders; one customer places many orders.
* An account (`users`) belongs to exactly **one** profile and each profile has **at most one** login
  (CHECK `chk_users_profile` + unique indexes).
* `ON DELETE RESTRICT` on listings / yields / orders: you cannot delete a farmer, crop, listing or customer that
  other records still use. `ON DELETE CASCADE` on `users`: deleting a profile removes its login.
* Money is `NUMERIC` (never floating point), in New Leones (NLe). Phones are stored as `+232XXXXXXXX`.

## Normalisation (up to 3NF)

* **1NF** - every column holds one value; no repeating groups (an order has one listing, many orders are many rows).
* **2NF** - every table has a single-column key (`id`), so no column depends on part of a key.
* **3NF** - no column depends on a non-key column. A farmer's name/phone are stored once in `farmers` and reached
  through `listings.farmer_id`; the crop name once in `crops`; the price of a sale is copied into `orders.total_amount`
  on purpose (it is a historical fact that must not change when the listing price changes later).
* `status`, `category`, `role` use short CHECK lists instead of extra lookup tables - a deliberate trade-off for a small, fixed set.

## Constraints at a glance

`NOT NULL` on required columns - `CHECK` (positive quantities and prices, valid statuses, valid +232 phones) -
`FOREIGN KEY` with `RESTRICT` / `CASCADE` / `SET NULL` - unique `lower(username)` - one login per profile.

## Beyond tables

| Object | Count | File |
|--------|-------|------|
| Indexes | 24 | `02_indexes.sql` |
| Views | 11 | `03_views.sql` |
| Triggers | 7 trigger functions (updated_at on 12 tables, listing rules, order stock check, order status rules, restore stock on cancel, price history) | `04_triggers.sql` |
| Stored procedures / functions | 6 procedures + 2 functions | `05_stored_procedures.sql` |
| Transactions | `BEGIN`/`COMMIT`/`ROLLBACK`/`SAVEPOINT` demos, atomic orders | `07_demo_queries.sql`, `08_database_tests.sql` |
