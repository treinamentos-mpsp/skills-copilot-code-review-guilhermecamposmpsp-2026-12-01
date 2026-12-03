# Mergington High School Activities API

A super simple FastAPI application that allows students to view and sign up for extracurricular activities.

## Features

- View all available extracurricular activities
- Sign up for activities
- View current school announcements
- Signed-in teachers can publish, schedule, edit and delete announcements

## Getting Started

1. Install the dependencies:

   ```
   pip install -r requirements.txt
   ```

2. From the repository root, start MongoDB if it is not already running:

   ```bash
   ./.devcontainer/startMongoDB.sh
   ```

3. Run the application (HTTP development only):

   ```bash
   SESSION_COOKIE_SECURE=false python -m uvicorn src.app:app --reload
   ```

4. Open your browser and go to:
   - Application: http://localhost:8000
   - API documentation: http://localhost:8000/docs
   - Alternative documentation: http://localhost:8000/redoc

## API Endpoints

| Method | Endpoint                                                          | Description                                                         |
| ------ | ----------------------------------------------------------------- | ------------------------------------------------------------------- |
| GET    | `/activities`                                                     | Get all activities with their details and current participant count |
| POST   | `/activities/{activity_name}/signup?email=student@mergington.edu` | Sign up for an activity                                             |

### Authentication and Announcements

| Method | Endpoint | Description |
| ------ | -------- | ----------- |
| POST | `/auth/login` | Accept JSON `username` and `password`; issue an HttpOnly session cookie and return user information plus `csrf_token`. |
| GET | `/auth/check-session` | Validate the session cookie and return user information plus `csrf_token`. |
| POST | `/auth/logout` | Revoke the current session and clear its cookie (204). Requires the CSRF header. |
| GET | `/announcements` | Public list of all currently active announcements, with presentation `timezone`. |
| GET | `/announcements/manage` | Authenticated list of all announcements, including scheduled and expired entries, with status and `timezone`. |
| POST | `/announcements` | Create an announcement (201). Requires authentication and the CSRF header. |
| PUT | `/announcements/{id}` | Update an announcement. Requires authentication and the CSRF header. |
| DELETE | `/announcements/{id}` | Delete an announcement (204). Requires authentication and the CSRF header. |

Announcement writes accept JSON, for example:

```json
{
   "message": "Registration closes this Friday.",
   "starts_at": null,
   "expires_at": "2099-12-01T17:00:00"
}
```

Messages are plain text, trimmed, nonempty and limited to 2,000 characters.
`expires_at` is required and must be in the future; `starts_at` is optional and,
when supplied, must precede expiration. Dates must be ISO 8601 strings. Dates
without an offset use the configured announcement timezone, not the browser or
server timezone. Offset-aware dates are accepted and normalized to UTC. Ambiguous
or nonexistent local times are rejected. Responses use UTC ISO 8601 dates.

An announcement is public when its start is absent or has arrived, and its
expiration has not arrived. Expired entries remain available in management;
editing one requires a new future expiration. The public noticeboard refreshes
every 15 seconds while visible, on window focus, and after management changes.

All signed-in teachers can manage announcements, regardless of role. Send the
session's `csrf_token` as `X-CSRF-Token` on announcement writes and logout.
Sessions expire after the configured lifetime and are explicitly checked on each
request, even before MongoDB removes expired session documents.

Responses use 401 for missing/expired authentication, 403 for invalid CSRF,
404 for absent/invalid announcement IDs, 422 for invalid input and 503 for
database unavailability. Internal errors are logged server-side; the UI presents
its own generic feedback without exposing database errors or submitted values.

**Authentication contract change:** login credentials now belong in a JSON body,
never a query string. `/auth/check-session` no longer treats a username as proof
of login. The frontend restores authentication from the cookie, not localStorage.
Existing activity authorization rules are unchanged by this feature.

### Configuration

| Environment variable | Default | Purpose |
| -------------------- | ------- | ------- |
| `MONGODB_URI` | `mongodb://localhost:27017/` | MongoDB connection URI. |
| `MONGODB_DATABASE` | `mergington_high` | Database name. |
| `ANNOUNCEMENT_TIMEZONE` | `America/Sao_Paulo` | Scheduling and display timezone. |
| `SESSION_HOURS` | `8` | Session lifetime in hours. |
| `SESSION_COOKIE_SECURE` | `true` | HTTPS-only cookies; set `false` only for local HTTP development. |

Production must use HTTPS and retain secure cookies. Cookies are HttpOnly and
SameSite=Strict; only hashed session tokens are stored in MongoDB. Teacher
passwords remain protected by Argon2.

## Data Model

The application uses a simple data model with meaningful identifiers:

1. **Activities** - Uses activity name as identifier:

   - Description
   - Schedule
   - Maximum number of participants allowed
   - List of student emails who are signed up

2. **Students** - Uses email as identifier:
   - Name
   - Grade level

3. **Announcements** - MongoDB ID, message, optional `starts_at` and required
   `expires_at`. Dates are stored in UTC. No TTL index removes historical announcements.

Data is persisted in MongoDB. Initialization adds an example announcement with a
future expiration, independently of existing activities and teachers. A persistent
seed marker prevents duplicate examples or restoring an intentionally deleted
example after a restart. Session documents have a TTL index for cleanup.
