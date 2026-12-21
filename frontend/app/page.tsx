"use client";
import {Waves} from "./landing";
import {PublicAccess,AccessFrame} from "./public-access";
import Runtime from "./runtime";
import {Landing,Monitor,Replay,Copilot,Extra,Feed,usePulse,Chart} from "./workspace";
import {PanelLeft,Network,History,Radio,CalendarDays,GitBranch,ClipboardCheck,ScrollText,Download,ScanLine} from "lucide-react";
import {Security,Recovery,Operations,IncidentTools,PasswordField} from "./operations";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import {
  Activity,
  AlertTriangle,
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  Bell,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Circle,
  Clock3,
  Command,
  Database,
  FileText,
  Gauge,
  LayoutDashboard,
  ListFilter,
  LogOut,
  Menu,
  Plus,
  RefreshCw,
  Search,
  Server,
  Settings,
  ShieldCheck,
  Sparkles,
  Terminal,
  Users,
  X,
  Zap,
} from "lucide-react";

type User = {
  id: number;
  name: string;
  email: string;
  role: string;
  approved?: boolean;
  suspended?: boolean;
  email_verified?: boolean;
  organization?: string;
};
const roleDescriptions: Record<string, string> = {
  admin: "Manage members, services, rules and incident workflows.",
  manager: "Manage services, assign incidents and approve postmortems.",
  engineer: "Investigate incidents, update assigned incidents and contribute runbooks.",
  viewer: "View monitoring, incidents, reports and analytics with read-only access.",
};
type Service = {
  id: number;
  name: string;
  description: string;
  health: string;
  logs: number;
  open_incidents: number;
  last_seen: string | null;
};
type Incident = {
  id: number;
  title: string;
  service: string;
  service_id: number;
  status: string;
  severity: string;
  assignee: string | null;
  assignee_id: number | null;
  revision: number;
  cause: string;
  created_at: string;
  log_count: number;
};
type Log = {
  id: number;
  service: string;
  level: string;
  message: string;
  trace_id: string | null;
  response_time_ms: number | null;
  created_at: string;
};
type Event = {
  id: number;
  actor: string | null;
  kind: string;
  detail: string;
  created_at: string;
};
type Analysis = {
  mode: string;
  report: {
    summary: string;
    hypotheses: { claim: string; evidence: number[] }[];
    steps: string[];
    missing: string;
    documents: { id: number; title: string }[];
    evidence: { id: number; message: string; service: string }[];
  };
};
type Postmortem = {
  incident_id: number;
  title?: string;
  body: string;
  status: string;
  revision: number;
  mode: string;
};
type Detail = Incident & {
  deadline?:string;resolved_at?:string;releases:{revision:string;created_at:string}[];
  events: Event[];
  logs: Log[];
  analysis: Analysis | null;
  postmortem: Postmortem | null;
  jobs: { id: number; kind: string; status: string; error: string | null }[];
};
type Stats = {
  active: number;
  critical: number;
  resolved: number;
  total: number;
  errors: number;
  mtta: number | null;
  mttr: number | null;
  mttd: number | null;
  trend: { time: string; total: number; errors: number }[];
  by_service: { service: string; count: number }[];
  by_severity: { severity: string; count: number }[];
  incident_trend: { time: string; count: number }[];
};
type Rule = {
  id: number;
  name: string;
  kind: string;
  threshold: number;
  window_seconds: number;
  severity: string;
  enabled: boolean;
  service_id: number | null;
};
type Knowledge = {
  id: number;
  title: string;
  body: string;
  created_at: string;
};
const groups=[
 ["Workspace", [["Overview",LayoutDashboard],["Incidents",AlertTriangle],["Live monitoring",Radio],["Log explorer",Terminal],["Services",Server]]],
 ["Intelligence",[["AI Copilot",Sparkles],["Anomaly detection",ScanLine],["Dependency map",Network],["Incident history",History],["Knowledge base",BookOpen]]],
 ["Operations",[["On-call schedule",CalendarDays],["Alerts",Bell],["Deployments",GitBranch],["Approvals",ClipboardCheck]]],
 ["Insights",[["Analytics",Gauge],["Postmortems",FileText],["Reports",Download]]],
 ["Administration",[["Team management",Users],["Settings",Settings],["Audit logs",ScrollText]]]
] as const;
type Page=typeof groups[number][1][number][0];
const dashboardNames: Record<string, string> = {
  admin: "Admin command center",
  manager: "Response dashboard",
  engineer: "My work",
  viewer: "Status dashboard",
};
const stages = [
  "detected",
  "assigned",
  "investigating",
  "mitigated",
  "resolved",
  "closed",
];
const transitions: Record<string, string[]> = {
  detected: [],
  assigned: ["investigating"],
  investigating: ["mitigated", "resolved"],
  mitigated: ["investigating", "resolved"],
  resolved: ["closed"],
  closed: [],
};
const time = (value: string) =>
  new Date(value).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
const duration = (v: number | null | undefined) =>
  v == null
    ? "—"
    : v < 60
      ? Math.max(0, Math.round(v)) + "s"
      : v < 3600
        ? Math.round(v / 60) + "m"
        : (v / 3600).toFixed(1) + "h";
const statusName = (v: string) =>
  v.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const r = await fetch("/api" + path, {
    method,
    credentials: "same-origin",
    cache: "no-store",
    ...(body === undefined
      ? {}
      : {
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }),
  });
  const data = await r.json();
  if (!r.ok)
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : Array.isArray(data.detail)
          ? data.detail.map((v: { msg: string }) => v.msg).join("; ")
          : "Request failed.",
    );
  return data as T;
}
function Pill({ value }: { value: string }) {
  return (
    <span className={"pill " + value.toLowerCase().replaceAll(" ", "-")}>
      <span className="statusdot" />
      {statusName(value)}
    </span>
  );
}
function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="empty">
      <Circle size={22} />
      <p>{children}</p>
    </div>
  );
}
function Btn({
  children,
  onClick,
  primary = false,
  disabled = false,
  type = "button",
  ariaLabel,
}: {
  children: ReactNode;
  onClick?: () => void;
  primary?: boolean;
  disabled?: boolean;
  type?: "submit" | "button";
  ariaLabel?: string;
}) {
  return (
    <button
      type={type}
      aria-label={ariaLabel}
      className={"btn" + (primary ? " primary" : "")}
      onClick={onClick}
      disabled={disabled}
    >
      {children}
    </button>
  );
}
function Card({
  title,
  sub,
  children,
  action,
}: {
  title: string;
  sub?: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2>{title}</h2>
          {sub && <p>{sub}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}
function Modal({
  title,
  children,
  close,
}: {
  title: string;
  children: ReactNode;
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    node.showModal();
    return () => node.close();
  }, []);
  return (
      <dialog ref={dialog} aria-label={title} className="modal" onCancel={(event) => { event.preventDefault(); close(); }}>
        <div className="card-head">
          <h2>{title}</h2>
          <button className="icon-button" aria-label="Close" onClick={close}>
            <X size={19} />
          </button>
        </div>
        {children}
      </dialog>
  );
}
function fieldMap(form: HTMLFormElement) {
  return Object.fromEntries(new FormData(form));
}
export default function Home() {
  const cloud=process.env.NEXT_PUBLIC_WORKSPACES==="true";
  const [user, setUser] = useState<User | null>(null),
    [loading, setLoading] = useState(true),
    [signin, setSignin] = useState(true),
    [ai, setAi] = useState(false);
  const [page, setPage] = useState<Page>("Overview"),
    [services, setServices] = useState<Service[]>([]),
    [incidents, setIncidents] = useState<Incident[]>([]),
    [stats, setStats] = useState<Stats | null>(null),
    [team, setTeam] = useState<User[]>([]);
  const [detail, setDetail] = useState<Detail | null>(null),
    [selected, setSelected] = useState<number | null>(null),
    [logs, setLogs] = useState<Log[]>([]),
    [docs, setDocs] = useState<Knowledge[]>([]),
    [rules, setRules] = useState<Rule[]>([]),
    [postmortems, setPostmortems] = useState<Postmortem[]>([]);
  const [editingMember, setEditingMember] = useState<User | null>(null);
  const [connected, setConnected] = useState(false),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState(""),
    [error, setError] = useState(""),
    [modal, setModal] = useState(""),
    [search, setSearch] = useState(""),
    [filter, setFilter] = useState("All"),
    [mobileNav, setMobileNav] = useState(false);
  const [practice,setPractice]=useState<{samples:{level:string;message:string;response_time_ms:number;status_code:number}[];matches:{name:string;severity:string}[]}>();
  const [logService, setLogService] = useState(""),
    [logLevel, setLogLevel] = useState(""),
    [logHours, setLogHours] = useState("24"),
    [logSearch, setLogSearch] = useState(""),
    [apiKey, setApiKey] = useState(""),
    [simService, setSimService] = useState(""),
    [scenario, setScenario] = useState("failure");
  const canManage = user?.role === "admin" || user?.role === "manager";
  const canEdit = user?.role !== "viewer";
  const [auth,showAuth]=useState(false),[compact,collapse]=useState(false),[query,find]=useState("");
  const {data:live,error:pulseError}=usePulse(!!user,stats);
  const allowed=(name:Page)=>["Team management","Audit logs"].includes(name)?user?.role==="admin":["Settings","Approvals","On-call schedule"].includes(name)?canManage:name!=="AI Copilot"||canEdit;
  useEffect(()=>{
    function shortcut(e:KeyboardEvent){if(user&&(e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==="k"){e.preventDefault();if(!modal){find("");setModal("Search")}}}
    window.addEventListener("keydown",shortcut);return()=>window.removeEventListener("keydown",shortcut)
  },[user,modal]);
  useEffect(()=>{if(!notice)return;const id=setTimeout(()=>setNotice(""),5000);return()=>clearTimeout(id)},[notice]);
  const load = useCallback(async () => {
    const [s, i, a, t] = await Promise.all([
      api<Service[]>("/services"),
      api<Incident[]>("/incidents"),
      api<Stats>("/analytics"),
      api<User[]>("/team"),
    ]);
    setServices(s);
    setIncidents(i);
    setStats(a);
    setTeam(t);
    setUser((account) => {
      const member = t.find((item) => item.id === account?.id);
      return account && member && account.role !== member.role
        ? { ...account, role: member.role }
        : account;
    });
  }, []);
  const sectionRequest = useRef(0);
  const loadSection = useCallback(
    async (section: Page, id: number | null) => {
      const request = ++sectionRequest.current;
      const latest = () => request === sectionRequest.current;
      if (section === "Incidents" && id) {
        const data = await api<Detail>("/incidents/" + id);
        if (latest()) setDetail(data);
      }
      if (section === "Log explorer") {
        const params = new URLSearchParams();
        if (logService) params.set("service_id", logService);
        if (logLevel) params.set("level", logLevel);
        if (logSearch) params.set("q", logSearch);
        if (logHours) params.set("hours", logHours);
        const data = await api<Log[]>("/logs?" + params);
        if (latest()) setLogs(data);
      }
      if (section === "Knowledge base") {
        const data = await api<Knowledge[]>("/documents");
        if (latest()) setDocs(data);
      }
      if (section === "Settings") {
        const data = await api<Rule[]>("/rules");
        if (latest()) setRules(data);
      }
      if (section === "Postmortems" || section === "Overview") {
        const data = await api<Postmortem[]>("/postmortems");
        if (latest()) setPostmortems(data);
      }
    },
    [logService, logLevel, logSearch, logHours],
  );
  useEffect(() => {
    Promise.all([
      api<User>("/auth/me").catch(() => null),
      api<{ demo_mode: boolean; ai_configured: boolean }>("/health").catch(
        () => null,
      ),
    ]).then(([account, health]) => {
      showAuth(/^#(reset|verify)=/.test(location.hash));
      setUser(/^#(reset|verify)=/.test(location.hash)?null:account);
      if (health) {
        setAi(health.ai_configured);
      }
      setLoading(false);
    });
  }, []);
  useEffect(() => {
    if (user) load().catch((e) => setError(e.message));
  }, [user, load]);
  useEffect(() => {
    if (user) loadSection(page, selected).catch((e) => setError(e.message));
  }, [user, page, selected, loadSection]);
  useEffect(() => {
    if (user && !allowed(page)) {
      setPage("Overview");
      setModal("");
    }
  }, [user, canManage, page]);
  useEffect(() => {
    if (!user) return;
    let socket: WebSocket;
    let timeout: ReturnType<typeof setTimeout>;
    let closed = false;
    const connect = () => {
      const wsUrl =
        process.env.NEXT_PUBLIC_WS_URL ||
        (location.protocol === "https:" ? "wss://"+location.host+"/ws" : "ws://"+location.hostname+":8000/ws");
      socket = new WebSocket(wsUrl);
      socket.onopen = () => setConnected(true);
      socket.onmessage = () => {
        load().catch(() => {});
        if (
          !document.querySelector("form:focus-within") &&
          !document.querySelector("dialog[open]")
        )
          loadSection(page, selected).catch(() => {});
      };
      socket.onclose = (event) => {
        if(!closed && event.code===1008) {fetch("/api/auth/me").then(r=>{if(r.status===401)location.reload()});}
        setConnected(false);
        if (!closed) timeout = setTimeout(connect, 3000);
      };
      socket.onerror = () => socket.close();
    };
    connect();
    return () => {
      closed = true;
      clearTimeout(timeout);
      socket?.close();
      setConnected(false);
    };
  }, [user, page, selected, load, loadSection]);
  const go = (next: Page) => {
    setModal("");setMobileNav(false);
    if(next==="AI Copilot"){newModal(next);return}
    setPage(next);
    setSelected(null);
    setDetail(null);
    setSearch("");
    setFilter("All");
    setMobileNav(false);window.scrollTo(0,0);
  };
  const openIncident = (id: number) => {
    setModal("");setPage("Incidents");
    window.scrollTo(0,0);setSelected(id);
    setDetail(null);
    setMobileNav(false);
  };
  const action = async (work: () => Promise<void>, success = "") => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await work();
      if (success) setNotice(success);
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Operation failed.");
      return false;
    } finally {
      setBusy(false);
    }
  };
  const refresh = async () => {
    await load();
    await loadSection(page, selected);
  };
  const mutate = async (
    path: string,
    method: string,
    body: unknown,
    success: string,
  ) =>
    action(async () => {
      await api(path, method, body);
      await refresh();
      setModal("");
    }, success);
  const submitAuth = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const body = fieldMap(event.currentTarget);
    action(
      async () => {
        if (signin) {
          setUser(await api<User>("/auth/login", "POST", body));
        } else {
          await api("/auth/register", "POST", body);
          setSignin(true);
        }
      },
      signin ? "" : "Check your email for the verification link. Sign in after verification and administrator approval.",
    );
  };
  const simulate = () =>
    action(
      async () => {
        const id = Number(simService || services[0]?.id);
        if (!id) throw new Error("Register a service first.");
        const response = await api<{ incident_id: number | null }>(
          "/simulate/" + id + "?scenario=" + scenario,
          "POST",
        );
        await load();
        setModal("");
        if (response.incident_id) openIncident(response.incident_id);
      },
      scenario === "recovery"
        ? "Recovery signals received."
        : "Simulation sent. Detection rules evaluated.",
    );
  const newModal = (name: string) => {
    setError("");
    setApiKey("");
    setPractice(undefined);
    setModal(name);
  };
  const logout = () =>
    action(async () => {
      await api("/auth/logout", "POST");
      if(cloud){location.replace("/");return}
      setUser(null);
      setDetail(null);
      setSelected(null);
      setPage("Overview");
      setServices([]);
      setIncidents([]);
      setStats(null);
      setTeam([]);
      setDocs([]);
      setRules([]);
      setLogs([]);
      setPostmortems([]);
    });
  if (loading)
    return (
      <div className="loading">
        <Zap size={28} /> Loading LogIT…
      </div>
    );
  if(!user&&!auth)return <Landing enter={login=>{setSignin(login);showAuth(true)}}/>;
  if(!user&&cloud)return <PublicAccess signin={signin} home={()=>showAuth(false)} done={()=>location.replace("/")}/>;
  if (!user)
    return (
      <AccessFrame home={()=>showAuth(false)}>
          <p className="eyebrow">WORKSPACE ACCESS</p>
          <h1>{signin ? "Welcome back" : "Create your account"}</h1>
          <p className="muted">
            {signin
              ? "Sign in to your incident command center."
              : "Register for LogIT. Your administrator will review your access."}
          </p>
          <Recovery />
          <form onSubmit={submitAuth}>
            {!signin && (
                <label>
                  Full name
                  <input name="name" required minLength={2} />
                </label>
            )}
            <label>
              Email address
              <input name="email" type="email" required autoComplete="email" />
            </label>
            <PasswordField label="Password" autoComplete={signin?"current-password":"new-password"}/>
            {signin&&<label>Authenticator code (if enabled)<input name="code" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}"/></label>}
            <Btn primary type="submit" disabled={busy}>
              {signin ? "Sign in" : "Sign up"}
              <ArrowRight size={16} />
            </Btn>
          </form>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          {notice && <p role="status" className="notice">{notice}</p>}
          <button
            className="text-link"
            onClick={() => {
              setSignin(!signin);
              setError("");
              setNotice("");
            }}
          >
            {signin ? "Create an account" : "Back to sign in"}
          </button>
      </AccessFrame>
    );
  const active = incidents.filter(
    (i) => i.status !== "resolved" && i.status !== "closed",
  );
  const healthy = services.filter((s) => s.health === "operational").length;
  const myIncidents = active.filter((i) => i.assignee_id === user.id);
  const unassigned = active.filter((i) => !i.assignee_id);
  const drafts = postmortems.filter((p) => p.status === "draft");
  const urgent = active.filter((i) => i.severity === "critical" || i.severity === "high");
  const filtered = incidents.filter(
    (i) =>
      (filter === "All" ||
        (filter === "Active" && active.includes(i)) ||
        (filter === "Resolved" && !active.includes(i)) ||
        i.severity === filter.toLowerCase()) &&
      (i.title + " " + i.service + " " + (i.assignee || ""))
        .toLowerCase()
        .includes(search.toLowerCase()),
  );
  const incidentTable = (rows: Incident[], short = false) => (
    <div className="table-wrap incident-list">
      <table>
        <thead>
          <tr>
            <th>Incident</th>
            <th>Severity</th>
            <th>Status</th>
            {!short && <th>Assignee</th>}
            <th>Detected</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((i) => (
            <tr key={i.id}>
              <td>
                <button className="row-link" onClick={() => openIncident(i.id)}>
                  <span className="tiny muted">
                    INC-{String(i.id).padStart(4, "0")}
                  </span>
                  <strong>{i.title}</strong>
                  <span className="muted tiny">{i.service}</span>
                </button>
              </td>
              <td>
                <Pill value={i.severity} /> P{["critical","high","medium","low"].indexOf(i.severity)+1}
              </td>
              <td>
                <Pill value={i.status} />
              </td>
              {!short && <td className="incident-owner">{i.assignee || "Unassigned"}</td>}
              <td className="muted tiny">{time(i.created_at)}</td>
              <td>
                <button
                  aria-label={"Open " + i.title}
                  className="icon-button"
                  onClick={() => openIncident(i.id)}
                >
                  <ChevronRight size={18} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <Empty>No incidents match this view.</Empty>}
    </div>
  );
  const logTable = (rows: Log[]) => (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Time</th>
            <th>Level</th>
            <th>Service</th>
            <th>Message</th>
            <th>Latency</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((l) => (
            <tr key={l.id}>
              <td className="tiny muted">{time(l.created_at)}</td>
              <td>
                <Pill value={l.level} />
              </td>
              <td>{l.service}</td>
              <td>
                <span className="log-message">{l.message}</span>
                <span className="tiny muted log-trace">
                  #{l.id} {l.trace_id || ""}
                </span>
              </td>
              <td>
                {l.response_time_ms == null ? "—" : l.response_time_ms + "ms"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && <Empty>No log events found.</Empty>}
    </div>
  );
  const metric = (
    label: string,
    value: ReactNode,
    Icon: typeof Activity,
    description: string,
    tone = "",
  ) => (
    <div className="metric">
      <div className="metric-top">
        <span>{label}</span>
        <div className={"metric-icon " + tone}>
          <Icon size={17} />
        </div>
      </div>
      <strong>{value}</strong>
      <p>{description}</p>
    </div>
  );
  const serviceHealth = (
    <Card title="Service health" sub="Live infrastructure status" action={
      <button className="text-link" onClick={() => go("Services")}>View services <ArrowRight size={13} /></button>
    }>
      <div className="service-list">
        {services.map((s) => (
          <div key={s.id} className="service-row">
            <div className="service-icon"><Server size={17} /></div>
            <div><strong>{s.name}</strong><p>{s.description}</p></div>
            <Pill value={s.health} />
          </div>
        ))}
        {!services.length && <Empty>No monitored services yet.</Empty>}
      </div>
      <div className="health-footer"><ShieldCheck size={17} /> {healthy} of {services.length} services operational</div>
    </Card>
  );
  const overview = (
    <>
      <div className="hero-banner">
        <div>
          <p className="eyebrow">ADMINISTRATOR WORKSPACE</p>
          <h1>Admin command center</h1>
          <p>Manage your organization, access permissions, infrastructure and incident response.</p>
        </div>
        <Waves/><div className="hero-pulse">
          <Activity size={70} />
        </div>
      </div>
      <Runtime/>
      <section className="metrics">
        {metric(
          "Active incidents",
          stats?.active ?? 0,
          AlertTriangle,
          "Requires team attention",
          "orange",
        )}
        {metric(
          "Services online",
          healthy + " / " + services.length,
          Server,
          "Operational services",
          "teal",
        )}
        {metric(
          "Critical incidents",
          stats?.critical ?? 0,
          Activity,
          "Active P1 incidents",
          "rose",
        )}
        {metric(
          "Mean resolution",
          duration(stats?.mttr),
          Clock3,
          "Across resolved incidents",
          "blue",
        )}
      </section>
      <Card title="Workspace management" sub="Admin controls for your organization">
        <div className="role-shortcuts">
          <button onClick={() => go("Team management")}><Users size={20} /><span><strong>Manage team</strong><small>{team.filter((member) => member.approved !== false).length} members · {team.filter((member) => member.approved === false).length} awaiting approval</small></span><ChevronRight size={16} /></button>
          <button onClick={() => newModal("service")}><Server size={20} /><span><strong>Register service</strong><small>Connect monitored infrastructure</small></span><ChevronRight size={16} /></button>
          <button onClick={() => go("Settings")}><Bell size={20} /><span><strong>Alert configuration</strong><small>Detection rules and thresholds</small></span><ChevronRight size={16} /></button>
          <button onClick={() => go("Postmortems")}><FileText size={20} /><span><strong>Review postmortems</strong><small>{drafts.length} awaiting approval</small></span><ChevronRight size={16} /></button>
        </div>
      </Card>
      <div className="dashboard-grid">
        <Card
          title="Traffic & errors"
          sub="Hourly log activity · Last 24 hours"
          action={
            <div className="chart-legend">
              <span>
                <i /> Events
              </span>
              <span>
                <i className="orange-dot" /> Errors
              </span>
            </div>
          }
        >
          <div className="chart">
            <div className="chart-grid">
              <span>Events</span>
              <span></span>
              <span></span>
              <span></span>
            </div>
            <div className="bars">
              {(stats?.trend || []).map((t) => {
                const max = Math.max(
                  1,
                  ...(stats?.trend || []).map((x) => x.total),
                );
                return (
                  <div key={t.time} className="bar-column">
                    <div
                      className="bar"
                      title={t.total + " events; " + t.errors + " errors"}
                      style={{
                        height: Math.max(3, (t.total / max) * 100) + "%",
                      }}
                    >
                      <div
                        className="error-bar"
                        style={{
                          height: (t.errors / Math.max(t.total, 1)) * 100 + "%",
                        }}
                      />
                    </div>
                    <small>
                      {new Date(t.time).toLocaleTimeString(undefined, {
                        hour: "numeric",
                      })}
                    </small>
                  </div>
                );
              })}
              {!stats?.trend.length && (
                <Empty>Waiting for application logs.</Empty>
              )}
            </div>
          </div>
        </Card>
        {serviceHealth}
      </div>
      <Card
        title="Recent incidents"
        sub="Latest detected issues across your services"
        action={
          <button className="text-link" onClick={() => go("Incidents")}>
            View all <ArrowRight size={14} />
          </button>
        }
      >
        {incidentTable(incidents.slice(0, 5), true)}
      </Card>
    </>
  );
  const managerOverview = (
    <>
      <div className="hero-banner role-hero manager-hero"><div><p className="eyebrow">INCIDENT MANAGER</p><h1>Response dashboard</h1><p>Prioritize incidents, coordinate responders and review recovery outcomes.</p></div><Waves/><div className="hero-pulse"><Users size={64} /></div></div>
      <section className="metrics">
        {metric("Awaiting assignment", unassigned.length, Users, "Incidents without an owner", "orange")}
        {metric("High priority", urgent.length, AlertTriangle, "Active critical or high incidents", "rose")}
        {metric("Mean resolution", duration(stats?.mttr), Clock3, "Across resolved incidents", "blue")}
        {metric("Pending reviews", drafts.length, FileText, "Postmortems awaiting approval", "teal")}
      </section>
      <Card title="Assignment queue" sub="Assign responders to incidents awaiting ownership" action={<Btn onClick={() => go("Incidents")}>All incidents <ArrowRight size={14} /></Btn>}>
        {incidentTable(unassigned)}
      </Card>
      <div className="dashboard-grid">
        <Card title="Responder workload" sub="Active incidents assigned to each responder">
          {team.filter((member) => member.role !== "viewer").map((member) => (
            <div className="service-row" key={member.id}><div className="avatar">{member.name.slice(0, 2).toUpperCase()}</div><div><strong>{member.name}</strong><p>{statusName(member.role)}</p></div><strong>{active.filter((i) => i.assignee_id === member.id).length} active</strong></div>
          ))}
        </Card>
        <Card title="Postmortem approvals" sub="Review investigation outcomes" action={<button className="text-link" onClick={() => go("Postmortems")}>View reports <ArrowRight size={14} /></button>}>
          {drafts.map((p) => <div className="service-row" key={p.incident_id}><div className="service-icon"><FileText size={17} /></div><div><strong>{p.title}</strong><p>Draft awaiting approval</p></div><Btn onClick={() => openIncident(p.incident_id)}>Review</Btn></div>)}
          {!drafts.length && <Empty>All caught up on postmortem reviews.</Empty>}
        </Card>
      </div>
      <Card title="Priority incidents" sub="High and critical incidents requiring attention">{incidentTable(urgent)}</Card>
      {serviceHealth}
    </>
  );
  const engineerOverview = (
    <>
      <div className="hero-banner role-hero engineer-hero"><div><p className="eyebrow">ENGINEER WORKSPACE</p><h1>My work</h1><p>Welcome, {user.name.split(" ")[0]}. Investigate assigned incidents, inspect evidence and document recovery.</p></div><Waves/><div className="hero-pulse"><Terminal size={64} /></div></div>
      <section className="metrics">
        {metric("Assigned to me", myIncidents.length, AlertTriangle, "Your active incidents", "orange")}
        {metric("Investigating", myIncidents.filter((i) => i.status === "investigating").length, Search, "Currently in progress", "blue")}
        {metric("Mitigated", myIncidents.filter((i) => i.status === "mitigated").length, ShieldCheck, "Awaiting resolution", "teal")}
        {metric("My resolved incidents", incidents.filter((i) => i.assignee_id === user.id && !active.includes(i)).length, CheckCircle2, "In recent incident history")}
      </section>
      <Card title="My assigned incidents" sub="Open an assigned incident to investigate and update its status" action={<button className="text-link" onClick={() => go("Incidents")}>All incidents <ArrowRight size={14} /></button>}>
        {myIncidents.length ? incidentTable(myIncidents) : <Empty>No active incidents are assigned to you.</Empty>}
      </Card>
      <div className="dashboard-grid">
        <Card title="Investigation tools" sub="Find evidence and share troubleshooting knowledge">
          <div className="role-shortcuts single-column">
            <button onClick={() => go("Log explorer")}><Terminal size={20} /><span><strong>Explore logs</strong><small>Search errors and trace IDs</small></span><ChevronRight size={16} /></button>
            <button onClick={() => go("Knowledge base")}><BookOpen size={20} /><span><strong>Runbooks</strong><small>Read or contribute troubleshooting guides</small></span><ChevronRight size={16} /></button>
            <button onClick={() => go("Postmortems")}><FileText size={20} /><span><strong>Postmortems</strong><small>Review and contribute findings</small></span><ChevronRight size={16} /></button>
          </div>
        </Card>
        {serviceHealth}
      </div>
    </>
  );
  const viewerOverview = (
    <>
      <div className="hero-banner role-hero viewer-hero"><div><p className="eyebrow">READ-ONLY WORKSPACE</p><h1>Status dashboard</h1><p>Follow service availability, current incidents and response performance.</p></div><Waves/><div className="hero-pulse"><ShieldCheck size={64} /></div></div>
      <section className="metrics">
        {metric("Services operational", healthy + " / " + services.length, Server, "Current service availability", "teal")}
        {metric("Active incidents", stats?.active ?? 0, AlertTriangle, "Across monitored services", "orange")}
        {metric("Resolved incidents", stats?.resolved ?? 0, CheckCircle2, "All-time resolved or closed", "blue")}
        {metric("Mean resolution", duration(stats?.mttr), Clock3, "Across resolved incidents")}
      </section>
      {serviceHealth}
      <Card title="Current incidents" sub="Read the latest incident updates" action={<button className="text-link" onClick={() => go("Incidents")}>Incident history <ArrowRight size={14} /></button>}>{incidentTable(active, true)}</Card>
      <Card title="Response performance" sub="Organization-wide incident metrics" action={<Btn onClick={() => go("Analytics")}>View analytics <ArrowRight size={14} /></Btn>}>
        <div className="role-shortcuts"><div className="read-stat"><Clock3 size={20} /><span><strong>{duration(stats?.mtta)}</strong><small>Mean time to acknowledge</small></span></div><div className="read-stat"><CheckCircle2 size={20} /><span><strong>{duration(stats?.mttr)}</strong><small>Mean time to resolve</small></span></div></div>
      </Card>
    </>
  );
  const detailView = detail && (
    <>
      <div className="detail-top">
        <button className="text-link" onClick={() => go("Incidents")}>
          ‹ All incidents
        </button>
        <Pill value={detail.severity} /> P{["critical","high","medium","low"].indexOf(detail.severity)+1}
        <Pill value={detail.status} />
      </div>
      <h1 className="detail-title">{detail.title}</h1>
      <p className="muted">
        INC-{String(detail.id).padStart(4, "0")} · {detail.service} ·{" "}
        {time(detail.created_at)} · {detail.assignee || "Unassigned"}
      </p>
      <div className="detail-actions">
        {canManage && detail.status !== "closed" && (
          <Btn onClick={() => newModal("assign")}>Assign engineer</Btn>
        )}
        {(canManage || (user.role === "engineer" && detail.assignee_id === user.id)) && transitions[detail.status]?.length > 0 && (
          <Btn primary onClick={() => newModal("status")}>
            Update status
          </Btn>
        )}
        {canEdit && (
          <Btn
            disabled={busy}
            onClick={() =>
              mutate(
                "/incidents/" + detail.id + "/investigate",
                "POST",
                undefined,
                "Investigation queued.",
              )
            }
          >
            <Sparkles size={16} /> Investigate
          </Btn>
        )}
        <Btn disabled={busy} onClick={() => action(refresh)}>
          <RefreshCw size={15} /> Refresh
        </Btn>
      </div>
      <Replay key={"replay"+detail.id} detail={detail}/><IncidentTools key={detail.id} id={detail.id} user={user} open={openIncident}/>
      <div className="dashboard-grid detail-grid">
        <Card
          title="Investigation assistant"
          sub={
            detail.analysis?.mode === "model"
              ? "Model analysis with log references"
              : "Evidence report · model configuration optional"
          }
          action={
            <span className="ai-icon">
              <Sparkles size={20} />
            </span>
          }
        >
          {detail.jobs[0]?.kind === "investigate" &&
            ["queued", "running"].includes(detail.jobs[0].status) && (
              <p className="muted">Investigation {detail.jobs[0].status}…</p>
            )}
          {detail.analysis ? (
            <div className="analysis">
              <p>{detail.analysis.report.summary}</p>
              <h3>Potential causes</h3>
              {detail.analysis.report.hypotheses.map((h, i) => (
                <div className="hypothesis" key={i}>
                  <p>{h.claim}</p>
                  <div className="evidence-tags">
                    {h.evidence.map((id) => (
                      <a key={id} href={"#evidence-" + id}>Log #{id}</a>
                    ))}
                  </div>
                </div>
              ))}
              <h3>Investigation steps</h3>
              {detail.analysis.report.steps.map((s, i) => (
                <p key={i} className="step">
                  <CheckCircle2 size={15} />
                  {s}
                </p>
              ))}
              <h3>Missing evidence</h3>
              <p className="muted">{detail.analysis.report.missing}</p>
              <h3>Retrieved knowledge</h3>
              {detail.analysis.report.documents.length ? (
                detail.analysis.report.documents.map((d) => (
                  <p className="step" key={d.id}>
                    <BookOpen size={15} />
                    {d.title}
                  </p>
                ))
              ) : (
                <p className="muted">No matching runbooks.</p>
              )}
              <h3>Supporting logs</h3>
              {detail.analysis.report.evidence.map((l) => (
                <p className="tiny muted evidence-target" id={"evidence-"+l.id} tabIndex={-1} key={l.id}>
                  #{l.id} {l.service} · {l.message}
                </p>
              ))}
            </div>
          ) : (
            <Empty>
              {detail.jobs.some(
                (j) => j.status === "failed" && j.kind === "investigate",
              )
                ? "Analysis failed. Retry investigation."
                : "Investigation is queued or processing."}
            </Empty>
          )}
        </Card>
        <Card
          title="Incident timeline"
          sub="Recorded actions and status changes"
        >
          <div className="timeline">
            {detail.events.map((e) => (
              <div key={e.id}>
                <i />
                <section>
                  <strong>{e.actor || "System"}</strong>
                  <p>{e.detail}</p>
                  <small>{time(e.created_at)}</small>
                </section>
              </div>
            ))}
          </div>
          {canEdit && (
            <form
              className="note-form"
              onSubmit={(e) => {
                e.preventDefault();
                const f = e.currentTarget;
                const data = fieldMap(f);
                mutate(
                  "/incidents/" + detail.id + "/notes",
                  "POST",
                  data,
                  "Note added.",
                ).then((saved) => { if (saved) f.reset(); });
              }}
            >
              <label>
                Investigation note
                <textarea name="detail" required maxLength={2000} rows={3} />
              </label>
              <Btn primary type="submit" disabled={busy}>
                Add note
              </Btn>
            </form>
          )}
        </Card>
      </div>
      <Card title="Evidence logs" sub="Events associated with this incident">
        {logTable(detail.logs)}
      </Card>
      {(detail.status === "resolved" || detail.status === "closed") && (
        <Card
          title="Postmortem"
          sub="Review the draft before approving the report"
        >
          {detail.postmortem ? (
            <>
              <div className="detail-actions">
                <Pill value={detail.postmortem.status} />
                <span className="muted tiny">{detail.postmortem.mode}</span>
                {detail.postmortem.status === "draft" && canEdit && (
                  <Btn onClick={() => newModal("postmortem")}>Review draft</Btn>
                )}
              </div>
              <pre className="report">{detail.postmortem.body}</pre>
            </>
          ) : (
            <>
              <p className="muted">Draft generation is queued.</p>
              {canEdit && (
                <Btn
                  onClick={() =>
                    mutate(
                      "/incidents/" + detail.id + "/postmortem",
                      "POST",
                      undefined,
                      "Draft queued.",
                    )
                  }
                >
                  Retry generation
                </Btn>
              )}
            </>
          )}
        </Card>
      )}
    </>
  );
  const content = () => {
    if(!allowed(page))return <Empty>Access unavailable for this role.</Empty>
    const extra=live?<Extra page={page} data={live} services={services} incidents={incidents} open={openIncident}/>:<div className="skeleton" role="status">Loading data…</div>;
    if(page==="Overview")return <>{user.role==="manager"?managerOverview:user.role==="engineer"?engineerOverview:user.role==="viewer"?viewerOverview:overview}
      {!!stats?.incident_trend.length&&<Chart title="Incident trend" times={stats.incident_trend.map(s=>s.time)} values={stats.incident_trend.map(s=>s.count)} unit="incidents"/>}{extra}</>;
    if(page==="Live monitoring")return <>{user.role==="admin"&&<Runtime/>}<Monitor services={services} version={stats}/><Btn onClick={()=>go("Log explorer")}>Explore live logs</Btn></>;
    if(page==="Incident history")return <Card title="Resolved and closed · latest 200 incidents">{incidentTable(incidents.filter(i=>!active.includes(i)))}</Card>;
    if(page==="Reports")return <Card title="Download incident reports">{!incidents.length&&<Empty>No incidents yet.</Empty>}{incidents.map(i=><div className="service-row" key={i.id}><strong>INC-{i.id} · {i.title}</strong><a download href={"/api/incidents/"+i.id+"/export"}>Markdown ↓</a></div>)}</Card>;
    if(page==="Approvals"||page==="Dependency map")return extra;
    if(["Anomaly detection","On-call schedule","Deployments","Alerts","Audit logs"].includes(page))return <>{page==="Deployments"&&extra}{page==="Alerts"&&live&&<section className="card"><h2>Incident notifications</h2><Feed pulse={live.pulse} open={openIncident}/></section>}{(page!=="Deployments"||canManage)&&<Operations key={page} view={page} user={user} team={team}/>}</>;
    if (page === "Incidents")
      return selected ? (
        detailView || <Empty>Loading incident…</Empty>
      ) : (
        <Card
          title="Incident queue"
          sub={canManage ? "Review, assign and track detected production issues" : "Inspect incidents and track response progress"}
          action={
            <div className="inline-filters">
              <Search size={16} />
              <input
                aria-label="Search incidents"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search incidents"
              />
              <select
                aria-label="Filter incidents"
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
              >
                {[
                  "All",
                  "Active",
                  "Resolved",
                  "Critical",
                  "High",
                  "Medium",
                  "Low",
                ].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </div>
          }
        >
          {incidentTable(filtered)}
        </Card>
      );
    if (page === "Services")
      return (
        <>
          <div className="section-intro">
            <h2>Monitored services</h2>
            {canManage && (
              <Btn primary onClick={() => newModal("service")}>
                <Plus size={16} /> Register service
              </Btn>
            )}
          </div>
          <div className="service-cards">
            {services.map((s) => (
              <Card
                key={s.id}
                title={s.name}
                sub={s.description}
                action={<Pill value={s.health} />}
              >
                <div className="service-metrics">
                  <div>
                    <span>Events</span>
                    <strong>{s.logs}</strong>
                  </div>
                  <div>
                    <span>Open incidents</span>
                    <strong>{s.open_incidents}</strong>
                  </div>
                </div>
                <p className="muted tiny">
                  Last seen {s.last_seen ? time(s.last_seen) : "—"}
                </p>
                {canEdit && (
                  <Btn
                    onClick={() => {
                      setSimService(String(s.id));
                      setScenario("failure");
                      newModal("simulate");
                    }}
                  >
                    <Zap size={15} /> Simulate failure
                  </Btn>
                )}
              </Card>
            ))}
          </div>
          {!services.length && (
            <Empty>Register your first monitored service.</Empty>
          )}
        </>
      );
    if (page === "Log explorer")
      return (
        <Card
          title="Live log explorer"
          sub="Search the most recent 150 events"
          action={
            <Btn onClick={() => action(refresh)}>
              <RefreshCw size={15} /> Refresh
            </Btn>
          }
        >
          <div className="log-filters">
            <label>
              Service
              <select
                value={logService}
                onChange={(e) => setLogService(e.target.value)}
              >
                <option value="">All services</option>
                {services.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Level
              <select
                value={logLevel}
                onChange={(e) => setLogLevel(e.target.value)}
              >
                <option value="">All levels</option>
                {["INFO", "WARN", "ERROR"].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
            <label>
              Time range
              <select
                value={logHours}
                onChange={(e) => setLogHours(e.target.value)}
              >
                <option value="1">Last hour</option>
                <option value="24">Last 24 hours</option>
                <option value="168">Last 7 days</option>
                <option value="">All history</option>
              </select>
            </label>
            <label>
              Search logs
              <input
                placeholder="Message or trace ID"
                value={logSearch}
                onChange={(e) => setLogSearch(e.target.value)}
              />
            </label>
          </div>
          {logTable(logs)}
        </Card>
      );
    if (page === "Knowledge base")
      return (
        <>
          <div className="section-intro">
            <h2>Runbooks and knowledge</h2>
            {canEdit && (
              <Btn primary onClick={() => newModal("document")}>
                <Plus size={16} /> Add document
              </Btn>
            )}
          </div>
          <div className="knowledge-list">
            {docs.map((d) => (
              <details className="card knowledge" key={d.id}>
                <summary>
                  <BookOpen size={19} />
                  <strong>{d.title}</strong>
                  <ChevronDown size={15} />
                </summary>
                <p>{d.body}</p>
                <small>{time(d.created_at)}</small>
              </details>
            ))}
          </div>
          {!docs.length && (
            <Empty>Add a troubleshooting runbook for AI retrieval.</Empty>
          )}
        </>
      );
    if (page === "Postmortems")
      return (
        <Card
          title="Incident postmortems"
          sub="Review, approve, and reuse investigation knowledge"
        >
          {postmortems.map((p) => (
            <div className="service-row" key={p.incident_id}>
              <div className="service-icon">
                <FileText size={18} />
              </div>
              <div>
                <strong>{p.title}</strong>
                <p>
                  INC-{String(p.incident_id).padStart(4, "0")} · {p.mode}
                </p>
              </div>
              <Pill value={p.status} />
              <Btn onClick={() => openIncident(p.incident_id)}>
                View <ChevronRight size={14} />
              </Btn>
            </div>
          ))}
          {!postmortems.length && (
            <Empty>Reports appear when incidents are resolved.</Empty>
          )}
        </Card>
      );
    if (page === "Analytics")
      return (
        <>
          <section className="metrics">
            {metric(
              "Mean time to detect",
              duration(stats?.mttd),
              Zap,
              "First associated error to incident",
            )}
            {metric(
              "Mean time to acknowledge",
              duration(stats?.mtta),
              Clock3,
              "Incident to first assignment",
            )}
            {metric(
              "Mean time to resolve",
              duration(stats?.mttr),
              CheckCircle2,
              "Incident to resolution",
            )}
            {metric(
              "Resolved incidents",
              stats?.resolved ?? 0,
              ShieldCheck,
              "All-time resolved or closed",
            )}
          </section>
          <Card title="Incidents by service" sub="All incident history">
            {stats?.by_service.map((s) => (
              <div className="analytics-row" key={s.service}>
                <span>{s.service}</span>
                <div>
                  <i
                    style={{
                      width:
                        (100 * s.count) /
                          Math.max(1, ...stats.by_service.map((x) => x.count)) +
                        "%",
                    }}
                  />
                </div>
                <strong>{s.count}</strong>
              </div>
            ))}
          </Card>
          <div className="dashboard-grid">
            <Card title="Incidents by severity">
              {stats?.by_severity.map((s) => (
                <div className="analytics-row" key={s.severity}>
                  <Pill value={s.severity} />
                  <div>
                    <i
                      style={{
                        width:
                          (100 * s.count) /
                            Math.max(
                              1,
                              ...stats.by_severity.map((x) => x.count),
                            ) +
                          "%",
                      }}
                    />
                  </div>
                  <strong>{s.count}</strong>
                </div>
              ))}
            </Card>
            <Card title="Incident frequency" sub="Last 30 days">
              {stats?.incident_trend.map((s) => (
                <div className="analytics-row" key={s.time}>
                  <span>{new Date(s.time).toLocaleDateString()}</span>
                  <div>
                    <i
                      style={{
                        width:
                          (100 * s.count) /
                            Math.max(
                              1,
                              ...stats.incident_trend.map((x) => x.count),
                            ) +
                          "%",
                      }}
                    />
                  </div>
                  <strong>{s.count}</strong>
                </div>
              ))}
            </Card>
          </div>
        </>
      );
    if(page==="Team management") return (
        <Card
          title="Organization members"
          sub="Manage access to your incident workspace"
          action={
            user.role === "admin" && (
              <Btn primary onClick={() => newModal("member")}>
                <Plus size={15} /> Add member
              </Btn>
            )
          }
        >
          {team.map((t) => (
            <div className="service-row" key={t.id}>
              <div className="avatar">{t.name.slice(0, 2).toUpperCase()}</div>
              <div>
                <strong>{t.name}</strong>
                <p>{t.email} {t.email_verified===false?" · Unverified":""}</p>
              </div>
              {user.role==="admin"&&t.role!=="admin"&&<Btn onClick={()=>{
                if(confirm((t.suspended?"Restore":"Suspend")+" access for "+t.name+"?"))mutate("/team/"+t.id+"/suspension?suspended="+!t.suspended,"PATCH",undefined,"Access updated.")
              }}>{t.suspended?"Restore":"Suspend"}</Btn>}
              <Pill value={t.suspended?"suspended":t.approved === false ? "pending approval" : t.role} />
              {user.role === "admin" && t.id !== user.id && t.role !== "admin" && (
                <Btn onClick={() => { setEditingMember(t); newModal("member-role"); }}>
                  {t.approved === false ? "Approve access" : "Edit role"}
                </Btn>
              )}
            </div>
          ))}
        </Card>
    );
    return (<>
        <Operations user={user} team={team}/>
        <Card title="Access permissions" sub="Workspace permissions are enforced by role">
          {Object.entries(roleDescriptions).map(([role, description]) => (
            <div className="service-row" key={role}>
              <Pill value={role} />
              <p>{description}</p>
            </div>
          ))}
        </Card>
        <Card
          title="Alert rules"
          sub="Rules evaluate incoming events and group repeat failures"
          action={
            canManage && (
              <Btn primary onClick={() => newModal("rule")}>
                <Plus size={15} /> New rule
              </Btn>
            )
          }
        >
          {rules.map((r) => (
            <div className="service-row" key={r.id}>
              <div className="service-icon">
                <Bell size={17} />
              </div>
              <div>
                <strong>{r.name}</strong>
                <p>
                  {r.kind} · {r.threshold} threshold · {r.window_seconds}s
                  window
                </p>
              </div>
              <Pill value={r.severity} />
              <Btn
                disabled={!canManage || busy}
                onClick={() =>
                  mutate(
                    "/rules/" + r.id + "?enabled=" + !r.enabled,
                    "PATCH",
                    undefined,
                    "Rule updated.",
                  )
                }
              >
                {r.enabled ? "Enabled" : "Paused"}
              </Btn>
            </div>
          ))}
        </Card>
        <Card title="AI integration" sub="Model and retrieval configuration">
          <p className="config-text">
            <Pill value={ai ? "Configured" : "Evidence-only"} />{" "}
            {ai
              ? "A configured model generates investigation and postmortem drafts."
              : "Automated reports use evidence retrieval. Copilot can also use an on-device language model in supported browsers."}
          </p>
        </Card>
      </>
    );
  };
  const modalContent = () => {
    if(modal==="AI Copilot"&&canEdit)return <Copilot userId={user.id} incidents={incidents} selected={selected} open={openIncident}/>;
    if(modal==="Notifications")return live?<Feed pulse={live.pulse} open={openIncident}/>:<p>{pulseError||"Loading…"}</p>;
    if(modal==="Search"){
      const match=(s:string)=>s.toLowerCase().includes(query.toLowerCase());
      const pages=groups.flatMap(([,items])=>items.map(([label])=>label)).filter(l=>allowed(l)&&match(l==="Overview"?"Dashboard Overview":l));
      const hits=incidents.filter(i=>match("INC-"+i.id+" "+i.title+" "+i.service+" "+i.assignee)).slice(0,20);
      const matches=services.filter(s=>match(s.name)).slice(0,8);
      return <div className="listiq"><input autoFocus aria-label="Search workspace" placeholder="Find a page, service or incident" value={query} onChange={e=>find(e.target.value)}/>{!pages.length&&!hits.length&&!matches.length&&<p>No results</p>}{pages.map(l=><button key={l} onClick={()=>go(l)}>{l==="Overview"?"Dashboard":l}</button>)}{matches.map(s=><button key={s.id} onClick={()=>{setLogService(String(s.id));setLogLevel("");setLogSearch("");go("Log explorer")}}>Logs · {s.name}</button>)}{hits.map(i=><button key={"inc"+i.id} onClick={()=>openIncident(i.id)}>INC-{i.id} · {i.title}</button>)}</div>
    }
    if (modal === "Account security") return <Security />;
    if (modal === "simulate")
      return (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if(simService)simulate();
            else action(async()=>setPractice(await api<NonNullable<typeof practice>>("/practice?scenario="+scenario,"POST")));
          }}
        >
          <p className="muted">
            {simService?"Simulated logs enter the selected service’s real history and can trigger alerts, SLA timers and public status changes.":"Practice with your workspace’s global rules. Samples are discarded automatically. No alerts or AI jobs are sent."}
          </p>
          <label>
            Service
            <select
              value={simService}
              onChange={(e) => {setPractice(undefined);setSimService(e.target.value)}}
            >
              <option value="">Practice · isolated service</option>
              {services.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Scenario
            <select
              value={scenario}
              onChange={(e) => {setPractice(undefined);setScenario(e.target.value)}}
            >
              <option value="failure">Service failure · 6 errors</option>
              <option value="latency">High latency · 4 slow requests</option>
              <option value="recovery">Recovery · 4 successful checks</option>
            </select>
          </label>
          <Btn primary type="submit" disabled={busy}>
            <Zap size={16} /> {simService?"Run on selected service":"Run practice"}
          </Btn>
          {practice&&<section aria-live="polite" className="card"><h2>{practice.samples.length} samples · {practice.matches.length} incidents detected</h2>
            {practice.matches.map((m,i)=><p key={i}>{m.name} · {m.severity}</p>)}
            <p>{practice.samples[0]?.message}</p>
            {practice.samples.map((l,i)=><p key={i}>#{i+1} · {l.level} · HTTP {l.status_code} · {l.response_time_ms} ms</p>)}
          </section>}
        </form>
      );
    if (modal === "service")
      return apiKey ? (
        <div className="form-stack">
          <p>
            Send JSON logs to <code>/api/ingest</code> with an Authorization
            Bearer header. Copy the key now.
          </p>
          <code className="key">{apiKey}</code>
          <Btn onClick={() => navigator.clipboard.writeText(apiKey)}>
            Copy key
          </Btn>
        </div>
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const f = fieldMap(e.currentTarget);
            action(async () => {
              const r = await api<{ api_key: string }>("/services", "POST", {
                ...f,
                heartbeat_enabled: f.heartbeat_enabled === "on",
              });
              setApiKey(r.api_key);
              await refresh();
            }, "Service registered.");
          }}
        >
          <label>
            Name
            <input name="name" required maxLength={80} />
          </label>
          <label>
            Description
            <textarea name="description" rows={3} />
          </label>
          <label className="check">
            <input type="checkbox" name="heartbeat_enabled" /> Monitor missing
            heartbeats
          </label>
          <Btn type="submit" primary disabled={busy}>
            Register service
          </Btn>
        </form>
      );
    if (modal === "assign" && detail)
      return (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const f = fieldMap(e.currentTarget);
            mutate(
              "/incidents/" + detail.id,
              "PATCH",
              { revision: detail.revision, assignee_id: Number(f.assignee_id) },
              "Engineer assigned.",
            );
          }}
        >
          <label>
            Assigned engineer
            <select
              name="assignee_id"
              required
              defaultValue={detail.assignee_id || ""}
            >
              <option value="" disabled>
                Choose engineer
              </option>
              {team
                .filter((t) => t.role !== "viewer" && !t.suspended && t.approved && (cloud||t.email_verified))
                .map((t) => (
                  <option value={t.id} key={t.id}>
                    {t.name} · {t.role}
                  </option>
                ))}
            </select>
          </label>
          <Btn primary type="submit" disabled={busy}>
            Assign incident
          </Btn>
        </form>
      );
    if (modal === "status" && detail)
      return (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const f = fieldMap(e.currentTarget);
            mutate(
              "/incidents/" + detail.id,
              "PATCH",
              {
                revision: detail.revision,
                status: f.status,
                cause: f.cause,
                ...(canManage ? { severity: f.severity } : {}),
              },
              "Incident updated.",
            );
          }}
        >
          <label>
            Next status
            <select name="status" required>
              {transitions[detail.status].map((s) => (
                <option key={s} value={s}>
                  {statusName(s)}
                </option>
              ))}
            </select>
          </label>
          {canManage && (
            <label>
              Severity
              <select name="severity" defaultValue={detail.severity}>
                {["critical", "high", "medium", "low"].map((s) => (
                  <option key={s} value={s}>
                    {statusName(s)}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label>
            Confirmed cause or investigation outcome
            <textarea
              name="cause"
              rows={4}
              defaultValue={detail.cause}
              maxLength={2000}
            />
          </label>
          <Btn primary type="submit" disabled={busy}>
            Save status
          </Btn>
        </form>
      );
    if (modal === "document")
      return (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            mutate(
              "/documents",
              "POST",
              fieldMap(e.currentTarget),
              "Runbook added.",
            );
          }}
        >
          <label>
            Title
            <input name="title" required maxLength={160} />
          </label>
          <label>
            Runbook content
            <textarea
              name="body"
              required
              minLength={10}
              maxLength={15000}
              rows={8}
            />
          </label>
          <Btn primary type="submit" disabled={busy}>
            Add to knowledge base
          </Btn>
        </form>
      );
    if (modal === "member")
      return (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            mutate(
              "/team",
              "POST",
              fieldMap(e.currentTarget),
              "Member created.",
            );
          }}
        >
          <label>
            Name
            <input name="name" required />
          </label>
          <label>
            Email
            <input name="email" type="email" required />
          </label>
          <label>
            Initial password
            <input
              name="password"
              type="password"
              minLength={8}
              required
              autoComplete="new-password"
            />
          </label>
          <label>
            Role
            <select name="role">
              {["engineer", "manager", "viewer"].map((v) => (
                <option value={v} key={v}>
                  {statusName(v)}
                </option>
              ))}
            </select>
          </label>
          <p className="muted small">The member must verify their email before signing in with the initial password. Share the credentials privately.</p>
          <Btn primary type="submit" disabled={busy}>
            Add member
          </Btn>
        </form>
      );
    if (modal === "member-role" && editingMember)
      return (
        <form onSubmit={(e) => {
          e.preventDefault();
          mutate("/team/" + editingMember.id, "PATCH", fieldMap(e.currentTarget), editingMember.approved === false ? "Account approved. The member can now sign in." : "Member role updated.");
        }}>
          <p className="muted">{editingMember.approved === false ? "Approve access and assign a role to" : "Update permissions for"} {editingMember.name} ({editingMember.email}).</p>
          <label>
            Role
            <select name="role" defaultValue={editingMember.role}>
              {["manager", "engineer", "viewer"].map((role) => (
                <option key={role} value={role}>{statusName(role)}</option>
              ))}
            </select>
          </label>
          <Btn primary type="submit" disabled={busy}>{editingMember.approved === false ? "Approve account" : "Save role"}</Btn>
        </form>
      );
    if (modal === "rule")
      return (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const f = fieldMap(e.currentTarget);
            mutate(
              "/rules",
              "POST",
              {
                name: f.name,
                kind: f.kind,
                threshold: Number(f.threshold),
                window_seconds: Number(f.window_seconds),
                severity: f.severity,
                service_id: f.service_id ? Number(f.service_id) : null,
              },
              "Rule created.",
            );
          }}
        >
          <label>
            Rule name
            <input name="name" required />
          </label>
          <label>
            Detection type
            <select name="kind">
              <option value="errors">Error count</option>
              <option value="latency">Latency (ms), 3 samples</option>
              <option value="heartbeat">Heartbeat timeout (seconds)</option>
            </select>
          </label>
          <label>
            Threshold
            <input
              type="number"
              name="threshold"
              min={1}
              defaultValue={5}
              required
            />
          </label>
          <label>
            Time window (seconds)
            <input
              name="window_seconds"
              type="number"
              min={5}
              max={3600}
              defaultValue={60}
              required
            />
          </label>
          <label>
            Severity
            <select name="severity">
              {["critical", "high", "medium", "low"].map((s) => (
                <option key={s} value={s}>
                  {statusName(s)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Service
            <select name="service_id">
              <option value="">All services</option>
              {services.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </label>
          <Btn primary type="submit" disabled={busy}>
            Create alert rule
          </Btn>
        </form>
      );
    if (modal === "postmortem" && detail?.postmortem)
      return (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const f = fieldMap(e.currentTarget);
            mutate(
              "/incidents/" + detail.id + "/postmortem",
              "PATCH",
              {
                revision: detail.postmortem!.revision,
                body: f.body,
                approved: f.approved === "on",
              },
              "Postmortem saved.",
            );
          }}
        >
          <label>
            Report
            <textarea
              name="body"
              required
              minLength={10}
              rows={12}
              defaultValue={detail.postmortem.body}
            />
          </label>
          {canManage && (
            <label className="check">
              <input type="checkbox" name="approved" /> Approve and add to
              knowledge base
            </label>
          )}
          <Btn primary type="submit" disabled={busy}>
            Save report
          </Btn>
        </form>
      );
    return null;
  };
  return (
    <div className={"shell"+(compact?" compact":"")}>
      {mobileNav&&<button className="nav-scrim" aria-label="Dismiss navigation" onClick={()=>setMobileNav(false)}/>}
      <aside className={"sidebar" + (mobileNav ? " mobile-open" : "")}>
        <div className="brand">
          <div className="logo">
            <Activity size={21} />
          </div>
          Log<span>IT</span>

        </div>
        <button
          className="icon-button close-nav"
          aria-label="Close navigation"
          onClick={() => setMobileNav(false)}
        >
          <X size={21} />
        </button>
        <div className="org">
          <div className="org-icon">
            <Command size={17} />
          </div>
          <div>
            <strong>{user.organization || "My workspace"}</strong>
            <p>
              {user.email.endsWith("@incidentiq.test")
                ? "Sample workspace"
                : "Incident operations"}
            </p>
          </div>
        </div>
        <nav aria-label="Workspace">{groups.map(([group,items])=>items.some(([label])=>allowed(label))&&<div key={group}><div className="nav-label">{group}</div>{items.map(([label,Icon])=>allowed(label)&&<button title={label==="Overview"?"Dashboard":label} aria-label={label==="Overview"?"Dashboard":label} key={label} className={"nav-item"+(page===label?" selected":"")} onClick={()=>go(label)} aria-current={page===label?"page":undefined}><Icon size={17}/><span>{label==="Overview"?"Dashboard":label}</span>{label==="Incidents"&&active.length>0&&<small>{active.length}</small>}</button>)}</div>)}</nav>
        <div className="sidebar-bottom">
          <button className="nav-item" title="Account security" aria-label="Account security" onClick={()=>{setMobileNav(false);newModal("Account security")}}><ShieldCheck size={18}/> Account security</button>
          <div className="mode">
            <span className={"statusdot "+(connected?"":"offline")} />{" "}
            {connected ? "Live connection" : "Connecting"}
          </div>
          <div className="user">
            <div className="avatar">
              {user.name
                .split(" ")
                .map((n) => n[0])
                .slice(0, 2)
                .join("")}
            </div>
            <div>
              <strong>{user.name}</strong>
              <p>{statusName(user.role)}</p>
            </div>
            <button
              className="icon-button"
              aria-label="Sign out"
              onClick={logout}
            >
              <LogOut size={18} />
            </button>
          </div>
        </div>
      </aside>
      <div className="main-area">
        <header className="topbar">
          <div className="breadcrumb">
            <button
              className="icon-button mobile-menu"
              aria-expanded={mobileNav} aria-label="Toggle navigation"
              onClick={() => setMobileNav(!mobileNav)}
            >
              <Menu size={21} />
            </button>
            <button className="icon-button shrink" aria-label="Collapse navigation" aria-expanded={!compact} onClick={()=>collapse(!compact)}><PanelLeft size={18}/></button>
            <ChevronRight size={14} />
            <strong>{page === "Overview" ? dashboardNames[user.role] : page}</strong>
          </div>
          <div className="top-actions">
            <button aria-label="Search workspace" className="btn" onClick={()=>{find("");newModal("Search")}}><Search size={16}/><span className="desktop-only">Search ⌘K</span></button>
            <button className="icon-button" aria-label="Notifications" onClick={()=>newModal("Notifications")}><Bell size={18}/></button>
            {canEdit&&<button className="btn" aria-label="AI Copilot" onClick={()=>newModal("AI Copilot")}><Sparkles size={16}/><span className="desktop-only">Copilot</span></button>}
            <span className="live-label">
              <span className={"statusdot " + (connected ? "" : "offline")} />
              {connected ? "Live" : "Connecting"}
            </span>
            <Btn
              onClick={() => action(refresh)}
              disabled={busy}
              ariaLabel="Refresh dashboard"
            >
              <RefreshCw size={15} />
              <span className="desktop-only">Refresh</span>
            </Btn>
            {canEdit && (
              <Btn
                primary
                ariaLabel="Simulate incident"
                onClick={() => {
                  setSimService("");
                  setScenario("failure");
                  newModal("simulate");
                }}
              >
                <Zap size={16} /> Simulate incident
              </Btn>
            )}
          </div>
        </header>
        <main className="content">
          {notice && (
            <div className="notice" role="status">
              <CheckCircle2 size={17} />
              {notice}
              <button
                className="icon-button"
                aria-label="Dismiss"
                onClick={() => setNotice("")}
              >
                <X size={16} />
              </button>
            </div>
          )}
          {error && !modal && (
            <div className="error" role="alert">
              {error}
            </div>
          )}
          {page !== "Overview" && !selected && (
            <div className="page-heading">
              <p className="eyebrow">LogIT WORKSPACE</p>
              <h1>{page}</h1>
            </div>
          )}
          {pulseError&&<p role="alert">{pulseError}</p>}{content()}
        </main>
      </div>
      {modal && (
        <Modal
          title={
            {
              simulate: "Run incident simulation",
              service: "Register monitored service",
              assign: "Assign incident",
              status: "Update incident status",
              document: "Add knowledge document",
              member: "Add organization member",
              "member-role": editingMember?.approved === false ? "Approve account access" : "Edit member access",
              rule: "Create alert rule",
              postmortem: "Review postmortem",
            }[modal] || modal
          }
          close={() => setModal("")}
        >
          {modalContent()}
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
        </Modal>
      )}
    </div>
  );
}
