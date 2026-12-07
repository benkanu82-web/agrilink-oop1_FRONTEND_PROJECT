# Learning guide - understand AgriLink from zero

Read this once from top to bottom, then open the files it mentions. You do not need to memorise code;
you need to be able to explain **what each part is for** and **how a click becomes a row in PostgreSQL**.

---------------------------------------------------------------------------------------------------

## 1. The big picture

AgriLink has two halves that talk to each other:

| Half | Made of | Job |
|------|---------|-----|
| **Front end** | Python + PyQt6 (`agrilink/gui/`) | The windows, buttons and tables people see |
| **Back end** | PostgreSQL (`database/*.sql`) | Stores the data safely and enforces rules |

Python and PostgreSQL are **different programs**. A small library called **psycopg** is the "cable" between them.
Every layer talks only to the next one:

```
 You click "Add"
      |
 gui/crud_tab.py         the window reads what you typed
      |
 models/people.py        a Farmer object is created -> checks the phone, name ... (OOP validation)
      |
 repository.py           PostgresRepository turns the object into:  INSERT INTO farmers (...) VALUES (...)
      |
 db.py + psycopg         opens the connection (DATABASE_URL from .env) and sends the SQL
      |
 PostgreSQL              checks CHECK rules + triggers, stores the row, sends back the new id
      |
 gui                     table refreshes: SELECT ... FROM farmers  ->  you see the new row
```

That is the answer to *"if I add information it must reflect in the database"*: the **Add** button
ends in `INSERT`, and the table you see is always a fresh `SELECT`. Close the app, open it, and the data is still there.

Why so many layers? Each one has one job, so a change in one place does not break the others.
Example: the screen does not know SQL; the database does not know about windows.

---------------------------------------------------------------------------------------------------

## 2. The tables and how they connect

Open `database/physical_model.png` next to this section.

* **farmers**, **buyers** (customers), **agents** are the three kinds of *people*.
* **users** are *login accounts*. Each one points to exactly one person (`farmer_id` **or** `buyer_id` **or** `agent_id`).
  A farmer and their login are different things: the farmer is who they are, the user row is how they sign in.
* **crops** is the list of crops (Rice, Cassava ...).
* **listings** = "Farmer X is selling N kg of crop Y at price P". It points to a farmer **and** a crop (two foreign keys).
* **orders** = "Customer Z ordered Q kg of listing L". It points to a listing **and** a buyer.
* **yield_records** = "Farmer X harvested H kg of crop Y from A hectares in season S".
* **alerts** = weather / price messages for a province.
* **price_history** = every price a listing ever had (filled automatically by a trigger).

**Primary key (PK)** = the `id` column, unique for every row.
**Foreign key (FK)** = a column that holds *another table's id*. It is the "link". PostgreSQL refuses a link to something that
does not exist (you cannot list produce for farmer 999 if farmer 999 is not in `farmers`).

**Reading a link with a JOIN.** An order only stores `listing_id = 7`. To see the crop name and the farmer:

```sql
SELECT o.id, c.name AS crop, f.name AS farmer, b.name AS customer, o.total_amount
FROM orders o
JOIN listings l ON l.id = o.listing_id     -- order -> listing
JOIN crops    c ON c.id = l.crop_id        -- listing -> crop
JOIN farmers  f ON f.id = l.farmer_id      -- listing -> farmer
JOIN buyers   b ON b.id = o.buyer_id;      -- order -> customer
```
That exact query is the view `v_order_summary`. A **view** is just a saved SELECT with a name.

**Why not put the farmer's name inside every order?** Then the same name would be stored many times and could become
inconsistent. Storing it once and linking is called *normalisation* (3NF - explained in `database/physical_model.md`).

**Deleting protection.** Try deleting a farmer who has listings: PostgreSQL refuses (`ON DELETE RESTRICT`).
That is intentional - it prevents orphaned orders.

---------------------------------------------------------------------------------------------------

## 3. One object = one row (the OOP <-> database bridge)

In `agrilink/models/` every table has a Python class:

| Table | Class | File |
|-------|-------|------|
| farmers | `Farmer` | `models/people.py` |
| buyers | `Buyer` | `models/people.py` |
| agents | `Agent` | `models/people.py` |
| crops | `Crop` | `models/farm.py` |
| listings | `Listing` | `models/farm.py` |
| yield_records | `YieldRecord` | `models/farm.py` |
| orders | `Order` | `models/trade.py` |
| alerts | `Alert` (+ `WeatherAlert`, `PriceAlert`) | `models/alerts.py` |
| users | `User` | `models/user.py` |

Each class lists its columns in `COLUMNS`, e.g. `Farmer.COLUMNS = ("name", "phone", "region", "district", "language")`.
The generic `PostgresRepository` reads `TABLE` and `COLUMNS` and builds the SQL by itself - that is why **one** repository
class serves all tables. **Rule: a column name in the class must be the same as the column in the table.**
If your friend renames a column in SQL, the Python class must change too.

`Entity.from_dict(row)` does the reverse: a database row (a dictionary) becomes an object.

**Why validation lives twice.** The Python classes check first (friendly messages: "Enter a Sierra Leone number...").
PostgreSQL checks again with `CHECK` rules and triggers (safety net: nobody can insert bad data with pgAdmin either).

---------------------------------------------------------------------------------------------------

## 4. Login and roles

Files: `agrilink/auth.py`, `agrilink/models/user.py`, `agrilink/gui/login.py`, `agrilink/gui/main_window.py`.

1. **Registering.** `AuthService.register_farmer(...)` creates the farmer row, then a `users` row. If the username is taken
   or the password is weak, nothing is left half-saved.
2. **Passwords are never stored.** `PasswordHasher.hash` mixes the password with a random *salt* and runs PBKDF2 200,000
   times. The database holds only the result, like `pbkdf2_sha256$200000$<salt>$<hash>`.
   At login the same calculation is repeated and compared (in constant time). Even you cannot read anyone's password.
3. **Login** returns a `Session(user_id, username, role, profile_id, display_name)`.
4. **The role decides the dashboard** - `DashboardWindow._build_pages` in `main_window.py`:
   agent -> all management tabs; farmer -> own tabs; customer -> marketplace tabs.
5. **Limiting data.** The farmer's "My listings" is the *same class* as the agent's `ListingsTab`, with three small differences
   (`gui/pages.py`): `row_filter` (only my rows), `fixed_values` (farmer_id is always me), and a field removed from the form.
   This reuse is inheritance and polymorphism in practice.
6. **Safety:** 5 wrong passwords = 1 minute lock; the same error message for "unknown user" and "wrong password".

---------------------------------------------------------------------------------------------------

## 5. Pictures

* Column `photo BYTEA` (raw bytes) on `farmers`, `buyers`, `crops`.
* `PhotoPicker` (`gui/widgets.py`) opens a file dialog, **shrinks** the image to 512 px, converts to JPEG bytes.
* `PostgresRepository.set_photo(id, bytes)` -> `UPDATE farmers SET photo = ... WHERE id = ...`.
* Pictures are **not** in `COLUMNS`, so normal lists never download them; they are fetched only when needed
  (`get_photo`, or `photos_for` for many at once in the marketplace).
* If there is no picture the app draws a coloured square with initials.

---------------------------------------------------------------------------------------------------

## 6. What happens when a customer places an order

Files: `gui/pages.py (MarketplaceTab._place_order)` -> `service.py (place_order)` -> `order_store.py` -> `05_stored_procedures.sql`.

1. The customer picks a listing, quantity, payment method and presses **Place order**.
2. `AgriLinkService.place_order` checks the listing and quantity, uses `Payment.for_method(...)` to choose
   `OrangeMoneyPayment`, `AfrimoneyPayment`, ... (**polymorphism**: same call `process()`, different class, different reference like `OM-3FA9C21B`).
3. `PostgresOrderStore.place` runs **one** SQL command: `CALL agri_place_order(...)`.
4. Inside PostgreSQL, in **one transaction**: lock the listing row -> check stock -> `INSERT` the order -> reduce the stock.
   The trigger `trg_validate_order_stock` double-checks. If anything fails, **everything is undone** (no half-done order).
5. A **transaction** is "all or nothing". `BEGIN ... COMMIT` keeps it, `ROLLBACK` throws it away. That is why two buyers
   cannot both buy the last 10 kg: the first one locks the row (`FOR UPDATE`).
6. Cancelling: `CALL agri_update_order_status(id, 'cancelled')`. The trigger `trg_restore_stock_on_cancel` puts the kilograms
   back by itself, and `trg_order_status_rules` stops "delivered -> cancelled" and "cancelled -> anything".

Tests: `tests/test_agrilink.py` proves the same rules in Python; `database/08_database_tests.sql` proves them inside PostgreSQL.

---------------------------------------------------------------------------------------------------

## 7. The database objects in plain words

| Thing | Plain meaning | Example here |
|-------|---------------|--------------|
| **Constraint** | A rule on a column | `price_per_kg > 0`, phone must match `+232` + 8 digits |
| **Index** | Like a book index: finds rows fast | `idx_orders_listing` |
| **View** | A saved SELECT you query like a table | `v_crop_market_summary` |
| **Function** | Returns a value | `agri_farmer_credit_score(farmer_id)` |
| **Stored procedure** | A named block of SQL steps you `CALL` | `agri_place_order` |
| **Trigger** | Runs automatically when a row changes | restore stock on cancel |
| **Transaction** | All-or-nothing group of changes | placing an order |

The app's **DB reports** tab (agent) runs the views and functions and shows the SQL it used - handy in the presentation.

**Start-up migrations.** `main.py` calls `run_migrations()` (`db.py`), which runs `database/01..05` every time. They use
`CREATE ... IF NOT EXISTS`, `CREATE OR REPLACE` and `DROP ... IF EXISTS`, so repeating them is harmless and it upgrades
older databases without deleting data.

---------------------------------------------------------------------------------------------------

## 8. Folder tour

| Path | What to say about it |
|------|----------------------|
| `main.py` | Starts Qt, connects, shows login, opens the dashboard for the role |
| `agrilink/config.py` | Reads `DATABASE_URL` from `.env` |
| `agrilink/db.py` | Opens connections, translates database errors into friendly messages, runs the SQL scripts |
| `agrilink/repository.py` | The "storage interface": `add / get / list_all / update / delete` (+ `find_by`, photos). Two versions: memory and PostgreSQL |
| `agrilink/order_store.py` | Order placing: Python version for tests, stored-procedure version for PostgreSQL |
| `agrilink/service.py` | Business rules + numbers for dashboards (earnings, credit score, prices) |
| `agrilink/auth.py` | Hashing, registration, login, lock-out |
| `agrilink/models/*.py` | The OOP classes (one per table) |
| `agrilink/gui/crud_tab.py` | One reusable screen (form + table + buttons) used by many tabs |
| `agrilink/gui/tabs.py` | The agent's management tabs (each only lists its fields) |
| `agrilink/gui/pages.py` | Role screens: overview, marketplace, my listings, accounts, DB reports |
| `agrilink/gui/login.py` | Sign in / create account / first-time setup / change password |
| `agrilink/gui/main_window.py` | Header + the tabs for the signed-in role, Log out |
| `database/*.sql` | The back end |
| `tests/` | Automatic checks |

---------------------------------------------------------------------------------------------------

## 9. Presentation script (5-6 minutes)

1. **pgAdmin**: show the tables and the physical model; explain PK/FK with `listings -> farmers, crops`.
2. **Run `08_database_tests.sql`**: show `RESULT: 21 passed, 0 failed`.
3. **App - create an account** on the login screen as a farmer, add a picture. Show the new row in pgAdmin:
   `SELECT id, name, phone, length(photo) FROM farmers;` and `SELECT username, role, password_hash FROM users;`
   (point out: the password is a hash).
4. **Sign in as the farmer**, add a listing. Show `SELECT * FROM listings;` and `SELECT * FROM v_price_history;` (trigger wrote it).
5. **Sign in as a customer**, place an order. Show `SELECT quantity_kg FROM listings WHERE id = ...;` (stock dropped) and the order row.
6. **Cancel the order**: stock returns (trigger). Try to order too much: friendly error (procedure + trigger).
7. **Sign in as the agent**: Overview, DB reports (views and the SQL), Accounts.
8. Open `07_demo_queries.sql` and run a JOIN, a GROUP BY and the BEGIN/ROLLBACK example.

### Questions you may get

* *Why a repository?* One interface, two storages; the screens never change when storage changes.
* *Why stored procedures when Python could do it?* All-or-nothing in the database, safe with many users at once.
* *Is the password safe?* Salted PBKDF2 hash; the plain password is never stored or logged.
* *What is 3NF?* No repeated data, every column depends on the key only (see `physical_model.md`).
* *What would you improve?* Real mobile-money/SMS integration, PostgreSQL row-level security, a web/mobile front end.
* *Does the frontend update the database?* Yes - every Add/Update/Delete runs INSERT/UPDATE/DELETE; every table view is a SELECT.

---------------------------------------------------------------------------------------------------

## 10. Common problems

| Message | Meaning / fix |
|---------|---------------|
| `ModuleNotFoundError: No module named 'PyQt6'` / `psycopg` | `py -m pip install -r requirements.txt` |
| "Cannot reach PostgreSQL" | Start the PostgreSQL service; check host/port/password in `.env` |
| `password authentication failed` | Wrong password in `.env` (URL-encode special characters) |
| `database "AgriLink" does not exist` | Create it in pgAdmin, or change the name in `.env` |
| "database rule was broken (chk_...)" | You entered a value a CHECK rule forbids (e.g. bad phone) |
| "linked to other records ... refused" | You tried to delete something other rows still use |
| Login: "Too many failed attempts" | Wait one minute |

## 11. Practice exercise (best way to learn)

Add a column `village` to farmers, end to end:
1. SQL: `ALTER TABLE farmers ADD COLUMN IF NOT EXISTS village VARCHAR(100) NOT NULL DEFAULT '';` (put it in `01_schema.sql`)
2. `models/people.py`: add `"village"` to `Farmer.COLUMNS`, a `village=""` argument in `Farmer.__init__`, and `self.village = ...`
3. `gui/tabs.py`: add `Field("village", "Village")` to `FarmersTab.fields()`.
4. Run the app, add a farmer, check `SELECT name, village FROM farmers;` in pgAdmin.
