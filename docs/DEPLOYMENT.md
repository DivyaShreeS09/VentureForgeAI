# Deployment

The full application runs on one computer (see the README). The hosted version uses only free plans and has the limits listed below.

| Part | Service | Free plan limit |
|---|---|---|
| Website | Vercel Hobby | Non-commercial use |
| API | Render Free, 512 MB | Sleeps after 15 idle minutes; about a minute to wake |
| Database | Neon Free, PostgreSQL 18 | 1 GB of storage |
| Assistant | Cloudflare Workers AI, `@cf/google/gemma-4-26b-a4b-it` | 10,000 neurons a day; stops until 00:00 UTC, never bills |

```mermaid
flowchart LR
    B[Browser] --> V[Vercel: website and films]
    V -->|/api| R[Render: FastAPI]
    R --> N[(Neon PostgreSQL)]
    R --> C[Cloudflare Workers AI]
```

The browser only talks to the website's own address; Vercel passes `/api` on to Render, so the session cookie stays same-site.

## Setting it up

1. **Neon:** create a project and copy its direct (not pooled) connection string.
2. **Cloudflare:** create an API token that can only use Workers AI, and copy the account ID.
3. **Render:** create a Blueprint from `render.yaml` and enter `DATABASE_URL`, `HOSTED_AI_API_KEY` and `HOSTED_AI_BASE_URL` (`https://api.cloudflare.com/client/v4/accounts/<account id>/ai/v1`). Migrations run at each start.
4. **Vercel:** import the repository with `frontend` as the root directory. `frontend/vercel.json` holds the build settings, the `/api` rewrite and the security headers. If either address differs, change it there, in `frontend/index.html` and in `BACKEND_CORS_ORIGINS`.
5. **Place index:** import it locally, then copy the three tables. This only reads the local database.

```bash
pg_dump "$LOCAL_DATABASE_URL" --data-only --no-owner -t geo_datasets -t geo_places -t geo_names | psql "$DATABASE_URL"
```

`APP_ENV=production` refuses to start without secure cookies and a real database password, and hides the API documentation.

## Staying inside the free plans

- **Assistant, whole site:** the cost Cloudflare reports for each request is added up in the database. At 9,000 neurons in a UTC day (`HOSTED_AI_DAILY_NEURONS`) no more requests are sent, before the plan's own limit of 10,000. The assistant says the allowance is used up and when it returns; it never makes up an answer. A typical message costs about 100 neurons, so the site can answer roughly 90 a day.
- **Assistant, each account:** 40 AI requests in any 24 hours (`HOSTED_AI_DAILY_REQUESTS`).
- **Storage:** at `DATABASE_LIMIT_MB` (950) new accounts, ventures and files are refused, and downloaded map and research results are no longer kept. 50 MB later every other change is refused too. Reading, deleting, exporting and signing in keep working.
- **Visitor addresses:** Render's proxies add three entries to `X-Forwarded-For` (`AUTH_FORWARDED_HOPS=3`), and anything before them can be made up by the caller. Requests through the website carry one more, written by Vercel. Vercel marks them with a secret header, `X-Api-Proxy-Key`, taken from its production variable `API_PROXY_KEY`; Render holds only the SHA-256 of that key (`API_PROXY_KEY_SHA256`). To change the key, set both, then deploy both. If they do not match, website visitors share the limits of Vercel's address.

## Differences from the local version

- Outside southern India the search asks the public map service, which often does not answer a shared server. The stored business listings are then shown alone, and the page says that stops, schools and parks may be missing.

- Assistant messages go to Cloudflare instead of staying on the computer. The page says so.
- The hosted model is not the one the local results in the README were measured with.
- Voice typing uses the visitor's own browser where it offers speech recognition, on the device when the browser can. Otherwise the browser may send the audio to its provider, and the page says so. VentureForgeAI receives only the text. Browsers without it show a short notice. The local speech worker is not used online.
- Evidence files are limited to 2 MB each and 10 MB per venture.
- Analyses run inside the API process, so a restart ends one in progress.
