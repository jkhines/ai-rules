---
name: external-services
description: >-
  Resolve Jira, Confluence, GitHub, AWS, Fastmail, DeepL, and SaaS APIs via MCP first, then the local credential proxy, then env vars.
---
# External services

Before any interaction with a third-party service or API, resolve in this order.

1. Use the service's MCP server when one is available (check via `ToolSearch`), except for two cases that require direct API calls: reading Jira custom field values (which `Atlassian-MCP-Server` strips from `getJiraIssue` and `searchJiraIssuesUsingJql` responses) and reading or sending Fastmail mail or contacts (use JMAP; use the Fastmail MCP server only for calendars). For all other Jira and Confluence work, use `Atlassian-MCP-Server`.
2. Otherwise send the request through the credential proxy when it serves the service. `curl -s http://127.0.0.1:9443/` prints the route names this machine serves. Replace the service's scheme and host with `http://127.0.0.1:9443/<route>`, keep the path and query, and send no credential, because the proxy adds it:
   - Example: `curl -sS "http://127.0.0.1:9443/atlassian/rest/api/3/issue/PROJ-1"` returns what `https://<site>.atlassian.net/rest/api/3/issue/PROJ-1` returns.
   - This order also governs the calls another skill describes. Where a skill shows `with-secret`, an `Authorization` header, or a `*_BASE_URL` variable for a service the proxy lists, send the same request through the proxy.
   - A response names the service's real host in its links, such as a Jira `self` link, a Confluence `_links.next`, or a JMAP `apiUrl`. Send each follow-up request to the same path on the proxy, and give the user the real link.
   - A response whose body starts with `secret-proxy:` is the proxy refusing the request by design, such as a write on a read-only route, a `DELETE`, or a browser header like `Origin`. Report the refusal and stop, because that action belongs to the user.
3. For a service the proxy does not list, or on a machine where the proxy does not answer, inject credentials per command with `with-secret` (when on `PATH`) and call the API directly:
   - Never attempt unauthenticated requests, browser-based login, public URLs, OAuth flows, or prompt the user for credentials that `with-secret` or the environment already provides. If `with-secret` fails because a required variable is missing, say so and stop.
   - Wrap only the single command that needs credentials, using `--service <service>` (run `with-secret --list-services` for presets) or `--var VAR_NAME`, so secrets are never exported into the long-lived shell:
     - Shell command example: `with-secret --service sendgrid -- sh -c 'curl -sS -H "Authorization: Bearer $SENDGRID_RESTRICTED_API_KEY" ...'` (keep outer single quotes so `$VAR` expands only inside the wrapped child shell).
     - Script example: `with-secret --service sendgrid -- python3 script.py` (where the script reads `os.environ["VAR"]`).
   - Never print raw credential values or assign them to persistent variables in the parent shell. If `with-secret` is unavailable on `PATH`, check whether the required variables are already set in the child process environment via `os.environ` or `env | grep VAR_NAME | cut -d= -f2-`.

## Credential proxy routes

| Service | Route | Host the route replaces |
|---|---|---|
| Jira Cloud and Confluence Cloud | `atlassian` | The Atlassian site host |
| Atlassian gateway | `atlassian-api` | `https://api.atlassian.com` |
| Fastmail | `fastmail` | `https://api.fastmail.com` |
| Resend | `resend` | `https://api.resend.com` |
| DeepL | `deepl` | `https://api.deepl.com` |
| OpenRouter | `openrouter` | `https://openrouter.ai` |
| Gemini | `gemini` | `https://generativelanguage.googleapis.com` |
| TypeSafe | `typesafe` | `https://api.typesafe.ai` |
| Context7 | `context7` | `https://context7.com` |
| Lucidchart | `lucid` | `https://api.lucid.co` |
| SonarQube Cloud | `sonarcloud`, `sonarcloud-api` | `https://sonarcloud.io`, `https://api.sonarcloud.io` |
| Dynatrace | `dynatrace` (production), `dynatrace-qa` (QA) | The tenant host |
| TestRail | `testrail` | The TestRail host |
| GitHub | `github-work`, `github-personal` | `https://api.github.com` |

## Environment variables

Use these with `with-secret` for their respective services:

| Service | Variables |
|---|---|
| Jira Cloud | `JIRA_BASE_URL`, `JIRA_EMAIL`, `JIRA_API_TOKEN` |
| Confluence Cloud | `CONFLUENCE_BASE_URL`, `CONFLUENCE_EMAIL`, `CONFLUENCE_API_TOKEN` |
| GitHub | `GITHUB_WORK_TOKEN`, `GITHUB_PERSONAL_TOKEN`, `GITHUB_PAT` |
| SonarQube | `SONAR_TOKEN` |
| DeepL | `DEEPL_AUTH_KEY` |
| Lucidchart | `LUCID_API_KEY` |
| Context7 | `CONTEXT7_KEY` |
| Anthropic | `ANTHROPIC_API_KEY` |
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

- Assume Cloud-hosted services unless told otherwise. Use the latest stable API version (confirm with Context7). Always handle pagination; never assume one response contains all results.
- If a service is not listed, check for an MCP server first (`ToolSearch`), run `with-secret --list-services`, or pass explicit `--var <NAME>` flags to `with-secret`.

## Authentication (when not using MCP)

- Jira / Confluence: the `atlassian` route serves both, Jira under `/rest/...` and Confluence under `/wiki/...`. With `with-secret`: HTTP Basic Auth, `*_EMAIL` as username and `*_API_TOKEN` as password; use `*_BASE_URL` as the host, never a hand-built URL.
- Confluence content reads: never run naive regex tag stripping on `storage` format XML, because it silently erases self-closing `@mention` elements (`<ac:link><ri:user ri:account-id="..." /></ac:link>`) and attribute-only tags (`<time datetime="..."/>`, `<ac:task-status>`, `<ri:page>`). Prefer `body-format=markdown` or `atlas_doc_format` on v2 endpoints (v2 rejects `view`), or `expand=body.view` / `body.export_view` on v1 endpoints; when reading `storage` XML directly, parse it and resolve every `<ri:user ri:account-id="...">` to `@DisplayName` via `GET /wiki/rest/api/user?accountId=...` (or keep `@accountId` on lookup failure) while preserving attribute-only tags.
- GitHub: read through the `github-work` route (work organization and public repositories) or the `github-personal` route (when enabled for private personal repositories) on the credential proxy (`GET` and `HEAD` only, sending `Accept: application/vnd.github+json` and routing `Link` pagination URLs back through the same proxy route). Do not default to the `gh` CLI, which has no standing keyring login. Because the GitHub proxy routes are read-only, GitHub API writes belong to the user unless `with-secret` injects an explicit `GITHUB_PAT` for that command.
- SonarQube: read through the `sonarcloud` and `sonarcloud-api` routes. With `with-secret`: `SONAR_TOKEN` as Bearer token.
- DeepL: load the `translate` skill first. Use the `translate` command line tool when it is on `PATH`, or call the DeepL API through the `deepl` route when no file is involved. When neither is available, state that DeepL is unavailable before answering, and label the result as an agent translation rather than DeepL output.
- TestRail: API v2 base path `/index.php?/api/v2/` on the `testrail` route. With `with-secret`: HTTP Basic Auth against `TESTRAIL_URL` as the host, `TESTRAIL_USERNAME` (account email) as username and `TESTRAIL_API_KEY` as password.
- Auth0: client ID, secret, and domain for the target environment (sb/dev/prod).
- SendGrid: Bearer token against `https://api.sendgrid.com/v3` (prefer `SENDGRID_RESTRICTED_API_KEY`; use `SENDGRID_ADMIN_API_KEY` only when broader scope is required). Email Activity feed: `GET /v3/messages?query=...` (query language, e.g. `last_event_time BETWEEN TIMESTAMP "..." AND TIMESTAMP "..."`).
- AWS: use the AWS CLI with the named profiles in `~/.aws/config` (`sb`, `dev`, `prod`) and always pass `--profile <name>`. Use env credentials only when a profile is unavailable or the user directs it.
- Delinea Secret Server: `SECRETSERVER_API_KEY` as Bearer token against `SECRETSERVER_BASE_URL` with the base path `/api/v1` (not `/SecretServer/api/v1`, which redirects to the login page). Never guess or probe the tenant host; if `SECRETSERVER_BASE_URL` is not set, say so and stop. The key is a short-lived token from the user's Secret Server preferences (**API Token** > **Generate API Token and Copy to Clipboard**), and it expires after the tenant's "Session Timeout for Webservices" (Delinea default: 20 minutes). Call `GET /api/v1/users/current` first; on `401 "Authentication failed or expired token."`, stop, ask the user to generate a new token, and offer the manual web-interface steps when the task is only a few clicks.
- Fastmail: use JMAP for mail and contacts, even when the Fastmail MCP server is available. Call `/jmap/session` on the `fastmail` route first, then send method calls to the path of the returned `apiUrl` on the same route, with the mail `accountId`. With `with-secret`: send `FASTMAIL_API_TOKEN` as a Bearer token to `https://api.fastmail.com`. Use the Fastmail MCP server only for calendars, because the token's JMAP session has no calendars capability.
- Dynatrace: the `dynatrace` route reaches the production tenant and `dynatrace-qa` reaches the QA tenant (sandbox and development). Reach Classic Environment API v2 endpoints through `/platform/classic/environment-api/v2/`. With `with-secret`: `DYNATRACE_TOKEN` is a platform token (prefix `dt0s16.`), sent as `Authorization: Bearer <token>` against `DYNATRACE_BASE_URL` for production or `DYNATRACE_QA_BASE_URL` for QA, and the same token works on both hosts. If neither the route nor the base URL for the target tenant is available, say so and stop. Never guess or probe the tenant host.
