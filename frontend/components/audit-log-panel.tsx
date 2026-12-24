"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import { Activity, LockKeyhole, Search, ShieldAlert, ShieldCheck } from "lucide-react"

type AuditEvent = {
  event_id?: string
  request_id?: string
  action?: string
  actor?: string
  timestamp?: string
  event_hash?: string
  previous_hash?: string
  details?: unknown
}

export function AuditLogPanel() {
  const [events, setEvents] = useState<AuditEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [query, setQuery] = useState("")
  const [integrity, setIntegrity] = useState<{ status: "valid" | "tampered" | "unknown"; verified?: boolean }>({
    status: "unknown",
  })
  const [verifying, setVerifying] = useState(false)
  const [anchorMessage, setAnchorMessage] = useState<string | null>(null)

  const loadAuditData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [eventsRes, verifyRes] = await Promise.all([
        fetch("/api/audit/events", { cache: "no-store" }),
        fetch("/api/audit/verify", { cache: "no-store" }),
      ])

      const eventsBody = await eventsRes.json().catch(() => ({}))
      if (!eventsRes.ok) {
        setError(
          eventsRes.status === 401
            ? "Sign in as an administrator to view live audit events from PostgreSQL."
            : eventsBody.detail || `Failed to load audit events (HTTP ${eventsRes.status}).`
        )
        setEvents([])
      } else {
        setEvents(Array.isArray(eventsBody.events) ? eventsBody.events : [])
      }

      if (verifyRes.ok) {
        const verifyBody = await verifyRes.json().catch(() => ({}))
        setIntegrity({
          status: verifyBody.verified ? "valid" : "tampered",
          verified: Boolean(verifyBody.verified),
        })
      }
    } catch {
      setError("Unable to reach the LETHEXA audit service.")
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadAuditData()
  }, [loadAuditData])

  async function handleVerify() {
    setVerifying(true)
    try {
      const res = await fetch("/api/audit/verify", { cache: "no-store" })
      const body = await res.json().catch(() => ({}))
      if (res.ok) {
        setIntegrity({
          status: body.verified ? "valid" : "tampered",
          verified: Boolean(body.verified),
        })
      }
    } finally {
      setVerifying(false)
    }
  }

  async function handleAnchor() {
    setAnchorMessage("Anchoring root hash...")
    try {
      const res = await fetch("/api/audit/anchor", { method: "POST" })
      const body = await res.json().catch(() => ({}))
      if (!res.ok) {
        setAnchorMessage(body.detail || `Anchor returned HTTP ${res.status}.`)
      } else {
        setAnchorMessage(`Anchored root hash ${String(body.root_hash || "").slice(0, 16)}… to S3.`)
      }
    } catch {
      setAnchorMessage("Unable to reach audit anchor endpoint.")
    }
  }

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return events
    return events.filter(
      (ev) =>
        String(ev.request_id || "").toLowerCase().includes(q) ||
        String(ev.action || "").toLowerCase().includes(q) ||
        String(ev.actor || "").toLowerCase().includes(q)
    )
  }, [events, query])

  const approvalEvents = useMemo(
    () => events.filter((ev) => String(ev.action || "").toUpperCase().includes("APPROV")).length,
    [events]
  )

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">PRIVACY OPERATIONS</div>
          <h1>Audit log</h1>
          <p>Live tamper-evident SHA-256 hash-chained events persisted in lethexa_app.</p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button className="button button-outline" onClick={handleAnchor}>
            <LockKeyhole size={14} /> Anchor to S3
          </button>
          <button className="button button-primary" onClick={handleVerify} disabled={verifying}>
            <ShieldCheck size={14} /> {verifying ? "Verifying..." : "Verify Chain"}
          </button>
        </div>
      </div>

      <div className="stat-grid compact three">
        <div className="stat-card">
          <div className="stat-icon blue"><Activity size={17} /></div>
          <div className="stat-label">Persisted audit events</div>
          <div className="stat-value">{loading ? "…" : events.length}</div>
          <div className="stat-delta">Live from PostgreSQL</div>
        </div>
        <div className="stat-card">
          <div className="stat-icon teal">
            {integrity.status === "tampered" ? <ShieldAlert size={17} /> : <ShieldCheck size={17} />}
          </div>
          <div className="stat-label">SHA-256 chain integrity</div>
          <div className="stat-value" style={{ color: integrity.status === "tampered" ? "#cf5865" : "#0F172A" }}>
            {integrity.status === "unknown" ? "Pending" : integrity.status === "valid" ? "VALID" : "TAMPERED"}
          </div>
          <div className="stat-delta">Verified via GET /audit/verify</div>
        </div>
        <div className="stat-card">
          <div className="stat-icon violet"><LockKeyhole size={17} /></div>
          <div className="stat-label">Approval &amp; four-eyes events</div>
          <div className="stat-value">{loading ? "…" : approvalEvents}</div>
          <div className="stat-delta">Human-reviewed &amp; enforced</div>
        </div>
      </div>

      {anchorMessage && (
        <div className="notice">
          <LockKeyhole size={15} />
          <span>{anchorMessage}</span>
        </div>
      )}

      {error && (
        <div className="notice amber-notice" style={{ marginLeft: 0, marginRight: 0 }}>
          <ShieldAlert size={15} />
          <span>{error}</span>
        </div>
      )}

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>Event history</h2>
            <p>All timestamps shown in UTC · Hash-chained in sequence order.</p>
          </div>
          <button className="button button-outline button-small" onClick={() => void loadAuditData()} disabled={loading}>
            Refresh
          </button>
        </div>
        <div className="table-toolbar">
          <label className="search-box">
            <Search size={15} />
            <input
              placeholder="Search by request ID, action, or actor..."
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
        </div>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>REQUEST ID</th>
                <th>ACTION</th>
                <th>ACTOR</th>
                <th>TIMESTAMP (UTC)</th>
                <th>ENTRY HASH</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={5} className="empty-state">Loading audit events…</td></tr>
              ) : filtered.length === 0 ? (
                <tr><td colSpan={5} className="empty-state">No audit events recorded yet.</td></tr>
              ) : (
                filtered.map((ev, i) => (
                  <tr key={ev.event_id || i}>
                    <td><span className="request-id">{ev.request_id || "—"}</span></td>
                    <td><strong>{ev.action || "—"}</strong></td>
                    <td>{ev.actor || "system"}</td>
                    <td>{ev.timestamp ? String(ev.timestamp).replace("T", " ").slice(0, 19) : "—"}</td>
                    <td className="code-name">{ev.event_hash ? `${ev.event_hash.slice(0, 16)}…` : "—"}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </>
  )
}
