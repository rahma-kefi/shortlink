# ADR 0001: In-memory store and a single replica

Status: accepted

## Context
The backend must stay under 150 lines and the project is graded on the DevOps
platform around it, not on persistence. A database would add a service to
build, secure, deploy and monitor.

## Decision
Links live in a Python dictionary inside the process. The Kubernetes
Deployment runs `replicas: 1`.

## Consequences
- Data is lost when the pod or container restarts.
- Two replicas would each hold their own dictionary, so a link created on one
  would return 404 on the other. This is why the Deployment is pinned to one
  replica and why autoscaling (HPA) is not part of the core.
- If autoscaling is attempted later, the store must move to Redis first.
- The store is capped at 10,000 links (HTTP 507) so memory cannot grow
  without limit.

## Alternatives considered
- SQLite file: survives restarts but needs a volume and breaks with several
  replicas.
- Redis or PostgreSQL: correct for production, too much scope for the 150-line
  backend and the time budget.
