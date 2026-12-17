# Security notes

What is checked, where, and what the results were. Evidence screenshots and
reports go in `docs/evidence/`.

## Checks in the pipeline

| Layer | Tool | Where it runs | Result so far |
| --- | --- | --- | --- |
| Static analysis (Python) | Bandit | `security` job on every PR | No findings at medium or high level |
| Static analysis (rules) | Semgrep, `p/python` | `security` job on every PR | 0 findings (151 rules, 3 files) |
| Secret detection | gitleaks | `security` job on every PR | See "gitleaks and the dev key" |
| Image vulnerabilities | Trivy | `publish` job, before the push | See "Trivy and the base image" |
| Running application (DAST) | OWASP ZAP `zap-api-scan` | Planned, issue #10 | Not done yet |

## Trivy and the base image
The first scan blocked publication with 9 HIGH findings. All were Debian
packages of the `python:3.12-slim` base image (glibc, openssl, libzstd), none
in the Python dependencies. A fix was available for each, so the final image
stage now runs `apt-get update && apt-get upgrade -y`. After that change the
`publish` job passed on `main`.

Trivy fails the job only for HIGH and CRITICAL findings that have a fix
(`--ignore-unfixed`): a team cannot act on a CVE that has no patch.

Limit: the scanner runs from `aquasec/trivy:latest`, which is not pinned, so
results can change between runs.

## gitleaks and the dev key
gitleaks flagged the README examples that wrote `-H "X-API-Key: dev-secret"`.
`dev-secret` is the documented local development key, not a real secret. The
examples now read `$API_KEY`, and `.gitleaks.toml` keeps every default rule
and allowlists only the value `dev-secret`. A real key would still be
detected.

## Application hardening
- Writes are refused when no API key is configured.
- Key comparison uses `secrets.compare_digest`.
- Only `http` and `https` URLs up to 2048 characters are accepted.
- The store is capped at 10,000 links.
- The container runs as uid 10001 and the pod sets `runAsNonRoot`.

## Secrets handling
- The Docker Hub token exists only in GitHub Secrets.
- The API key reaches Kubernetes through a Secret created from the command
  line; `k8s/secret.yaml` is git-ignored.
- Files are added to commits by name, never with `git add .`.

## Known weaknesses
- Grafana runs with anonymous admin access in Compose (local demo only).
- A Kubernetes Secret is only base64-encoded.
- One shared API key: no per-user identity or revocation.
- Trivy runs from an unpinned image.
- No dynamic scan yet (ZAP, issue #10).
