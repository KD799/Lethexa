"use client"

import { useCallback, useEffect, useState } from "react"
import { Check, Clock3, Download, FileClock, Plus, ShieldAlert, ShieldCheck } from "lucide-react"

type LiveRequest = {
  request_id?: string
  id?: string
  full_name?: string
  email?: string
  request_type?: string
  status?: string
  created_at?: string
}

type PreviewRecord = {
  table: string
  deletion_order: number
  retention_policy?: string
  proposed_action: string
  related_record?: boolean | null
}

function getSlaBadge(createdAt?: string, slaDays = 30): { label: string; tone: "blue" | "amber" | "rose" } {
  if (!createdAt) return { label: `${slaDays}d SLA`, tone: "blue" }
  const created = new Date(createdAt).getTime()
  if (Number.isNaN(created)) return { label: `${slaDays}d SLA`, tone: "blue" }
  const elapsedDays = Math.floor((Date.now() - created) / (1000 * 60 * 60 * 24))
  const remaining = slaDays - elapsedDays
  if (remaining < 0) return { label: `Overdue ${Math.abs(remaining)}d`, tone: "rose" }
  if (remaining <= 7) return { label: `${remaining}d left`, tone: "amber" }
  return { label: `${remaining}d left`, tone: "blue" }
}

export function DsrRequestsPanel() {
  const [rows, setRows] = useState<LiveRequest[]>([])
  const [loading, setLoading] = useState(true)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)
  const [form, setForm] = useState({ full_name: "", email: "", request_type: "deletion" })

  // OTP Verification state (FR-06)
  const [verifyingId, setVerifyingId] = useState<string | null>(null)
  const [otpCode, setOtpCode] = useState("")
  const [otpBusy, setOtpBusy] = useState(false)

  // Topological Dry-Run Preview state (FR-08)
  const [previewData, setPreviewData] = useState<{
    request_id: string
    direct_matching_rows: number
    total_records_to_delete: number
    records: PreviewRecord[]
  } | null>(null)

  const loadRequests = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetch("/api/requests", { cache: "no-store" })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        setError(
          res.status === 401
            ? "Sign in as an administrator to view live DSR requests."
            : data.detail || `HTTP ${res.status}`
        )
        setRows([])
      } else {
        setRows(Array.isArray(data.requests) ? data.requests : [])
      }
    } catch {
      setError("Unable to reach the LETHEXA requests service.")
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadRequests()
  }, [loadRequests])

  async function submitNewRequest(e: React.FormEvent) {
    e.preventDefault()
    setMessage(null)
    setError(null)
    try {
      const res = await fetch("/api/requests", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        setError(data.detail || `Submit failed (HTTP ${res.status})`)
      } else {
        setMessage("DSR request created in lethexa_app.")
        setForm({ full_name: "", email: "", request_type: "deletion" })
        setCreating(false)
        await loadRequests()
      }
    } catch {
      setError("Unable to create DSR request.")
    }
  }

  async function startOtp(requestId: string) {
    setOtpBusy(true)
    setMessage(null)
    setError(null)
    try {
      const res = await fetch(`/api/verification/${encodeURIComponent(requestId)}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "start" }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        setError(data.detail || `OTP start failed (HTTP ${res.status})`)
      } else {
        setVerifyingId(requestId)
        setOtpCode("")
        setMessage(data.message || "Verification OTP sent.")
      }
    } finally {
      setOtpBusy(false)
    }
  }

  async function submitOtp(requestId: string) {
    if (!otpCode.trim()) return
    setOtpBusy(true)
    setMessage(null)
    setError(null)
    try {
      const res = await fetch(`/api/verification/${encodeURIComponent(requestId)}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "verify", code: otpCode.trim() }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        setError(data.detail || `OTP verification failed (HTTP ${res.status})`)
      } else {
        setMessage("Identity verified! You can now generate a Dry-Run Preview.")
        setVerifyingId(null)
        setOtpCode("")
        await loadRequests()
      }
    } finally {
      setOtpBusy(false)
    }
  }

  async function triggerAction(requestId: string, kind: "preview" | "approve" | "execute") {
    setMessage(null)
    setError(null)
    try {
      const res =
        kind === "approve"
          ? await fetch(`/api/approvals/${encodeURIComponent(requestId)}`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ decision: "approved", comments: "Reviewed via Lethexa Console" }),
            })
          : await fetch(`/api/deletion/${encodeURIComponent(requestId)}`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ action: kind }),
            })

      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        setError(data.detail || `${kind} returned HTTP ${res.status}`)
      } else {
        if (kind === "preview" && data.data) {
          setPreviewData({
            request_id: requestId,
            direct_matching_rows: Number(data.data.direct_matching_rows || 0),
            total_records_to_delete: Number(data.data.total_records_to_delete || 0),
            records: Array.isArray(data.data.records) ? data.data.records : [],
          })
          setMessage(`Dry-run preview generated (${data.data.total_records_to_delete || 0} linked rows across FK graph).`)
        } else if (kind === "execute" && data.data) {
          setMessage(
            `Dry-run completed & rolled back safely — validated ${data.data.records_validated || 0} rows, permanently deleted ${data.data.records_deleted || 0}.`
          )
        } else {
          setMessage(data.message || `${kind} succeeded for ${requestId}.`)
        }
        await loadRequests()
      }
    } catch {
      setError(`Unable to run ${kind} for ${requestId}.`)
    }
  }

  async function downloadPdf(requestId: string) {
    setError(null)
    const res = await fetch(`/api/reports/${encodeURIComponent(requestId)}/pdf`, { cache: "no-store" })
    if (!res.ok) {
      const data = await res.json().catch(() => ({}))
      setError(data.detail || `PDF download failed (HTTP ${res.status})`)
      return
    }
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const link = document.createElement("a")
    link.href = url
    link.download = `lethexa-evidence-${requestId}.pdf`
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
  }

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">PRIVACY OPERATIONS</div>
          <h1>DSR requests</h1>
          <p>
            7-state DPDP workflow: Received → Verified (OTP) → Located / Preview → Four-Eyes Approved → Dry-Run Rollback → PDF Evidence Report.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button className="button button-outline" onClick={() => void loadRequests()}>Refresh</button>
          <button className="button button-primary" onClick={() => setCreating((v) => !v)}>
            <Plus size={14} /> New DSR
          </button>
        </div>
      </div>

      {creating && (
        <form onSubmit={submitNewRequest} className="panel" style={{ padding: 15, marginBottom: 14 }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 160px auto", gap: 10, alignItems: "end" }}>
            <label className="form-label" style={{ margin: 0 }}>
              Full name
              <input required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} placeholder="Synthetic Subject" />
            </label>
            <label className="form-label" style={{ margin: 0 }}>
              Email or Phone
              <input required type="text" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="arjun.rao1@example.net or +91 98765 43210" />
            </label>
            <label className="form-label" style={{ margin: 0 }}>
              Type
              <select value={form.request_type} onChange={(e) => setForm({ ...form, request_type: e.target.value })}>
                <option value="deletion">deletion</option>
                <option value="access">access</option>
              </select>
            </label>
            <button type="submit" className="button button-primary" style={{ height: 35 }}>Submit</button>
          </div>
        </form>
      )}

      {verifyingId && (
        <div className="panel" style={{ padding: 15, marginBottom: 14, display: "flex", gap: 10, alignItems: "end", flexWrap: "wrap" }}>
          <label className="form-label" style={{ margin: 0, minWidth: 240 }}>
            Enter OTP for {verifyingId.slice(0, 12)}…
            <input value={otpCode} onChange={(e) => setOtpCode(e.target.value)} placeholder="6-digit OTP code" />
          </label>
          <button className="button button-primary" style={{ height: 35 }} disabled={otpBusy} onClick={() => void submitOtp(verifyingId)}>
            Confirm OTP
          </button>
          <button className="button button-outline" style={{ height: 35 }} onClick={() => setVerifyingId(null)}>
            Cancel
          </button>
        </div>
      )}

      {message && <div className="notice"><ShieldCheck size={15} /><span>{message}</span></div>}
      {error && <div className="notice amber-notice" style={{ marginLeft: 0, marginRight: 0 }}><ShieldAlert size={15} /><span>{error}</span></div>}

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>Active Requests ({rows.length})</h2>
            <p>Each deletion requires identity verification (OTP), dry-run preview, and independent Four-Eyes approval (403 self-approval block).</p>
          </div>
          <FileClock size={18} />
        </div>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>REQUEST ID</th>
                <th>TYPE</th>
                <th>STATUS</th>
                <th>SLA (30D)</th>
                <th>CREATED (UTC)</th>
                <th>WORKFLOW ACTIONS</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={6} className="empty-state">Loading live DSR requests…</td></tr>
              ) : rows.length === 0 ? (
                <tr><td colSpan={6} className="empty-state">No DSR requests in lethexa_app yet. Click &quot;New DSR&quot; above to create one.</td></tr>
              ) : (
                rows.map((r) => {
                  const id = String(r.request_id || r.id || "")
                  const isDeletion = r.request_type === "deletion"
                  const isReceived = r.status === "received"
                  const sla = getSlaBadge(r.created_at, 30)
                  return (
                    <tr key={id}>
                      <td><span className="request-id">{id.slice(0, 12)}…</span></td>
                      <td><span className="badge badge-blue"><i />{r.request_type}</span></td>
                      <td><span className={`badge ${r.status === "approved" || r.status === "verified" ? "badge-green" : "badge-amber"}`}><i />{r.status}</span></td>
                      <td><span className={`badge badge-${sla.tone}`}><Clock3 size={10} /> {sla.label}</span></td>
                      <td>{r.created_at ? String(r.created_at).replace("T", " ").slice(0, 19) : "—"}</td>
                      <td>
                        <div style={{ display: "flex", gap: 6 }}>
                          {isReceived && (
                            <button className="button button-outline button-small" disabled={otpBusy} onClick={() => void startOtp(id)}>
                              Verify OTP
                            </button>
                          )}
                          {isDeletion && (
                            <>
                              <button className="button button-outline button-small" onClick={() => void triggerAction(id, "preview")}>Preview</button>
                              <button className="button button-primary button-small" onClick={() => void triggerAction(id, "approve")}><Check size={12} /> Approve</button>
                              <button className="button button-outline button-small" onClick={() => void triggerAction(id, "execute")}>Dry-Run</button>
                            </>
                          )}
                          <button className="button button-outline button-small" onClick={() => void downloadPdf(id)}><Download size={12} /> PDF</button>
                        </div>
                      </td>
                    </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </div>
      </section>

      {previewData && (
        <section className="panel" style={{ marginTop: 14 }}>
          <div className="panel-head">
            <div>
              <h2>Topological Dry-Run Preview — {previewData.request_id.slice(0, 12)}…</h2>
              <p>
                {previewData.direct_matching_rows} direct matches · {previewData.total_records_to_delete} total linked rows (zero raw PII displayed)
              </p>
            </div>
            <button className="button button-outline button-small" onClick={() => setPreviewData(null)}>Close</button>
          </div>
          <div className="table-scroll">
            <table>
              <thead>
                <tr><th>ORDER</th><th>TABLE</th><th>RETENTION POLICY</th><th>PROPOSED ACTION</th></tr>
              </thead>
              <tbody>
                {previewData.records.map((rec, i) => (
                  <tr key={`${rec.table}-${rec.deletion_order}-${i}`}>
                    <td><strong>#{rec.deletion_order}</strong></td>
                    <td className="code-name">{rec.table}</td>
                    <td>
                      <span className={`badge ${rec.retention_policy === "MASK_ANONYMIZE" ? "badge-amber" : "badge-blue"}`}>
                        <i />{rec.retention_policy || "HARD_DELETE"}
                      </span>
                    </td>
                    <td><strong>{rec.proposed_action}</strong></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  )
}
