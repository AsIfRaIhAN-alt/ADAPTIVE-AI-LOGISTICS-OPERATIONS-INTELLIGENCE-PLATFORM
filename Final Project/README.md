<p align="center"><img src="frontend/public/ace-procurement-logo.png" width="640" alt="ACE Procurement Intelligence"></p>

# ACE ProcureIQ
### Procurement, Sales and Demand Intelligence for Educational Institutions and Campus Shops

ACE ProcureIQ is a web-based procurement and inventory intelligence system designed to help educational institutions, campus shops, laboratories, and departments manage their purchasing, inventory, sales, suppliers, and financial activities more efficiently.

The system combines inventory management, demand forecasting, supplier price prediction, and machine-learning-based recommendations to support better purchasing decisions.

Instead of relying entirely on manual records and estimations, ACE ProcureIQ provides data-driven insights that help organizations understand what they need to purchase, when they should purchase it, how much they should order, and which supplier may be the most suitable.

---

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Problem Statement](#2-problem-statement)
3. [Project Objectives](#3-project-objectives)
4. [Key Features](#4-key-features)
5. [User Roles](#5-user-roles)
6. [Technology Stack](#6-technology-stack)
7. [System Architecture](#7-system-architecture)
8. [Machine Learning and Intelligence](#8-machine-learning-and-intelligence)
9. [Database Overview](#9-database-overview)
10. [Project Structure](#10-project-structure)
11. [Installation and Setup](#11-installation-and-setup)
12. [Running the Application](#12-running-the-application)
13. [Demo Accounts](#13-demo-accounts)
14. [Running Tests](#14-running-tests)
15. [Security](#15-security)
16. [Limitations](#16-limitations)
17. [Future Enhancements](#17-future-enhancements)
18. [Author Information](#18-author-information)

---

## 1. Project Overview

ACE ProcureIQ is designed to modernize procurement and inventory management by combining traditional business operations with intelligent data analysis.

The platform provides a centralized environment where users can manage stock movements, purchases, sales, suppliers, customers, budgets, and expenses.

Its machine-learning capabilities analyze historical data to generate demand forecasts, predict supplier price movements, identify inventory risks, and recommend purchasing quantities.

The system also includes an Organizational Memory feature that learns from previous purchasing decisions and adapts future recommendations to an organization's purchasing habits.

**Main idea:** Help organizations move from reactive purchasing to informed, predictive, and data-supported procurement management.

---

## 2. Problem Statement

Many educational institutions and campus shops still depend on spreadsheets, paper registers, and manual estimations to manage their procurement activities.

This approach creates several challenges:

- **Unplanned purchasing:** Organizations often purchase supplies without accurately estimating future demand.
- **Inventory problems:** Overstocking and stock shortages can affect daily operations.
- **Price uncertainty:** Supplier price changes make it difficult to identify suitable purchasing times.
- **Limited financial visibility:** Manual budget and expense tracking makes financial planning difficult.
- **Lack of historical analysis:** Previous purchasing decisions are not always properly recorded or analyzed.
- **Inefficient supplier selection:** Comparing supplier prices, delivery times, and quality manually can be time-consuming.

ACE ProcureIQ addresses these challenges through centralized record management, forecasting, automated analysis, and explainable purchasing recommendations.

---

## 3. Project Objectives

The main objectives of ACE ProcureIQ are:

1. Maintain reliable records of inventory, purchases, stock movements, sales, and customers.
2. Forecast future product demand using historical data.
3. Predict supplier price movements to support better purchasing decisions.
4. Generate purchasing recommendations based on demand, stock levels, budget, and supplier information.
5. Provide role-based access for different organizational users.
6. Improve financial visibility through budget utilization, expense tracking, and profit analysis.
7. Learn from previous purchasing decisions through Organizational Memory.
8. Provide a more transparent and efficient procurement management process.

---

## 4. Key Features

### 4.1 Inventory Management
- Manage inventory items and categories.
- Maintain supplier information and supplier prices.
- Record purchases, stock issues, and physical stock counts.
- Track inventory movements.
- Identify understock, overstock, and expiry risks.

### 4.2 Procurement Management
- Generate intelligent purchase recommendations.
- Calculate suggested purchasing quantities.
- Compare suppliers based on price, delivery time, and quality.
- Create purchase orders.
- Track purchase order status and goods receipt.
- Consider existing orders when generating new recommendations.

### 4.3 Demand Forecasting
- Forecast item demand for the next three months.
- Display an 80% forecast range.
- Compare machine learning predictions with simpler forecasting methods.
- Provide confidence information for items with limited historical records.

### 4.4 Supplier Price Forecasting
- Predict supplier price movements one to three months ahead.
- Identify potential price increases and decreases.
- Provide purchasing-time recommendations.
- Display seasonal purchasing information.

### 4.5 Organizational Memory
- Learn from previous purchasing decisions.
- Analyze the relationship between recommended and actual purchasing quantities.
- Adapt future recommendations according to organizational purchasing habits.
- Allow users to review and manage learned information.

### 4.6 Sales and Customer Management
- Maintain customer records.
- Generate sales invoices.
- Support cash, partial, and credit payments.
- Track outstanding customer balances.
- Analyze customer purchasing behavior.

### 4.7 RFM Customer Segmentation
The system uses RFM analysis to classify customers based on:

- Recency
- Frequency
- Monetary Value

This helps organizations understand customer behavior and identify opportunities for personalized offers.

### 4.8 Budget and Financial Management
- Manage organizational and departmental budgets.
- Track expenses.
- Monitor budget utilization.
- Generate cash-flow forecasts.
- Analyze profit and loss.
- Identify profitable and underperforming products.

### 4.9 Alerts and Risk Detection
- Inventory-related alerts.
- Supplier price alerts.
- Budget-related alerts.
- Unusual purchasing detection.
- Market price notifications.

### 4.10 What-if Planning
Allows users to evaluate alternative purchasing situations by changing demand assumptions or available budgets and comparing the resulting purchasing plans.

### 4.11 Market Price Watch
Uses publicly available Bangladesh Trade Corporation (TCB) daily price reports to monitor selected market prices.

---

## 5. User Roles

ACE ProcureIQ supports five organizational roles.

| Role | Responsibilities |
|---|---|
| System Administrator | Manages users, roles, organization settings, and administrative functions. |
| Administrator / Manager | Oversees organizational operations, procurement, inventory, and financial activities. |
| Procurement / Store Officer | Manages inventory, suppliers, purchases, stock movements, and purchase orders. |
| Finance / Accounts | Manages expenses, budgets, payments, financial records, and customer analysis. |
| Department Head | Monitors departmental requirements, budgets, and purchasing recommendations. |

Each role receives access according to its assigned permissions.

---

## 6. Technology Stack

The project uses the following technologies:

### Frontend
- React 18
- Vite 5
- JavaScript
- JSX
- HTML and CSS
- SVG-based charts

### Backend
- Python 3.12
- Django 5
- Django REST Framework
- Token Authentication

### Machine Learning
- Scikit-learn
- NumPy
- Gradient Boosting
- Joblib

### Database
- SQLite
- Django ORM

PostgreSQL is recommended for production deployment.

### Additional Libraries and Tools
- OpenPyXL
- xlrd
- Git and GitHub
- VS Code

---

## 7. System Architecture

ACE ProcureIQ follows a three-tier web application architecture.

### Presentation Layer
The React frontend provides the user interface, dashboards, forms, charts, and navigation.

### Application Layer
The Django REST Framework backend handles:
- Authentication and authorization.
- API requests and responses.
- Data validation.
- Business logic.
- Inventory and procurement operations.
- Machine-learning service integration.

### Data Layer
The database stores organizational information, user profiles, inventory records, suppliers, purchases, sales, financial records, and forecasting information.

Machine-learning models are stored separately using Joblib.

### Request Flow

1. A user accesses the React application.
2. The user authenticates through the Django backend.
3. The backend validates the user's identity and permissions.
4. API requests are processed through the appropriate backend services.
5. The database provides the required information.
6. Machine-learning services perform forecasting and analysis when required.
7. The backend returns JSON responses.
8. React displays the information to the user.

---

## 8. Machine Learning and Intelligence

Machine learning is one of the major components of ACE ProcureIQ.

The system uses historical and simulated data to train models and generate predictions.

### Demand Forecasting

The demand forecasting module predicts future item requirements using Gradient Boosting.

It generates:
- Three-month demand forecasts.
- An 80% forecast range.
- Item-level forecast accuracy information.

### Price Forecasting

The price forecasting module estimates supplier price movements for one to three months ahead.

It helps users identify possible price increases or decreases and make better purchasing decisions.

### Inventory Risk Detection

The system classifies inventory conditions into categories such as:

- Understock
- Overstock
- Expiry Risk
- Healthy

### Organizational Memory

Organizational Memory learns purchasing patterns from confirmed user decisions.

After five confirmed decisions for an item, the learned purchasing factor can influence future recommendations.

### Model Evaluation

The project evaluates its forecasting models against baseline approaches using held-out data.

| Evaluation | Model Result | Baseline |
|---|---:|---:|
| Demand forecasting error (WAPE) | 16.0% | 18.6% |
| Three-month price forecasting error | 3.83 percentage points | 6.32 percentage points |
| Price direction accuracy | 87.1% | — |

These results are based on the project's simulated evaluation data and should not be interpreted as guaranteed accuracy on real-world organizational data.

---

## 9. Database Overview

ACE ProcureIQ uses a relational database managed through Django ORM.

The database contains 23 tables and 185 fields, including Django authentication and token tables.

The database supports:

- User accounts and organizational profiles.
- Departments and categories.
- Inventory items and suppliers.
- Supplier price history.
- Stock transactions.
- Customers and sales invoices.
- Invoice line items.
- Expenses and payments.
- Purchase recommendations.
- Organizational Memory.
- Purchase orders and purchase order lines.
- Forecast snapshots and market price information.

The database uses primary keys, foreign keys, relationships, and constraints to maintain data consistency.

Organization-level data isolation is implemented to prevent users from accessing another organization's records.

---

## 10. Project Structure

The main project directories are organized as follows:

```text
ACE-ProcureIQ/
│
├── backend/
│   ├── accounts/
│   ├── inventory/
│   ├── sales/
│   ├── intelligence/
│   ├── ml_store/
│   ├── manage.py
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── package.json
│   ├── vite.config.js
│   └── index.html
│
├── start.bat
├── reset_demo.bat
├── README.md
└── .gitignore
```

**Note:** This is a high-level overview of the main project components. Individual directories may contain additional files, configurations, and supporting modules.

---

## 11. Installation and Setup

### System Requirements

Before installing the project, make sure the following software is available:

- Python 3.12
- Node.js LTS
- npm
- Modern web browser
- Visual Studio Code (recommended)
- Approximately 500 MB of free disk space

### Option 1: Windows Quick Start

The project includes a Windows startup script.

1. Download or clone the project repository.
2. Extract the project folder.
3. Open the `ACE-ProcureIQ` folder.
4. Double-click `start.bat`.
5. Wait for the backend and frontend environments to initialize.
6. Open the browser at:

```text
http://localhost:5173
```

7. Select **Register an Organization**.
8. Complete the registration process.
9. Keep the sample-data option enabled if you want to explore the demonstration data.

The startup script handles environment creation, dependency installation, database setup, model training, and application startup.

### Option 2: Manual Installation

#### Step 1: Open the Project

Open the extracted project folder in Visual Studio Code.

#### Step 2: Set Up the Backend

Open a terminal and run:

```bash
cd backend
```

Create a Python virtual environment:

```bash
python -m venv venv
```

Activate the environment.

**Windows:**

```bash
venv\Scripts\activate
```

**macOS / Linux:**

```bash
source venv/bin/activate
```

Install backend dependencies:

```bash
pip install -r requirements.txt
```

#### Step 3: Configure the Database

Run:

```bash
python manage.py makemigrations accounts inventory sales intelligence
```

Then:

```bash
python manage.py migrate
```

#### Step 4: Train the Machine Learning Models

Run:

```bash
python manage.py train_models
```

This command trains the models and creates the model store.

#### Step 5: Start the Backend Server

Run:

```bash
python manage.py runserver
```

The backend will be available at:

```text
http://127.0.0.1:8000
```

#### Step 6: Set Up the Frontend

Open a second terminal.

Navigate to the frontend directory:

```bash
cd frontend
```

Install the frontend dependencies:

```bash
npm install
```

Start the frontend development server:

```bash
npm run dev
```

The frontend will be available at:

```text
http://localhost:5173
```

---

## 12. Running the Application

After starting both the backend and frontend:

1. Open your browser.
2. Visit `http://localhost:5173`.
3. Register a new organization or use the demonstration setup.
4. Log in using your account.
5. Explore the dashboard and available modules.
6. Add inventory items and supplier information.
7. Record purchasing and stock transactions.
8. Explore forecasting, purchasing recommendations, financial analysis, and other available features.

The application uses the Django backend for data processing and the React frontend for displaying information.

---

## 13. Demo Accounts

The project provides a management command for creating demonstration accounts.

Run the following command from the backend directory:

```bash
python manage.py seed_demo --password "Choose-A-Strong-Pass1"
```

This creates the following demonstration users:

| Username | Role |
|---|---|
| demo_admin | System Administrator |
| demo_manager | Administrator / Manager |
| demo_procurement | Procurement / Store Officer |
| demo_finance | Finance / Accounts |
| demo_dept_head | Department Head |

All demonstration accounts use the password supplied in the command.

**Important:** Replace demonstration credentials with secure credentials before using the application in a real environment.

---

## 14. Running Tests

ACE ProcureIQ includes automated tests for important system functionalities.

### Run All Backend Tests

From the backend directory:

```bash
python manage.py test
```

The project report records 72 automated backend tests.

### Run Machine Learning Tests Separately

```bash
python -m unittest intelligence.tests.test_ml
```

These tests focus on the machine-learning core and can run independently of the database.

Testing covers areas including:
- Authentication and permissions.
- Inventory management.
- Stock movement validation.
- Procurement operations.
- Data integrity.
- Forecasting and machine-learning functionality.
- Financial operations.
- Organizational data isolation.

---

## 15. Security

Security and data protection are important parts of ACE ProcureIQ.

The application includes:

- Token-based authentication.
- Secure password hashing using Django's password-hashing system.
- Password validation.
- Role-based access control.
- Organization-level data isolation.
- Backend input validation.
- Permission checks for protected API operations.
- Protection against invalid stock and financial transactions.

The backend validates requests before processing them to maintain data consistency and prevent unauthorized operations.

---

## 16. Limitations

Although ACE ProcureIQ provides several intelligent procurement features, the current version has some limitations:

1. Machine-learning models are initially trained using simulated data.
2. Forecast accuracy on real organizational data depends on the quality and availability of historical records.
3. The TCB market price report primarily covers selected staple food products.
4. Some model administration functions are available through administrative APIs and commands rather than dedicated user-interface screens.
5. The current implementation uses SQLite, which is suitable for demonstration and development but should be replaced with PostgreSQL for production deployment.
6. The system prepares purchase orders but does not automatically place orders or make supplier payments.

---

## 17. Future Enhancements

The following improvements are planned for future development:

- Natural-language AI assistant for procurement-related questions.
- Improved forecasting through real organizational purchasing data.
- Advanced machine-learning model monitoring.
- Dedicated model-quality and retraining dashboard.
- Direct supplier communication through email and messaging integrations.
- Multi-branch inventory management.
- Multi-currency support.
- Expanded market price monitoring.
- Additional reporting and business intelligence features.

These enhancements aim to make ACE ProcureIQ more scalable, intelligent, and useful for larger organizations.

---

## 18. Author Information

**Md Asif Raihan**  
**Student ID:** 241-35-340

**Project Name:** ACE ProcureIQ  
**Course:** SE331 – Software Engineering Design Capstone

This project was developed as an academic capstone project to demonstrate the practical application of software engineering, full-stack web development, database management, machine learning, and system integration.

The goal is to provide a practical and intelligent solution for improving procurement and inventory management in educational institutions and campus-based businesses.

---

## License

This project was developed for academic and educational purposes.

Please contact the author before redistributing or using the project commercially.
