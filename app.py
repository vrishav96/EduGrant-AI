"""
EduGrant – Main Flask Application
Run: python app.py
"""

import os, sys, json, csv
sys.path.insert(0, os.path.dirname(__file__))

import pandas as pd
from flask import (Flask, render_template, request, redirect, url_for,
                   session, jsonify, flash)
from database import (init_db, create_user, verify_password, get_user_by_id,
                      get_profile, save_profile, profile_completion,
                      get_applications, add_application, remove_application,
                      update_application_status, get_saved, toggle_saved,
                      get_notifications, add_notification,
                      mark_notifications_read, get_match_cache, save_match_cache,
                      get_news_cache, save_news_cache)
from models.matcher import load_model, match_scholarships
from news_fetcher import get_personalised_news, STATIC_NEWS, cache_is_fresh
from news_scheduler import start_scheduler

app = Flask(__name__)
app.secret_key = 'edugrant_secret_key_2025'

# ─── Load Scholarships ───────────────────────
DATA_PATH = os.path.join(os.path.dirname(__file__), 'data', 'scholarships.csv')

def load_scholarships():
    df = pd.read_csv(DATA_PATH)
    df = df.fillna('')
    return df

scholarships_df = load_scholarships()

# ─── Load / Train ML Model ───────────────────
ml_model = load_model(scholarships_df)

# ─── Init DB ─────────────────────────────────
init_db()

# ─────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────
def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        # Verify user still exists in DB (handles stale sessions after DB reset)
        if not get_user_by_id(session['user_id']):
            session.clear()
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


def current_user():
    if 'user_id' not in session:
        return None
    return get_user_by_id(session['user_id'])


def get_unread_count():
    if 'user_id' not in session:
        return 0
    notifs = get_notifications(session['user_id'])
    return sum(1 for n in notifs if not n['is_read'])


def scholarship_by_id(sch_id):
    row = scholarships_df[scholarships_df['id'] == int(sch_id)]
    if row.empty:
        return None
    return row.iloc[0].to_dict()


# ─────────────────────────────────────────────
# Auth Routes
# ─────────────────────────────────────────────
@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        user = verify_password(email, password)
        if user:
            session['user_id'] = user['id']
            session['user_name'] = user['name']
            return redirect(url_for('dashboard'))
        flash('Invalid email or password.', 'error')
    return render_template('auth.html', view='login')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')
        if not name or not email or not password:
            flash('All fields are required.', 'error')
        elif password != confirm:
            flash('Passwords do not match.', 'error')
        elif len(password) < 6:
            flash('Password must be at least 6 characters.', 'error')
        else:
            user = create_user(name, email, password)
            if user:
                session['user_id'] = user['id']
                session['user_name'] = user['name']
                return redirect(url_for('dashboard'))
            flash('Email already registered.', 'error')
    return render_template('auth.html', view='register')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


# ─────────────────────────────────────────────
# Dashboard
# ─────────────────────────────────────────────
@app.route('/dashboard')
@login_required
def dashboard():
    user = current_user()
    profile = get_profile(user['id'])
    completion = profile_completion(profile)
    apps = get_applications(user['id'])
    saved = get_saved(user['id'])
    cached = get_match_cache(user['id']) or []
    eligible = [m for m in cached if m['status'] == 'eligible']
    top_matches = cached[:3]
    amounts = []
    for m in eligible:
        s = scholarship_by_id(m['scholarship_id'])
        if s and s.get('amount'):
            try:
                amounts.append(float(s['amount']))
            except:
                pass
    top_amount = int(max(amounts)) if amounts else 0
    unread = get_unread_count()
    return render_template('dashboard.html',
        user=user, profile=profile, completion=completion,
        apps=apps, saved=saved, top_matches=top_matches,
        eligible_count=len(eligible), top_amount=top_amount,
        unread=unread, scholarships_df=scholarships_df)


# ─────────────────────────────────────────────
# AI Matches
# ─────────────────────────────────────────────
@app.route('/matches')
@login_required
def matches():
    user = current_user()
    profile = get_profile(user['id'])
    cached = get_match_cache(user['id']) or []
    apps = get_applications(user['id'])
    saved = get_saved(user['id'])
    applied_ids = [a['scholarship_id'] for a in apps]
    unread = get_unread_count()
    return render_template('matches.html',
        user=user, profile=profile, matches=cached,
        applied_ids=applied_ids, saved_ids=saved,
        unread=unread, scholarships_df=scholarships_df)


@app.route('/run-match', methods=['POST'])
@login_required
def run_match():
    user = current_user()
    profile = get_profile(user['id'])
    if not profile or not profile.get('category'):
        return jsonify({'error': 'Please complete your profile first.'}), 400

    results = match_scholarships(profile, scholarships_df, ml_model)

    # Serialize for cache (only store essential data)
    cache_data = []
    for r in results:
        cache_data.append({
            'scholarship_id': int(r['scholarship']['id']),
            'score': r['score'],
            'status': r['status'],
            'reason': r['reason'],
            'hard_gates': r.get('hard_gates', {})
        })
    save_match_cache(user['id'], cache_data)

    add_notification(user['id'], '🤖', 'AI Match Complete!',
        f'Found {len([r for r in cache_data if r["status"]=="eligible"])} eligible scholarships for your profile.')

    return jsonify({'success': True, 'count': len(cache_data)})


# ─────────────────────────────────────────────
# Scholarships Browse
# ─────────────────────────────────────────────
@app.route('/scholarships')
@login_required
def scholarships():
    user = current_user()
    search = request.args.get('q', '').lower()
    filter_type = request.args.get('type', 'all')
    cached = get_match_cache(user['id']) or []
    score_map = {m['scholarship_id']: m for m in cached}
    saved = get_saved(user['id'])

    df = scholarships_df.copy()
    if search:
        mask = (df['name'].str.lower().str.contains(search) |
                df['provider'].str.lower().str.contains(search) |
                df['field'].str.lower().str.contains(search) |
                df['category'].str.lower().str.contains(search))
        df = df[mask]
    if filter_type == 'govt':
        df = df[df['provider_type'] == 'govt']
    elif filter_type == 'state':
        df = df[df['provider_type'] == 'state']
    elif filter_type == 'private':
        df = df[df['provider_type'].isin(['private', 'ngo'])]
    elif filter_type == 'girls':
        df = df[df['girls_only'] == 1]

    schs = df.to_dict('records')
    applied = get_applications(user['id'])
    applied_ids = [a['scholarship_id'] for a in applied]
    unread = get_unread_count()
    return render_template('scholarships.html',
        user=user, scholarships=schs, score_map=score_map,
        saved_ids=saved, applied_ids=applied_ids,
        search=search, filter_type=filter_type,
        unread=unread)


@app.route('/scholarship/<int:sch_id>')
@login_required
def scholarship_detail(sch_id):
    user = current_user()
    sch = scholarship_by_id(sch_id)
    if not sch:
        flash('Scholarship not found.', 'error')
        return redirect(url_for('scholarships'))
    cached = get_match_cache(user['id']) or []
    match_info = next((m for m in cached if m['scholarship_id'] == sch_id), None)
    apps = get_applications(user['id'])
    applied = any(a['scholarship_id'] == sch_id for a in apps)
    saved = sch_id in get_saved(user['id'])
    unread = get_unread_count()
    return render_template('scholarship_detail.html',
        user=user, sch=sch, match_info=match_info,
        applied=applied, saved=saved, unread=unread)


# ─────────────────────────────────────────────
# Saved
# ─────────────────────────────────────────────
@app.route('/saved')
@login_required
def saved_page():
    user = current_user()
    saved_ids = get_saved(user['id'])
    cached = get_match_cache(user['id']) or []
    score_map = {m['scholarship_id']: m for m in cached}
    apps = get_applications(user['id'])
    applied_ids = [a['scholarship_id'] for a in apps]
    schs = [scholarship_by_id(sid) for sid in saved_ids if scholarship_by_id(sid)]
    unread = get_unread_count()
    return render_template('saved.html',
        user=user, scholarships=schs, score_map=score_map,
        applied_ids=applied_ids, saved_ids=saved_ids, unread=unread)


# ─────────────────────────────────────────────
# Applications
# ─────────────────────────────────────────────
@app.route('/applications')
@login_required
def applications():
    user = current_user()
    apps = get_applications(user['id'])
    apps_with_sch = []
    for a in apps:
        sch = scholarship_by_id(a['scholarship_id'])
        if sch:
            apps_with_sch.append({**a, 'scholarship': sch})
    unread = get_unread_count()
    return render_template('applications.html',
        user=user, applications=apps_with_sch, unread=unread)


# ─────────────────────────────────────────────
# Notifications
# ─────────────────────────────────────────────
@app.route('/notifications')
@login_required
def notifications():
    user = current_user()
    mark_notifications_read(user['id'])
    notifs = get_notifications(user['id'])
    return render_template('notifications.html',
        user=user, notifications=notifs, unread=0)


# ─────────────────────────────────────────────
# Profile
# ─────────────────────────────────────────────
@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    user = current_user()
    if request.method == 'POST':
        data = request.form.to_dict()
        data['sports_quota'] = 1 if data.get('sports_quota') else 0
        try:
            data['family_income'] = int(data.get('family_income', 0) or 0)
            data['cgpa'] = float(data.get('cgpa', 0) or 0)
        except:
            pass
        save_profile(user['id'], data)
        # Invalidate match cache
        from database import get_db
        conn = get_db()
        conn.execute("DELETE FROM match_cache WHERE user_id=?", (user['id'],))
        conn.commit()
        conn.close()
        add_notification(user['id'], '✅', 'Profile Updated',
            'Your profile has been saved. Run AI Match to get fresh scholarship recommendations.')
        flash('Profile saved successfully!', 'success')
        return redirect(url_for('profile'))
    p = get_profile(user['id'])
    completion = profile_completion(p)
    unread = get_unread_count()
    return render_template('profile.html',
        user=user, profile=p, completion=completion, unread=unread)


# ─────────────────────────────────────────────
# API Endpoints (AJAX)
# ─────────────────────────────────────────────
@app.route('/api/toggle-save', methods=['POST'])
@login_required
def api_toggle_save():
    data = request.get_json()
    sch_id = int(data.get('scholarship_id'))
    action = toggle_saved(session['user_id'], sch_id)
    return jsonify({'action': action})


@app.route('/api/confirm-apply', methods=['POST'])
@login_required
def api_confirm_apply():
    data = request.get_json()
    sch_id = int(data.get('scholarship_id'))
    success = add_application(session['user_id'], sch_id)
    if success:
        sch = scholarship_by_id(sch_id)
        add_notification(session['user_id'], '📋', 'Application Tracked',
            f"Your application for {sch['name'][:40]} has been recorded.")
    return jsonify({'success': success})


@app.route('/api/remove-application', methods=['POST'])
@login_required
def api_remove_application():
    data = request.get_json()
    sch_id = int(data.get('scholarship_id'))
    remove_application(session['user_id'], sch_id)
    return jsonify({'success': True})


@app.route('/api/update-status', methods=['POST'])
@login_required
def api_update_status():
    data = request.get_json()
    sch_id = int(data.get('scholarship_id'))
    status = data.get('status')
    update_application_status(session['user_id'], sch_id, status)
    return jsonify({'success': True})


@app.route('/api/mark-read', methods=['POST'])
@login_required
def api_mark_read():
    mark_notifications_read(session['user_id'])
    return jsonify({'success': True})



@app.route('/api/update-name', methods=['POST'])
@login_required
def api_update_name():
    data = request.get_json()
    new_name = data.get('name', '').strip()
    if not new_name or len(new_name) < 2:
        return jsonify({'success': False, 'error': 'Name must be at least 2 characters'})
    from database import get_db
    conn = get_db()
    conn.execute('UPDATE users SET name=? WHERE id=?', (new_name, session['user_id']))
    conn.commit()
    conn.close()
    session['user_name'] = new_name
    return jsonify({'success': True, 'name': new_name})

@app.route('/advisor')
@login_required
def advisor():
    user = current_user()
    profile = get_profile(user['id'])
    unread = get_unread_count()
    return render_template('advisor.html', user=user, profile=profile, unread=unread)


@app.route('/api/advisor-chat', methods=['POST'])
@login_required
def api_advisor_chat():
    import json, urllib.request, urllib.error, os
    data = request.get_json()
    messages = data.get('messages', [])
    profile = get_profile(session['user_id'])
    user = current_user()

    # Build system prompt with student context
    cached = get_match_cache(session['user_id']) or []
    eligible_count = len([m for m in cached if m['status'] == 'eligible'])

    system = f"""You are EduGrant's AI Scholarship Advisor for Indian students. You are friendly, knowledgeable, and speak clearly.

Student Profile:
- Name: {user.get('name', 'Student')}
- Category: {profile.get('category', 'Not set')}
- State: {profile.get('state', 'Not set')}
- Education Level: {profile.get('education_level', 'Not set')}
- Field of Study: {profile.get('field_of_study', 'Not set')}
- Family Income: Rs {int(float(profile.get('family_income', 0) or 0)):,}/year
- CGPA: {profile.get('cgpa', 'Not set')}
- Entrance Exams: {profile.get('entrance_exams', 'None')}
- AI Matched Scholarships: {eligible_count} eligible scholarships found

You help students with:
1. Understanding which scholarships they qualify for
2. How to apply on NSP (scholarships.gov.in), AICTE, state portals
3. What documents are needed
4. Scholarship deadlines and renewal
5. Tips to improve their profile and match score
6. Advice on filling applications correctly

Keep responses concise and helpful. Use bullet points for lists. Always encourage the student."""

    api_key = os.environ.get('ANTHROPIC_API_KEY', '')
    if not api_key:
        # Rule-based fallback if no API key
        return jsonify({'reply': rule_based_advisor(messages[-1]['content'] if messages else '', profile, eligible_count)})

    try:
        payload = json.dumps({
            'model': 'claude-sonnet-4-20250514',
            'max_tokens': 600,
            'system': system,
            'messages': messages[-10:]  # Last 10 messages for context
        }).encode()

        req = urllib.request.Request(
            'https://api.anthropic.com/v1/messages',
            data=payload,
            headers={
                'Content-Type': 'application/json',
                'x-api-key': api_key,
                'anthropic-version': '2023-06-01'
            }
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read())
            reply = result['content'][0]['text']
            return jsonify({'reply': reply})
    except Exception as e:
        return jsonify({'reply': rule_based_advisor(messages[-1]['content'] if messages else '', profile, eligible_count)})


def rule_based_advisor(question, profile, eligible_count):
    """Smart rule-based advisor — uses intent scoring to handle free-form questions."""
    q = question.lower().strip()
    cat = profile.get('category', 'General') or 'General'
    state = profile.get('state', '') or ''
    level = profile.get('education_level', '') or ''
    income = int(float(profile.get('family_income', 0) or 0))
    cgpa = float(profile.get('cgpa', 0) or 0)
    field = profile.get('field_of_study', '') or ''
    exams = profile.get('entrance_exams', '') or ''

    # ── Intent scoring — count keyword hits per category ──
    intent_scores = {}

    school_kw = ['12th', 'class 12', 'hsc', 'board', 'class 11', '11th', 'intermediate', 'higher secondary', '10th', 'class 10', 'matric', 'pre-matric']
    intent_scores['school'] = sum(1 for w in school_kw if w in q)

    ug_kw = ['ug', 'undergraduate', 'under graduate', 'graduation', 'bachelor', 'btech', 'b.tech', 'bsc', 'b.sc', 'ba', 'b.a', 'bcom', 'b.com', 'bba', 'b.ba', 'degree', 'college']
    intent_scores['ug'] = sum(1 for w in ug_kw if w in q)

    pg_kw = ['pg', 'postgraduate', 'post graduate', 'masters', 'mtech', 'm.tech', 'msc', 'm.sc', 'ma', 'm.a', 'mba', 'mcom', 'phd', 'doctorate', 'research']
    intent_scores['pg'] = sum(1 for w in pg_kw if w in q)

    nsp_kw = ['nsp', 'national scholarship', 'scholarships.gov']
    intent_scores['nsp'] = sum(1 for w in nsp_kw if w in q)

    aicte_kw = ['aicte', 'pragati', 'saksham', 'swanath']
    intent_scores['aicte'] = sum(1 for w in aicte_kw if w in q)

    doc_kw = ['document', 'certificate', 'papers', 'required', 'kya chahiye', 'what do i need']
    intent_scores['documents'] = sum(1 for w in doc_kw if w in q)

    deadline_kw = ['deadline', 'last date', 'expire', 'kab tak']
    intent_scores['deadlines'] = sum(1 for w in deadline_kw if w in q)

    match_kw = ['match score', 'score', 'percent', 'why not eligible', 'why low', 'kitna']
    intent_scores['match'] = sum(1 for w in match_kw if w in q)

    apply_kw = ['apply', 'kaise', 'process', 'steps', 'register', 'fill form']
    intent_scores['apply'] = sum(1 for w in apply_kw if w in q)

    tips_kw = ['tip', 'improve', 'increase', 'better', 'suggestion', 'advice']
    intent_scores['tips'] = sum(1 for w in tips_kw if w in q)

    suggest_kw = ['suggest', 'recommend', 'scholarship for', 'scholarships for', 'looking for', 'find', 'list', 'show', 'tell me', 'which scholarship', 'best scholarship', 'available', 'give me']
    intent_scores['suggest'] = sum(1 for w in suggest_kw if w in q)

    greeting_kw = ['hi', 'hello', 'hey', 'helo', 'namaste', 'good morning', 'good afternoon']
    intent_scores['greeting'] = sum(1 for w in greeting_kw if w in q)

    # ── Detect state mentioned in the message (not just profile state) ──
    indian_states = {
        'andhra pradesh': 'Andhra Pradesh', 'arunachal pradesh': 'Arunachal Pradesh',
        'assam': 'Assam', 'bihar': 'Bihar', 'chhattisgarh': 'Chhattisgarh',
        'goa': 'Goa', 'gujarat': 'Gujarat', 'haryana': 'Haryana',
        'himachal pradesh': 'Himachal Pradesh', 'jharkhand': 'Jharkhand',
        'karnataka': 'Karnataka', 'kerala': 'Kerala', 'madhya pradesh': 'Madhya Pradesh',
        'maharashtra': 'Maharashtra', 'manipur': 'Manipur', 'meghalaya': 'Meghalaya',
        'mizoram': 'Mizoram', 'nagaland': 'Nagaland', 'odisha': 'Odisha',
        'punjab': 'Punjab', 'rajasthan': 'Rajasthan', 'sikkim': 'Sikkim',
        'tamil nadu': 'Tamil Nadu', 'telangana': 'Telangana', 'tripura': 'Tripura',
        'uttar pradesh': 'Uttar Pradesh', 'uttarakhand': 'Uttarakhand',
        'west bengal': 'West Bengal', 'delhi': 'Delhi',
        'jammu and kashmir': 'Jammu & Kashmir', 'jammu & kashmir': 'Jammu & Kashmir',
        'j&k': 'Jammu & Kashmir', 'jk': 'Jammu & Kashmir',
        'ladakh': 'Ladakh', 'chandigarh': 'Chandigarh', 'puducherry': 'Puducherry',
        'up': 'Uttar Pradesh', 'mp': 'Madhya Pradesh', 'hp': 'Himachal Pradesh',
        'ap': 'Andhra Pradesh', 'tn': 'Tamil Nadu', 'wb': 'West Bengal',
    }
    mentioned_state = ''
    for st_key, st_val in indian_states.items():
        if st_key in q:
            mentioned_state = st_val
            intent_scores['state'] = 2
            break
    if not mentioned_state and state and state.lower() in q:
        mentioned_state = state
        intent_scores['state'] = 1
    if 'state' not in intent_scores:
        intent_scores['state'] = 0

    # Use mentioned state or profile state for responses
    effective_state = mentioned_state or state

    # ── Determine best intent (ignore zero scores) ──
    # Priority: give greeting LOWEST priority — only pick it if nothing else matches
    # and the message is short (just a greeting)
    non_greeting_scores = {k: v for k, v in intent_scores.items() if k != 'greeting' and v > 0}

    if non_greeting_scores:
        best_intent = max(non_greeting_scores, key=non_greeting_scores.get)
    elif intent_scores.get('greeting', 0) > 0:
        best_intent = 'greeting'
    else:
        best_intent = 'default'

    # ── If "suggest" intent is present alongside others, boost it ──
    # This handles messages like "suggest me scholarships for UG"
    if intent_scores.get('suggest', 0) > 0 and (intent_scores.get('ug', 0) > 0 or intent_scores.get('pg', 0) > 0 or intent_scores.get('state', 0) > 0):
        best_intent = 'suggest'

    # ── Generate response based on best intent ──

    if best_intent == 'school':
        return f"""Great! As a Class 12 / school student, here are the best scholarships for you:

🏆 **Top Scholarships for Class 12 Students:**
• **NTSE** — Most prestigious, ₹24,000/yr. Exam-based. Apply via NCERT.
• **NMMS** — ₹12,000/yr for economically weaker students (income < ₹1.5L)
• **CBSE Single Girl Child Merit** — ₹6,000/yr if you are a girl with 60%+ in Class X
• **NSP Pre-Matric SC/ST** — ₹3,500/yr if you are SC or ST category
• **Begum Hazrat Mahal** — ₹12,000/yr for minority girl students

📋 **Documents to keep ready:**
- Class X marksheet
- Aadhaar card
- Income certificate from Tehsildar
- {'Caste certificate (' + cat + ')' if cat != 'General' else 'No caste certificate needed (General)'}
- Bank account in your name

🎯 **After Class 12, apply immediately for:**
- Central Sector Scholarship (top 20 percentile students)
- NSP Post-Matric schemes
- State government scholarships for your state ({effective_state if effective_state else 'fill your state in profile'})

Go to **AI Matches** page and click **Run AI Match** to see all scholarships you qualify for!"""

    elif best_intent == 'suggest':
        # Determine education context from the message
        edu_context = ''
        if intent_scores.get('ug', 0) > 0:
            edu_context = 'Undergraduate (UG)'
        elif intent_scores.get('pg', 0) > 0:
            edu_context = 'Postgraduate (PG)'
        elif level:
            edu_context = level
        else:
            edu_context = 'your education level'

        state_line = f' from **{effective_state}**' if effective_state else ''
        return f"""Great question! Here are the best scholarships for **{edu_context}** students{state_line} ({cat} category):

🏆 **Top Government Scholarships:**
• **NSP Post-Matric Scholarship ({cat})** — ₹10,000–₹25,000/yr for {cat} students. Apply at scholarships.gov.in
• **Central Sector Scholarship** — ₹20,000/yr for top 20 percentile students in Class XII
• **AICTE Pragati** — ₹50,000/yr for girl students in engineering/diploma (income < ₹8L)
{f"• **{effective_state} State Scholarship** — Apply on {effective_state} state scholarship portal" if effective_state else ""}
{"• **Ishan Uday (UGC)** — ₹78,000/yr for students from North-East (J&K, Ladakh included)" if effective_state in ['Jammu & Kashmir', 'Ladakh', 'Manipur', 'Meghalaya', 'Mizoram', 'Nagaland', 'Tripura', 'Arunachal Pradesh', 'Assam', 'Sikkim'] else ""}

💰 **Merit & Income-Based:**
• **PM Scholarship** — For wards of ex-servicemen, ₹36,000–₹49,000/yr
• **INSPIRE Scholarship (DST)** — ₹80,000/yr for top 1% in Class XII (Science)
• **Kishore Vaigyanik (KVPY)** — ₹5,000–₹7,000/month for Science students
{"• **Post-Matric " + cat + " Scholarship** — Government of India, income-based" if cat in ['SC', 'ST', 'OBC'] else ""}

🏫 **Private & NGO Scholarships:**
• **Tata Trust Scholarships** — Need-based for UG students
• **HDFC Parivartan** — ₹75,000/yr for economically weaker students
• **Reliance Foundation** — For UG students in engineering, science, arts

📋 **Your profile details for matching:**
- Category: {cat}
- State: {effective_state if effective_state else 'Not set — update your profile!'}
- Income: ₹{income:,}/yr
- CGPA: {cgpa if cgpa else 'Not set'}

🎯 **Next Steps:**
1. Go to **AI Matches** and click **Run AI Match** — you have **{eligible_count} eligible scholarships**
2. Apply on **scholarships.gov.in** for NSP schemes
3. Check your **{effective_state + ' state portal' if effective_state else 'state scholarship portal'}** for state-specific schemes

Need help with how to apply? Just ask! 💪"""

    elif best_intent == 'ug':
        return f"""**Scholarships for Undergraduate (UG) Students ({cat} category{', ' + effective_state if effective_state else ''}):**

🏆 **Central Government:**
• **NSP Post-Matric {cat} Scholarship** — ₹10,000–₹25,000/yr (scholarships.gov.in)
• **Central Sector Scholarship** — ₹20,000/yr for top 20 percentile XII students
• **INSPIRE (DST)** — ₹80,000/yr for top 1% in Class XII (Science stream)
• **AICTE Pragati** — ₹50,000/yr for girls in engineering/diploma

💰 **Income-Based:**
{"• Your income ₹" + str(income) + "/yr qualifies you for most government schemes" if income and income < 800000 else "• Check specific scheme income limits"}
• NSP schemes usually need income < ₹2.5L for {cat}
• AICTE needs income < ₹8L

🏫 **Private & NGO:**
• Tata Trust, HDFC Parivartan, Reliance Foundation
• Sitaram Jindal Foundation — need-based

🎯 Go to **AI Matches** → click **Run AI Match** to see all {eligible_count} scholarships matched to you!"""

    elif best_intent == 'pg':
        return f"""**Scholarships for Postgraduate (PG) Students ({cat} category{', ' + effective_state if effective_state else ''}):**

🏆 **Top PG Scholarships:**
• **UGC NET-JRF** — ₹31,000/month fellowship for research
• **CSIR-JRF** — ₹31,000/month for Science students
• **GATE Scholarship** — ₹12,400/month for MTech students
• **NSP Post-Matric {cat} Scholarship** — apply at scholarships.gov.in
• **AICTE PG Scholarship** — ₹12,400/month for GATE/GPAT qualified

💰 **For Your Profile:**
- Category: {cat} — {'most government PG scholarships have reservation benefits' if cat in ['SC', 'ST', 'OBC'] else 'check merit-based schemes'}
- Income: ₹{income:,}/yr

🎯 Go to **AI Matches** → click **Run AI Match** to see all matched scholarships!"""

    elif best_intent == 'nsp':
        return f"""**NSP (National Scholarship Portal)** at scholarships.gov.in is India's main government scholarship hub.

For your profile ({cat} category, {effective_state}), relevant NSP schemes include:
• **Post-Matric {cat} Scholarship** — apply by October 31
• **Central Sector Scholarship** — for top 20 percentile students

**How to apply:**
1. Register at scholarships.gov.in with Aadhaar
2. Select your scheme from the list
3. Fill application with income certificate, marksheet
4. Submit before deadline

Your income of ₹{income:,}/yr makes you eligible for most NSP schemes."""

    elif best_intent == 'aicte':
        return """**AICTE Scholarships** at aicte-india.org:

• **Pragati** — ₹50,000/yr for girl students in engineering/diploma (income < ₹8L)
• **Saksham** — ₹50,000/yr for differently-abled students
• **Swanath** — ₹50,000/yr for orphan/semi-orphan students

Apply at: aicte-india.org → Scholarship
Deadline: Usually June 30 each year
Documents: Admission letter, income proof, fee receipt, Aadhaar"""

    elif best_intent == 'documents':
        return f"""**Documents needed for scholarship applications:**

📄 **Identity:**
- Aadhaar Card (mandatory for all)
- Domicile / Residence Certificate

📊 **Academic:**
- Class X and XII Marksheets
- Admission / Enrollment letter
- Bonafide certificate from institution

💰 **Income:**
- Family Income Certificate from Tehsildar or SDM
- (Your income: ₹{income:,}/yr)

🏷️ **Category ({cat}):**
{"- " + cat + " Caste Certificate from competent authority" if cat != 'General' else "- General category — no caste certificate needed"}

🏦 **Bank:**
- Bank passbook (first page showing IFSC + account number)
- Account must be linked to Aadhaar for DBT transfer"""

    elif best_intent == 'deadlines':
        return """**Key Scholarship Deadlines (2025):**

📅 **September 30:**
- NSP Pre-Matric (SC/ST/Minority)
- CBSE Single Girl Child Merit
- Rajasthan CM Scholarship

📅 **October 31:**
- NSP Post-Matric SC/ST/OBC — most important!
- State scholarships (UP, Gujarat, Kerala, etc.)

📅 **November 30:**
- Maharashtra Mahadbt
- Telangana ePass

⚠️ Apply in the first week — portals crash near deadlines!"""

    elif best_intent == 'match':
        return f"""**Your Match Score Explained:**

You have **{eligible_count} eligible scholarships** based on your profile.

Scores are calculated on 100 points:
- Category match ({cat}) — 25 pts
- Income eligibility (₹{income:,}/yr) — 20 pts
- Education level ({level}) — 20 pts
- State scope ({effective_state}) — 10 pts
- Field of study ({field}) — 7 pts
- CGPA ({cgpa}) — up to 4 pts
- Entrance exams — 2 pts
- Achievements — 2 pts

**To improve your score:**
1. Add entrance exams you've cleared
2. Add achievements in your profile
3. Make sure CGPA is filled correctly"""

    elif best_intent == 'apply':
        return f"""**How to Apply for Scholarships:**

**Step 1 — Find scholarships:**
Go to AI Matches page → click Run AI Match → see your {eligible_count} eligible scholarships

**Step 2 — Apply on official portals:**
- Central Govt: scholarships.gov.in
- AICTE: aicte-india.org
- {effective_state + ' students: your state scholarship portal' if effective_state else 'Your state scholarship portal'}

**Step 3 — Documents needed:**
- Aadhaar + Income Certificate + Marksheet + Caste Certificate (if {cat} ≠ General)

**Step 4 — Track your application:**
- Come back to EduGrant → Applications page
- Update status as Submitted / Under Review / Accepted

**Important:** Never pay anyone to apply — all government scholarships are FREE!"""

    elif best_intent == 'tips':
        return f"""**Tips to Improve Your Scholarship Chances:**

📝 **Complete your profile:**
- {'✅ Category filled: ' + cat if cat else '❌ Fill your category'}
- {'✅ State filled: ' + state if state else '❌ Fill your state'}
- {'✅ Income filled: ₹' + str(income) if income else '❌ Fill family income'}
- {'✅ CGPA filled: ' + str(cgpa) if cgpa else '❌ Fill your CGPA'}
- {'✅ Entrance exams: ' + exams if exams else '⚠️ Add entrance exams if any'}

🎯 **Apply strategically:**
- Apply to multiple scholarships simultaneously
- NSP schemes have highest success rate
- State scholarships are easier to get than national ones

⏰ **Timing:**
- Apply in the first week after portals open
- Set reminders for deadlines"""

    elif best_intent == 'state':
        return f"""**Scholarships for {effective_state} students:**

🏆 **State-Specific Scholarships:**
• **{effective_state} State Post-Matric Scholarship** — for {cat} students, apply on state portal
• **NSP Central schemes** — applicable nationwide for all states
{"• **Ishan Uday (UGC)** — ₹78,000/yr special scholarship for students from J&K, Ladakh, and North-East" if effective_state in ['Jammu & Kashmir', 'Ladakh', 'Manipur', 'Meghalaya', 'Mizoram', 'Nagaland', 'Tripura', 'Arunachal Pradesh', 'Assam', 'Sikkim'] else "• **State Merit Scholarship** — check your state education department website"}
{"• **PM Special Scholarship for J&K** — ₹75,000/yr for students from J&K studying outside the UT" if effective_state == 'Jammu & Kashmir' else ""}

💰 **Central Government (available for {effective_state}):**
• NSP Post-Matric {cat} Scholarship
• Central Sector Scholarship (top 20 percentile)
• AICTE Pragati / Saksham (for engineering students)

**How to apply:**
1. Search "{effective_state} scholarship portal" on Google
2. Register with Aadhaar and domicile certificate
3. Submit income certificate from local SDM
4. Also apply on NSP at scholarships.gov.in

Your AI Matches page shows all {effective_state}-specific scholarships you qualify for!"""

    elif best_intent == 'greeting':
        return f"""Hello! 👋 Welcome to EduGrant AI Advisor.

I can see your profile: **{cat} category**, from **{state}**, studying **{level}**.

You have **{eligible_count} eligible scholarships** matched to your profile!

What would you like help with?
- Type **"how to apply"** for application steps
- Type **"documents"** for document checklist
- Type **"deadlines"** for important dates
- Type **"tips"** to improve your chances
- Type **"NSP"** for National Scholarship Portal guidance
- Type **"suggest scholarships for UG"** — I'll recommend scholarships for you!"""

    # ── default ──
    else:
        words = q.split()
        if len(words) <= 3:
            return f"""I see you typed: *"{question}"*

Could you be more specific? Here are things I can help with:

• **"Suggest scholarships for UG"** — scholarship recommendations
• **"How do I apply on NSP?"** — application steps
• **"What documents do I need?"** — document checklist
• **"What are the deadlines?"** — important dates
• **"Why is my score low?"** — match score explanation
• **"Tips to get scholarship"** — improvement advice
• **"I am a 12th student"** — scholarships for school students
• **"AICTE scholarship"** — AICTE scheme details

You have **{eligible_count} eligible scholarships**. Go to the **AI Matches** page to see them all!"""
        else:
            return f"""Based on your question: *"{question[:80]}"*

Here's what I can help with for your profile ({cat}, {effective_state if effective_state else state}, {level}):

🎯 **Your {eligible_count} eligible scholarships** are waiting on the **AI Matches** page!

📋 **Quick Recommendations:**
• **NSP Post-Matric {cat} Scholarship** — apply at scholarships.gov.in
• **Central Sector Scholarship** — for top 20 percentile students
{"• **AICTE Pragati** — ₹50,000/yr for girls in engineering" if cat != 'General' or True else ""}
{f"• **{effective_state} State Scholarship** — check your state portal" if effective_state else ""}

💡 Try asking me more specifically:
- *"Suggest scholarships for UG from {effective_state if effective_state else 'my state'}"*
- *"How to apply for NSP scholarship?"*
- *"What documents are needed?"*
- *"Scholarships for {level if level else 'UG'} students"*"""


# ─────────────────────────────────────────────
# Scholarship News & Updates
# ─────────────────────────────────────────────
@app.route('/news')
@login_required
def news():
    user = current_user()
    profile = get_profile(user['id']) or {}
    unread = get_unread_count()
    cat   = profile.get('category', 'General') or 'General'
    state = profile.get('state', '') or ''
    field = profile.get('field_of_study', '') or ''

    force_refresh = request.args.get('refresh') == '1'
    filter_tag    = request.args.get('tag', 'all')

    # Try live AI news first, fall back to static
    api_key = os.environ.get('ANTHROPIC_API_KEY', '')
    if api_key:
        all_news, last_updated, source = get_personalised_news(profile, force=force_refresh)
        if not all_news:
            all_news = STATIC_NEWS
            source = 'static'
    else:
        all_news = STATIC_NEWS
        last_updated = None
        source = 'static'

    categories = sorted(set(n.get('category', 'General') for n in all_news))
    filtered   = all_news if filter_tag == 'all' else [n for n in all_news if n.get('category') == filter_tag]

    return render_template('news.html',
        user=user, profile=profile, news=filtered,
        all_news=all_news, categories=categories,
        filter_tag=filter_tag, unread=unread,
        cat=cat, state=state, field=field,
        last_updated=last_updated, source=source,
        has_api_key=bool(api_key))


@app.route('/api/refresh-news', methods=['POST'])
@login_required
def api_refresh_news():
    """Force-refresh news cache for current user profile."""
    user = current_user()
    profile = get_profile(user['id']) or {}
    api_key = os.environ.get('ANTHROPIC_API_KEY', '')
    if not api_key:
        return jsonify({'success': False, 'error': 'No API key configured'})
    try:
        news, last_updated, source = get_personalised_news(profile, force=True)
        return jsonify({'success': True, 'count': len(news), 'source': source, 'updated': last_updated})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


if __name__ == '__main__':
    print("\n🎓 EduGrant – AI Scholarship Matching Platform")
    print("=" * 45)
    print("Starting server at http://127.0.0.1:5000")
    print("=" * 45 + "\n")
    app.run(debug=True, port=5000)