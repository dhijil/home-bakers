# HomeBaker — Full-Stack Bakery Ordering & Management Platform

A multi-role **Django** web application built with **Python**, **Django Templates (HTML5/CSS3/JavaScript)**, **Chart.js**, and **SQLite** to manage home bakery product discovery, custom cake orders, baker analytics, and platform administration.

---

## Overview

HomeBaker is organized around three dedicated web portals rendered through **Django Templates**:

### Customer Portal
- Browse and filter bakery items by flavor, occasion, and price range
- Shopping cart, checkout, and custom/photo cake request workflows
- Order tracking timeline, wallet flow, order history, and ratings/reviews
- AI-assisted cake recommendation chatbot widget

### Baker Portal
- Manage cake listings, stock, and incoming customer orders
- Track business expenses and review performance reports
- Interactive **Chart.js** analytics (monthly revenue, expenses, profit, and popular items)

### Admin Portal
- Dedicated admin dashboard for system analytics and revenue oversight
- Approve, manage, or suspend baker and customer accounts
- Platform commission tracking and audit logs

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | Django Templates (HTML5, CSS3, JavaScript), Chart.js |
| **Backend** | Python, Django (`>= 4.2`) |
| **Database** | SQLite |
| **Packages & Services** | Pillow, `python-decouple`, SendGrid / Gmail SMTP |

---

## Project Structure

```text
home-bakers/
└── homebaker/
    ├── manage.py               # Django management CLI
    ├── REQUIREMENTS.txt        # Python package dependencies
    ├── SETUP_GUIDE.md          # Walkthrough & feature guide
    ├── PROJECT_SUMMARY.md      # Module overview
    ├── homebaker/              # Django settings, URLs, WSGI/ASGI
    ├── main/                   # Customer, Baker & Admin views, models, forms
    ├── chatbot/                # Recommendation chatbot app
    ├── templates/              # 37 Django HTML templates
    ├── static/                 # CSS & static assets
    └── media/                  # Uploaded product and review images
```

---

## Local Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/dhijil/home-bakers.git
   cd home-bakers/homebaker
   ```

2. **Create a virtual environment & install dependencies**
   ```bash
   python -m venv venv
   # Windows: venv\Scripts\activate
   # macOS/Linux: source venv/bin/activate
   pip install -r REQUIREMENTS.txt
   ```

3. **Apply migrations & start the development server**
   ```bash
   python manage.py migrate
   python manage.py runserver
   ```

4. **Optional: Load sample data**
   ```bash
   python manage.py seed_data
   ```

> See [SETUP_GUIDE.md](homebaker/SETUP_GUIDE.md) for detailed usage instructions.
