"""
EduGrant – News Scheduler
Runs a background thread that refreshes all news caches once every 24 hours.
Start it once when app boots: from news_scheduler import start_scheduler
"""

import threading
import time
from datetime import datetime
from news_fetcher import (
    get_general_news, get_obc_news, get_engineering_news,
    get_deadlines_news, get_state_news, CACHE_HOURS
)

# Common Indian states to pre-warm cache for
COMMON_STATES = [
    'Haryana', 'Delhi', 'Maharashtra', 'Uttar Pradesh',
    'Rajasthan', 'Punjab', 'Gujarat', 'Karnataka',
    'Tamil Nadu', 'West Bengal', 'Bihar', 'Madhya Pradesh',
    'Jammu and Kashmir', 'Himachal Pradesh', 'Uttarakhand'
]

_scheduler_started = False
_scheduler_lock = threading.Lock()


def refresh_all_news():
    """Refresh all news caches. Called once per day."""
    print(f'[Scheduler] {datetime.now().strftime("%Y-%m-%d %H:%M")} — Refreshing news caches…')

    try:
        print('[Scheduler] Fetching general news…')
        get_general_news(force=True)
    except Exception as e:
        print(f'[Scheduler] General news error: {e}')

    try:
        print('[Scheduler] Fetching OBC news…')
        get_obc_news(force=True)
    except Exception as e:
        print(f'[Scheduler] OBC news error: {e}')

    try:
        print('[Scheduler] Fetching engineering news…')
        get_engineering_news(force=True)
    except Exception as e:
        print(f'[Scheduler] Engineering news error: {e}')

    try:
        print('[Scheduler] Fetching deadlines news…')
        get_deadlines_news(force=True)
    except Exception as e:
        print(f'[Scheduler] Deadlines news error: {e}')

    for state in COMMON_STATES:
        try:
            get_state_news(state, force=True)
        except Exception as e:
            print(f'[Scheduler] State news error ({state}): {e}')

    print(f'[Scheduler] All caches refreshed at {datetime.now().strftime("%Y-%m-%d %H:%M")}')


def _scheduler_loop():
    """Background loop — refresh every CACHE_HOURS hours."""
    # Wait 10 seconds after boot before first fetch
    time.sleep(10)
    while True:
        try:
            refresh_all_news()
        except Exception as e:
            print(f'[Scheduler] Loop error: {e}')
        # Sleep for CACHE_HOURS
        time.sleep(CACHE_HOURS * 3600)


def start_scheduler():
    """Start the background scheduler thread. Call once at app startup."""
    global _scheduler_started
    with _scheduler_lock:
        if _scheduler_started:
            return
        _scheduler_started = True
        t = threading.Thread(target=_scheduler_loop, daemon=True, name='NewsScheduler')
        t.start()
        print(f'[Scheduler] Started — will refresh news every {CACHE_HOURS}h')