# ALEX CORE deployment runbook

## Source of truth

- Repository: `simithalex10-png/Alex-core`
- Production branch: `main`
- Render service: `alex-core-ve51`
- Health endpoint: `/health`

## Automatic deployment policy

The Render Blueprint sets `autoDeployTrigger: checksPass`. It also declares a separately generated ALEX_SESSION_SIGNING_KEY and an optional ALEX_ACCESS_PASSWORD_HASH (sync: false), while retaining ALEX_ACCESS_PASSWORD only as a migration fallback. Set the Argon2id hash in the Render Dashboard before removing the legacy password variable. Render should wait for the configured GitHub checks on the exact commit before starting a production deploy from `main`. Keep the pull-request checks and the post-merge push workflow enabled; verify the checks required by the Render integration before relying on this gate.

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

## Worker and database limitations

The agent worker currently runs inside the web service process. On a free web instance, sleep/restarts can interrupt polling; this is not a 24/7 worker guarantee. The free service plan also rejects a custom `maxShutdownDelaySeconds`, so the platform default shutdown grace period applies.

The PostgreSQL instance is on a time-limited free plan. Export or migrate the data before the provider's expiration date. Do not assume the database will remain available indefinitely.
