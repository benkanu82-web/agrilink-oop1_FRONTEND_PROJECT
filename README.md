# AgriLink Sierra Leone

A desktop marketplace and farm-records system for Sierra Leone, built with **Python (OOP) + PyQt6 + PostgreSQL**.
Farmers list their harvest, customers order it and pay (Orange Money / Afrimoney / bank / cash - simulated),
yields are recorded, and weather / price alerts are prepared as SMS-length messages for basic phones.

Domain: Agriculture - Crop Yield Monitoring.
Based on the report *Innovation in the New Economy: AgriLink*.

## Three kinds of users, three dashboards

| Role | Signs in to | Can do |
|------|-------------|--------|
| **Agent** (administrator / field agent) | Agent dashboard (14-15 tabs) | Manage farmers, customers, crops, listings, orders, yields, alerts, agents; create and disable logins; see system overview, insights and the **database reports** (views / functions) |
| **Farmer** | Farmer dashboard (10 tabs) | Edit own profile and **picture**; manage **own** listings and yield records; see orders received and mark them paid / delivered / cancelled; see market prices and alerts for their province; credit score and earnings |
| **Customer** (buyer) | Customer dashboard (6 tabs) | Browse the **marketplace** with crop and farmer pictures, search and filter, place orders, cancel own orders, edit profile and **business logo**, see alerts for their province |

Farmers and customers can **create their own account** on the login screen (with an optional picture or logo).
Agents can also create logins for people who cannot register themselves.
The very first time (empty database) the app asks you to create the first agent account.

## New features (fair price, planner, trust, ratings, nearby, losses, PDFs)

| Feature | Who | Where |
|---------|-----|-------|
| **Fair price check** - compares a price with what other farmers ask for the same crop (fair = within 10 %) | Farmer, Agent | **Check my price** button on the listings screen; a note also appears after saving a listing that is far from the market. SQL: `agri_price_position()` |
| **Harvest planner** - planting date + the crop's growing days = expected harvest date, with "ready in N days" | Farmer (own), Agent (all), Customer (**Coming soon**, next 45 days) | Tabs *My harvest planner*, *Harvest planner*, *Coming soon*. SQL view `v_upcoming_harvests` |
| **Trust badge** (New / Bronze / Silver / Gold from the credit score) and a **loan-readiness** summary | Farmer; badge also shown to customers in the marketplace | Tab *My farm insights* -> **Loan report (PDF)**. SQL view `v_farmer_trust` |
| **Ratings** - a customer gives 1-5 stars to a farmer after an order is *delivered* (one rating per order) | Customer rates, everyone sees the average | *My orders* -> **Rate this farmer**. A trigger enforces the rules. SQL view `v_farmer_ratings` |
| **Nearby matching** - the marketplace lists the same district first, then the same province, then the rest (cheapest first inside each group) | Customer, Farmer | *Marketplace* (column "Near you"). Customers now have a **District** (profile and sign-up) |
| **Post-harvest loss** - record "lost or spoiled (kg)" with each yield record; see loss % per crop | Farmer, Agent | *My yield* form, *My farm insights*, agent *Insights*. SQL view `v_farmer_loss_summary` |
| **PDF receipts and reports** - made with Qt's own PDF writer (no extra library) | Customer, Farmer | **Receipt (PDF)** on the orders screens; **Loan report (PDF)** |

Trust bands: score 0 = New, 1-29 Bronze, 30-69 Silver, 70+ Gold.
Loan readiness: *Ready* = 3+ completed sales, average rating 3.5+ (or no ratings yet) and loss at most 30 %;
*Almost ready* = at least 1 completed sale; otherwise *Not yet*. It is a summary for a lender to read, not a credit decision.

## Other features

* **Pictures** for farmers, customers (logo) and crops - stored in PostgreSQL (`photo BYTEA`), shrunk to 512 px.
* Overview dashboards with number cards and bar charts (average price per crop, earnings, spending).
* Live search on every table and **Export CSV** (opens in Excel).
* Price history recorded automatically by a database trigger.
* Credit score per farmer from completed sales (Python class **and** SQL function give the same answer).
* Sierra Leone settings: +232 phone numbers, provinces and districts, Leones (NLe), farmer tribe, switchable interface language (English / Krio, more can be added).

## Quick start (VS Code, Windows)

1. Install **Python 3.10+** (tick "Add Python to PATH") and **PostgreSQL** (with pgAdmin 4).
2. In pgAdmin create an empty database named `AgriLink`.
3. Open this folder in VS Code, open the terminal and run:
   ```powershell
   py -m pip install -r requirements.txt
   ```
4. Copy `.env.example` to `.env` and edit the password:
   ```
   DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/AgriLink
   ```
5. (Optional) load realistic sample data and demo logins:
   ```powershell
   py load_sample_data.py
   ```
6. Start the app: open `main.py` and click **Run**, or `py main.py`.

When it starts, the app runs the scripts `database/01` to `05` (they are safe to repeat), so tables, views,
triggers and stored procedures are always up to date - your data is never dropped.

No database yet? Try the screens first: `py main.py --demo` (sample data in memory, nothing saved).

### Demo logins (only after loading the sample data, or in `--demo`)

| Username | Password | Role |
|----------|----------|------|
| `agent` | `Agent@2026` | Agent |
| `mariama` | `Farmer@2026` | Farmer (Bo) |
| `abdul` | `Farmer@2026` | Farmer (Port Loko) |
| `aberdeen` | `Buyer@2026` | Customer (Freetown) |

Change or delete these accounts before using the system for real (Agent dashboard -> Accounts).

## What changed after hands-on testing

* **Crops - "Others (type it in)"**: every crop drop-down (listings, yield) ends with *Others*. Choose it, type the crop
  (and pick a category) and it is saved as a new crop the first time you press Add / Update. Typing a crop that already
  exists re-uses it (no duplicates).
* **Update / Delete with a row selected** now always work (the old code forgot the selected row after a refresh).
* **Listing status is automatic**: a new listing is always **Active**; it becomes **Sold out** by itself when the stock
  reaches 0 and **Active** again when stock is added or an order is cancelled. The farmer can still choose *Withdrawn*.
  A listing with 0 kg cannot be created.
* **Tribe** replaces "Language" in the farmer data (Mende, Temne, Limba, Krio, Kono, Kissi, Loko, Koranko, Fula, ...).
  It is stored in the same database column, so old data keeps working.
* **Interface language** (like a phone setting): after signing in use the **Language** menu in the top bar. English is
  the default; the choice is remembered per user. See "Adding a language" below.
* **SMS outbox (simulated)**: Agent -> Alerts -> select an alert -> *Send SMS to farmers in this province*. One message per
  farmer in that province is saved in **SMS outbox** (agent) and shown in **My SMS** (the farmer). No real text is sent -
  a real SMS gateway would replace `AgriLinkService.send_alert_sms`.

## Testing the whole flow (farmer -> customer -> farmer)

Passwords are stored as salted hashes, so old ones cannot be read back. Run:

```powershell
py create_test_logins.py --reset
```
It prints a table: every farmer and customer gets a username and the password `Test@2026`
(without `--reset` only people with no login yet get one). Then:
1. Sign in as a farmer -> **My listings** -> add a crop (status becomes Active).
2. Log out, sign in as a customer -> **Marketplace** -> select the listing -> *Place order*.
3. Log out, sign in as the farmer -> **Orders received** shows the order; **My listings** shows the reduced stock.

An agent can also set any password: Agent dashboard -> **Accounts** -> select the account -> type a new password -> *Reset password*.
Delete test accounts before real use.

## Adding a language

The app is offered in **English** and **Krio**. All screen text is written in English inside `tr("...")`, and the Krio
words live in `agrilink/locales/kri.json` (English text -> Krio). It is a **first draft - have a Krio speaker check it**.
Anything not translated simply shows in English.

Limba, Mende and Temne are not offered: there is no ready-made dictionary or translation software for them. To add one
later, copy `locales/template.json` to `<code>.json`, have a native speaker fill in the values, and add the language to
`LANGUAGES` in `agrilink/i18n.py`. (The farmer's *tribe* is separate data and still lists Mende, Temne, Limba and others.)

## The database (`database/`)

| File | What it is | Rubric item |
|------|-----------|-------------|
| `01_schema.sql` | 13 tables, keys, CHECK rules; upgrades older databases in place | Tables, keys, constraints |
| `02_indexes.sql` | 24 indexes (foreign keys, filters, unique login rules) | Indexes |
| `03_views.sql` | 11 reporting views | Views |
| `04_triggers.sql` | 7 trigger functions (stock, status rules, price history, `updated_at`, ratings) | Triggers |
| `05_stored_procedures.sql` | 6 procedures + 3 functions (atomic order placing) | Stored procedures / functions, transactions |
| `06_sample_data.sql` | Realistic Sierra Leone data + demo logins (only runs on an empty database) | Sample data |
| `07_demo_queries.sql` | Queries for the presentation: joins, GROUP BY, subquery, CTE, window, transactions | SQL queries used |
| `08_database_tests.sql` | 21 automatic tests, rolled back afterwards | Database testing results |
| `physical_model.png / .md` | Physical model, relationships, normalisation (3NF) | Physical model |

Run any script by hand: pgAdmin -> select the `AgriLink` database -> Tools -> Query Tool -> open file -> F5.
For the report, screenshot the **Messages** tab after running `08_database_tests.sql`
(it should end with `RESULT: 21 passed, 0 failed`).

## How the front end and the database are connected

```
PyQt6 screen  ->  AgriLinkService / AuthService  ->  Repository  ->  psycopg  ->  PostgreSQL
 (gui/)            (service.py, auth.py)              (repository.py)             (tables, triggers,
                                                                                    stored procedures)
```
Everything you type in a form is saved to PostgreSQL immediately; closing and reopening the app shows the same data.
Read `LEARNING_GUIDE.md` for a step-by-step explanation written for beginners.

## Project layout

```
main.py                 start-up: connect, login, open the right dashboard
load_sample_data.py     runs database/06_sample_data.sql
database/               all SQL (01 ... 08) + physical model
agrilink/
  models/               OOP classes: Entity -> Person -> Farmer / Buyer / Agent, Crop, Listing, Order, Alert, User ...
  repository.py         Repository interface + MemoryRepository + PostgresRepository
  order_store.py        order placing: Python version (tests) / stored-procedure version (PostgreSQL)
  service.py            business rules and dashboard statistics
  auth.py               password hashing, registration, login, lock-out
  db.py, config.py      connection, error translation, script runner, .env
  gui/                  PyQt6: theme, login, dashboards, reusable CRUD screen, marketplace, reports
tests/                  offline tests, PostgreSQL tests (need a database) and PyQt6 tests (need PyQt6)
```

## Tests

```powershell
py -m unittest discover -s tests -t . -v
```
Offline tests always run. The PostgreSQL tests build a temporary `AgriLink_test` database from `database/`, run, and
drop it (your real database is never touched). With PyQt6 installed the GUI tests run headless too.

## OOP project requirements (Python / PyQt6)

| Task | Where |
|------|-------|
| GUI with forms, tables, CRUD buttons | `gui/crud_tab.py` (reusable), `gui/tabs.py`, `gui/pages.py` |
| 4+ classes, instance / class / static methods | `models/` - e.g. `Entity.from_dict` (class), `Entity.positive_number` (static) |
| Lists, dicts, tuples | `MemoryRepository` (dict), `service.py` summaries, `Entity.COLUMNS`, `Farmer.location` |
| Encapsulation | private `__name`, `__phone`, `__quantity_kg` with validating `@property` setters; `PasswordHasher` |
| Inheritance | single `Buyer(Person)`, `Agent(Person)`; multiple `Farmer(Person, CreditScoreMixin)`; hierarchical `WeatherAlert` / `PriceAlert` |
| Polymorphism and interfaces | abstract `Entity`, `Alert`, `Payment`, `Repository`, `OrderStore`; `message()`, `process()`, `fee()` differ per subclass |
| PostgreSQL integration | `repository.py`, `order_store.py`, `db.py` + `database/` |


## Example usage (sample input / output)

**Run the demo without a database**
```
py main.py --demo
```
Sign in with `aberdeen` / `Buyer@2026` (customer).

**Place an order**
- Input: Marketplace -> select *Rice, Mariama Kamara* -> quantity `10` -> payment `Orange Money` -> **Place order**
- Output: message "Order placed", total `NLe 230.00`, payment reference like `OM-3F9A12BC`; the listing stock drops by 10 kg and the order appears in **My orders** with status *paid*.

**Fair price check (farmer `mariama` / `Farmer@2026`)**
- Input: My listings -> crop Rice, price `25` -> **Check my price**
- Output: the price is about 7.5 % above the market average of NLe 23.25 per kg.

**Python example**
```python
from agrilink.models import Farmer
f = Farmer("Mariama Kamara", "076 123 456", "Southern Province", "Bo", "Mende")
print(f.phone)       # +23276123456
print(f.describe())  # Farmer Mariama Kamara - Bo, Southern Province
```

## Digital Public Goods (DPG) alignment

* **Open source**: released under the MIT licence (see `LICENSE`).
* **Open standards / platform independence**: plain PostgreSQL + SQL, Python, runs on Windows, macOS, Linux; storage hidden behind a `Repository` interface.
* **Privacy and do no harm**: only name, phone, province collected; customers do **not** see farmers' phone numbers in the marketplace;
  passwords stored only as salted PBKDF2 hashes; parameterised SQL (no injection); secrets in `.env` (git-ignored); lock-out after 5 bad logins.
* **Inclusion and accessibility**: 160-character SMS alerts, local languages, labelled inputs, tooltips, keyboard navigation, readable fonts, pictures with initials fallback.
* **Documentation**: this README, `LEARNING_GUIDE.md`, SQL comments, physical model, tests.

## Known limits (be honest in the report)

* Payments and SMS are **simulated** - no real Orange Money / Afrimoney / SMS gateway is called.
* Role limits are enforced in the application. A stricter production design would also use PostgreSQL roles and row-level security.
* The app connects as one database user; each button press opens a short database connection (simple, fine at this scale).

## Submission checklist

- [ ] `.env` is **not** in GitHub (it is in `.gitignore`); share `.env.example` only
- [x] `LICENSE` added
- [ ] Add the lecturer as collaborator
- [ ] Screenshots: each dashboard, pgAdmin tables, `08_database_tests.sql` Messages tab, physical model
- [ ] Group report (Tahoma 10, 1.15 spacing, justified) - OOP report 10-15 pages; database report with intro, back-end design, challenges, physical model, SQL scripts, backend screenshots

GROUP7 BSEM 1102SEM3
|Names|                     |IDNUMBER|
Zeyad M Elgabry              905005887                
LENNARD BEN KANU             905005868
Jeremiah Aiah Joseph         905005738
