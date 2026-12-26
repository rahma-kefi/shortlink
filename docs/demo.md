# Live demo script (10 minutes)

One flow, seven parts, one fallback for each. The commands come from the README and the manifests in this repository; run the pre-flight checklist before the audience arrives.

## Pre-flight checklist (5 minutes before)

- [ ] Docker is running.
- [ ] Ports 8000, 9090, 3000 and 16686 are free (`docker ps`; stop any other project that uses them).
- [ ] The compose stack is up: `docker compose up --build -d`, then `docker compose ps` shows the four services running.
- [ ] The kind cluster is up: `docker ps` lists `shortlink-control-plane`. If not, `docker start shortlink-control-plane` and wait about 30 seconds.
- [ ] The image is in the cluster: `kind load docker-image shortlink:dev --name shortlink`, then `kubectl get pods` shows `shortlink` as `Running 1/1`.
- [ ] `export API_KEY=dev-secret` is set in the terminal used for `curl`.
- [ ] Browser tabs are open: GitHub Actions, Prometheus (9090), Grafana (3000), Jaeger (16686), Docker Hub.
- [ ] The backup video and the screenshots in `docs/evidence/` are open in another window.

## The flow

| Time | Part | What to show | What to say |
| --- | --- | --- | --- |
| 0:00 | Pitch | README top and architecture diagram | The API is small on purpose (149 lines). The project is the platform around it. |
| 1:00 | API | `curl` to create a link, follow it, read the stats, then a rejected input | Fail-closed API key, only http and https accepted. |
| 2:30 | CI/CD | Actions tab on `main`: five green jobs. Then PR #21 (red, or `04-pr-blocked.png` if it has been closed) and the refused direct push (`01-direct-push-rejected.png`) | `main` is protected: a PR with passing `test` and `security` is the only way in. `publish` runs only after the merge. |
| 4:00 | Security | `docs/security.md`: Trivy 9 HIGH to 0, ZAP 118 pass + 2 warnings to 120 pass + 0, the gitleaks story | Each scan found something real and each fix is in a PR. A result of zero means the tools found nothing, not that the app is perfectly safe. |
| 5:30 | Observability | `curl localhost:8000/metrics`, Prometheus target UP, Grafana panel, one JSON log line, the trace in Jaeger | The `trace_id` in the log is the same number as in Jaeger. |
| 7:30 | Kubernetes | `kubectl get pods`, then `kubectl delete pod -l app=shortlink`, then `kubectl get pods` again | Kubernetes recreated the pod by itself (about 6 seconds when measured). |
| 9:00 | Limits and close | README "Known limitations" | In-memory store, one replica, tracing on one service, Grafana panel not versioned, the `deploy` job uses a throwaway cluster. |

### Commands, in order

```bash
# API (part 2)
curl -s -X POST localhost:8000/links -H "X-API-Key: $API_KEY" \
  -H "Content-Type: application/json" -d '{"url":"https://example.com/docs"}'
curl -i localhost:8000/<code>                       # 307 and a Location header
curl -s localhost:8000/links/<code>                 # hits, created_at
curl -s -X POST localhost:8000/links -H "X-API-Key: $API_KEY" \
  -H "Content-Type: application/json" -d '{"url":"javascript:alert(1)"}'   # 422

# Observability (part 5)
curl -s localhost:8000/metrics | grep -E 'http_requests_total|links_created_total'
docker compose logs app --tail 3                    # JSON lines with trace_id

# Kubernetes (part 6)
kubectl get pods
kubectl delete pod -l app=shortlink
kubectl get pods
curl -s localhost:8085/healthz
```

## If something fails

| Failure | Fallback |
| --- | --- |
| `docker compose up` fails or a port is taken | Run `docker ps`, stop the other container, run it again. If it still fails, show `05-*` and `06-jaeger-trace.png` from `docs/evidence/`. |
| Grafana or Jaeger shows no data | Send a few requests with `curl`, wait 10 seconds, reload. Otherwise show `05-grafana.png` and `06-jaeger-trace.png`. |
| `kubectl` says `connection refused` | The cluster container stopped: `docker start shortlink-control-plane`, wait 30 seconds. Otherwise show `09-pods-before-after.png`. |
| The pod is not `Running` after the restart | `kind load docker-image shortlink:dev --name shortlink`, then `kubectl rollout restart deployment/shortlink`. |
| GitHub or the Wi-Fi is down | Show `08-publish-green.png`, `08-dockerhub.png` and `04-pr-blocked.png` from `docs/evidence/`. |
| Anything else | Play the backup video, then continue at the next part of the table. |
