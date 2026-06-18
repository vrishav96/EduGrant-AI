# 🎓 EduGrant – AI Scholarship Matching Platform

A full-stack scholarship matching web application built with Python + Flask,
Scikit-learn ML, SQLite, Pandas, NumPy, HTML5/CSS3/JavaScript.

---

## 🛠 Technology Stack

| Layer | Technology |
|---|---|
| Frontend | HTML5, CSS3, Vanilla JavaScript |
| Backend | Python 3.10+, Flask |
| Database | SQLite (via Python sqlite3) |
| Data Processing | Pandas, NumPy |
| AI / ML | Scikit-learn – Logistic Regression |
| Dev Tools | VS Code, GitHub |

---

## 🚀 Quick Start

### 1. Install Python dependencies
```bash
pip install -r requirements.txt
```

### 2. Run the application
```bash
python app.py
```

### 3. Open in browser
```
http://127.0.0.1:5000
```

---

## 📁 Project Structure

```
edugrant/
├── app.py                  # Main Flask application
├── database.py             # SQLite DB setup & all CRUD helpers
├── requirements.txt        # Python dependencies
├── data/
│   ├── scholarships.csv    # 85 scholarship dataset
│   └── edugrant.db         # SQLite database (auto-created)
├── models/
│   ├── matcher.py          # Scikit-learn ML matching engine
│   └── model.pkl           # Trained Logistic Regression model (auto-created)
└── templates/
    ├── base.html           # Sidebar layout, CSS, shared JS
    ├── auth.html           # Login + Register pages
    ├── dashboard.html      # Main dashboard
    ├── matches.html        # AI Match results
    ├── scholarships.html   # Browse all scholarships
    ├── scholarship_detail.html  # Single scholarship view
    ├── applications.html   # Application tracker
    ├── saved.html          # Saved scholarships
    ├── notifications.html  # Notification centre
    └── profile.html        # Student profile form
```

---

## 🤖 How the ML Matching Works

1. **Feature Engineering** – Each student-scholarship pair is encoded into a 10-feature vector:
   - Category match (OBC/SC/ST/General/Minority)
   - Income eligibility
   - Education level match
   - Field of study match
   - Gender filter (girls-only)
   - CGPA score (normalized)
   - Provider type score
   - State scope match
   - Entrance exam eligibility
   - Achievements bonus

2. **Training Data** – 2,000 synthetic student-scholarship examples are generated using `numpy.random` and labelled based on hard eligibility rules + soft scoring.

3. **Model** – `sklearn.linear_model.LogisticRegression` wrapped in a `Pipeline` with `StandardScaler`. Trained once, cached as `model.pkl`.

4. **Scoring** – Each scholarship gets a 0–100% match score:
   - Hard gates must pass (category, income, level, gender, state)
   - If all pass: `score = 40 + (ML_probability × 60)`
   - If any fail: `score = (gates_passed / 5) × 40`

5. **Status Labels**:
   - `≥75%` → ✓ Eligible
   - `45–74%` → ~ Partially Eligible
   - `<45%` → ✗ Not Eligible

---

## 📊 Dataset

85 real Indian scholarships across:
- Central Government (NSP, AICTE, INSPIRE, KVPY, CSIR, PMSSS, etc.)
- State Government (Maharashtra, Karnataka, UP, Tamil Nadu, etc.)
- Private / Corporate (HDFC, Tata, Reliance, Google, Microsoft, etc.)
- NGO / International (Fulbright, British Council, Aga Khan, etc.)

---

## 👤 Default Test Account

Register a new account at `/register`.
No default credentials — all accounts use SHA-256 hashed passwords.
