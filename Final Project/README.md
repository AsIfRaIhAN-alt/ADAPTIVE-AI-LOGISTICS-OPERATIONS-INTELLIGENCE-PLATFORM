# ACE ProcureIQ

**Procurement, sales and demand intelligence for educational institutions and campus shops.**
SE331 Software Engineering Design Capstone · Md Asif Raihan (241-35-340)

ACE ProcureIQ records purchases, stock, sales and customers, and uses machine learning to:

- **forecast demand** for every item for the next 3 months, with an 80% range;
- **forecast supplier prices** 1–3 months ahead and alert when a price is likely to rise or fall;
- **warn about understock, overstock and expiry** before they happen;
- **recommend what, how much, when and from whom to buy**, with the reasoning shown;
- **segment customers with RFM** (Recency, Frequency, Monetary value) and suggest an action per segment;
- **learn the organization's buying habit** from confirmed decisions (Organizational Memory) and measure whether that helps.

| Layer | Technology |
|---|---|
| Backend | Python 3.10+, Django 5, Django REST Framework, token authentication |
| Database | SQLite (development) |
| Machine learning | scikit-learn `HistGradientBoostingRegressor` (point + 10%/90% quantile models), `IsolationForest`, NumPy |
| Frontend | React 18, Vite 5, hand-written SVG charts (no chart library) |

---

## 1. Quick start (Windows)

You need **Python 3.12** (python.org, tick *Add python.exe to PATH*) and **Node.js LTS** (nodejs.org).

**Double-click `start.bat`** in the ACE-ProcureIQ folder (or run `.\start.bat` in a VS Code terminal). It:

1. creates the Python environment in `backend\venv` (first time only);
2. installs the Python packages (first time, and whenever `requirements.txt` changes);
3. creates or updates the database (every time; safe to repeat);
4. trains the forecasting models into `backend\ml_store` (first time only, about 30 seconds);
5. installs the frontend packages (first time only);
6. opens two windows, **ACE backend** and **ACE frontend**, and opens http://localhost:5173 in your browser.

Keep the two windows open while you use the app; close them to stop it. The first run takes a few minutes, later runs start in seconds.

Register an organization and keep *“Fill with 3 years of simulated demo data”* ticked; every screen is populated immediately.

**Start again with an empty system:** close the two windows and double-click `reset_demo.bat`, then `start.bat`.

**Updating to a new version:** extract the new zip over this folder (replace files when asked). Your database, Python environment, models and `node_modules` are not in the zip, so they are kept; `start.bat` applies any database changes.

### Manual start (macOS / Linux, or if you prefer)

```bash
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py makemigrations accounts inventory sales intelligence
python manage.py migrate
python manage.py train_models
python manage.py runserver
```
and in a second terminal: `cd frontend`, `npm install`, `npm run dev`.

### Demo organization with one account per role (optional)

```bash
python manage.py seed_demo --password "Choose-A-Strong-Pass1"
```

Creates *DIU Campus Supershop* with users `demo_admin`, `demo_manager`, `demo_procurement`, `demo_finance` and `demo_dept_head`, all with that password.

### Tests

```bash
cd backend
python manage.py test                              # everything (API + ML)
python -m unittest intelligence.tests.test_ml      # ML core only, no database needed
```

---

## 2. Features

| Area | What it does | SRS |
|---|---|---|
| Organization registration, login, roles | Five roles: System Administrator, Manager, Procurement/Store Officer, Finance, Department Head. Each sees only what it needs. | FR1, FR2, NFR4 |
| Data isolation | Every query is limited to the caller's organization | NFR3 |
| Inventory | Items (Bangla or English names), categories, suppliers with delivery time and quality, supplier price lists | FR3, FR5, NFR11 |
| Purchases & stock | Purchases, issues to departments, physical counts. Stock is calculated, never typed; over-consumption is rejected | FR3 |
| Sales | Invoices with dynamic product dropdowns and live stock check, discounts, credit sales, payments, printing | Future work |
| Customers | Profiles, purchase history, outstanding balance, RFM segment | Future work |
| **Demand forecasting** | Gradient boosting, 3 months ahead, 80% range, per-item backtest against a moving average, cold-start fallback | FR9, FR14, NFR10 |
| **Price forecasting & alerts** | Gradient boosting on price history, 1–3 months ahead, alert at ±5% | FR10, future work |
| **Inventory risk** | Understock, overstock and expiry risk with severity | FR6 |
| **Purchase plan** | Quantity, order-by date and supplier; buys ahead before a price rise, buys less before a fall; respects shelf life, storage and budget | FR11, FR18, NFR6 |
| **Decisions & Organizational Memory** | Accept / change / reject with a required reason, optional purchase recording, learning only when confirmed, applied after 5 decisions | FR12, FR13, FR17 |
| **RFM analysis** | 1–5 R, F, M scores, 11 segments, R×FM grid, actions, popular items per segment, customers whose segment got worse in 90 days | Future work |
| Alerts | Stock, price, budget, unusual purchases and customer churn; dismiss per month | FR8 |
| Unusual purchases | Isolation Forest on cost and quantity with plain-language reasons | FR15 |
| Finance | Revenue, cost of goods, expenses, gross and net profit, organization and department budget utilization, receivables | FR7 |
| Model evaluation | Hold-out accuracy vs baselines and the generic vs organization-history vs personalized comparison, via `python manage.py train_models` and the admin-only `/api/models/` endpoint (not shown to customers) | FR19, NFR7 |
| Import / export | CSV import with preview and all-or-nothing validation (items, suppliers, prices, transactions, customers, sales); CSV export of everything including the plan, forecasts and RFM | FR4, FR5, FR20 |
| Usability | Light/dark theme, responsive layout for phones | NFR5 |

### Decision tools

| Feature | What it does | Where |
|---|---|---|
| **One-click purchase orders** | *Create purchase orders* on the purchase plan makes one draft order per supplier from the recommended quantities. Edit, print or save as PDF, send on WhatsApp or email, then *Mark received* to record the purchases and update stock. Open orders are subtracted from future recommendations, so nothing is ordered twice. | Purchase plan, Purchase orders |
| **What-if planner** | Change demand (overall or for one category), supplier prices, delivery delays or the budget and see how the plan, cost and risks change. Nothing is saved. | Purchase plan → What-if planner |
| **Best time to buy** | For each item, the usual price in every calendar month compared with the yearly trend, with advice on when to stock up. | Forecasts (below the price outlook) |
| **Personal offers** | For each RFM segment, a ready-made WhatsApp message in English or Bangla with each customer's favourite item and a suggested discount. | RFM analysis → Personal offers |
| **Cash-flow forecast** | Expected cash for the next 8 weeks from forecast sales, collections, planned purchases, open orders and expenses, with a warning before cash runs short. | Finance |
| **Profit per item** | Revenue, cost, profit, margin and stock days per item, labelled Star, Volume, Niche, Slow or Loss. | Profit & pricing |
| **Price advisor** | Compares selling prices with today's and the forecast supplier cost and suggests a price that keeps your target margin; *Apply* updates the item. | Profit & pricing → Price advisor |
| **Forecast accuracy** | Every month, compares the saved forecast with what really sold (or a backtest for older months), per item and overall. | Forecasts → How accurate were we? |

### Market watch: free TCB prices (automatic)

ACE keeps track of market prices on its own, for free, using the official **TCB (Trading Corporation of Bangladesh) daily retail market price report for Dhaka** (https://tcb.gov.bd/pages/daily-rmps). TCB publishes one Bangla Excel file per working day.

- **No setup and no cost.** While the server runs, a background agent downloads the newest TCB report (it looks every 6 hours) and updates every watched item whenever a newer report appears. New items are matched within a few minutes.
- **Matching:** item names in English or Bangla are matched to TCB commodities (rice by type, flour, soybean/palm oil loose or bottled, lentils, sugar, salt, eggs, onion, garlic, ginger, potato, spices, dates, milk powder, chicken, beef, mutton), with unit conversion. For example, a dozen eggs = 3 হালি and a 5 kg bag = 5 × per-kg price. You can choose the TCB commodity and conversion yourself on the Market watch page.
- **What you get:** today's Dhaka market range per your unit; the price a week, a month and a year ago; the trend; comparison with your supplier and selling prices; and alerts such as "paying more than the market" and "market price rising".
- **Limits:** TCB covers essentials only, so items like toner, cosmetics and noodles show "not in TCB list". Prices are Dhaka retail prices.
- **Run once from the terminal:** `python manage.py research_market`.
- **Security:** downloads keep HTTPS certificate checks on. tcb.gov.bd sends an incomplete certificate chain, so the missing intermediate certificate is fetched from the address inside the server's certificate, the same way browsers do.
- **Optional, paid:** Settings → *Optional: AI web search* can research items that TCB does not cover with the Claude API web search tool. This needs an Anthropic API key and is billed by Anthropic, so leave it empty to stay free.

Not included: the natural-language assistant (FR16; rated *Not needed* in the questionnaire), sales returns, and multi-branch support.

---

## 3. How the machine learning works

All ML code is framework-independent and lives in `backend/intelligence/ml/`.

### 3.1 Synthetic training data (`synthetic.py`)

There is no large real dataset, so the models are trained on simulated monthly series that follow the patterns found during elicitation:

- **Demand:** base level × slow trend × season (academic semesters, Eid/Ramadan festivals, summer, winter) × noise × occasional promotions.
- **Prices:** inflation drift + seasonal swings (festival, lean season, produce harvest) + AR(1) noise + supply shocks.

`train_models` generates 500 demand and 500 price series of 36 months each.

### 3.2 Models (`features.py`, `forecasting.py`)

One **global** gradient-boosting model per task is trained on all series together:

- Demand is divided by the item's recent average, so one model fits items of any size. Features: lags 1–6 and 12, 3/6-month averages, same month last year, last year's growth, slope, variability, target month (sin/cos), horizon, history length.
- Price is modelled as the log change from today's price. Features: returns over 1, 2, 3, 6 and 12 months, volatility, last year's change over the same period, distance from the 12-month average, slope, target month, horizon.
- Each task has three models: point (squared error) and 10% / 90% quantiles, giving an 80% range.

**Cold start:** with fewer than 6 months of history, demand uses the average of recent months (labelled *low confidence*) and price uses a damped trend without alerts. Per item, a backtest over the last 6 months switches to the moving average if it is clearly more accurate for that item.

### 3.3 Hold-out results (seed 42)

Trained on 80% of the series and tested on the last 6 months of the other 20%:

| Demand, next month (WAPE, lower is better) | Error |
|---|---|
| **Gradient boosting** | **16.0%** |
| 3-month moving average | 18.6% |
| Last month's value | 21.9% |
| Same month last year | 24.4% |
| Gradient boosting, 3 months ahead | 16.3% (moving average 23.0%) |

80% range coverage: 75%.

| Price change, 3 months ahead (mean absolute error) | Percentage points |
|---|---|
| **Gradient boosting** | **3.8** |
| Assume no change | 6.3 |

Direction accuracy on moves of more than 3%: about 87%. These numbers are on synthetic data; they show that the method works, not how accurate it will be on a real shop's data.

### 3.4 Purchase plan (`planning.py`)

```
daily demand    = next-month forecast / 30
safety stock    = 1.28 × σ × √((delivery days + 30) / 30)     (σ from the 80% range)
reorder point   = daily demand × delivery days + safety stock
base quantity   = demand over (delivery + 30 days) + safety stock − stock
```

Then, in order:

- **Price rise of 5% or more expected:** add one more month of demand and order within a week, showing the estimated saving.
- **Price fall of 5% or more expected:** buy only enough until delivery plus one week (unless a shortage is imminent).
- **Organizational Memory:** multiply by the learned factor once 5 confirmed decisions exist.
- **Limits:** cap by storage capacity and shelf life. Overstock and expiry mean no purchase.
- **Supplier:** score = 0.65 × price premium + 0.20 × delivery time + 0.15 × quality gap.
- **Budget:** the most urgent items are funded first; items that do not fit are marked.

Risk levels: **understock (high)** if stock runs out before a delivery can arrive, **understock (medium)** below the reorder point, **expiry** if stock outlasts the shelf life, **overstock** above 3 months of demand or storage capacity.

### 3.5 Organizational Memory and the research question (`personalization.py`, `evaluation.py`)

`factor ← 0.7 × factor + 0.3 × (final quantity ÷ recommended quantity)`, learned only from confirmed accept/modify decisions and applied after 5 of them.

The model lab compares three predictors of what an organization actually orders, on simulated organizations with known habits (months 24–35 held out):

| Simulated organization | Generic MAE | Org-history MAE | Personalized MAE | Learned factor |
|---|---|---|---|---|
| Orders 25% below | 62.5 | 31.8 | **9.9** | 0.75 (true 0.75) |
| Orders 20% above | 31.4 | 62.2 | **13.5** | 1.21 (true 1.20) |
| Follows the suggestion | **19.5** | 66.8 | 20.7 | 1.01 (true 1.00) |

Personalization recovers the true habit and clearly helps when a habit exists; when there is none it is about equal to the generic model, as expected.

### 3.6 RFM (`rfm.py`)

Recency, frequency and monetary values are turned into 1–5 percentile scores (ties share a rank, so it works for any number of customers). FM = ⌊(F + M) / 2⌋. Segments follow the standard R × FM grid: Champions, Loyal Customers, Potential Loyalists, New Customers, Promising, Need Attention, About to Sleep, At Risk, Can't Lose Them, Hibernating, Lost. Each segment has a description and a recommended action. Walk-in sales are excluded.

### 3.7 Unusual purchases (`anomaly.py`)

An Isolation Forest scores each purchase by how far its unit cost and quantity are from that item's median. A flag is raised only when a plain-language reason can be given. The test with injected anomalies meets the NFR8 target of at least 70% recall.

---

## 4. Demo data

Registering with demo data creates, for the current date:

- 17 items: office and lab supplies used by departments, plus retail goods (eggs, noodles, drinks, cosmetics, rice and oil, with a Bangla item name);
- 7 suppliers, 4 departments with budgets, about 60 customers with different behaviours, about 1,000 invoices, 36 months of prices, purchases and issues, and expenses;
- a stock count chosen so the plan shows understock, overstock and expiry cases;
- *Lab Gloves* with only 4 months of history (cold start);
- six past decisions for *A4 Paper Ream* (orders about 80%) and *Instant Noodles* (about 115%), so Organizational Memory is active;
- two unusual purchases (an expensive toner order and a very large water order).

All demo data is simulated.

---

## 5. Project structure

```
backend/
  config/            settings and root URLs
  accounts/          organizations, profiles, roles, authentication, team management
  inventory/         departments, categories, items, suppliers, prices, transactions,
                     stock replay (stock.py), CSV import/export (csv_io.py)
  sales/             customers, invoices, payments, expenses
  intelligence/
    ml/              synthetic.py, features.py, forecasting.py, planning.py,
                     personalization.py, evaluation.py, rfm.py, anomaly.py, registry.py
    services.py      connects stored data to the ML code (one Analysis per request)
    demo.py          demo data generator
    models.py        ItemMemory, Recommendation, Decision, AlertDismissal
    management/commands/  train_models, seed_demo
    tests/           test_ml.py (pure ML), test_api.py (end to end)
frontend/src/
  App.jsx            navigation filtered by role permissions
  api.js, format.js
  components/        Charts.jsx (line/bar/donut/bars/sparkline), ui.jsx, icons.jsx
  pages/             Dashboard, Alerts, Inventory, Movements, Sales, Customers, Forecast,
                     Recommendations, RFM, Finance, DataIO, Settings, Auth
```

## 6. API overview

All endpoints are under `/api/` and require `Authorization: Token <token>`, except register and login.

| Endpoint | Purpose |
|---|---|
| `auth/register/`, `auth/login/`, `auth/logout/`, `auth/me/`, `auth/password/` | Account |
| `auth/organization/`, `auth/members/`, `auth/roles/` | Organization settings, team, role matrix |
| `departments/`, `categories/`, `items/`, `suppliers/`, `prices/`, `transactions/` | Inventory (CRUD) |
| `customers/`, `customers/<id>/history/`, `invoices/`, `invoices/<id>/pay/`, `expenses/` | Sales and finance records |
| `dashboard/`, `alerts/`, `anomalies/`, `finance/` | Overviews |
| `forecast/?item=`, `recommendations/`, `recommendations/suppliers/<item>/` | Forecasts and purchase plan |
| `decisions/`, `memory/` | Decisions and Organizational Memory |
| `rfm/`, `models/` (GET card, POST retrain) | RFM and model lab |
| `import/<kind>/`, `import/<kind>/template/`, `export/<kind>/` | CSV |

## 7. Security notes

Passwords are PBKDF2 hashes and must pass Django's validators. `SECRET_KEY` comes from `DJANGO_SECRET_KEY` or a generated, git-ignored file. Login and registration are rate limited, login returns one generic error, tokens are rotated on password change and deleted on logout or deactivation, and every query is scoped to the caller's organization. Before deploying: set `DJANGO_DEBUG=0`, use PostgreSQL, serve over HTTPS and set a real `DJANGO_SECRET_KEY`.

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| "Cannot reach the server" | The **ACE backend** window was closed; run `start.bat` again |
| "The database is not set up yet" / `no such table` | Close the two windows and run `start.bat`; it creates the tables |
| A terminal does not accept typing | It is running a server; open a new terminal with **+** or press Ctrl + C to stop it |
| First dashboard load is slow | The models are being trained; run `python manage.py train_models` once beforehand |
| Models fail to load after upgrading scikit-learn | They are retrained automatically, or run `python manage.py train_models` |
| Port 8000 busy | `python manage.py runserver 8001` and change the port in `frontend/vite.config.js` |
| Bangla looks broken in Excel | Exports are UTF-8 with BOM; for imports, save the CSV as *CSV UTF-8* |
