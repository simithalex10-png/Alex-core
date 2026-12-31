# ALEX CORE deployment runbook

## Source of truth

- Repository: `simithalex10-png/Alex-core`
- Production branch: `main`
- Render service: `alex-core-ve51`
- Health endpoint: `/health`

## Automatic deployment policy

The Render service currently reports `autoDeploy=yes`, `autoDeployTrigger=commit`, branch `main`. Render should start a production deploy for each commit to `main`. Pull requests must still pass GitHub Actions before they are merged. However, as of 23/12/2026, pushes are not producing deploy records; see issue #113. Do not assume the webhook is healthy until a deploy for the exact main SHA reaches `live`.

The validation workflow runs Python syntax checks, the backend test suite, and JavaScript syntax checks. A successful pull-request run alone is not proof that the merged `main` commit has passed; verify the push workflow for the exact merge commit.

## Release verification

After merging to `main`:

1. Confirm the GitHub Actions push workflow for the exact main commit is successful.
2. Confirm Render has started a deploy for that same commit.
3. Confirm the deploy reaches `live`.
4. Check `/health` returns HTTP 200.
5. Review application logs for startup errors, worker initialization, and PostgreSQL connectivity.
6. Compare the live site version with the main branch before declaring the release complete.

## Troubleshooting

If GitHub checks pass but no Render deploy appears:

- Verify the service is linked to this repository and the `main` branch.
- Verify the Render Git provider connection is active and has access to this repository.
- Verify the Blueprint is synced and `autoDeployTrigger` remains `commit`.
- Inspect Render Events for ignored commits, missing checks, or integration errors.
- Do not trigger a manual deploy while automatic deployment is enabled; resolve the integration problem first.

## Administrator authentication

The backend requires `ALEX_ACCESS_PASSWORD_HASH` (Argon2id) and a separate `ALEX_SESSION_SIGNING_KEY` of at least 32 characters. The legacy `ALEX_ACCESS_PASSWORD` value is ignored. Keep both required values in Render's private environment only. The Blueprint uses `sync: false` so a Blueprint sync does not rotate or overwrite these secrets. `ALEX_AUTOPILOT_GITHUB_TOKEN`, `GOOGLE_CLOUD_PROJECT` and `GOOGLE_SERVICE_ACCOUNT_JSON` are also declared as optional `sync: false` values; they must be configured manually to enable GitHub write operations and neural TTS.

## Last observed production version

At the 23/12/2026 audit, the main branch was `d01c09ff9cc3ab1fa451478b6f0a75600d0531bb`, while Render's latest `live` deployment remained `531e7b8a5f9a996bb2fffce6aaa50803ea8b86d1`. The application is not considered updated until Render confirms the new SHA.

## Worker and database limitations

The agent worker currently runs inside the web service process. On a free web instance, sleep/restarts can interrupt polling; this is not a 24/7 worker guarantee. The free service plan also rejects a custom `maxShutdownDelaySeconds`, so the platform default shutdown grace period applies.

The PostgreSQL instance is on a time-limited free plan. Export or migrate the data before the provider's expiration date. Do not assume the database will remain available indefinitely.
