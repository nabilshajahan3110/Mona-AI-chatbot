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
# 2. ANALYST ENGINE
# ==========================================
def get_business_insights(conn, client_id=None):
    report = [f"### 📊 {BOT_NAME}'s Detailed Analysis\n"]
    
    # Strict Site Fetching
    site = conn.execute(text("SELECT Id, Name, Budget FROM Sites WHERE Id = :cid"), {"cid": client_id}).fetchone()
    if not site: return "❌ Site data not found."
    
    s_id, s_name, budget = site
    spent = conn.execute(text("SELECT COALESCE(SUM(Amount), 0) FROM Expenses WHERE ClientId = :sid"), {"sid": s_id}).scalar()
    
    # 🏗️ Project Overview
    report.append("#### 🏗️ Project Overview")
    report.append("| Site Name | Budget Usage | Warning |")
    report.append("| :--- | :--- | :---: |")
    
    budget_val = float(budget) if budget else 0
    usage_pct = (float(spent) / budget_val) * 100 if budget_val > 0 else 0
    
    # Progress Bar Calculation
    filled = int(min(usage_pct // 10, 10))
    bar = "█" * filled + "░" * (10 - filled)
    
    warning = "⚠️ **High**" if usage_pct > 90 else "✅ Healthy"
    if usage_pct > 100: warning = "🚨 **OVER**"
    
    report.append(f"| {s_name} | `[{bar}]` {usage_pct:.1f}% | {warning} |")

    # 📝 Activities (STRICTLY SITE-LOCKED)
    report.append("\n#### 📝 Recent Site Activities")
    logs = conn.execute(text("""
        SELECT ActivityDate, Description, Status 
        FROM Activities WHERE SiteId = :sid 
        ORDER BY ActivityDate DESC LIMIT 2
    """), {"sid": s_id}).fetchall()
    
    if logs:
        for d_date, desc, d_status in logs:
            icon = "✅" if d_status == 'Completed' else "🕒" if d_status == 'Pending' else "🚨"
            report.append(f"- *{d_date}*: {icon} {desc}")
    else:
        report.append("- *No recent activity logs found for this project.*")

    # 💰 Financials
    income = conn.execute(text("SELECT COALESCE(SUM(Amount), 0) FROM PaymentsReceived WHERE ClientId = :cid"), {"cid": s_id}).scalar()
    profit = float(income) - float(spent)
    report.append(f"\n#### 💰 Financial Summary\n- **Net Position:** {'🟢' if profit >= 0 else '🔴'} **₹{profit:,.2f}**")
    
    return "\n".join(report)

# ==========================================
# 3. INTEGRATED CHATBOT (CALIBRATED VERSION)
# ==========================================
def final_chatbot(user_email, user_query):
    query_clean = user_query.lower().strip()
    
    with engine.connect() as conn:
        # User Authentication
        user_info = conn.execute(text("""
            SELECT Role, Name FROM Employees WHERE Phone = :e OR Name LIKE :n
        """), {"e": user_email, "n": f"%{user_email}%"}).fetchone()
        
        if not user_info: return "Access Denied."
        role, name = user_info[0].upper(), user_info[1]

        if role == 'ADMIN':
            # --- STEP 1: CALIBRATED MATCHING ---
            all_sites = conn.execute(text("SELECT Id, Name FROM Sites")).fetchall()
            potential_matches = []

            for s_id, s_name in all_sites:
                s_name_lower = s_name.lower()
                
                # Base fuzzy score
                score = fuzz.partial_ratio(s_name_lower, query_clean)
                
                # A: SUBSTRING MATCH BOOST
                # If a significant word from the query is found in the site name
                query_words = query_clean.split()
                for word in query_words:
                    if len(word) > 3 and word in s_name_lower:
                        score += 35 

                # B: UNIQUE IDENTIFIER BONUS
                # Massive boost for specific project markers
                unique_keywords = [w for w in s_name_lower.split() if w not in ['project', 'site', 'floor', 'reno']]
                if any(word in query_clean for word in unique_keywords):
                    score += 50

                # Threshold lowered to 70 to handle shorter/generic queries like "Villa"
                if score > 70:
                    potential_matches.append((score, s_id, s_name))

            # SORT AND CAPTURE THE WINNER
            target_id = None
            target_name = None
            if potential_matches:
                potential_matches.sort(key=lambda x: x[0], reverse=True)
                target_id = potential_matches[0][1]
                target_name = potential_matches[0][2]

            # --- STEP 2: INTENT DISPATCHER ---
            if target_id is not None:
                # Update Intent
                if any(w in query_clean for w in ["happen", "update", "log", "doing", "activity", "status"]):
                    log_query = text("""
                        SELECT Description FROM Activities 
                        WHERE SiteId = :sid 
                        ORDER BY ActivityDate DESC LIMIT 1
                    """)
                    log = conn.execute(log_query, {"sid": target_id}).fetchone()
                    
                    if log: return f"🏗️ **Latest for {target_name}:** {log[0]}"
                    return f"📝 No logs found for **{target_name}**."
                
                # Financial Intent
                if any(w in query_clean for w in ["report", "budget", "spend", "financial", "detail", "site"]):
                    return get_business_insights(conn, client_id=target_id)

            # --- STEP 3: FALLBACKS ---
            if any(w in query_clean for w in ["overall", "performance", "profit"]):
                return "📈 Summarizing overall company performance..."

        return f"Namaste {name}. I couldn't identify the project. Try 'Bachchan report' or 'TechPark update'."