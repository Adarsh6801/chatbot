"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Building2,
  CheckCircle2,
  FileText,
  Globe,
  GraduationCap,
  Layers,
  Loader2,
  RotateCcw,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Store,
  Upload,
  UserRound,
} from "lucide-react";
import Chat from "@/components/Chat";
import {
  API,
  type SandboxRole,
  type SandboxSession,
  api,
  clearPendingSandbox,
  savePendingSandbox,
  streamSandboxChat,
} from "@/lib/api";
import "@/components/instant-sandbox.css";

type SourceMode = "url" | "file" | "text";

type RoleMeta = {
  id: SandboxRole;
  label: string;
  hint: string;
  icon: React.ReactNode;
  urlPlaceholder: string;
  namePlaceholder: string;
  sampleName: string;
  sampleText: string;
  previewTheme: Record<string, any>;
  previewGreeting: string;
  previewPrompts: string[];
};

const ROLES: RoleMeta[] = [
  {
    id: "shop",
    label: "Shop / Local",
    hint: "For salons, clinics, cafes, gyms, and local service businesses.",
    icon: <Store size={15} />,
    urlPlaceholder: "https://your-local-business.com",
    namePlaceholder: "e.g. Glow Studio Salon",
    sampleName: "Glow Studio & Wellness",
    sampleText: `Glow Studio & Wellness — Services, Timings & Booking

Opening Hours:
Tuesday to Sunday, 10:00 AM to 8:00 PM. Closed on Mondays.
Location: 42 Parkview Lane, Indiranagar. Free two-wheeler and car parking available behind the building.

Popular Services & Pricing:
- Signature Facial (60 min): $55
- Haircut & Styling: $35
- Deep Tissue Massage (60 min): $70
- Bridal & Event Package: Starts at $220 (includes trial session)

Booking & Cancellation Policy:
Appointments can be booked online or via WhatsApp at +1-555-0148. Walk-ins are welcome based on availability. Cancellations or reschedules made at least 6 hours before your slot are completely free.`,
    previewTheme: {
      layout: "studio",
      accent_color: "#b17b45",
      surface_color: "#fffaf3",
      text_color: "#3c3026",
      muted_color: "#8b7967",
      header_subtitle: "Booking concierge · Ready to help",
      welcome_title: "How can we help today?",
      footer_text: "Grounded in your shop info",
      corner_radius: 18,
    },
    previewGreeting: "Hi! Ask me about our services, pricing, timings, or how to book.",
    previewPrompts: [
      "What services and pricing do you offer?",
      "What are your opening hours?",
    ],
  },
  {
    id: "ecommerce",
    label: "E-commerce",
    hint: "For online stores, D2C brands, product catalogs, and shipping FAQs.",
    icon: <ShoppingBag size={15} />,
    urlPlaceholder: "https://yourstore.com/pages/faq",
    namePlaceholder: "e.g. Aura Organics Store",
    sampleName: "Aura Botanicals Store",
    sampleText: `Aura Botanicals — Product Guide, Shipping & Returns

Bestselling Products:
1. Daily Vitamin C Glow Serum ($34): Best for dullness and uneven tone. Apply 3 drops every morning before sunscreen. Suitable for all skin types.
2. Barrier Repair Ceramide Cream ($28): Fragrance-free moisturizer ideal for dry or sensitive skin.
3. Complete Morning Routine Bundle ($54): Includes both Vitamin C Serum and Ceramide Cream (saves $8).

Shipping & Delivery:
- Standard shipping (3-5 business days): Free on orders over $45, otherwise $5.
- Express shipping (1-2 business days): $12 flat rate.
- Tracking links are sent via email and SMS within 24 hours of dispatch.

Returns & Exchanges:
We offer a 30-day money-back guarantee on unopened or gently tried items. Contact support with your order number to start a free exchange.`,
    previewTheme: {
      layout: "boutique",
      accent_color: "#bf6572",
      surface_color: "#fff8f7",
      text_color: "#432d34",
      muted_color: "#98757d",
      header_subtitle: "Your shopping assistant",
      welcome_title: "Looking for something special?",
      footer_text: "Thoughtful answers from your catalog",
      corner_radius: 18,
    },
    previewGreeting: "Welcome! Ask me about products, delivery timelines, or returns.",
    previewPrompts: [
      "Which product fits dry or sensitive skin?",
      "What is your shipping and return policy?",
    ],
  },
  {
    id: "product",
    label: "Product / SaaS",
    hint: "For software products, apps, developer docs, and customer onboarding.",
    icon: <Layers size={15} />,
    urlPlaceholder: "https://docs.yourproduct.com",
    namePlaceholder: "e.g. FlowMetrics Docs",
    sampleName: "FlowMetrics Help Assistant",
    sampleText: `FlowMetrics SaaS — Quickstart, Plans & Troubleshooting

Getting Started:
1. Create a workspace and copy your project tracking key from Settings -> API Keys.
2. Paste the 1-line JavaScript snippet inside your app <head> tag. Events appear in your live dashboard within 10 seconds.

Plans & Limits:
- Starter Plan (Free): Up to 10,000 monthly events, 2 team seats, and 30-day retention.
- Growth Plan ($49/month): Up to 250,000 monthly events, unlimited seats, Slack alerts, and 1-year retention.

Troubleshooting:
If events do not appear after installing the snippet, verify that ad-blockers are disabled during testing and that your domain is listed under Allowed Origins in Project Settings.`,
    previewTheme: {
      layout: "helpdesk",
      accent_color: "#2875d8",
      surface_color: "#f5f9ff",
      text_color: "#1e2c42",
      muted_color: "#6f7f96",
      header_subtitle: "Product support · Online",
      welcome_title: "How can we help with your product?",
      footer_text: "Answers backed by product docs",
      corner_radius: 14,
    },
    previewGreeting: "Hi! Ask me how features work, setup steps, or plan limits.",
    previewPrompts: [
      "How do I install the tracking snippet?",
      "What does the Growth plan include?",
    ],
  },
  {
    id: "company",
    label: "Company / Agency",
    hint: "For B2B agencies, consulting firms, real estate, and service teams.",
    icon: <Building2 size={15} />,
    urlPlaceholder: "https://yourcompany.com/services",
    namePlaceholder: "e.g. Northstar Digital",
    sampleName: "Northstar Consulting Assistant",
    sampleText: `Northstar Digital — Services, Process & Engagement

What We Do:
We help B2B SaaS and mid-market companies design high-converting websites, build custom AI automation workflows, and run performance marketing campaigns.

Engagement Models:
- 4-Week Growth Sprint ($4,500 fixed): Full website audit, conversion redesign, and CRM automation setup.
- Monthly Retainer (from $3,000/month): Ongoing product design, SEO content, and paid acquisition management.

How We Work:
Every project starts with a 30-minute discovery call to review goals and timeline. Within 48 hours of kickoff, clients receive a shared Slack channel and weekly milestone tracker. Contact hello@northstardigital.example to schedule a call.`,
    previewTheme: {
      layout: "concierge",
      accent_color: "#07877d",
      surface_color: "#f2fbf9",
      text_color: "#173d3a",
      muted_color: "#658783",
      header_subtitle: "Let’s find the right fit",
      welcome_title: "What are you looking to achieve?",
      footer_text: "Powered by company materials",
      corner_radius: 18,
    },
    previewGreeting: "Hello! Ask me about our services, pricing models, or how we work.",
    previewPrompts: [
      "What engagement models do you offer?",
      "How does your kickoff process work?",
    ],
  },
  {
    id: "individual",
    label: "Individual",
    hint: "For resumes, personal portfolios, course notes, and study guides.",
    icon: <UserRound size={15} />,
    urlPlaceholder: "https://your-portfolio.dev",
    namePlaceholder: "e.g. Aarav's Portfolio Bot",
    sampleName: "Aarav Mehta — Portfolio Assistant",
    sampleText: `Aarav Mehta — Full-Stack Engineer & AI Builder

Experience:
- Senior Software Engineer at CloudScale (2023–Present): Led backend API architecture in Python/FastAPI and TypeScript/Next.js, cutting dashboard p95 latency by 42%.
- Software Engineer at FinPulse (2021–2023): Built automated payment reconciliation pipelines processing 80,000+ daily transactions.

Key Projects:
- DocPilot: Open-source hybrid search toolkit combining BM25 and vector cosine similarity.
- StudyFlow: Interactive study planner with spaced-repetition quizzes.

Availability & Contact:
Open to senior full-stack or AI product engineering roles (remote or Bengaluru). Reach out via email at aarav.mehta@example.com.`,
    previewTheme: {
      layout: "minimal",
      accent_color: "#7967d8",
      surface_color: "#f8f7ff",
      text_color: "#29263d",
      muted_color: "#827e99",
      header_subtitle: "Your personal assistant",
      welcome_title: "What would you like to know?",
      footer_text: "Answers grounded in your uploaded notes",
      corner_radius: 18,
    },
    previewGreeting: "Hi! Ask me anything about my experience, projects, or notes.",
    previewPrompts: [
      "What experience and key projects are highlighted?",
      "How can I get in touch?",
    ],
  },
  {
    id: "educator",
    label: "Educators & Coaches",
    hint: "For teachers, coaching centers, bootcamps, and course creators.",
    icon: <GraduationCap size={15} />,
    urlPlaceholder: "https://yourcourse.com/syllabus",
    namePlaceholder: "e.g. Python Bootcamp Tutor",
    sampleName: "Web & AI Bootcamp Tutor",
    sampleText: `Web & AI Bootcamp — Syllabus, Practice & Office Hours

Module 1: Foundations of APIs & Databases
Learn REST endpoints, HTTP status codes, JSON validation, and relational database schemas.

Module 2: Retrieval-Augmented Generation (RAG)
Understand document chunking, hybrid BM25 + vector search, citations, and safe abstention when evidence is missing.

Office Hours & Practice:
Live doubt-clearing sessions run every Wednesday and Saturday at 6:00 PM IST. Complete all 3 module quizzes before submitting your capstone project.`,
    previewTheme: {
      layout: "editorial",
      accent_color: "#c26c3c",
      surface_color: "#fffaf5",
      text_color: "#392f29",
      muted_color: "#88796d",
      header_subtitle: "Your learning companion",
      welcome_title: "What would you like to learn?",
      footer_text: "Answers grounded in course notes",
      corner_radius: 12,
    },
    previewGreeting: "Welcome! Ask me to explain a topic, build a study roadmap, or quiz you.",
    previewPrompts: [
      "Explain Module 2 concepts step by step",
      "Quiz me with 3 practice questions",
    ],
  },
];

export default function InstantSandboxBuilder() {
  const router = useRouter();
  const [role, setRole] = useState<SandboxRole>("shop");
  const [sourceMode, setSourceMode] = useState<SourceMode>("url");
  const [url, setUrl] = useState("");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [agentName, setAgentName] = useState("");
  const [busy, setBusy] = useState(false);
  const [claiming, setClaiming] = useState(false);
  const [statusStep, setStatusStep] = useState("");
  const [error, setError] = useState("");
  const [sandbox, setSandbox] = useState<SandboxSession | null>(null);

  const selectedRole = ROLES.find((r) => r.id === role) || ROLES[0];

  useEffect(() => {
    let active = true;
    fetch(`${API}/api/v1/sandbox/current`, { credentials: "include" })
      .then((res) => (res.ok ? res.json() : { sandbox: null }))
      .then((data) => {
        if (active && data?.sandbox) {
          setSandbox(data.sandbox);
          setRole(data.sandbox.role as SandboxRole);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  function loadRoleSample() {
    setError("");
    setSourceMode("text");
    setText(selectedRole.sampleText);
    if (!agentName.trim()) {
      setAgentName(selectedRole.sampleName);
    }
  }

  async function buildSandbox(e: React.FormEvent) {
    e.preventDefault();
    setError("");

    if (sourceMode === "url" && !url.trim()) {
      setError("Paste a public website URL (or switch to Paste Text and click Load sample).");
      return;
    }
    if (sourceMode === "file" && !file) {
      setError("Choose a readable PDF, DOCX, TXT, or Markdown file under 2 MB.");
      return;
    }
    if (sourceMode === "text" && text.trim().length < 40) {
      setError("Paste at least a few sentences (40+ characters), or click Load sample.");
      return;
    }

    setBusy(true);
    setStatusStep(sourceMode === "url" ? "Reading website & indexing knowledge…" : "Parsing & indexing knowledge…");

    try {
      let response: Response;
      if (sourceMode === "file" && file) {
        const form = new FormData();
        form.append("role", role);
        if (agentName.trim()) form.append("name", agentName.trim());
        form.append("file", file);
        response = await fetch(`${API}/api/v1/sandbox/upload`, {
          method: "POST",
          credentials: "include",
          headers: { "X-AgentForge-Client": "dashboard" },
          body: form,
        });
      } else {
        response = await fetch(`${API}/api/v1/sandbox`, {
          method: "POST",
          credentials: "include",
          headers: {
            "Content-Type": "application/json",
            "X-AgentForge-Client": "dashboard",
          },
          body: JSON.stringify({
            role,
            name: agentName.trim() || undefined,
            url: sourceMode === "url" ? url.trim() : undefined,
            text: sourceMode === "text" ? text.trim() : undefined,
          }),
        });
      }

      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(typeof data.detail === "string" ? data.detail : "Could not build the sandbox preview.");
      }
      setSandbox(data);
      savePendingSandbox(data.sandbox_id, data.sandbox_token);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
      setStatusStep("");
    }
  }

  async function saveAndClaim() {
    if (!sandbox) return;
    setError("");
    setClaiming(true);
    savePendingSandbox(sandbox.sandbox_id, sandbox.sandbox_token);

    try {
      await api("/auth/me");
      const claimedBot = await api<{ id: string }>("/sandbox/claim", {
        method: "POST",
        body: JSON.stringify({
          sandbox_id: sandbox.sandbox_id,
          sandbox_token: sandbox.sandbox_token || undefined,
        }),
      });
      clearPendingSandbox();
      router.push(`/agents/${claimedBot.id}/deploy`);
    } catch (err) {
      const message = (err as Error).message;
      if (message.toLowerCase().includes("sign in")) {
        router.push("/agents?claim_sandbox=1");
        return;
      }
      setError(message);
    } finally {
      setClaiming(false);
    }
  }

  function resetSandbox() {
    setSandbox(null);
    setError("");
    clearPendingSandbox();
  }

  return (
    <section className="sandbox-section" id="try-instant-builder" aria-label="15-second AI agent builder">
      <div className="sandbox-inner">
        <div className="sandbox-header">
          <span className="marketing-kicker">TRY IT LIVE · NO SIGNUP REQUIRED</span>
          <h2>Test an AI agent on your own business in 15 seconds</h2>
          <p>
            Pick who you are, drop a link, PDF, or business notes, and ask real questions right here.
            Sign up only when you are ready to save, share, or embed it.
          </p>
        </div>

        <div className="sandbox-workspace">
          <form className="sandbox-builder-card" onSubmit={buildSandbox}>
            <div className="sandbox-step-block">
              <div className="sandbox-step-label">
                <span>1 · Who is this agent for?</span>
                <span>{selectedRole.label}</span>
              </div>
              <div className="sandbox-role-grid" role="radiogroup" aria-label="Choose your use case">
                {ROLES.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    role="radio"
                    aria-checked={role === item.id}
                    className={`sandbox-role-btn${role === item.id ? " active" : ""}`}
                    onClick={() => {
                      setRole(item.id);
                      setError("");
                    }}
                  >
                    {item.icon}
                    <span>{item.label}</span>
                  </button>
                ))}
              </div>
              <p className="sandbox-role-hint">{selectedRole.hint}</p>
            </div>

            <div className="sandbox-step-block">
              <div className="sandbox-step-label">
                <span>2 · Add your knowledge source</span>
              </div>
              <div className="sandbox-source-tabs" role="tablist" aria-label="Knowledge source type">
                <button
                  type="button"
                  role="tab"
                  aria-selected={sourceMode === "url"}
                  className={sourceMode === "url" ? "active" : ""}
                  onClick={() => {
                    setSourceMode("url");
                    setError("");
                  }}
                >
                  <Globe size={14} /> Website URL
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={sourceMode === "file"}
                  className={sourceMode === "file" ? "active" : ""}
                  onClick={() => {
                    setSourceMode("file");
                    setError("");
                  }}
                >
                  <Upload size={14} /> Upload File
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={sourceMode === "text"}
                  className={sourceMode === "text" ? "active" : ""}
                  onClick={() => {
                    setSourceMode("text");
                    setError("");
                  }}
                >
                  <FileText size={14} /> Paste Text
                </button>
              </div>

              {sourceMode === "url" && (
                <div className="sandbox-field">
                  <div className="sandbox-field-head">
                    <label htmlFor="sandbox-url-input">Public webpage URL</label>
                    <button type="button" className="sandbox-sample-link" onClick={loadRoleSample}>
                      Or try a sample {selectedRole.label.toLowerCase()}
                    </button>
                  </div>
                  <input
                    id="sandbox-url-input"
                    type="url"
                    placeholder={selectedRole.urlPlaceholder}
                    value={url}
                    onChange={(e) => setUrl(e.target.value)}
                  />
                </div>
              )}

              {sourceMode === "file" && (
                <div className="sandbox-field">
                  <div className="sandbox-field-head">
                    <span>Menu, brochure, policy, or resume</span>
                    <button type="button" className="sandbox-sample-link" onClick={loadRoleSample}>
                      Use sample text instead
                    </button>
                  </div>
                  <label className="sandbox-dropzone">
                    <input
                      type="file"
                      accept=".pdf,.docx,.txt,.md"
                      onChange={(e) => {
                        setFile(e.target.files?.[0] || null);
                        setError("");
                      }}
                    />
                    <Upload size={20} color="#5e7c33" />
                    <strong>{file ? file.name : "Click to choose a PDF, DOCX, TXT, or Markdown file"}</strong>
                    <span>{file ? `${Math.max(1, Math.round(file.size / 1024))} KB selected` : "Max 2 MB for instant preview"}</span>
                  </label>
                </div>
              )}

              {sourceMode === "text" && (
                <div className="sandbox-field">
                  <div className="sandbox-field-head">
                    <label htmlFor="sandbox-text-input">Business info, FAQs, services, or notes</label>
                    <button type="button" className="sandbox-sample-link" onClick={loadRoleSample}>
                      Load sample {selectedRole.label.toLowerCase()}
                    </button>
                  </div>
                  <textarea
                    id="sandbox-text-input"
                    rows={5}
                    placeholder="Paste your timings, prices, FAQs, product details, or portfolio notes..."
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                  />
                </div>
              )}
            </div>

            <div className="sandbox-field">
              <div className="sandbox-field-head">
                <label htmlFor="sandbox-name-input">Agent name (optional)</label>
              </div>
              <input
                id="sandbox-name-input"
                type="text"
                maxLength={80}
                placeholder={selectedRole.namePlaceholder}
                value={agentName}
                onChange={(e) => setAgentName(e.target.value)}
              />
            </div>

            {error && (
              <div className="sandbox-error" role="alert">
                {error}
              </div>
            )}

            <button type="submit" className="sandbox-submit-btn" disabled={busy}>
              {busy ? (
                <>
                  <Loader2 size={16} className="sandbox-spin" /> {statusStep || "Building your agent…"}
                </>
              ) : (
                <>
                  <Sparkles size={16} /> {sandbox ? "Rebuild agent with this source" : "Launch 15-second live agent"}
                </>
              )}
            </button>

            <div className="sandbox-trust-row">
              <span>
                <CheckCircle2 size={13} /> Cited answers only
              </span>
              <span>
                <ShieldCheck size={13} /> Safe abstention when missing
              </span>
              <span>
                <Sparkles size={13} /> Claim &amp; embed in 1 click
              </span>
            </div>
          </form>

          <div className="sandbox-preview-card">
            <div className="sandbox-preview-top">
              <span className={`sandbox-status-pill${sandbox ? "" : " draft"}`}>
                <Sparkles size={13} />
                {sandbox ? `Live Sandbox · ${sandbox.role_label}` : `Theme Preview · ${selectedRole.label}`}
              </span>

              {sandbox ? (
                <div className="sandbox-meta-strip">
                  <span>{sandbox.source_label}</span>
                  <span>{sandbox.chunk_count} chunks</span>
                  <span>{sandbox.messages_remaining} chats left</span>
                </div>
              ) : (
                <div className="sandbox-meta-strip">
                  <span>Add a source on the left to chat live</span>
                </div>
              )}
            </div>

            <div className="sandbox-chat-frame">
              {sandbox ? (
                <Chat
                  key={sandbox.sandbox_id}
                  publicKey={sandbox.sandbox_id}
                  name={sandbox.bot_name}
                  greeting={sandbox.widget_config?.greeting || selectedRole.previewGreeting}
                  color={sandbox.widget_config?.color || selectedRole.previewTheme.accent_color}
                  theme={sandbox.chat_theme}
                  starterPrompts={sandbox.starter_questions}
                  customSend={(msg, visitor, convId, onEvent) =>
                    streamSandboxChat(sandbox.sandbox_id, sandbox.sandbox_token, msg, visitor, convId, onEvent)
                  }
                  onDone={(meta) => {
                    if (typeof meta?.messages_remaining === "number") {
                      setSandbox((old) => (old ? { ...old, messages_remaining: meta.messages_remaining } : old));
                    }
                  }}
                />
              ) : (
                <Chat
                  key={`preview-${selectedRole.id}`}
                  publicKey={`preview-${selectedRole.id}`}
                  name={agentName.trim() || selectedRole.sampleName}
                  greeting={selectedRole.previewGreeting}
                  color={selectedRole.previewTheme.accent_color}
                  theme={selectedRole.previewTheme}
                  starterPrompts={selectedRole.previewPrompts}
                  preview
                />
              )}
            </div>

            {sandbox && (
              <div className="sandbox-preview-footer">
                <button type="button" className="sandbox-reset-btn" onClick={resetSandbox} disabled={claiming}>
                  <RotateCcw size={14} /> Reset
                </button>
                <button type="button" className="sandbox-claim-btn" onClick={saveAndClaim} disabled={claiming}>
                  {claiming ? (
                    <>
                      <Loader2 size={15} className="sandbox-spin" /> Saving to workspace…
                    </>
                  ) : (
                    <>
                      Save, customize &amp; get share link <ArrowRight size={15} />
                    </>
                  )}
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
