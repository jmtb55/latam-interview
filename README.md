# Users API

REST API for user management built with FastAPI and PostgreSQL, deployed to Google Cloud Run with Cloud Build.

- Live API: https://users-api-xjasaxzeka-uc.a.run.app
- Swagger UI: https://users-api-xjasaxzeka-uc.a.run.app/docs

Every request under `/api/` needs an API key (see [Authentication](#authentication)).

## Stack

- Python 3.13, FastAPI, Pydantic v2
- PostgreSQL 16 with SQLAlchemy 2 and Alembic migrations
- pytest + coverage, ruff for linting and formatting, mypy (strict) for types
- Docker (multi-stage: `test` and `runtime` targets)
- GCP: Cloud Run, Cloud SQL, Secret Manager, Artifact Registry, Cloud Build
- Terraform for the infrastructure

## Project layout

```
app/
  api/            routers (users, health), dependencies and shared OpenAPI responses
  config.py       settings from environment variables
  db.py           engine and session handling
  models.py       SQLAlchemy models
  schemas.py      request/response models and validation rules
  repository.py   database access for users
  errors.py       domain exceptions and HTTP error mapping
  security.py     API key check, rate limiting, body limits, security headers
  ratelimit.py    in-memory sliding window rate limiter
  middleware.py   request id, access log, trailing slash and HEAD handling
  logging_config.py
migrations/       Alembic migrations
tests/            pytest suite
terraform/        GCP infrastructure
cloudbuild.yaml      deploy pipeline (push to main)
cloudbuild-pr.yaml   checks for pull requests
```

## Running locally

Requirements: Python 3.13, Docker with the compose plugin.

```bash
make install    # creates .venv and installs dependencies
make test       # starts Postgres in docker and runs the test suite
make lint       # ruff + mypy
make run        # applies migrations and starts the API on http://localhost:8080
```

Or run everything in containers:

```bash
docker compose up --build
```

The API is then on http://localhost:8080 and the docs on http://localhost:8080/docs. Locally the API key is `local-dev-key`.

Configuration is read from environment variables (or a `.env` file):

| Variable          | Default                                                 |
|-------------------|---------------------------------------------------------|
| `DATABASE_URL`    | `postgresql+psycopg://users:users@localhost:5432/users` |
| `LOG_LEVEL`       | `INFO`                                                  |
| `LOG_FORMAT`      | `json` (`text` is easier to read locally)               |
| `DB_POOL_SIZE`    | `5`                                                     |
| `DB_MAX_OVERFLOW` | `2`                                                     |
| `API_KEY_HASHES`  | empty (every `/api/` request is rejected). Comma-separated SHA-256 hex digests of the valid keys |
| `RATE_LIMIT_REQUESTS` / `RATE_LIMIT_WINDOW_SECONDS` | `600` / `60` |
| `AUTH_FAILURE_LIMIT` / `AUTH_FAILURE_WINDOW_SECONDS` | `20` / `300` |
| `MAX_BODY_BYTES`  | `16384`                                                 |
| `TRUSTED_PROXY_HOPS` | `0`. Number of proxies whose `X-Forwarded-For` entry is trusted (`1` on Cloud Run) |
| `DOCS_ENABLED`    | `true`. Serves `/docs` and `/openapi.json`              |

## API

All user endpoints live under `/api/v1/users`. A trailing slash is accepted on every path (no redirect), and `HEAD` works wherever `GET` does.

The OpenAPI spec at `/openapi.json` documents every field, parameter, error and header, with named request examples you can pick from in Swagger. Operation ids are short (`create_user`, `list_users`, ...) so generated clients read well.

| Method | Path                    | Description                      | Success |
|--------|-------------------------|----------------------------------|---------|
| POST   | `/api/v1/users`         | Create a user                    | 201     |
| GET    | `/api/v1/users`         | List users (paginated, filtered) | 200     |
| GET    | `/api/v1/users/{id}`    | Get a user                       | 200     |
| PUT    | `/api/v1/users/{id}`    | Replace a user                   | 200     |
| PATCH  | `/api/v1/users/{id}`    | Partially update a user          | 200     |
| DELETE | `/api/v1/users/{id}`    | Delete a user                    | 204     |
| GET    | `/health`               | Liveness, no database access     | 200     |
| GET    | `/health/ready`         | Readiness, checks the database   | 200/503 |

### Authentication

Send the API key in the `Authorization` header with the `Bearer` scheme:

```
Authorization: Bearer <api-key>
```

`X-API-Key: <api-key>` is accepted too, for clients that expect that convention. If both are sent, `Authorization` is the one checked.

- Every path under `/api/` requires it, including paths that don't exist, so a new route can't be published without protection by mistake. `/health`, `/health/ready` and the docs are public.
- Keys are only accepted in the header, never in the query string, so they don't end up in access logs or browser history.
- The server only knows the SHA-256 of each key and compares digests in constant time. More than one key can be active at once, which allows rotating keys without downtime.
- A missing or wrong key gets `401` with a `WWW-Authenticate: Bearer` header. After 20 wrong keys in 5 minutes, the client IP gets `429` for the rest of the window, even with a valid key. Requests without the header don't count, since they aren't guessing.
- In Swagger UI, use the **Authorize** button and paste the key.

### Rate limits

Each client IP can make 600 requests per minute to `/api/`. Responses carry `RateLimit-Limit`, `RateLimit-Remaining` and `RateLimit-Reset` (seconds) so clients can pace themselves. Over the limit the API answers `429` with `Retry-After`.

### User fields

| Field        | Type     | Rules                                                              |
|--------------|----------|--------------------------------------------------------------------|
| `id`         | UUID     | Generated by the server                                            |
| `username`   | string   | Required, unique, 3-32 chars of `a-z 0-9 . _ -`, stored lowercase   |
| `email`      | string   | Required, unique, valid email, stored lowercase                    |
| `first_name` | string   | Required, 1-100 chars, trimmed                                     |
| `last_name`  | string   | Required, 1-100 chars, trimmed                                     |
| `role`       | enum     | `admin`, `user` or `guest`. Defaults to `user`                     |
| `active`     | boolean  | Defaults to `true`                                                 |
| `created_at` | datetime | Set by the server, UTC                                             |
| `updated_at` | datetime | Set by the server, UTC, changes on every update                    |

Unknown fields in the request body are rejected, so clients can't set `id` or the timestamps.

### Errors

Errors use FastAPI's format, `{"detail": ...}`.

| Status | When                                                              |
|--------|-------------------------------------------------------------------|
| 401    | Missing or invalid API key                                        |
| 404    | The user id does not exist                                        |
| 409    | The username or email is already used by another user             |
| 413    | Request body larger than 16 KB                                    |
| 415    | `POST`, `PUT` or `PATCH` without `Content-Type: application/json`  |
| 422    | Invalid body, query parameter or path parameter (e.g. not a UUID) |
| 429    | Rate limit or failed-authentication limit hit. See `Retry-After`  |
| 503    | The database can't be reached                                     |
| 500    | Anything unexpected. Details are logged, never returned           |

### Examples

```bash
API=https://users-api-xjasaxzeka-uc.a.run.app
KEY=<api-key>
```

Create a user:

```bash
curl -i -X POST -H "Authorization: Bearer $KEY" "$API/api/v1/users" \
  -H "Content-Type: application/json" \
  -d '{
    "username": "jperez",
    "email": "juan.perez@example.com",
    "first_name": "Juan",
    "last_name": "Perez",
    "role": "admin"
  }'
```

```
HTTP/2 201
location: /api/v1/users/3f1c2a9e-8b4d-4f5e-9a7b-2c6d8e0f1a2b

{
  "id": "3f1c2a9e-8b4d-4f5e-9a7b-2c6d8e0f1a2b",
  "username": "jperez",
  "email": "juan.perez@example.com",
  "first_name": "Juan",
  "last_name": "Perez",
  "role": "admin",
  "active": true,
  "created_at": "2026-12-10T21:08:44.262656Z",
  "updated_at": "2026-12-10T21:08:44.262656Z"
}
```

List users. `limit` (1-100, default 20) and `offset` paginate; `role` and `active` filter:

```bash
curl -H "Authorization: Bearer $KEY" "$API/api/v1/users?limit=10&offset=0&role=admin&active=true"
```

```json
{
  "items": [{"id": "3f1c2a9e-...", "username": "jperez", "...": "..."}],
  "total": 1,
  "limit": 10,
  "offset": 0
}
```

Get a user:

```bash
curl -H "Authorization: Bearer $KEY" "$API/api/v1/users/3f1c2a9e-8b4d-4f5e-9a7b-2c6d8e0f1a2b"
```

Partial update. Only the fields sent are changed:

```bash
curl -X PATCH -H "Authorization: Bearer $KEY" "$API/api/v1/users/3f1c2a9e-8b4d-4f5e-9a7b-2c6d8e0f1a2b" \
  -H "Content-Type: application/json" \
  -d '{"active": false}'
```

Full replace. Omitted optional fields go back to their defaults:

```bash
curl -X PUT -H "Authorization: Bearer $KEY" "$API/api/v1/users/3f1c2a9e-8b4d-4f5e-9a7b-2c6d8e0f1a2b" \
  -H "Content-Type: application/json" \
  -d '{
    "username": "jperez",
    "email": "jperez@example.com",
    "first_name": "Juan Carlos",
    "last_name": "Perez"
  }'
```

Delete a user:

```bash
curl -i -X DELETE -H "Authorization: Bearer $KEY" "$API/api/v1/users/3f1c2a9e-8b4d-4f5e-9a7b-2c6d8e0f1a2b"
```

```
HTTP/2 204
```

Health checks (no key needed):

```bash
curl "$API/health"
# 200 {"status": "ok"}

curl "$API/health/ready"
# 200 {"status": "ok", "database": "up"}
# 503 {"status": "unavailable", "database": "down"} if the database can't be reached
```

Some error responses:

```bash
curl -X POST -H "Authorization: Bearer $KEY" "$API/api/v1/users" -H "Content-Type: application/json" \
  -d '{"username": "jperez", "email": "other@example.com", "first_name": "A", "last_name": "B"}'
# 409 {"detail": "A user with this username already exists"}

curl -H "Authorization: Bearer $KEY" "$API/api/v1/users/00000000-0000-0000-0000-000000000000"
# 404 {"detail": "User 00000000-0000-0000-0000-000000000000 not found"}

curl -X POST -H "Authorization: Bearer $KEY" "$API/api/v1/users" -H "Content-Type: application/json" \
  -d '{"username": "x", "email": "not-an-email", "first_name": "A", "last_name": "B"}'
# 422 with one entry per invalid field

curl "$API/api/v1/users"
# 401 {"detail": "Invalid or missing API key"}
```

## Tests

The suite runs against a real PostgreSQL database. The schema is created with the Alembic migrations, so they are tested too. Every test runs inside a transaction that is rolled back at the end, so tests don't depend on each other.

```bash
make test
# or, with your own database:
TEST_DATABASE_URL=postgresql+psycopg://user:pass@host:5432/db .venv/bin/pytest
```

Tests are split per endpoint (`test_create_user.py`, `test_list_users.py`, ...) plus authentication, rate limiting, request limits, security headers, HTTP semantics, the OpenAPI spec, health, error handling and logging. 162 tests, 98% branch coverage; the build fails under 90%.

## Deployment

### Architecture

```
GitHub
   ├── pull request ──> Cloud Build "users-api-pr" (cloudbuild-pr.yaml)
   │                      lint, types, audit, tests, image scan. No deploy.
   └── push to main ──> Cloud Build "users-api-deploy" (cloudbuild.yaml)
                          same checks ── push to Artifact Registry
                          migrations (Cloud Run job)
                          deploy candidate revision (no traffic) ── smoke test ── promote
                                 │
                                 v
Cloud Run service "users-api" ──(Cloud SQL connector, unix socket)──> Cloud SQL Postgres 16
        │
        ├── DATABASE_URL and API_KEY_HASHES from Secret Manager
        └── Cloud Monitoring: uptime check, alerts by email
```

- The service runs as its own service account with only `roles/cloudsql.client` and read access to its two secrets.
- The deploy pipeline runs as its own service account with `roles/run.admin` (needed to deploy and make the service public), `roles/logging.logWriter`, write access to the image repository and permission to act as the runtime service account. It can't read the secrets.
- Pull request checks run as a third service account that can only write logs, since a PR can change the pipeline itself. PRs from outside contributors need a `/gcbrun` comment from a collaborator before they build.
- Cloud SQL has a public IP but no authorized networks, so connections only go through the Cloud SQL connector, which checks IAM.
- Cloud Run lets any request reach the container (`--allow-unauthenticated`) and the API key is checked by the app. Google's IAM auth on Cloud Run expects Google identity tokens, which doesn't suit a single key handed to an external client.
- Migrations run as a Cloud Run job (`users-api-migrate`) with the same image before the new revision is deployed. If they fail, the deploy doesn't happen.
- The startup probe hits `/health/ready`, so a revision that can't reach the database never receives traffic and the previous one keeps serving.
- `max-instances=3` and a pool of 5+2 connections per instance keep the total under the 25 connections allowed on `db-f1-micro`.
- `min-instances` comes from Terraform (`min_instances`). It is set to 1 while the API is being reviewed, so nobody waits for a cold start; 0 lets it scale to zero.
- Logs are JSON lines on stdout with Cloud Logging field names (`severity`, `logging.googleapis.com/trace`), so they show up with the right level and are linked to the request trace.

### Pipeline (`cloudbuild.yaml`)

1. Start a Postgres container on the `cloudbuild` network.
2. Build the `test` image target.
3. Run ruff (lint, format check and the bandit-based security rules) and mypy in strict mode.
4. Run `pip-audit` on the runtime dependencies to catch packages with known vulnerabilities.
5. Run pytest against the Postgres container.
6. Build the `runtime` image, tagged with the short commit SHA and `latest`.
7. Scan that image with [Trivy](https://trivy.dev). Any HIGH or CRITICAL vulnerability with a fix available fails the build.
8. Push to Artifact Registry. Only happens if lint, audit, tests and the scan passed.
9. Update and run the migration job, waiting for it to finish.
10. Deploy the new revision with no traffic and the tag `candidate`.
11. Smoke test the candidate through its own URL (`https://candidate---<service-host>`): `/health/ready` and `/docs` must answer, `/api/v1/users` without a key must return 401 and the security headers must be there.
12. Move all traffic to the new revision and check the public URL.

If anything fails before step 12, users keep hitting the previous revision. Rolling back by hand is one command: `gcloud run services update-traffic users-api --to-revisions=<previous-revision>=100`.

The test database and the test image start at the same time, and the runtime image is built and scanned while lint, audit and tests run. Migrations run before the switch, so they have to stay compatible with the previous revision (add columns first, remove them in a later release).

`cloudbuild-pr.yaml` runs steps 1 to 7 on every pull request, without pushing or deploying.

Every image used by the pipeline is pinned to a version (`docker:29.10.1-cli`, `postgres:16.16-alpine`, same minor version as Cloud SQL, `aquasec/trivy:0.77.0`, `cloud-sdk:595.0.0-slim`), so builds don't change underneath.

### Monitoring

Defined in `terraform/monitoring.tf`, with alerts sent by email:

- Uptime check on `/health/ready` every 5 minutes from several regions. Alert when it fails from 2 or more.
- Alert on more than 5 responses with status 5xx in 5 minutes.
- A log-based metric counting wrong API keys, with an alert above 50 in 5 minutes (someone guessing keys).

### Setting it up from scratch

Terraform state goes in a private, versioned GCS bucket, because it holds the database password and the API key. Create the bucket once:

```bash
gcloud storage buckets create gs://PROJECT_ID-tfstate --location=us-central1 \
  --uniform-bucket-level-access --public-access-prevention
gcloud storage buckets update gs://PROJECT_ID-tfstate --versioning
```

Then:

```bash
gcloud auth application-default login
cd terraform
cp terraform.tfvars.example terraform.tfvars   # set project_id, leave github_owner and service_url empty for now
terraform init -backend-config="bucket=PROJECT_ID-tfstate"
terraform apply
```

Terraform creates the APIs, the Artifact Registry repository, the Cloud SQL instance, database and user, the `DATABASE_URL` secret, the API key, the service accounts with their roles, the build triggers and the monitoring. The Cloud Run service itself is created and updated by the pipeline, so its configuration lives in `cloudbuild.yaml`.

Then connect the GitHub repository to Cloud Build (Cloud Build > Repositories (1st gen) > Connect repository, using the GitHub app). This is a one-time OAuth step that can't be done from Terraform. After that, set `github_owner` and `github_repo` in `terraform.tfvars` and run `terraform apply` again to create the triggers. Once the first deploy is done, set `service_url` too so the uptime check is created.

The API key is generated by Terraform and only its SHA-256 goes to Secret Manager. To read the key and hand it to a client:

```bash
terraform output -raw api_key
```

To rotate it, replace the key and redeploy so new instances read the new hash:

```bash
terraform apply -replace=random_password.api_key
gcloud builds triggers run users-api-deploy --branch=main
```

`API_KEY_HASHES` accepts several hashes separated by commas, so a new key can be added next to the old one before the old one is removed.

Every push to `main` runs the deploy pipeline, except commits that only touch Markdown files, `terraform/` or `cloudbuild-pr.yaml`. To run it by hand:

```bash
gcloud builds triggers run users-api-deploy --branch=main
```

### Tearing it down

```bash
gcloud run services delete users-api --region us-central1
gcloud run jobs delete users-api-migrate --region us-central1
cd terraform
terraform apply -var deletion_protection=false
terraform destroy
gcloud storage rm -r gs://PROJECT_ID-tfstate
```

## Security

Measures taken against the [OWASP API Security Top 10 (2023)](https://owasp.org/API-Security/editions/2023/en/0x11-t10/) and the [OWASP REST Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html):

| Risk | What the API does |
|------|-------------------|
| API1 Broken Object Level Authorization | There is a single client role, so every valid key can access every user. With per-tenant keys, queries would be scoped by the key's owner. |
| API2 Broken Authentication | API key required on every `/api/` path, sent only in a header (`Authorization` or `X-API-Key`), never in the URL, stored as SHA-256 and compared in constant time. 20 wrong keys in 5 minutes lock the client IP out for the rest of the window. Keys never appear in logs. |
| API3 Broken Object Property Level Authorization | Request models reject unknown fields, so `id`, `created_at` and `updated_at` can't be set by clients (mass assignment). Responses go through an explicit response model. |
| API4 Unrestricted Resource Consumption | 600 requests per minute per client IP (with `RateLimit-*` headers), page size capped at 100, request bodies capped at 16 KB (chunked bodies too), 30 s request timeout and at most 3 Cloud Run instances. |
| API5 Broken Function Level Authorization | Protection is applied by path prefix, not per route, so nothing under `/api/` can be left open. |
| API8 Security Misconfiguration | HTTPS only (Cloud Run), HSTS, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, a strict `Content-Security-Policy`, `Cache-Control: no-store`, no `Server` header, no CORS, generic 500 errors, container runs as a non-root user. |
| API9 Improper Inventory Management | One versioned API (`/api/v1`), OpenAPI generated from the code, ReDoc disabled, Swagger can be turned off with `DOCS_ENABLED=false`. |
| API6, API7, API10 | Not applicable: no sensitive business flows, the API makes no outbound requests based on user input and it consumes no third-party APIs. |

Other measures:

- Strict input validation (types, lengths, formats, enums). Non-JSON bodies get `415`.
- Secrets live in Secret Manager and are only readable by the runtime service account.
- Least-privilege service accounts for runtime and CI, and Cloud SQL without authorized networks.
- `pip-audit` and ruff's bandit rules run on every build, and every image is scanned with Trivy before it can be pushed.
- The runtime image applies Debian security updates at build time and doesn't contain pip, which also removes the libraries pip bundles.
- Wrong API keys feed a log-based metric with an email alert, so a key-guessing attempt is noticed.
- Failed authentication and rate-limit hits are logged as warnings with the client IP, for alerting.

Known limits: rate-limit counters are kept in memory per instance, so the effective limit is up to 3x with 3 instances. A shared limit would need Redis (Memorystore) or Cloud Armor in front of a load balancer, which I left out to keep costs down.

## Notes

- `id` is a UUID so ids can't be guessed or enumerated.
- `DELETE` removes the row. To disable a user without losing it, set `active` to `false` with `PATCH`.
- Uniqueness is checked before writing to return a clear message, and the database unique constraints catch the race when two requests arrive at the same time. Both cases return 409.
- Every response has an `X-Request-ID` header (taken from the request if present), and the same id is in all log lines of that request.
- For several clients with different permissions, the next step would be per-client keys with scopes, or OAuth2 client credentials through an identity provider.
