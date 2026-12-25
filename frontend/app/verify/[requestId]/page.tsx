"use client"

import { useParams } from "next/navigation"
import { useState } from "react"
import { CheckCircle2, LockKeyhole, ShieldCheck } from "lucide-react"

export default function CustomerVerifyPage() {
  const params = useParams<{ requestId: string }>()
  const requestId = String(params?.requestId || "")
  const [code, setCode] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [verified, setVerified] = useState(false)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (code.length !== 6) return
    setBusy(true)
    setError(null)
    try {
      const res = await fetch(`/api/verification/${encodeURIComponent(requestId)}/public`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code }),
      })
      const data = await res.json().catch(() => ({}))
      if (!res.ok) {
        setError(data.detail || "Invalid or expired verification code.")
      } else {
        setVerified(true)
      }
    } catch {
      setError("Unable to reach the verification service. Please try again.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <main
      style={{
        minHeight: "100vh",
        display: "grid",
        placeItems: "center",
        padding: 24,
        background: "#F8FAFC",
      }}
    >
      <section
        style={{
          width: "min(440px, 100%)",
          background: "#FFFFFF",
          border: "1px solid #E2E8F0",
          borderRadius: 12,
          padding: 28,
          boxShadow: "0 4px 20px rgba(15, 23, 42, 0.06)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 18 }}>
          <img
            src="/lethexa-logo.png"
            alt="LETHEXA"
            width={32}
            height={32}
            style={{ borderRadius: 7 }}
          />
          <strong style={{ fontSize: 16, letterSpacing: "0.08em", color: "#0F172A" }}>
            LETHEXA
          </strong>
        </div>

        {verified ? (
          <div style={{ textAlign: "center", padding: "12px 0" }}>
            <CheckCircle2 size={44} color="#15803D" style={{ margin: "0 auto 12px" }} />
            <h1 style={{ fontSize: 20, margin: "0 0 8px", color: "#0F172A" }}>
              Identity Verified
            </h1>
            <p style={{ fontSize: 13, color: "#475569", lineHeight: 1.6, margin: 0 }}>
              Thank you. Your Data Subject Request{" "}
              <code style={{ fontWeight: 600 }}>{requestId.slice(0, 8)}…</code> has been
              verified and moved forward for privacy review and approval. You may safely close this page.
            </p>
          </div>
        ) : (
          <form onSubmit={handleSubmit}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
              <ShieldCheck size={20} color="#2563EB" />
              <h1 style={{ fontSize: 19, margin: 0, color: "#0F172A" }}>
                Verify Your Data Request
              </h1>
            </div>
            <p style={{ fontSize: 12.5, color: "#475569", lineHeight: 1.6, margin: "0 0 16px" }}>
              Enter the 6-digit verification code sent to your email or phone to confirm this
              privacy request belongs to you.
            </p>

            <div
              style={{
                background: "#EFF6FF",
                border: "1px solid #BFDBFE",
                borderRadius: 8,
                padding: "9px 12px",
                marginBottom: 16,
                fontSize: 11.5,
                color: "#1E3A8A",
              }}
            >
              Request ID: <code style={{ fontWeight: 600 }}>{requestId.slice(0, 12)}…</code>
            </div>

            <label className="form-label" style={{ margin: "0 0 14px" }}>
              6-digit verification code
              <input
                autoFocus
                inputMode="numeric"
                maxLength={6}
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                placeholder="000000"
                style={{
                  height: 46,
                  fontSize: 22,
                  letterSpacing: "0.35em",
                  textAlign: "center",
                  fontFamily: "var(--font-jetbrains-mono), monospace",
                  fontWeight: 600,
                }}
              />
            </label>

            {error && (
              <div className="notice amber-notice" style={{ margin: "0 0 14px" }} role="alert">
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              className="button button-primary"
              style={{ width: "100%", height: 40 }}
              disabled={code.length !== 6 || busy}
            >
              {busy ? "Verifying…" : "Verify My Identity"}
            </button>

            <p
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                gap: 6,
                fontSize: 10.5,
                color: "#64748B",
                marginTop: 16,
                marginBottom: 0,
              }}
            >
              <LockKeyhole size={12} /> Code expires in 5 minutes · Zero raw PII displayed
            </p>
          </form>
        )}
      </section>
    </main>
  )
}
