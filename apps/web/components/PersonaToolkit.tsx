"use client";

import { useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  Code2,
  Copy,
  Download,
  MessageCircle,
  Phone,
  Plus,
  Printer,
  QrCode,
  ShoppingBag,
  Sparkles,
  Trash2,
  TrendingUp,
  UserCheck,
  Users,
} from "lucide-react";
import { api, API, Bot } from "@/lib/api";
import { qrSvgMarkup } from "@/lib/qrcode";
import "@/components/persona-features.css";

export function AgentLaunchChecklist({
  bot,
  onNavigateTab,
}: {
  bot: Bot;
  onNavigateTab: (tab: string) => void;
}) {
  const step1Done = bot.documents > 0;
  const step2Done = bot.messages > 0;
  const step3Done = Boolean(bot.published);
  if (step1Done && step2Done && step3Done) return null;

  const completedCount = Number(step1Done) + Number(step2Done) + Number(step3Done);
  const progressPct = Math.round((completedCount / 3) * 100);

  return (
    <div className="persona-checklist" aria-label="Go live checklist">
      <div className="persona-checklist-head">
        <div>
          <span className="persona-checklist-kicker">GO LIVE CHECKLIST · {completedCount}/3 COMPLETE</span>
          <div className="persona-progress-track" role="progressbar" aria-valuenow={completedCount} aria-valuemin={0} aria-valuemax={3}>
            <div className="persona-progress-fill" style={{ width: `${Math.max(progressPct, 8)}%` }} />
          </div>
        </div>
        <div className="persona-checklist-actions">
          <button type="button" className="secondary" onClick={() => onNavigateTab("Deploy")}>
            <QrCode size={14} /> QR &amp; Share Link
          </button>
          <button
            type="button"
            className="primary"
            onClick={() => onNavigateTab(!step1Done ? "Knowledge" : !step2Done ? "Playground" : "Deploy")}
          >
            {!step1Done ? "1. Teach your agent" : !step2Done ? "2. Test 1 question" : "3. Go live now"}
          </button>
        </div>
      </div>
      <div className="persona-checklist-steps">
        <button type="button" className={`persona-step-pill${step1Done ? " done" : ""}`} onClick={() => onNavigateTab("Knowledge")}>
          <CheckCircle2 size={13} /> 1. Teach your agent ({bot.documents} source{bot.documents === 1 ? "" : "s"})
        </button>
        <button type="button" className={`persona-step-pill${step2Done ? " done" : ""}`} onClick={() => onNavigateTab("Playground")}>
          <CheckCircle2 size={13} /> 2. Test 1 question ({bot.messages} msg{bot.messages === 1 ? "" : "s"})
        </button>
        <button type="button" className={`persona-step-pill${step3Done ? " done" : ""}`} onClick={() => onNavigateTab("Deploy")}>
          <CheckCircle2 size={13} /> 3. Go live · Share link, embed, or QR
        </button>
      </div>
    </div>
  );
}

export function QrPosterPanel({
  bot,
  chatLink,
  notify,
}: {
  bot: Bot;
  chatLink: string;
  notify: (msg: string) => void;
}) {
  const persona = (bot.widget_config?.persona || {}) as Record<string, any>;
  const [headline, setHeadline] = useState(
    String(persona.poster_headline || "Scan to check prices, timings & ask anything"),
  );
  const [qrTargetUrl, setQrTargetUrl] = useState(chatLink);
  useEffect(() => {
    setQrTargetUrl(chatLink);
  }, [chatLink]);

  const effectiveUrl = (qrTargetUrl || chatLink).trim();
  const isLocalhost = /^https?:\/\/(localhost|127\.0\.0\.1)(:|\/|$)/i.test(effectiveUrl);

  const svgMarkup = useMemo(() => {
    if (!effectiveUrl) return "";
    try {
      return qrSvgMarkup(effectiveUrl, "#1f2b1e");
    } catch {
      return "";
    }
  }, [effectiveUrl]);

  function downloadSvg() {
    if (!svgMarkup) return;
    const blob = new Blob([svgMarkup], { type: "image/svg+xml" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${bot.slug}-qr.svg`;
    a.click();
    URL.revokeObjectURL(url);
    notify("QR code SVG downloaded.");
  }

  function printPoster() {
    if (!svgMarkup) return;
    const win = window.open("", "_blank", "width=720,height=920");
    if (!win) {
      notify("Allow pop-ups to print your QR poster.");
      return;
    }
    const safeName = bot.name.replace(/[<>&"]/g, "");
    const safeHeadline = headline.replace(/[<>&"]/g, "");
    const safeLink = effectiveUrl.replace(/[<>&"]/g, "");
    win.document.write(
      `<!doctype html><html><head><title>${safeName} QR Poster</title><style>body{font-family:Arial,sans-serif;display:grid;place-items:center;min-height:100vh;margin:0;background:#f7f8f4;color:#20251f}.poster{width:460px;padding:44px 36px;border-radius:24px;background:#fff;border:2px solid #273b2c;text-align:center}.tag{display:inline-block;padding:6px 12px;border-radius:999px;background:#d6ff63;font-size:12px;font-weight:700;margin-bottom:14px}h1{margin:0 0 10px;font-size:28px}p{margin:0 0 24px;color:#5d6658;font-size:15px;line-height:1.5}.qr{width:260px;height:260px;margin:0 auto 22px;padding:14px;border:1px solid #dfe4d7;border-radius:16px}.qr svg{width:100%;height:100%}.url{font-size:12px;color:#6c7467;word-break:break-all}@media print{body{background:#fff}}</style></head><body><div class="poster"><span class="tag">24/7 AI ASSISTANT</span><h1>${safeName}</h1><p>${safeHeadline}</p><div class="qr">${svgMarkup}</div><div class="url">${safeLink}</div></div><script>setTimeout(()=>window.print(),250);</script></body></html>`,
    );
    win.document.close();
  }

  return (
    <div className="qr-poster-card">
      <div className="qr-box">
        {svgMarkup ? (
          <img
            src={`data:image/svg+xml;utf8,${encodeURIComponent(svgMarkup)}`}
            alt={`QR code for ${bot.name}`}
            style={{ width: "100%", height: "100%", display: "block" }}
          />
        ) : (
          <QrCode size={42} color="#8a9483" />
        )}
      </div>
      <div style={{ display: "grid", gap: 10 }}>
        <div>
          <strong style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 14 }}>
            <QrCode size={16} /> Printable Counter &amp; Bio QR Poster
          </strong>
          <p className="muted" style={{ fontSize: 12, marginTop: 4 }}>
            Put this QR code on shop counters, bills, flyers, or slides so anyone can chat with {bot.name} instantly.
          </p>
        </div>
        {!bot.published && (
          <small style={{ color: "#9c5f14", fontWeight: 600 }}>
            Draft mode: click &ldquo;Publish agent&rdquo; above before customers scan this QR code.
          </small>
        )}
        <label style={{ fontSize: 11 }}>
          Poster headline
          <input value={headline} maxLength={120} onChange={(e) => setHeadline(e.target.value)} />
        </label>
        <label style={{ fontSize: 11 }}>
          QR target URL
          <input
            type="url"
            value={qrTargetUrl}
            maxLength={220}
            onChange={(e) => setQrTargetUrl(e.target.value)}
            placeholder={chatLink}
          />
          {isLocalhost && (
            <small style={{ color: "#6b7365" }}>
              Phones cannot open <code>localhost</code> — use your LAN IP or live HTTPS domain when testing from a phone.
            </small>
          )}
        </label>
        <div className="button-row">
          <button type="button" className="secondary" onClick={printPoster} disabled={!svgMarkup}>
            <Printer size={14} /> Print QR poster
          </button>
          <button type="button" className="secondary" onClick={downloadSvg} disabled={!svgMarkup}>
            <Download size={14} /> Download SVG
          </button>
        </div>
      </div>
    </div>
  );
}

export function PersonaFeaturesPanel({
  bot,
  busy,
  onSavePersona,
  notify,
}: {
  bot: Bot;
  busy: boolean;
  onSavePersona: (persona: Record<string, any>) => Promise<void>;
  notify: (msg: string) => void;
}) {
  const existing = (bot.widget_config?.persona || {}) as Record<string, any>;
  const [whatsapp, setWhatsapp] = useState(String(existing.whatsapp_number || ""));
  const [callPhone, setCallPhone] = useState(String(existing.call_phone || ""));
  const [proactiveNudge, setProactiveNudge] = useState(Boolean(existing.proactive_nudge));
  const [proactiveMessage, setProactiveMessage] = useState(
    String(existing.proactive_message || "Need help choosing a product or checking an order?"),
  );
  const [cards, setCards] = useState<any[]>(Array.isArray(existing.showcase_cards) ? existing.showcase_cards : []);
  const [portfolioEnabled, setPortfolioEnabled] = useState(Boolean(existing.portfolio_card?.enabled));
  const [portfolioHeadline, setPortfolioHeadline] = useState(
    String(existing.portfolio_card?.headline || "Ask my interactive resume & project portfolio"),
  );
  const [portfolioSkills, setPortfolioSkills] = useState(
    Array.isArray(existing.portfolio_card?.skills) ? existing.portfolio_card.skills.join(", ") : "",
  );
  const [portfolioAvailability, setPortfolioAvailability] = useState(
    String(existing.portfolio_card?.availability || "Open to opportunities"),
  );
  const [portfolioCtaLabel, setPortfolioCtaLabel] = useState(String(existing.portfolio_card?.cta_label || "View profile"));
  const [portfolioCtaUrl, setPortfolioCtaUrl] = useState(String(existing.portfolio_card?.cta_url || ""));
  const [promptsText, setPromptsText] = useState(
    Array.isArray(existing.starter_prompts) ? existing.starter_prompts.join("\n") : "",
  );

  useEffect(() => {
    const p = (bot.widget_config?.persona || {}) as Record<string, any>;
    setWhatsapp(String(p.whatsapp_number || ""));
    setCallPhone(String(p.call_phone || ""));
    setProactiveNudge(Boolean(p.proactive_nudge));
    setProactiveMessage(String(p.proactive_message || "Need help choosing a product or checking an order?"));
    setCards(Array.isArray(p.showcase_cards) ? p.showcase_cards : []);
    setPortfolioEnabled(Boolean(p.portfolio_card?.enabled));
    setPortfolioHeadline(String(p.portfolio_card?.headline || "Ask my interactive resume & project portfolio"));
    setPortfolioSkills(Array.isArray(p.portfolio_card?.skills) ? p.portfolio_card.skills.join(", ") : "");
    setPortfolioAvailability(String(p.portfolio_card?.availability || "Open to opportunities"));
    setPortfolioCtaLabel(String(p.portfolio_card?.cta_label || "View profile"));
    setPortfolioCtaUrl(String(p.portfolio_card?.cta_url || ""));
    setPromptsText(Array.isArray(p.starter_prompts) ? p.starter_prompts.join("\n") : "");
  }, [bot.id, bot.widget_config?.persona]);

  const contextSnippet = `<script src="${API}/widget.js"\n  data-agent-key="${bot.public_key}"\n  data-page="/pricing"\n  data-plan="pro"\n  data-context="Comparing plans" async></script>`;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    await onSavePersona({
      ...existing,
      whatsapp_number: whatsapp,
      call_phone: callPhone,
      proactive_nudge: proactiveNudge,
      proactive_message: proactiveMessage,
      showcase_cards: cards.filter((c) => String(c.title || "").trim()).slice(0, 4),
      starter_prompts: promptsText
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean)
        .slice(0, 3),
      portfolio_card: {
        enabled: portfolioEnabled,
        headline: portfolioHeadline,
        skills: portfolioSkills
          .split(",")
          .map((s: string) => s.trim())
          .filter(Boolean)
          .slice(0, 6),
        availability: portfolioAvailability,
        cta_label: portfolioCtaLabel,
        cta_url: portfolioCtaUrl,
      },
    });
  }

  return (
    <form className="panel persona-toolkit-card" onSubmit={save}>
      <div className="section-heading" style={{ marginBottom: 0 }}>
        <div>
          <span className="eyebrow">PERSONA POWER-UPS</span>
          <h2>Customize conversion, handoff &amp; interactive cards</h2>
          <p>Enable any capability below for your shop, store, product, company, or personal bio link.</p>
        </div>
        <button type="submit" className="primary" disabled={busy}>
          <Sparkles size={14} /> {busy ? "Saving…" : "Save power-ups"}
        </button>
      </div>

      <div className="persona-toolkit-grid">
        <div className="persona-subcard">
          <h3>
            <MessageCircle size={15} /> Shop &amp; Direct Handoff
          </h3>
          <label>
            WhatsApp number (with country code)
            <input placeholder="e.g. +919876543210" value={whatsapp} onChange={(e) => setWhatsapp(e.target.value)} />
          </label>
          <label>
            <Phone size={12} /> Call phone number
            <input placeholder="e.g. +15550148" value={callPhone} onChange={(e) => setCallPhone(e.target.value)} />
          </label>
          <label>
            Starter question chips (up to 3, one per line)
            <textarea rows={3} value={promptsText} onChange={(e) => setPromptsText(e.target.value)} placeholder="What services do you offer?" />
          </label>
        </div>

        <div className="persona-subcard">
          <h3>
            <ShoppingBag size={15} /> E-commerce Proactive Bubble &amp; Cards
          </h3>
          <label style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <input
              type="checkbox"
              style={{ width: "auto", margin: 0 }}
              checked={proactiveNudge}
              onChange={(e) => setProactiveNudge(e.target.checked)}
            />
            Show proactive welcome bubble after 3.5s on website
          </label>
          {proactiveNudge && (
            <label>
              Proactive welcome message
              <input value={proactiveMessage} maxLength={160} onChange={(e) => setProactiveMessage(e.target.value)} />
            </label>
          )}
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong style={{ fontSize: 12 }}>Featured Product / Offer Cards ({cards.length}/4)</strong>
            {cards.length < 4 && (
              <button
                type="button"
                className="secondary"
                onClick={() =>
                  setCards((old) => [...old, { title: "", price: "", badge: "", description: "", image_url: "", url: "" }])
                }
              >
                <Plus size={13} /> Add card
              </button>
            )}
          </div>
          {cards.map((card, idx) => (
            <div key={idx} style={{ display: "grid", gap: 6, padding: 8, background: "#fff", borderRadius: 8, border: "1px solid #e3e7dc" }}>
              <div className="persona-card-editor-row" style={{ padding: 0, border: 0 }}>
                <input
                  placeholder="Product or offer title"
                  value={card.title || ""}
                  onChange={(e) => setCards((old) => old.map((c, i) => (i === idx ? { ...c, title: e.target.value } : c)))}
                />
                <input
                  placeholder="$49"
                  value={card.price || ""}
                  onChange={(e) => setCards((old) => old.map((c, i) => (i === idx ? { ...c, price: e.target.value } : c)))}
                />
                <input
                  placeholder="Best Seller"
                  value={card.badge || ""}
                  onChange={(e) => setCards((old) => old.map((c, i) => (i === idx ? { ...c, badge: e.target.value } : c)))}
                />
              </div>
              <input
                placeholder="Product image URL (https://... optional)"
                value={card.image_url || ""}
                onChange={(e) => setCards((old) => old.map((c, i) => (i === idx ? { ...c, image_url: e.target.value } : c)))}
              />
              <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                {card.image_url && (
                  <img
                    src={card.image_url}
                    alt={card.title || "Product preview"}
                    style={{ width: 32, height: 32, objectFit: "cover", borderRadius: 6, border: "1px solid #e3e7dc", flexShrink: 0 }}
                    onError={(e) => {
                      e.currentTarget.style.display = "none";
                    }}
                  />
                )}
                <input
                  placeholder="https://yourstore.com/product (optional)"
                  value={card.url || ""}
                  onChange={(e) => setCards((old) => old.map((c, i) => (i === idx ? { ...c, url: e.target.value } : c)))}
                />
                <button type="button" className="icon-button" aria-label="Remove card" onClick={() => setCards((old) => old.filter((_, i) => i !== idx))}>
                  <Trash2 size={14} />
                </button>
              </div>
            </div>
          ))}
        </div>

        <div className="persona-subcard">
          <h3>
            <UserCheck size={15} /> &ldquo;Ask My Resume / Portfolio&rdquo; Bio Card
          </h3>
          <label style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <input
              type="checkbox"
              style={{ width: "auto", margin: 0 }}
              checked={portfolioEnabled}
              onChange={(e) => setPortfolioEnabled(e.target.checked)}
            />
            Show portfolio header card on hosted chat link
          </label>
          {portfolioEnabled && (
            <>
              <label>
                Headline
                <input value={portfolioHeadline} maxLength={100} onChange={(e) => setPortfolioHeadline(e.target.value)} />
              </label>
              <label>
                Skills (comma separated)
                <input value={portfolioSkills} placeholder="Python, FastAPI, React" onChange={(e) => setPortfolioSkills(e.target.value)} />
              </label>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                <label>
                  Availability badge
                  <input value={portfolioAvailability} maxLength={60} onChange={(e) => setPortfolioAvailability(e.target.value)} />
                </label>
                <label>
                  CTA label
                  <input value={portfolioCtaLabel} maxLength={36} onChange={(e) => setPortfolioCtaLabel(e.target.value)} />
                </label>
              </div>
              <label>
                CTA URL (LinkedIn / Portfolio / Calendar)
                <input type="url" value={portfolioCtaUrl} placeholder="https://linkedin.com/in/your-name" onChange={(e) => setPortfolioCtaUrl(e.target.value)} />
              </label>
            </>
          )}
        </div>

        <div className="persona-subcard">
          <h3>
            <Code2 size={15} /> Product / SaaS Page-Aware Context
          </h3>
          <p className="muted" style={{ fontSize: 12 }}>
            Pass live page path, user plan, or screen context from your web app into the widget so answers adapt automatically.
          </p>
          <pre className="embed-code" style={{ margin: 0 }}>{contextSnippet}</pre>
          <button
            type="button"
            className="secondary"
            onClick={() =>
              navigator.clipboard
                .writeText(contextSnippet)
                .then(() => notify("Page-aware snippet copied."))
                .catch(() => notify("Select and copy the snippet manually."))
            }
          >
            <Copy size={13} /> Copy page-aware snippet
          </button>
        </div>
      </div>
    </form>
  );
}

export function RoiDigestPanel({ botId, notify }: { botId: string; notify: (msg: string) => void }) {
  const [roi, setRoi] = useState<any>(null);
  useEffect(() => {
    api(`/bots/${botId}/roi-summary`).then(setRoi).catch(() => setRoi(null));
  }, [botId]);

  if (!roi) return null;
  return (
    <section className="roi-digest-banner" aria-label="Business productivity and ROI summary">
      <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
        <div>
          <span style={{ fontSize: 10, letterSpacing: 1.2, fontWeight: 700, color: "#d6ff63" }}>
            <TrendingUp size={13} style={{ verticalAlign: "middle", marginRight: 5 }} />
            BUSINESS IMPACT &amp; WEEKLY ROI DIGEST
          </span>
          <p style={{ fontSize: 13, marginTop: 4, color: "#eef3ea" }}>{roi.digest_headline}</p>
        </div>
        <button
          type="button"
          className="secondary"
          onClick={() =>
            navigator.clipboard
              .writeText(roi.digest_headline)
              .then(() => notify("ROI summary copied."))
              .catch(() => notify("Could not copy summary."))
          }
        >
          <Copy size={13} /> Copy digest
        </button>
      </div>
      <div className="roi-digest-grid">
        <div className="roi-digest-stat">
          <small>Resolution rate</small>
          <strong>{Math.round((roi.resolution_rate || 0) * 100)}%</strong>
        </div>
        <div className="roi-digest-stat">
          <small>Est. staff hours saved</small>
          <strong>{roi.estimated_hours_saved} hrs</strong>
        </div>
        <div className="roi-digest-stat">
          <small>Leads captured</small>
          <strong>{roi.leads_captured}</strong>
        </div>
        <div className="roi-digest-stat">
          <small>Knowledge gaps to fix</small>
          <strong>{roi.open_gaps_count}</strong>
        </div>
      </div>
    </section>
  );
}

export function LeadInboxPanel({ botId, notify }: { botId: string; notify: (msg: string) => void }) {
  const [leads, setLeads] = useState<any[]>([]);
  useEffect(() => {
    api<{ items: any[] }>(`/bots/${botId}/leads`)
      .then((res) => setLeads(res.items || []))
      .catch(() => setLeads([]));
  }, [botId]);

  function downloadCsv() {
    const header = ["Name", "Email", "Phone", "Inquiry", "Captured At"];
    const rows = leads.map((l) => [l.name, l.email, l.phone, l.need, l.created_at]);
    const csv = [header, ...rows]
      .map((cols) => cols.map((v) => `"${String(v || "").replace(/"/g, '""')}"`).join(","))
      .join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `leads-${botId.slice(0, 8)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
    notify("Leads CSV exported.");
  }

  return (
    <section className="panel lead-inbox-panel" aria-label="Captured leads and inquiries">
      <div className="section-heading" style={{ marginBottom: 0 }}>
        <div>
          <h3 style={{ display: "flex", alignItems: "center", gap: 7 }}>
            <Users size={16} /> Captured Leads &amp; Inquiries ({leads.length})
          </h3>
          <p className="muted" style={{ fontSize: 12 }}>
            Visitor names, emails, phone numbers, and order/project details captured automatically by your workflow.
          </p>
        </div>
        {leads.length > 0 && (
          <button type="button" className="secondary" onClick={downloadCsv}>
            <Download size={14} /> Export CSV
          </button>
        )}
      </div>
      {leads.length ? (
        leads.map((lead) => (
          <div className="lead-row" key={lead.conversation_id}>
            <div>
              <strong>{lead.name}</strong>
              <small className="muted" style={{ display: "block", fontSize: 11 }}>
                {new Date(lead.created_at).toLocaleString()}
              </small>
            </div>
            <div>
              <div>{lead.email || "—"}</div>
              <small className="muted">{lead.phone || ""}</small>
            </div>
            <div style={{ color: "#444d3e" }}>{lead.need || "General inquiry"}</div>
            <span className="status live">Captured</span>
          </div>
        ))
      ) : (
        <p className="muted" style={{ fontSize: 12 }}>
          No leads captured yet. Use a Lead Qualifier or Booking workflow to collect visitor names, emails, or phone numbers.
        </p>
      )}
    </section>
  );
}
