# 🎓 EduGrant – AI-Powered Scholarship Matching Platform

EduGrant is a full-stack web application that helps Indian students discover scholarships they're actually eligible for. It uses a Scikit-learn machine learning model to score every scholarship against a student's profile, and includes a Claude-powered AI Advisor chatbot to guide students through the application process.

---

## ✨ Features

- **AI-powered eligibility matching** – every scholarship is scored 0–100% against the student's profile using a trained ML model
- **Smart dashboard** – at-a-glance stats: AI matches, top award value, applications submitted, and profile completion
- **Browse 120+ real scholarships** – filter by Central Govt, State Govt, Private/NGO, and Girls Only categories, with a live eligibility breakdown for each
- **AI Scholarship Advisor** – a chat assistant (powered by Claude) that knows the student's profile and matches, and can answer questions about how to apply, required documents, and deadlines
- **Application & saved-scholarship tracking**
- **Detailed student profile** – personal, academic, and category information that drives the matching engine
- **News & updates feed** for scholarship announcements

---

## 🖼 Interface Preview

### Login
Secure email/password authentication with an option for Google sign-in.

![Login screen](screenshots/login.png)

### Dashboard
A quick overview of AI matches, top award value, submitted applications, and profile completeness, alongside the top eligible scholarships.

![Dashboard](screenshots/dashboard.png)

### Browse Scholarships
All 120 scholarships with category filters and a live eligibility breakdown (category, income, academic, and overall match) for each one.

![Browse Scholarships](screenshots/browse-scholarships.png)

### AI Scholarship Matches
A full ranked list of eligible, partially eligible, and ineligible scholarships with match percentages and the reasoning behind each score.

![AI Matches](screenshots/ai-matches.png)

### AI Scholarship Advisor
A Claude-powered chat assistant that already knows the student's profile and can answer questions about applying, documents, and deadlines.

![AI Advisor](screenshots/ai-advisor.png)

### My Profile
Personal, academic, and category details that power the AI matching engine, with a live profile-completion tracker.

![Profile](screenshots/profile.png)

---

## 🛠 Technology Stack

| Layer | Technology |
|---|---|
| Frontend | HTML5, CSS3, Vanilla JavaScript |
| Backend | Python 3.10+, Flask |
| Database | SQLite (via Python sqlite3) |
| Data Processing | Pandas, NumPy |
| AI / ML | Scikit-learn – Logistic Regression |
| AI Advisor | Claude AI |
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
├── news_fetcher.py         # Fetches scholarship news/updates
├── news_scheduler.py       # Schedules periodic news refreshes
├── requirements.txt        # Python dependencies
├── data/
│   ├── scholarships.csv    # Scholarship dataset
│   └── edugrant.db         # SQLite database (auto-created)
├── models/
│   ├── matcher.py          # Scikit-learn ML matching engine
│   └── model.pkl           # Trained Logistic Regression model (auto-created)
├── screenshots/            # Interface preview images used in this README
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
    ├── advisor.html        # AI Scholarship Advisor chat
    ├── news.html           # News & updates feed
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

120 real Indian scholarships across:
- Central Government (NSP, AICTE, INSPIRE, KVPY, CSIR, PMSSS, etc.)
- State Government (Maharashtra, Karnataka, UP, Tamil Nadu, etc.)
- Private / Corporate (HDFC, Tata, Reliance, Google, Microsoft, Adobe, etc.)
- NGO / International (Fulbright, British Council, Aga Khan, etc.)

---

## 👤 Default Test Account

Register a new account at `/register`.
No default credentials — all accounts use SHA-256 hashed passwords.