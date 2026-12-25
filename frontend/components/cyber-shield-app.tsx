"use client"

import { useEffect, useMemo, useRef, useState } from "react"
import { EvidenceReport } from "@/components/evidence-report"
import { RagVerificationPanel } from "@/components/rag-verification"
import { ComplianceCenter } from "@/components/compliance-center"
import { AuditLogPanel } from "@/components/audit-log-panel"
import { DsrRequestsPanel } from "@/components/dsr-requests-panel"
import { OrgBillingRbacPanel } from "@/components/org-billing-rbac"
import { DataSourcesPanel } from "@/components/data-sources-panel"
import { Area, AreaChart, CartesianGrid, Cell as PieCell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { Activity, ArrowDownRight, ArrowLeft, ArrowUpRight, Bell, Check, ChevronDown, ChevronLeft, ChevronRight, CircleHelp, Clock3, Cloud, Database, Download, Eye, EyeOff, FileCheck2, FileClock, FileSearch, Fingerprint, Globe2, LayoutDashboard, ListFilter, LockKeyhole, LogOut, Menu, MoreHorizontal, Plus, Search, Settings, Shield, UserRound, Building2, LifeBuoy, ShieldCheck, SlidersHorizontal, Sparkles, X, Zap } from "lucide-react"

type Section = "Overview" | "Data Sources" | "PII discovery" | "Data map" | "DSR requests" | "AI / RAG" | "Compliance" | "Audit log" | "Evidence reports" | "Org & Billing" | "Settings"
const navigation: { label: Section; icon: typeof LayoutDashboard; group: string }[] = [
  { label: "Overview", icon: LayoutDashboard, group: "WORKSPACE" },
  { label: "Data Sources", icon: Database, group: "WORKSPACE" },
  { label: "PII discovery", icon: FileSearch, group: "WORKSPACE" },
  { label: "Data map", icon: Globe2, group: "WORKSPACE" },
  { label: "DSR requests", icon: FileClock, group: "PRIVACY OPERATIONS" },
  { label: "AI / RAG", icon: Sparkles, group: "PRIVACY OPERATIONS" },
  { label: "Compliance", icon: ShieldCheck, group: "PRIVACY OPERATIONS" },
  { label: "Audit log", icon: Activity, group: "PRIVACY OPERATIONS" },
  { label: "Evidence reports", icon: FileCheck2, group: "PRIVACY OPERATIONS" },
  { label: "Org & Billing", icon: Building2, group: "ADMINISTRATION" },
  { label: "Settings", icon: Settings, group: "ADMINISTRATION" },
]
const findings = [
  { source: "Production · PostgreSQL", db: "customer_prod", table: "customers", column: "email_address", category: "Email", confidence: 99, reason: "Column name and format match" },
  { source: "Production · PostgreSQL", db: "customer_prod", table: "user_profiles", column: "phone_number", category: "Phone", confidence: 97, reason: "Phone pattern detected" },
  { source: "Analytics · Snowflake", db: "warehouse", table: "dim_users", column: "full_name", category: "Name", confidence: 96, reason: "Common personal name field" },
  { source: "Production · PostgreSQL", db: "customer_prod", table: "shipping_addresses", column: "street_line_1", category: "Address", confidence: 94, reason: "Address schema and values" },
  { source: "Analytics · Snowflake", db: "warehouse", table: "dim_users", column: "tax_id", category: "PAN", confidence: 92, reason: "Identifier format matched" },
  { source: "Backup · Amazon S3", db: "data-lake", table: "exports_2025", column: "identity_ref", category: "Aadhaar-style ID", confidence: 50, reason: "Sensitive identifier pattern" },
  { source: "Production · PostgreSQL", db: "billing", table: "payment_methods", column: "card_token", category: "Payment details", confidence: 99, reason: "Payment field classification" },
  { source: "Analytics · Snowflake", db: "warehouse", table: "marketing_contacts", column: "email", category: "Email", confidence: 98, reason: "Column name and format match" },
]
type Request = { id: string; identifier: string; type: "Access" | "Delete"; date: string; verification: string; status: string }
const seedRequests: Request[] = [
  { id: "DSR-2025-0842", identifier: "j••••@example.com", type: "Delete", date: "Oct 24, 2025", verification: "Verified", status: "Awaiting approval" },
  { id: "DSR-2025-0841", identifier: "m••••@example.com", type: "Access", date: "Oct 23, 2025", verification: "Verified", status: "In progress" },
  { id: "DSR-2025-0840", identifier: "•••-•••-1842", type: "Delete", date: "Oct 22, 2025", verification: "Pending", status: "Verification" },
  { id: "DSR-2025-0839", identifier: "a••••@example.com", type: "Access", date: "Oct 21, 2025", verification: "Verified", status: "Completed" },
  { id: "DSR-2025-0838", identifier: "r••••@example.com", type: "Delete", date: "Oct 20, 2025", verification: "Verified", status: "Awaiting approval" },
]
const activityData = [{ day: "Mon", findings: 290 }, { day: "Tue", findings: 380 }, { day: "Wed", findings: 330 }, { day: "Thu", findings: 520 }, { day: "Fri", findings: 410 }, { day: "Sat", findings: 620 }, { day: "Sun", findings: 570 }]
const categoryData = [{ name: "Contact", value: 38, color: "#3478f6" }, { name: "Identity", value: 26, color: "#54c5c0" }, { name: "Financial", value: 17, color: "#8768f6" }, { name: "Location", value: 19, color: "#f3aa52" }]
const cn = (...v: (string | false | undefined)[]) => v.filter(Boolean).join(" ")

function Brand() {
  return (
    <div className="brand">
      <span className="brand-wordmark">LETHEXA</span>
    </div>
  )
}
function Badge({ children, tone = "blue" }: { children: React.ReactNode; tone?: string }) { return <span className={`badge badge-${tone}`}><i />{children}</span> }
function PageHeading({ eyebrow, title, description, action }: { eyebrow: string; title: string; description: string; action?: React.ReactNode }) {
  return <div className="page-heading"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{description}</p></div>{action}</div>
}
function Panel({ title, subtitle, action, children, className = "" }: { title: string; subtitle?: string; action?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return <section className={`panel ${className}`}><div className="panel-head"><div><h2>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>{action}</div>{children}</section>
}
function EmptyBanner({ children }: { children: string }) { return <div className="notice"><ShieldCheck size={16} />{children}</div> }

function Overview({
  setSection,
  requests,
  isAuthenticated,
  userName,
}: {
  setSection: (s: Section) => void
  requests: Request[]
  isAuthenticated: boolean
  userName: string
}) {
  const [liveSources, setLiveSources] = useState<Array<{ source_id: string; name: string; source_type: string; read_only_verified: boolean }>>([])
  const [liveRuns, setLiveRuns] = useState<Array<{ scan_id: string; source_name: string; source_type: string; tables_scanned: number; findings_count: number; flagged_columns_count: number; created_at: string }>>([])
  const [liveRequests, setLiveRequests] = useState<Array<{ request_id?: string; id?: string; full_name?: string; email?: string; request_type?: string; status?: string }>>([])
  const [loadedLive, setLoadedLive] = useState(false)

  useEffect(() => {
    if (!isAuthenticated) {
      setLoadedLive(false)
      return
    }
    let active = true
    async function loadOverview() {
      const [srcRes, runsRes, reqRes] = await Promise.all([
        fetch("/api/sources", { cache: "no-store" }).catch(() => null),
        fetch("/api/discovery/history?view=runs&limit=10", { cache: "no-store" }).catch(() => null),
        fetch("/api/requests", { cache: "no-store" }).catch(() => null),
      ])
      if (!active) return
      if (srcRes && srcRes.ok) {
        const d = await srcRes.json().catch(() => ({}))
        setLiveSources(Array.isArray(d?.sources) ? d.sources : [])
      }
      if (runsRes && runsRes.ok) {
        const d = await runsRes.json().catch(() => ({}))
        setLiveRuns(Array.isArray(d?.runs) ? d.runs : [])
      }
      if (reqRes && reqRes.ok) {
        const d = await reqRes.json().catch(() => ({}))
        const list = Array.isArray(d) ? d : Array.isArray(d?.requests) ? d.requests : Array.isArray(d?.data) ? d.data : []
        setLiveRequests(list)
      }
      setLoadedLive(true)
    }
    void loadOverview()
    return () => { active = false }
  }, [isAuthenticated])

  const useLive = isAuthenticated && loadedLive
  const sourceCount = useLive ? liveSources.length : 8
  const verifiedRoCount = useLive ? liveSources.filter(s => s.read_only_verified).length : 8
  const tablesScanned = useLive ? liveRuns.reduce((sum, r) => sum + Number(r.tables_scanned || 0), 0) : 1284
  const piiFindings = useLive ? liveRuns.reduce((sum, r) => sum + Number(r.findings_count || 0), 0) : 3842
  const pendingDsr = useLive
    ? liveRequests.filter(r => !["completed", "certified", "executed", "rejected"].includes(String(r.status || "").toLowerCase())).length
    : requests.filter(r => r.status !== "Completed").length

  const todayLabel = new Date().toLocaleDateString("en-US", {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
  }).toUpperCase()

  return <><PageHeading eyebrow={useLive ? todayLabel : "MONDAY, OCTOBER 27, 2025"} title={useLive ? `Welcome back, ${userName}` : "Good morning, Alex"} description="Here&apos;s your organization&apos;s privacy posture at a glance." action={<button className="button button-primary" onClick={() => setSection("PII discovery")}><Zap size={15} /> Run a scan</button>} />
    <div className="stat-grid">
      <Stat icon={Database} label="Connected sources" value={String(sourceCount)} delta={useLive ? `${verifiedRoCount} verified read-only` : "2 new this month"} trend="up" iconColor="blue" />
      <Stat icon={Globe2} label="Tables scanned" value={tablesScanned.toLocaleString()} delta={useLive ? `Across ${liveRuns.length} scan run(s)` : "Across 8 data sources"} trend="up" iconColor="teal" />
      <Stat icon={Fingerprint} label="PII findings" value={piiFindings.toLocaleString()} delta={useLive ? "Metadata-only findings" : "124 discovered this week"} trend="up" iconColor="violet" />
      <Stat icon={Clock3} label="Pending requests" value={String(pendingDsr)} delta={useLive ? `${liveRequests.length} total DSRs` : "2 need your attention"} trend={pendingDsr > 0 ? "down" : "up"} iconColor="amber" />
    </div>
    <div className="chart-grid"><Panel title="Discovery activity" subtitle={useLive ? "Recent scan trend across connected sources" : "PII findings across your connected sources"} action={<button className="select-chip">Last 7 days <ChevronDown size={13}/></button>}><div className="chart-wrap"><ResponsiveContainer width="100%" height="100%"><AreaChart data={activityData} margin={{ top: 10, right: 8, bottom: 0, left: -18 }}><defs><linearGradient id="blueFade" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#2563EB" stopOpacity={0.18}/><stop offset="100%" stopColor="#2563EB" stopOpacity={0}/></linearGradient></defs><CartesianGrid stroke="#E2E8F0" vertical={false}/><XAxis dataKey="day" axisLine={false} tickLine={false} tick={{ fill: "#64748B", fontSize: 11 }}/><YAxis axisLine={false} tickLine={false} tick={{ fill: "#64748B", fontSize: 11 }}/><Tooltip contentStyle={{ border: "1px solid #E2E8F0", borderRadius: 8, fontSize: 12 }}/><Area type="monotone" dataKey="findings" stroke="#2563EB" strokeWidth={2.25} fill="url(#blueFade)"/></AreaChart></ResponsiveContainer></div></Panel>
      <Panel title="PII by category" subtitle={`${piiFindings.toLocaleString()} total findings`}><div className="donut-layout"><div className="donut"><ResponsiveContainer width="100%" height="100%"><PieChart><Pie data={categoryData} dataKey="value" nameKey="name" innerRadius={48} outerRadius={65} paddingAngle={4} stroke="none">{categoryData.map((x) => <PieCell key={x.name} fill={x.color}/>)}</Pie><Tooltip/></PieChart></ResponsiveContainer><div className="donut-label"><strong>{piiFindings.toLocaleString()}</strong><span>findings</span></div></div><div className="legend">{categoryData.map(d=><div className="legend-row" key={d.name}><span className="legend-dot" style={{background:d.color}}/>{d.name}<strong>{d.value}%</strong></div>)}</div></div></Panel></div>
    <div className="lower-grid"><Panel title="Recent scan activity" subtitle="Latest scans across your organization" action={<button className="text-link" onClick={()=>setSection("PII discovery")}>View all <ChevronRight size={14}/></button>}><div className="activity-list">{useLive ? (liveRuns.length === 0 ? <div className="empty-state">No scan runs yet — click &quot;Run a scan&quot; to populate your Data Map.</div> : liveRuns.slice(0, 4).map(run => <ActivityRow key={run.scan_id} icon={run.source_type === "S3" ? Cloud : Database} name={run.source_name} detail={`${run.source_type} · ${run.tables_scanned} tables · ${run.flagged_columns_count} flagged`} time={new Date(run.created_at).toLocaleDateString()} status="Completed"/>)) : <><ActivityRow icon={Database} name="customer_prod" detail="PostgreSQL · 46 tables scanned" time="12 min ago" status="Completed"/><ActivityRow icon={Cloud} name="marketing-data-lake" detail="Amazon S3 · 18 objects scanned" time="1 hr ago" status="Completed"/><ActivityRow icon={Database} name="analytics_warehouse" detail="Snowflake · 124 tables scanned" time="3 hrs ago" status="Completed"/></>}</div></Panel>
      <Panel title="Recent DSR requests" subtitle="Keep your privacy workflows moving" action={<button className="text-link" onClick={()=>setSection("DSR requests")}>View all <ChevronRight size={14}/></button>}><div className="request-mini">{useLive ? (liveRequests.length === 0 ? <div className="empty-state">No DSR requests yet.</div> : liveRequests.slice(0, 3).map(r => { const id = String(r.request_id || r.id || ""); const st = String(r.status || "received"); return <button className="mini-row" key={id} onClick={()=>setSection("DSR requests")}><span className="mini-icon"><FileClock size={16}/></span><span className="mini-main"><strong>{r.full_name || id.slice(0, 8)}</strong><small>{r.email || "—"} · {r.request_type || "DSR"}</small></span><Badge tone={st === "located" || st === "received" ? "amber" : st === "executed" || st === "certified" ? "green" : "blue"}>{st}</Badge></button> })) : requests.slice(0,3).map(r=><button className="mini-row" key={r.id} onClick={()=>setSection("DSR requests")}><span className="mini-icon"><FileClock size={16}/></span><span className="mini-main"><strong>{r.id}</strong><small>{r.identifier} · {r.type}</small></span><Badge tone={r.status === "Awaiting approval"?"amber":r.status==="Completed"?"green":"blue"}>{r.status}</Badge></button>)}</div></Panel></div>
  </>
}
function Stat({icon:Icon,label,value,delta,trend,iconColor}:{icon:typeof Database;label:string;value:string;delta:string;trend:string;iconColor:string}) { return <div className="stat-card"><div className={`stat-icon ${iconColor}`}><Icon size={18}/></div><div className="stat-label">{label}</div><div className="stat-value">{value}</div><div className="stat-delta">{trend==="up"?<ArrowUpRight size={13}/>:<ArrowDownRight size={13}/>}<span>{delta}</span></div></div> }
function ActivityRow({icon:Icon,name,detail,time,status}:{icon:typeof Database;name:string;detail:string;time:string;status:string}) { return <div className="activity-row"><div className="row-icon"><Icon size={16}/></div><div className="activity-name"><strong>{name}</strong><small>{detail}</small></div><div className="activity-time">{time}</div><Badge tone="green">{status}</Badge></div> }
function CellElement({children}:{children:React.ReactNode}) { return <td>{children}</td> }


type DatabaseFinding = {
  table: string;
  column: string;
  category: string;
  confidence: number;
  reason: string;
  sample_size: number;
  matched_count: number;
};

type DatabaseScanResult = {
  module: string;
  source_name?: string;
  scan_status: string;
  schema: string;
  read_only_verified: boolean;
  tables_scanned: number;
  columns_scanned: number;
  findings_count: number;
  flagged_columns_count: number;
  sample_size: number;
  duration_seconds: number;
  findings: DatabaseFinding[];
};

function DataMap({
  search,
  setSearch,
  scanResult,
}: {
  search: string;
  setSearch: (s: string) => void;
  scanResult: DatabaseScanResult | null;
}) {
  const [category, setCategory] = useState("All categories");
  const [sort, setSort] = useState("confidence-desc");
  const [activeMenu, setActiveMenu] = useState<string | null>(null);
  const [reviewFinding, setReviewFinding] = useState<DatabaseFinding | null>(null);
  const [reviewStatuses, setReviewStatuses] = useState<Record<string, string>>({});
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [noteDraft, setNoteDraft] = useState("");
  const [reviewLoading, setReviewLoading] = useState(false);
  const [reviewSaving, setReviewSaving] = useState(false);
  const [reviewError, setReviewError] = useState<string | null>(null);

  const sortLabels: Record<string, string> = {
    "confidence-desc": "Confidence · High to Low",
    "confidence-asc": "Confidence · Low to High",
    "category-asc": "PII Category · A to Z",
    "category-desc": "PII Category · Z to A",
    "source-asc": "Data Source · A to Z",
    "source-desc": "Data Source · Z to A",
    "date-desc": "Discovery Date · Newest First",
    "date-asc": "Discovery Date · Oldest First",
    clear: "Clear Sorting",
  };

  const findings = scanResult?.findings ?? [];
  const categories = [...new Set(findings.map(f => f.category))];
  const findingKey = (f: Pick<DatabaseFinding, "table" | "column">) => `${scanResult?.schema ?? "public"}.${f.table}.${f.column}`;

  useEffect(() => {
    if (!scanResult) return;
    let active = true;
    setReviewLoading(true);
    fetch("/api/discovery/finding-reviews", { cache: "no-store" })
      .then(async response => {
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.detail || `Unable to load review records (${response.status}).`);
        return data.reviews ?? [];
      })
      .then((reviews: Array<{ schema_name: string; table_name: string; column_name: string; status: string; reviewer_notes: string }>) => {
        if (!active) return;
        const nextStatuses: Record<string, string> = {};
        const nextNotes: Record<string, string> = {};
        for (const item of reviews) {
          const key = `${item.schema_name}.${item.table_name}.${item.column_name}`;
          nextStatuses[key] = item.status;
          nextNotes[key] = item.reviewer_notes ?? "";
        }
        setReviewStatuses(nextStatuses);
        setReviewNotes(nextNotes);
        setReviewError(null);
      })
      .catch(error => { if (active) setReviewError(error instanceof Error ? error.message : "Unable to load review records."); })
      .finally(() => { if (active) setReviewLoading(false); });
    return () => { active = false; };
  }, [scanResult]);

  const rows = useMemo(() => {
    const today = new Date().toLocaleDateString();
    const sourceLabel = scanResult?.source_name || scanResult?.module || "Connected source";
    const mapped = findings.map((f, index) => ({
      ...f,
      source: sourceLabel,
      db: scanResult?.schema ?? "public",
      confidence: Math.max(0, Math.min(100, Math.round(f.confidence > 1 ? f.confidence : f.confidence * 100))),
      discoveryDate: today,
      originalIndex: index,
    }));

    const filtered = mapped.filter(f =>
      (category === "All categories" || f.category === category) &&
      Object.values(f).some(v => String(v).toLowerCase().includes(search.toLowerCase()))
    );
    const direction = sort.endsWith("desc") ? -1 : 1;

    return filtered.sort((a, b) => {
      let result = 0;
      if (sort.startsWith("confidence")) result = a.confidence - b.confidence;
      else if (sort.startsWith("category")) result = a.category.localeCompare(b.category);
      else if (sort.startsWith("source")) result = a.source.localeCompare(b.source);
      else if (sort.startsWith("date")) result = a.discoveryDate.localeCompare(b.discoveryDate);
      return result === 0 ? a.originalIndex - b.originalIndex : result * direction;
    });
  }, [findings, scanResult?.schema, category, search, sort]);

  const highConfidence = findings.filter(
    f => (f.confidence > 1 ? f.confidence : f.confidence * 100) >= 85
  ).length;

  async function persistFindingReview(f: DatabaseFinding, status: string, notes = reviewNotes[findingKey(f)] ?? "") {
    if (!scanResult) return false;
    setReviewSaving(true);
    setReviewError(null);
    try {
      const response = await fetch("/api/discovery/finding-reviews", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({
          source_name: "configured-postgresql",
          schema_name: scanResult.schema,
          table_name: f.table,
          column_name: f.column,
          category: f.category,
          confidence: f.confidence > 1 ? f.confidence : f.confidence * 100,
          detection_reason: f.reason,
          status,
          reviewer_notes: notes,
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || `Could not save review (${response.status}).`);
      const key = findingKey(f);
      setReviewStatuses(current => ({ ...current, [key]: data.review.status }));
      setReviewNotes(current => ({ ...current, [key]: data.review.reviewer_notes ?? "" }));
      return true;
    } catch (error) {
      setReviewError(error instanceof Error ? error.message : "Could not save the review.");
      return false;
    } finally {
      setReviewSaving(false);
    }
  }

  async function setFindingStatus(f: DatabaseFinding, status: string) {
    const saved = await persistFindingReview(f, status);
    if (saved) setActiveMenu(null);
  }

  function openReview(f: DatabaseFinding) {
    setReviewFinding(f);
    setNoteDraft(reviewNotes[findingKey(f)] ?? "");
    setReviewError(null);
    setActiveMenu(null);
  }

  async function saveReviewNote() {
    if (!reviewFinding) return;
    const saved = await persistFindingReview(reviewFinding, reviewStatuses[findingKey(reviewFinding)] ?? "needs_review", noteDraft.trim());
    if (saved) setReviewFinding(null);
  }

  return <>
    <PageHeading
      eyebrow="DATA INTELLIGENCE"
      title="Data map"
      description="A living inventory of personal data discovered across your organization."
      action={
        <label className="sort-control">
          <SlidersHorizontal size={15}/>
          <select className="select-chip" aria-label="Sort data map" value={sort} onChange={e => setSort(e.target.value)}>
            {Object.entries(sortLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
      }
    />

    <div className="stat-grid compact">
      <Stat icon={Fingerprint} label="Total findings" value={String(scanResult?.findings_count ?? "—")} delta="Actual scan results" trend="up" iconColor="blue"/>
      <Stat icon={Database} label="Data sources" value={scanResult ? "1" : "—"} delta={scanResult ? (scanResult.source_name || scanResult.schema || "Scanned source") : "Not scanned"} trend="up" iconColor="teal"/>
      <Stat icon={Globe2} label="PII categories" value={String(categories.length)} delta="Detected and classified" trend="up" iconColor="violet"/>
      <Stat icon={ShieldCheck} label="High confidence" value={findings.length ? `${Math.round(highConfidence / findings.length * 100)}%` : "—"} delta="Confidence above 85%" trend="up" iconColor="amber"/>
    </div>

    <Panel title="Discovered personal data" subtitle={`${rows.length} classified columns · ${sortLabels[sort]} · ${scanResult ? "Live scan results" : "Awaiting first scan"}`}>
      <div className="table-toolbar">
        <label className="search-box">
          <Search size={15}/>
          <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search findings..." aria-label="Search findings"/>
        </label>
        <select className="select-chip" value={category} onChange={e => setCategory(e.target.value)} aria-label="Filter by category">
          <option>All categories</option>
          {categories.map(c => <option key={c}>{c}</option>)}
        </select>
      </div>

      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>DATA SOURCE</th>
              <th>DATABASE</th>
              <th>TABLE / COLUMN</th>
              <th>PII CATEGORY</th>
              <th>CONFIDENCE</th>
              <th>DETECTION REASON</th>
              <th>DISCOVERED</th>
              <th>REVIEW STATUS</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.map(f => {
              const key = findingKey(f);
              const status = reviewStatuses[key] ?? "Needs review";
              return <tr key={key}>
                <CellElement>
                  <span className="source-cell"><span className="source-dot"><Database size={13}/></span>{f.source}</span>
                </CellElement>
                <CellElement>{f.db}</CellElement>
                <CellElement><strong className="code-name">{f.table}<br/><span>{f.column}</span></strong></CellElement>
                <CellElement><Badge tone={f.category === "Payment details" ? "violet" : "blue"}>{f.category}</Badge></CellElement>
                <CellElement><span className="confidence"><span className="confidence-track"><i style={{width: `${f.confidence}%`}}/></span>{f.confidence}%</span></CellElement>
                <CellElement>{f.reason}</CellElement>
                <CellElement>{f.discoveryDate}</CellElement>
                <CellElement>
                  <Badge tone={status === "confirmed" ? "green" : status === "false_positive" ? "rose" : status === "dismissed" ? "amber" : "blue"}>{status === "needs_review" ? "Needs review" : status === "false_positive" ? "False positive" : status === "confirmed" ? "Confirmed" : status === "dismissed" ? "Dismissed" : status}</Badge>
                </CellElement>
                <CellElement>
                  <div style={{ position: "relative", display: "inline-block" }}>
                    <button type="button" className="icon-button" aria-label={`More actions for ${f.column}`} aria-expanded={activeMenu === key} onClick={() => setActiveMenu(current => current === key ? null : key)}>
                      <MoreHorizontal size={16}/>
                    </button>
                    {activeMenu === key && <div role="menu" aria-label={`Actions for ${f.column}`} style={{ position: "absolute", right: 0, top: "calc(100% + 6px)", zIndex: 20, minWidth: 180, padding: 6, background: "white", border: "1px solid #e5e9f0", borderRadius: 10, boxShadow: "0 10px 28px rgba(20,30,50,.14)" }}>
                      <button type="button" role="menuitem" style={{display:"block",width:"100%",padding:"10px 12px",border:0,borderRadius:7,background:"transparent",color:"#243247",textAlign:"left",fontSize:13,cursor:"pointer"}} onClick={() => openReview(f)}>Review finding</button>
                      <button type="button" role="menuitem" style={{display:"block",width:"100%",padding:"10px 12px",border:0,borderRadius:7,background:"transparent",color:"#16804a",textAlign:"left",fontSize:13,cursor:"pointer"}} onClick={() => void setFindingStatus(f, "confirmed")}>Mark confirmed</button>
                      <button type="button" role="menuitem" style={{display:"block",width:"100%",padding:"10px 12px",border:0,borderRadius:7,background:"transparent",color:"#a45b18",textAlign:"left",fontSize:13,cursor:"pointer"}} onClick={() => void setFindingStatus(f, "false_positive")}>Mark false positive</button>
                      <button type="button" role="menuitem" style={{display:"block",width:"100%",padding:"10px 12px",border:0,borderRadius:7,background:"transparent",color:"#b42318",textAlign:"left",fontSize:13,cursor:"pointer"}} onClick={() => void setFindingStatus(f, "dismissed")}>Dismiss finding</button>
                    </div>}
                  </div>
                </CellElement>
              </tr>;
            })}
          </tbody>
        </table>
        {rows.length === 0 && <div className="empty-state">{scanResult ? "No findings match your search." : "Run a database discovery scan to populate this map."}</div>}
      </div>
      <div className="table-foot">Showing {rows.length} of {findings.length} findings</div>
    </Panel>

    {reviewError && !reviewFinding && <div className="notice" role="alert">{reviewError}</div>}
    {reviewLoading && <div className="modal-copy">Loading saved review decisions…</div>}
    <EmptyBanner>Personal values are never displayed. This map contains schema-level classifications from the scanned data source.</EmptyBanner>

    {reviewFinding && <Modal title="Review PII finding" onClose={() => setReviewFinding(null)}>
      <div className="detail-grid">
        <Detail label="Table" value={reviewFinding.table}/>
        <Detail label="Column" value={reviewFinding.column}/>
        <Detail label="PII category" value={reviewFinding.category}/>
        <Detail label="Confidence" value={`${Math.round(reviewFinding.confidence > 1 ? reviewFinding.confidence : reviewFinding.confidence * 100)}%`}/>
        <Detail label="Sample size" value={String(reviewFinding.sample_size)}/>
        <Detail label="Matched count" value={String(reviewFinding.matched_count)}/>
      </div>
      <p className="modal-copy" style={{marginTop: 16}}><strong>Detection reason:</strong> {reviewFinding.reason}</p>
      <label className="form-label">Reviewer notes<textarea rows={4} value={noteDraft} onChange={e => setNoteDraft(e.target.value)} placeholder="Add context for this finding..."/></label>
      <div className="dialog-actions">
        <button type="button" className="button button-outline" onClick={() => setReviewFinding(null)}>Cancel</button>
        <button type="button" className="button button-primary" disabled={reviewSaving} onClick={() => void saveReviewNote()}>{reviewSaving ? "Saving…" : "Save review note"}</button>
      </div>
      {reviewError && <div className="notice" role="alert">{reviewError}</div>}
      <p className="modal-copy">Review notes and decisions are saved to the LETHEXA application database.</p>
    </Modal>}
  </>;
}

function Discovery({
  onScan,
  onScanComplete,
  onOpenDataMap,
  scanning,
  scanResult,
  scanError,
  initialDsrId,
}: {
  onScan: (sourceId?: string) => void;
  onScanComplete: (result: DatabaseScanResult) => void;
  onOpenDataMap: () => void;
  scanning: boolean;
  scanResult: DatabaseScanResult | null;
  scanError: string | null;
  initialDsrId?: string;
}) {
  const [modal, setModal] = useState("");
  const [sources, setSources] = useState<{ source_id: string; name: string; source_type: string; read_only_verified: boolean }[]>([]);
  const [selectedSourceId, setSelectedSourceId] = useState("");
  const [dsrList, setDsrList] = useState<{ request_id?: string; id?: string; full_name?: string; email?: string; request_type?: string; status?: string; created_at?: string }[]>([]);
  const [selectedDsrId, setSelectedDsrId] = useState(initialDsrId || "");
  const [showCompletedDsrs, setShowCompletedDsrs] = useState(false);
  const [locating, setLocating] = useState(false);
  const [locateError, setLocateError] = useState<string | null>(null);
  const [locateResult, setLocateResult] = useState<{
    source_name: string;
    total_matching_rows: number;
    columns_searched: number;
    duration_seconds: number;
    matches: { table: string; column: string; category: string; row_count?: number; keys?: unknown[] }[];
  } | null>(null);

  useEffect(() => {
    fetch("/api/sources", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        const list = Array.isArray(data?.sources)
          ? data.sources.filter((s: { source_type: string }) => s.source_type !== "S3")
          : [];
        setSources(list);
        if (list.length > 0 && !selectedSourceId) setSelectedSourceId(list[0].source_id);
      })
      .catch(() => {});

    fetch("/api/requests", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        const list = Array.isArray(data?.requests) ? data.requests : [];
        const sorted = [...list].sort((a, b) => {
          const ta = a.created_at ? new Date(a.created_at).getTime() : 0;
          const tb = b.created_at ? new Date(b.created_at).getTime() : 0;
          return tb - ta;
        });
        setDsrList(sorted);
        const done = new Set(["executed", "certified", "completed", "rejected"]);
        const preferred = initialDsrId
          ? sorted.find((r) => String(r.request_id || r.id || "") === initialDsrId)
          : sorted.find((r) => !done.has(String(r.status || "").toLowerCase())) || sorted[0];
        if (preferred) {
          setSelectedDsrId(String(preferred.request_id || preferred.id || ""));
        }
      })
      .catch(() => {});
  }, [initialDsrId]);

  const completedStatuses = new Set(["executed", "certified", "completed", "rejected"]);
  const visibleDsrs = showCompletedDsrs
    ? dsrList
    : dsrList.filter((r) => !completedStatuses.has(String(r.status || "").toLowerCase()));

  async function runLocateFromDsr() {
    const req = dsrList.find((r) => String(r.request_id || r.id || "") === selectedDsrId);
    if (!req?.email) {
      setLocateError("Select a DSR request with an email or phone number first.");
      return;
    }
    if (!selectedSourceId) {
      setLocateError("Select a connected data source (e.g. Supabase) above first.");
      return;
    }
    setLocating(true);
    setLocateError(null);
    setLocateResult(null);
    try {
      const res = await fetch("/api/sources", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "locate",
          source_id: selectedSourceId,
          identifier: req.email,
          request_id: selectedDsrId,
        }),
        cache: "no-store",
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setLocateError(data.detail || `Locate failed (HTTP ${res.status})`);
      } else {
        setLocateResult(data);
        onScanComplete(data as DatabaseScanResult);
      }
    } catch {
      setLocateError("Unable to reach the locate service.");
    } finally {
      setLocating(false);
    }
  }

  return <>
    <PageHeading
      eyebrow="DATA INTELLIGENCE"
      title="PII discovery"
      description="Choose a connected source and run a read-only scan to populate your Data Map."
      action={
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <select
            className="select-chip"
            aria-label="Target data source"
            value={selectedSourceId}
            onChange={(e) => setSelectedSourceId(e.target.value)}
            style={{ height: 34, minWidth: 190 }}
          >
            <option value="">Default (.env source)</option>
            {sources.map((s) => (
              <option key={s.source_id} value={s.source_id}>
                {s.name} ({s.source_type})
              </option>
            ))}
          </select>
          <button className="button button-primary" onClick={() => onScan(selectedSourceId || undefined)} disabled={scanning}>
            <Zap size={15}/>
            {scanning ? "Scanning…" : "Start discovery scan"}
          </button>
        </div>
      }
    />

    {scanning &&
      <div className="scan-banner">
        <div className="scan-pulse"><Activity size={17}/></div>
        <div>
          <strong>Discovery scan in progress</strong>
          <small>Scanning PostgreSQL public schema · Read-only access</small>
          <div className="progress-track"><i/></div>
        </div>
        <span>Scanning…</span>
      </div>
    }

    {scanError &&
      <div className="notice" role="alert">
        <ShieldCheck size={15}/>{scanError}
      </div>
    }

    <Panel
      title="Scan & Locate from DSR Request"
      subtitle="Select a created DSR request (name + email/phone) to scan the selected DB and map where that subject's data lives."
      action={
        <button className="button button-outline button-small" onClick={onOpenDataMap} disabled={!scanResult}>
          View in Data Map
        </button>
      }
    >
      <div style={{ padding: "8px 16px 10px", display: "grid", gridTemplateColumns: "1fr auto", gap: 10, alignItems: "end" }}>
        <label className="form-label" style={{ margin: 0 }}>
          {showCompletedDsrs ? "All DSR Requests (newest first)" : "Active DSR Requests (newest first)"}
          <select value={selectedDsrId} onChange={(e) => setSelectedDsrId(e.target.value)}>
            {visibleDsrs.length === 0 ? (
              <option value="">No {showCompletedDsrs ? "" : "active "}DSR requests found</option>
            ) : (
              visibleDsrs.map((r) => {
                const id = String(r.request_id || r.id || "");
                return (
                  <option key={id} value={id}>
                    {r.full_name || "Subject"} · {r.email || "—"} ({r.request_type} · {r.status})
                  </option>
                );
              })
            )}
          </select>
        </label>
        <button
          className="button button-primary"
          style={{ height: 35 }}
          disabled={locating || visibleDsrs.length === 0 || !selectedSourceId}
          onClick={() => void runLocateFromDsr()}
        >
          <Search size={14}/>
          {locating ? "Scanning & Locating…" : "Scan & Locate Subject"}
        </button>
      </div>
      <div style={{ padding: "0 16px 14px" }}>
        <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 11.5, color: "#64748B", cursor: "pointer" }}>
          <input
            type="checkbox"
            checked={showCompletedDsrs}
            onChange={(e) => setShowCompletedDsrs(e.target.checked)}
          />
          Show completed / rejected requests ({dsrList.length - dsrList.filter((r) => !completedStatuses.has(String(r.status || "").toLowerCase())).length})
        </label>
      </div>
      {locateError && (
        <div className="notice amber-notice" style={{ margin: "0 16px 14px" }}>
          <ShieldCheck size={15}/>{locateError}
        </div>
      )}
      {locateResult && (
        <div className="table-scroll" style={{ borderTop: "1px solid #f0f2f5" }}>
          <table>
            <thead>
              <tr><th>TABLE</th><th>COLUMN</th><th>CATEGORY</th><th>MATCHING ROWS</th></tr>
            </thead>
            <tbody>
              {locateResult.matches.length === 0 ? (
                <tr>
                  <td colSpan={4} className="empty-state">
                    Searched {locateResult.columns_searched} flagged columns on {locateResult.source_name} in {locateResult.duration_seconds}s — 0 matching rows found for this identifier.
                  </td>
                </tr>
              ) : (
                locateResult.matches.map((m, idx) => (
                  <tr key={`${m.table}-${m.column}-${idx}`}>
                    <td><strong>{m.table}</strong></td>
                    <td className="code-name">{m.column}</td>
                    <td><Badge tone="blue">{m.category}</Badge></td>
                    <td><strong>{m.row_count ?? m.keys?.length ?? 1}</strong> row(s)</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      )}
    </Panel>

    <div className="stat-grid compact">
      <Stat icon={Database} label="Connected sources"
        value={sources.length > 0 ? String(sources.length) : (scanResult ? "1" : "—")}
        delta={sources.length > 0 ? `${sources.filter((s: any) => s.read_only_verified).length} verified read-only` : (scanResult ? "Read-only" : "Awaiting scan")}
        trend="up" iconColor="blue"/>
      <Stat icon={Globe2} label="Tables scanned"
        value={String(scanResult?.tables_scanned ?? "—")}
        delta={scanResult ? `Schema: ${scanResult.schema || "public"}` : "No scan completed"}
        trend="up" iconColor="teal"/>
      <Stat icon={Fingerprint} label="PII findings"
        value={String(scanResult?.findings_count ?? "—")}
        delta={scanResult ? `${scanResult.flagged_columns_count} flagged columns` : "No scan completed"}
        trend="up" iconColor="violet"/>
      <Stat icon={Clock3} label="Scan duration"
        value={scanResult ? `${scanResult.duration_seconds}s` : "—"}
        delta={scanResult ? "Last completed scan" : "Not yet scanned"}
        trend="up" iconColor="amber"/>
    </div>

    <div className="source-grid">
      <SourceCard
        icon={Database}
        label="PostgreSQL"
        title="Configured PostgreSQL database"
        description="Discover PII across the configured relational database."
        connected={scanResult
          ? `${scanResult.tables_scanned} tables · Read-only verified`
          : "Connection configured · Not yet scanned"}
        onClick={() => setModal("PostgreSQL")}
      />
      <button className="source-add" onClick={() => setModal("New data source")}>
        <span><Plus size={19}/></span>
        <strong>Connect another source</strong>
        <small>Snowflake, MySQL, BigQuery and more</small>
      </button>
    </div>

    <Panel title="Recent scans" subtitle="Actual PostgreSQL discovery activity">
      {scanResult ?
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>DATA SOURCE</th>
                <th>TYPE</th>
                <th>SCHEMA</th>
                <th>TABLES</th>
                <th>FINDINGS</th>
                <th>STATUS</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <CellElement><strong>Configured source</strong></CellElement>
                <CellElement>PostgreSQL</CellElement>
                <CellElement>{scanResult.schema}</CellElement>
                <CellElement>{scanResult.tables_scanned}</CellElement>
                <CellElement>{scanResult.findings_count}</CellElement>
                <CellElement><Badge tone="green">Completed</Badge></CellElement>
              </tr>
            </tbody>
          </table>
        </div>
        :
        <div className="empty-state">No completed database scans yet.</div>
      }
    </Panel>

    {modal &&
      <Modal title={`Connection: ${modal}`} onClose={() => setModal("")}>
        <p className="modal-copy">
          The PostgreSQL source is configured through the backend environment.
          This screen does not collect or display database credentials.
        </p>
        <div className="notice">
          <LockKeyhole size={15}/>
          Database scanning uses read-only access.
        </div>
        <button className="button button-primary full" onClick={() => setModal("")}>
          Got it
        </button>
      </Modal>
    }
  </>;
}
function SourceCard({icon:Icon,label,title,description,connected,onClick}:{icon:typeof Database;label:string;title:string;description:string;connected:string;onClick:()=>void}) { return <div className="source-card"><div className="source-card-top"><span className="source-logo"><Icon size={20}/></span><Badge tone="green">Connected</Badge></div><span className="source-type">{label}</span><h3>{title}</h3><p>{description}</p><div className="source-connected"><span className="healthy-dot"/>{connected}</div><button className="text-link" onClick={onClick}>Manage connection <ChevronRight size={14}/></button></div> }
function DsrRequests({requests,setRequests,onReview}:{requests:Request[];setRequests:(r:Request[])=>void;onReview:(r:Request)=>void}) {
  const [filter,setFilter]=useState("All requests")
  const [query,setQuery]=useState("")
  const filtered=requests.filter(r=>(filter==="All requests"||r.status===filter)&&`${r.id} ${r.identifier} ${r.type}`.toLowerCase().includes(query.toLowerCase()))
  const [showForm,setShowForm]=useState(false)
  return <><PageHeading eyebrow="PRIVACY OPERATIONS" title="DSR requests" description="Track, verify and fulfill data subject requests with a clear human approval trail." action={<button className="button button-primary" onClick={()=>setShowForm(true)}><Plus size={15}/> New request</button>}/><div className="stat-grid compact three"><Stat icon={FileClock} label="Open requests" value="03" delta="Across all request types" trend="up" iconColor="blue"/><Stat icon={Clock3} label="Awaiting approval" value="02" delta="Human review required" trend="down" iconColor="amber"/><Stat icon={Check} label="Completed this month" value="24" delta="100% within SLA" trend="up" iconColor="teal"/></div><Panel title="All requests" subtitle="Request subjects are masked to protect personal information"><div className="table-toolbar"><label className="search-box"><Search size={15}/><input placeholder="Search by request ID..." value={query} onChange={e=>setQuery(e.target.value)}/></label><select className="select-chip" value={filter} onChange={e=>setFilter(e.target.value)} aria-label="Filter requests"><option>All requests</option>{[...new Set(requests.map(r=>r.status))].map(s=><option key={s}>{s}</option>)}</select></div><div className="table-scroll"><table><thead><tr><th>REQUEST ID</th><th>SUBJECT</th><th>TYPE</th><th>SUBMITTED</th><th>VERIFICATION</th><th>WORKFLOW STATUS</th><th></th></tr></thead><tbody>{filtered.map(r=><tr key={r.id}><CellElement><button className="request-id" onClick={()=>onReview(r)}>{r.id}</button></CellElement><CellElement><span className="masked"><LockKeyhole size={12}/>{r.identifier}</span></CellElement><CellElement><Badge tone={r.type==="Delete"?"rose":"blue"}>{r.type}</Badge></CellElement><CellElement>{r.date}</CellElement><CellElement><Badge tone={r.verification==="Verified"?"green":"amber"}>{r.verification}</Badge></CellElement><CellElement><Badge tone={r.status==="Completed"?"green":r.status==="Awaiting approval"?"amber":"blue"}>{r.status}</Badge></CellElement><CellElement><button className="button button-outline button-small" onClick={()=>onReview(r)}>{r.status==="Awaiting approval"?"Review":"Details"}</button></CellElement></tr>)}</tbody></table>{filtered.length===0&&<div className="empty-state">No requests found.</div>}</div><div className="table-foot">Showing {filtered.length} of {requests.length} requests</div></Panel><EmptyBanner>Deletion is never automatic. Each delete request requires verified identity, a dry-run preview and explicit human approval.</EmptyBanner>{showForm&&<NewRequestModal onClose={()=>setShowForm(false)} onSubmit={r=>{setRequests([r,...requests]);setShowForm(false)}}/>}</>
}
function NewRequestModal({onClose,onSubmit}:{onClose:()=>void;onSubmit:(r:Request)=>void}) { const [type,setType]=useState("Access");return <Modal title="Create DSR request" onClose={onClose}><p className="modal-copy">Create a synthetic request record. No real personal identifiers are collected.</p><label className="form-label">Masked subject identifier<input placeholder="e.g. a••••@example.com"/></label><label className="form-label">Request type<select value={type} onChange={e=>setType(e.target.value)}><option>Access</option><option>Delete</option></select></label><div className="notice"><Shield size={15}/>New requests begin unverified and require review before processing.</div><button className="button button-primary full" onClick={()=>onSubmit({id:`DSR-2025-0${Math.floor(850+Math.random()*99)}`,identifier:"n••••@example.com",type:type as "Access"|"Delete",date:"Oct 27, 2025",verification:"Pending",status:"Verification"})}>Create request</button></Modal> }
function Review({request,onBack,onUpdate}:{request:Request;onBack:()=>void;onUpdate:(status:string)=>void}) { const [approved,setApproved]=useState(false);return <><PageHeading eyebrow="REQUEST REVIEW" title={request.id} description="Review matched records and request details before taking action." action={<button className="button button-outline" onClick={onBack}><ChevronLeft size={15}/> All requests</button>}/><EmptyBanner>Subject identifier is masked. No raw personal information is exposed in this interface.</EmptyBanner><div className="review-grid"><div className="review-main"><Panel title="Request information" subtitle="Submitted Oct 24, 2025"><div className="detail-grid"><Detail label="Request ID" value={request.id}/><Detail label="Request type" value={request.type}/><Detail label="Subject identifier" value={request.identifier}/><Detail label="Submitted" value={request.date}/><Detail label="Identity verification" value={request.verification}/><Detail label="Current status" value={request.status}/></div></Panel><Panel title="Matching records" subtitle="Synthetic matches from the latest discovery scan"><div className="match-row"><Database size={16}/><div><strong>customer_prod · customers</strong><small>2 matching columns · email_address, full_name</small></div><Badge tone="blue">2 records</Badge></div><div className="match-row"><Database size={16}/><div><strong>analytics_warehouse · dim_users</strong><small>1 matching column · user_ref</small></div><Badge tone="blue">1 record</Badge></div><div className="match-row"><Cloud size={16}/><div><strong>marketing-data-lake · contacts</strong><small>1 matching column · contact_id</small></div><Badge tone="blue">1 record</Badge></div></Panel>{request.type==="Delete"&&<Panel title="Dry-run deletion preview" subtitle="No data has been changed or removed"><div className="dry-run"><div className="dry-run-icon"><Shield size={18}/></div><div><strong>4 records across 3 data sources</strong><p>A deletion plan will be prepared for review. This is a preview only; no deletion has been executed.</p></div><Badge tone="amber">Preview only</Badge></div><div className="table-scroll"><table><thead><tr><th>DATA SOURCE</th><th>TABLE</th><th>RECORDS</th><th>IMPACT</th></tr></thead><tbody><tr><CellElement>customer_prod</CellElement><CellElement>customers</CellElement><CellElement>2</CellElement><CellElement><Badge tone="amber">Would delete</Badge></CellElement></tr><tr><CellElement>analytics_warehouse</CellElement><CellElement>dim_users</CellElement><CellElement>1</CellElement><CellElement><Badge tone="amber">Would delete</Badge></CellElement></tr><tr><CellElement>marketing-data-lake</CellElement><CellElement>contacts</CellElement><CellElement>1</CellElement><CellElement><Badge tone="amber">Would delete</Badge></CellElement></tr></tbody></table></div></Panel>}</div><aside className="review-aside"><Panel title="Verification" subtitle="Identity must be verified first"><div className="verify-status"><span className="verify-icon"><Fingerprint size={19}/></span><strong>{request.verification}</strong><small>Identity check status</small></div><button className="button button-outline full" disabled={request.verification!=="Verified"}>Identity verified <Check size={14}/></button></Panel><Panel title="Approval" subtitle="Human decision required"><div className="notice amber-notice"><LockKeyhole size={15}/>This action requires an authorized reviewer.</div><button className="button button-primary full" disabled={request.verification!=="Verified"||request.status==="Completed"} onClick={()=>setApproved(true)}><Check size={15}/>Approve {request.type} request</button><button className="button button-outline full reject" onClick={()=>onUpdate("Rejected")}>Reject request</button>{approved&&<div className="approval-confirm"><Check size={14}/>Approval recorded in demo. No deletion executed.</div>}</Panel><Panel title="Audit trail"><div className="timeline-item"><span className="timeline-dot"/><div><strong>Request received</strong><small>Oct 24, 2025 · System</small></div></div><div className="timeline-item"><span className="timeline-dot green-dot"/><div><strong>Identity verified</strong><small>Oct 24, 2025 · Privacy team</small></div></div></Panel></aside></div></> }
function Detail({label,value}:{label:string;value:string}) {return <div className="detail-item"><small>{label}</small><strong>{value}</strong></div>}
function AuditLog() { return <AuditLogPanel/> }
function Evidence({requests}:{requests:Request[]}) { return <EvidenceReport requests={requests}/> }
function SettingsPage({profile,onProfileChange,onBack}:{profile:{name:string;email:string;role:string;organization:string;initials:string};onProfileChange:(profile:{name:string;email:string;role:string;organization:string;initials:string})=>void;onBack:()=>void}) {
  type SettingsTab = "Organization" | "My Profile" | "Security" | "Notifications"
  const [tab,setTab]=useState<SettingsTab>("Organization")
  const [notice,setNotice]=useState("")
  const [org,setOrg]=useState({name:"Acme Corporation",domain:"acme.example",region:"United States",contact:"privacy@acme.example"})
  const [draftOrg,setDraftOrg]=useState(org)
  const [editing,setEditing]=useState(false)
  const [draftProfile,setDraftProfile]=useState(profile)
  const [mfa,setMfa]=useState(true)
  const [confirmMfa,setConfirmMfa]=useState(false)
  const [timeout,setTimeoutValue]=useState("30 minutes")
  const [notifications,setNotifications]=useState({email:true,dsr:true,pii:true,approval:true,evidence:true,security:true})
  const notify=(message:string)=>{setNotice(message);window.setTimeout(()=>setNotice(""),3000)}
  const initials=(name:string)=>name.trim().split(/\s+/).filter(Boolean).map(part=>part[0]).join("").slice(0,2).toUpperCase()
  const switchToggle=(label:string,checked:boolean,onChange:()=>void)=><button type="button" role="switch" aria-checked={checked} aria-label={label} className={cn("settings-switch",checked&&"settings-switch-on")} onClick={onChange}><span/></button>
  const saveProfile=(event:React.FormEvent<HTMLFormElement>)=>{event.preventDefault();const next={...draftProfile,name:draftProfile.name.trim(),email:draftProfile.email.trim(),role:draftProfile.role.trim(),organization:draftProfile.organization.trim(),initials:draftProfile.initials.trim().toUpperCase()};if(!next.name||!next.email||!next.role||!next.organization||!next.initials){notify("Complete all required fields.");return}if(!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(next.email)){notify("Enter a valid email address.");return}onProfileChange(next);setDraftProfile(next);setEditing(false);notify("Profile changes saved for this session.")}
  const row=(title:string,description:string,checked:boolean,onChange:()=>void)=><div className="security-row" key={title}><div><strong>{title}</strong><small>{description}</small></div>{switchToggle(title,checked,onChange)}</div>
  return <><button type="button" className="button button-outline settings-back-button" onClick={onBack}><ArrowLeft size={15}/>Back to Dashboard</button><PageHeading eyebrow="ADMINISTRATION" title="Settings" description="Manage your organization, profile and security preferences."/><div className="settings-layout"><aside className="settings-nav" aria-label="Settings sections">{([ ["Organization",Globe2],["My Profile",Fingerprint],["Security",LockKeyhole],["Notifications",Bell] ] as const).map(([label,Icon])=><button key={label} type="button" className={cn(tab===label&&"settings-active")} aria-current={tab===label?"page":undefined} onClick={()=>setTab(label)}><Icon size={16}/>{label}</button>)}</aside><div className="settings-content" key={tab}>
  {tab==="Organization"&&<Panel title="Organization profile" subtitle="These details appear in your privacy evidence reports"><div className="settings-form"><label className="form-label">Organization name<input value={draftOrg.name} onChange={e=>setDraftOrg({...draftOrg,name:e.target.value})}/></label><label className="form-label">Organization domain<input value={draftOrg.domain} onChange={e=>setDraftOrg({...draftOrg,domain:e.target.value})}/></label><label className="form-label">Primary region<select value={draftOrg.region} onChange={e=>setDraftOrg({...draftOrg,region:e.target.value})}><option>United States</option><option>European Union</option><option>Asia Pacific</option></select></label><label className="form-label">Privacy contact<input type="email" value={draftOrg.contact} onChange={e=>setDraftOrg({...draftOrg,contact:e.target.value})}/></label></div><button className="button button-primary" onClick={()=>{if(!draftOrg.name.trim()||!draftOrg.domain.trim()||!draftOrg.contact.includes("@")){notify("Check the organization name, domain, and privacy email.");return}setOrg(draftOrg);notify("Organization settings saved for this session.")}}>Save Changes</button></Panel>}
  {tab==="My Profile"&&<Panel title="Your profile" subtitle="Personal workspace preferences"><div className="profile-card"><div className="profile-avatar">{profile.initials}</div><div><strong>{profile.name}</strong><small>{profile.role} · {profile.email}</small></div><button className="button button-outline button-small" onClick={()=>{setDraftProfile(profile);setEditing(true)}}>Edit Profile</button></div><div className="account-dialog-details"><div><small>Organisation</small><strong>{profile.organization}</strong></div><div><small>Role</small><strong>{profile.role}</strong></div></div></Panel>}
  {tab==="Security"&&<><Panel title="Security" subtitle="Workspace protection and access controls">{row("Multi-factor authentication","Demo preference only; no authentication service is connected.",mfa,()=>{if(mfa){setConfirmMfa(true)}else{setMfa(true);notify("Multi-factor authentication enabled in demo settings.")}})}<div className="security-row"><div><strong>Current MFA status</strong><small>{mfa?"Enabled in demo settings":"Disabled in demo settings"}</small></div><Badge tone={mfa?"green":"amber"}>{mfa?"Enabled":"Disabled"}</Badge></div><div className="security-row"><div><strong>Session timeout</strong><small>Preference for automatic sign-out after inactivity.</small></div><select className="select-chip" aria-label="Session timeout" value={timeout} onChange={e=>setTimeoutValue(e.target.value)}>{["15 minutes","30 minutes","1 hour","4 hours","8 hours"].map(value=><option key={value}>{value}</option>)}</select></div><div className="security-row"><div><strong>Approval safeguards</strong><small>Human approval required before delete execution.</small></div><Badge tone="green">Always on · enforced</Badge></div><div className="notice"><ShieldCheck size={15}/>Human approval for deletion cannot be disabled in this demo.</div></Panel><button className="button button-primary" onClick={()=>notify(`Security preferences saved. Session timeout: ${timeout}.`)}>Save Security Preferences</button></>}
  {tab==="Notifications"&&<Panel title="Notification preferences" subtitle="Demo preferences only. Real email delivery requires a backend integration.">{row("Email notifications","General email notification preference.",notifications.email,()=>setNotifications({...notifications,email:!notifications.email}))}{row("New DSR request alerts","Notify when a new data subject request arrives.",notifications.dsr,()=>setNotifications({...notifications,dsr:!notifications.dsr}))}{row("PII discovery scan alerts","Notify when scans discover sensitive data.",notifications.pii,()=>setNotifications({...notifications,pii:!notifications.pii}))}{row("Human approval alerts","Notify when a request needs human review.",notifications.approval,()=>setNotifications({...notifications,approval:!notifications.approval}))}{row("Evidence report notifications","Notify when evidence reports are ready.",notifications.evidence,()=>setNotifications({...notifications,evidence:!notifications.evidence}))}{row("Security alerts","Notify about security-related events.",notifications.security,()=>setNotifications({...notifications,security:!notifications.security}))}<button className="button button-primary" onClick={()=>notify("Notification preferences saved for this session.")}>Save Preferences</button></Panel>}
  </div></div>{notice&&<div className="settings-toast" role="status">{notice}</div>}{editing&&<Modal title="Edit Profile" onClose={()=>{setEditing(false);setDraftProfile(profile)}}><form onSubmit={saveProfile}><div className="settings-form"><label className="form-label">Full Name<input required value={draftProfile.name} onChange={e=>setDraftProfile({...draftProfile,name:e.target.value})}/></label><label className="form-label">Email Address<input type="email" required value={draftProfile.email} onChange={e=>setDraftProfile({...draftProfile,email:e.target.value})}/></label><label className="form-label">Job Role<input required value={draftProfile.role} onChange={e=>setDraftProfile({...draftProfile,role:e.target.value})}/></label><label className="form-label">Organisation<input required value={draftProfile.organization} onChange={e=>setDraftProfile({...draftProfile,organization:e.target.value})}/></label><label className="form-label">Profile Initials<input required maxLength={2} value={draftProfile.initials} onChange={e=>setDraftProfile({...draftProfile,initials:e.target.value.toUpperCase()})}/></label></div><div className="dialog-actions"><button type="button" className="button button-outline" onClick={()=>{setEditing(false);setDraftProfile(profile)}}>Cancel</button><button type="submit" className="button button-primary">Save Changes</button></div></form></Modal>}{confirmMfa&&<Modal title="Disable multi-factor authentication?" onClose={()=>setConfirmMfa(false)}><p className="modal-copy">Are you sure you want to disable multi-factor authentication?</p><div className="dialog-actions"><button className="button button-outline" onClick={()=>setConfirmMfa(false)}>Cancel</button><button className="button button-primary" onClick={()=>{setMfa(false);setConfirmMfa(false);notify("Multi-factor authentication disabled in demo settings.")}}>Confirm</button></div></Modal>}</> }
function Modal({title,onClose,children}:{title:string;onClose:()=>void;children:React.ReactNode}) { return <div className="modal-backdrop" onMouseDown={e=>{if(e.target===e.currentTarget)onClose()}}><section className="modal" role="dialog" aria-modal="true" aria-labelledby="active-modal-title"><div className="modal-head"><h2 id="active-modal-title">{title}</h2><button className="icon-button" onClick={onClose} aria-label="Close"><X size={18}/></button></div>{children}</section></div> }
type WorkspaceNotice = { id: number; title: string; description: string; time: string; section: Section; read: boolean }
function NotificationCenter({ onNavigate }: { onNavigate: (section: Section) => void }) {
  const [open, setOpen] = useState(false)
  const panelRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    function closeOutside(event: PointerEvent) { if (!panelRef.current?.contains(event.target as Node)) setOpen(false) }
    function closeOnEscape(event: KeyboardEvent) { if (event.key === "Escape") setOpen(false) }
    document.addEventListener("pointerdown", closeOutside)
    document.addEventListener("keydown", closeOnEscape)
    return () => { document.removeEventListener("pointerdown", closeOutside); document.removeEventListener("keydown", closeOnEscape) }
  }, [open])
  const [items, setItems] = useState<WorkspaceNotice[]>([
    { id: 1, title: "New DSR request received", description: "A synthetic access request is ready for identity verification.", time: "2 minutes ago", section: "DSR requests", read: false },
    { id: 2, title: "PII discovery scan completed", description: "The latest scan found classifications across connected sources.", time: "18 minutes ago", section: "PII discovery", read: false },
    { id: 3, title: "DSR request awaiting human approval", description: "A deletion request requires review before any action.", time: "1 hour ago", section: "DSR requests", read: false },
    { id: 4, title: "Evidence report generated", description: "Your latest synthetic evidence report is ready to review.", time: "Yesterday", section: "Evidence reports", read: true },
    { id: 5, title: "Scheduled discovery scan completed", description: "The scheduled scan finished successfully.", time: "Yesterday", section: "PII discovery", read: true },
  ])
  const unread = items.filter(item => !item.read).length
  return <div className="notification-wrap" ref={panelRef}><button className="top-icon" aria-label={`Notifications${unread ? `, ${unread} unread` : ""}`} aria-expanded={open} onClick={() => setOpen(value => !value)}><Bell size={17}/>{unread > 0 && <i className="notification-count">{unread}</i>}</button>{open && <div className="notification-panel" role="region" aria-label="Notifications"><div className="notification-head"><div><strong>Notifications</strong><small>{unread} unread</small></div><div><button className="text-link" onClick={() => setItems(current => current.map(item => ({ ...item, read: true })))}>Mark all read</button><button className="icon-button" aria-label="Clear all notifications" onClick={() => setItems([])}><X size={15}/></button></div></div>{items.length ? <div className="notification-list">{items.map(item => <button className={cn("notification-item", !item.read && "notification-unread")} key={item.id} onClick={() => { setItems(current => current.map(entry => entry.id === item.id ? { ...entry, read: true } : entry)); setOpen(false); onNavigate(item.section) }}><span className="notification-dot"/><span className="notification-body"><strong>{item.title}</strong><small>{item.description}</small><time>{item.time}</time></span><span className="sr-only">{item.read ? "Read" : "Unread"}</span></button>)}</div> : <div className="notification-empty"><Bell size={22}/><strong>You&apos;re all caught up</strong><span>No notifications to show.</span></div>}</div>}</div>
}
const helpTopics = [
  { title: "Getting Started with LETHEXA", text: "Explore the synthetic workspace from Overview. Use the left navigation to open discovery, data map, DSR requests, audit history, and evidence reports. This environment is demo-only; it is not connected to a live organization." },
  { title: "How PII Discovery Works", text: "Open PII discovery and review connected demo sources and recent scans. Start a scan to see its progress state. Results are synthetic schema classifications and do not expose personal values." },
  { title: "Understanding the Data Map", text: "The Data map lists discovered columns, data sources, categories, confidence scores, and fixed demo discovery dates. Search and category filters can be combined with the deterministic sorting controls." },
  { title: "Managing DSR Requests", text: "Open DSR requests to search and filter synthetic records. Select a request to review its details and matching records. Subject identifiers are masked throughout the demo." },
  { title: "Human Approval Workflow", text: "Deletion actions are never automatic. Review identity verification, inspect the dry-run summary, and explicitly approve the synthetic request in the review workflow." },
  { title: "Generating Evidence Reports", text: "Open Evidence reports to configure and generate a synthetic report. Use the available report actions to review the generated output; no production evidence is created." },
  { title: "Organisation Management", text: "Use the organisation selector to review the profile, switch between sample workspaces, inspect demo members and subscription details, or open organisation settings." },
  { title: "Account and Security Settings", text: "Open Settings from the navigation or profile menu to review account preferences and security controls. Authentication and password management are not connected in this demo." },
]
function HelpCentre({ onClose }: { onClose: () => void }) {
  const [query, setQuery] = useState("")
  const [activeTopic, setActiveTopic] = useState<(typeof helpTopics)[number] | null>(null)
  const topics = helpTopics.filter(topic => topic.title.toLowerCase().includes(query.toLowerCase()) || topic.text.toLowerCase().includes(query.toLowerCase()))
  return <Modal title="Help Centre" onClose={onClose}>{activeTopic ? <div className="help-article"><button className="button button-ghost button-small" onClick={() => setActiveTopic(null)}><ChevronLeft size={14}/> Back to topics</button><h3>{activeTopic.title}</h3><p>{activeTopic.text}</p><div className="notice"><CircleHelp size={15}/>Help content for the LETHEXA synthetic demo workspace.</div></div> : <><p className="modal-copy">Find practical guidance for your privacy operations workspace.</p><label className="search-box help-search"><Search size={15}/><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search help topics..." aria-label="Search help topics"/></label><div className="help-topic-list">{topics.map(topic => <button key={topic.title} className="help-topic" onClick={() => setActiveTopic(topic)}><span><strong>{topic.title}</strong><small>{topic.text.slice(0, 82)}...</small></span><ChevronRight size={15}/></button>)}{topics.length === 0 && <div className="empty-state">No help topics match your search.</div>}</div></>}</Modal>
}
function LoginPage({onEnterDemo,onAuthenticated}:{onEnterDemo:()=>void;onAuthenticated:(profile:{user_id:string;email:string;role:string})=>void}) {
  const [createAccount,setCreateAccount]=useState(false)
  const [signupStep,setSignupStep]=useState<"details"|"otp">("details")
  const [signupEmail,setSignupEmail]=useState("")
  const [otpCode,setOtpCode]=useState("")
  const [loginEmailPrefill,setLoginEmailPrefill]=useState("")
  const [passwordVisible,setPasswordVisible]=useState(false)
  const [notice,setNotice]=useState("")
  const [submitting,setSubmitting]=useState(false)
  function scrollToLogin(){document.getElementById("login")?.scrollIntoView({behavior:window.matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth",block:"start"})}
  async function handleAuthSubmit(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault()
    if(submitting)return
    setSubmitting(true)
    setNotice("")

    const form = new FormData(event.currentTarget)

    try {
      if (createAccount && signupStep === "details") {
        const full_name = String(form.get("full_name") ?? "").trim()
        const org_name = String(form.get("org_name") ?? "").trim()
        const domain = String(form.get("domain") ?? "").trim()
        const email = String(form.get("email") ?? "").trim().toLowerCase()
        const password = String(form.get("password") ?? "")

        const response = await fetch("/api/auth/signup", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "start", full_name, org_name, domain, email, password }),
        })
        const result = await response.json().catch(() => ({}))
        if (!response.ok) {
          throw new Error(result.detail || "Unable to start account creation.")
        }
        setSignupEmail(email)
        setOtpCode("")
        setSignupStep("otp")
        setNotice(result.message || "Enter the 6-digit verification code sent to your email.")
        return
      }

      if (createAccount && signupStep === "otp") {
        const response = await fetch("/api/auth/signup", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ action: "verify", email: signupEmail, code: otpCode.trim() }),
        })
        const result = await response.json().catch(() => ({}))
        if (!response.ok) {
          throw new Error(result.detail || "OTP verification failed.")
        }
        setLoginEmailPrefill(signupEmail)
        setCreateAccount(false)
        setSignupStep("details")
        setOtpCode("")
        setNotice(result.message || "Email verified and account created! Please sign in.")
        return
      }

      const email = String(form.get("email") ?? "").trim().toLowerCase()
      const password = String(form.get("password") ?? "")
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      })
      const result = await response.json().catch(() => ({}))

      if (!response.ok) {
        throw new Error(result.detail || "Authentication failed.")
      }

      const profileResponse = await fetch("/api/auth/me", { cache: "no-store" })
      const profile = await profileResponse.json().catch(() => ({}))

      if (!profileResponse.ok) {
        await fetch("/api/auth/logout", { method: "POST" }).catch(() => undefined)
        throw new Error(profile.detail || "Login succeeded, but the session could not be verified.")
      }

      const allowedOrgRoles = new Set(["ADMIN", "REVIEWER", "OPERATOR", "VIEWER"])
      const hasOrgAccess = profile.org_id && allowedOrgRoles.has(String(profile.org_role || "").toUpperCase())
      if (profile.role !== "admin" && !hasOrgAccess) {
        await fetch("/api/auth/logout", { method: "POST" }).catch(() => undefined)
        throw new Error("This account does not belong to any organization workspace yet. Ask an administrator to add you.")
      }

      onAuthenticated(profile)
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Unable to sign in. Please try again.")
    } finally {
      setSubmitting(false)
    }
  }
  return <main className="lethexa-entry">
    <section className="landing-hero landing-3d" id="home" aria-labelledby="landing-title">
      <div className="landing-glow landing-glow-left" aria-hidden="true"/><div className="landing-glow landing-glow-right" aria-hidden="true"/>
      <div className="landing-grid" aria-hidden="true"/><div className="landing-watermark" aria-hidden="true"/>
      <div className="landing-circuit circuit-left" aria-hidden="true"/><div className="landing-circuit circuit-right" aria-hidden="true"/>
      <div className="hero-content">
        <span className="hero-eyebrow"><Sparkles size={14}/> PRIVACY INTELLIGENCE PLATFORM</span>
        <h1 id="landing-title" className="hero-title">LETHEXA</h1><p className="hero-tagline">DISCOVER <i>•</i> PROTECT <i>•</i> COMPLY</p>
        <p className="hero-description">Intelligent PII Discovery and Data Subject Request Management.</p>
        <button className="hero-cta" onClick={scrollToLogin}>Get Started <ChevronDown size={16}/></button>
      </div>
      <button className="scroll-indicator" onClick={scrollToLogin} aria-label="Scroll to sign in"><span/><small>SCROLL TO EXPLORE</small></button>
    </section>
    <section className="login-section" id="login" aria-labelledby="login-title">
      <div className="login-backdrop-glow" aria-hidden="true"/><div className="login-layout">
        <div className="login-intro"><div className="login-brand-lockup"><Brand/><span className="login-brand-caption">PRIVACY OPERATIONS</span></div><span className="login-kicker">YOUR PRIVACY WORKSPACE</span><h2>Welcome back.</h2><p>Sign in to continue to your LETHEXA workspace.</p><div className="login-feature-list"><span><ShieldCheck size={16}/>Continuous privacy visibility</span><span><Fingerprint size={16}/>Sensitive data discovery</span><span><Activity size={16}/>Clear request workflows</span></div></div>
        <div className="login-card"><div className="login-card-heading"><div className="login-card-icon"><LockKeyhole size={19}/></div><div><h2 id="login-title">{createAccount?(signupStep==="otp"?"Verify your email":"Create your account"):"Sign in"}</h2><p>{createAccount?(signupStep==="otp"?`Step 2 of 3 · Code sent to ${signupEmail}`:"Step 1 of 3 · Enter your details to get a verification OTP."):"Welcome back to LETHEXA."}</p></div></div>
          {createAccount && (
            <div style={{ display: "flex", gap: 6, marginBottom: 14, fontSize: 10, fontWeight: 600 }}>
              <span className={`badge ${signupStep==="details"?"badge-blue":"badge-green"}`}><i />1. Details</span>
              <span className={`badge ${signupStep==="otp"?"badge-blue":""}`}><i />2. Verify OTP</span>
              <span className="badge"><i />3. Sign In</span>
            </div>
          )}
          <form className="login-form" onSubmit={handleAuthSubmit}>
            {createAccount && signupStep === "details" && (
              <>
                <label className="login-field">Full name<input name="full_name" type="text" placeholder="Kanai Das" minLength={2} required/></label>
                <label className="login-field">Organization name<input name="org_name" type="text" placeholder="Acme Fintech Pvt Ltd" minLength={2} required/></label>
                <label className="login-field">Organization domain (optional)<input name="domain" type="text" placeholder="acmefintech.in"/></label>
              </>
            )}
            {createAccount && signupStep === "otp" ? (
              <label className="login-field">
                6-digit verification OTP
                <input
                  name="otp"
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  minLength={6}
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                  placeholder="Enter 6-digit OTP"
                  required
                />
              </label>
            ) : (
              <>
                <label className="login-field">Work email<input name="email" type="email" defaultValue={!createAccount ? loginEmailPrefill : ""} key={createAccount ? "signup-email" : `login-${loginEmailPrefill}`} autoComplete="email" placeholder="you@organization.com" required/></label>
                <label className="login-field">Password<span className="password-input"><input name="password" type={passwordVisible?"text":"password"} minLength={createAccount?8:1} autoComplete={createAccount?"new-password":"current-password"} placeholder={createAccount?"Minimum 8 characters":"Enter your password"} required/><button className="password-toggle" type="button" onClick={()=>setPasswordVisible(visible=>!visible)} aria-label={passwordVisible?"Hide password":"Show password"}>{passwordVisible?<EyeOff size={16}/>:<Eye size={16}/>}</button></span></label>
              </>
            )}
            {!createAccount&&<div className="login-options"><button type="button" className="login-link" onClick={()=>setNotice("Password reset is not configured yet. Contact your workspace administrator.")}>Forgot password?</button></div>}
            {createAccount && signupStep === "otp" && (
              <div className="login-options"><button type="button" className="login-link" onClick={()=>{setSignupStep("details");setOtpCode("");setNotice("")}}>← Back to details</button></div>
            )}
            {notice&&<div className="auth-demo-notice" role="status"><CircleHelp size={16}/><span>{notice}</span></div>}
            <button className="login-submit" type="submit" disabled={submitting}>{submitting?"Please wait...":createAccount?(signupStep==="otp"?"Verify OTP & Create Account":"Send Verification OTP"):"Sign In"}<ChevronRight size={16}/></button>
          </form>
          <div className="login-switch">{createAccount?"Already have an account?":"New to LETHEXA?"}<button className="login-link" onClick={()=>{setCreateAccount(value=>!value);setSignupStep("details");setOtpCode("");setNotice("")}}>{createAccount?"Sign in":"Create Account"}</button></div>
          <div className="auth-divider"><span>OR</span></div>
          <div className="demo-access"><div><strong>Just exploring?</strong><small>Open the synthetic demo workspace. No authentication is performed.</small></div><button type="button" onClick={onEnterDemo}>Explore demo workspace <ChevronRight size={15}/></button></div>
          <div className="auth-config-note"><LockKeyhole size={13}/><span>Sign-in and registration use the LETHEXA backend. Explore demo opens synthetic sample data only.</span></div>
        </div>
      </div>
    </section>
  </main>
}
export function LethexaApp() {
  const [section,setSection]=useState<Section>("Overview");const [requests,setRequests]=useState(seedRequests);const [search,setSearch]=useState("");const [scanning,setScanning]=useState(false);const [scanResult,setScanResult]=useState<DatabaseScanResult|null>(null);const [scanError,setScanError]=useState<string|null>(null);const [preselectedDsrId,setPreselectedDsrId]=useState("");const [mobileNav,setMobileNav]=useState(false);const [demoWorkspaceOpen,setDemoWorkspaceOpen]=useState(false);const [authUser,setAuthUser]=useState<{user_id:string;email:string;role:string}|null>(null);const [authChecking,setAuthChecking]=useState(true);const [review,setReview]=useState<Request|null>(null)
  const [profileMenuOpen,setProfileMenuOpen]=useState(false);const [profileDialog,setProfileDialog]=useState<"profile"|"edit-profile"|"security"|"organization"|"organization-profile"|"members"|"subscription"|"support"|"logout"|null>(null);const [selectedOrganization,setSelectedOrganization]=useState("Acme Corporation");const [orgMenuOpen,setOrgMenuOpen]=useState(false);const [helpOpen,setHelpOpen]=useState(false);const [adminName,setAdminName]=useState("Alex Morgan");const [adminEmail,setAdminEmail]=useState("privacy@acme.example");const [adminInitials,setAdminInitials]=useState("AM");const [adminRole,setAdminRole]=useState("Administrator");const [profileDraft,setProfileDraft]=useState({name:adminName,email:adminEmail});const profileMenuRef=useRef<HTMLDivElement>(null);const orgMenuRef=useRef<HTMLDivElement>(null)
  useEffect(()=>{
    let active = true
    async function restoreSession(){
      try {
        const response = await fetch("/api/auth/me", { cache: "no-store" })
        if (!response.ok) return
        const profile = await response.json()
        if (!active) return
        const allowedOrgRoles = new Set(["ADMIN", "REVIEWER", "OPERATOR", "VIEWER"])
        const hasOrgAccess = profile.org_id && allowedOrgRoles.has(String(profile.org_role || "").toUpperCase())
        if (profile.role !== "admin" && !hasOrgAccess) {
          await fetch("/api/auth/logout", { method: "POST" }).catch(() => undefined)
          return
        }
        setAuthUser(profile)
        setAdminName(profile.email.split("@")[0] || "User")
        setAdminEmail(profile.email)
        setAdminInitials(profile.email.slice(0, 2).toUpperCase())
        setAdminRole(profile.org_role || (profile.role === "admin" ? "ADMIN" : "VIEWER"))
        if (profile.org_name) setSelectedOrganization(profile.org_name)
        setDemoWorkspaceOpen(true)
      } catch {
        // Keep the sign-in screen available when the backend is offline.
      } finally {
        if (active) setAuthChecking(false)
      }
    }
    void restoreSession()
    return () => { active = false }
  },[])
  useEffect(()=>{
    if(!authUser) return
    let active = true
    async function loadLatestPersistedScan(){
      try {
        const res = await fetch("/api/discovery/history?view=latest", { cache: "no-store" })
        if (!res.ok) return
        const data = await res.json().catch(() => null)
        if (!active || !data?.run || !Array.isArray(data.findings)) return
        const r = data.run
        setScanResult({
          module: r.source_name ? `LETHEXA Discovery (${r.source_name})` : "LETHEXA PostgreSQL Discovery",
          scan_status: "completed",
          schema: "public",
          read_only_verified: Boolean(r.read_only_verified),
          tables_scanned: Number(r.tables_scanned ?? 0),
          columns_scanned: Number(r.columns_scanned ?? 0),
          findings_count: Number(r.findings_count ?? data.findings.length),
          flagged_columns_count: Number(r.flagged_columns_count ?? 0),
          sample_size: Number(r.sample_size ?? 100),
          duration_seconds: Number(r.duration_seconds ?? 0),
          findings: data.findings,
        })
      } catch {
        // Ignore if backend or migration 009 is unavailable.
      }
    }
    void loadLatestPersistedScan()
    return () => { active = false }
  },[authUser])
  useEffect(()=>{function onPointerDown(event:PointerEvent){if(!profileMenuRef.current?.contains(event.target as Node))setProfileMenuOpen(false);if(!orgMenuRef.current?.contains(event.target as Node))setOrgMenuOpen(false)}function onKeyDown(event:KeyboardEvent){if(event.key==="Escape"){setProfileMenuOpen(false);setOrgMenuOpen(false);setHelpOpen(false);setProfileDialog(null)}}document.addEventListener("pointerdown",onPointerDown);document.addEventListener("keydown",onKeyDown);return()=>{document.removeEventListener("pointerdown",onPointerDown);document.removeEventListener("keydown",onKeyDown)}},[])
  async function runScan(sourceId?: string){if(scanning)return;setScanning(true);setScanError(null);try{const response=sourceId?await fetch("/api/sources",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({action:"scan",source_id:sourceId}),cache:"no-store"}):await fetch("/api/discovery/database-scan",{method:"POST",cache:"no-store"});const result=await response.json().catch(()=>({}));if(!response.ok)throw new Error(result.detail||`Scan failed (${response.status})`);setScanResult(result as DatabaseScanResult);}catch(error){setScanError(error instanceof Error?error.message:"Unable to complete the database scan.");}finally{setScanning(false)}}
  const plans=[{name:"Starter",credits:10000,features:["Basic PII discovery","Data Map access","DSR request management"]},{name:"Professional",credits:50000,features:["Advanced PII discovery","Complete Data Map","Advanced DSR management","Evidence reports","Priority support"]},{name:"Enterprise",credits:100000,features:["All Professional features","Advanced organisation management","Extended discovery capacity","Enterprise reporting","Dedicated support"]}] as const
  const [selectedPlan,setSelectedPlan]=useState<(typeof plans)[number]["name"]>("Enterprise");const [allocatedCredits,setAllocatedCredits]=useState(10000);const [upgradeOpen,setUpgradeOpen]=useState(false);const [confirmPlan,setConfirmPlan]=useState<(typeof plans)[number]|null>(null);const [planNotice,setPlanNotice]=useState("")
  const creditsUsed=7200;const usagePercent=Math.min(100,Math.round(creditsUsed/allocatedCredits*100));const remainingCredits=Math.max(0,allocatedCredits-creditsUsed)
  const pageMap:Record<Section,string>={"Overview":"OVERVIEW","Data Sources":"DATA INTELLIGENCE","PII discovery":"DATA INTELLIGENCE","Data map":"DATA INTELLIGENCE","DSR requests":"PRIVACY OPERATIONS","AI / RAG":"PRIVACY OPERATIONS","Compliance":"PRIVACY OPERATIONS","Audit log":"PRIVACY OPERATIONS","Evidence reports":"PRIVACY OPERATIONS","Org & Billing":"ADMINISTRATION","Settings":"ADMINISTRATION"}
  if(authChecking)return <main className="lethexa-entry"><section className="login-section"><div className="login-card">Checking your LETHEXA session...</div></section></main>
  if(!demoWorkspaceOpen)return <LoginPage onEnterDemo={()=>setDemoWorkspaceOpen(true)} onAuthenticated={(profile: { user_id: string; email: string; role: string; org_id?: string | null; org_name?: string | null; plan_code?: string | null; org_role?: string })=>{setAuthUser(profile);setAdminName(profile.email.split("@")[0]||"User");setAdminEmail(profile.email);setAdminInitials(profile.email.slice(0,2).toUpperCase());setAdminRole(profile.org_role||(profile.role==="admin"?"ADMIN":"VIEWER"));if(profile.org_name)setSelectedOrganization(profile.org_name);setDemoWorkspaceOpen(true)}}/>
  return <div className="app-shell"><aside className={cn("sidebar",mobileNav&&"sidebar-open")}><div className="sidebar-brand"><Brand/><button className="sidebar-close" onClick={()=>setMobileNav(false)} aria-label="Close navigation"><X size={18}/></button></div><div className="org-menu-wrap" ref={orgMenuRef}><button className="org-switch" aria-haspopup="menu" aria-expanded={orgMenuOpen} onClick={()=>setOrgMenuOpen(open=>!open)}><span className="org-avatar">{selectedOrganization.charAt(0)}</span><span className="org-copy"><strong>{selectedOrganization}</strong><small>{selectedOrganization==="Acme Corporation"?"Enterprise plan":"Workspace"}</small></span><ChevronDown size={14}/></button>{orgMenuOpen&&<div className="org-dropdown" role="menu" aria-label="Organisation menu"><button role="menuitem" onClick={()=>{setOrgMenuOpen(false);setSection("Org & Billing")}}><UserRound size={15}/>Manage Members</button></div>}</div><nav className="side-nav" aria-label="Main navigation">{navigation.map((item,i)=><div key={item.label}>{(i===0||navigation[i-1].group!==item.group)&&<div className="nav-group-label">{item.group}</div>}<button className={cn("nav-item",section===item.label&&"nav-active")} onClick={()=>{setSection(item.label);setReview(null);setMobileNav(false)}}><item.icon size={17}/>{item.label}{item.label==="DSR requests"&&<span className="nav-count">2</span>}</button></div>)}</nav><div className="sidebar-bottom"><div className="plan-card"><div className="plan-row"><span><Zap size={14}/> Discovery credits</span><strong>{usagePercent}%</strong></div><div className="plan-bar" role="progressbar" aria-label="Discovery credit usage" aria-valuemin={0} aria-valuemax={allocatedCredits} aria-valuenow={creditsUsed}><i style={{width:`${usagePercent}%`}}/></div><small>{creditsUsed.toLocaleString()} of {allocatedCredits.toLocaleString()} credits used · {remainingCredits.toLocaleString()} available</small><button type="button" onClick={()=>setUpgradeOpen(true)}>Upgrade plan <ChevronRight size={12}/></button></div><div className="profile-menu-wrap" ref={profileMenuRef}><button className="profile-menu" aria-label="Administrator profile menu" aria-haspopup="menu" aria-expanded={profileMenuOpen} onClick={()=>setProfileMenuOpen(open=>!open)}><span className="profile-avatar">{adminInitials}</span><span className="profile-name"><strong>{adminName}</strong><small>{adminRole}</small></span><MoreHorizontal size={17}/></button>{profileMenuOpen&&<div className="profile-dropdown" role="menu" aria-label="Administrator account actions"><button role="menuitem" onClick={()=>{setProfileMenuOpen(false);setProfileDialog("profile")}}><UserRound size={15}/>My Profile</button><button role="menuitem" onClick={()=>{setProfileMenuOpen(false);setProfileDraft({name:adminName,email:adminEmail});setProfileDialog("edit-profile")}}><Settings size={15}/>Edit Profile</button><button role="menuitem" onClick={()=>{setProfileMenuOpen(false);setSection("Settings");setReview(null);setMobileNav(false)}}><Settings size={15}/>Account Settings</button><button role="menuitem" onClick={()=>{setProfileMenuOpen(false);setProfileDialog("security")}}><LockKeyhole size={15}/>Security Settings</button><button role="menuitem" onClick={()=>{setProfileMenuOpen(false);setHelpOpen(true)}}><LifeBuoy size={15}/>Help &amp; Support</button><span className="profile-dropdown-divider"/><button className="profile-logout" role="menuitem" onClick={()=>{setProfileMenuOpen(false);setProfileDialog("logout")}}><LogOut size={15}/>Logout</button></div>}</div>{profileDialog==="profile"&&<Modal title="My Profile" onClose={()=>setProfileDialog(null)}><div className="account-dialog-profile"><span className="profile-avatar">{adminInitials}</span><div><strong>{adminName}</strong><small>{adminRole}</small></div></div><div className="account-dialog-details"><div><small>Email address</small><strong>{adminEmail}</strong></div><div><small>Organisation</small><strong>{selectedOrganization}</strong></div></div><button className="button button-outline full" onClick={()=>{setProfileDialog(null);setSection("Settings")}}>Manage profile in Settings</button></Modal>}{profileDialog==="edit-profile"&&<Modal title="Edit Profile" onClose={()=>setProfileDialog(null)}><p className="modal-copy">Changes are saved in this browser session only.</p><label className="form-label">Display name<input value={profileDraft.name} onChange={event=>setProfileDraft(draft=>({...draft,name:event.target.value}))}/></label><label className="form-label">Profile information<input value={profileDraft.email} onChange={event=>setProfileDraft(draft=>({...draft,email:event.target.value}))}/></label><div className="dialog-actions"><button className="button button-outline" onClick={()=>setProfileDialog(null)}>Cancel</button><button className="button button-primary" onClick={()=>{setAdminName(profileDraft.name.trim()||"Administrator");setAdminEmail(profileDraft.email);setProfileDialog(null)}}><Check size={15}/>Save changes</button></div></Modal>}{profileDialog==="security"&&<Modal title="Security Settings" onClose={()=>setProfileDialog(null)}><p className="modal-copy">This demo has no connected authentication service. Password changes and account security controls are not available here.</p><div className="security-row"><span className="security-icon"><LockKeyhole size={17}/></span><div><strong>Password management</strong><small>Configure this through your organization&apos;s identity provider.</small></div></div><div className="notice"><ShieldCheck size={15}/>No password is stored or changed by this demo.</div></Modal>}{profileDialog==="organization-profile"&&<Modal title="Organisation Profile" onClose={()=>setProfileDialog(null)}><p className="modal-copy">Demo organisation details for the selected workspace.</p><div className="account-dialog-details"><div><small>Organisation</small><strong>{selectedOrganization}</strong></div><div><small>Domain</small><strong>{selectedOrganization==="Acme Corporation"?"acme.example":"workspace.example"}</strong></div><div><small>Region</small><strong>United States</strong></div><div><small>Plan</small><strong>{selectedOrganization==="Acme Corporation"?"Enterprise":"Demo workspace"}</strong></div></div><div className="notice"><Shield size={15}/>Synthetic organisation profile. No live account data is connected.</div></Modal>}{profileDialog==="members"&&<Modal title="Manage Members" onClose={()=>setProfileDialog(null)}><p className="modal-copy">Sample members in {selectedOrganization}. Member management is demo-only.</p><div className="member-list">{[[adminName,adminEmail,"Administrator"],["Jordan Lee","jordan.lee@example.com","Privacy analyst"],["Sam Rivera","sam.rivera@example.com","Reviewer"]].map(([name,email,role])=><div className="member-row" key={email}><span className="profile-avatar">{name.split(" ").map(part=>part[0]).join("")}</span><span><strong>{name}</strong><small>{email}</small></span><Badge>{role}</Badge></div>)}</div></Modal>}{profileDialog==="subscription"&&<Modal title="Subscription Details" onClose={()=>setProfileDialog(null)}><div className="subscription-summary"><span className="subscription-icon"><Zap size={18}/></span><div><strong>Enterprise Plan</strong><small>Demo subscription · active</small></div><Badge tone="green">Active</Badge></div><div className="account-dialog-details"><div><small>Discovery credits</small><strong>7,200 / 10,000 used</strong></div><div><small>Renewal date</small><strong>November 27, 2025</strong></div><div><small>Included members</small><strong>25 seats</strong></div></div><div className="notice"><CircleHelp size={15}/>Billing is synthetic and no payment method is connected.</div></Modal>}{profileDialog==="organization"&&<Modal title="Switch Organisation" onClose={()=>setProfileDialog(null)}><p className="modal-copy">Choose the organisation you want to work in.</p><div className="organization-options">{["Acme Corporation","Northstar Health","Vertex Financial"].map((organization,index)=><button className={cn("organization-option",selectedOrganization===organization&&"organization-selected")} key={organization} onClick={()=>{setSelectedOrganization(organization);setProfileDialog(null)}}><span className="org-avatar">{organization.charAt(0)}</span><span><strong>{organization}</strong><small>{index===0?"Enterprise plan":"Workspace"}</small></span>{selectedOrganization===organization&&<Check size={16}/>}</button>)}</div></Modal>}{profileDialog==="support"&&<Modal title="Help & Support" onClose={()=>setProfileDialog(null)}><p className="modal-copy">Need a hand with your privacy workspace? Our support team is here to help.</p><div className="support-card"><LifeBuoy size={19}/><div><strong>LETHEXA Support</strong><small>Get help with your account, scans, or privacy workflows.</small></div></div><a className="button button-primary full support-link" href="mailto:support@lethexa.example?subject=LETHEXA%20support">Contact support</a></Modal>}{profileDialog==="logout"&&<Modal title="Confirm Logout?" onClose={()=>setProfileDialog(null)}><p className="modal-copy">Are you sure you want to sign out of LETHEXA?</p><div className="dialog-actions"><button className="button button-outline" onClick={()=>setProfileDialog(null)}>Cancel</button><button className="button button-danger" onClick={async()=>{setProfileDialog(null);try{if(authUser)await fetch("/api/auth/logout",{method:"POST"})}catch{}finally{setAuthUser(null);setDemoWorkspaceOpen(false);setSection("Overview")}}}><LogOut size={15}/>Logout</button></div></Modal>}</div></aside>{mobileNav&&<button className="mobile-scrim" onClick={()=>setMobileNav(false)} aria-label="Close menu"/>}<div className="main-column"><header className="topbar"><button className="mobile-menu" onClick={()=>setMobileNav(true)} aria-label="Open navigation"><Menu size={20}/></button><div className="breadcrumbs"><span>{pageMap[section]}</span><ChevronRight size={13}/><strong>{review?"Review request":section}</strong></div><div className="top-actions"><div className="system-status"><span/>{authUser?"Authenticated admin session":"Synthetic demo mode"}</div><NotificationCenter onNavigate={nextSection=>{setSection(nextSection);setReview(null)}}/><button className="help-button" aria-label="Help Centre" onClick={()=>setHelpOpen(true)}><CircleHelp size={17}/></button><button className="user-chip" onClick={()=>setProfileMenuOpen(open=>!open)} aria-label="Open profile menu" aria-expanded={profileMenuOpen}><span className="profile-avatar">{adminInitials}</span><ChevronDown size={13}/></button></div></header><main className="content">{review?<Review request={review} onBack={()=>setReview(null)} onUpdate={status=>{setRequests(requests.map(r=>r.id===review.id?{...r,status}:r));setReview(null)}}/>:section==="Overview"?<Overview setSection={setSection} requests={requests} isAuthenticated={Boolean(authUser)} userName={adminName}/>:section==="Data Sources"?<DataSourcesPanel/>:section==="PII discovery"?<Discovery onScan={runScan} onScanComplete={setScanResult} onOpenDataMap={()=>setSection("Data map")} scanning={scanning} scanResult={scanResult} scanError={scanError} initialDsrId={preselectedDsrId}/>:section==="Data map"?<DataMap search={search} setSearch={setSearch} scanResult={scanResult}/>:section==="DSR requests"?<DsrRequestsPanel onLocateDsr={id=>{setPreselectedDsrId(id);setSection("PII discovery")}}/>:section==="AI / RAG"?<RagVerificationPanel/>:section==="Compliance"?<ComplianceCenter/>:section==="Audit log"?<AuditLog/>:section==="Evidence reports"?<Evidence requests={requests}/>:section==="Org & Billing"?<OrgBillingRbacPanel/>:<SettingsPage profile={{name:adminName,email:adminEmail,role:adminRole,organization:selectedOrganization,initials:adminInitials}} onBack={()=>setSection("Overview")} onProfileChange={next=>{setAdminName(next.name);setAdminEmail(next.email);setAdminInitials(next.initials);setAdminRole(next.role);setSelectedOrganization(next.organization)}}/>}<footer className="app-footer"><span>LETHEXA <span className="footer-dot">·</span> {authUser?"Authenticated workspace":"Synthetic demo workspace"}</span><span><span className="footer-secure"><CircleHelp size={11}/>{authUser?"Authenticated admin session":"Demo mode · no authentication"} </span> <span className="footer-dot">·</span> Help center</span></footer></main></div>{helpOpen&&<HelpCentre onClose={()=>setHelpOpen(false)}/>}{upgradeOpen&&<Modal title="Upgrade discovery plan" onClose={()=>setUpgradeOpen(false)}><p className="modal-copy">Compare plans and choose a demo plan. Changes update this workspace only; no subscription or payment is created.</p><div className="plan-usage-summary"><div><span>Current plan</span><strong>{selectedPlan} Plan</strong></div><div><span>Credits allocated</span><strong>{allocatedCredits.toLocaleString()}</strong></div><div><span>Credits remaining</span><strong>{remainingCredits.toLocaleString()}</strong></div><div><span>Usage</span><strong>{usagePercent}%</strong></div></div><div className="upgrade-plan-grid">{plans.map(plan=><article className={cn("upgrade-plan-card",selectedPlan===plan.name&&"upgrade-plan-current")} key={plan.name}><div className="upgrade-plan-title"><h3>{plan.name}</h3>{selectedPlan===plan.name&&<Badge>Current plan</Badge>}</div><strong className="upgrade-credit-count">{plan.credits.toLocaleString()} <span>credits</span></strong><ul>{plan.features.map(feature=><li key={feature}><Check size={14}/>{feature}</li>)}</ul><button type="button" className={cn("button",selectedPlan===plan.name?"button-outline":"button-primary")} disabled={selectedPlan===plan.name} onClick={()=>setConfirmPlan(plan)}>{selectedPlan===plan.name?"Selected plan":"Select Plan"}</button></article>)}</div><div className="notice"><CircleHelp size={15}/>Demo-only plan selection. No billing or payment processing.</div><div className="dialog-actions"><button type="button" className="button button-outline" onClick={()=>setUpgradeOpen(false)}>Close</button></div></Modal>}{confirmPlan&&<Modal title="Confirm demo plan change" onClose={()=>setConfirmPlan(null)}><p className="modal-copy">Switch to the <strong>{confirmPlan.name} Plan</strong> with <strong>{confirmPlan.credits.toLocaleString()} discovery credits</strong>?</p><div className="notice"><CircleHelp size={15}/>This is a demo-only change. It will not create a real subscription or charge.</div><div className="dialog-actions"><button type="button" className="button button-outline" onClick={()=>setConfirmPlan(null)}>Cancel</button><button type="button" className="button button-primary" onClick={()=>{setSelectedPlan(confirmPlan.name);setAllocatedCredits(confirmPlan.credits);setConfirmPlan(null);setUpgradeOpen(false);setPlanNotice(`${confirmPlan.name} demo plan selected. No subscription or payment was created.`);window.setTimeout(()=>setPlanNotice(""),4500)}}>Confirm</button></div></Modal>}{planNotice&&<div className="settings-toast" role="status">{planNotice}</div>}</div>
}
