"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Check } from "lucide-react";
import { API } from "@/lib/api";
import { IntegrationLogo, INTEGRATION_META } from "@/components/IntegrationLogos";

type PublicPlan = {
  slug: string;
  name: string;
  bots?: number;
  documents?: number;
  tokens?: number;
  crawl_pages?: number;
  catalog_products?: number;
  integrations?: string[];
  features?: string[];
  stripe_amount?: number | null;
  stripe_currency?: string | null;
  razorpay_amount?: number | null;
  razorpay_currency?: string | null;
};

function formatPlanPrice(plan: PublicPlan, provider: string) {
  if (plan.slug === "free") return provider === "razorpay" ? "₹0" : "$0";
  if (provider === "razorpay" && plan.razorpay_amount != null) {
    return `${plan.razorpay_currency || "INR"} ${plan.razorpay_amount}`;
  }
  if (provider === "stripe" && plan.stripe_amount != null) {
    return `${plan.stripe_currency || "USD"} ${plan.stripe_amount}`;
  }
  if (plan.razorpay_amount != null) return `${plan.razorpay_currency || "INR"} ${plan.razorpay_amount}`;
  if (plan.stripe_amount != null) return `${plan.stripe_currency || "USD"} ${plan.stripe_amount}`;
  return "Monthly plan";
}

export default function PublicPlansGrid() {
  const [plans, setPlans] = useState<PublicPlan[]>([]);
  const [provider, setProvider] = useState("stripe");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    fetch(`${API}/api/v1/billing/plans`, { credentials: "omit", cache: "no-store" })
      .then(async (response) => {
        if (!response.ok) throw new Error("Plans could not be loaded right now.");
        return response.json();
      })
      .then((data) => {
        if (!active) return;
        setProvider(data.provider || "stripe");
        setPlans(Array.isArray(data.plans) ? data.plans : []);
        setError("");
      })
      .catch((err) => {
        if (active) setError((err as Error).message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <div className="plans-grid" aria-busy="true" aria-label="Loading plans">
        <div className="plans-loading-card" />
        <div className="plans-loading-card" />
        <div className="plans-loading-card" />
      </div>
    );
  }
  if (error) {
    return <div className="plans-state-box is-error">{error}</div>;
  }
  if (!plans.length) {
    return (
      <div className="plans-state-box">
        No plans are published yet. Sign in to your workspace for billing details.
      </div>
    );
  }

  return (
    <div className="plans-grid">
      {plans.map((plan, i) => {
        const isFree = plan.slug === "free";
        const isPopular = i === 1 && !isFree;
        const bots = Number(plan.bots || 0);
        const docs = Number(plan.documents || 0);
        const tokens = Number(plan.tokens || 0);
        const crawlPages = Number(plan.crawl_pages ?? (isFree ? 5 : 50));
        const catalogProducts = Number(plan.catalog_products ?? (isFree ? 10 : 250));
        const hasMultilingual = Array.isArray(plan.features) && plan.features.includes("multilingual");
        const items = [
          `${bots.toLocaleString()} ${bots === 1 ? "AI agent" : "AI agents"}`,
          `${docs.toLocaleString()} knowledge ${docs === 1 ? "source" : "sources"}`,
          `Up to ${crawlPages.toLocaleString()} crawled pages per website`,
          `Up to ${catalogProducts.toLocaleString()} mapped store products`,
          `${tokens.toLocaleString()} tokens ${isFree ? "for 30 days" : "per billing period"}`,
          ...(hasMultilingual ? ["Multi-language AI (7 Indian languages + Hinglish/Manglish/etc.)"] : []),
          "Printable QR poster, share link & site widget",
          "Citations, workflows, Lead Inbox & analytics",
        ];
        const planApps = Array.isArray(plan.integrations) ? plan.integrations : [];
        return (
          <article className={`plan-card${isPopular ? " is-popular" : ""}`} key={plan.slug || plan.name}>
            <div className="plan-card-body">
              <div className="plan-card-head">
                <span className="plan-card-kicker">
                  {isFree ? "GET STARTED" : isPopular ? "MOST POPULAR" : "SCALE PLAN"}
                </span>
                {isPopular && <span className="plan-card-badge">Recommended</span>}
              </div>
              <h3 className="plan-card-title">{plan.name}</h3>
              <strong className="plan-card-price">{formatPlanPrice(plan, provider)}</strong>
              <ul className="plan-card-list">
                {items.map((item) => (
                  <li key={item}>
                    <Check size={15} />
                    <span>{item}</span>
                  </li>
                ))}
                <li>
                  <Check size={15} />
                  {planApps.length ? (
                    <span className="plan-integrations-preview" style={{ display: "inline-flex", flexWrap: "wrap", gap: 6 }}>
                      {planApps.map((appId) => (
                        <span
                          key={appId}
                          style={{
                            display: "inline-flex",
                            alignItems: "center",
                            gap: 5,
                            padding: "2px 8px",
                            borderRadius: 999,
                            border: "1px solid #d6dfd2",
                            background: "#f7faf5",
                            fontSize: 12,
                            fontWeight: 600,
                          }}
                        >
                          <IntegrationLogo id={appId} size={14} />
                          {INTEGRATION_META[appId as keyof typeof INTEGRATION_META]?.name || appId}
                        </span>
                      ))}
                    </span>
                  ) : (
                    <span>Web channels only (upgrade for Telegram, Slack & WhatsApp)</span>
                  )}
                </li>
              </ul>
            </div>
            <Link className="plan-card-btn" href="/agents">
              {isFree ? "Create a free account" : `Get started with ${plan.name}`}
              <ArrowRight size={15} />
            </Link>
          </article>
        );
      })}
      <article className="plan-card is-custom" key="custom">
        <div className="plan-card-body">
          <div className="plan-card-head">
            <span className="plan-card-kicker">TAILORED FOR YOU</span>
            <span className="plan-card-badge is-custom">Custom</span>
          </div>
          <h3 className="plan-card-title">Customize</h3>
          <strong className="plan-card-price">Custom monthly · Razorpay</strong>
          <ul className="plan-card-list">
            <li>
              <Check size={15} />
              <span>Custom AI agents &amp; knowledge sources</span>
            </li>
            <li>
              <Check size={15} />
              <span>Custom monthly token allowance</span>
            </li>
            <li>
              <Check size={15} />
              <span>Choose channels: Telegram, Slack &amp; WhatsApp</span>
            </li>
            <li>
              <Check size={15} />
              <span>Custom access: Workflows, API keys, Version history &amp; Analytics</span>
            </li>
            <li>
              <Check size={15} />
              <span>Configured by our team with direct Razorpay monthly billing</span>
            </li>
          </ul>
        </div>
        <Link className="plan-card-btn" href="/contact-admin?source=plans">
          Contact admin to customize
          <ArrowRight size={15} />
        </Link>
      </article>
    </div>
  );
}
