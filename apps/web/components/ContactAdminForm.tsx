"use client";

import { FormEvent, Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, ArrowRight, CheckCircle2, CreditCard, Mail, Phone, Send, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { IntegrationLogo, INTEGRATION_META } from "@/components/IntegrationLogos";

const FEATURE_OPTIONS = [
  { id: "workflows", name: "Visual Workflow Studio" },
  { id: "api_keys", name: "Developer API Keys" },
  { id: "version_history", name: "Agent Version History" },
  { id: "analytics", name: "Analytics & Evals" },
  { id: "lead_inbox", name: "Lead Inbox & QR Toolkit" },
  { id: "custom_branding", name: "Custom Widget & Templates" },
];

const CHANNEL_OPTIONS = ["telegram", "slack", "whatsapp"] as const;

function ContactAdminFormInner() {
  const searchParams = useSearchParams();
  const sourceParam = searchParams.get("source") || "plans_page";

  const [signedInUser, setSignedInUser] = useState<{ id: string; name: string; email: string; plan: string; company?: string } | null>(null);
  const [existingCustomPlan, setExistingCustomPlan] = useState<any>(null);
  const [recentRequests, setRecentRequests] = useState<any[]>([]);

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [company, setCompany] = useState("");
  const [desiredBots, setDesiredBots] = useState<string>("10");
  const [desiredDocuments, setDesiredDocuments] = useState<string>("100");
  const [desiredTokens, setDesiredTokens] = useState<string>("5000000");
  const [desiredIntegrations, setDesiredIntegrations] = useState<string[]>(["telegram", "slack"]);
  const [desiredFeatures, setDesiredFeatures] = useState<string[]>(["workflows", "api_keys", "version_history", "analytics", "lead_inbox", "custom_branding"]);
  const [message, setMessage] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [submittedRequest, setSubmittedRequest] = useState<any>(null);

  useEffect(() => {
    let active = true;
    api<any>("/auth/me")
      .then(async (me) => {
        if (!active) return;
        setSignedInUser(me);
        setName((prev) => prev || me.name || "");
        setEmail((prev) => prev || me.email || "");
        setCompany((prev) => prev || me.company || "");
        try {
          const customInfo = await api<any>("/billing/custom-plan");
          if (!active) return;
          setExistingCustomPlan(customInfo.custom_plan || null);
          setRecentRequests(Array.isArray(customInfo.requests) ? customInfo.requests : []);
        } catch {
          // Optional enrichment for signed-in users
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  function toggleItem(list: string[], setter: (next: string[]) => void, id: string) {
    setter(list.includes(id) ? list.filter((item) => item !== id) : [...list, id]);
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      const payload = {
        name: name.trim(),
        email: email.trim(),
        phone: phone.trim(),
        company: company.trim(),
        message: message.trim(),
        desired_bots: desiredBots ? Number(desiredBots) : null,
        desired_documents: desiredDocuments ? Number(desiredDocuments) : null,
        desired_tokens: desiredTokens ? Number(desiredTokens) : null,
        desired_integrations: desiredIntegrations,
        desired_features: desiredFeatures,
        source: sourceParam,
      };
      const result = await api<{ ok: boolean; request: any }>("/custom-plan-requests", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setSubmittedRequest(result.request);
      if (signedInUser) {
        setRecentRequests((prev) => [result.request, ...prev]);
      }
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="contact-admin-wrap">
      {signedInUser && existingCustomPlan && existingCustomPlan.status !== "disabled" && (
        <div className="contact-offer-banner">
          <div>
            <span className="contact-offer-kicker">
              <CreditCard size={14} />{" "}
              {signedInUser.plan === "custom" ? "ACTIVE CUSTOM SUBSCRIPTION" : "CUSTOM PLAN READY FOR YOUR ACCOUNT"}
            </span>
            <h2>
              {existingCustomPlan.name} · {existingCustomPlan.currency} {Number(existingCustomPlan.amount).toLocaleString()}/month
            </h2>
            <p>
              {Number(existingCustomPlan.bots).toLocaleString()} agents · {Number(existingCustomPlan.documents).toLocaleString()} sources ·{" "}
              {Number(existingCustomPlan.tokens).toLocaleString()} tokens/period via Razorpay.
            </p>
          </div>
          <Link className="marketing-btn primary" href="/plans">
            {signedInUser.plan === "custom" ? "Manage in Plans" : "Subscribe / Upgrade now"} <ArrowRight size={15} />
          </Link>
        </div>
      )}

      <div className="contact-admin-grid">
        <div className="contact-admin-card">
          {submittedRequest ? (
            <div className="contact-success-box">
              <div className="contact-success-icon">
                <CheckCircle2 size={28} />
              </div>
              <span className="marketing-kicker">REQUEST SENT TO ADMIN</span>
              <h2>Your custom plan request is with our team</h2>
              <p>
                Reference <strong>#{String(submittedRequest.id).slice(0, 8).toUpperCase()}</strong> has been logged with your contact details (
                <strong>{submittedRequest.email}</strong> · <strong>{submittedRequest.phone}</strong>). Once the admin sets your custom monthly
                Razorpay price and access limits, it will appear directly in your{" "}
                <Link href="/plans" style={{ color: "#3a692c", fontWeight: 700, textDecoration: "underline" }}>
                  Plans &amp; Billing
                </Link>{" "}
                page.
              </p>
              <div className="contact-success-actions">
                <Link className="marketing-btn primary" href="/plans">
                  Back to Plans <ArrowRight size={15} />
                </Link>
                <button
                  type="button"
                  className="marketing-btn secondary"
                  onClick={() => {
                    setSubmittedRequest(null);
                    setMessage("");
                  }}
                >
                  Send another request
                </button>
              </div>
            </div>
          ) : (
            <form className="contact-admin-form" onSubmit={handleSubmit}>
              <div className="contact-form-head">
                <div>
                  <span className="marketing-kicker">RAZORPAY CUSTOM SUBSCRIPTION</span>
                  <h2>Tell us what your workspace needs</h2>
                </div>
                <Link className="contact-back-link" href="/plans">
                  <ArrowLeft size={14} /> Back to Plans
                </Link>
              </div>

              {signedInUser && (
                <div className="contact-signedin-note">
                  <Sparkles size={15} />
                  <span>
                    Signed in as <strong>{signedInUser.name}</strong> ({signedInUser.email}, current plan:{" "}
                    <strong>{signedInUser.plan}</strong>). Your custom Razorpay offer will be linked directly to this account.
                  </span>
                </div>
              )}

              <div className="contact-field-grid">
                <label>
                  Full name *
                  <input required maxLength={80} value={name} onChange={(e) => setName(e.target.value)} placeholder="Adarsh Kumar" />
                </label>
                <label>
                  Work email *
                  <input
                    type="email"
                    required
                    maxLength={160}
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@company.com"
                  />
                </label>
                <label>
                  Phone number *
                  <input
                    type="tel"
                    required
                    maxLength={30}
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="+91 98765 43210"
                  />
                </label>
                <label>
                  Company / Team (optional)
                  <input maxLength={120} value={company} onChange={(e) => setCompany(e.target.value)} placeholder="Acme Support Pvt Ltd" />
                </label>
              </div>

              <div className="contact-section-block">
                <h3>Desired capacity</h3>
                <div className="contact-limits-grid">
                  <label>
                    AI Agents
                    <input type="number" min={1} max={100000} value={desiredBots} onChange={(e) => setDesiredBots(e.target.value)} />
                  </label>
                  <label>
                    Knowledge sources
                    <input type="number" min={1} max={1000000} value={desiredDocuments} onChange={(e) => setDesiredDocuments(e.target.value)} />
                  </label>
                  <label>
                    Monthly tokens
                    <input type="number" min={1000} step={100000} max={100000000000} value={desiredTokens} onChange={(e) => setDesiredTokens(e.target.value)} />
                  </label>
                </div>
              </div>

              <div className="contact-section-block">
                <h3>Channels to include</h3>
                <div className="contact-chip-grid">
                  {CHANNEL_OPTIONS.map((channelId) => {
                    const active = desiredIntegrations.includes(channelId);
                    return (
                      <button
                        type="button"
                        key={channelId}
                        className={`contact-chip${active ? " active" : ""}`}
                        onClick={() => toggleItem(desiredIntegrations, setDesiredIntegrations, channelId)}
                      >
                        <IntegrationLogo id={channelId} size={16} />
                        <span>{INTEGRATION_META[channelId]?.name || channelId}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="contact-section-block">
                <h3>Platform features &amp; access needed</h3>
                <div className="contact-chip-grid">
                  {FEATURE_OPTIONS.map((feat) => {
                    const active = desiredFeatures.includes(feat.id);
                    return (
                      <button
                        type="button"
                        key={feat.id}
                        className={`contact-chip${active ? " active" : ""}`}
                        onClick={() => toggleItem(desiredFeatures, setDesiredFeatures, feat.id)}
                      >
                        <span>{feat.name}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <label className="contact-notes-field">
                Additional details or budget notes
                <textarea
                  rows={4}
                  maxLength={4000}
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                  placeholder="Share your expected monthly chat volume, custom workflow needs, or preferred billing budget…"
                />
              </label>

              {error && (
                <div className="contact-error" role="alert">
                  {error}
                </div>
              )}

              <button type="submit" className="marketing-btn primary contact-submit-btn" disabled={submitting}>
                <Send size={15} />
                {submitting ? "Sending request to admin…" : "Submit custom plan request"}
              </button>
            </form>
          )}
        </div>

        <aside className="contact-admin-sidebar">
          <div className="contact-side-card">
            <span className="marketing-kicker">HOW CUSTOM PLANS WORK</span>
            <h3>Tailored limits &amp; monthly Razorpay billing</h3>
            <ol className="contact-steps-list">
              <li>
                <strong>1. Share your contact &amp; access needs</strong>
                <span>Send your email, phone number, desired agents, channels, and feature access.</span>
              </li>
              <li>
                <strong>2. Admin sets your monthly Razorpay amount</strong>
                <span>Our admin reviews your request and configures a dedicated Razorpay plan with your exact permissions.</span>
              </li>
              <li>
                <strong>3. Subscribe or upgrade in one click</strong>
                <span>Your personalized plan appears in your account&apos;s Plans page so you can subscribe or upgrade anytime.</span>
              </li>
            </ol>
            <div className="contact-direct-meta">
              <div>
                <Mail size={15} />
                <span>Status updates appear directly inside your workspace billing tab</span>
              </div>
              <div>
                <Phone size={15} />
                <span>Admin receives your phone &amp; email for quick onboarding</span>
              </div>
            </div>
          </div>

          {signedInUser && recentRequests.length > 0 && (
            <div className="contact-side-card">
              <span className="marketing-kicker">YOUR RECENT REQUESTS</span>
              <div className="contact-history-list">
                {recentRequests.slice(0, 4).map((req) => (
                  <div className="contact-history-row" key={req.id}>
                    <div>
                      <strong>#{String(req.id).slice(0, 8).toUpperCase()}</strong>
                      <small>{new Date(req.created_at).toLocaleDateString()}</small>
                    </div>
                    <span className={`contact-status-pill is-${req.status}`}>{req.status}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}

export default function ContactAdminForm() {
  return (
    <Suspense fallback={<div className="plans-state-box">Loading custom plan request form…</div>}>
      <ContactAdminFormInner />
    </Suspense>
  );
}
