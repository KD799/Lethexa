"use client"

import { useEffect, useState } from "react"
import { AlertTriangle, CheckCircle2, Copy, Search, ShieldCheck, Sparkles, Trash2 } from "lucide-react"

type RagMatch = {
  id: number
  chunk_id: number
  customer_id: number
  source_type: string
  chunk_text: string
  similarity: number
}

type ProbeResult = {
  probe_timestamp: string
  customer_id: number
  query_vector_hash: string
  metadata_hits: number
  chunk_hits: number
  knn_hits: number
  max_similarity: number
  verified_erased: boolean
  disclaimer: string
}

type SourceOption = {
  source_id: string
  name: string
  source_type: string
  host: string
  pgvector_available: boolean
  read_only_verified: boolean
}

export function RagVerificationPanel() {
  const [sources, setSources] = useState<SourceOption[]>([])
  const [selectedSourceId, setSelectedSourceId] = useState("")
  const [query, setQuery] = useState("arjun.rao1@example.net")
  const [customerId, setCustomerId] = useState("1")
  const [loading, setLoading] = useState(false)
  const [probing, setProbing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [matches, setMatches] = useState<RagMatch[]>([])
  const [probeResult, setProbeResult] = useState<ProbeResult | null>(null)
  const [searched, setSearched] = useState(false)
  const [seedMessage, setSeedMessage] = useState<string | null>(null)
  const [execUser, setExecUser] = useState("")
  const [execPassword, setExecPassword] = useState("")
  const [confirmErase, setConfirmErase] = useState(false)
  const [erasing, setErasing] = useState(false)
  const [eraseSummary, setEraseSummary] = useState<string | null>(null)

  useEffect(() => {
    fetch("/api/sources", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        const list: SourceOption[] = Array.isArray(data?.sources)
          ? data.sources.filter((s: SourceOption) => s.source_type !== "S3")
          : []
        setSources(list)
        const best = list.find((s) => s.pgvector_available && s.read_only_verified) || list.find((s) => s.pgvector_available) || list[0]
        if (best) setSelectedSourceId(best.source_id)
      })
      .catch(() => {})
  }, [])

  async function runQuery() {
    if (!query.trim()) return
    setLoading(true)
    setError(null)
    try {
      const params = new URLSearchParams({ q: query.trim(), limit: "5" })
      if (customerId.trim()) params.set("customer_id", customerId.trim())
      if (selectedSourceId) params.set("source_id", selectedSourceId)
      const res = await fetch(`/api/rag/query?${params.toString()}`, { cache: "no-store" })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        setError(data.detail || `Query returned HTTP ${res.status}. Ensure rag_embeddings is seeded on your pgvector source.`)
        setMatches([])
      } else {
        setMatches(Array.isArray(data.matches) ? data.matches : [])
      }
      setSearched(true)
    } catch {
      setError("Unable to reach the LETHEXA RAG service.")
    } finally {
      setLoading(false)
    }
  }

  async function runCanaryProbe() {
    const cid = Number(customerId)
    if (!cid || cid < 1) {
      setError("Enter a valid numeric Customer ID (e.g. 1) to run a canary probe.")
      return
    }
    setProbing(true)
    setError(null)
    try {
      const res = await fetch("/api/rag/probe", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          customer_id: cid,
          subject_token: query.trim() || `customer:${cid}`,
          source_id: selectedSourceId || undefined,
        }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        setError(data.detail || `Canary probe failed (HTTP ${res.status})`)
        setProbeResult(null)
      } else {
        setProbeResult(data as ProbeResult)
      }
    } catch {
      setError("Unable to reach the canary probe service.")
    } finally {
      setProbing(false)
    }
  }

  async function eraseVectors() {
    const cid = Number(customerId)
    if (!cid || cid < 1) {
      setError("Enter a valid numeric Customer ID (e.g. 1) to erase vectors.")
      return
    }
    if (!confirmErase) {
      setError("Check the confirmation box before running atomic vector erasure.")
      return
    }
    setErasing(true)
    setError(null)
    setEraseSummary(null)
    try {
      const res = await fetch("/api/rag/probe", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "erase",
          customer_id: cid,
          subject_token: query.trim() || `customer:${cid}`,
          source_id: selectedSourceId || undefined,
          executor_username: execUser.trim() || undefined,
          executor_password: execPassword || undefined,
          confirm_erase: true,
        }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        setError(data.detail || `Vector erasure failed (HTTP ${res.status})`)
      } else {
        setExecPassword("")
        setConfirmErase(false)
        const del = data.deleted || {}
        setEraseSummary(
          `Erased ${del.rag_embeddings_deleted ?? 0} embedding(s) and ${del.rag_chunks_deleted ?? 0} chunk(s) atomically for Customer #${cid}.`
        )
        if (data.probe) setProbeResult(data.probe as ProbeResult)
        setMatches([])
        setSearched(true)
      }
    } catch {
      setError("Unable to reach the RAG erase service.")
    } finally {
      setErasing(false)
    }
  }

  async function copySeedSql() {
    setSeedMessage(null)
    const res = await fetch("/api/rag/probe", { method: "GET", cache: "no-store" })
    const data = await res.json().catch(() => ({}))
    if (!res.ok || !data.sql) {
      setError(data.detail || "Unable to generate seed SQL.")
      return
    }
    await navigator.clipboard.writeText(data.sql)
    setSeedMessage("Copied Supabase pgvector setup + 3-customer seed SQL to clipboard! Paste it into Supabase → SQL Editor and click Run.")
  }

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">AI / RAG GOVERNANCE</div>
          <h1>Verifiable AI/RAG Erasure (pgvector)</h1>
          <p>
            Query synthetic vector chunks on Supabase/pgvector and run post-deletion canary probes to confirm zero residual hits.
          </p>
        </div>
        <button className="button button-outline" onClick={() => void copySeedSql()}>
          <Copy size={14} /> Copy Seed SQL
        </button>
      </div>

      <div className="notice">
        <ShieldCheck size={16} />
        <span>
          Retrieval-based verification confirms metadata &amp; cosine k-NN similarity checks on configured{" "}
          <strong>pgvector</strong> indexes only — it does not constitute LLM model weight unlearning.
        </span>
      </div>

      {seedMessage && (
        <div className="notice">
          <CheckCircle2 size={15} />
          <span>{seedMessage}</span>
        </div>
      )}

      <section className="panel" style={{ padding: "0 16px 16px", marginBottom: 14 }}>
        <div className="panel-head" style={{ paddingLeft: 0, paddingRight: 0 }}>
          <div>
            <h2>Semantic &amp; Metadata Canary Query</h2>
            <p>Select your pgvector-enabled source (e.g., Supabase) to search embeddings or run a QA-09 canary probe.</p>
          </div>
          <Sparkles size={18} />
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "1.2fr 1.2fr 130px auto auto", gap: 10, alignItems: "end" }}>
          <label className="form-label" style={{ margin: 0 }}>
            pgvector Source
            <select value={selectedSourceId} onChange={(e) => setSelectedSourceId(e.target.value)}>
              <option value="">Default (.env source)</option>
              {sources.map((s) => (
                <option key={s.source_id} value={s.source_id}>
                  {s.name} — {s.pgvector_available ? "pgvector ✓" : "no pgvector"}
                </option>
              ))}
            </select>
          </label>
          <label className="form-label" style={{ margin: 0 }}>
            Search query / subject identifier
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="e.g. arjun.rao1@example.net"
            />
          </label>
          <label className="form-label" style={{ margin: 0 }}>
            Customer ID
            <input
              type="number"
              value={customerId}
              onChange={(e) => setCustomerId(e.target.value)}
              placeholder="1"
            />
          </label>
          <button
            className="button button-primary"
            onClick={() => void runQuery()}
            disabled={loading}
            style={{ height: 35 }}
          >
            <Search size={14} />
            {loading ? "Querying…" : "Run RAG Query"}
          </button>
          <button
            className="button button-outline"
            onClick={() => void runCanaryProbe()}
            disabled={probing}
            style={{ height: 35 }}
          >
            <ShieldCheck size={14} />
            {probing ? "Probing…" : "Canary Probe"}
          </button>
        </div>

        {error && (
          <div className="notice amber-notice" style={{ marginLeft: 0, marginRight: 0, marginTop: 14 }}>
            <AlertTriangle size={15} />
            <span>{error}</span>
          </div>
        )}
      </section>

      {probeResult && (
        <section className="panel" style={{ padding: 15, marginBottom: 14 }}>
          <div className="panel-head" style={{ padding: "0 0 10px" }}>
            <div>
              <h2>QA-09 Canary Probe Proof — Customer #{probeResult.customer_id}</h2>
              <p>Logged to SHA-256 audit chain at {probeResult.probe_timestamp.replace("T", " ").slice(0, 19)} UTC</p>
            </div>
            <span className={`badge ${probeResult.verified_erased ? "badge-green" : "badge-amber"}`}>
              <i />
              {probeResult.verified_erased ? "VERIFIED ERASED (0 HITS)" : "RESIDUAL DATA FOUND"}
            </span>
          </div>
          <div className="stat-grid" style={{ marginBottom: 8 }}>
            <div className="stat-card" style={{ minHeight: 74, padding: 12 }}>
              <div className="stat-label">Metadata Hits</div>
              <div className="stat-value">{probeResult.metadata_hits}</div>
            </div>
            <div className="stat-card" style={{ minHeight: 74, padding: 12 }}>
              <div className="stat-label">Chunk Hits</div>
              <div className="stat-value">{probeResult.chunk_hits}</div>
            </div>
            <div className="stat-card" style={{ minHeight: 74, padding: 12 }}>
              <div className="stat-label">k-NN Hits (≥75%)</div>
              <div className="stat-value">{probeResult.knn_hits}</div>
            </div>
            <div className="stat-card" style={{ minHeight: 74, padding: 12 }}>
              <div className="stat-label">Query Vector Hash</div>
              <div className="code-name" style={{ marginTop: 6 }}>{probeResult.query_vector_hash.slice(0, 16)}…</div>
            </div>
          </div>
          <p style={{ fontSize: 9.5, color: "#64748b", margin: 0 }}>{probeResult.disclaimer}</p>
        </section>
      )}

      <section className="panel" style={{ marginBottom: 18 }}>
        <div className="panel-head">
          <div>
            <h2>Atomic Vector Erase (FR-13)</h2>
            <p>
              Delete <code>rag_embeddings</code> and <code>rag_document_chunks</code> for Customer #{customerId || "?"} in one transaction, then immediately re-run the QA-09 canary probe. Scoped executor credentials are used in memory only and never stored.
            </p>
          </div>
          <span className="badge badge-amber"><i />ADMIN / REVIEWER</span>
        </div>
        <div style={{ padding: "8px 16px 16px", display: "grid", gridTemplateColumns: "1fr 1fr auto", gap: 10, alignItems: "end" }}>
          <label className="form-label" style={{ margin: 0 }}>
            Executor Username (optional for local .env)
            <input
              type="text"
              placeholder="lethexa_executor.<project-ref>"
              value={execUser}
              onChange={(e) => setExecUser(e.target.value)}
            />
          </label>
          <label className="form-label" style={{ margin: 0 }}>
            Executor Password (in-memory only)
            <input
              type="password"
              placeholder="••••••••"
              value={execPassword}
              onChange={(e) => setExecPassword(e.target.value)}
            />
          </label>
          <button
            className="button button-danger"
            style={{ height: 35 }}
            onClick={eraseVectors}
            disabled={erasing || !confirmErase}
          >
            <Trash2 size={14} />
            {erasing ? "Erasing…" : "Erase & Verify"}
          </button>
        </div>
        <div style={{ padding: "0 16px 14px", display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
          <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: "#334155", cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={confirmErase}
              onChange={(e) => setConfirmErase(e.target.checked)}
            />
            I confirm permanent deletion of RAG vectors for Customer #{customerId || "?"}
          </label>
          {eraseSummary && (
            <span style={{ fontSize: 12, color: "#15803d", fontWeight: 600 }}>{eraseSummary}</span>
          )}
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>Retrieved Vector Chunks</h2>
            <p>
              {searched
                ? `${matches.length} matching chunk(s) returned from rag_embeddings.`
                : "Run a query above to inspect synthetic RAG knowledge base matches."}
            </p>
          </div>
          {searched && !error && (
            <span className={`badge ${matches.length === 0 ? "badge-green" : "badge-blue"}`}>
              <i />
              {matches.length === 0 ? "0 Residual Hits" : `${matches.length} Matches`}
            </span>
          )}
        </div>

        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>CHUNK ID</th>
                <th>CUSTOMER ID</th>
                <th>SOURCE</th>
                <th>SIMILARITY</th>
                <th>CONTENT PREVIEW</th>
              </tr>
            </thead>
            <tbody>
              {matches.length === 0 ? (
                <tr>
                  <td colSpan={5} className="empty-state">
                    {searched && !error ? (
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 6, color: "#1b8053" }}>
                        <CheckCircle2 size={15} /> No residual vector hits found for this query.
                      </span>
                    ) : (
                      "No query results yet."
                    )}
                  </td>
                </tr>
              ) : (
                matches.map((m) => {
                  const pct = Math.max(0, Math.min(100, Math.round(m.similarity * 100)))
                  return (
                    <tr key={m.id}>
                      <td><strong>#{m.chunk_id}</strong></td>
                      <td>{m.customer_id}</td>
                      <td><span className="badge badge-blue"><i />{m.source_type}</span></td>
                      <td>
                        <div className="confidence">
                          <div className="confidence-track"><i style={{ width: `${pct}%` }} /></div>
                          <span>{pct}%</span>
                        </div>
                      </td>
                      <td style={{ whiteSpace: "normal", maxWidth: 460 }}>{m.chunk_text}</td>
                    </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </div>
      </section>
    </>
  )
}
