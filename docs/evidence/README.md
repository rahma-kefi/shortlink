# Evidence

Screenshots, logs and scan reports for the final report. Each file is named `NN-short-description` and is added in the PR that produces it.

| File | What it shows |
| --- | --- |
| `01-direct-push-rejected.png` | A direct `git push` to `main` is refused by the `protect-main` ruleset |
| `02-board-10-issues.png` | The project board with the first ten issues |
| `03-api-docs.png` | The interactive API documentation served at `/docs` |
| `04-pr-blocked.png` | PR #21, deliberately red: the required `test` check fails and `publish` is skipped, so the PR cannot be merged |
| `05-grafana.png` | Grafana panel of requests per second by route (to be recaptured with a clean panel title) |
| `05-prometheus-up.png` | Prometheus target for the API in state UP |
| `05-metrics.txt` | Output of `/metrics` with the counters and the duration histogram |
| `05-log-json.txt` | JSON log lines with `request_id` and `trace_id` |
| `06-jaeger-trace.png` | A request in Jaeger, with the manual `store.lookup` span |
| `08-publish-green.png` | The `publish` job green on `main` |
| `08-dockerhub.png` | The image `rahmakefi/shortlink` on Docker Hub |
| `08-pull.txt` | `docker pull rahmakefi/shortlink:latest` from Docker Hub |
| `08-trivy-blocked.png` | An early failed `publish` run (PR #17): the pinned `trivy-action@0.28.0` could not be resolved, so the scan step was replaced by `docker run aquasec/trivy` (PR #18). It does not show vulnerability findings; those are summarised in `docs/security.md` |
| `09-pods-before-after.png` | The pod deleted by hand and recreated by Kubernetes |
| `10-pr26-merged.png` | PR #26 merged: PR template with "What and why", "How I verified" and evidence sections |
| `10-zap-before.txt`, `.html` | First OWASP ZAP scan: 34 URLs, 118 pass, 2 warnings (rules 10021 and 90004) |
| `10-zap-after.txt`, `.html` | After the two security headers were added: 141 URLs, 120 pass, 0 warnings |

There is no `07-*` file: the Bandit, Semgrep, gitleaks and Trivy results are written up in [`docs/security.md`](../security.md). The Bandit, Semgrep, gitleaks and ZAP reports are also uploaded as artifacts by each CI run.
