"""
EduGrant – News Fetcher
Fetches real scholarship news daily using Claude API + web_search tool.
Caches results in SQLite so the API is only called once per day.
"""

import os, json, urllib.request, urllib.error
from datetime import datetime, timedelta
from database import get_news_cache, save_news_cache


ANTHROPIC_API_KEY = os.environ.get('ANTHROPIC_API_KEY', '')

# How many hours before cache expires and we re-fetch
CACHE_HOURS = 24


def cache_is_fresh(fetched_at_str):
    """Return True if cache is less than CACHE_HOURS old."""
    if not fetched_at_str:
        return False
    try:
        fetched = datetime.strptime(fetched_at_str, '%Y-%m-%d %H:%M:%S')
        return datetime.now() - fetched < timedelta(hours=CACHE_HOURS)
    except:
        return False


def fetch_news_from_claude(query, system_prompt):
    """
    Call Claude API with web_search tool enabled.
    Returns list of news dicts or None on failure.
    """
    if not ANTHROPIC_API_KEY:
        return None

    payload = json.dumps({
        "model": "claude-sonnet-4-20250514",
        "max_tokens": 2000,
        "tools": [{"type": "web_search_20250305", "name": "web_search"}],
        "system": system_prompt,
        "messages": [{"role": "user", "content": query}]
    }).encode()

    req = urllib.request.Request(
        'https://api.anthropic.com/v1/messages',
        data=payload,
        headers={
            'Content-Type': 'application/json',
            'x-api-key': ANTHROPIC_API_KEY,
            'anthropic-version': '2023-06-01',
            'anthropic-beta': 'web-search-2025-03-05'
        }
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            result = json.loads(resp.read())
            # Extract text blocks from response
            text = ''
            for block in result.get('content', []):
                if block.get('type') == 'text':
                    text += block.get('text', '')
            return text.strip()
    except Exception as e:
        print(f'[NewsF] API error: {e}')
        return None


def parse_news_json(raw_text):
    """Extract JSON array from Claude's response."""
    if not raw_text:
        return []
    try:
        # Try direct parse
        return json.loads(raw_text)
    except:
        pass
    try:
        # Find JSON array inside text
        start = raw_text.find('[')
        end   = raw_text.rfind(']') + 1
        if start >= 0 and end > start:
            return json.loads(raw_text[start:end])
    except:
        pass
    return []


SYSTEM_PROMPT = """You are a scholarship news researcher for Indian students.
When given a search query, use the web_search tool to find REAL, CURRENT news about scholarships.
Return ONLY a JSON array — no extra text, no markdown fences.

Each item must follow this exact structure:
{
  "title": "...",
  "summary": "2-3 sentence summary of the news",
  "detail": "Full detail — eligibility, amount, how to apply, portal link",
  "source": "Source name (e.g. scholarships.gov.in)",
  "date": "Date or deadline (e.g. Oct 31, 2025 or March 2025)",
  "link": "Official URL",
  "category": "one of: Portal Update | Deadline Alert | New Scheme | State Update | Tip | Private Scholarship | Policy Update",
  "urgent": true or false,
  "tags": ["tag1", "tag2"]
}

Return 5-8 items. Focus on accuracy — only real current information from official sources."""


def get_general_news(force=False):
    """
    Fetch general India scholarship news.
    Cached for 24 hours. Returns list of news dicts.
    """
    cache_key = 'general_news'
    cached, fetched_at = get_news_cache(cache_key)
    if cached and cache_is_fresh(fetched_at) and not force:
        return cached, fetched_at, 'cache'

    query = """Search for the latest Indian scholarship news for 2025:
1. NSP (National Scholarship Portal) latest updates and deadlines
2. New scholarship schemes launched by central government
3. AICTE scholarship updates
4. Important scholarship deadlines coming up in 2025
5. Any scholarship portal openings or closings

Return as JSON array."""

    raw = fetch_news_from_claude(query, SYSTEM_PROMPT)
    news = parse_news_json(raw)

    if news:
        save_news_cache(cache_key, news, source='ai_live')
        return news, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'live'
    return cached or [], fetched_at, 'cache_fallback'


def get_obc_news(force=False):
    """Fetch OBC-specific scholarship news."""
    cache_key = 'obc_news'
    cached, fetched_at = get_news_cache(cache_key)
    if cached and cache_is_fresh(fetched_at) and not force:
        return cached, fetched_at, 'cache'

    query = """Search for latest OBC scholarship news India 2025:
1. NSP OBC Post-Matric Scholarship 2025 deadline and status
2. PM YASASVI scheme updates for OBC students
3. OBC income limit changes for scholarships
4. New scholarships specifically for OBC category students
5. State-level OBC scholarship updates

Return as JSON array."""

    raw = fetch_news_from_claude(query, SYSTEM_PROMPT)
    news = parse_news_json(raw)
    if news:
        save_news_cache(cache_key, news, source='ai_live')
        return news, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'live'
    return cached or [], fetched_at, 'cache_fallback'


def get_state_news(state, force=False):
    """Fetch state-specific scholarship news."""
    cache_key = f'state_{state.lower().replace(" ", "_")}'
    cached, fetched_at = get_news_cache(cache_key)
    if cached and cache_is_fresh(fetched_at) and not force:
        return cached, fetched_at, 'cache'

    query = f"""Search for latest scholarship news for {state} state students in India 2025:
1. {state} state government scholarship 2025 portal status and deadlines
2. New scholarships announced by {state} government for students
3. {state} board or education department scholarship updates
4. Central government scholarships with {state} quota or preference
5. Any scholarship deadline extensions for {state} students

Return as JSON array."""

    raw = fetch_news_from_claude(query, SYSTEM_PROMPT)
    news = parse_news_json(raw)
    if news:
        save_news_cache(cache_key, news, source='ai_live')
        return news, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'live'
    return cached or [], fetched_at, 'cache_fallback'


def get_engineering_news(force=False):
    """Fetch engineering/technical scholarship news."""
    cache_key = 'engineering_news'
    cached, fetched_at = get_news_cache(cache_key)
    if cached and cache_is_fresh(fetched_at) and not force:
        return cached, fetched_at, 'cache'

    query = """Search for latest engineering scholarship news India 2025:
1. AICTE scholarships for engineering students 2025
2. Private company scholarships for engineering UG students (TCS, Infosys, Google, etc.)
3. Research scholarships for engineering undergraduates
4. GATE 2026 scholarship and fellowship updates
5. New tech company scholarships or fellowship programs for Indian engineering students

Return as JSON array."""

    raw = fetch_news_from_claude(query, SYSTEM_PROMPT)
    news = parse_news_json(raw)
    if news:
        save_news_cache(cache_key, news, source='ai_live')
        return news, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'live'
    return cached or [], fetched_at, 'cache_fallback'


def get_deadlines_news(force=False):
    """Fetch upcoming scholarship deadlines."""
    cache_key = 'deadlines_news'
    cached, fetched_at = get_news_cache(cache_key)
    if cached and cache_is_fresh(fetched_at) and not force:
        return cached, fetched_at, 'cache'

    query = """Search for upcoming scholarship deadlines India 2025:
1. List all NSP scholarship deadlines for 2025
2. AICTE scholarship deadline 2025
3. State scholarship portal deadlines 2025
4. Private scholarship deadlines (Reliance, Tata, etc.) 2025
5. Any scholarship deadline extensions announced recently

Return as JSON array with exact dates in the 'date' field."""

    raw = fetch_news_from_claude(query, SYSTEM_PROMPT)
    news = parse_news_json(raw)
    if news:
        save_news_cache(cache_key, news, source='ai_live')
        return news, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'live'
    return cached or [], fetched_at, 'cache_fallback'


def get_personalised_news(profile, force=False):
    """
    Merge all relevant news for a user's profile.
    Returns (news_list, last_updated, source)
    """
    cat   = (profile.get('category') or 'General').strip()
    state = (profile.get('state') or '').strip()
    field = (profile.get('field_of_study') or '').strip()

    all_news = []
    latest_fetch = None
    source = 'cache'

    # Always fetch general news
    g_news, g_time, g_src = get_general_news(force)
    all_news.extend(g_news)
    if g_src == 'live': source = 'live'
    latest_fetch = g_time

    # OBC-specific
    if 'obc' in cat.lower():
        o_news, o_time, o_src = get_obc_news(force)
        all_news.extend(o_news)
        if o_src == 'live': source = 'live'

    # State-specific
    if state:
        s_news, s_time, s_src = get_state_news(state, force)
        all_news.extend(s_news)
        if s_src == 'live': source = 'live'

    # Engineering
    if 'engineering' in field.lower() or 'tech' in field.lower():
        e_news, e_time, e_src = get_engineering_news(force)
        all_news.extend(e_news)
        if e_src == 'live': source = 'live'

    # Deadlines (always)
    d_news, d_time, d_src = get_deadlines_news(force)
    # Only add deadline items not already in list
    existing_titles = {n.get('title','').lower() for n in all_news}
    for item in d_news:
        if item.get('title','').lower() not in existing_titles:
            all_news.append(item)
    if d_src == 'live': source = 'live'

    # Deduplicate by title
    seen = set()
    unique = []
    for item in all_news:
        t = item.get('title', '').lower().strip()
        if t and t not in seen:
            seen.add(t)
            unique.append(item)

    # Sort: urgent first, then by relevance
    def score(item):
        s = 0
        tags = ' '.join(item.get('tags', [])).lower()
        if item.get('urgent'): s += 10
        if cat.lower() in tags: s += 4
        if state.lower() in tags: s += 4
        if 'engineering' in tags and 'engineering' in field.lower(): s += 3
        if item.get('category') == 'Deadline Alert': s += 2
        return s

    unique.sort(key=score, reverse=True)
    return unique, latest_fetch, source


# ── Static fallback news (used when no API key / network failure) ──
STATIC_NEWS = [
    {"title":"NSP 2025-26 Portal Open for Registration","summary":"National Scholarship Portal is accepting fresh registrations for 2025-26. Apply at scholarships.gov.in before the October 31 deadline.","detail":"Register at scholarships.gov.in with Aadhaar-linked bank account. Keep income certificate, marksheet, and caste certificate ready.","source":"scholarships.gov.in","date":"Deadline: Oct 31, 2025","link":"https://scholarships.gov.in","category":"Deadline Alert","urgent":True,"tags":["NSP","OBC","SC","ST","Central Govt"]},
    {"title":"OBC Post-Matric Income Limit Raised to ₹3 Lakh","summary":"Ministry of Social Justice raised the OBC Post-Matric income ceiling from ₹2.5L to ₹3L, making more families eligible.","detail":"This applies to all central OBC Post-Matric schemes on NSP. Re-check your eligibility if you were previously ineligible.","source":"Ministry of Social Justice","date":"2025","link":"https://scholarships.gov.in","category":"Policy Update","urgent":False,"tags":["OBC","NSP","Policy","Income Limit"]},
    {"title":"AICTE Pragati & Saksham 2025 Applications Open","summary":"AICTE scholarships for girl students (Pragati) and differently-abled students (Saksham) are open. Award: ₹50,000/year.","detail":"Apply at aicte-india.org. Deadline: June 30, 2025. Income limit: ₹8 lakh/year.","source":"AICTE India","date":"Deadline: Jun 30, 2025","link":"https://aicte-india.org","category":"Deadline Alert","urgent":True,"tags":["AICTE","Engineering","Girls","Technical"]},
    {"title":"Haryana SC/BC Post-Matric Scholarship 2025-26","summary":"Haryana Welfare Department has opened the Post-Matric Scholarship for SC and BC students. Apply at hryscbc.gov.in.","detail":"Eligibility: Haryana domicile, SC/BC category, income below ₹2.5 lakh/year.","source":"Haryana Welfare Dept","date":"2025","link":"https://hryscbc.gov.in","category":"State Update","urgent":False,"tags":["Haryana","SC","BC","State Govt"]},
    {"title":"Reliance Foundation UG Scholarship — ₹2 Lakh/year","summary":"Reliance Foundation offers ₹2 lakh/year for 4 years for meritorious UG students. Applications close March 31.","detail":"Eligibility: UG year 1, family income below ₹6 lakh, minimum 60% in Class 12. Apply at rf.scholarshipsonline.org.","source":"Reliance Foundation","date":"Deadline: Mar 31, 2025","link":"https://rf.scholarshipsonline.org","category":"Private Scholarship","urgent":False,"tags":["Private","UG","Merit","Engineering"]},
    {"title":"GATE 2026 Registration Opens — Unlock PSU Scholarships","summary":"GATE 2026 registrations are live. Qualifying GATE unlocks MHRD stipend and corporate scholarships.","detail":"Register at gate2026.iitr.ac.in. Registration closes September 2025. Many PSU scholarships require GATE score.","source":"IIT Roorkee","date":"Reg closes: Sep 2025","link":"https://gate2026.iitr.ac.in","category":"New Scheme","urgent":False,"tags":["Engineering","GATE","Research","PSU"]},
    {"title":"Central Sector Scholarship — 82,000 Awards","summary":"Top 20 percentile Class 12 students can apply for ₹12,000/year UG scholarship. Deadline August 31.","detail":"Family income below ₹4.5 lakh. Apply on NSP. Covers all streams.","source":"Dept of Higher Education","date":"Deadline: Aug 31, 2025","link":"https://scholarships.gov.in","category":"Deadline Alert","urgent":False,"tags":["Central Govt","Merit","UG","NSP"]},
    {"title":"Apply Early — NSP Portals Crash on Last Day","summary":"NSP receives 10x traffic in the final week. Applications submitted early face fewer technical rejections.","detail":"Best practice: Apply in the first 2 weeks after portal opens. Use Chrome, keep PDFs under 200KB, and use Aadhaar-linked bank account.","source":"EduGrant Advisory","date":"Pro Tip","link":"https://scholarships.gov.in","category":"Tip","urgent":False,"tags":["Tip","NSP","Application"]},
]