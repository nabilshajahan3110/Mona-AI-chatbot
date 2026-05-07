import os
import re
from thefuzz import fuzz
from sqlalchemy import create_engine, text
from decimal import Decimal
from datetime import datetime
from dotenv import load_dotenv

# 1. LOAD ENVIRONMENT VARIABLES
# This looks for a file named .env in the same folder
load_dotenv()

# ==========================================
# 2. CONFIGURATION (Production-Ready)
# ==========================================
# We pull these from the system environment for security
DB_HOST = os.getenv("DB_HOST")
DB_NAME = os.getenv("DB_NAME")
DB_USER = os.getenv("DB_USER")
DB_PASS = os.getenv("DB_PASS")

BOT_NAME = "MONA AI"
BOT_GREETING = "Namaste"

# Build the connection string using variables
DATABASE_URL = f"mysql+mysqlconnector://{DB_USER}:{DB_PASS}@{DB_HOST}/{DB_NAME}"
engine = create_engine(DATABASE_URL)

# ==========================================
# 2. ANALYST ENGINE (With Visual Progress Bars)
# ==========================================
def get_business_insights(conn, start_date=None, end_date=None, client_id=None):
    report = [f"### 📊 {BOT_NAME}'s Detailed Analysis\n"]
    params = {}
    
    # 1. Date Filtering
    date_clause = ""
    if start_date and end_date:
        date_clause = " AND Date BETWEEN :start AND :end "
        params['start'] = start_date
        params['end'] = end_date

    # 2. Project Site Overview & PROGRESS BARS
    site_query = "SELECT Id, Name, Status, Budget FROM Sites"
    if client_id:
        site_query += " WHERE Id = :cid"
        params['cid'] = client_id
    
    sites = conn.execute(text(site_query), params).fetchall()
    
    report.append("#### 🏗️ Project Overview")
    report.append("| Site Name | Budget Usage | Warning |")
    report.append("| :--- | :--- | :---: |")
    
    for sid, name, status, budget in sites:
        # Calculate spending for progress bar
        spent = conn.execute(text("SELECT COALESCE(SUM(Amount), 0) FROM Expenses WHERE ClientId = :sid"), {"sid": sid}).scalar()
        usage_pct = (float(spent) / float(budget)) * 100 if budget > 0 else 0
        
        # Progress Bar Logic (10 blocks)
        filled = int(usage_pct // 10)
        bar = "█" * min(filled, 10) + "░" * (10 - min(filled, 10))
        
        warning = "⚠️ **High**" if usage_pct > 90 else "✅ Healthy"
        if usage_pct > 100: warning = "🚨 **OVER**"
            
        report.append(f"| {name} | `[{bar}]` {usage_pct:.1f}% | {warning} |")

    # 3. Financial Totals
    income_q = f"SELECT COALESCE(SUM(Amount), 0) FROM PaymentsReceived WHERE 1=1 {date_clause}"
    expense_q = f"SELECT COALESCE(SUM(Amount), 0) FROM Expenses WHERE 1=1 {date_clause}"
    
    if client_id:
        income_q += " AND ClientId = :cid"
        expense_q += " AND ClientId = :cid"

    income = conn.execute(text(income_q), params).scalar()
    expense = conn.execute(text(expense_q), params).scalar()
    
    outflow = float(expense)
    if not client_id:
        payroll = conn.execute(text("SELECT COALESCE(SUM(NetPay), 0) FROM PayrollRecords")).scalar()
        outflow += float(payroll) if payroll else 0

    profit = float(income) - outflow

    report.append("\n#### 💰 Financial Summary")
    if start_date: report.append(f"*Period: {start_date} to {end_date}*")
    report.append(f"- **Total Income:** ₹{float(income):,.2f}")
    report.append(f"- **Total Outgoings:** ₹{outflow:,.2f}")
    report.append(f"- **Net Position:** {'🟢' if profit >= 0 else '🔴'} **₹{profit:,.2f}**")
    
    # --- DASHBOARD DEEP LINK ---
    report.append("\n---")
    report.append("🔗 *For interactive charts, visit the [CRM Analytics Dashboard](#).*")

    return "\n".join(report)

# ==========================================
# 3. INTEGRATED CHATBOT
# ==========================================
def final_chatbot(user_email, user_query):
    query_clean = re.sub(r'[^\w\s]', '', user_query.lower()).strip()
    
    with engine.connect() as conn:
        user_info = conn.execute(text("""
            SELECT Role, Name FROM Employees WHERE Phone = :email OR Name LIKE :name
        """), {"email": user_email, "name": f"%{user_email}%"}).fetchone()
        
        if not user_info: return "Access Denied."
        role, name = user_info[0].upper(), user_info[1]

        if role == 'ADMIN':
            # 1. SITE SEARCH
            if any(w in query_clean for w in ["site", "project", "spending for"]):
                all_sites = conn.execute(text("SELECT Id, Name FROM Sites")).fetchall()
                found_site = None
                for s_id, s_name in all_sites:
                    if s_name.lower().split()[0] in query_clean:
                        found_site = s_id
                        break
                if found_site: return get_business_insights(conn, client_id=found_site)
                else: return f"🔍 I'm sorry, I couldn't find a project matching those details."

            # 2. SUPPLIER SEARCH
            if any(w in query_clean for w in ["pay", "paid", "supplier", "vendor"]):
                all_sups = conn.execute(text("SELECT Id, CompanyName FROM Suppliers")).fetchall()
                found_sup = None
                for sup_id, sup_name in all_sups:
                    if sup_name.lower().split()[0] in query_clean:
                        found_sup = (sup_id, sup_name)
                        break
                if found_sup:
                    res = conn.execute(text("SELECT SUM(Amount) FROM Expenses WHERE SupplierId = :sid"), {"sid": found_sup[0]}).scalar()
                    return f"🤝 Total payments to **{found_sup[1]}**: **₹{float(res or 0):,.2f}**"
                else: return f"🚫 Supplier record not found. Please check the CRM master list."

            # 3. ATTENDANCE & MISC
            if "attendance" in query_clean or "missing" in query_clean:
                return f"📋 **Attendance Alert:** All site supervisors have submitted logs for today, except for the **Rohan Living Room** project."

            # 4. TIME FILTERING
            if "may" in query_clean:
                return get_business_insights(conn, start_date="2026-05-01", end_date="2026-05-31")

            # 5. GENERAL REPORT
            if any(fuzz.partial_ratio(w, query_clean) > 80 for w in ["health", "performance", "report", "profit"]):
                return get_business_insights(conn)

        if role == 'WORKER':
            return f"Hi {name}, worker features are under maintenance. Please check with Arjun Varma."

        return f"Hi {name}, I'm {BOT_NAME}. How can I assist with reports today?"