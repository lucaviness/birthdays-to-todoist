# birthdays-to-todoist

Reads birthdays from Apple Calendar's auto-generated **Birthdays** calendar (synced from Contacts) and creates recurring annual Todoist tasks due on each birthday.

Tasks are titled `First Last's birthday` and recur every year on the birthday.

## Prerequisites

- macOS with Apple Contacts / Calendar (the "Birthdays" calendar must be enabled in Calendar.app)
- Python 3.10+
- `requests` library (`pip install requests`)
- A [Todoist](https://todoist.com) account and API token

## Setup

### 1. Get your Todoist API token

Todoist → Settings → Integrations → Developer → copy your API token.

### 2. Get your Todoist project ID

Open Todoist in a browser, navigate to the project you want tasks added to, and copy the numeric ID from the URL:

```
https://app.todoist.com/app/project/6g3rjcMrHqMMF4Jm
                                              ^^^^^^^^^^^^^^^^ this is your project ID
```

### 3. Set environment variables

Create a `.env` file in the project directory (recommended):

```
TODOIST_API_TOKEN=your_token_here
TODOIST_PROJECT_ID=your_project_id_here
```

Or export them in your shell:

```bash
export TODOIST_API_TOKEN="your_token_here"
export TODOIST_PROJECT_ID="your_project_id_here"
```

## Usage

**Dry run first** — shows what would be created without touching Todoist:

```bash
python3 birthday_to_todoist.py --dry-run
```

**Real run** — creates tasks and logs them to `synced_birthdays.json`:

```bash
python3 birthday_to_todoist.py
```

**Test with one task:**

```bash
python3 birthday_to_todoist.py --limit 1
```

## How deduplication works

Every person synced is recorded in `synced_birthdays.json` (gitignored — stays on your machine). On future runs, anyone already in that file is skipped, even if you deleted their Todoist task. This means:

- Re-running the script is always safe — no duplicates
- If you delete a task for someone you don't care about, it stays gone
- Only brand-new contacts get added on subsequent runs

## Grant Calendar access

The first run may prompt macOS to grant Terminal access to Calendars. Accept the prompt in **System Settings → Privacy & Security → Calendars**.
