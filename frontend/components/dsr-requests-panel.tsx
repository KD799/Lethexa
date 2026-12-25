"use client"

import { useCallback, useEffect, useState } from "react"
import { Check, Clock3, Download, FileClock, Plus, Search, ShieldAlert, ShieldCheck } from "lucide-react"

const COMPLETED_STATUSES = new Set(["executed", "certified", "completed", "rejected"])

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

export function DsrRequestsPanel({
  onLocateDsr,
}: {
  onLocateDsr?: (requestId: string) => void
} = {}) {
  const [rows, setRows] = useState<LiveRequest[]>([])
  const [loading, setLoading] = useState(true)
  const [statusTab, setStatusTab] = useState<"active" | "completed" | "all">("active")
  const [searchText, setSearchText] = useState("")
  const [typeFilter, setTypeFilter] = useState<"all" | "deletion" | "access">("all")
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)
  const [form, setForm] = useState({ full_name: "", email: "", request_type: "deletion" })

  // OTP Verification state (FR-06)
  const [verifyingId, setVerifyingId] = useState<string | null>(null)
  const [otpCode, setOtpCode] = useState("")
  const [otpBusyId, setOtpBusyId] = useState<string | null>(null)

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
    setOtpBusyId(requestId)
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
      setOtpBusyId(null)
    }
  }

  async function submitOtp(requestId: string) {
    if (!otpCode.trim()) return
    setOtpBusyId(requestId)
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
      setOtpBusyId(null)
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

      {verifyingId && (() => {
        const req = rows.find((item) => String(item.request_id || item.id || "") === verifyingId)
        const customerUrl =
          typeof window !== "undefined"
            ? `${window.location.origin}/verify/${verifyingId}`
            : `/verify/${verifyingId}`
        return (
          <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="otp-modal-title">
            <div className="modal" style={{ width: "min(460px, 100%)", padding: 22 }}>
              <div className="modal-head" style={{ marginBottom: 10 }}>
                <h2 id="otp-modal-title" style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                  <ShieldCheck size={18} color="#2563EB" /> OTP Sent to Customer
                </h2>
                <button className="icon-button" onClick={() => setVerifyingId(null)} aria-label="Close modal">✕</button>
              </div>
              <p className="modal-copy" style={{ marginBottom: 14 }}>
                A 6-digit OTP was sent to <strong>{req?.email || "the customer"}</strong>
                {req?.full_name ? <> (<strong>{req.full_name}</strong>)</> : null}.
                Share the verification page link below so <strong>the customer</strong> can enter
                their OTP and verify their identity directly.
              </p>
              <div
                style={{
                  background: "#EFF6FF",
                  border: "1px solid #BFDBFE",
                  borderRadius: 8,
                  padding: "10px 12px",
                  marginBottom: 14,
                  fontSize: 11.5,
                  color: "#1E3A8A",
                  wordBreak: "break-all",
                }}
              >
                <div style={{ fontSize: 10, fontWeight: 600, marginBottom: 4, color: "#2563EB" }}>
                  CUSTOMER SELF-VERIFICATION LINK
                </div>
                <code>{customerUrl}</code>
              </div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", justifyContent: "flex-end" }}>
                <button
                  type="button"
                  className="button button-outline"
                  onClick={() => {
                    void navigator.clipboard?.writeText(customerUrl)
                    setMessage("Customer verification link copied to clipboard.")
                  }}
                >
                  Copy Link
                </button>
                <a
                  href={`/verify/${encodeURIComponent(verifyingId)}`}
                  target="_blank"
                  rel="noreferrer"
                  className="button button-primary"
                  style={{ textDecoration: "none" }}
                >
                  Open Customer Page →
                </a>
                <button
                  type="button"
                  className="button button-outline"
                  onClick={() => {
                    setVerifyingId(null)
                    void loadRequests()
                  }}
                >
                  Done
                </button>
              </div>
            </div>
          </div>
        )
      })()}

      {message && <div className="notice"><ShieldCheck size={15} /><span>{message}</span></div>}
      {error && <div className="notice amber-notice" style={{ marginLeft: 0, marginRight: 0 }}><ShieldAlert size={15} /><span>{error}</span></div>}

      <section className="panel">
        {(() => {
          const sorted = [...rows].sort((a, b) => {
            const ta = a.created_at ? new Date(a.created_at).getTime() : 0
            const tb = b.created_at ? new Date(b.created_at).getTime() : 0
            return tb - ta
          })
          const activeCount = sorted.filter((r) => !COMPLETED_STATUSES.has(String(r.status || "").toLowerCase())).length
          const completedCount = sorted.filter((r) => COMPLETED_STATUSES.has(String(r.status || "").toLowerCase())).length
          const q = searchText.trim().toLowerCase()
          const filtered = sorted.filter((r) => {
            const st = String(r.status || "").toLowerCase()
            if (statusTab === "active" && COMPLETED_STATUSES.has(st)) return false
            if (statusTab === "completed" && !COMPLETED_STATUSES.has(st)) return false
            if (typeFilter !== "all" && r.request_type !== typeFilter) return false
            if (q) {
              const hay = `${r.request_id || r.id || ""} ${r.full_name || ""} ${r.email || ""}`.toLowerCase()
              if (!hay.includes(q)) return false
            }
            return true
          })

          return (
            <>
              <div className="panel-head">
                <div>
                  <h2>
                    {statusTab === "active" ? "Active Requests" : statusTab === "completed" ? "Completed Requests" : "All Requests"} ({filtered.length})
                  </h2>
                  <p>Each deletion requires identity verification (OTP), dry-run preview, and independent Four-Eyes approval (403 self-approval block).</p>
                </div>
                <FileClock size={18} />
              </div>

              <div className="table-toolbar" style={{ flexWrap: "wrap", justifyContent: "space-between", gap: 10 }}>
                <div style={{ display: "inline-flex", gap: 4, background: "#F1F5F9", padding: 3, borderRadius: 8 }}>
                  {([
                    ["active", `Active (${activeCount})`],
                    ["completed", `Completed (${completedCount})`],
                    ["all", `All (${sorted.length})`],
                  ] as const).map(([key, label]) => (
                    <button
                      key={key}
                      type="button"
                      className={statusTab === key ? "button button-primary button-small" : "button button-ghost button-small"}
                      style={{ minHeight: 28 }}
                      onClick={() => setStatusTab(key)}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                  <label className="search-box" style={{ minWidth: 210 }}>
                    <Search size={14} />
                    <input
                      value={searchText}
                      onChange={(e) => setSearchText(e.target.value)}
                      placeholder="Search name, email, phone, ID…"
                      aria-label="Search DSR requests"
                    />
                  </label>
                  <select
                    className="select-chip"
                    value={typeFilter}
                    onChange={(e) => setTypeFilter(e.target.value as "all" | "deletion" | "access")}
                    aria-label="Filter by request type"
                  >
                    <option value="all">All types</option>
                    <option value="deletion">Deletion</option>
                    <option value="access">Access</option>
                  </select>
                </div>
              </div>

              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>REQUEST</th>
                      <th>SUBJECT</th>
                      <th>TYPE</th>
                      <th>STATUS</th>
                      <th>SLA</th>
                      <th style={{ textAlign: "right" }}>NEXT ACTION</th>
                    </tr>
                  </thead>
                  <tbody>
                    {loading ? (
                      <tr><td colSpan={6} className="empty-state">Loading live DSR requests…</td></tr>
                    ) : filtered.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="empty-state">
                          {rows.length === 0
                            ? 'No DSR requests in lethexa_app yet. Click "New DSR" above to create one.'
                            : `No ${statusTab === "all" ? "" : statusTab + " "}DSR requests match your filters.`}
                        </td>
                      </tr>
                    ) : (
                      filtered.map((r) => {
                        const id = String(r.request_id || r.id || "")
                        const st = String(r.status || "received").toLowerCase()
                        const isDeletion = r.request_type === "deletion"
                        const isCompleted = COMPLETED_STATUSES.has(st)
                        const sla = getSlaBadge(r.created_at, 30)
                        const createdShort = r.created_at ? String(r.created_at).slice(0, 10) : "—"
                        return (
                          <tr key={id}>
                            <td>
                              <span className="request-id" style={{ display: "block" }}>{id.slice(0, 8)}…</span>
                              <span style={{ fontSize: 10, color: "#64748B" }}>{createdShort}</span>
                            </td>
                            <td>
                              <strong>{r.full_name || "Subject"}</strong>
                              <div style={{ fontSize: 10.5, color: "#64748B" }}>{r.email || "—"}</div>
                            </td>
                            <td><span className="badge badge-blue"><i />{r.request_type}</span></td>
                            <td>
                              <span className={`badge ${st === "approved" || st === "verified" || st === "executed" || st === "certified" ? "badge-green" : "badge-amber"}`}>
                                <i />{st}
                              </span>
                            </td>
                            <td><span className={`badge badge-${sla.tone}`}><Clock3 size={10} /> {sla.label}</span></td>
                            <td style={{ textAlign: "right" }}>
                              <div style={{ display: "inline-flex", gap: 6, flexWrap: "nowrap", alignItems: "center", justifyContent: "flex-end" }}>
                                {onLocateDsr && !isCompleted && (
                                  <button
                                    className={st === "received" ? "button button-primary button-small" : "button button-outline button-small"}
                                    style={{ whiteSpace: "nowrap" }}
                                    onClick={() => onLocateDsr(id)}
                                    title="Step 1: Search connected databases for this subject (metadata only)"
                                  >
                                    <Search size={12} /> Locate
                                  </button>
                                )}
                                {st === "received" && (
                                  <button
                                    className="button button-outline button-small"
                                    style={{ whiteSpace: "nowrap" }}
                                    disabled={otpBusyId === id}
                                    onClick={() => void startOtp(id)}
                                    title="Step 2: Send 6-digit OTP and verify customer identity"
                                  >
                                    {otpBusyId === id ? "Sending…" : "Send OTP Link"}
                                  </button>
                                )}
                                {isDeletion && st === "verified" && (
                                  <button className="button button-outline button-small" style={{ whiteSpace: "nowrap" }} onClick={() => void triggerAction(id, "preview")}>
                                    Preview
                                  </button>
                                )}
                                {isDeletion && st === "located" && (
                                  <>
                                    <button className="button button-outline button-small" style={{ whiteSpace: "nowrap" }} onClick={() => void triggerAction(id, "preview")}>
                                      Preview
                                    </button>
                                    <button className="button button-primary button-small" style={{ whiteSpace: "nowrap" }} onClick={() => void triggerAction(id, "approve")}>
                                      <Check size={12} /> Approve
                                    </button>
                                  </>
                                )}
                                {isDeletion && st === "approved" && (
                                  <button className="button button-primary button-small" style={{ whiteSpace: "nowrap" }} onClick={() => void triggerAction(id, "execute")}>
                                    Dry-Run
                                  </button>
                                )}
                                <button
                                  className="button button-outline button-small"
                                  style={{ whiteSpace: "nowrap" }}
                                  onClick={() => void downloadPdf(id)}
                                  title="Download PDF Evidence Report"
                                >
                                  <Download size={12} /> PDF
                                </button>
                              </div>
                            </td>
                          </tr>
                        )
                      })
                    )}
                  </tbody>
                </table>
              </div>
            </>
          )
        })()}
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
