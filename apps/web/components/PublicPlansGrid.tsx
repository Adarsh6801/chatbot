"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Check } from "lucide-react";
import { API } from "@/lib/api";

type PublicPlan = {
  slug: string;
  name: string;
  bots?: number;
  documents?: number;
  tokens?: number;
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
    return <p className="marketing-kicker" style={{ marginTop: 24 }}>Loading available plans…</p>;
  }
  if (error) {
    return <p style={{ color: "#a14a3c", marginTop: 24 }}>{error}</p>;
  }
  if (!plans.length) {
    return <p style={{ color: "#65705f", marginTop: 24 }}>No plans are published yet. Sign in to your workspace for billing details.</p>;
  }

  return (
    <div className="marketing-feature-grid">
      {plans.map((plan, i) => {
        const isFree = plan.slug === "free";
        const bots = Number(plan.bots || 0);
        const docs = Number(plan.documents || 0);
        const tokens = Number(plan.tokens || 0);
        const items = [
          `${bots.toLocaleString()} ${bots === 1 ? "agent" : "agents"}`,
          `${docs.toLocaleString()} knowledge ${docs === 1 ? "source" : "sources"}`,
          `${tokens.toLocaleString()} tokens ${isFree ? "for 30 days" : "per billing period"}`,
          "Citations, analytics & website widget",
        ];
        return (
          <article className="marketing-feature" key={plan.slug || plan.name}>
            <span className="marketing-kicker">{isFree ? "GET STARTED" : i === 1 ? "POPULAR PLAN" : "PAID PLAN"}</span>
            <h3 style={{ fontSize: 24, marginTop: 14 }}>{plan.name}</h3>
            <strong style={{ display: "block", fontSize: 19, marginBottom: 16 }}>{formatPlanPrice(plan, provider)}</strong>
            <ul style={{ listStyle: "none", padding: 0, display: "grid", gap: 12, color: "#65705f", fontSize: 13 }}>
              {items.map((item) => (
                <li key={item} style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <Check size={15} color="#71913c" />
                  {item}
                </li>
              ))}
            </ul>
            <Link className="marketing-btn primary" style={{ width: "100%", marginTop: 22 }} href="/agents">
              {isFree ? "Create a free account" : "View plan options"}
              <ArrowRight size={15} />
            </Link>
          </article>
        );
      })}
    </div>
  );
}
