# Phase 8 Security Checklist

**Reviewed:** 2026-12-05  
**Reference:** [Project spec §26](../socratic-agent-docs/14-security-and-errors.md#26-security).  
**Legend:** Verified = code/test evidence found; Partial = implementation exists but part remains unverified; Open = a known finding or missing control remains.

| §26 area | Status | Evidence and remaining work |
|---|---|---|
| Password hashing | Verified | `backend/app/auth/passwords.py` uses the Argon2 password hasher; backend authentication tests pass. Passwords are not returned by the API. |
| JWT authentication | Verified | `backend/app/auth/jwt.py` signs HS256 tokens, validates token type and required claims; configuration rejects JWT secrets shorter than 32 bytes. Access and refresh lifetimes are configured as 30 minutes and 7 days. There is no refresh-token revocation store, noted as future work in the spec. |
| Token storage | Partial | Frontend BFF cookies are `httpOnly` and `SameSite=Lax`; `Secure` is enabled in production. Browser cookie flags were not manually inspected in this review. |
| Authorization | Verified | `backend/tests/api/test_authorization.py` parametrizes anonymous, student, and admin requests across the documented endpoints. It passed in the 338-test backend suite. A student-created private-subject extension is explicitly documented in the test. |
| Input validation and uploads | Partial | Pydantic schemas, message constraints, upload type/signature/size checks and related tests are present. A global request-body limit and control-character stripping across every input were not verified. |
| SQL injection | Verified by code review | API and service data access uses SQLAlchemy ORM/bound values; no user-controlled string-built SQL was found in the reviewed API/service paths. Migration tests include generated database identifiers only. |
| Prompt injection | Verified | Student and retrieved-document content is escaped into delimited data blocks; system/evaluator/summary prompts identify it as untrusted. Fake regression tests pass, and the two live student/document injection tests previously passed. |
| API security | Partial | CORS uses configured origins; slowapi limits login to 5/minute, message/hint actions to 20/minute per authenticated user, and applies a 200/minute default. `/docs` is disabled in production and request IDs are attached. HTTPS, production CORS values, a global body-size cap, and CSP/`X-Content-Type-Options`/`Referrer-Policy` headers were not verified; frontend response-header configuration was not found. |
| Environment variables and secrets | Partial | `.env` is ignored and is not tracked by Git; Pydantic secret fields use `SecretStr`. A redacted pattern scan of 11 commits found 0 matches. The scan is not equivalent to gitleaks and does not prove production secret-store configuration or rotation. `.env` contents were not printed or changed. |
| LLM key protection | Partial | Provider keys are backend settings and are passed by backend gateway code; the frontend does not call the LLM provider directly. Provider-console spend limits and per-environment key separation were not reviewed. |
| Data privacy | Partial | The tutoring prompt uses learning context and does not need learner name/email/ID; account-deletion/cascade tests passed. Production encryption at rest/in transit, retention policy, children’s-data legal review, and provider data terms were not verified. |
| Dependencies and audits | Partial | A completed npm audit on 2026-12-03 reported **0 vulnerabilities** on the then-current lockfile. A fresh 2026-12-05 `npm audit --audit-level=high` could not reach the npm registry, so the current result is unverified. A fresh `pip-audit --local` scan could not reach PyPI, and a requirements scan could not bootstrap its temporary pip environment. An earlier Python scan reported no known vulnerabilities, but the current dependency set remains unverified. `requirements.txt` uses version ranges and no Python lockfile or Dependabot configuration was found. CI runs npm audit but not pip-audit. |
| Logging and audit | Partial | Request-ID middleware and structured exception logging are present; retrieval/document failures are logged. Successful login failures, role changes, document lifecycle actions, and account deletions were not all verified as audit events. No full-message logging review was completed. |
| Admin bootstrap | Verified | `backend/scripts/create_admin.py` is the bootstrap path; registration assigns the student role, and the authorization matrix covers admin-only endpoints. |
| Manual accessibility review | Open | No keyboard-only, visible-focus, screen-reader announcement, or contrast review was completed. The CUA inventory reported that the browser access host was unavailable; Chrome was minimized and the UI surface did not expose its activation call. Four automated `jest-axe` checks passed, but they do not verify these manual criteria. |

## Git secret-history scan

A redacted regex scan of `git log --all --full-history -p` across 11 commits found **0 potential matches** for common provider-token/private-key patterns and credential assignments. Lock files were excluded from that custom scan. `gitleaks` was not available, so treat this as a limited pattern scan rather than a complete secret-history guarantee.

## Dependency audit result

The completed Dec 3 frontend audit reported zero findings. The Dec 5 rerun failed at the registry request and did not produce a result. The earlier findings against Next 14, Vitest 1, and Zod 3 were addressed by the Phase 8 dependency upgrades and compatibility checks, but the updated lockfile still needs a fresh registry scan. Audit JSON is generated data and is not retained in the source tree.

## Open security findings

- No high or critical npm finding was reported by the last completed scan. The latest npm and Python dependency scans are blocked by this environment's denied registry network access; rerun `npm audit --audit-level=high` and `pip-audit -r requirements.txt` in a network-enabled environment.
- CI configuration was reviewed: `.github/workflows/ci.yml` gates backend coverage at 80%, excludes tests marked `live`, runs Ruff and Alembic checks, runs frontend lint/typecheck/tests/build, and runs `npm audit --audit-level=high`. Playwright E2E and `pip-audit` are not configured in CI. The workflow configuration was inspected locally; no GitHub Actions run was triggered or verified.
- Decide whether to add `pip-audit` and the Playwright suite to CI; neither runs in the current workflow.
- Verify production HTTPS, security headers, request-body size enforcement, provider spending limits, database encryption, retention, and the required privacy/legal reviews before deployment.
- Complete a browser-based keyboard-only accessibility/security pass and inspect cookie flags in the browser. Blocker: browser access host unavailable; only Chrome window minimized; no UI activation API exposed.
- Rerun `pip-audit -r requirements.txt` in a network-enabled environment and record its result in this checklist; no generated audit JSON is needed in Git.
- Rerun the full post-edit live AI evaluation and 20-query RAG hallucination evaluation after the Groq 8,000-token-per-minute limit allows them; the fresh 40-answer result completed, while the full live AI/RAG runs remain partial.
