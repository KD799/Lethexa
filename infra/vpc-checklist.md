# Lethexa — Zero-Egress VPC Deployment Checklist

## 3-Command Local / Staging Setup
1. `Copy-Item .env.example .env` (set strong `JWT_SECRET`, `CONSENT_WEBHOOK_KEY`, and DB passwords)
2. `docker compose up --build -d`
3. Open `http://localhost:3000` (UI) and `http://localhost:8000/docs` (API)

## Production VPC Guardrails
- **Private Subnet Isolation:** Deploy `backend`, `lethexa_app_db`, and `source-db` in private subnets with no outbound internet egress.
- **Credential Segregation:** Use `lethexa_scanner` (SELECT-only) for discovery and `lethexa_executor` (scoped DELETE/UPDATE) only for approved DSR execution.
- **TLS 1.3 & SSL:** Terminate TLS 1.3 at the VPC ALB/Ingress and enforce `sslmode=verify-full` on RDS/Aurora connections.
- **Immutable Audit Anchoring:** Configure `AUDIT_ANCHOR_BUCKET` and `AUDIT_ANCHOR_OBJECT_LOCK=true` for WORM compliance mode exports.
- **Zero Secrets in Git:** Inject all secrets via AWS Secrets Manager, GCP Secret Manager, or HashiCorp Vault at runtime.
