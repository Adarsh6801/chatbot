"use client";
import { useEffect, useState } from "react";
import { SiteLogo, SiteName } from "@/components/SiteBranding";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  ArrowDownToLine,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  Bot as BotIcon,
  Check,
  ChevronRight,
  Code2,
  ExternalLink,
  FileText,
  Flame,
  Globe,
  Headphones,
  HelpCircle,
  KeyRound,
  LayoutDashboard,
  Loader2,
  LogOut,
  MessageSquare,
  MessageCircle,
  MoreHorizontal,
  Package,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  Scissors,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  UserRound,
  ChevronDown,
  CheckCircle2,
  CircleAlert,
  CircleHelp,
  Clock3,
  RefreshCw,
  X,
  Zap,
} from "lucide-react";
import Chat from "@/components/Chat";
import LogoCropModal from "@/components/LogoCropModal";
import WorkflowStudio from "@/components/WorkflowStudio";
import SupportCenter from "@/components/SupportCenter";
import AccountProfile, { UserProfile } from "@/components/AccountProfile";
import { useDialogs } from "@/components/Dialogs";
import AuthGate from "@/components/AuthGate";
import "@/components/account.css";
import "@/components/billing-polish.css";
import { api, API, Bot, CHAT_LANGUAGE_OPTIONS, clearPendingSandbox, LanguageConfig, loadPendingSandbox } from "@/lib/api";
import { CreateAgentModal, PersonaOnboardingPanel } from "@/components/PersonaOnboardingModal";
import { AgentLaunchChecklist, LeadInboxPanel, PersonaFeaturesPanel, QrPosterPanel, RoiDigestPanel } from "@/components/PersonaToolkit";
import "@/components/workspace-polish.css";
import "@/components/support.css";
import "@/components/agent-widget-preview.css";
import ChannelsPanel from "@/components/ChannelsPanel";
import { IntegrationLogo, INTEGRATION_META } from "@/components/IntegrationLogos";

type User = UserProfile;
type Section =
  | "agents"
  | "analytics"
  | "conversations"
  | "billing"
  | "keys"
  | "profile"
  | "support";
const tabs = [
  "Workflow",
  "Knowledge",
  "Playground",
  "Analytics",
  "Conversations",
  "Logs",
  "Improve",
  "Deploy",
  "Integrations",
  "Settings",
];
const tabSlugs: Record<string, string> = {
  Workflow: "workflow", Knowledge: "knowledge", Playground: "playground",
  Analytics: "analytics", Conversations: "conversations", Logs: "logs", Improve: "improve",
  Deploy: "deploy", Integrations: "integrations", Settings: "settings",
};
const slugTabs = Object.fromEntries(Object.entries(tabSlugs).map(([tab, slug]) => [slug, tab]));
const agentPageCache = new Map<string, any>();
const sectionPaths: Record<Section, string> = {
  agents: "/agents", analytics: "/analytics", conversations: "/conversations",
  billing: "/plans", keys: "/api-keys", profile: "/profile", support: "/support",
};
const demoText = `AgentForge helps teams build support agents grounded in their own documents. You can upload PDF, DOCX, text, and Markdown files or import a public website page. Each answer includes citations so visitors can check its evidence.\n\nThe Free plan includes 1 agent, 10 documents, and 100,000 tokens for 30 days. The Pro plan includes 10 agents, 100 documents, and 10 million tokens per billing period. The Team plan includes 50 agents, 500 documents, and 50 million tokens per billing period.\n\nTo install your agent on a website, publish it from the Deploy tab, copy the embed script, and paste it before the closing body tag. You can also share the hosted chat link. Customize the greeting, accent color, and widget position from Settings.\n\nIf an agent cannot find an answer in its documents, it says it does not know and flags the question. Open Improve, write a verified answer, and save it to train the agent on the missing information.\n\nFor help, contact your AgentForge workspace administrator. Documents remain scoped to their agent and owner. The local demo uses extractive answers and does not send your documents to an AI provider unless an OpenAI API key is configured.`;
const defaultChatTheme = {layout:'classic',accent_color:'#d6ff63',surface_color:'#ffffff',text_color:'#252b25',muted_color:'#858b80',header_subtitle:'Grounded in your knowledge',welcome_title:'Your answers start here.',suggested_prompt:'What can you help me with?',footer_text:'Answers include source evidence',corner_radius:16,show_header:true,show_avatar:true,show_header_subtitle:true,show_new_chat:true,show_welcome:true,show_welcome_icon:true,show_suggestion:true,show_citations:true,show_footer:true};

function widgetAssetUrl(botId: string, refValue?: string, endpoint: "logo" | "launcher-icon" = "logo") {
  const ref = (refValue || "").trim();
  if (!ref) return "";
  if (ref.startsWith("s3://") || ref.startsWith("local://")) {
    const version = ref.split("/").pop() || ref;
    return `${API}/api/v1/bots/${botId}/widget/${endpoint}?v=${encodeURIComponent(version)}`;
  }
  return ref;
}

function widgetLogoUrl(botId: string, logo?: string) {
  return widgetAssetUrl(botId, logo, "logo");
}

export default function Dashboard({ onAuthenticationChange }: { onAuthenticationChange?: (signedIn: boolean) => void }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null),
    [boot, setBoot] = useState(true),
    [bots, setBots] = useState<Bot[]>([]),
    [section, setSection] = useState<Section>("agents"),
    [selected, setSelected] = useState<Bot | null>(null),
    [tab, setTab] = useState("Knowledge"),
    [query, setQuery] = useState(""),
    [modal, setModal] = useState(false),
    [error, setError] = useState(""),
    [toast, setToast] = useState(""),
    [busy, setBusy] = useState(false),
    [usage, setUsage] = useState<any>(null);
  const [accountMenu, setAccountMenu] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [agentMenu, setAgentMenu] = useState<{ bot: Bot; x: number; y: number } | null>(null);
  const { confirm: confirmDialog } = useDialogs();
  useEffect(() => {
    setSidebarCollapsed(window.localStorage.getItem("agentforge-sidebar-collapsed") === "true");
  }, []);
  function toggleSidebar() {
    setSidebarCollapsed((collapsed) => {
      const next = !collapsed;
      window.localStorage.setItem("agentforge-sidebar-collapsed", String(next));
      return next;
    });
  }
  useEffect(() => {
    if (!agentMenu) return;
    const closeOnEscape = (event: KeyboardEvent) => { if (event.key === "Escape") setAgentMenu(null); };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [agentMenu]);
  function showAgentMenu(event: React.MouseEvent<HTMLElement>, bot: Bot) {
    event.preventDefault();
    event.stopPropagation();
    setAgentMenu({ bot, x: Math.max(12, Math.min(event.clientX, window.innerWidth - 205)), y: Math.max(12, Math.min(event.clientY, window.innerHeight - 115)) });
  }
  async function deleteAgent(bot: Bot) {
    const accepted = await confirmDialog({
      title: `Delete “${bot.name}”?`,
      description: "This permanently removes the agent, its knowledge sources, and conversation history.",
      confirmText: "Delete agent",
      tone: "danger",
    });
    setAgentMenu(null);
    if (!accepted) return;
    await action(async () => {
      await api(`/bots/${bot.id}`, { method: "DELETE" });
      if (selected?.id === bot.id) {
        setSelected(null);
        router.replace("/agents");
      }
    }, "Agent deleted.");
  }
  function navigateSection(next: Section) {
    setSection(next);
    setSelected(null);
    router.push(sectionPaths[next]);
  }
  function navigateAgent(bot: Bot, nextTab: string) {
    setSection("agents");
    setSelected(bot);
    setTab(nextTab);
    router.push(`/agents/${bot.id}/${tabSlugs[nextTab] || "knowledge"}`);
  }
  function navigateTab(nextTab: string) {
    setTab(nextTab);
    if (selected) router.push(`/agents/${selected.id}/${tabSlugs[nextTab] || "knowledge"}`);
  }
  useEffect(() => {
    const parts = pathname.split("/").filter(Boolean);
    if (parts[0] === "agents") {
      setSection("agents");
      if (parts[1]) {
        const bot = bots.find((item) => item.id === parts[1]);
        if (bot) setSelected(bot);
        setTab(slugTabs[parts[2]] || "Knowledge");
      } else setSelected(null);
      return;
    }
    const routeSections: Record<string, Section> = {
      analytics: "analytics", conversations: "conversations", plans: "billing",
      "api-keys": "keys", profile: "profile",
      support: "support",
    };
    const next = routeSections[parts[0]];
    if (next) { setSection(next); setSelected(null); }
  }, [pathname, bots]);
  async function refresh() {
    const [list, u, me] = await Promise.all([
      api<Bot[]>("/bots"),
      api("/account/usage"),
      api<User>("/auth/me"),
    ]);
    setBots(list);
    setUsage(u);
    setUser((old) => (old ? { ...old, ...me } : old));
    if (selected) setSelected(list.find((b) => b.id === selected.id) || null);
  }
  useEffect(() => {
    api<User>("/auth/me")
      .then((me) => { setUser(me); onAuthenticationChange?.(true); })
      .catch(() => { onAuthenticationChange?.(false); })
      .finally(() => setBoot(false));
  }, []);
  useEffect(() => {
    if (!user) return;
    const pending = loadPendingSandbox();
    const hasClaimParam = typeof window !== "undefined" && new URLSearchParams(window.location.search).get("claim_sandbox") === "1";
    if (pending || hasClaimParam) {
      if (hasClaimParam) {
        window.history.replaceState({}, "", window.location.pathname);
      }
      api<Bot>("/sandbox/claim", {
        method: "POST",
        body: JSON.stringify({
          sandbox_id: pending?.sandbox_id || undefined,
          sandbox_token: pending?.sandbox_token || undefined,
        }),
      })
        .then(async (claimedBot) => {
          clearPendingSandbox();
          await refresh();
          setToast("Your sandbox agent has been saved to your workspace!");
          navigateAgent(claimedBot, "Deploy");
        })
        .catch((e) => {
          clearPendingSandbox();
          refresh().catch((err) => setError(err.message));
          const msg = (e as Error).message;
          if (!msg.toLowerCase().includes("not found") && !msg.toLowerCase().includes("no active sandbox")) {
            setError(msg);
          }
        });
      return;
    }
    refresh().catch((e) => setError(e.message));
  }, [user?.id]); // eslint-disable-line
  useEffect(() => {
    if (toast) {
      const timer = setTimeout(() => setToast(""), 3500);
      return () => clearTimeout(timer);
    }
  }, [toast]);
  async function action(fn: () => Promise<any>, success?: string) {
    setError("");
    setBusy(true);
    try {
      await fn();
      await refresh();
      if (success) setToast(success);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  function clearWorkspaceSession() {
    agentPageCache.clear();
    setUser(null);
    onAuthenticationChange?.(false);
    setBots([]);
    setUsage(null);
    setSelected(null);
    setSection("agents");
    router.push("/agents");
    setAccountMenu(false);
  }
  async function logout() {
    const accepted = await confirmDialog({
      title: "Log out?",
      description: "Are you sure you want to log out of your account?",
      confirmText: "Log out",
      tone: "danger",
    });
    if (!accepted) return;
    setError("");
    try {
      await api("/auth/logout", { method: "POST" });
      clearWorkspaceSession();
    } catch (e) {
      setError((e as Error).message);
    }
  }
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const result = params.get("billing");
    if (result) {
      navigateSection("billing");
      if (result === "success") {
        const checkoutSessionId = params.get("checkout_session_id");
        setToast("Checkout returned. Checking subscription status…");
        void api("/billing/status", { method: "POST", body: JSON.stringify({ checkout_session_id: checkoutSessionId }) })
          .then(async (status: any) => { if(status.kind==='topup'){await refresh();setToast('Top-up payment confirmed. Token credits added.');}else if(status.status==='active'){await refresh();setToast(`Subscription active. Your ${status.plan} plan is ready.`);}else if(status.status==='failed'||status.status==='cancelled'){setToast('Subscription checkout was not completed. You can retry from the plan list.');}else setToast("Payment is still processing. Your plan will update when the provider confirms it."); })
          .catch(() => setToast("Payment is still processing. Your plan will update when the provider confirms it."));
      } else if (result === 'razorpay_topup_return') {
        const paymentLinkId=params.get('razorpay_payment_link_id');
        setToast('Verifying your top-up payment with Razorpay…');
        if(paymentLinkId) void api('/billing/topups/status',{method:'POST',body:JSON.stringify({payment_link_id:paymentLinkId})}).then(async(status:any)=>{await refresh();if(status.status==='paid'){setToast('Top-up payment confirmed. Token credits added.');}else if(status.status==='failed'||status.status==='cancelled'){setToast('Top-up payment was not completed. No tokens were added.');}else setToast('Payment is still processing. We will add tokens after Razorpay confirms it.');}).catch(()=>setToast('Could not verify this top-up yet. Open Usage & billing and check the payment status shortly.'));
        else setToast('Razorpay did not return a payment reference. Check your top-up history shortly.');
      } else if(result==='cancelled') {
        const attemptId=params.get('attempt_id');
        if(attemptId) void api('/billing/status',{method:'POST',body:JSON.stringify({attempt_id:attemptId,cancelled:true})}).then(()=>setToast('Checkout cancelled. No subscription access was added.')).catch(()=>setToast('Checkout cancelled. No subscription access was added.'));
        else setToast("Checkout cancelled. Your current plan is unchanged.");
      } else {
        setToast("Checkout cancelled. Your current plan is unchanged.");
      }
      window.history.replaceState({}, "", window.location.pathname);
    }
  }, []);
  if (boot)
    return (
      <div className="loading">
        <Flame /> <span>Opening your workspace…</span>
      </div>
    );
  if (!user) return <AuthGate />;
  const filtered = bots.filter((b) =>
    (b.name + " " + b.description).toLowerCase().includes(query.toLowerCase()),
  );
  return (
    <div className={`app-shell${sidebarCollapsed ? " sidebar-collapsed" : ""}`}>
      <aside className="sidebar">
        <div className="sidebar-brand-row">
          <a className="brand" href="/" aria-label="Home">
            <SiteLogo className="brand-icon" fallback={<div className="brand-icon"><Flame size={22} /></div>} alt="" />
            <span className="brand-name"><SiteName period /></span>
          </a>
          <button className="sidebar-toggle" onClick={toggleSidebar} aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"} title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}>
            {sidebarCollapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}
          </button>
        </div>
        <div className="workspace-switch">
          <div className="workspace-avatar">{user.name[0].toUpperCase()}</div>
          <div>
            <strong>{user.name}&apos;s workspace</strong>
            <small>Personal workspace</small>
          </div>
          <span>⌄</span>
        </div>
        <div className="nav-label">WORKSPACE</div>
        <nav>
          {(
            [
              ["agents", "My agents", BotIcon],
              ["analytics", "Analytics", Activity],
              ["conversations", "Conversations", MessageSquare],
            ] as const
          ).map(([id, label, Icon]) => (
            <button
              key={id}
              className={section === id ? "active" : ""}
              onClick={() => navigateSection(id)}
              title={label}
            >
              <Icon size={18} />
              {label}
              {id === "agents" && (
                <span className="nav-count">{bots.length}</span>
              )}
            </button>
          ))}
        </nav>
        <div className="nav-label management">HELP</div>
        <nav>
          <button className={section === "support" ? "active" : ""} onClick={() => navigateSection("support")} title="Support">
            <CircleHelp size={18} />Support
          </button>
        </nav>
        <div className="nav-label management">MANAGE</div>
        <nav>
          <button
            className={section === "billing" ? "active" : ""}
            onClick={() => navigateSection("billing")}
            title="Usage & billing"
          >
            <Zap size={18} />
            Usage & billing
          </button>
          <button
            className={section === "keys" ? "active" : ""}
            onClick={() => navigateSection("keys")}
            title="API keys"
          >
            <KeyRound size={18} />
            API keys
          </button>
        </nav>
        <div className="sidebar-bottom">
          <div className="plan-card">
            <div>
              <Zap size={15} />
              <strong>
                {user.plan === "custom" ? (usage?.custom_plan?.name || "Custom plan") : `${user.plan.charAt(0).toUpperCase() + user.plan.slice(1)} plan`}
              </strong>
              <span>
                {(Number(usage?.subscription_tokens||0)+Number(usage?.topup_tokens||0)).toLocaleString()} tokens
              </span>
            </div>
            <div className="meter">
              <i
                style={{
                  width:
                    Math.min(
                      100,
                      ((Number(usage?.subscription_tokens||0)+Number(usage?.topup_tokens||0)) /
                        (usage?.limits.tokens || 1)) *
                        100,
                    ) + "%",
                }}
              />
            </div>
            <p>Subscription and top-up credits available</p>
            <button
              onClick={() => navigateSection("billing")}
            >
              Explore plans <ArrowRight size={14} />
            </button>
          </div>
          <a
            href={API + "/docs"}
            target="_blank"
            rel="noreferrer"
            className="help-link"
          >
            <BookOpen size={16} /> API documentation <ExternalLink size={13} />
          </a>
          <div className="user-card">
            <button
              className="profile-button"
              onClick={() => navigateSection("profile")}
              aria-label="Open user profile"
            >
              <div className="user-avatar">
                {user.avatar_url ? (
                  <img
                    className="avatar-image"
                    src={user.avatar_url}
                    alt="Your profile"
                  />
                ) : (
                  user.name[0].toUpperCase()
                )}
              </div>
              <div>
                <strong>{user.name}</strong>
                <small>{user.email}</small>
              </div>
            </button>
            <button
              title="Open profile"
              className="icon-button"
              onClick={() => navigateSection("profile")}
            >
              <UserRound size={16} />
            </button>
          </div>
          <button className="sidebar-logout" onClick={logout}>
            <LogOut size={14} />
            Log out
          </button>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div>
            <span>Workspace</span>
            <ChevronRight size={14} />
            <strong>
              {selected
                ? selected.name
                : section === "agents"
                  ? "My agents"
                  : section === "keys"
                    ? "API keys"
                      : section === "billing"
                      ? "Usage & billing"
                      : section === "support"
                        ? "Support"
                      : section[0].toUpperCase() + section.slice(1)}
            </strong>
          </div>
          <div className="topbar-right">
            <span className="environment">
              <i /> Development workspace
            </span>
            <div className="header-account">
              <button
                aria-label="Account menu"
                aria-expanded={accountMenu}
                onClick={() => setAccountMenu(!accountMenu)}
              >
                <div className="user-avatar small">
                  {user.avatar_url ? (
                    <img
                      className="avatar-image"
                      src={user.avatar_url}
                      alt="Your profile"
                    />
                  ) : (
                    user.name[0].toUpperCase()
                  )}
                </div>
                <span>{user.name.split(" ")[0]}</span>
                <ChevronDown size={12} />
              </button>
              {accountMenu && (
                <div className="account-menu">
                  <div className="account-menu-info">
                    <strong>{user.name}</strong>
                    <small>{user.email}</small>
                  </div>
                  <button
                    onClick={() => { navigateSection("profile"); setAccountMenu(false); }}
                  >
                    <UserRound size={15} />
                    My profile
                  </button>
                  <button
                    onClick={() => { navigateSection("billing"); setAccountMenu(false); }}
                  >
                    <Zap size={15} />
                    Subscribe & billing
                  </button>
                  <button className="logout-menu" onClick={logout}>
                    <LogOut size={15} />
                    Log out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>
        <main
          className={
            "main-content " +
            (selected && tab === "Workflow" ? "workflow-main" : "")
          }
        >
          {error && (
            <div className="error" role="alert">
              {error}
              <button className="icon-button" onClick={() => setError("")}>
                <X size={14} />
              </button>
            </div>
          )}
          {selected ? (
            <>
              <button className="back-link" onClick={() => navigateSection("agents")}>
                <ArrowLeft size={15} /> All agents
              </button>
              <div className="page-heading">
                <div>
                  <div className="eyebrow">AGENT WORKSPACE</div>
                  <h1>{selected.name}</h1>
                  <p>
                    {selected.description ||
                      "Turn your documents into helpful conversations."}
                  </p>
                </div>
                <span
                  className={
                    "status " + (selected.published ? "live" : "draft")
                  }
                >
                  <i />
                  {selected.published ? "Live" : "Draft"}
                </span>
              </div>
              <div className="tabs" data-tour="agent-tabs">
                {tabs.map((t) => (
                  <button
                    className={tab === t ? "active" : ""}
                    data-tour={`tab-${t.toLowerCase()}`}
                    key={t}
                    onClick={() => navigateTab(t)}
                  >
                    {t}
                  </button>
                ))}
              </div>
              <AgentLaunchChecklist bot={selected} onNavigateTab={navigateTab} />
              <AgentDetail
                key={selected.id + tab}
                bot={selected}
                tab={tab}
                refresh={refresh}
                action={action}
                busy={busy}
                notify={setToast}
                onUpgrade={() => navigateSection("billing")}
                multilingualAllowed={Boolean(usage?.allowed_features?.includes("multilingual"))}
              />
            </>
          ) : section === "agents" ? (
            <>
              <div className="page-heading">
                <div>
                  <div className="eyebrow">BUILD SOMETHING HELPFUL</div>
                  <h1>
                    My agents <span>{bots.length}</span>
                  </h1>
                  <p>Your knowledge. A conversation away.</p>
                </div>
                <button className="primary" data-tour="create-agent-btn" onClick={() => setModal(true)}>
                  <Plus size={17} /> Create agent
                </button>
              </div>
              <div className="overview-grid">
                <Metric
                  icon={<BotIcon size={18} />}
                  label="Total agents"
                  value={String(bots.length)}
                  note={`${bots.filter((b) => b.published).length} published`}
                />
                <Metric
                  icon={<MessageSquare size={18} />}
                  label="Conversations answered"
                  value={String(bots.reduce((n, b) => n + b.messages, 0))}
                  note="Across all your agents"
                />
                <Metric
                  icon={<FileText size={18} />}
                  label="Knowledge sources"
                  value={String(bots.reduce((n, b) => n + b.documents, 0))}
                  note="Documents & web pages"
                />
                <Metric
                  icon={<ShieldCheck size={18} />}
                  label="Grounded by design"
                  value="Cited answers"
                  note="Evidence you can inspect"
                />
              </div>
              {!bots.length && (
                <PersonaOnboardingPanel
                  busy={busy}
                  setBusy={setBusy}
                  onError={setError}
                  onBlankModal={() => setModal(true)}
                  onCreated={async (bot) => {
                    await refresh();
                    setToast("Your role-tailored agent is ready! Try asking a question.");
                    navigateAgent(bot, "Playground");
                  }}
                />
              )}
              <div className="banner">
                <div className="banner-art">
                  <div className="art-ring ring-one" />
                  <div className="art-ring ring-two" />
                  <Sparkles size={34} />
                  <div className="art-dot one" />
                  <div className="art-dot two" />
                </div>
                <div>
                  <span className="badge">FROM KNOWLEDGE TO ANSWERS</span>
                  <h2>A little knowledge goes a long way.</h2>
                  <p>
                    Upload your docs. Shape your agent. Let it handle the
                    questions.
                  </p>
                  <button onClick={() => setModal(true)}>
                    Build your next agent <ArrowRight size={15} />
                  </button>
                </div>
                <div className="banner-steps">
                  <div>
                    <FileText size={16} />
                    <span>Add sources</span>
                    <Check size={13} />
                  </div>
                  <div>
                    <Settings2 size={16} />
                    <span>Make it yours</span>
                    <Check size={13} />
                  </div>
                  <div>
                    <Code2 size={16} />
                    <span>Share anywhere</span>
                    <ArrowRight size={13} />
                  </div>
                </div>
              </div>
              <div className="list-toolbar">
                <div>
                  <h2>Your agents</h2>
                  <span>{bots.length} agents in this workspace</span>
                </div>
                <label className="search">
                  <Search size={16} />
                  <input
                    placeholder="Search agents…"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    aria-label="Search agents"
                  />
                </label>
              </div>
              <div className="agent-grid">
                {filtered.map((bot, i) => (
                  <div
                    className="agent-card"
                    data-tour={i === 0 ? "agent-card" : undefined}
                    key={bot.id}
                    onClick={() => navigateAgent(bot, "Workflow")}
                    onContextMenu={(event) => showAgentMenu(event, bot)}
                    onKeyDown={(event) => { if (event.target === event.currentTarget && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); navigateAgent(bot, "Workflow"); } }}
                    role="button"
                    tabIndex={0}
                  >
                    <div className="agent-card-top">
                      <div className={"bot-avatar tint-" + (i % 3)}>
                        <BotIcon size={25} />
                      </div>
                      <span
                        className={
                          "status " + (bot.published ? "live" : "draft")
                        }
                      >
                        <i />
                        {bot.published ? "Live" : "Draft"}
                      </span>
                      <button type="button" className="card-more-button" aria-label={`Actions for ${bot.name}`} title="Agent actions" onClick={(event) => showAgentMenu(event, bot)}><MoreHorizontal className="card-more" size={18} /></button>
                    </div>
                    <h3>{bot.name}</h3>
                    <p>
                      {bot.description ||
                        "Your next great assistant starts with a little knowledge."}
                    </p>
                    <div className="agent-meta">
                      <span>
                        <FileText size={13} />
                        {bot.documents} sources
                      </span>
                      <span>
                        <MessageSquare size={13} />
                        {bot.messages} messages
                      </span>
                    </div>
                    <div className="agent-card-bottom">
                      <span>Open workspace</span>
                      <ArrowRight size={17} />
                    </div>
                  </div>
                ))}
                <button
                  className="new-agent-card"
                  onClick={() => setModal(true)}
                >
                  <div>
                    <Plus size={23} />
                  </div>
                  <strong>Create a new agent</strong>
                  <span>Put your knowledge to work</span>
                </button>
              </div>
              {agentMenu && <>
                <button className="agent-menu-dismiss" aria-label="Close agent actions" onClick={() => setAgentMenu(null)} />
                <div className="agent-context-menu" role="menu" style={{ left: agentMenu.x, top: agentMenu.y }} onClick={(event) => event.stopPropagation()}>
                  <button role="menuitem" onClick={() => { const bot = agentMenu.bot; setAgentMenu(null); navigateAgent(bot, "Workflow"); }}><ArrowRight size={14}/>Open workspace</button>
                  <button role="menuitem" className="delete" onClick={() => void deleteAgent(agentMenu.bot)}><Trash2 size={14}/>Delete agent</button>
                </div>
              </>}
              {query && !filtered.length && (
                <p className="muted">No agents match “{query}”.</p>
              )}
              {!bots.length && (
                <div className="demo-callout">
                  <Sparkles size={20} />
                  <div>
                    <strong>Want to see how it works?</strong>
                    <p>
                      Create a demo agent with sample knowledge and try your
                      first cited answer.
                    </p>
                  </div>
                  <button
                    className="secondary"
                    disabled={busy}
                    onClick={() =>
                      action(async () => {
                        const b = await api<Bot>("/bots", {
                          method: "POST",
                          body: JSON.stringify({
                            name: "AgentForge guide",
                            description:
                              "A friendly guide to your new agent workspace.",
                          }),
                        });
                        await api(`/bots/${b.id}/documents`, {
                          method: "POST",
                          body: JSON.stringify({
                            name: "AgentForge getting started",
                            content: demoText,
                          }),
                        });
                        navigateAgent(b, "Playground");
                      }, "Demo agent is ready.")
                    }
                  >
                    Try a demo <ArrowRight size={14} />
                  </button>
                </div>
              )}
              <div className="workspace-note">
                <ShieldCheck size={14} /> Your documents stay scoped to your
                workspace. Answers are backed by sources.
              </div>
            </>
          ) : section === "support" ? (
            <SupportCenter />
          ) : section === "profile" ? (
            <AccountProfile
              user={user}
              usage={usage}
              bots={bots}
              onUpdate={setUser}
              onSubscribe={() => navigateSection("billing")}
              onLogout={logout}
              onDeleted={clearWorkspaceSession}
              notify={setToast}
            />
          ) : section === "billing" ? (
            <Billing usage={usage} action={action} busy={busy} refresh={refresh} notify={setToast} />
          ) : section === "keys" ? (
            <Keys action={action} notify={setToast} />
          ) : (
            <>
              <div className="page-heading">
                <div>
                  <h1>
                    {section === "analytics"
                      ? "Workspace analytics"
                      : "Conversation inbox"}
                  </h1>
                  <p>
                    Select an agent to explore its{" "}
                    {section === "analytics"
                      ? "performance and quality"
                      : "conversation history"}
                    .
                  </p>
                </div>
              </div>
              <div className="panel agent-selector">
                {bots.length ? (
                  bots.map((b) => (
                    <button
                      key={b.id}
                      onClick={() => navigateAgent(b, section === "analytics" ? "Analytics" : "Conversations")}
                    >
                      <div className="bot-avatar">
                        <BotIcon size={20} />
                      </div>
                      <div>
                        <strong>{b.name}</strong>
                        <p>
                          {b.messages} answers · {b.documents} sources
                        </p>
                      </div>
                      <ArrowRight size={18} />
                    </button>
                  ))
                ) : (
                  <Empty
                    title="Your workspace is just getting started"
                    text="Create your first agent to start collecting conversations and performance data."
                  />
                )}
              </div>
            </>
          )}
        </main>
        <footer className="app-footer">
          Made for curious builders.<span><SiteName/> · v1.0</span>
        </footer>
      </div>
      {toast && (
        <div className="toast" role="status">
          <Check size={17} />
          {toast}
        </div>
      )}
      {modal && (
        <CreateAgentModal
          busy={busy}
          setBusy={setBusy}
          onError={setError}
          onClose={() => setModal(false)}
          onCreated={async (bot) => {
            await refresh();
            setToast("Role-tailored agent created. Try it in Playground!");
            navigateAgent(bot, "Playground");
          }}
          onCreatedBlank={async (bot) => {
            await refresh();
            setToast("Agent created. Add its first source.");
            navigateAgent(bot, "Knowledge");
          }}
        />
      )}
    </div>
  );
}

function Metric({
  icon,
  label,
  value,
  note,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  note: string;
}) {
  return (
    <div className="metric">
      <div>
        {label}
        <span>{icon}</span>
      </div>
      <strong>{value}</strong>
      <p>{note}</p>
    </div>
  );
}
function Empty({ title, text }: { title: string; text: string }) {
  return (
    <div className="empty">
      <div className="empty-icon">
        <BookOpen size={27} />
      </div>
      <h3>{title}</h3>
      <p>{text}</p>
    </div>
  );
}

function AgentDetail({
  bot,
  tab,
  refresh,
  action,
  busy,
  notify,
  onUpgrade,
  multilingualAllowed = false,
}: {
  bot: Bot;
  tab: string;
  refresh: () => Promise<void>;
  action: (fn: () => Promise<any>, success?: string) => Promise<void>;
  busy: boolean;
  notify: (s: string) => void;
  onUpgrade: () => void;
  multilingualAllowed?: boolean;
}) {
  const { confirm: confirmDialog } = useDialogs();
  const router = useRouter();
  const [page, setPage] = useState(1);
  const [selectedVisitor, setSelectedVisitor] = useState<any>(null);
  const [visitorConversations, setVisitorConversations] = useState<any[] | null>(null);
  const [visitorLoading, setVisitorLoading] = useState(false);
  const [replyDrafts, setReplyDrafts] = useState<Record<string, string>>({});
  const [replyBusyId, setReplyBusyId] = useState("");
  const [logoRef, setLogoRef] = useState(bot.widget_config.logo || "");
  const [logoPreview, setLogoPreview] = useState(() => widgetLogoUrl(bot.id, bot.widget_config.logo));
  const [launcherIconRef, setLauncherIconRef] = useState(bot.widget_config.launcher_icon_image || "");
  const [launcherIconPreview, setLauncherIconPreview] = useState(() => widgetAssetUrl(bot.id, bot.widget_config.launcher_icon_image, "launcher-icon"));
  const [cropTarget, setCropTarget] = useState<{ variant: "logo" | "launcher"; file: File } | null>(null);
  const [logoUploading, setLogoUploading] = useState(false);
  const [logoUploadError, setLogoUploadError] = useState("");
  const [widgetPreview, setWidgetPreview] = useState(() => ({name:bot.name, greeting:bot.widget_config.greeting, color:bot.widget_config.color, position:bot.widget_config.position, launcherIcon:bot.widget_config.launcher_icon || "sparkle", launcherIconImage:widgetAssetUrl(bot.id, bot.widget_config.launcher_icon_image, "launcher-icon")}));
  const [chatTemplates,setChatTemplates]=useState<any[]>([]);
  const [chatTemplateId,setChatTemplateId]=useState(bot.widget_config.chat_template_id||'classic');
  const [chatCustomization,setChatCustomization]=useState<any>(bot.widget_config.chat_customization||{});
  const [languageConfig, setLanguageConfig] = useState<LanguageConfig>(() => ({
    enabled: Boolean(bot.widget_config.language_config?.enabled),
    languages: Array.isArray(bot.widget_config.language_config?.languages) ? bot.widget_config.language_config!.languages : ['en', 'hi', 'bn', 'te', 'ta', 'ur', 'ml', 'kn'],
    allow_romanized: bot.widget_config.language_config?.allow_romanized ?? true,
    romanized_reply_mode: bot.widget_config.language_config?.romanized_reply_mode || 'match',
  }));
  const [versionHistoryOpen, setVersionHistoryOpen] = useState(false);
  const [agentVersions, setAgentVersions] = useState<any[]>([]);
  const [selectedVersionId, setSelectedVersionId] = useState("");
  const [versionLoading, setVersionLoading] = useState(false);
  const [versionError, setVersionError] = useState("");
  const botPersona = String((bot as any).persona_id || bot.widget_config?.persona?.persona_id || "");
  const isProductBot = botPersona === "ecommerce" || botPersona === "product";
  const [siteUrlInput, setSiteUrlInput] = useState("");
  const [crawlSite, setCrawlSite] = useState(true);
  const [mapProducts, setMapProducts] = useState(isProductBot);
  const [scanBusy, setScanBusy] = useState(false);
  const [scanPreview, setScanPreview] = useState<any>(null);
  const [scanError, setScanError] = useState("");
  const [catalogItems, setCatalogItems] = useState<any[]>([]);
  const [catalogTotal, setCatalogTotal] = useState(0);
  const [catalogSearch, setCatalogSearch] = useState("");
  const [showFeedImport, setShowFeedImport] = useState(false);
  const [feedFormat, setFeedFormat] = useState<"csv" | "json">("csv");
  const [feedPayload, setFeedPayload] = useState("");
  const [feedBusy, setFeedBusy] = useState(false);
  const cacheKey = `${bot.id}:${tab}:${page}`;
  const [data, setData] = useState<any>(() => agentPageCache.get(cacheKey) ?? null),
    [mode, setMode] = useState("upload"),
    [loadError, setLoadError] = useState("");
  const base = "/bots/" + bot.id;
  async function loadCatalog(q = catalogSearch) {
    try {
      const qs = q.trim() ? `?q=${encodeURIComponent(q.trim())}&limit=50` : "?limit=50";
      const res = await api<any>(base + "/products" + qs);
      setCatalogItems(res.items || []);
      setCatalogTotal(Number(res.total || 0));
    } catch {
      /* ignore catalog errors when tab inactive */
    }
  }
  async function scanWebsiteUrl() {
    if (!siteUrlInput.trim()) return;
    setScanBusy(true);
    setScanError("");
    try {
      const res = await api<any>("/crawl/preview", {
        method: "POST",
        body: JSON.stringify({ url: siteUrlInput.trim(), map_products: mapProducts }),
      });
      setScanPreview(res);
      if (res.platform && res.platform !== "website" && !isProductBot) {
        setMapProducts(true);
      }
    } catch (err) {
      setScanError((err as Error).message);
      setScanPreview(null);
    } finally {
      setScanBusy(false);
    }
  }
  useEffect(()=>{let mounted=true;api<any>('/chat-templates').then(data=>{if(mounted)setChatTemplates(data.templates||[])}).catch(()=>{});return()=>{mounted=false}},[bot.id]);
  useEffect(()=>{setChatTemplateId(bot.widget_config.chat_template_id||'classic');setChatCustomization(bot.widget_config.chat_customization||{});setLanguageConfig({enabled:Boolean(bot.widget_config.language_config?.enabled),languages:Array.isArray(bot.widget_config.language_config?.languages)?bot.widget_config.language_config!.languages:['en','hi','bn','te','ta','ur','ml','kn'],allow_romanized:bot.widget_config.language_config?.allow_romanized??true,romanized_reply_mode:bot.widget_config.language_config?.romanized_reply_mode||'match'});},[bot.id, bot.widget_config.language_config]);
  const selectedChatTemplate=chatTemplates.find(template=>template.id===chatTemplateId);
  const currentChatTheme:any={...defaultChatTheme,...(selectedChatTemplate?.config||{}),...chatCustomization};
  const setChatThemeField=(key:string,value:any)=>setChatCustomization((current:any)=>({...current,[key]:value}));
  async function load() {
    const path =
      tab === "Knowledge"
        ? "/documents"
        : tab === "Analytics"
          ? "/analytics/summary"
          : tab === "Conversations"
            ? "/visitors?page=" + page
            : tab === "Improve"
              ? "/flags"
              : null;
    if (path) {
      try {
        const result = await api(base + path);
        agentPageCache.set(cacheKey, result);
        setData(result);
        setLoadError("");
      } catch (e) {
        setLoadError((e as Error).message);
      }
    }
  }
  useEffect(() => {
    setData(agentPageCache.get(cacheKey) ?? null);
    setLoadError("");
    setSelectedVisitor(null);
    setVisitorConversations(null);
  }, [cacheKey]);
  useEffect(() => {
    const ref = bot.widget_config.logo || "";
    setLogoRef(ref);
    setLogoPreview(widgetLogoUrl(bot.id, ref));
  }, [bot.id, bot.widget_config.logo]);
  useEffect(() => {
    const iconRef = bot.widget_config.launcher_icon_image || "";
    setLauncherIconRef(iconRef);
    setLauncherIconPreview(widgetAssetUrl(bot.id, iconRef, "launcher-icon"));
  }, [bot.id, bot.widget_config.launcher_icon_image]);
  useEffect(() => {
    setWidgetPreview({name:bot.name, greeting:bot.widget_config.greeting, color:bot.widget_config.color, position:bot.widget_config.position, launcherIcon:bot.widget_config.launcher_icon || "sparkle", launcherIconImage:widgetAssetUrl(bot.id, bot.widget_config.launcher_icon_image, "launcher-icon")});
  }, [bot.id, bot.name, bot.widget_config.greeting, bot.widget_config.color, bot.widget_config.position, bot.widget_config.launcher_icon, bot.widget_config.launcher_icon_image]);
  useEffect(() => {
    setVersionHistoryOpen(false);
    setAgentVersions([]);
    setSelectedVersionId("");
    setVersionError("");
    setCropTarget(null);
    setLogoUploadError("");
    setSiteUrlInput("");
    setScanPreview(null);
    setScanError("");
    setMapProducts(isProductBot);
    setCrawlSite(true);
    setCatalogItems([]);
    setCatalogTotal(0);
  }, [bot.id, isProductBot]);
  useEffect(() => {
    load();
    if (tab === "Knowledge") {
      void loadCatalog();
    }
  }, [tab, page, bot.id]); // eslint-disable-line
  useEffect(() => {
    if (tab === "Knowledge") {
      const timer = setInterval(() => {
        load();
        void loadCatalog();
      }, 2500);
      return () => clearInterval(timer);
    }
  }, [tab, bot.id, catalogSearch]); // eslint-disable-line
  async function mutate(fn: () => Promise<any>, message: string) {
    await action(fn, message);
    await load();
  }
  async function openVisitor(visitor: any) {
    setSelectedVisitor(visitor);
    setVisitorConversations(null);
    setVisitorLoading(true);
    try {
      const result = await api(base + "/visitor-conversations?visitor_key=" + encodeURIComponent(visitor.key));
      setVisitorConversations(result.items);
    } catch (e) {
      setLoadError((e as Error).message);
    } finally {
      setVisitorLoading(false);
    }
  }
  async function toggleVersionHistory() {
    if (versionHistoryOpen) {setVersionHistoryOpen(false);return;}
    setVersionHistoryOpen(true);setVersionLoading(true);setVersionError("");
    try {
      const result = await api<{items:any[]}>(base + "/versions");
      setAgentVersions(result.items || []);
      setSelectedVersionId(result.items?.[0]?.id || "");
    } catch (e) {setVersionError((e as Error).message);}
    finally {setVersionLoading(false);}
  }
  async function saveDraftVersion() {
    await action(async () => {
      await api(base + "/versions/draft", {method:"POST"});
      const result = await api<{items:any[]}>(base + "/versions");
      setAgentVersions(result.items || []);setSelectedVersionId(result.items?.[0]?.id || "");
    }, "Draft version saved.");
  }
  async function publishCurrentDraft() {
    await action(async () => {
      await api(base,{method:"PATCH",body:JSON.stringify({published:true})});
      if (versionHistoryOpen) {
        const result = await api<{items:any[]}>(base + "/versions");
        setAgentVersions(result.items || []);setSelectedVersionId(result.items?.[0]?.id || "");
      }
    },bot.published?"Published a new major version.":"Your agent is live.");
  }
  async function saveShareableTemplate() {
    const widget_config={color:bot.widget_config.color,greeting:bot.widget_config.greeting,position:bot.widget_config.position,logo:logoRef,launcher_icon:bot.widget_config.launcher_icon||"sparkle",launcher_icon_image:launcherIconRef,chat_template_id:chatTemplateId,chat_customization:chatCustomization,persona:bot.widget_config.persona||{},language_config:languageConfig};
    await action(() => api(base, {method:"PATCH", body:JSON.stringify({widget_config,...(bot.published?{published:true}:{})})}), bot.published?"Shareable chat appearance saved and published.":"Shareable chat appearance saved. Publish the agent to make its link live.");
  }
  async function openExistingCrop(variant: "logo" | "launcher", previewUrl: string) {
    if (!previewUrl || logoUploading || busy) return;
    setLogoUploadError("");
    try {
      const resp = await fetch(previewUrl, { credentials: "include" });
      if (!resp.ok) throw new Error("Could not load existing image for cropping.");
      const blob = await resp.blob();
      const file = new File([blob], variant === "launcher" ? "launcher-icon.png" : "agent-logo.png", { type: blob.type || "image/png" });
      setCropTarget({ variant, file });
    } catch (error) {
      setLogoUploadError((error as Error).message);
    }
  }
  async function uploadCroppedAsset(blob: Blob) {
    if (!cropTarget) return;
    const isLauncher = cropTarget.variant === "launcher";
    setLogoUploadError("");
    setLogoUploading(true);
    const body = new FormData();
    body.append("file", new File([blob], isLauncher ? "launcher-icon.png" : "agent-logo.png", { type: "image/png" }));
    try {
      if (isLauncher) {
        const result = await api<{ launcher_icon: string; launcher_icon_image: string; launcher_icon_url: string }>(base + "/widget/launcher-icon", {
          method: "POST",
          body,
        });
        const nextUrl = widgetAssetUrl(bot.id, result.launcher_icon_image, "launcher-icon");
        setLauncherIconRef(result.launcher_icon_image);
        setLauncherIconPreview(nextUrl);
        setWidgetPreview((current) => ({ ...current, launcherIcon: "custom", launcherIconImage: nextUrl }));
        setCropTarget(null);
        await refresh();
        notify("Chat launcher icon cropped and saved.");
      } else {
        const result = await api<{ logo: string; logo_url: string }>(base + "/widget/logo", {
          method: "POST",
          body,
        });
        setLogoRef(result.logo);
        setLogoPreview(widgetLogoUrl(bot.id, result.logo));
        setCropTarget(null);
        await refresh();
        notify("Logo cropped and saved.");
      }
    } catch (error) {
      setLogoUploadError((error as Error).message);
    } finally {
      setLogoUploading(false);
    }
  }
  async function restoreMajorVersion(version: any) {
    if (version.kind !== "major") return;
    if (!await confirmDialog({title:`Restore version ${version.version}?`,description:"This publishes a new major version using the selected snapshot. The current version will remain in history.",confirmText:"Restore and publish",tone:"danger"})) return;
    await action(async () => {
      await api(base + "/versions/" + version.id + "/restore", {method:"POST"});
      const result = await api<{items:any[]}>(base + "/versions");
      setAgentVersions(result.items || []);setSelectedVersionId(result.items?.[0]?.id || "");
    }, `Restored version ${version.version} as a new major version.`);
  }
  if (loadError) return <div className="error">{loadError}</div>;
  if (tab === "Workflow") return <WorkflowStudio bot={bot} notify={notify} />;
  if (tab === "Integrations") return <ChannelsPanel bot={bot} notify={notify} onUpgrade={onUpgrade} />;
  if (tab === "Logs") return <AgentLogs bot={bot} />;
  if (tab === "Playground")
    return (
      <div className="playground">
        <div className="playground-copy">
          <span className="badge">TEST BEFORE YOU SHARE</span>
          <h2>
            Give your knowledge
            <br />a voice.
          </h2>
          <p>
            Ask the questions your visitors would ask. Inspect the source
            citations and tune your knowledge before publishing.
          </p>
          <div className="tip">
            <ShieldCheck size={19} />
            <p>
              Missing evidence? Your agent will say it doesn&apos;t know. Look
              in Improve to fill the gaps.
            </p>
          </div>
        </div>
        <Chat
          publicKey={bot.public_key}
          name={bot.name}
          greeting={bot.widget_config.greeting}
          color={bot.widget_config.color}
          logo={widgetLogoUrl(bot.id, bot.widget_config.logo)}
          theme={currentChatTheme}
          personaConfig={bot.widget_config.persona}
          languageConfig={{ ...languageConfig, enabled: Boolean(languageConfig.enabled && multilingualAllowed) }}
          onDone={() => {
            refresh().catch(() => {});
          }}
        />
      </div>
    );
  if (["Knowledge", "Analytics", "Conversations", "Improve"].includes(tab) && data === null)
    return <div className="workspace-loading" aria-live="polite"><span className="workspace-loading-title">Loading {tab.toLowerCase()}…</span><i/><i/><i/></div>;
  if (tab === "Knowledge")
    return (
      <>
        <div className="section-heading">
          <div>
            <h2>Knowledge sources</h2>
            <p>The better the knowledge, the better the answers.</p>
          </div>
          <button
            className="secondary"
            disabled={busy}
            onClick={() =>
              mutate(
                () => api(base + "/retrain", { method: "POST" }),
                "Retraining queued.",
              )
            }
          >
            <Zap size={15} /> Retrain agent
          </button>
        </div>
        <div className="knowledge-layout">
          <div className="panel source-list">
            {data?.length ? (
              data.map((d: any) => (
                <div className="source-row" key={d.id}>
                  <div className="source-icon">
                    {d.source_type === "url" ? (
                      <Globe size={20} />
                    ) : (
                      <FileText size={20} />
                    )}
                  </div>
                  <div>
                    <strong>{d.name}</strong>
                    <p>
                      {d.chunk_count} chunks · {d.source_type.toUpperCase()}
                      {d.error ? " · " + d.error : ""}
                    </p>
                    {d.source_type === "url" && d.crawl_meta && (
                      <>
                        <div className="crawl-meta-bar">
                          {d.crawl_meta.platform && d.crawl_meta.platform !== "website" && (
                            <span className="crawl-meta-badge">{String(d.crawl_meta.platform).toUpperCase()}</span>
                          )}
                          <span className="crawl-meta-badge">
                            {Number(d.crawl_meta.pages_crawled || 0)}
                            {d.crawl_meta.crawl_limit ? ` / ${d.crawl_meta.crawl_limit}` : ""} pages crawled
                          </span>
                          {Number(d.crawl_meta.products_mapped || 0) > 0 && (
                            <span className="crawl-meta-badge">
                              <Package size={11} /> {Number(d.crawl_meta.products_mapped).toLocaleString()} products mapped
                            </span>
                          )}
                        </div>
                        {Array.isArray(d.crawl_meta.crawled_urls) && d.crawl_meta.crawled_urls.length > 0 && (
                          <details className="crawl-pages-details">
                            <summary>View crawled URLs ({d.crawl_meta.crawled_urls.length})</summary>
                            <ul className="crawl-pages-list">
                              {d.crawl_meta.crawled_urls.slice(0, 50).map((u: string) => (
                                <li key={u}>{u}</li>
                              ))}
                            </ul>
                          </details>
                        )}
                      </>
                    )}
                  </div>
                  <span
                    className={
                      "status " +
                      (d.status === "READY"
                        ? "live"
                        : d.status === "FAILED"
                          ? "failed"
                          : "draft")
                    }
                  >
                    <i />
                    {d.status.toLowerCase()}
                  </span>
                  {d.source_type === "url" && (
                    <button
                      className="icon-button"
                      title="Re-sync website crawl & catalog"
                      disabled={busy || d.status === "PROCESSING"}
                      onClick={() =>
                        mutate(
                          () =>
                            api(base + "/documents/" + d.id + "/resync", {
                              method: "POST",
                            }),
                          "Website re-sync queued.",
                        )
                      }
                    >
                      <RefreshCw size={15} />
                    </button>
                  )}
                  <button
                    className="icon-button"
                    title="Delete source"
                    onClick={async () => {
                      if (await confirmDialog({ title: "Delete this source?", description: "This also removes its searchable chunks from this agent.", confirmText: "Delete source", tone: "danger" }))
                        mutate(
                          () =>
                            api(base + "/documents/" + d.id, {
                              method: "DELETE",
                            }),
                          "Source deleted.",
                        );
                    }}
                  >
                    <Trash2 size={15} />
                  </button>
                </div>
              ))
            ) : (
              <Empty
                title="Teach your agent something new"
                text="Add a document, website, or knowledge note. Your agent will find its answers here."
              />
            )}
          </div>
          <div className="panel add-source" data-tour="knowledge-add-box">
            <h3>Add knowledge</h3>
            <div className="segmented">
              {["upload", "website", "text"].map((m) => (
                <button
                  className={mode === m ? "active" : ""}
                  onClick={() => setMode(m)}
                  key={m}
                >
                  {m[0].toUpperCase() + m.slice(1)}
                </button>
              ))}
            </div>
            {mode === "upload" ? (
              <label className="upload-zone">
                <Upload size={28} />
                <strong>Choose a document</strong>
                <span>PDF, DOCX, TXT, Markdown</span>
                <small>Up to 10 MB · Readable text required</small>
                <input
                  type="file"
                  accept=".pdf,.docx,.txt,.md"
                  hidden
                  disabled={busy}
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) {
                      const form = new FormData();
                      form.append("file", file);
                      mutate(
                        () =>
                          api(base + "/documents/upload", {
                            method: "POST",
                            body: form,
                          }),
                        "Document queued for training.",
                      );
                    }
                    e.target.value = "";
                  }}
                />
              </label>
            ) : (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const form = new FormData(e.currentTarget);
                  const el = e.currentTarget;
                  mutate(async () => {
                    await api(base + "/documents", {
                      method: "POST",
                      body: JSON.stringify({
                        name: form.get("name"),
                        ...(mode === "website"
                          ? {
                              url: siteUrlInput.trim() || form.get("url"),
                              crawl_site: crawlSite,
                              map_products: mapProducts,
                            }
                          : { content: form.get("content") }),
                      }),
                    });
                    el.reset();
                    setSiteUrlInput("");
                    setScanPreview(null);
                    setScanError("");
                  }, "Source queued for training.");
                }}
              >
                <label>
                  Source name
                  <input
                    name="name"
                    placeholder="e.g. Store website or docs"
                    required
                    maxLength={200}
                  />
                </label>
                {mode === "website" ? (
                  <>
                    <label>
                      Public website URL
                      <div className="crawl-url-input-row">
                        <input
                          name="url"
                          type="url"
                          required
                          value={siteUrlInput}
                          onChange={(e) => {
                            setSiteUrlInput(e.target.value);
                            setScanPreview(null);
                            setScanError("");
                          }}
                          placeholder="https://example.com"
                        />
                        {siteUrlInput.trim() && (
                          <button
                            type="button"
                            className="secondary crawl-scan-btn"
                            onClick={() => void scanWebsiteUrl()}
                            disabled={scanBusy}
                          >
                            {scanBusy ? <Loader2 size={14} className="spin" /> : <Search size={14} />}
                            {scanBusy ? "Scanning…" : "Scan site"}
                          </button>
                        )}
                      </div>
                      <small>
                        Discovers sitemap &amp; internal pages within your plan crawl limit.
                      </small>
                    </label>
                    <div className="crawl-options-row">
                      <label className="crawl-check">
                        <input
                          type="checkbox"
                          checked={crawlSite}
                          onChange={(e) => setCrawlSite(e.target.checked)}
                        />
                        <span>Full multi-page site crawl</span>
                      </label>
                      <label className="crawl-check">
                        <input
                          type="checkbox"
                          checked={mapProducts}
                          onChange={(e) => setMapProducts(e.target.checked)}
                        />
                        <span>Map product catalog (e-commerce / products only)</span>
                      </label>
                    </div>
                    {scanError && <p className="crawl-scan-error">{scanError}</p>}
                    {scanPreview && (
                      <div className="crawl-preview-box">
                        <div className="crawl-preview-head">
                          <span>
                            <strong>{scanPreview.platform === "website" ? "Website" : String(scanPreview.platform).toUpperCase()}</strong> detected ·
                            up to <strong>{scanPreview.will_crawl_pages}</strong> pages
                            {mapProducts ? ` · up to ${scanPreview.will_map_products} products` : ""}
                          </span>
                          <small>Plan: {scanPreview.plan_limits?.crawl_pages ?? 5} pages / {scanPreview.plan_limits?.catalog_products ?? 10} products</small>
                        </div>
                      </div>
                    )}
                  </>
                ) : (
                  <label>
                    Knowledge
                    <textarea
                      name="content"
                      rows={8}
                      required
                      placeholder="Paste the information your agent should know…"
                    />
                  </label>
                )}
                <button className="primary full" disabled={busy}>
                  Add source <Plus size={15} />
                </button>
              </form>
            )}
            <p className="source-note">
              <ShieldCheck size={13} /> Sources belong only to this agent.
            </p>
          </div>
        </div>
        {(isProductBot || catalogTotal > 0) && (
          <section className="panel catalog-panel">
            <div className="catalog-panel-head">
              <div>
                <h3><Package size={16} /> Mapped Product Catalog ({catalogTotal.toLocaleString()})</h3>
                <p>Structured products extracted from e-commerce sites (Shopify, WooCommerce, JSON-LD) or CSV/JSON feeds.</p>
              </div>
              <div className="catalog-actions">
                <input
                  className="catalog-search"
                  placeholder="Search mapped products…"
                  value={catalogSearch}
                  onChange={(e) => {
                    const q = e.target.value;
                    setCatalogSearch(q);
                    void loadCatalog(q);
                  }}
                />
                <button
                  type="button"
                  className="secondary"
                  onClick={() => setShowFeedImport((v) => !v)}
                >
                  <Upload size={14} /> {showFeedImport ? "Hide feed import" : "Import CSV / JSON feed"}
                </button>
              </div>
            </div>
            {showFeedImport && (
              <form
                className="catalog-import-box"
                onSubmit={async (e) => {
                  e.preventDefault();
                  setFeedBusy(true);
                  try {
                    const res = await api<any>(base + "/products/import", {
                      method: "POST",
                      body: JSON.stringify({ format: feedFormat, content: feedPayload }),
                    });
                    notify(`Imported ${res.products_imported} products (${res.limit} plan limit).`);
                    setFeedPayload("");
                    setShowFeedImport(false);
                    await load();
                    await loadCatalog();
                  } catch (err) {
                    notify((err as Error).message);
                  } finally {
                    setFeedBusy(false);
                  }
                }}
              >
                <div className="catalog-actions">
                  <label style={{ display: "flex", alignItems: "center", gap: 8, margin: 0 }}>
                    Format
                    <select value={feedFormat} onChange={(e) => setFeedFormat(e.target.value as "csv" | "json")}>
                      <option value="csv">CSV (title, price, currency, url, description, category, stock)</option>
                      <option value="json">JSON array</option>
                    </select>
                  </label>
                </div>
                <textarea
                  rows={5}
                  required
                  value={feedPayload}
                  onChange={(e) => setFeedPayload(e.target.value)}
                  placeholder={
                    feedFormat === "csv"
                      ? "title,price,currency,url,category,stock\nRunning Shoes,2999,INR,https://store.example/p/shoes,Footwear,in_stock"
                      : '[{"title":"Running Shoes","price":"2999","currency":"INR","url":"https://store.example/p/shoes"}]'
                  }
                />
                <div>
                  <button className="primary" type="submit" disabled={feedBusy}>
                    {feedBusy ? "Importing…" : "Import products into catalog"}
                  </button>
                </div>
              </form>
            )}
            {catalogItems.length > 0 ? (
              <div className="catalog-grid">
                {catalogItems.map((item: any) => (
                  <article className="catalog-card" key={item.id}>
                    <div className="catalog-card-top">
                      <strong>{item.title}</strong>
                      {item.price && (
                        <span className="catalog-price">
                          {item.currency || ""} {item.price}
                        </span>
                      )}
                    </div>
                    {item.description && <p>{item.description}</p>}
                    <div className="catalog-card-meta">
                      <span>{item.category || item.source_platform || "Product"}{item.availability ? ` · ${item.availability}` : ""}</span>
                      {item.product_url && (
                        <a href={item.product_url} target="_blank" rel="noreferrer">View page</a>
                      )}
                    </div>
                  </article>
                ))}
              </div>
            ) : (
              <p className="muted" style={{ margin: 0 }}>
                No mapped products yet. Crawl an e-commerce store URL above or import a CSV / JSON product feed.
              </p>
            )}
          </section>
        )}
      </>
    );
  if (tab === "Analytics")
    return data ? (
      <>
        <RoiDigestPanel botId={bot.id} notify={notify} />
        <div className="overview-grid">
          <Metric
            icon={<MessageSquare size={18} />}
            label="Messages answered"
            value={String(data.messages)}
            note={`${data.conversations} conversations`}
          />
          <Metric
            icon={<ShieldCheck size={18} />}
            label="Retrieval confidence"
            value={Math.round(data.avg_confidence * 100) + "%"}
            note={`${Math.round(data.abstain_rate * 100)}% abstain rate`}
          />
          <Metric
            icon={<Zap size={18} />}
            label="Estimated model cost"
            value={"$" + (data.cost_cents / 100).toFixed(4)}
            note={`${data.tokens.toLocaleString()} tokens`}
          />
          <Metric
            icon={<Activity size={18} />}
            label="p95 response time"
            value={(data.p95_latency_ms / 1000).toFixed(2) + "s"}
            note={`${data.open_flags} questions to improve`}
          />
        </div>
        <div className="panel chart-panel">
          <h3>Conversation activity</h3>
          {data.daily.length ? (
            <div className="bar-chart">
              {data.daily.map((d: any) => (
                <div key={d.date}>
                  <strong>{d.messages}</strong>
                  <i
                    style={{
                      height: Math.max(
                        8,
                        (d.messages /
                          Math.max(...data.daily.map((x: any) => x.messages))) *
                          150,
                      ),
                    }}
                  />
                  <span>{d.date.slice(5)}</span>
                </div>
              ))}
            </div>
          ) : (
            <Empty
              title="Your story starts with a question"
              text="Try your agent in Playground. Activity and quality metrics will appear here."
            />
          )}
        </div>
        <EvalPanel base={base} />
      </>
    ) : (
      <p>Loading analytics…</p>
    );
  if (tab === "Conversations")
    return data ? (
      <>
      <div className="panel conversations-panel">
        {selectedVisitor ? (
          <>
            <div className="visitor-detail-heading">
              <button className="secondary" onClick={() => {setSelectedVisitor(null);setVisitorConversations(null);setLoadError("");}}><ArrowLeft size={14}/> All users</button>
              <div><h2>{selectedVisitor.user_name || (selectedVisitor.user_id ? "User" : "Anonymous visitor")}</h2><p>{selectedVisitor.user_id ? `User ID: ${selectedVisitor.user_id}` : `Visitor ID: ${selectedVisitor.visitor_id}`}</p></div>
              <span>{selectedVisitor.conversation_count} conversations</span>
            </div>
            {visitorLoading ? <p className="visitor-loading">Loading conversations…</p> : visitorConversations?.length ? visitorConversations.map((c: any) => (
              <details className="conversation" key={c.id} open={visitorConversations.length === 1}>
                <summary>
                  <MessageSquare size={17}/>
                  <div>
                    <strong>{c.messages.find((m: any) => m.role === "user")?.content || "Conversation"}</strong>
                    <span>
                      <span className="channel-pill">
                        {c.channel && c.channel !== "web" && <IntegrationLogo id={c.channel} size={13} />}
                        {c.channel || "web"}
                      </span>{" "}
                      · {new Date(c.created_at).toLocaleString()} · {c.messages.length} messages
                      {c.handoff_active ? " · Human takeover active" : ""}
                    </span>
                  </div>
                  <ChevronRight size={17}/>
                </summary>
                <div className="conversation-messages">
                  <div className="handoff-bar">
                    <span className="subtle">
                      {c.handoff_active
                        ? "AI auto-reply is paused on this thread. Replies below go directly to the customer."
                        : "AI auto-reply is active. Take over anytime to pause AI and reply manually."}
                    </span>
                    <button
                      type="button"
                      className="secondary"
                      disabled={replyBusyId === c.id}
                      onClick={() =>
                        void (async () => {
                          setReplyBusyId(c.id);
                          try {
                            const res = await api<any>(`${base}/conversations/${c.id}/handoff`, {
                              method: "PATCH",
                              body: JSON.stringify({ active: !c.handoff_active }),
                            });
                            setVisitorConversations((prev) =>
                              prev ? prev.map((row) => (row.id === c.id ? { ...row, handoff_active: Boolean(res.handoff_active) } : row)) : prev,
                            );
                            notify(res.handoff_active ? "Human takeover enabled." : "AI auto-reply resumed.");
                          } catch (err) {
                            notify((err as Error).message);
                          } finally {
                            setReplyBusyId("");
                          }
                        })()
                      }
                    >
                      {c.handoff_active ? "Resume AI auto-reply" : "Take over chat"}
                    </button>
                  </div>
                  {c.messages.map((m: any) => <div key={m.id} className={"message " + m.role}><small>{m.role === "user" ? (c.user_name || "Visitor") : (m.trace?.handoff ? "Team reply" : bot.name)}</small><div className="message-body">{m.content}</div>{m.role === "assistant" && !m.trace?.handoff && <details className="trace"><summary>Inspect trace · {m.latency_ms} ms · {m.tokens} tokens</summary><pre>{JSON.stringify({confidence:m.confidence,citations:m.citations,trace:m.trace,cost_cents:m.cost_cents},null,2)}</pre></details>}</div>)}
                  <form
                    className="handoff-reply-form"
                    onSubmit={(e) => {
                      e.preventDefault();
                      const text = (replyDrafts[c.id] || "").trim();
                      if (!text) return;
                      void (async () => {
                        setReplyBusyId(c.id);
                        try {
                          const res = await api<any>(`${base}/conversations/${c.id}/reply`, {
                            method: "POST",
                            body: JSON.stringify({ message: text }),
                          });
                          setReplyDrafts((prev) => ({ ...prev, [c.id]: "" }));
                          await openVisitor(selectedVisitor);
                          notify(
                            c.channel && c.channel !== "web"
                              ? res.delivered
                                ? `Reply delivered to ${c.channel}.`
                                : `Saved reply (${res.delivery_error || "channel delivery pending"}).`
                              : "Reply recorded.",
                          );
                        } catch (err) {
                          notify((err as Error).message);
                        } finally {
                          setReplyBusyId("");
                        }
                      })();
                    }}
                  >
                    <input
                      placeholder={c.channel && c.channel !== "web" ? `Send human reply to ${c.channel}…` : "Send a team reply…"}
                      value={replyDrafts[c.id] || ""}
                      onChange={(e) => setReplyDrafts((prev) => ({ ...prev, [c.id]: e.target.value }))}
                    />
                    <button type="submit" className="primary" disabled={replyBusyId === c.id || !(replyDrafts[c.id] || "").trim()}>
                      Send reply
                    </button>
                  </form>
                </div>
              </details>
            )) : <Empty title="No conversations yet" text="Conversations from this user will appear here."/>}
          </>
        ) : data.items.length ? (
          data.items.map((c: any) => (
            <button className="visitor-list-row" key={c.key} onClick={() => openVisitor(c)}>
              <span className="visitor-avatar">
                {c.channel && c.channel !== "web" ? <IntegrationLogo id={c.channel} size={18} /> : <UserRound size={17}/>}
              </span>
              <span className="visitor-list-copy">
                <strong>
                  {c.user_name || (c.user_id ? "User" : "Anonymous visitor")}{" "}
                  <span className="channel-pill">{c.channel || "web"}</span>
                </strong>
                <small>{c.user_id ? `User ID: ${c.user_id}` : `Visitor ID: ${c.visitor_id}`}</small>
                <small>Last active {new Date(c.last_seen).toLocaleString()} · {c.last_message || "No messages yet"}</small>
              </span>
              <span className="visitor-count">{c.conversation_count} {c.conversation_count === 1 ? "conversation" : "conversations"}</span><ChevronRight size={17}/>
            </button>
          ))
        ) : (
          <Empty
            title="No users yet"
            text="When people chat with your agent, they’ll appear here with their conversation history."
          />
        )}
        <div className="pagination">
          <button
            className="secondary"
            disabled={page === 1}
            onClick={() => setPage(page - 1)}
          >
            Previous
          </button>
          <span>
            Page {page} · {data.total} users
          </span>
          <button
            className="secondary"
            disabled={page * 20 >= data.total}
            onClick={() => setPage(page + 1)}
          >
            Next
          </button>
        </div>
      </div>
      <LeadInboxPanel botId={bot.id} notify={notify} />
      </>
    ) : (
      <p>Loading conversations…</p>
    );
  if (tab === "Improve")
    return (
      <>
        <div className="section-heading">
          <div>
            <h2>Close the knowledge gaps</h2>
            <p>Turn unanswered questions into useful, verified knowledge.</p>
          </div>
        </div>
        <div className="panel">
          {data?.length ? (
            data.map((f: any) => (
              <div className="flag-row" key={f.id}>
                <div className="flag-heading">
                  <HelpCircle size={18} />
                  <strong>{f.question}</strong>
                  <span
                    className={
                      "status " + (f.status === "resolved" ? "live" : "draft")
                    }
                  >
                    {f.status}
                  </span>
                </div>
                <p className="muted">{f.reason.replaceAll("_", " ")}</p>
                {f.status === "open" && (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      const form = new FormData(e.currentTarget);
                      mutate(
                        () =>
                          api(base + "/flags/" + f.id + "/fix", {
                            method: "POST",
                            body: JSON.stringify({
                              answer: form.get("answer"),
                            }),
                          }),
                        "Verified answer added to knowledge.",
                      );
                    }}
                  >
                    <textarea
                      name="answer"
                      required
                      minLength={10}
                      placeholder="Write the verified answer your agent should use…"
                    />
                    <button className="primary" disabled={busy}>
                      <Zap size={14} /> Save & train
                    </button>
                  </form>
                )}
              </div>
            ))
          ) : (
            <Empty
              title="No knowledge gaps yet"
              text="Unanswered, low-confidence, and frustrated questions appear here after a conversation."
            />
          )}
        </div>
      </>
    );
  if (tab === "Deploy") {
    const snippet = `<script src="${API}/widget.js" data-agent-key="${bot.public_key}" async></script>`;
    const link =
      typeof window !== "undefined"
        ? window.location.origin + "/chat/" + bot.slug
        : "";
    return (
      <>
      <div className="deploy-grid">
        <div className="panel deploy-panel">
          <div className="empty-icon">
            <Globe size={27} />
          </div>
          <h2>Ready for the real world?</h2>
          <p>
            Publish saved agent settings as a major release. Publishing again
            without changes keeps the current version.
          </p>
          <div className="agent-publish-controls">
            {bot.version_history_enabled && bot.draft_needs_save && <button className="secondary" disabled={busy} onClick={() => void saveDraftVersion()}><FileText size={14}/>Save draft version</button>}
            <button className="primary" data-tour="publish-agent-btn" disabled={busy || (bot.published && !bot.draft_changed)} onClick={() => void publishCurrentDraft()}>{bot.published ? bot.draft_changed ? "Publish major version" : `Published${bot.published_version ? ` · v${bot.published_version}` : ""}` : "Publish agent"}<ArrowRight size={16}/></button>
            {bot.published && <button className="secondary" disabled={busy} onClick={() => action(() => api(base,{method:"PATCH",body:JSON.stringify({published:false})}),"Agent unpublished.")}>Unpublish</button>}
          </div>
          <p className="agent-publish-status">{bot.draft_changed ? "Draft changes are ready to publish." : bot.published ? `This version is live${bot.published_version ? ` · v${bot.published_version}` : ""}.` : "Publish this agent when it is ready."}</p>
          {bot.version_history_enabled && <button className="version-history-toggle" onClick={() => void toggleVersionHistory()}>{versionHistoryOpen ? "Hide version history" : "View version history"}<ChevronRight size={14}/></button>}
          <div className="divider" />
          <label>
            Shareable chat link
            <input value={link} readOnly />
          </label>
          <div className="button-row">
            <button
              className="secondary"
              onClick={() =>
                navigator.clipboard
                  .writeText(link)
                  .then(() => notify("Chat link copied."))
                  .catch(() => notify("Select and copy the link manually."))
              }
            >
              Copy link
            </button>
            {bot.published && (
              <a
                className="secondary"
                href={link}
                target="_blank"
                rel="noreferrer"
              >
                Open chat <ExternalLink size={14} />
              </a>
            )}
          </div>
          <QrPosterPanel bot={bot} chatLink={link} notify={notify} />
        </div>
        <div className="panel deploy-panel">
          <div className="empty-icon">
            <Code2 size={27} />
          </div>
          <h2>At home on any website.</h2>
          <p>
            Add this script before the closing <code>&lt;/body&gt;</code> tag.
            The widget loads only when your agent is published. Pass each signed-in visitor’s stable ID and optional display name with <code>data-user-id</code> and <code>data-user-name</code> to group their conversations.
          </p>
          <pre className="embed-code">{snippet}</pre>
          <button
            className="secondary"
            onClick={() =>
              navigator.clipboard
                .writeText(snippet)
                .then(() => notify("Embed snippet copied."))
                .catch(() => notify("Select and copy the snippet manually."))
            }
          >
            Copy embed code <Code2 size={15} />
          </button>
          <div className="tip">
            <ShieldCheck size={18} />
            <p>
              The public key allows chat with this agent only. It cannot access
              your dashboard.
            </p>
          </div>
        </div>
      </div>
      <section className="panel shareable-template-studio">
        <div className="shareable-studio-heading"><div><span className="eyebrow">SHAREABLE CHAT LINK</span><h2>Choose and customize its appearance</h2><p>Preview the hosted chat, choose a starting template, and customize its components for this agent.</p></div><span className={bot.published?"shareable-live":"shareable-draft"}>{bot.published?"Published link":"Draft preview"}</span></div>
        <div className="shareable-studio-grid">
          <section className="shareable-template-choices"><div className="shareable-subheading"><h3>Templates</h3><span>{chatTemplates.filter(template=>template.active!==false||template.id===chatTemplateId).length} available</span></div><div className="shareable-template-choice-list">{chatTemplates.filter(template=>template.active!==false||template.id===chatTemplateId).map(template=><button type="button" key={template.id} className={chatTemplateId===template.id?"selected":""} onClick={()=>{if(template.active===false&&template.id!==chatTemplateId)return;setChatTemplateId(template.id);setChatCustomization({});}}><span className="shareable-template-swatch" style={{background:template.config?.accent_color||"#d6ff63"}}/><span><strong>{template.name}</strong><small>{template.description||"Chat experience template"}</small></span><i>{chatTemplateId===template.id?"Selected":"Use template"}</i></button>)}</div></section>
          <section className="shareable-template-controls"><div className="shareable-subheading"><h3>Customize components</h3><span>Per-agent settings</span></div><div className="shareable-control-grid"><label>Layout<select value={currentChatTheme.layout} onChange={event=>setChatThemeField("layout",event.target.value)}>{(["classic","minimal","studio","helpdesk","knowledge","concierge","boutique","bold","editorial","compact","night"]).map(layout=><option key={layout} value={layout}>{layout[0].toUpperCase()+layout.slice(1)}</option>)}</select></label>{([['accent_color','Accent'],['surface_color','Background'],['text_color','Text'],['muted_color','Muted text']] as [string,string][]).map(([key,label])=><label key={key}>{label}<input type="color" value={currentChatTheme[key]} onChange={event=>setChatThemeField(key,event.target.value)}/></label>)}{([['header_subtitle','Header subtitle'],['welcome_title','Welcome headline'],['suggested_prompt','Quick reply'],['footer_text','Footer text']] as [string,string][]).map(([key,label])=><label className="wide" key={key}>{label}<input maxLength={key==='suggested_prompt'?180:120} value={currentChatTheme[key]} onChange={event=>setChatThemeField(key,event.target.value)}/></label>)}</div><div className="shareable-control-toggles">{([['show_header','Header'],['show_avatar','Avatar'],['show_header_subtitle','Subtitle'],['show_new_chat','New chat'],['show_welcome','Welcome'],['show_welcome_icon','Welcome icon'],['show_suggestion','Quick reply'],['show_citations','Citations'],['show_footer','Footer']] as [string,string][]).map(([key,label])=><label key={key}><input type="checkbox" checked={currentChatTheme[key]} onChange={event=>setChatThemeField(key,event.target.checked)}/>{label}</label>)}</div><button type="button" className="primary shareable-save-button" onClick={()=>void saveShareableTemplate()} disabled={busy}>{bot.published?"Save and publish":"Save appearance"} <Check size={14}/></button><small className="shareable-publish-note">{bot.published?"Saving publishes this appearance to the live shareable link.":"Saved as a draft. Publish the agent to make its link live."}</small></section>
          <section className="shareable-template-preview"><div className="shareable-subheading"><div><h3>Live preview</h3><span>{link}</span></div>{bot.published&&<a href={link} target="_blank" rel="noreferrer">Open link <ExternalLink size={12}/></a>}</div><div className={`shareable-chat-stage hosted-chat hosted-${currentChatTheme.layout||"classic"}`}><Chat preview publicView publicKey={bot.public_key} name={bot.name} greeting={bot.widget_config.greeting} color={bot.widget_config.color} logo={logoPreview} theme={currentChatTheme} personaConfig={bot.widget_config.persona}/></div></section>
        </div>
      </section>
      <PersonaFeaturesPanel
        bot={bot}
        busy={busy}
        notify={notify}
        onSavePersona={async (persona) => {
          const widget_config = {
            color: bot.widget_config.color,
            greeting: bot.widget_config.greeting,
            position: bot.widget_config.position,
            logo: logoRef,
            launcher_icon: bot.widget_config.launcher_icon || "sparkle",
            launcher_icon_image: launcherIconRef,
            chat_template_id: chatTemplateId,
            chat_customization: chatCustomization,
            persona,
            language_config: languageConfig,
          };
          await action(
            () => api(base, { method: "PATCH", body: JSON.stringify({ widget_config, ...(bot.published ? { published: true } : {}) }) }),
            bot.published ? "Persona power-ups saved and published." : "Persona power-ups saved.",
          );
        }}
      />
      {versionHistoryOpen && bot.version_history_enabled && <section className="panel agent-version-panel"><div className="section-heading"><div><h2>Agent versions</h2><p>Major versions are published releases. Minor versions are saved drafts.</p></div></div>{versionLoading ? <p className="version-state">Loading versions…</p> : versionError ? <div className="error" role="alert">{versionError}</div> : !agentVersions.length ? <p className="version-state">No saved versions yet.</p> : <><label>Choose a version<select value={selectedVersionId} onChange={event=>setSelectedVersionId(event.target.value)}>{agentVersions.map(version=><option key={version.id} value={version.id}>v{version.version} · {version.kind === "major" ? "Published" : "Draft"} · {new Date(version.created_at).toLocaleString()}</option>)}</select></label>{(()=>{const version=agentVersions.find(item=>item.id===selectedVersionId);if(!version)return null;return <div className="agent-version-details"><div><strong>Version {version.version}</strong><span className={version.kind}>{version.kind === "major" ? "Published major version" : "Saved minor draft"}</span><time>{new Date(version.created_at).toLocaleString()}</time></div><pre>{JSON.stringify(version.snapshot,null,2)}</pre>{version.kind === "major"&&<button className="secondary" disabled={busy} onClick={()=>void restoreMajorVersion(version)}><RefreshCw size={14}/>Restore and publish this version</button>}</div>;})()}</>}</section>}
      </>
    );
  }
  if (tab === "Settings")
    return (
      <>
        <form
          className="panel settings-panel"
          onSubmit={(e) => {
            e.preventDefault();
            const form = new FormData(e.currentTarget);
            action(
              () =>
                api(base, {
                  method: "PATCH",
                  body: JSON.stringify({
                    name: form.get("name"),
                    description: form.get("description"),
                    system_prompt: form.get("prompt"),
                    threshold: Number(form.get("threshold")),
                    widget_config: {
                      color: form.get("color"),
                      greeting: form.get("greeting"),
                      position: form.get("position"),
                      logo: logoRef,
                      launcher_icon: widgetPreview.launcherIcon,
                      launcher_icon_image: launcherIconRef,
                      chat_template_id: chatTemplateId,
                      chat_customization: chatCustomization,
                      persona: bot.widget_config.persona || {},
                      language_config: languageConfig,
                    },
                  }),
                }),
              "Agent settings saved.",
            );
          }}
        >
        <h2>Make it yours</h2>
        <div className="form-grid">
          <label>
            Agent name
            <input
              name="name"
              defaultValue={bot.name}
              onChange={event=>setWidgetPreview(current=>({...current,name:event.target.value}))}
              required
              maxLength={80}
            />
          </label>
          <label>
            Description
            <input
              name="description"
              defaultValue={bot.description}
              maxLength={500}
            />
          </label>
        </div>
        <label>
          Answer style and instructions
          <textarea
            name="prompt"
            defaultValue={bot.system_prompt}
            maxLength={3000}
            rows={3}
          />
          <small>
            Grounding and safety rules take precedence over style instructions.
          </small>
        </label>
        <label>
          Welcome message
          <input
            name="greeting"
            defaultValue={bot.widget_config.greeting}
            onChange={event=>setWidgetPreview(current=>({...current,greeting:event.target.value}))}
            maxLength={500}
          />
        </label>
        <div className="form-grid">
          <label>
            Accent color
            <input
              name="color"
              type="color"
              defaultValue={bot.widget_config.color}
              onChange={event=>setWidgetPreview(current=>({...current,color:event.target.value}))}
            />
          </label>
          <label>
            Widget position
            <select name="position" defaultValue={bot.widget_config.position} onChange={event=>setWidgetPreview(current=>({...current,position:event.target.value}))}>
              <option value="right">Bottom right</option>
              <option value="left">Bottom left</option>
            </select>
          </label>
          <label>
            Chat launcher icon
            <select
              name="launcher_icon"
              value={widgetPreview.launcherIcon}
              onChange={(event) =>
                setWidgetPreview((current) => ({ ...current, launcherIcon: event.target.value }))
              }
            >
              <option value="sparkle">Sparkle</option>
              <option value="message">Message bubble</option>
              <option value="chat">Chat bubble</option>
              <option value="headset">Headset</option>
              {launcherIconPreview && <option value="custom">Custom uploaded image</option>}
            </select>
          </label>
        </div>
        <div className="widget-logo-field">
          <span className="widget-logo-label">Custom chat launcher icon (upload &amp; crop)</span>
          <div className="widget-logo-upload">
            <label className="secondary logo-upload-button">
              <Upload size={14} />
              {logoUploading && cropTarget?.variant === "launcher"
                ? "Saving launcher icon…"
                : launcherIconPreview
                  ? "Change launcher icon"
                  : "Upload & crop icon"}
              <input
                type="file"
                accept=".png,.jpg,.jpeg,.webp,.gif,image/png,image/jpeg,image/webp,image/gif"
                disabled={logoUploading || busy}
                onChange={(event) => {
                  const input = event.currentTarget;
                  const file = input.files?.[0];
                  input.value = "";
                  if (!file) return;
                  if (file.size > 15 * 1024 * 1024) {
                    setLogoUploadError("Choose an image under 15 MB.");
                    return;
                  }
                  setLogoUploadError("");
                  setCropTarget({ variant: "launcher", file });
                }}
              />
            </label>
            {launcherIconPreview && (
              <div className="widget-logo-preview">
                <img
                  src={launcherIconPreview}
                  alt="Custom chat launcher icon preview"
                  style={{ borderRadius: "50%" }}
                />
                <button
                  type="button"
                  className="secondary"
                  disabled={logoUploading || busy}
                  onClick={() => void openExistingCrop("launcher", launcherIconPreview)}
                >
                  <Scissors size={13} /> Re-crop
                </button>
                <button
                  type="button"
                  className="danger"
                  disabled={logoUploading || busy}
                  onClick={() => {
                    setLauncherIconRef("");
                    setLauncherIconPreview("");
                    setWidgetPreview((current) => ({
                      ...current,
                      launcherIcon: current.launcherIcon === "custom" ? "sparkle" : current.launcherIcon,
                      launcherIconImage: "",
                    }));
                    setLogoUploadError("");
                  }}
                >
                  Remove icon
                </button>
              </div>
            )}
          </div>
          <small className="widget-logo-help">
            Upload any PNG, JPG, WEBP, or GIF to use as your floating circular chat button icon with zoom, rotation, and circular crop.
          </small>
        </div>
        <div className="widget-logo-field">
          <span className="widget-logo-label">Agent logo</span>
          <div className="widget-logo-upload">
            <label className="secondary logo-upload-button">
              <Upload size={14} />
              {logoUploading && cropTarget?.variant === "logo" ? "Saving logo…" : logoPreview ? "Change logo" : "Upload & crop logo"}
              <input
                type="file"
                accept=".png,.jpg,.jpeg,.webp,.gif,image/png,image/jpeg,image/webp,image/gif"
                disabled={logoUploading || busy}
                onChange={(event) => {
                  const input = event.currentTarget;
                  const file = input.files?.[0];
                  input.value = "";
                  if (!file) return;
                  if (file.size > 15 * 1024 * 1024) {
                    setLogoUploadError("Choose an image under 15 MB.");
                    return;
                  }
                  setLogoUploadError("");
                  setCropTarget({ variant: "logo", file });
                }}
              />
            </label>
            {logoPreview && (
              <div className="widget-logo-preview">
                <img src={logoPreview} alt="Agent chat logo preview" />
                <button
                  type="button"
                  className="secondary"
                  disabled={logoUploading || busy}
                  onClick={() => void openExistingCrop("logo", logoPreview)}
                >
                  <Scissors size={13} /> Re-crop
                </button>
                <button
                  type="button"
                  className="danger"
                  onClick={() => {
                    setLogoRef("");
                    setLogoPreview("");
                    setLogoUploadError("");
                  }}
                >
                  Remove logo
                </button>
              </div>
            )}
          </div>
          <small className="widget-logo-help">
            Upload a PNG, JPG, WEBP, or GIF image. Crop, rotate, and frame it as a crisp square PNG before saving.
          </small>
          {!logoRef && Boolean(bot.widget_config.logo) && (
            <small className="widget-logo-help">Logo removal will take effect when you save changes.</small>
          )}
          {logoUploadError && !cropTarget && (
            <div className="error" role="alert">
              {logoUploadError}
            </div>
          )}
        </div>
        <WidgetAppearancePreview settings={widgetPreview} logo={logoPreview} />
        <div className="widget-logo-field" style={{ padding: "14px 16px", border: "1px solid #e2e7da", borderRadius: 12, background: "#fbfcf9" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
            <div>
              <span className="widget-logo-label" style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                <Globe size={15} /> Multi-Language &amp; Romanized AI
              </span>
              <small className="widget-logo-help" style={{ display: "block", marginTop: 2 }}>
                Support Hindi, Bengali, Telugu, Tamil, Urdu, Malayalam, Kannada — in native script and English script (Hinglish, Manglish, Tanglish, Benglish, Tenglish, Roman Urdu, Kanglish).
              </small>
            </div>
            {multilingualAllowed ? (
              <label style={{ display: "inline-flex", alignItems: "center", gap: 8, margin: 0, cursor: "pointer", fontSize: 12, fontWeight: 600 }}>
                <input
                  type="checkbox"
                  checked={languageConfig.enabled}
                  onChange={(e) => setLanguageConfig((cur) => ({ ...cur, enabled: e.target.checked }))}
                  style={{ width: 16, height: 16, margin: 0 }}
                />
                Enable multi-language chat
              </label>
            ) : (
              <button type="button" className="secondary" onClick={onUpgrade}>
                Upgrade for multi-language
              </button>
            )}
          </div>
          {multilingualAllowed && languageConfig.enabled && (
            <div style={{ display: "grid", gap: 12, marginTop: 10 }}>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                {CHAT_LANGUAGE_OPTIONS.map((lang) => {
                  const active = languageConfig.languages.includes(lang.id);
                  const isEn = lang.id === "en";
                  return (
                    <label
                      key={lang.id}
                      style={{
                        display: "inline-flex",
                        alignItems: "center",
                        gap: 6,
                        padding: "6px 10px",
                        borderRadius: 999,
                        border: active ? "1px solid #7d9655" : "1px solid #dfe4d7",
                        background: active ? "#eef5e3" : "#ffffff",
                        fontSize: 12,
                        cursor: isEn ? "default" : "pointer",
                        margin: 0,
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={active}
                        disabled={isEn}
                        onChange={() => {
                          if (isEn) return;
                          setLanguageConfig((cur) => ({
                            ...cur,
                            languages: cur.languages.includes(lang.id)
                              ? cur.languages.filter((x) => x !== lang.id)
                              : [...cur.languages, lang.id],
                          }));
                        }}
                        style={{ width: "auto", margin: 0 }}
                      />
                      <span>
                        <strong>{lang.name}</strong>
                        {lang.id !== "en" ? ` · ${lang.nativeName} (${lang.romanizedName})` : ""}
                      </span>
                    </label>
                  );
                })}
              </div>
              <div className="form-grid" style={{ alignItems: "end" }}>
                <label style={{ display: "flex", alignItems: "center", gap: 8, margin: 0, fontSize: 12.5, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={languageConfig.allow_romanized}
                    onChange={(e) => setLanguageConfig((cur) => ({ ...cur, allow_romanized: e.target.checked }))}
                    style={{ width: 16, height: 16, margin: 0 }}
                  />
                  Understand English-script / Romanized queries (e.g. &ldquo;aaran Adarsh&rdquo;, &ldquo;Adarsh kaun hai&rdquo;)
                </label>
                <label>
                  Reply style for Romanized input
                  <select
                    value={languageConfig.romanized_reply_mode}
                    onChange={(e) =>
                      setLanguageConfig((cur) => ({
                        ...cur,
                        romanized_reply_mode: e.target.value as "match" | "native" | "english",
                      }))
                    }
                  >
                    <option value="match">Match visitor style (e.g. Manglish → Manglish, Hindi → Hindi)</option>
                    <option value="native">Reply in native script (e.g. Manglish → മലയാളം)</option>
                    <option value="english">Reply in English</option>
                  </select>
                </label>
              </div>
            </div>
          )}
        </div>
        <label>
          Abstention threshold
          <input
            name="threshold"
            type="number"
            min="0.05"
            max="0.95"
            step="0.01"
            defaultValue={bot.threshold}
          />
          <small>
            Raise the threshold to require stronger retrieval evidence before
            answering.
          </small>
        </label>
        <div className="settings-footer">
          <button className="primary" disabled={busy}>
            Save changes <Check size={15} />
          </button>
          <button
            type="button"
            className="danger"
            disabled={busy}
            onClick={async () => {
              if (await confirmDialog({ title: `Delete “${bot.name}”?`, description: "This permanently removes the agent, its knowledge sources, and conversation history.", confirmText: "Delete agent", tone: "danger" }))
                action(async () => {
                  await api(base, { method: "DELETE" });
                  await refresh();
                  router.replace("/agents");
                }, "Agent deleted.");
            }}
          >
            <Trash2 size={15} /> Delete agent
          </button>
        </div>
        </form>
        {cropTarget && (
          <LogoCropModal
            file={cropTarget.file}
            variant={cropTarget.variant}
            accentColor={widgetPreview.color}
            uploading={logoUploading}
            error={logoUploadError}
            onCancel={() => {
              setCropTarget(null);
              setLogoUploadError("");
            }}
            onConfirm={uploadCroppedAsset}
          />
        )}
      </>
    );
  return null;
}

function AgentLogs({ bot }: { bot: Bot }) {
  const [hours, setHours] = useState(24);
  const [status, setStatus] = useState("all");
  const [eventType, setEventType] = useState("all");
  const [offset, setOffset] = useState(0);
  const [items, setItems] = useState<any[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const limit = 50;
  async function load(showLoading = false) {
    if (showLoading) setLoading(true);
    try {
      const result = await api<any>(`/bots/${bot.id}/workflow/logs?hours=${hours}&status=${status}&event_type=${eventType}&limit=${limit}&offset=${offset}`);
      setItems(result.items || []);
      setTotal(result.total || 0);
      setError("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    void load(true);
    const timer = window.setInterval(() => void load(false), 30000);
    return () => window.clearInterval(timer);
  }, [bot.id, hours, status, eventType, offset]); // eslint-disable-line
  return <section className="agent-logs">
    <div className="agent-logs-heading">
      <div><span className="eyebrow">BOT ACTIVITY</span><h2>Agent logs</h2><p>Review conversations, retrievals, workflow steps, API calls, and errors. Logs are automatically removed after 24 hours.</p></div>
      <div className="agent-logs-controls">
        <label>Time range<select value={hours} onChange={e=>{setOffset(0);setHours(Number(e.target.value));}}><option value={1}>Last hour</option><option value={6}>Last 6 hours</option><option value={12}>Last 12 hours</option><option value={24}>Last 24 hours</option></select></label>
        <label>Event<select value={eventType} onChange={e=>{setOffset(0);setEventType(e.target.value);}}><option value="all">All events</option><option value="message_received">Visitor messages</option><option value="assistant_response">Agent responses</option><option value="knowledge_search">Knowledge searches</option><option value="knowledge_source">Knowledge sources</option><option value="workflow_step">Workflow steps</option><option value="api_call">API calls</option><option value="workflow_saved">Workflow saved</option><option value="workflow_published">Workflow published</option><option value="workflow_enabled">Workflow enabled/disabled</option><option value="agent_created">Agent created</option><option value="agent_settings">Agent settings updated</option><option value="error">Errors</option></select></label>
        <label>Result<select value={status} onChange={e=>{setOffset(0);setStatus(e.target.value);}}><option value="all">All results</option><option value="success">Successful</option><option value="error">Errors only</option></select></label>
        <button className="secondary agent-logs-refresh" onClick={()=>void load(true)}><RefreshCw size={14}/>Refresh</button>
      </div>
    </div>
    <div className="agent-logs-summary"><span><strong>{total}</strong> {status==='error'||eventType==='error'?'errors':'events'} in the selected range</span><span><Clock3 size={14}/>Refreshes every 30 seconds</span></div>
    {error&&<div className="error" role="alert">{error}</div>}
    {loading?<div className="agent-logs-empty">Loading agent logs…</div>:!items.length?<div className="agent-logs-empty"><Activity size={24}/><strong>No bot activity in this time range</strong><span>Visitor messages, agent responses, workflow steps, knowledge-source updates, API results, and errors appear here.</span></div>:
      <div className="agent-log-list">{items.map((item:any)=><article className={'agent-log '+(item.success?'success':'failed')} key={item.id}>
        <div className="agent-log-main"><span className={'agent-log-icon '+(item.success?'success':'failed')}>{item.success?<CheckCircle2 size={17}/>:<CircleAlert size={17}/>}</span><div className="agent-log-title"><strong>{item.title||item.node_name||item.event_type.replace(/_/g,' ')}</strong><div>{item.event_type==='api_call'?<><code>{item.method||'API'}</code><span className="agent-log-url">{item.url}</span></>:<><span className="agent-log-type">{item.event_type.replace(/_/g,' ')}</span>{item.details?.type&&<span className="agent-log-type">{item.details.type}</span>}</>}</div></div><span className={'agent-log-status '+(item.success?'success':'failed')}>{item.status_code||String(item.severity||'info').toUpperCase()}</span></div>
        <div className="agent-log-meta"><time>{new Date(item.created_at).toLocaleString()}</time>{(item.duration_ms||item.details?.latency_ms)&&<span>{item.duration_ms||item.details?.latency_ms} ms</span>}<span className="agent-log-source">{item.source==='playground'?'Playground test':item.source==='dashboard'?'Dashboard':item.source==='worker'?'Ingestion worker':'Visitor chat'}</span></div>
        {item.error&&<div className="agent-log-error">{item.error}</div>}
        <details className="agent-log-response"><summary>{item.event_type==='api_call'?(item.success?'View API response':'View error response'):'View event details'}</summary><pre>{item.event_type==='api_call'?(item.response_preview||item.error||'No response body was received.'):JSON.stringify(item.details||{},null,2)}</pre></details>
      </article>)}</div>}
    <div className="agent-logs-pagination"><button className="secondary" disabled={offset===0||loading} onClick={()=>setOffset(Math.max(0,offset-limit))}>Previous</button><span>{total?`${offset+1}–${Math.min(offset+items.length,total)} of ${total}`:'0 results'}</span><button className="secondary" disabled={offset+items.length>=total||loading} onClick={()=>setOffset(offset+limit)}>Next</button></div>
  </section>;
}

function EvalPanel({ base }: { base: string }) {
  const [runs, setRuns] = useState<any[]>([]);
  useEffect(() => {
    api<any[]>(base + "/evals")
      .then(setRuns)
      .catch(() => {});
  }, [base]);
  return (
    <div className="panel eval-panel">
      <h3>Retrieval checks</h3>
      <p>
        Local retrieval smoke tests run after ingestion. Optional LLM synthetic
        QA evaluations are labeled separately.
      </p>
      {runs.length ? (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Run</th>
                <th>Method</th>
                <th>Source grounding</th>
                <th>Retrieval hit rate</th>
                <th>Samples</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id}>
                  <td>{new Date(r.created_at).toLocaleString()}</td>
                  <td>{r.method}</td>
                  <td>{Math.round(r.score_faithfulness * 100)}%</td>
                  <td>{Math.round(r.score_relevancy * 100)}%</td>
                  <td>{r.sample_size}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="muted">Add knowledge to run the first check.</p>
      )}
    </div>
  );
}
function WidgetAppearancePreview({settings, logo}: {settings:{name:string;greeting:string;color:string;position:string;launcherIcon:string;launcherIconImage?:string};logo:string}) {
  return <section className="widget-appearance-preview" aria-label="Live chat widget preview">
    <div className="widget-preview-heading"><div><h3>Live widget preview</h3><p>Updates as you change the appearance settings. Save changes to apply them to the live agent.</p></div><span>PREVIEW</span></div>
    <div className="widget-preview-stage">
      <div className="preview-site-top"><span className="preview-site-mark"/><span/><span/><i/></div>
      <div className="preview-site-copy"><small>YOUR WEBSITE</small><b>Helpful answers,<br/>right when they’re needed.</b><span/><span/><span/></div>
      <div className={`preview-chat-window ${settings.position === "left" ? "left" : "right"}`}>
        <div className="preview-chat-top"><div className="preview-agent-avatar" style={{background:settings.color}}>{logo ? <img src={logo} alt=""/> : <Sparkles size={18}/>}</div><div className="preview-agent-name"><strong>{settings.name || "Your agent"}</strong><small><i/> Ready to help</small></div><span className="preview-chat-dots">•••</span></div>
        <div className="preview-chat-body"><div className="preview-chat-greeting"><div className="preview-greeting-orb"><Sparkles size={20}/></div><strong>Your answers start here.</strong><p>{settings.greeting || "Add a welcome message in the settings."}</p><span>What can you help me with? <ArrowRight size={12}/></span></div></div>
        <div className="preview-chat-input"><span>Ask a question…</span><i style={{background:settings.color}}><ArrowRight size={13}/></i></div>
        <div className="preview-chat-footer">Powered by AgentForge · Answers include source evidence</div>
      </div>
      <div className={`preview-launcher ${settings.position === "left" ? "left" : "right"}`} style={{background:settings.color}} aria-label={`${settings.launcherIcon} launcher icon`}>
        {settings.launcherIcon === "custom" && settings.launcherIconImage ? <img src={settings.launcherIconImage} alt="Custom launcher icon" /> : settings.launcherIcon === "message" ? <MessageCircle size={22}/> : settings.launcherIcon === "chat" ? <MessageSquare size={22}/> : settings.launcherIcon === "headset" ? <Headphones size={22}/> : <Sparkles size={22}/>}
      </div>
      <div className="preview-position-label">Launcher · bottom {settings.position === "left" ? "left" : "right"}</div>
    </div>
  </section>;
}

function Billing({
  usage,
  action,
  busy,
  refresh,
  notify,
}: {
  usage: any;
  action: (fn: () => Promise<any>, s?: string) => Promise<void>;
  busy: boolean;
  refresh: () => Promise<void>;
  notify: (message: string) => void;
}) {
  const [topupData, setTopupData] = useState<any>({packages:[],transactions:[],usage:[]});
  const [billingLoading, setBillingLoading] = useState(true);
  const loadBilling = async () => { try { setTopupData(await api('/billing/topups')); } catch {} finally { setBillingLoading(false); } };
  useEffect(() => { let mounted=true; setBillingLoading(true); api('/billing/topups').then(data=>{if(mounted)setTopupData(data);}).catch(()=>{}).finally(()=>{if(mounted)setBillingLoading(false);}); return ()=>{mounted=false;}; }, [usage?.plan, usage?.payment_provider]);
  const periodDate = (timestamp?: number | null) => timestamp ? new Date(timestamp * 1000).toLocaleDateString(undefined,{year:'numeric',month:'long',day:'numeric'}) : 'Not available';
  const startPlanCheckout = (planSlug: string, planLabel: string, forceRazorpay = false) =>
    action(async () => {
      const checkoutWindow = window.open("about:blank", "_blank");
      if (!checkoutWindow) throw new Error("Allow pop-ups for this site to open Razorpay checkout in a separate tab.");
      const d = await api("/billing/checkout", {
        method: "POST",
        body: JSON.stringify({ plan: planSlug }),
      });
      if (d.already_active) {
        checkoutWindow.close();
        await refresh();
        await loadBilling();
        notify(`Your ${planLabel} subscription is active.`);
        return;
      }
      if (!d.url) {
        checkoutWindow.close();
        throw new Error("Razorpay did not return a checkout link for this subscription update.");
      }
      checkoutWindow.location.assign(d.url);
      if (forceRazorpay || d.provider === "razorpay" || usage?.checkout_provider === "razorpay") {
        notify("Razorpay checkout opened in a new tab. Keep this page open while we check the subscription.");
        void (async () => {
          for (let attempt = 0; attempt < 36; attempt += 1) {
            await new Promise((resolve) => window.setTimeout(resolve, 5000));
            try {
              const status: any = await api("/billing/status", { method: "POST", body: JSON.stringify({}) });
              if (status.status === "active" || status.status === "authenticated") {
                await refresh();
                await loadBilling();
                notify(`Razorpay subscription confirmed. Your ${planLabel} plan is ready.`);
                return;
              }
              if (status.status === "failed" || status.status === "cancelled" || status.status === "halted") {
                await refresh();
                notify("Razorpay payment failed or expired. Select the plan to start another checkout.");
                return;
              }
              if (checkoutWindow.closed && status.status === "created") {
                await api("/billing/status", { method: "POST", body: JSON.stringify({ abandoned: true }) });
                notify("Checkout closed before payment confirmation. Select the plan again to reopen the same Razorpay checkout.");
                return;
              }
            } catch {
              /* Keep checking while Razorpay finishes authorization. */
            }
          }
          notify("Still waiting for Razorpay to activate the subscription. Use Check subscription status to retry.");
        })();
      }
    });
  async function checkSubscriptionStatus() {
    try {
      const status: any = await api("/billing/status", { method: "POST", body: JSON.stringify({}) });
      if (status.status === "active" || status.status === "authenticated") {
        await refresh();
        await loadBilling();
        notify(`Razorpay subscription confirmed. Your ${status.plan} plan is ready.`);
      } else if(status.payment_status==='failed'||status.status==='failed'||status.status==='cancelled'||status.status==='halted') {
        await refresh();
        await loadBilling();
        notify('Razorpay did not complete this payment. You can retry the checkout.');
      } else if(status.payment_status==='abandoned') {
        notify('Checkout was closed before confirmation. Choose the plan again to reopen the same Razorpay checkout.');
      } else {
        notify("Razorpay is still waiting for payment authorization. Check again in a few seconds.");
      }
    } catch {
      notify("Could not check Razorpay right now. Please try again.");
    }
  }
  return (
    <>
      <div className="page-heading billing-heading">
        <div>
          <div className="eyebrow">ACCOUNT FINANCES</div>
          <h1>Room to grow.</h1>
          <p>
            Review your plan, remaining credits, billing dates, and payment history.
          </p>
        </div>
        <button className="secondary" disabled={billingLoading} onClick={() => void loadBilling()}><RefreshCw size={14}/> Refresh billing</button>
        {usage?.payment_provider === 'stripe' && <button className="secondary" disabled={!usage?.has_subscription || busy} onClick={() => action(async () => { const d=await api('/billing/portal',{method:'POST'}); if(d.url)window.location.assign(d.url); },'Opening Stripe billing settings…')}>Payment settings <ExternalLink size={14}/></button>}
        {usage?.has_subscription && <button className="secondary" disabled={busy || (usage?.payment_provider==='razorpay' && topupData.subscription?.cancel_at_period_end)} title={usage?.payment_provider==='razorpay' && topupData.subscription?.cancel_at_period_end ? 'Razorpay does not support reversing a scheduled cancellation.' : undefined} onClick={() => action(async () => { const cancelAtPeriodEnd=!topupData.subscription?.cancel_at_period_end; await api('/billing/subscription/cancellation',{method:'POST',body:JSON.stringify({cancel_at_period_end:cancelAtPeriodEnd})}); await refresh(); await loadBilling(); }, topupData.subscription?.cancel_at_period_end ? 'Subscription renewal restored.' : 'Subscription will remain active through the paid period and then end.')}>{topupData.subscription?.cancel_at_period_end ? (usage?.payment_provider==='stripe'?'Keep subscription':'Cancellation scheduled') : 'Cancel at period end'} {topupData.subscription?.cancel_at_period_end ? <Check size={14}/> : <X size={14}/>}</button>}
        {usage?.payment_provider === "razorpay" && usage?.has_pending_subscription && (
          <button className="secondary" disabled={busy} onClick={() => void checkSubscriptionStatus()}>
            Check subscription status <RefreshCw size={14} />
          </button>
        )}
      </div>
      <section className="billing-overview">
        <article className="billing-summary-card current-plan-card"><span className="billing-card-label">CURRENT PLAN</span><strong>{usage?.display_plan==='none'&&Number(usage?.topup_tokens||0)>0?'TOP-UP ONLY':usage?.plan==='custom'?(usage?.custom_plan?.name||'CUSTOM').toUpperCase():String(usage?.display_plan ?? usage?.plan ?? 'free').toUpperCase()}</strong><span className={`billing-status-pill ${topupData.subscription?.status === 'active' || topupData.subscription?.status === 'authenticated' || (usage?.display_plan==='none'&&Number(usage?.topup_tokens||0)>0) ? 'is-active' : ''}`}>{usage?.display_plan==='none'&&Number(usage?.topup_tokens||0)>0?'Top-up credits active (1 agent)':(topupData.subscription?.status || (usage?.display_plan==='none'?'No plan assigned':usage?.plan === 'free' ? 'Free plan' : 'Checking status'))}</span></article>
        <article className="billing-summary-card"><span className="billing-card-label">SUBSCRIPTION CREDITS</span><strong>{Number(usage?.subscription_tokens ?? 0).toLocaleString()}</strong><small>remaining · {Number(usage?.limits?.tokens ?? 0).toLocaleString()} per period</small></article>
        <article className="billing-summary-card"><span className="billing-card-label">TOP-UP CREDITS</span><strong>{Number(usage?.topup_tokens ?? 0).toLocaleString()}</strong><small>available after subscription credits</small></article>
        <article className="billing-summary-card"><span className="billing-card-label">NEXT BILLING</span><strong className="billing-date-value">{topupData.subscription?.next_billing_at ? periodDate(topupData.subscription.next_billing_at) : '—'}</strong><small>{topupData.subscription?.renews ? `Renews with ${topupData.subscription?.provider || usage?.payment_provider}` : 'No renewal scheduled'}</small></article>
        <article className="billing-summary-card"><span className="billing-card-label">CURRENT PERIOD ENDS</span><strong className="billing-date-value">{topupData.subscription?.current_period_end ? periodDate(topupData.subscription.current_period_end) : '—'}</strong><small>{topupData.subscription?.cancel_at_period_end ? 'Cancellation scheduled' : topupData.subscription?.details_available ? 'Provider confirmed' : 'Provider date unavailable'}</small></article>
      </section>
      <p className="billing-status-note">{topupData.subscription?.details_available ? `Billing status confirmed by ${topupData.subscription.provider}.` : 'Billing dates appear when the payment provider returns them. Your balances and usage remain available in the meantime.'}</p>
      <div className="billing-detail-line"><span>Provider <strong>{topupData.subscription?.provider || usage?.payment_provider || '—'}</strong></span><span>Period started <strong>{topupData.subscription?.current_period_start ? periodDate(topupData.subscription.current_period_start) : '—'}</strong></span><span>Renewal <strong>{topupData.subscription?.renews ? 'Automatic' : 'Not scheduled'}</strong></span><span>Cancellation <strong>{topupData.subscription?.cancel_at ? `Scheduled · ${periodDate(topupData.subscription.cancel_at)}` : topupData.subscription?.cancel_at_period_end ? 'At period end' : 'Not scheduled'}</strong></span></div>
      <div className="billing-page-section"><h2>Plans</h2><p>Compare workspace limits and choose the plan that fits your usage.</p></div>
      <div className="plan-grid">
        {(usage?.plans?.length ? usage.plans : [
          { name: "Free", price: "$0", bots: 1, docs: 10, messages: "100" },
          {
            name: "Pro",
            price: "Monthly plan",
            bots: 10,
            docs: 100,
            messages: "5,000",
          },
          {
            name: "Team",
            price: "Monthly plan",
            bots: 50,
            docs: 500,
            messages: "25,000",
          },
        ]).map((p:any, i:number) => (
          <div
            className={"panel pricing " + (i === 1 ? "featured" : "")}
            key={p.slug || p.name}
          >
            {i === 1 && <span className="badge">FOR GROWING TEAMS</span>}
            <h2>{p.name}</h2>
            <strong>{p.slug === 'free' || p.name === 'Free' ? 'Free' : (p[usage?.checkout_provider === 'razorpay' ? 'razorpay_amount' : 'stripe_amount'] != null ? `${p[usage?.checkout_provider === 'razorpay' ? 'razorpay_currency' : 'stripe_currency'] || ''} ${p[usage?.checkout_provider === 'razorpay' ? 'razorpay_amount' : 'stripe_amount']}` : 'Monthly plan')}</strong>
            <p>
              {i === 0
                ? "Start building for free."
                : "Subscription pricing is shown at checkout."}
            </p>
            <ul>
              <li>
                <Check size={15} />
                {p.bots} agents
              </li>
              <li>
                <Check size={15} />
                {p.documents ?? p.docs} knowledge sources
              </li>
              <li>
                <Check size={15} />
                Up to {Number(p.crawl_pages ?? (p.slug === "free" ? 5 : 50)).toLocaleString()} crawled pages/site · {Number(p.catalog_products ?? (p.slug === "free" ? 10 : 250)).toLocaleString()} products
              </li>
              <li>
                <Check size={15} />
                {Number(p.tokens||0).toLocaleString()} tokens per billing period
              </li>
              {Array.isArray(p.features) && p.features.includes("multilingual") && (
                <li>
                  <Check size={15} />
                  Multi-language AI (7 Indian languages + Hinglish/Manglish/etc.)
                </li>
              )}
              <li>
                <Check size={15} />
                Citations, analytics & embed widget
              </li>
              <li>
                <Check size={15} />
                {Array.isArray(p.integrations) && p.integrations.length ? (
                  <div className="plan-integrations-preview">
                    {p.integrations.map((appId: string) => (
                      <span className="plan-app-pill" key={appId}>
                        <IntegrationLogo id={appId} size={14} />
                        {INTEGRATION_META[appId as keyof typeof INTEGRATION_META]?.name || appId}
                      </span>
                    ))}
                  </div>
                ) : (
                  "Web widget & shareable link (no app channels)"
                )}
              </li>
            </ul>
            <button
              className={i === 1 ? "primary full" : "secondary full"}
              disabled={
                busy ||
                usage?.plan === (p.slug || p.name.toLowerCase()) ||
                (p.slug || p.name.toLowerCase()) === 'free' ||
                p.checkout_available === false ||
                !usage?.billing_configured
              }
              onClick={() => startPlanCheckout(p.slug || p.name.toLowerCase(), p.name)}
            >
              {usage?.plan === (p.slug || p.name.toLowerCase())
                ? "Current plan"
                : (p.slug || p.name.toLowerCase()) === 'free'
                  ? "Included"
                  : "Subscribe to " + p.name}
            </button>
          </div>
        ))}
      </div>
      {usage?.custom_plan && usage.custom_plan.status !== "disabled" ? (
        <section className={`panel custom-plan-offer-card${usage?.plan === "custom" ? " is-active" : ""}`}>
          <div className="custom-plan-offer-head">
            <div>
              <span className="badge">
                {usage?.plan === "custom" && usage.custom_plan.status === "active" ? "ACTIVE CUSTOM SUBSCRIPTION" : "CUSTOMIZED PLAN OFFER · RAZORPAY"}
              </span>
              <h2>{usage.custom_plan.name}</h2>
              <p>
                {usage.custom_plan.notes || "Personalized monthly Razorpay subscription configured by the platform administrator."}
              </p>
            </div>
            <div className="custom-plan-offer-price">
              <strong>
                {usage.custom_plan.currency} {Number(usage.custom_plan.amount).toLocaleString()}
              </strong>
              <span>
                per {usage.custom_plan.interval_count > 1 ? `${usage.custom_plan.interval_count} ` : ""}
                {usage.custom_plan.interval}
              </span>
            </div>
          </div>
          <div className="custom-plan-offer-grid">
            <div>
              <small>INCLUDED LIMITS</small>
              <ul>
                <li><Check size={14} /> {Number(usage.custom_plan.bots).toLocaleString()} AI agents</li>
                <li><Check size={14} /> {Number(usage.custom_plan.documents).toLocaleString()} knowledge sources</li>
                <li><Check size={14} /> Up to {Number(usage.custom_plan.crawl_pages ?? 100).toLocaleString()} pages/site · {Number(usage.custom_plan.catalog_products ?? 500).toLocaleString()} products</li>
                <li><Check size={14} /> {Number(usage.custom_plan.tokens).toLocaleString()} tokens per billing period</li>
              </ul>
            </div>
            <div>
              <small>ALLOWED CHANNELS</small>
              {Array.isArray(usage.custom_plan.integrations) && usage.custom_plan.integrations.length ? (
                <div className="plan-integrations-preview">
                  {usage.custom_plan.integrations.map((appId: string) => (
                    <span className="plan-app-pill" key={appId}>
                      <IntegrationLogo id={appId} size={14} />
                      {INTEGRATION_META[appId as keyof typeof INTEGRATION_META]?.name || appId}
                    </span>
                  ))}
                </div>
              ) : (
                <p className="muted">Web widget &amp; shareable link only</p>
              )}
            </div>
            <div>
              <small>CUSTOM PLATFORM ACCESS</small>
              <div className="custom-plan-feature-pills">
                {(usage?.feature_catalog || []).map((feat: any) => {
                  const enabled = Array.isArray(usage.custom_plan.features) && usage.custom_plan.features.includes(feat.id);
                  return (
                    <span key={feat.id} className={`custom-feature-pill${enabled ? " is-enabled" : " is-disabled"}`}>
                      {enabled ? <Check size={12} /> : <X size={12} />}
                      {feat.name}
                    </span>
                  );
                })}
              </div>
            </div>
          </div>
          <div className="custom-plan-offer-actions">
            {usage?.plan === "custom" && usage.custom_plan.status === "active" ? (
              <button type="button" className="secondary" disabled>
                Current custom plan
              </button>
            ) : (
              <button
                type="button"
                className="primary"
                disabled={busy || !usage?.razorpay_configured || !usage.custom_plan.checkout_available}
                onClick={() => startPlanCheckout("custom", usage.custom_plan.name, true)}
              >
                {usage?.plan === "free" ? `Subscribe to ${usage.custom_plan.name}` : `Upgrade to ${usage.custom_plan.name}`}
                <ArrowRight size={14} />
              </button>
            )}
            <a className="secondary" href={`/contact-admin?source=${usage?.plan === "custom" ? "manage" : "upgrade"}`}>
              {usage?.plan === "custom" ? "Request changes to custom plan" : "Ask admin to adjust offer"}
            </a>
          </div>
        </section>
      ) : (
        <section className="panel custom-plan-offer-card is-request">
          <div className="custom-plan-offer-head">
            <div>
              <span className="badge">CUSTOMIZE SUBSCRIPTION</span>
              <h2>Need custom limits, pricing, or access?</h2>
              <p>
                Request a tailored monthly Razorpay subscription with custom agents, knowledge sources, tokens, channels, and feature permissions.
              </p>
              {usage?.custom_request && (
                <p className="custom-request-inline-status">
                  Latest request #{String(usage.custom_request.id).slice(0, 8).toUpperCase()} ·{" "}
                  <strong>{usage.custom_request.status}</strong> ({usage.custom_request.phone} · {usage.custom_request.email})
                </p>
              )}
            </div>
            <a className="primary" href={`/contact-admin?source=${usage?.plan === "free" ? "plans" : "upgrade"}`}>
              {usage?.plan === "free" ? "Contact admin to customize" : "Upgrade to customize"}
              <ArrowRight size={14} />
            </a>
          </div>
        </section>
      )}
      <p className="muted">Free includes {Number(usage?.limits?.tokens||100000).toLocaleString()} tokens for 30 days, once per account. Subscription token allowances renew with subscription payments.</p>
      <section className="panel usage-panel billing-page-section">
        <h3>Token credits</h3>
        <p>Subscription credits are used first, followed by your top-up balance.</p>
        <div className="token-balances"><strong>Subscription: {Number(topupData.subscription_tokens ?? usage?.subscription_tokens ?? 0).toLocaleString()}</strong><strong>Top-up: {Number(topupData.topup_tokens ?? usage?.topup_tokens ?? 0).toLocaleString()}</strong></div>
        <h3>Buy top-up credits</h3><p>One-time token packs added to your balance after payment confirmation.</p>
        <div className="topup-packages">{topupData.packages.map((pkg:any)=><article className="panel" key={pkg.id}><strong>{pkg.name}</strong><p>{Number(pkg.tokens).toLocaleString()} tokens · ₹{pkg.amount}</p><button className="primary" disabled={busy||!usage?.billing_configured} onClick={()=>void action(async()=>{const checkoutWindow=usage?.checkout_provider==='razorpay'?window.open('about:blank','_blank'):null;if(usage?.checkout_provider==='razorpay'&&!checkoutWindow)throw new Error('Allow pop-ups for this site to open Razorpay checkout.');try{const checkout=await api('/billing/topups/checkout',{method:'POST',body:JSON.stringify({package_id:pkg.id})});if(!checkout.url){checkoutWindow?.close();throw new Error('The payment provider did not return a checkout link.');}if(checkout.provider==='razorpay'&&checkout.payment_link_id&&checkoutWindow){checkoutWindow.location.assign(checkout.url);notify('Razorpay top-up opened. Credits will be added after payment is confirmed.');void (async()=>{for(let attempt=0;attempt<36;attempt++){await new Promise(resolve=>window.setTimeout(resolve,5000));try{const status:any=await api('/billing/topups/status',{method:'POST',body:JSON.stringify({payment_link_id:checkout.payment_link_id})});if(status.status==='paid'){await refresh();await loadBilling();notify('Top-up payment confirmed. Token credits added.');return;}if(status.status==='failed'||status.status==='cancelled'){await loadBilling();notify('Top-up payment did not complete. No tokens were added.');return;}if(checkoutWindow.closed){notify('Checkout closed before confirmation. Check the payment status in your top-up history shortly.');return;}}catch{/* Retry provider verification while checkout is open. */}}notify('Payment is still processing. Refresh billing to check the latest status.');})();}else window.location.assign(checkout.url);}catch(error){checkoutWindow?.close();throw error;}},'Opening secure checkout…')}>Top up</button></article>)}</div>
        <h3>Top-up payments</h3><div className="table-scroll"><table><thead><tr><th>DATE</th><th>TOKENS</th><th>AMOUNT</th><th>PROVIDER</th><th>STATUS</th><th></th></tr></thead><tbody>{topupData.transactions.map((p:any)=><tr key={p.id}><td>{new Date(p.created_at).toLocaleString()}</td><td>{Number(p.tokens||0).toLocaleString()}</td><td>{p.amount==null?'—':`${(p.amount/100).toFixed(2)} ${(p.currency||'').toUpperCase()}`}</td><td>{p.provider}</td><td>{p.status}</td><td>{p.provider==='razorpay'&&p.payment_link_id&&p.status==='pending'&&<button className="secondary" onClick={()=>void (async()=>{try{const status:any=await api('/billing/topups/status',{method:'POST',body:JSON.stringify({payment_link_id:p.payment_link_id})});await refresh();await loadBilling();notify(status.status==='paid'?'Top-up confirmed. Token credits added.':status.status==='pending'?'Razorpay has not confirmed this payment yet.':'Top-up payment did not complete.');}catch{notify('Could not check this payment. Try again shortly.');}})()}>Check status</button>}</td></tr>)}</tbody></table>{!topupData.transactions.length&&<p>No top-up payments yet.</p>}</div>
        <h3>Token usage</h3><div className="table-scroll"><table><thead><tr><th>DATE</th><th>USED</th><th>SUBSCRIPTION</th><th>TOP-UP</th></tr></thead><tbody>{topupData.usage.map((u:any,i:number)=><tr key={`${u.created_at}-${i}`}><td>{new Date(u.created_at).toLocaleString()}</td><td>{Number(u.tokens).toLocaleString()}</td><td>{Number(u.subscription_tokens||0).toLocaleString()}</td><td>{Number(u.topup_tokens||0).toLocaleString()}</td></tr>)}</tbody></table>{!topupData.usage.length&&<p>No token usage yet.</p>}</div>
      </section>
      {!usage?.billing_configured && (
        <p className="muted">
          Plan upgrades need{" "}
          <a href="/setup" target="_blank" rel="noreferrer">
            one-time billing setup
          </a>
          . Your free plan is ready to use.
        </p>
      )}
      <div className="panel usage-panel">
        <h3>Workspace limits</h3>
        {["bots", "documents"].map((k) => (
          <div key={k}>
            <span>{k[0].toUpperCase() + k.slice(1)}</span>
            <strong>
              {usage?.[k] || 0} / {usage?.limits[k] || 0}
            </strong>
            <div className="meter">
              <i
                style={{
                  width:
                    Math.min(
                      100,
                      ((usage?.[k] || 0) / (usage?.limits[k] || 1)) * 100,
                    ) + "%",
                }}
              />
            </div>
          </div>
        ))}
        <div className="workspace-token-limit">
          <div><span>Subscription tokens</span><strong>{Number(usage?.subscription_tokens ?? 0).toLocaleString()} available <small>of {Number(usage?.limits?.tokens ?? 0).toLocaleString()}</small></strong></div>
          <div className="meter"><i style={{width: `${Math.min(100, Number(usage?.limits?.tokens) ? Number(usage?.subscription_tokens ?? 0) / Number(usage?.limits?.tokens) * 100 : 0)}%`}} /></div>
          <p>Used first for requests. Top-up balance is used after these credits run out.</p>
        </div>
        <div className="workspace-token-limit">
          <div>
            <span>Website crawl &amp; product catalog limits</span>
            <strong>{Number(usage?.limits?.crawl_pages ?? 5).toLocaleString()} pages/site · {Number(usage?.limits?.catalog_products ?? 10).toLocaleString()} mapped products</strong>
          </div>
        </div>
        <div className="workspace-token-limit"><div><span>Top-up tokens</span><strong>{Number(usage?.topup_tokens ?? 0).toLocaleString()} available</strong></div></div>
      </div>
    </>
  );
}
function Keys({
  action,
  notify,
}: {
  action: (fn: () => Promise<any>, s?: string) => Promise<void>;
  notify: (s: string) => void;
}) {
  const { confirm: confirmDialog } = useDialogs();
  const [keys, setKeys] = useState<any[]>([]),
    [newKey, setNewKey] = useState("");
  const load = () => api<any[]>("/account/keys").then(setKeys);
  useEffect(() => {
    load();
  }, []);
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Build beyond the dashboard.</h1>
          <p>
            Access your agents with owner-scoped API keys. Treat them like
            passwords.
          </p>
        </div>
        <a className="secondary" href="/api-docs">API documentation <ExternalLink size={14}/></a>
      </div>
      <form
        className="panel key-form"
        onSubmit={(e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          action(async () => {
            const d = await api("/account/keys", {
              method: "POST",
              body: JSON.stringify({ name: form.get("name") }),
            });
            setNewKey(d.key);
            await load();
          }, "API key created. Copy it now.");
        }}
      >
        <label>
          Key name
          <input
            name="name"
            required
            maxLength={80}
            placeholder="e.g. Website integration"
          />
        </label>
        <button className="primary" data-tour="create-api-key-btn">
          Create key <Plus size={16} />
        </button>
      </form>
      {newKey && (
        <div className="panel new-key">
          <strong>Copy this key now. It is shown only once.</strong>
          <code>{newKey}</code>
          <button
            className="secondary"
            onClick={() =>
              navigator.clipboard
                .writeText(newKey)
                .then(() => notify("API key copied."))
            }
          >
            Copy key
          </button>
        </div>
      )}
      <div className="panel">
        {keys.length ? (
          keys.map((k) => (
            <div className="source-row" key={k.id}>
              <KeyRound size={19} />
              <div>
                <strong>{k.name}</strong>
                <p>{k.prefix}••••••••</p>
              </div>
              <button
                className="danger"
                onClick={async () => {
                  if (await confirmDialog({ title: "Revoke this API key?", description: "Applications using this key will lose access immediately.", confirmText: "Revoke key", tone: "danger" }))
                    action(async () => {
                      await api("/account/keys/" + k.id, { method: "DELETE" });
                      await load();
                    }, "Key revoked.");
                }}
              >
                Revoke
              </button>
            </div>
          ))
        ) : (
          <Empty
            title="Your integrations start here"
            text="Create a key to call the AgentForge API from your own tools."
          />
        )}
      </div>
      <pre className="embed-code">{`curl ${API}/api/v1/bots \\\n  -H "Authorization: Bearer YOUR_API_KEY"`}</pre>
    </>
  );
}
