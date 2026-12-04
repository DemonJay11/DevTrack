# DevTrack

A minimal backend API for tracking engineering issues — a stripped-down GitHub Issues.
Engineers (**Reporters**) file **Issues**, set priorities and track status.

Built with Django, with plain-Python OOP classes for the data model and two JSON
files (`reporters.json`, `issues.json`) as the data store — no database.

## Project structure

```
DevTrack/
├── manage.py
├── devtrack/                 # Django project
│   ├── settings.py           # 'issues' in INSTALLED_APPS + JSON file paths
│   └── urls.py               # includes issues.urls under /api/
├── issues/                   # Django app
│   ├── models.py             # OOP classes: BaseEntity, Reporter, Issue, CriticalIssue, LowPriorityIssue
│   ├── views.py              # request handling + JSON file read/write
│   └── urls.py               # /api/reporters/ and /api/issues/
├── reporters.json            # reporter data store
├── issues.json               # issue data store
├── DevTrack.postman_collection.json
└── requirements.txt
```

## How to run

Requires Python 3.10+.

```bash
git clone <your-repo-url>
cd DevTrack

python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
python manage.py runserver
```

The API is now at `http://127.0.0.1:8000/api/`.

**Postman:** import `DevTrack.postman_collection.json`. It sets `{{base_url}}` to
`http://127.0.0.1:8000/api` and has a success and failure request for every endpoint.
Run it top to bottom against empty data files (reset them with `[]` to start over).

## Data model

| Reporter | Issue |
|---|---|
| `id` – unique integer | `id` – unique integer |
| `name` – full name | `title` – short summary |
| `email` – contact email | `description` – full details |
| `team` – e.g. backend, frontend, devops | `status` – `open` / `in_progress` / `resolved` / `closed` |
| | `priority` – `low` / `medium` / `high` / `critical` |
| | `reporter_id` – ID of the Reporter who filed it |
| | `created_at` – set automatically with `str(datetime.now())` |

One Reporter → many Issues. The link is stored on the Issue (`reporter_id`).

### OOP design (`issues/models.py`)

- **`BaseEntity`** (abstract, `ABC`) — declares the abstract `validate()` and provides a
  shared `to_dict()` that serialises the object's attributes.
- **`Reporter(BaseEntity)`** — validates that name and team are not empty and email contains `@`.
- **`Issue(BaseEntity)`** — validates that title is not empty and that status and priority
  are allowed values. `describe()` returns `"<title> [<priority>]"`.
- **`CriticalIssue(Issue)`** — overrides `describe()` → `"[URGENT] <title> — needs immediate attention"`.
- **`LowPriorityIssue(Issue)`** — overrides `describe()` → `"<title> — low priority, handle when free"`.

`POST /api/issues/` picks the subclass from `priority` (critical → `CriticalIssue`,
low → `LowPriorityIssue`, medium/high → `Issue`), calls `validate()`, stores
`to_dict()`, and returns it with `describe()` as `message`.

## Endpoints

### Reporters

| Method | URL | What it does | Responses |
|---|---|---|---|
| POST | `/api/reporters/` | Create a reporter. Body: `name`, `email`, `team`, optional `id` | 201 created · 400 validation error · 409 id already exists |
| GET | `/api/reporters/` | List all reporters | 200 |
| GET | `/api/reporters/?id=1` | Get one reporter by id | 200 · 400 id not an integer · 404 `Reporter not found` |

### Issues

| Method | URL | What it does | Responses |
|---|---|---|---|
| POST | `/api/issues/` | Create an issue. Body: `title`, `priority`, `reporter_id`, plus `description`, `status` (default `open`), optional `id` | 201 created (with `message`) · 400 validation error / unknown reporter · 409 id already exists |
| GET | `/api/issues/` | List all issues | 200 |
| GET | `/api/issues/?id=1` | Get one issue by id | 200 · 400 id not an integer · 404 `Issue not found` |
| GET | `/api/issues/?status=open` | List issues with the given status | 200 · 400 invalid status |

Any other HTTP method returns **405**. A body that is not valid JSON returns **400**.

### Example: `POST /api/issues/`

Request

```json
{
  "id": 1,
  "title": "Login button not working on mobile",
  "description": "Users on iOS 17 cannot tap the login button",
  "status": "open",
  "priority": "critical",
  "reporter_id": 1
}
```

201 Created

```json
{
  "id": 1,
  "title": "Login button not working on mobile",
  "description": "Users on iOS 17 cannot tap the login button",
  "status": "open",
  "priority": "critical",
  "reporter_id": 1,
  "created_at": "2026-12-04 22:56:15.801164",
  "message": "[URGENT] Login button not working on mobile — needs immediate attention"
}
```

400 Bad Request (empty title)

```json
{ "error": "Title cannot be empty" }
```

404 Not Found (`GET /api/issues/?id=99`)

```json
{ "error": "Issue not found" }
```

## Postman screenshots

**Success — `POST /api/issues/` (201 Created)**

![POST issue success](screenshots/post-issue-success.jpg)

**Failure — `POST /api/issues/` with empty title (400 Bad Request)**

![POST issue failure](screenshots/post-issue-failure.jpg)

**Failure — `GET /api/issues/?id=99` (404 Not Found)**

![GET issue not found](screenshots/get-issue-not-found.jpg)

## Design decision: validation lives in the classes, the view only picks the class

All rules about what a valid Reporter or Issue looks like live in `validate()` on
the class itself, and the view's job is just to build the right object, call
`validate()`, and turn a `ValueError` into a 400 response.

**Why:** the rules sit next to the data they protect, so there is one place to
change when, for example, a new status is added (`Issue.ALLOWED_STATUSES` — which
the `?status=` filter reuses too). Because `CriticalIssue` and `LowPriorityIssue`
inherit `validate()` and `to_dict()` from `Issue`, adding a new priority-specific
behaviour means writing one subclass that overrides `describe()` — no change to
validation or storage code.

Two smaller decisions follow from the same idea of keeping data consistent:

- **`reporter_id` must point at an existing reporter.** With JSON files there is no
  foreign-key constraint, so `POST /api/issues/` checks `reporters.json` itself and
  returns 400 otherwise. This keeps the 1:many relationship honest.
- **`id` is optional on POST.** If it is sent it is used (and a duplicate returns
  409 instead of silently creating two records with the same id); if it is
  omitted the next free id (`max + 1`) is assigned.
