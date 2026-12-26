# Shortlink

![CI](https://github.com/rahma-kefi/shortlink/actions/workflows/ci.yml/badge.svg)

A small URL-shortener REST API (FastAPI, 149 lines of Python) used as the vehicle for a complete DevOps platform: automated tests, security scanning, container publishing, Kubernetes, and observability.

**The point of this repository is not the API. It is everything around it**: how a change travels from a pull request to a scanned, published, monitored container, with every step automated and every decision documented.

## At a glance

| Area | What is implemented |
| --- | --- |
| Workflow | One task = one issue = one PR, conventional commits, squash merges, `main` protected by a GitHub ruleset |
| CI | GitHub Actions: lint (ruff), 23 tests (pytest), on every push and PR |
| Security (SAST) | Bandit, Semgrep, gitleaks (secret scan) on every PR |
| Security (DAST) | OWASP ZAP API scan of the running container on every PR; two header rules fail the scan if they come back |
| Security (image) | Trivy scan that blocks publishing on fixable HIGH/CRITICAL findings |
| CD | Image built, scanned, then pushed to Docker Hub only from `main`; a `deploy` job also applies the manifests to a temporary kind cluster on every PR |
| Containers | Multi-stage Dockerfile, non-root user, healthcheck, Docker Compose |
| Kubernetes | kind cluster, Deployment with probes and resource limits, ConfigMap, Secret, Service |
| Observability | Prometheus metrics, structured JSON logs, Grafana dashboard, OpenTelemetry traces in Jaeger |

## Architecture

```mermaid
flowchart LR
    dev["Developer"] -->|"pull request"| gh["GitHub"]
    gh --> ci["CI: test, security, dast, deploy to kind"]
    ci -->|"merge to main"| pub["publish: build, Trivy scan, push"]
    pub --> hub[("Docker Hub")]
    hub --> k8s["Kubernetes (kind)"]
    hub --> compose["Docker Compose"]
    compose --> app["Shortlink API"]
    app -->|"/metrics"| prom["Prometheus"]
    prom --> graf["Grafana"]
    app -->|"OTLP traces"| jaeger["Jaeger"]
```

## Quick start

### With Docker Compose (API, Prometheus, Grafana and Jaeger)

```bash
git clone https://github.com/rahma-kefi/shortlink.git
cd shortlink
docker compose up --build -d
docker compose ps
```

| Service | URL |
| --- | --- |
| API and interactive docs | http://localhost:8000/docs |
| Metrics | http://localhost:8000/metrics |
| Prometheus | http://localhost:9090 |
| Grafana | http://localhost:3000 |
| Jaeger (traces) | http://localhost:16686 |

The default API key is `dev-secret` (development only). Override it with `API_KEY=... docker compose up`.

### From Docker Hub

```bash
docker run --rm -p 8000:8000 -e API_KEY=dev-secret rahmakefi/shortlink:latest
```

### Without Docker

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export API_KEY=dev-secret            # writes are refused while this is unset
uvicorn app.main:app --reload
```

### On Kubernetes (kind)

```bash
kind create cluster --name shortlink --config k8s/kind-config.yaml
docker build -t shortlink:dev .
kind load docker-image shortlink:dev --name shortlink
kubectl create secret generic shortlink-secret --from-literal=API_KEY=dev-secret
kubectl apply -f k8s/configmap.yaml -f k8s/deployment.yaml -f k8s/service.yaml
curl -s localhost:8085/healthz
```

The real Secret is created from the command line and never committed (`k8s/secret.yaml` is git-ignored; only `k8s/secret.example.yaml` is tracked).

## API

| Endpoint | Auth | Purpose |
| --- | --- | --- |
| `POST /links` | `X-API-Key` | Create a short code for an http(s) URL (max 2048 chars) |
| `GET /{code}` | none | 307 redirect to the stored URL, counts a hit |
| `GET /links/{code}` | none | Stats: `url`, `hits`, `created_at` |
| `DELETE /links/{code}` | `X-API-Key` | Delete a link (204) |
| `GET /healthz` | none | Liveness probe |
| `GET /readyz` | none | Readiness probe (503 until `API_KEY` is configured) |
| `GET /metrics` | none | Prometheus metrics |

```bash
export API_KEY=dev-secret   # local development value only

# create
curl -s -X POST localhost:8000/links \
  -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
  -d '{"url":"https://example.com/docs"}'
# {"code":"Ab3xQ_w","url":"https://example.com/docs"}

# follow (shows the 307 and the Location header)
curl -i localhost:8000/Ab3xQ_w

# stats
curl -s localhost:8000/links/Ab3xQ_w

# rejected inputs
curl -s -X POST localhost:8000/links -H "X-API-Key: $API_KEY" \
  -H "Content-Type: application/json" -d '{"url":"javascript:alert(1)"}'   # 422
curl -s -X POST localhost:8000/links -H "Content-Type: application/json" \
  -d '{"url":"https://example.com"}'                                       # 401
```

## CI/CD pipeline

Defined in [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

| Job | Runs on | What it does | Blocks the merge? |
| --- | --- | --- | --- |
| `test` | every push and PR | ruff check, ruff format check, pytest | Yes |
| `security` | every push and PR | Bandit, Semgrep, gitleaks; reports uploaded as artifacts | Yes |
| `dast` | every push and PR | Builds the image, starts it and runs the OWASP ZAP API scan from `/openapi.json`; reports uploaded as artifacts | No |
| `deploy` | every push and PR | Creates a temporary kind cluster, applies `k8s/`, waits for the rollout, then checks `/healthz`, `/readyz` and an authenticated `POST /links` through the Service | No |
| `publish` | push to `main` only | Build image, Trivy scan, push `latest` and `sha-<commit>` to Docker Hub | No (runs after the merge) |

`main` is protected by a ruleset: pull request required, `test` and `security` must pass, linear history, no force push, no bypass. A direct push to `main` is refused.

## Security

| Layer | Tool | Where |
| --- | --- | --- |
| Static analysis | Bandit, Semgrep | `security` job |
| Dynamic analysis | OWASP ZAP API scan, rule levels in `zap-rules.tsv` | `dast` job |
| Secret detection | gitleaks (commits of each PR) | `security` job |
| Image vulnerabilities | Trivy (fails on fixable HIGH/CRITICAL) | `publish` job, before pushing |
| Runtime hardening | Non-root user (uid 10001), `runAsNonRoot`, resource limits, `X-Content-Type-Options` and `Cross-Origin-Resource-Policy` headers | Dockerfile, Kubernetes |
| Secrets handling | Docker Hub token in GitHub Secrets, API key in a Kubernetes Secret | CI, cluster |

Application-level choices: the API refuses writes when no key is configured ("fail closed"), compares keys in constant time, accepts only `http`/`https` URLs, and caps the store at 10,000 links.

## Observability

- **Metrics** (`/metrics`): `http_requests_total{method,route,status}`, `http_request_duration_seconds{route}`, `links_created_total`. The `route` label holds the route template (`/{code}`), not the raw path, to keep Prometheus cardinality bounded.
- **Traces**: OpenTelemetry spans (one per request plus a `store.lookup` span) are sent to Jaeger when `OTEL_EXPORTER_OTLP_ENDPOINT` is set; without it tracing does nothing. Each log line carries the `trace_id`, so a log can be matched to its trace.
- **Logs**: one JSON line per request with `request_id`, `trace_id`, `method`, `route`, `status`, `duration_ms`; 5xx responses are logged at `ERROR`.
- **Dashboards**: Prometheus scrapes the API every 5 seconds; Grafana is provisioned with the Prometheus data source; the requests-per-second-by-route panel was built in the UI (see Known limitations).

```json
{"request_id": "a1b2c3d4e5f6", "method": "POST", "route": "/links", "status": 201, "duration_ms": 1.42}
```

## Design decisions

| Decision | Reason |
| --- | --- |
| In-memory store, single replica | Keeps the backend tiny; documented limit, see [ADR 0001](docs/adr/0001-in-memory-store.md) |
| API key from a Kubernetes Secret | No secret in Git or in the image; see [ADR 0002](docs/adr/0002-api-key-from-secret.md) |
| 307 redirect instead of 301 | Browsers cache 301s, which would stop hits from being counted |
| Multi-stage image, pinned tool versions | Smaller attack surface, reproducible demos |
| Trivy blocks only fixable findings | Teams cannot act on unfixed CVEs; blocking on them only adds noise |

## Project layout

```text
app/                 FastAPI application and observability module
tests/               pytest suite (23 tests)
k8s/                 Kubernetes manifests (kind config, ConfigMap, Deployment, Service)
observability/       Prometheus and Grafana configuration
.github/workflows/   CI/CD pipeline
docs/                Plan, architecture decision records, security notes, evidence
scripts/             Helper scripts (issue creation)
Dockerfile           Multi-stage, non-root image
compose.yaml         API + Prometheus + Grafana + Jaeger
zap-rules.tsv        OWASP ZAP rule levels (two header rules fail the scan)
Makefile             make test, make lint
```

## Development

```bash
make test    # pytest
make lint    # ruff check + format check
```

Workflow: one task = one issue = one PR, with conventional commit titles (`feat:`, `fix:`, `ci:`, `docs:`...). The plan and roadmap are in [docs/plan.md](docs/plan.md), the 10-minute demo script with its fallback plan in [docs/demo.md](docs/demo.md); screenshots and logs proving each stage are in [docs/evidence/](docs/evidence/).

## Status and roadmap

| Item | Status |
| --- | --- |
| API, tests, lint | Done |
| Docker and Compose | Done |
| CI, protected `main` | Done |
| SAST, secret and image scanning | Done |
| Kubernetes on kind | Done |
| Metrics and JSON logs | Done |
| Image published on Docker Hub | Done |
| Prometheus and Grafana in Compose | Done |
| Distributed tracing (OpenTelemetry, Jaeger) | Done |
| DAST (OWASP ZAP) | Done |
| CI deploys to a temporary kind cluster | Done |

## Known limitations

- Data lives in memory and is lost on restart, so the service runs with one replica.
- Grafana runs with anonymous admin access: acceptable for a local demo, not for production.
- Kubernetes exposure uses a NodePort, which suits a local cluster; production would use an Ingress or a load balancer.
- Trivy runs from the `latest` scanner image, so results can change over time.
- The Grafana panel was built in the UI and is not stored in the repository; only the data source is provisioned as code.
- Tracing covers this single service. Propagating a trace across several services was not exercised.
- The `deploy` job proves the manifests work on a throwaway cluster. The demo cluster runs an image built locally (`shortlink:dev`), not the one published on Docker Hub.

## Author

Rahma Kefi, built as an individual DevOps course project.
