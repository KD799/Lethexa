"use client"

import { useCallback, useEffect, useState } from "react"
import { Building2, Check, CreditCard, ShieldAlert, ShieldCheck, Trash2, UserPlus, Users } from "lucide-react"

type Plan = {
  plan_code: string
  name: string
  price_monthly_inr: number
  price_annual_inr: number
  credits: number
  max_connectors: number
  rag_canary_probes: boolean
  features: string[]
}

type Member = {
  user_id: string
  email: string
  is_active?: boolean
  role: "ADMIN" | "REVIEWER" | "OPERATOR" | "VIEWER"
  invited_by?: string
}

type Org = {
  org_id: string
  name: string
  slug: string
  domain: string
  region: string
  plan_code: string
  subscription_status: string
  credits_allocated: number
  credits_used: number
  my_role?: string
}

export function OrgBillingRbacPanel() {
  const [tab, setTab] = useState<"org" | "billing" | "rbac">("org")
  const [plans, setPlans] = useState<Plan[]>([])
  const [rolePerms, setRolePerms] = useState<Record<string, string[]>>({})
  const [org, setOrg] = useState<Org | null>(null)
  const [members, setMembers] = useState<Member[]>([])
  const [billingCycle, setBillingCycle] = useState<"monthly" | "annual">("monthly")
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const [onboardForm, setOnboardForm] = useState({
    org_name: "",
    domain: "",
    region: "India (ap-south-1)",
    admin_email: "",
    admin_password: "",
  })
  const [memberForm, setMemberForm] = useState({ email: "", password: "", role: "OPERATOR" })

  const loadData = useCallback(async () => {
    setError(null)
    try {
      const plansRes = await fetch("/api/organizations?path=plans", { cache: "no-store" })
      const plansBody = await plansRes.json().catch(() => ({}))
      if (plansRes.ok) {
        setPlans(Array.isArray(plansBody.plans) ? plansBody.plans : [])
        setRolePerms(plansBody.role_permissions || {})
      }

      const meRes = await fetch("/api/organizations", { cache: "no-store" })
      const meBody = await meRes.json().catch(() => ({}))
      if (meRes.ok) {
        setOrg(meBody.organization || null)
        setMembers(Array.isArray(meBody.members) ? meBody.members : [])
      } else if (meRes.status !== 401) {
        setError(meBody.detail || null)
      }
    } catch {
      setError("Unable to reach the LETHEXA organizations service.")
    }
  }, [])

  useEffect(() => {
    void loadData()
  }, [loadData])

  async function handleOnboard(e: React.FormEvent) {
    e.preventDefault()
    setMessage(null)
    setError(null)
    const res = await fetch("/api/organizations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "onboard", ...onboardForm }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) setError(data.detail || `Onboarding failed (HTTP ${res.status})`)
    else {
      setMessage(`Organization "${data.organization?.name}" created and admin signed in.`)
      await loadData()
    }
  }

  async function handleSubscribe(plan_code: string) {
    setMessage(null)
    setError(null)
    const res = await fetch("/api/organizations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "subscribe", plan_code, billing_cycle: billingCycle }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) setError(data.detail || `Subscription failed (HTTP ${res.status})`)
    else {
      setMessage(`${data.message} (Ref: ${data.subscription?.payment_ref})`)
      await loadData()
    }
  }

  async function handleAddMember(e: React.FormEvent) {
    e.preventDefault()
    setMessage(null)
    setError(null)
    const res = await fetch("/api/organizations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "member", ...memberForm }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) setError(data.detail || `Invite failed (HTTP ${res.status})`)
    else {
      setMessage(data.message || "Member added.")
      setMemberForm({ email: "", password: "", role: "OPERATOR" })
      await loadData()
    }
  }

  async function handleRoleChange(user_id: string, role: string) {
    setMessage(null)
    setError(null)
    const res = await fetch("/api/organizations", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id, role }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) setError(data.detail || `Role update failed (HTTP ${res.status})`)
    else {
      setMessage("RBAC role updated.")
      await loadData()
    }
  }

  async function handleToggleStatus(user_id: string, nextActive: boolean) {
    setMessage(null)
    setError(null)
    const res = await fetch("/api/organizations", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "status", user_id, is_active: nextActive }),
    })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) setError(data.detail || `Status update failed (HTTP ${res.status})`)
    else {
      setMessage(data.message || "Member status updated.")
      await loadData()
    }
  }

  async function handleRemoveMember(user_id: string) {
    setMessage(null)
    setError(null)
    const res = await fetch(`/api/organizations?user_id=${encodeURIComponent(user_id)}`, { method: "DELETE" })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) setError(data.detail || `Remove failed (HTTP ${res.status})`)
    else {
      setMessage("Member removed from organization.")
      await loadData()
    }
  }

  return (
    <>
      <div className="page-heading">
        <div>
          <div className="eyebrow">ADMINISTRATION</div>
          <h1>Organization, Billing &amp; RBAC</h1>
          <p>Onboard customer organizations, manage subscriptions, and enforce role-based access control.</p>
        </div>
        <div style={{ display: "flex", gap: 6 }}>
          <button className={`button ${tab === "org" ? "button-primary" : "button-outline"} button-small`} onClick={() => setTab("org")}>
            <Building2 size={13} /> Organization
          </button>
          <button className={`button ${tab === "billing" ? "button-primary" : "button-outline"} button-small`} onClick={() => setTab("billing")}>
            <CreditCard size={13} /> Subscriptions
          </button>
          <button className={`button ${tab === "rbac" ? "button-primary" : "button-outline"} button-small`} onClick={() => setTab("rbac")}>
            <Users size={13} /> Team &amp; RBAC
          </button>
        </div>
      </div>

      {message && <div className="notice"><ShieldCheck size={15} /><span>{message}</span></div>}
      {error && <div className="notice amber-notice" style={{ marginLeft: 0, marginRight: 0 }}><ShieldAlert size={15} /><span>{error}</span></div>}

      {tab === "org" && (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14 }}>
          <section className="panel" style={{ padding: 16 }}>
            <div className="panel-head" style={{ padding: "0 0 12px" }}>
              <div>
                <h2>Current Organization</h2>
                <p>Tenant profile stored in lethexa_app.organizations</p>
              </div>
              <Building2 size={18} />
            </div>
            {org ? (
              <div style={{ display: "grid", gap: 10, fontSize: 11 }}>
                <div><strong>Name:</strong> {org.name}</div>
                <div><strong>Domain:</strong> {org.domain || "—"}</div>
                <div><strong>Region:</strong> {org.region}</div>
                <div><strong>Plan:</strong> <span className="badge badge-blue"><i />{org.plan_code.toUpperCase()} ({org.subscription_status})</span></div>
                <div><strong>Discovery Credits:</strong> {org.credits_used.toLocaleString()} / {org.credits_allocated.toLocaleString()}</div>
                <div><strong>Your RBAC Role:</strong> {org.my_role || "ADMIN"}</div>
              </div>
            ) : (
              <p style={{ fontSize: 11, color: "#64748b" }}>
                No organization linked to your session yet. Create one using the onboarding form.
              </p>
            )}
          </section>

          <form onSubmit={handleOnboard} className="panel" style={{ padding: 16 }}>
            <div className="panel-head" style={{ padding: "0 0 10px" }}>
              <div>
                <h2>Create Customer Organization &amp; Admin</h2>
                <p>Provisions tenant, first ADMIN user, and Starter trial atomically.</p>
              </div>
            </div>
            <div style={{ display: "grid", gap: 8 }}>
              <label className="form-label" style={{ margin: 0 }}>Organization Name<input required value={onboardForm.org_name} onChange={(e) => setOnboardForm({ ...onboardForm, org_name: e.target.value })} placeholder="Acme Fintech Pvt Ltd" /></label>
              <label className="form-label" style={{ margin: 0 }}>Domain<input value={onboardForm.domain} onChange={(e) => setOnboardForm({ ...onboardForm, domain: e.target.value })} placeholder="acmefintech.in" /></label>
              <label className="form-label" style={{ margin: 0 }}>Admin Email<input required type="email" value={onboardForm.admin_email} onChange={(e) => setOnboardForm({ ...onboardForm, admin_email: e.target.value })} placeholder="dpo@acmefintech.in" /></label>
              <label className="form-label" style={{ margin: 0 }}>Admin Password<input required type="password" minLength={8} value={onboardForm.admin_password} onChange={(e) => setOnboardForm({ ...onboardForm, admin_password: e.target.value })} placeholder="Minimum 8 characters" /></label>
              <button type="submit" className="button button-primary full">Create Organization &amp; Admin</button>
            </div>
          </form>
        </div>
      )}

      {tab === "billing" && (
        <>
          <div style={{ display: "flex", gap: 8, marginBottom: 14 }}>
            <button className={`button ${billingCycle === "monthly" ? "button-primary" : "button-outline"} button-small`} onClick={() => setBillingCycle("monthly")}>Monthly Billing</button>
            <button className={`button ${billingCycle === "annual" ? "button-primary" : "button-outline"} button-small`} onClick={() => setBillingCycle("annual")}>Annual Billing (2 months free)</button>
          </div>
          <div className="upgrade-plan-grid">
            {plans.map((p) => {
              const price = billingCycle === "annual" ? p.price_annual_inr : p.price_monthly_inr
              const isCurrent = org?.plan_code === p.plan_code
              return (
                <article key={p.plan_code} className={`upgrade-plan-card ${isCurrent ? "upgrade-plan-current" : ""}`}>
                  <div className="upgrade-plan-title">
                    <h3>{p.name}</h3>
                    {isCurrent && <span className="badge badge-blue"><i />Current</span>}
                  </div>
                  <div className="upgrade-credit-count">
                    {price === 0 ? "Free" : `₹${price.toLocaleString("en-IN")}`}
                    <span> / {billingCycle === "annual" ? "year" : "month"}</span>
                  </div>
                  <ul>
                    {p.features.map((f) => (
                      <li key={f}><Check size={13} />{f}</li>
                    ))}
                  </ul>
                  <button
                    className={`button ${isCurrent ? "button-outline" : "button-primary"}`}
                    disabled={isCurrent}
                    onClick={() => void handleSubscribe(p.plan_code)}
                  >
                    {isCurrent ? "Active Plan" : `Subscribe to ${p.name}`}
                  </button>
                </article>
              )
            })}
          </div>
        </>
      )}

      {tab === "rbac" && (
        <>
          <form onSubmit={handleAddMember} className="panel" style={{ padding: 15, marginBottom: 14 }}>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 160px auto", gap: 10, alignItems: "end" }}>
              <label className="form-label" style={{ margin: 0 }}>Member Email<input required type="email" value={memberForm.email} onChange={(e) => setMemberForm({ ...memberForm, email: e.target.value })} placeholder="reviewer@company.in" /></label>
              <label className="form-label" style={{ margin: 0 }}>Temporary Password<input required type="password" minLength={8} value={memberForm.password} onChange={(e) => setMemberForm({ ...memberForm, password: e.target.value })} placeholder="Min 8 chars" /></label>
              <label className="form-label" style={{ margin: 0 }}>RBAC Role
                <select value={memberForm.role} onChange={(e) => setMemberForm({ ...memberForm, role: e.target.value })}>
                  <option value="ADMIN">ADMIN</option>
                  <option value="REVIEWER">REVIEWER</option>
                  <option value="OPERATOR">OPERATOR</option>
                  <option value="VIEWER">VIEWER</option>
                </select>
              </label>
              <button type="submit" className="button button-primary" style={{ height: 35 }}><UserPlus size={14} /> Add Member</button>
            </div>
          </form>

          <section className="panel" style={{ marginBottom: 14 }}>
            <div className="panel-head">
              <div>
                <h2>Organization Members ({members.length})</h2>
                <p>Four-Eyes enforcement requires separate users for DSR creation/verification and approval.</p>
              </div>
            </div>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr><th>EMAIL</th><th>ROLE</th><th>STATUS</th><th>PERMISSIONS</th><th>ACTIONS</th></tr>
                </thead>
                <tbody>
                  {members.length === 0 ? (
                    <tr><td colSpan={5} className="empty-state">No organization members yet.</td></tr>
                  ) : (
                    members.map((m) => (
                      <tr key={m.user_id}>
                        <td><strong>{m.email}</strong></td>
                        <td>
                          <select
                            className="select-chip"
                            value={m.role}
                            onChange={(e) => void handleRoleChange(m.user_id, e.target.value)}
                          >
                            <option value="ADMIN">ADMIN</option>
                            <option value="REVIEWER">REVIEWER</option>
                            <option value="OPERATOR">OPERATOR</option>
                            <option value="VIEWER">VIEWER</option>
                          </select>
                        </td>
                        <td>
                          <span className={`badge ${m.is_active === false ? "badge-rose" : "badge-green"}`}>
                            <i />{m.is_active === false ? "Suspended" : "Active"}
                          </span>
                        </td>
                        <td style={{ fontSize: 9.5, color: "#64748b" }}>{(rolePerms[m.role] || []).join(", ")}</td>
                        <td>
                          <div style={{ display: "flex", gap: 6 }}>
                            <button
                              className="button button-outline button-small"
                              onClick={() => void handleToggleStatus(m.user_id, m.is_active === false)}
                            >
                              {m.is_active === false ? "Reactivate" : "Suspend"}
                            </button>
                            <button className="button button-outline button-small" onClick={() => void handleRemoveMember(m.user_id)}>
                              <Trash2 size={12} /> Remove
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
      )}
    </>
  )
}
