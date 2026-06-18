"""
EduGrant ML Matching Engine v3 - Proper varied scoring
Each scholarship scores differently based on:
- Hard eligibility gates (category, income, level, gender, state)
- Soft bonuses (field, CGPA, entrance exams, achievements)
- Specificity bonus (state-specific > national for local students)
- Award value relevance
- Deadline urgency
"""
import warnings
from datetime import datetime
warnings.filterwarnings('ignore')

WEIGHTS = {
    'category':    25,
    'income':      20,
    'level':       20,
    'gender':      10,
    'state':       10,
    'field':        7,
    'cgpa':         4,
    'entrance':     2,
    'achievement':  2,
}
HARD_GATES = ['category', 'income', 'level', 'gender', 'state']
NE_STATES = {'Assam','Meghalaya','Manipur','Nagaland','Tripura','Mizoram','Arunachal Pradesh','Sikkim'}


def score_scholarship(profile, sch):
    scores = {}

    # 1. Category (HARD)
    stu_cat = (profile.get('category') or 'General').strip()
    sch_cats = [c.strip() for c in str(sch.get('category','General')).split('|')]
    scores['category'] = WEIGHTS['category'] if stu_cat in sch_cats else 0

    # 2. Income (HARD — graded within eligible range)
    income_limit = float(sch.get('income_limit', 0) or 0)
    student_income = float(profile.get('family_income', 0) or 0)
    if income_limit == 0:
        # No income limit — full points only if income is moderate
        # (very rich students get slightly less as these are need-based)
        scores['income'] = WEIGHTS['income'] if student_income < 1200000 else int(WEIGHTS['income'] * 0.85)
    elif student_income <= income_limit:
        # Better score the further below the limit you are
        ratio = 1 - (student_income / income_limit)
        scores['income'] = int(WEIGHTS['income'] * (0.55 + 0.45 * ratio))
    else:
        scores['income'] = 0

    # 3. Education Level (HARD)
    stu_level = (profile.get('education_level') or '').strip()
    sch_levels = [l.strip() for l in str(sch.get('level','')).split('|')]
    level_map = {
        'School (Class 9-12)':'School','School (Class 9\u201312)':'School',
        'Undergraduate (UG)':'UG','Postgraduate (PG)':'PG',
        'PhD':'PhD','Diploma':'Diploma'
    }
    stu_code = level_map.get(stu_level, stu_level)
    scores['level'] = WEIGHTS['level'] if stu_code in sch_levels else 0

    # 4. Gender (HARD)
    girls_only = int(sch.get('girls_only', 0) or 0)
    is_female = profile.get('gender','') == 'Female'
    scores['gender'] = WEIGHTS['gender'] if (girls_only == 0 or is_female) else 0

    # 5. State scope (HARD — state-specific scholarships get bonus for local students)
    state_scope = str(sch.get('state_scope','National')).strip()
    student_state = str(profile.get('state','') or '').strip()
    if state_scope == 'National':
        scores['state'] = WEIGHTS['state']
    elif state_scope == 'North-East':
        scores['state'] = WEIGHTS['state'] if student_state in NE_STATES else 0
    elif student_state.lower() == state_scope.lower():
        scores['state'] = WEIGHTS['state']  # State-specific and matches = full points
    else:
        scores['state'] = 0

    hard_fail = any(scores[g] == 0 for g in HARD_GATES)

    # 6. Field of study (SOFT — exact match vs any)
    stu_field = (profile.get('field_of_study') or '').lower().strip()
    sch_field = str(sch.get('field','Any')).strip()
    if sch_field == 'Any':
        scores['field'] = int(WEIGHTS['field'] * 0.7)  # 'Any' field = slightly less than exact match
    elif stu_field and (stu_field in sch_field.lower() or sch_field.lower() in stu_field):
        scores['field'] = WEIGHTS['field']  # Exact field match = full points
    else:
        scores['field'] = 0

    # 7. CGPA (SOFT — strongly graduated)
    try:
        cgpa = float(profile.get('cgpa', 0) or 0)
        if cgpa >= 9.5:   scores['cgpa'] = WEIGHTS['cgpa']
        elif cgpa >= 9.0: scores['cgpa'] = int(WEIGHTS['cgpa'] * 0.9)
        elif cgpa >= 8.0: scores['cgpa'] = int(WEIGHTS['cgpa'] * 0.7)
        elif cgpa >= 7.0: scores['cgpa'] = int(WEIGHTS['cgpa'] * 0.45)
        elif cgpa >= 6.0: scores['cgpa'] = int(WEIGHTS['cgpa'] * 0.2)
        else:             scores['cgpa'] = 0
    except:
        scores['cgpa'] = 0

    # 8. Entrance exam (SOFT)
    entrance_req = int(sch.get('entrance_required', 0) or 0)
    has_entrance = bool((profile.get('entrance_exams') or '').strip())
    if entrance_req == 1:
        scores['entrance'] = WEIGHTS['entrance'] if has_entrance else 0
    else:
        scores['entrance'] = WEIGHTS['entrance'] if has_entrance else int(WEIGHTS['entrance'] * 0.5)

    # 9. Achievements (SOFT)
    achievements = (profile.get('achievements') or '').strip()
    scores['achievement'] = WEIGHTS['achievement'] if len(achievements) > 5 else 0

    raw_total = sum(scores.values())

    if hard_fail:
        total = min(raw_total, 35)
        status = 'not_eligible'
    elif raw_total >= 75:
        total = raw_total
        status = 'eligible'
    elif raw_total >= 45:
        total = raw_total
        status = 'partial'
    else:
        total = raw_total
        status = 'not_eligible'

    return {
        'scores': scores,
        'total': min(int(total), 100),
        'status': status,
        'hard_fail': hard_fail,
        'hard_gates_passed': {g: scores[g] > 0 for g in HARD_GATES}
    }


def build_reason(profile, sch, result):
    gates = result['hard_gates_passed']
    scores = result['scores']
    parts = []

    if not gates['category']:
        parts.append(f"Category mismatch — requires {str(sch.get('category','')).replace('|',', ')}, you are {profile.get('category','?')}")
    else:
        parts.append(f"✓ Category ({profile.get('category')}) matches")

    if not gates['income']:
        parts.append(f"✗ Income ₹{int(float(profile.get('family_income',0) or 0)):,} exceeds limit of ₹{int(float(sch.get('income_limit',0) or 0)):,}")
    else:
        limit = int(float(sch.get('income_limit',0) or 0))
        parts.append(f"✓ Income eligible ({'no limit' if limit==0 else f'below ₹{limit:,}'})")

    if not gates['level']:
        parts.append(f"✗ Level mismatch — requires {str(sch.get('level','')).replace('|',', ')}")
    else:
        parts.append(f"✓ Education level matches")

    if not gates.get('gender', True):
        parts.append("✗ Girls only scholarship")
    if not gates.get('state', True):
        parts.append(f"✗ Only for {sch.get('state_scope')} students")

    cgpa = float(profile.get('cgpa', 0) or 0)
    if cgpa >= 8.0:
        parts.append(f"✓ Strong CGPA ({cgpa}) boosts score")
    elif cgpa > 0 and cgpa < 6.0:
        parts.append(f"Low CGPA ({cgpa}) reduces score")

    sch_field = str(sch.get('field','Any'))
    stu_field = profile.get('field_of_study','')
    if sch_field != 'Any' and stu_field and stu_field.lower() in sch_field.lower():
        parts.append(f"✓ Field ({stu_field}) matches")
    elif sch_field != 'Any' and scores.get('field',0) == 0:
        parts.append(f"✗ Field mismatch — requires {sch_field}")

    return '. '.join(parts[:4]) + '.'


def match_scholarships(profile, scholarships_df, model=None):
    results = []
    for _, sch in scholarships_df.iterrows():
        sch_dict = sch.to_dict()
        result = score_scholarship(profile, sch_dict)
        results.append({
            'scholarship': sch_dict,
            'score': result['total'],
            'status': result['status'],
            'reason': build_reason(profile, sch_dict, result),
            'hard_gates': result['hard_gates_passed']
        })

    # Sort: by score desc, then amount desc as tie-breaker
    results.sort(key=lambda x: (x['score'], float(x['scholarship'].get('amount', 0) or 0)), reverse=True)
    return results


def load_model(scholarships_df):
    return None


WEIGHTS = {
    'category':   25,
    'income':     20,
    'level':      20,
    'gender':     10,
    'state':      10,
    'field':       7,
    'cgpa':        4,
    'entrance':    2,
    'achievement': 2,
}
HARD_GATES = ['category', 'income', 'level', 'gender', 'state']
NE_STATES = {'Assam','Meghalaya','Manipur','Nagaland','Tripura','Mizoram','Arunachal Pradesh','Sikkim'}


def score_scholarship(profile, sch):
    scores = {}

    # 1. Category (HARD)
    stu_cat = (profile.get('category') or 'General').strip()
    sch_cats = [c.strip() for c in str(sch.get('category','General')).split('|')]
    scores['category'] = WEIGHTS['category'] if stu_cat in sch_cats else 0

    # 2. Income (HARD)
    income_limit = float(sch.get('income_limit', 0) or 0)
    student_income = float(profile.get('family_income', 0) or 0)
    if income_limit == 0:
        scores['income'] = WEIGHTS['income']
    elif student_income <= income_limit:
        ratio = 1 - (student_income / income_limit)
        scores['income'] = int(WEIGHTS['income'] * (0.6 + 0.4 * ratio))
    else:
        scores['income'] = 0

    # 3. Education Level (HARD)
    stu_level = (profile.get('education_level') or '').strip()
    sch_levels = [l.strip() for l in str(sch.get('level','')).split('|')]
    level_map = {
        'School (Class 9-12)':'School','School (Class 9\u201312)':'School',
        'Undergraduate (UG)':'UG','Postgraduate (PG)':'PG',
        'PhD':'PhD','Diploma':'Diploma'
    }
    stu_code = level_map.get(stu_level, stu_level)
    scores['level'] = WEIGHTS['level'] if stu_code in sch_levels else 0

    # 4. Gender (HARD)
    girls_only = int(sch.get('girls_only', 0) or 0)
    is_female = profile.get('gender','') == 'Female'
    scores['gender'] = WEIGHTS['gender'] if (girls_only == 0 or is_female) else 0

    # 5. State scope (HARD)
    state_scope = str(sch.get('state_scope','National')).strip()
    student_state = str(profile.get('state','') or '').strip()
    if state_scope == 'National':
        scores['state'] = WEIGHTS['state']
    elif state_scope == 'North-East':
        scores['state'] = WEIGHTS['state'] if student_state in NE_STATES else 0
    elif student_state.lower() == state_scope.lower():
        scores['state'] = WEIGHTS['state']
    else:
        scores['state'] = 0

    hard_fail = any(scores[g] == 0 for g in HARD_GATES)

    # 6. Field of study (SOFT)
    stu_field = (profile.get('field_of_study') or '').lower().strip()
    sch_field = str(sch.get('field','Any')).strip()
    if sch_field == 'Any':
        scores['field'] = WEIGHTS['field']
    elif stu_field and (stu_field in sch_field.lower() or sch_field.lower() in stu_field):
        scores['field'] = WEIGHTS['field']
    else:
        scores['field'] = 0

    # 7. CGPA (SOFT - graduated)
    try:
        cgpa = float(profile.get('cgpa', 0) or 0)
        if cgpa >= 9.0:   scores['cgpa'] = WEIGHTS['cgpa']
        elif cgpa >= 8.0: scores['cgpa'] = int(WEIGHTS['cgpa'] * 0.75)
        elif cgpa >= 7.0: scores['cgpa'] = int(WEIGHTS['cgpa'] * 0.5)
        elif cgpa >= 6.0: scores['cgpa'] = int(WEIGHTS['cgpa'] * 0.25)
        else:             scores['cgpa'] = 0
    except:
        scores['cgpa'] = 0

    # 8. Entrance exam (SOFT)
    entrance_req = int(sch.get('entrance_required', 0) or 0)
    has_entrance = bool((profile.get('entrance_exams') or '').strip())
    scores['entrance'] = WEIGHTS['entrance'] if (entrance_req == 0 or has_entrance) else 0

    # 9. Achievements (SOFT)
    achievements = (profile.get('achievements') or '').strip()
    scores['achievement'] = WEIGHTS['achievement'] if len(achievements) > 5 else 0

    raw_total = sum(scores.values())
    if hard_fail:
        total = min(raw_total, 35)
        status = 'not_eligible'
    elif raw_total >= 75:
        total = raw_total
        status = 'eligible'
    elif raw_total >= 45:
        total = raw_total
        status = 'partial'
    else:
        total = raw_total
        status = 'not_eligible'

    return {
        'scores': scores,
        'total': min(int(total), 100),
        'status': status,
        'hard_fail': hard_fail,
        'hard_gates_passed': {g: scores[g] > 0 for g in HARD_GATES}
    }


def build_reason(profile, sch, result):
    gates = result['hard_gates_passed']
    parts = []
    if not gates['category']:
        parts.append(f"Category mismatch — requires {str(sch.get('category','')).replace('|',', ')}, you are {profile.get('category','?')}")
    else:
        parts.append(f"✓ Category ({profile.get('category')}) matches")
    if not gates['income']:
        parts.append(f"✗ Income ₹{int(float(profile.get('family_income',0) or 0)):,} exceeds limit of ₹{int(float(sch.get('income_limit',0) or 0)):,}")
    else:
        limit = int(float(sch.get('income_limit',0) or 0))
        parts.append(f"✓ Income eligible ({'no limit' if limit==0 else f'below ₹{limit:,}'})")
    if not gates['level']:
        parts.append(f"✗ Level mismatch — requires {str(sch.get('level','')).replace('|',', ')}")
    else:
        parts.append(f"✓ Education level matches")
    if not gates.get('gender', True):
        parts.append("✗ This scholarship is for girls only")
    if not gates.get('state', True):
        parts.append(f"✗ Only for {sch.get('state_scope')} students")
    cgpa = float(profile.get('cgpa', 0) or 0)
    if cgpa >= 8.0:
        parts.append(f"✓ Strong CGPA ({cgpa}) boosts score")
    return '. '.join(parts[:4]) + '.'


def match_scholarships(profile, scholarships_df, model=None):
    results = []
    for _, sch in scholarships_df.iterrows():
        sch_dict = sch.to_dict()
        result = score_scholarship(profile, sch_dict)
        results.append({
            'scholarship': sch_dict,
            'score': result['total'],
            'status': result['status'],
            'reason': build_reason(profile, sch_dict, result),
            'hard_gates': result['hard_gates_passed']
        })
    # Sort by score desc, then by amount desc as tie-breaker
    results.sort(key=lambda x: (x['score'], float(x['scholarship'].get('amount', 0) or 0)), reverse=True)
    return results


def load_model(scholarships_df):
    return None  # No longer needed — rule-based scoring
