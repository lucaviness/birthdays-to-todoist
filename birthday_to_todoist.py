#!/usr/bin/env python3
"""
Birthday Calendar → Todoist Tasks

Reads birthdays from Apple Calendar's "Birthdays" calendar and creates
recurring annual Todoist tasks 7 days before each birthday.

Usage:
    python3 birthday_to_todoist.py [--dry-run]

Environment:
    TODOIST_API_TOKEN — your Todoist API token (or set it in the script below)
"""

import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta

import requests

# ── Configuration ──────────────────────────────────────────────────────────────
TODOIST_API_TOKEN = os.environ.get("TODOIST_API_TOKEN", "")
TRACKING_FILE = os.path.join(os.path.dirname(__file__), "synced_birthdays.json")
CALENDAR_NAME = "Birthdays"
TODOIST_TASKS_URL = "https://api.todoist.com/api/v1/tasks"
TODOIST_PROJECT_ID = os.environ.get("TODOIST_PROJECT_ID", "")  # Your Todoist project ID (see README)

DRY_RUN = "--dry-run" in sys.argv

_limit_arg = next((sys.argv[i+1] for i, a in enumerate(sys.argv) if a == "--limit"), None)
LIMIT = int(_limit_arg) if _limit_arg else None

# Month name → number mapping for AppleScript date strings
MONTH_MAP = {
    "January": 1, "February": 2, "March": 3, "April": 4,
    "May": 5, "June": 6, "July": 7, "August": 8,
    "September": 9, "October": 10, "November": 11, "December": 12,
}


# ── Step 1: Extract birthday events via osascript ──────────────────────────────
def fetch_birthdays_from_calendar() -> list[dict]:
    """
    Uses AppleScript to read all events from the Birthdays calendar.
    Returns a list of dicts: {"title": str, "date": str}
    """
    script = f"""
    set output to ""
    tell application "Calendar"
        set cal to calendar "{CALENDAR_NAME}"
        set evts to every event of cal
        repeat with e in evts
            set t to summary of e
            set d to start date of e
            set output to output & t & "|" & (d as string) & linefeed
        end repeat
    end tell
    return output
    """
    result = subprocess.run(
        ["osascript", "-e", script],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        print(f"ERROR: AppleScript failed:\n{result.stderr}", file=sys.stderr)
        sys.exit(1)

    events = []
    for line in result.stdout.strip().splitlines():
        line = line.strip()
        if "|" not in line:
            continue
        title, date_str = line.split("|", 1)
        events.append({"title": title.strip(), "date": date_str.strip()})
    return events


# ── Step 2: Parse name and date ────────────────────────────────────────────────
def parse_birthday(event: dict) -> dict | None:
    """
    Extracts the person's name and (month, day) from an event dict.
    Expects titles like "Ada Lovelace's Birthday".
    Returns {"name": str, "month": int, "day": int} or None if unparseable.
    """
    title = event["title"]
    date_str = event["date"]

    # Strip "'s Birthday" suffix (handles both ' and ')
    name = re.sub(r"['\u2019]s Birthday$", "", title, flags=re.IGNORECASE).strip()
    if not name or name == title:
        # Fallback: try plain " Birthday" suffix
        name = re.sub(r" Birthday$", "", title, flags=re.IGNORECASE).strip()

    # Parse AppleScript date string, e.g.:
    #   "Thursday, February 22, 1604 at 12:00:00 AM"
    #   "Monday, March 1, 2000 at 12:00:00 AM"
    month, day = None, None
    for month_name, month_num in MONTH_MAP.items():
        pattern = rf"{month_name}\s+(\d+)"
        m = re.search(pattern, date_str)
        if m:
            month = month_num
            day = int(m.group(1))
            break

    if month is None or day is None:
        print(f"  WARN: Could not parse date from '{date_str}' for '{title}'")
        return None

    return {"name": name, "month": month, "day": day}


# ── Step 3: Load tracking file ─────────────────────────────────────────────────
def load_tracking() -> dict:
    """Returns {name: "MM-DD"} from the tracking JSON file."""
    if not os.path.exists(TRACKING_FILE):
        return {}
    with open(TRACKING_FILE) as f:
        return json.load(f)


def save_tracking(tracking: dict) -> None:
    with open(TRACKING_FILE, "w") as f:
        json.dump(tracking, f, indent=2, sort_keys=True)


# ── Step 4: Calculate reminder date ───────────────────────────────────────────
def reminder_date(month: int, day: int) -> tuple[int, int]:
    """
    Returns (reminder_month, reminder_day) for 7 days before the birthday.
    Uses year 2000 as a safe leap-year reference so Feb 29 works correctly.
    """
    bday = datetime(2000, month, day)
    reminder = bday - timedelta(days=7)
    return reminder.month, reminder.day


MONTH_ABBR = [
    "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]


# ── Step 5: Create Todoist task ────────────────────────────────────────────────
def create_todoist_task(name: str, month: int, day: int, remind_month: int, remind_day: int) -> bool:
    """
    POST a new recurring task to Todoist.
    Returns True on success, False on failure.
    """
    due_string = f"every {MONTH_ABBR[remind_month]} {remind_day}"
    payload = {
        "content": f"{name}'s birthday ({MONTH_ABBR[month]} {day})",
        "due_string": due_string,
        "priority": 1,
        "project_id": TODOIST_PROJECT_ID,
    }
    headers = {
        "Authorization": f"Bearer {TODOIST_API_TOKEN}",
        "Content-Type": "application/json",
    }
    resp = requests.post(TODOIST_TASKS_URL, headers=headers, json=payload)
    if resp.status_code == 200:
        return True
    print(f"  ERROR creating task for {name}: {resp.status_code} {resp.text}", file=sys.stderr)
    return False


# ── Main ───────────────────────────────────────────────────────────────────────
def main():
    if not DRY_RUN and not TODOIST_API_TOKEN:
        print("ERROR: Set TODOIST_API_TOKEN env var or edit the script.", file=sys.stderr)
        sys.exit(1)

    print(f"{'[DRY RUN] ' if DRY_RUN else ''}Reading from Apple Calendar: {CALENDAR_NAME!r}\n")

    raw_events = fetch_birthdays_from_calendar()
    print(f"Found {len(raw_events)} events in calendar.\n")

    tracking = load_tracking()

    new_count = 0
    skipped_count = 0
    error_count = 0

    for event in (raw_events[:LIMIT] if LIMIT else raw_events):
        parsed = parse_birthday(event)
        if parsed is None:
            error_count += 1
            continue

        name = parsed["name"]
        month = parsed["month"]
        day = parsed["day"]
        key = f"{month:02d}-{day:02d}"

        # Check tracking file
        if name in tracking and tracking[name] == key:
            print(f"  SKIP  {name} ({MONTH_ABBR[month]} {day}) — already synced")
            skipped_count += 1
            continue

        # Calculate reminder date
        r_month, r_day = reminder_date(month, day)
        due_string = f"every {MONTH_ABBR[r_month]} {r_day}"

        print(f"  {'WOULD CREATE' if DRY_RUN else 'CREATING'}  {name!r:40s} birthday {MONTH_ABBR[month]} {day:2d}  →  remind {due_string}")

        if not DRY_RUN:
            ok = create_todoist_task(name, month, day, r_month, r_day)
            if ok:
                tracking[name] = key
                save_tracking(tracking)
                new_count += 1
            else:
                error_count += 1
        else:
            new_count += 1

    print(f"\n{'─' * 60}")
    print(f"{'Would create' if DRY_RUN else 'Created'}:  {new_count}")
    print(f"Skipped:  {skipped_count}")
    print(f"Errors:   {error_count}")
    if DRY_RUN:
        print("\nRun without --dry-run to create the tasks.")


if __name__ == "__main__":
    main()
