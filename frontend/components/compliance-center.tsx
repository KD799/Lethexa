"use client"

import { useState } from "react"
import { Activity, AlertTriangle, CheckCircle2, Clock3, LockKeyhole, ShieldAlert, ShieldCheck } from "lucide-react"

const ACCURACY_ROWS = [
  { category: "EMAIL", precision: 100, recall: 100 },
  { category: "PHONE", precision: 100, recall: 100 },
  { category: "PAN", precision: 100, recall: 100 },
  { category: "AADHAAR", precision: 100, recall: 100 },
  { category: "CREDIT_CARD", precision: 100, recall: 100 },
  { category: "IP_ADDRESS", precision: 100, recall: 100 },
  { category: "DATE_OF_BIRTH", precision: 100, recall: 100 },
  { category: "NAME", precision: 100, recall: 100 },
  { category: "ADDRESS", precision: 100, recall: 100 },
]

export function ComplianceCenter() {
  const [auditStatus, setAuditStatus] = useState<{ integrity?: string; verified?: boolean; error?: string } | null>(null)
  const [anchorStatus, setAnchorStatus] = useState<string | null>(null)
  const [inactivityData, setInactivityData] = useState<{
    total_customers_evaluated: number
    flagged_inactive_count: number
    flagged_accounts: { customer_id: number; subject_hash: string; inactive_days: number; notice_required_48h: boolean }[]
  } | null>(null)
  const [inactivityError, setInactivityError] = useState<string | null>(null)

  const [inactivityDays, setInactivityDays] = useState("1095")
  const [tablesInput, setTablesInput] = useState("customers, payments")
  const [breachResult, setBreachResult] = useState<{
    incident_id: string
    findings_source?: string
    dpbi_notification_deadline_72h: string
    cert_in_notification_deadline_6h: string
    pii_categories_exposed: string[]
    table_breakdown?: Record<string, { column: string; category: string; confidence: number }[]>
  } | null>(null)
  const [breachError, setBreachError] = useState<string | null>(null)
  const [consentId, setConsentId] = useState("CONSENT-2026-001")
  const [consentEmail, setConsentEmail] = useState("arjun.rao1@example.net")
  const [webhookStatus, setWebhookStatus] = useState<string | null>(null)

  async function verifyAuditChain() {
    setAuditStatus(null)
    try {
      const res = await fetch("/api/audit/verify", { cache: "no-store" })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) setAuditStatus({ error: data.detail || `HTTP ${res.status}` })
      else setAuditStatus(data)
    } catch {
      setAuditStatus({ error: "Unable to reach audit verification endpoint." })
    }
  }

  async function anchorAuditRoot() {
    setAnchorStatus("Anchoring...")
    try {
      const res = await fetch("/api/audit/anchor", { method: "POST" })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) setAnchorStatus(data.detail || `Anchor failed (HTTP ${res.status})`)
      else setAnchorStatus(`Anchored root hash ${String(data.root_hash || "").slice(0, 16)}...`)
    } catch {
      setAnchorStatus("Unable to reach anchor endpoint.")
    }
  }

  async function runInactivityScan() {
    setInactivityError(null)
    const days = Math.max(1, Math.min(3650, Number(inactivityDays) || 1095))
    try {
      const res = await fetch(`/api/compliance/inactivity-scan?inactivity_days=${days}`, { cache: "no-store" })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) setInactivityError(data.detail || `HTTP ${res.status}`)
      else setInactivityData(data)
    } catch {
      setInactivityError("Unable to reach inactivity scan endpoint.")
    }
  }

  async function runBreachScope() {
    setBreachError(null)
    const affected_tables = tablesInput.split(",").map((s) => s.trim()).filter(Boolean)
    try {
      const res = await fetch("/api/compliance/breach-scope", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ affected_tables }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) setBreachError(data.detail || `HTTP ${res.status}`)
      else setBreachResult(data)
    } catch {
      setBreachError("Unable to reach breach scoping endpoint.")
    }
  }

  async function triggerConsentWebhook() {
    setWebhookStatus("Sending consent withdrawal event...")
    try {
      const res = await fetch("/api/webhooks/consent-withdrawn", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          consent_id: consentId.trim(),
          subject_email: consentEmail.trim(),
          full_name: "Consent Subject",
          consent_manager: "dpdp-consent-manager",
        }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        setWebhookStatus(data.detail || `Webhook failed (HTTP ${res.status})`)
      } else {
        const rid = data.request?.request_id || data.request?.id || "created"
        setWebhookStatus(`DSR auto-created: ${rid}`)
      }
    } catch {
      setWebhookStatus("Unable to reach consent webhook endpoint.")
    }
  }

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">DPDP COMPLIANCE &amp; BENCHMARKS</div>
          <h1>Compliance &amp; Retention Center</h1>
          <p>
            Run 3-year inactivity retention scans (FR-18), 72-hour breach scoping, live SHA-256 audit verification, and detector benchmarks.
          </p>
        </div>
      </div>

      <div className="stat-grid three" style={{ marginBottom: 14 }}>
        <section className="panel" style={{ padding: 15 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
            <strong style={{ fontSize: 12 }}>Audit Chain Integrity</strong>
            <LockKeyhole size={16} />
          </div>
          <p style={{ fontSize: 10, color: "#64748b", margin: "0 0 12px" }}>
            Verify SHA-256 hash chain or export root hash to S3 Object Lock.
          </p>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button className="button button-primary button-small" onClick={verifyAuditChain}>
              <ShieldCheck size={13} /> Verify Chain
            </button>
            <button className="button button-outline button-small" onClick={anchorAuditRoot}>
              <Activity size={13} /> Anchor to S3
            </button>
          </div>
          {auditStatus && (
            <p style={{ fontSize: 10, marginTop: 10, color: auditStatus.verified ? "#1b8053" : "#b45309" }}>
              {auditStatus.error ? auditStatus.error : `Integrity: ${String(auditStatus.integrity).toUpperCase()}`}
            </p>
          )}
          {anchorStatus && <p style={{ fontSize: 9.5, marginTop: 6, color: "#475569" }}>{anchorStatus}</p>}
        </section>

        <section className="panel" style={{ padding: 15 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
            <strong style={{ fontSize: 12 }}>Inactivity Scan (FR-18)</strong>
            <Clock3 size={16} />
          </div>
          <p style={{ fontSize: 10, color: "#64748b", margin: "0 0 8px" }}>
            Threshold (days) — default 1,095 (3 years), zero raw PII exposed.
          </p>
          <input
            type="number"
            min={1}
            max={3650}
            value={inactivityDays}
            onChange={(e) => setInactivityDays(e.target.value)}
            style={{ width: "100%", height: 30, fontSize: 10, padding: "0 8px", border: "1px solid #cbd5e1", borderRadius: 5, marginBottom: 8 }}
          />
          <button className="button button-primary button-small" onClick={runInactivityScan}>
            Run Inactivity Scan
          </button>
          {inactivityError && <p style={{ fontSize: 9.5, marginTop: 8, color: "#b45309" }}>{inactivityError}</p>}
          {inactivityData && (
            <p style={{ fontSize: 10, marginTop: 8, color: "#0F172A" }}>
              Evaluated <strong>{inactivityData.total_customers_evaluated}</strong> · Flagged{" "}
              <strong>{inactivityData.flagged_inactive_count}</strong> for 48h notice.
            </p>
          )}
        </section>

        <section className="panel" style={{ padding: 15 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
            <strong style={{ fontSize: 12 }}>72h Breach Scoping (FR-18)</strong>
            <ShieldAlert size={16} />
          </div>
          <input
            type="text"
            value={tablesInput}
            onChange={(e) => setTablesInput(e.target.value)}
            placeholder="customers, payments"
            style={{ width: "100%", height: 30, fontSize: 10, padding: "0 8px", border: "1px solid #cbd5e1", borderRadius: 5, marginBottom: 8 }}
          />
          <button className="button button-primary button-small" onClick={runBreachScope}>
            Compute Blast Radius
          </button>
          {breachError && <p style={{ fontSize: 9.5, marginTop: 8, color: "#b45309" }}>{breachError}</p>}
          {breachResult && (
            <div style={{ fontSize: 9.5, marginTop: 8, color: "#0F172A", lineHeight: 1.55 }}>
              <div><strong>Incident:</strong> {breachResult.incident_id} ({breachResult.findings_source || "live"})</div>
              <div><strong>Categories:</strong> {breachResult.pii_categories_exposed.join(", ") || "None"}</div>
              <div><strong>CERT-In 6h:</strong> {breachResult.cert_in_notification_deadline_6h.replace("T", " ").slice(0, 19)} UTC</div>
              <div><strong>DPBI 72h:</strong> {breachResult.dpbi_notification_deadline_72h.replace("T", " ").slice(0, 19)} UTC</div>
            </div>
          )}
        </section>
      </div>

      {inactivityData && inactivityData.flagged_accounts.length > 0 && (
        <section className="panel" style={{ marginBottom: 14 }}>
          <div className="panel-head">
            <div>
              <h2>Flagged Inactive Accounts (Zero Raw PII)</h2>
              <p>Only SHA-256 subject hashes and inactivity days are returned.</p>
            </div>
          </div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>CUSTOMER ID</th>
                  <th>SUBJECT HASH (SHA-256)</th>
                  <th>INACTIVE DAYS</th>
                  <th>NOTICE WINDOW</th>
                </tr>
              </thead>
              <tbody>
                {inactivityData.flagged_accounts.map((acc) => (
                  <tr key={acc.customer_id}>
                    <td><strong>#{acc.customer_id}</strong></td>
                    <td className="code-name">{acc.subject_hash.slice(0, 24)}…</td>
                    <td>{acc.inactive_days} days</td>
                    <td><span className="badge badge-amber"><i />48h notice required</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <section className="panel" style={{ padding: 15, marginBottom: 14 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
          <div>
            <strong style={{ fontSize: 12 }}>Consent Manager Webhook Tester (FR-15)</strong>
            <p style={{ fontSize: 10, color: "#64748b", margin: "4px 0 0" }}>
              Simulates a DPDP Consent Manager withdrawal event (POST /webhooks/consent-withdrawn) and auto-creates a DSR erasure request.
            </p>
          </div>
          <ShieldCheck size={16} />
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr auto", gap: 10, alignItems: "end" }}>
          <label className="form-label" style={{ margin: 0 }}>
            Consent ID
            <input value={consentId} onChange={(e) => setConsentId(e.target.value)} />
          </label>
          <label className="form-label" style={{ margin: 0 }}>
            Subject Email (synthetic)
            <input type="email" value={consentEmail} onChange={(e) => setConsentEmail(e.target.value)} />
          </label>
          <button className="button button-primary" style={{ height: 35 }} onClick={triggerConsentWebhook}>
            Trigger Withdrawal
          </button>
        </div>
        {webhookStatus && <p style={{ fontSize: 10, marginTop: 8, color: "#0F172A" }}>{webhookStatus}</p>}
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>Detector Accuracy Benchmarks (Synthetic Dataset)</h2>
            <p>Source: docs/accuracy-report.md — Targets: Precision ≥ 90%, Recall ≥ 85%.</p>
          </div>
          <span className="badge badge-green">
            <i />
            <CheckCircle2 size={11} /> 100.0% P / 100.0% R
          </span>
        </div>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>PII CATEGORY</th>
                <th>PRECISION</th>
                <th>RECALL</th>
                <th>STATUS</th>
              </tr>
            </thead>
            <tbody>
              {ACCURACY_ROWS.map((row) => (
                <tr key={row.category}>
                  <td><strong>{row.category}</strong></td>
                  <td>
                    <div className="confidence">
                      <div className="confidence-track"><i style={{ width: `${row.precision}%` }} /></div>
                      <span>{row.precision.toFixed(1)}%</span>
                    </div>
                  </td>
                  <td>
                    <div className="confidence">
                      <div className="confidence-track"><i style={{ width: `${row.recall}%` }} /></div>
                      <span>{row.recall.toFixed(1)}%</span>
                    </div>
                  </td>
                  <td><span className="badge badge-blue"><i />PASS</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  )
}
