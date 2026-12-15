# AgriLoop — Agricultural Machinery & Crop Residue Marketplace

AgriLoop is a web-based circular agriculture platform designed for Indian farmers to rent/share agricultural machinery and exchange crop residue materials directly within their local region.

---

## Key Features

* **Machinery Rental & Sharing (`Equipment Marketplace`)**
  * Browse, search, and filter available farm equipment by location, category, and pricing.
  * List personal farm machinery with photos, hourly/daily rates, and availability status.
* **Crop Residue Exchange (`Material Marketplace`)**
  * Trade agricultural by-products and crop residues (e.g., straw, husk, stalks) to reduce stubble burning and create extra farm income.
  * Track available stock quantities with automatic stock deduction upon order completion.
* **Smart Matching Engine (`matching`)**
  * Recommends relevant equipment and crop residue listings based on location, crop/material needs, and availability.
* **Role-Based Dashboards & Order Tracking**
  * **Farmer Dashboard:** Manage profile/address, incoming and outgoing orders, watchlist items, and active listings.
  * **Order & Request Tracker:** Visual step-by-step order progress, fulfillment/pickup slot scheduling, and role-scoped visibility for buyers, owners, and admins.
  * **Admin Dashboard:** Platform KPIs, interactive Chart.js analytics, CSV data exports, user/listing moderation, and feedback review.
* **Security & Session Controls**
  * Role-based authentication and automatic logout on browser close (`SESSION_EXPIRE_AT_BROWSER_CLOSE = True`).

---

## Tech Stack

* **Backend:** Python 3, Django
* **Database:** MongoDB (`pymongo`) + SQLite (`db.sqlite3` for Django auth/sessions)
* **Frontend:** HTML5, CSS3, Bootstrap 5, Bootstrap Icons, Chart.js
* **Architecture & Design:** UML diagrams included in `UML_diagram/`

---

## Project Structure

```text
agriloop/
├── agriloop_core/        # Django project settings, URLs, WSGI/ASGI
├── portal/               # Core marketplace views, forms, templates, management commands
├── matching/             # Smart matching & scoring logic
├── UML_diagram/          # ER, Use Case, Class, Activity, Sequence, and Collaboration diagrams
├── media/                # User-uploaded listing images (ignored in Git)
├── manage.py
└── .gitignore
