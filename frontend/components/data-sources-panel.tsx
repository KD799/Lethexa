"use client"

import { useCallback, useEffect, useState } from "react"
import { CheckCircle2, Database, Pencil, Plug, Plus, ShieldAlert, ShieldCheck, Trash2 } from "lucide-react"

type DataSource = {
  source_id: string
  name: string
  source_type: "POSTGRES" | "PGVECTOR" | "S3" | "MONGODB"
  host: string
  port: number
  db_name: string
  ro_username: string
  read_only_verified: boolean
  pgvector_available: boolean
  last_checked_at?: string | null
}

export function DataSourcesPanel() {
  const [sources, setSources] = useState<DataSource[]>([])
  const [loading, setLoading] = useState(true)
  const [testingId, setTestingId] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [showForm, setShowForm] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [form, setForm] = useState({
    name: "Production Replica (Read-Only)",
    source_type: "POSTGRES",
    host: "127.0.0.1",
    port: 5432,
    db_name: "lethexa_source",
    ro_username: "lethexa_reader",
    ro_password: "",
  })

  const loadSources = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetch("/api/sources", { cache: "no-store" })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        setError(
          res.status === 401
            ? "Sign in as an administrator to manage database connections."
            : data.detail || `HTTP ${res.status}`
        )
        setSources([])
      } else {
        setSources(Array.isArray(data.sources) ? data.sources : [])
      }
    } catch {
      setError("Unable to reach the LETHEXA sources service.")
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadSources()
  }, [loadSources])

  function startCreate() {
    setEditingId(null)
    setForm({
      name: "Production Replica (Read-Only)",
      source_type: "POSTGRES",
      host: "127.0.0.1",
      port: 5432,
      db_name: "lethexa_source",
      ro_username: "lethexa_reader",
      ro_password: "",
    })
    setShowForm((v) => !v)
  }

  function startEdit(src: DataSource) {
    setEditingId(src.source_id)
    setForm({
      name: src.name,
      source_type: src.source_type,
      host: src.host,
      port: src.port,
      db_name: src.db_name,
      ro_username: src.ro_username,
      ro_password: "",
    })
    setShowForm(true)
    setMessage(null)
    setError(null)
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault()
    setMessage(null)
    setError(null)
    const isEditing = Boolean(editingId)
    const res = await fetch("/api/sources", {
      method: isEditing ? "PATCH" : "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(
        isEditing
          ? { source_id: editingId, ...form, port: Number(form.port) || 5432 }
          : { ...form, port: Number(form.port) || 5432 }
      ),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) setError(data.detail || `${isEditing ? "Update" : "Create"} failed (HTTP ${res.status})`)
    else {
      setMessage(
        isEditing
          ? `Data source "${data.source?.name}" updated. Click Test Connection to re-verify.`
          : `Data source "${data.source?.name}" registered (credentials encrypted with Fernet).`
      )
      setShowForm(false)
      setEditingId(null)
      setForm({ ...form, ro_password: "" })
      await loadSources()
    }
  }

  async function handleTest(sourceId: string) {
    setTestingId(sourceId)
    setMessage(null)
    setError(null)
    try {
      const res = await fetch("/api/sources", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "test", source_id: sourceId }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) setError(data.detail || `Connection test failed (HTTP ${res.status})`)
      else {
        setMessage(`${data.message} | pgvector: ${data.pgvector_available ? "available" : "not installed"}`)
        await loadSources()
      }
    } finally {
      setTestingId(null)
    }
  }

  async function handleDelete(sourceId: string) {
    setMessage(null)
    setError(null)
    const res = await fetch(`/api/sources?source_id=${encodeURIComponent(sourceId)}`, { method: "DELETE" })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) setError(data.detail || `Delete failed (HTTP ${res.status})`)
    else {
      setMessage("Data source removed.")
      await loadSources()
    }
  }

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">DATA INTELLIGENCE</div>
          <h1>Data Sources &amp; Connections</h1>
          <p>Register read-only PostgreSQL, pgvector, MongoDB, and S3 connectors with Fernet-encrypted credentials and QA-01 write-block probes.</p>
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button className="button button-outline" onClick={() => void loadSources()}>Refresh</button>
          <button className="button button-primary" onClick={startCreate}>
            <Plus size={14} /> Add Connection
          </button>
        </div>
      </div>

      {showForm && (
        <form onSubmit={handleCreate} className="panel" style={{ padding: 16, marginBottom: 14 }}>
          <div style={{ display: "grid", gridTemplateColumns: "1.4fr 140px 1fr 90px", gap: 10, marginBottom: 10 }}>
            <label className="form-label" style={{ margin: 0 }}>Connection Name<input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
            <label className="form-label" style={{ margin: 0 }}>Type
              <select
                value={form.source_type}
                onChange={(e) => {
                  const nextType = e.target.value
                  const nextPort = nextType === "MONGODB" ? 27017 : nextType === "S3" ? 443 : 5432
                  setForm({ ...form, source_type: nextType, port: nextPort })
                }}
              >
                <option value="POSTGRES">POSTGRES</option>
                <option value="PGVECTOR">PGVECTOR</option>
                <option value="MONGODB">MONGODB</option>
                <option value="S3">S3</option>
              </select>
            </label>
            <label className="form-label" style={{ margin: 0 }}>Host / Bucket<input required value={form.host} onChange={(e) => setForm({ ...form, host: e.target.value })} /></label>
            <label className="form-label" style={{ margin: 0 }}>Port<input type="number" value={form.port} onChange={(e) => setForm({ ...form, port: Number(e.target.value) })} /></label>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr auto", gap: 10, alignItems: "end" }}>
            <label className="form-label" style={{ margin: 0 }}>Database Name<input value={form.db_name} onChange={(e) => setForm({ ...form, db_name: e.target.value })} placeholder="lethexa_source" /></label>
            <label className="form-label" style={{ margin: 0 }}>Read-Only User<input value={form.ro_username} onChange={(e) => setForm({ ...form, ro_username: e.target.value })} placeholder="lethexa_reader" /></label>
            <label className="form-label" style={{ margin: 0 }}>Password (encrypted at rest)<input type="password" value={form.ro_password} onChange={(e) => setForm({ ...form, ro_password: e.target.value })} placeholder={editingId ? "Leave blank to keep existing" : "••••••••"} /></label>
            <div style={{ display: "flex", gap: 6 }}>
              <button type="submit" className="button button-primary" style={{ height: 35 }}>{editingId ? "Update Source" : "Save Source"}</button>
              <button type="button" className="button button-outline" style={{ height: 35 }} onClick={() => { setShowForm(false); setEditingId(null) }}>Cancel</button>
            </div>
          </div>
        </form>
      )}

      {message && <div className="notice"><ShieldCheck size={15} /><span>{message}</span></div>}
      {error && <div className="notice amber-notice" style={{ marginLeft: 0, marginRight: 0 }}><ShieldAlert size={15} /><span>{error}</span></div>}

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>Connected Sources ({sources.length})</h2>
            <p>Passwords are never returned by the API. Test Connection runs an uncommitted write probe to verify SELECT-only safety.</p>
          </div>
          <Database size={18} />
        </div>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>NAME</th>
                <th>TYPE</th>
                <th>ENDPOINT</th>
                <th>READ-ONLY (QA-01)</th>
                <th>PGVECTOR</th>
                <th>ACTIONS</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr><td colSpan={6} className="empty-state">Loading data sources…</td></tr>
              ) : sources.length === 0 ? (
                <tr><td colSpan={6} className="empty-state">No data sources registered yet. Click &quot;Add Connection&quot; above.</td></tr>
              ) : (
                sources.map((src) => (
                  <tr key={src.source_id}>
                    <td><strong>{src.name}</strong></td>
                    <td><span className="badge badge-blue"><i />{src.source_type}</span></td>
                    <td className="code-name">{src.ro_username}@{src.host}:{src.port}/{src.db_name}</td>
                    <td>
                      {src.read_only_verified ? (
                        <span className="badge badge-green"><i /><CheckCircle2 size={11} /> Verified RO</span>
                      ) : (
                        <span className="badge badge-amber"><i />Not verified</span>
                      )}
                    </td>
                    <td>
                      <span className={`badge ${src.pgvector_available ? "badge-blue" : "badge-amber"}`}>
                        <i />{src.pgvector_available ? "Installed" : "Not installed"}
                      </span>
                    </td>
                    <td>
                      <div style={{ display: "flex", gap: 6 }}>
                        <button
                          className="button button-primary button-small"
                          disabled={testingId === src.source_id}
                          onClick={() => void handleTest(src.source_id)}
                        >
                          <Plug size={12} /> {testingId === src.source_id ? "Testing..." : "Test Connection"}
                        </button>
                        <button className="button button-outline button-small" title="Edit connection" onClick={() => startEdit(src)}>
                          <Pencil size={12} /> Edit
                        </button>
                        <button className="button button-outline button-small" onClick={() => void handleDelete(src.source_id)}>
                          <Trash2 size={12} />
                        </button>
                      </div>
                    </td>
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
