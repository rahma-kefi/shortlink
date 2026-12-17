# ADR 0002: API key read from environment, supplied by a Kubernetes Secret

Status: accepted

## Context
Creating and deleting links must not be open to everyone. The key must not
appear in Git, in the image, or in CI logs.

## Decision
- The API reads `API_KEY` from the environment and compares it in constant
  time (`secrets.compare_digest`).
- If `API_KEY` is not set, every protected call is refused and `/readyz`
  returns 503 ("fail closed").
- In Kubernetes the value comes from the Secret `shortlink-secret`, created
  with `kubectl create secret generic`. Only `k8s/secret.example.yaml` is
  committed; `k8s/secret.yaml` is git-ignored.
- In Docker Compose the value defaults to `dev-secret`, a local development
  value that is documented and allowlisted in `.gitleaks.toml`.

## Consequences
- The Secret has a real job and the readiness probe depends on it.
- A Kubernetes Secret is base64-encoded, not encrypted. Production would add
  encryption at rest or an external secret manager.
- One shared key means no per-user identity or revocation.

## Alternatives considered
- No authentication: rejected, anyone could fill the store or delete links.
- Per-user tokens or OAuth: out of scope for the 150-line backend.
