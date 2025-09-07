# Task Management REST API (Flask)

A simple RESTful API for managing projects and tasks with user authentication, input validation, database relationships, and interactive API docs via Swagger (OpenAPI).

## Features
- User authentication with JWT (register/login)
- Authorization on protected routes with Bearer tokens
- CRUD for Projects and Tasks
- SQLAlchemy models with relationships and constraints
- Input validation via Marshmallow schemas
- Error handling for validation, integrity, and generic errors (JSON responses)
- Auto-generated API docs and interactive testing via Swagger UI at `/docs`

## Tech Stack
- Flask, Flask-RESTX, Flask-JWT-Extended, Flask-SQLAlchemy
- Marshmallow for validation
- SQLite by default (configurable)

## Project Structure
```
Rest/
├─ app.py               # Application, models, schemas, routes, docs
├─ requirements.txt     # Python dependencies
└─ venv/                # (optional) Python virtual environment
```

## Prerequisites
- Python 3.10+
- Windows PowerShell (or any shell)

## Setup
1) Clone/download the repository to your machine.
2) (Optional) Create and activate a virtual environment:
```powershell
python -m venv venv
./venv/Scripts/Activate.ps1
```
3) Install dependencies:
```powershell
pip install -r requirements.txt
```

## Configuration
Environment variables (optional; sensible defaults provided):
- `DATABASE_URL` — SQLAlchemy URL. Default: `sqlite:///app.db` (in project root).
- `SECRET_KEY` — JWT secret key. Default: `super-secret-key`.
- `JWT_EXPIRES_HOURS` — Access token lifetime in hours. Default: `24`.
- `PORT` — Server port. Default: `5000`.

Use a `.env` file in the project root if desired:
```
DATABASE_URL=sqlite:///app.db
SECRET_KEY=change-me
JWT_EXPIRES_HOURS=24
PORT=5000
```

## Running the App
Start the development server (auto-creates the SQLite DB and tables on first run):
```powershell
python app.py
```
- Base URL: `http://127.0.0.1:5000`
- Health check: `GET /health`
- Swagger UI: `GET /docs`

Alternative run (Flask CLI):
```powershell
$env:FLASK_APP = "app:create_app"
flask run
```

Create tables without starting the server (optional):
```powershell
python -c "from app import create_app, db; app=create_app(); ctx=app.app_context(); ctx.push(); db.create_all(); print('DB created'); ctx.pop()"
```

## Using Swagger (OpenAPI) for Testing
1) Open the docs in your browser: `http://127.0.0.1:5000/docs`
2) Register a user:
   - POST `/auth/register` with JSON body:
```json
{
  "username": "alice",
  "email": "alice@example.com",
  "password": "secret123"
}
```
3) Login to get a JWT:
   - POST `/auth/login` with JSON body:
```json
{
  "username": "alice",
  "password": "secret123"
}
```
   - Copy the `access_token` from the response.
4) Click the "Authorize" button in Swagger UI.
   - Enter: `Bearer <paste_access_token>`
5) Call protected endpoints (lock icon). Example:
   - POST `/projects/`, then POST `/tasks/`, etc.

Exportable spec for Postman: `GET http://127.0.0.1:5000/swagger.json` (Import this URL in Postman).

## Testing with Postman
- Base: `http://127.0.0.1:5000`
- Register: POST `/auth/register`
- Login: POST `/auth/login` → copy `access_token`
- Set header for protected calls:
  - `Authorization: Bearer <access_token>`
- Create project: POST `/projects/`
- Create task: POST `/tasks/`
- List tasks: GET `/tasks/`
- Update task: PUT `/tasks/{id}`
- Delete task: DELETE `/tasks/{id}`


## API Overview
- Auth
  - POST `/auth/register` — create user
  - POST `/auth/login` — get JWT
- Users (protected)
  - GET `/users/` — list users
- Projects
  - GET `/projects/` — list projects (public)
  - POST `/projects/` — create (owner = current user)
  - GET `/projects/{project_id}` — get project
  - PUT `/projects/{project_id}` — update (owner only)
  - DELETE `/projects/{project_id}` — delete (owner only)
- Tasks
  - GET `/tasks/` — list tasks (public; filters: `project_id`, `assignee_id`, `status`)
  - POST `/tasks/` — create (project owner only)
  - GET `/tasks/{task_id}` — get task
  - PUT `/tasks/{task_id}` — update (project owner or task assignee)
  - DELETE `/tasks/{task_id}` — delete (project owner only)

## Data Model & Constraints
- `User` 1—N `Project` (owner)
- `Project` 1—N `Task`
- `User` 1—N `Task` (assignee)
- Unique: `username`, `email`
- FK constraints between related tables
- `Task.status` constrained to `pending | in_progress | done`

## Error Handling
- Validation errors → 400 with field messages (Marshmallow)
- Integrity errors (unique/FK/constraints) → 400 with details
- Not found → 404 JSON
- Unhandled exceptions → 500 JSON

## Troubleshooting
- "ModuleNotFoundError: No module named 'app.main'": Use `from app import create_app` (the app is in `app.py`).
- JWT fails: Ensure header is `Authorization: Bearer <token>` and token not expired.
- SQLite locking on Windows: avoid multiple concurrent writers; try again or use a different DB URL.
