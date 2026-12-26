---
name: external-services
description: >-
  Resolve Jira, Confluence, GitHub, AWS, Fastmail, DeepL, and SaaS APIs via MCP first, then env vars.
---
# External services

Before any interaction with a third-party service or API, resolve in this order.

1. Use the service's MCP server when one is available (check via `ToolSearch`), except for two cases that require direct API calls: reading Jira custom field values (which `Atlassian-MCP-Server` strips from `getJiraIssue` and `searchJiraIssuesUsingJql` responses) and reading or sending Fastmail mail or contacts (use `FASTMAIL_API_TOKEN` against JMAP; use the Fastmail MCP server only for calendars). For all other Jira and Confluence work, use `Atlassian-MCP-Server`.
2. Otherwise inject credentials per command with `with-secret` (when on `PATH`) and call the API directly:
   - Never attempt unauthenticated requests, browser-based login, public URLs, OAuth flows, or prompt the user for credentials that `with-secret` or the environment already provides. If `with-secret` fails because a required variable is missing, say so and stop.
   - Wrap only the single command that needs credentials, using `--service <service>` (run `with-secret --list-services` for presets) or `--var VAR_NAME`, so secrets are never exported into the long-lived shell:
     - Shell command example: `with-secret --service tfe -- sh -c 'curl -sS -H "Authorization: Bearer $TFE_TOKEN" ...'` (keep outer single quotes so `$VAR` expands only inside the wrapped child shell).
     - Script example: `with-secret --service confluence -- python3 script.py` (where the script reads `os.environ["VAR"]`).
   - Never print raw credential values or assign them to persistent variables in the parent shell. If `with-secret` is unavailable on `PATH`, check whether the required variables are already set in the child process environment via `os.environ` or `env | grep VAR_NAME | cut -d= -f2-`.

## Environment variables

Use these for their respective services:

| Service | Variables |
|---|---|
| Jira Cloud | `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` |
| Confluence Cloud | `CONFLUENCE_BASE_URL`, `CONFLUENCE_EMAIL`, `CONFLUENCE_API_TOKEN` |
| GitHub | `GITHUB_PAT` |
| SonarQube | `SONAR_ADMIN_TOKEN` |
| DeepL | `DEEPL_AUTH_KEY` |
| PyPI / Twine | `TWINE_USERNAME`, `TWINE_PASSWORD`, `TWINE_TEST_USERNAME`, `TWINE_TEST_PASSWORD` |
| Lucidchart | `LUCID_API_KEY` |
| Context7 | `CONTEXT7_KEY` |
| Anthropic | `ANTHROPIC_API_KEY` |
| Terraform Enterprise | `TFE_TOKEN` |
| Resend | `RESEND_API_KEY` |
| SendGrid | `SENDGRID_ADMIN_API_KEY`, `SENDGRID_RESTRICTED_API_KEY` |
| Auth0 (sandbox) | `AUTH0_SB_CLIENT_ID`, `AUTH0_SB_CLIENT_SECRET`, `AUTH0_SB_DOMAIN` |
| Auth0 (dev) | `AUTH0_DEV_CLIENT_ID`, `AUTH0_DEV_CLIENT_SECRET`, `AUTH0_DEV_DOMAIN` |
| Auth0 (prod) | `AUTH0_PROD_CLIENT_ID`, `AUTH0_PROD_CLIENT_SECRET`, `AUTH0_PROD_DOMAIN` |
| AWS | `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`, `AWS_REGION` |
| TestRail | `TESTRAIL_URL`, `TESTRAIL_USERNAME`, `TESTRAIL_API_KEY` |
| Delinea Secret Server | `SECRETSERVER_BASE_URL`, `SECRETSERVER_API_KEY` |
| Fastmail | `FASTMAIL_API_TOKEN` |
| Dynatrace | `DYNATRACE_BASE_URL` (production), `DYNATRACE_QA_BASE_URL` (QA), `DYNATRACE_TOKEN` |

- Assume Cloud-hosted services unless told otherwise. Use the latest stable API version (confirm with Context7 via `CONTEXT7_KEY`). Always handle pagination; never assume one response contains all results.
- If a service is not listed, check for an MCP server first (`ToolSearch`), run `with-secret --list-services`, or pass explicit `--var <NAME>` flags to `with-secret`.

## Authentication (when not using MCP)

- Jira / Confluence: HTTP Basic Auth, `*_EMAIL` as username and `*_API_TOKEN` as password; use `*_BASE_URL` as the host, never a hand-built URL.
- Confluence content reads: never run naive regex tag stripping on `storage` format XML, because it silently erases self-closing `@mention` elements (`<ac:link><ri:user ri:account-id="..." /></ac:link>`) and attribute-only tags (`<time datetime="..."/>`, `<ac:task-status>`, `<ri:page>`). Prefer `body-format=markdown` or `atlas_doc_format` on v2 endpoints (v2 rejects `view`), or `expand=body.view` / `body.export_view` on v1 endpoints; when reading `storage` XML directly, parse it and resolve every `<ri:user ri:account-id="...">` to `@DisplayName` via `GET /wiki/rest/api/user?accountId=...` (or keep `@accountId` on lookup failure) while preserving attribute-only tags.
- GitHub: prefer the `gh` CLI; fall back to the raw API with `GITHUB_PAT` as Bearer token only when `gh` cannot do it.
- GitHub: when a `gh` command fails with a permission, not-found, or SSO error, run `gh auth status`. If another signed-in account belongs to the repository's organization, run `gh auth switch` to that account and retry. Never override the account with `GH_TOKEN`.
- SonarQube: `SONAR_ADMIN_TOKEN` as Bearer token.
- DeepL: load the `translate` skill first. Use the `translate` command line tool when it is on `PATH`, or call the DeepL API with `DEEPL_AUTH_KEY` or `DEEPL_API_KEY` when no file is involved. When neither is available, state that DeepL is unavailable before answering, and label the result as an agent translation rather than DeepL output.
- TestRail: HTTP Basic Auth against `TESTRAIL_URL` as the host, `TESTRAIL_USERNAME` (account email) as username and `TESTRAIL_API_KEY` as password; API v2 base path `/index.php?/api/v2/`.
- Auth0: client ID, secret, and domain for the target environment (sb/dev/prod).
- SendGrid: Bearer token against `https://api.sendgrid.com/v3` (prefer `SENDGRID_RESTRICTED_API_KEY`; use `SENDGRID_ADMIN_API_KEY` only when broader scope is required). Email Activity feed: `GET /v3/messages?query=...` (query language, e.g. `last_event_time BETWEEN TIMESTAMP "..." AND TIMESTAMP "..."`).
- AWS: use the AWS CLI with the named profiles in `~/.aws/config` (`sb`, `dev`, `prod`) and always pass `--profile <name>`. Use env credentials only when a profile is unavailable or the user directs it.
- Delinea Secret Server: `SECRETSERVER_API_KEY` as Bearer token against `SECRETSERVER_BASE_URL` with the base path `/api/v1` (not `/SecretServer/api/v1`, which redirects to the login page). Never guess or probe the tenant host; if `SECRETSERVER_BASE_URL` is not set, say so and stop. The key is a short-lived token from the user's Secret Server preferences (**API Token** > **Generate API Token and Copy to Clipboard**), and it expires after the tenant's "Session Timeout for Webservices" (Delinea default: 20 minutes). Call `GET /api/v1/users/current` first; on `401 "Authentication failed or expired token."`, stop, ask the user to generate a new token, and offer the manual web-interface steps when the task is only a few clicks.
- Fastmail: use `FASTMAIL_API_TOKEN` for mail and contacts, even when the Fastmail MCP server is available. Send it as a Bearer token, call `https://api.fastmail.com/jmap/session` first, then use the returned `apiUrl` and mail `accountId`. Use the Fastmail MCP server only for calendars, because the token's JMAP session has no calendars capability.
- Dynatrace: `DYNATRACE_TOKEN` is a platform token (prefix `dt0s16.`). Send it as `Authorization: Bearer <token>` against `DYNATRACE_BASE_URL` as the host for production, or `DYNATRACE_QA_BASE_URL` for the QA tenant (sandbox and development). The same token works on both hosts. Reach Classic Environment API v2 endpoints through `/platform/classic/environment-api/v2/`. If the base URL for the target tenant is not set, say so and stop. Never guess or probe the tenant host.
