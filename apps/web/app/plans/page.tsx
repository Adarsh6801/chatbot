import Link from "next/link";
import { ArrowRight, CheckCircle2, Flame, QrCode, ShieldCheck, Sparkles } from "lucide-react";
import MarketingActions from "@/components/MarketingActions";
import PublicPlansGrid from "@/components/PublicPlansGrid";
import { SiteLogo, SiteName } from "@/components/SiteBranding";
import "../landing.css";
import "../marketing-nav.css";
import "../stitch-landing.css";
import "./plans.css";

export const metadata = {
  title: "Plans — Sloty",
  description:
    "Start free with an AI agent for your business, store, or portfolio. Upgrade or top up tokens anytime as your conversations grow.",
};

const includedBenefits = [
  {
    icon: <QrCode size={18} />,
    title: "Share anywhere from day one",
    copy: "Every plan includes a hosted chat link, downloadable QR counter poster, and a one-line website widget — no extra setup fees.",
  },
  {
    icon: <ShieldCheck size={18} />,
    title: "Trusted answers with source proof",
    copy: "Replies show clickable sources from your files or store URL, safely abstain when unsure, and log gaps in your Improve queue.",
  },
  {
    icon: <Sparkles size={18} />,
    title: "Flexible top-ups anytime",
    copy: "Need extra message capacity for a busy launch or seasonal sale? Add top-up tokens cleanly inside Billing without switching plans.",
  },
];

export default function PlansPage() {
  return (
    <main className="marketing stitch-landing stitch-plans">
      <header className="marketing-nav">
        <div className="marketing-nav-inner">
          <Link href="/" className="marketing-logo">
            <SiteLogo
              className="marketing-logo-img"
              fallback={
                <span className="marketing-logo-mark">
                  <Flame size={19} />
                </span>
              }
              alt=""
            />
            <SiteName period />
          </Link>
          <nav className="marketing-links" aria-label="Main navigation">
            <Link href="/">Home</Link>
            <Link href="/features">Features</Link>
            <Link href="/plans" className="active-link" aria-current="page">
              Plans
            </Link>
            <Link href="/about">About</Link>
            <Link href="/docs">Docs</Link>
          </nav>
          <MarketingActions />
        </div>
      </header>

      <section className="plans-hero-band">
        <div className="hero-status-pill">
          <b>PRICING &amp; PLANS</b>
          <span>Start free · Upgrade only when you grow</span>
        </div>
        <h1>
          Start free. <em>Upgrade when you&rsquo;re ready.</em>
        </h1>
        <p>
          Try a live 15-second demo before signing up, build your first grounded AI assistant on the
          Free plan, and unlock more agents, sources, and tokens whenever you need them.
        </p>
        <div className="plans-proof-row">
          <span>
            <CheckCircle2 size={15} /> No credit card to start free
          </span>
          <span>
            <CheckCircle2 size={15} /> QR poster &amp; embed included
          </span>
          <span>
            <CheckCircle2 size={15} /> Upgrade or add top-ups anytime
          </span>
        </div>
      </section>

      <section className="plans-band" aria-label="Available plans">
        <div className="plans-band-inner">
          <PublicPlansGrid />
        </div>
      </section>

      <section className="plans-included-band" aria-label="Included in every plan">
        <div className="plans-included-head">
          <span className="marketing-kicker">INCLUDED IN EVERY PLAN</span>
          <h2>Everything needed to launch and earn trust</h2>
          <p>Even on the Free plan, you get the full toolkit — not a stripped-down demo.</p>
        </div>
        <div className="plans-included-grid">
          {includedBenefits.map((item) => (
            <article className="plans-included-card" key={item.title}>
              <span className="marketing-feature-icon">{item.icon}</span>
              <h3>{item.title}</h3>
              <p>{item.copy}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="marketing-cta">
        <div>
          <span className="marketing-kicker">NOT SURE YET? TEST FIRST</span>
          <h2>Build a working assistant on your link in 15 seconds.</h2>
          <p>See real cited replies on your own business content before creating an account.</p>
        </div>
        <Link className="marketing-btn primary" href="/#try-instant-builder">
          Try 15-second demo <ArrowRight size={15} />
        </Link>
      </section>

      <footer className="marketing-footer">
        <div className="marketing-footer-inner">
          <span>
            © {new Date().getFullYear()} <SiteName />
          </span>
          <div className="marketing-footer-links">
            <Link href="/">Home</Link>
            <Link href="/features">Features</Link>
            <Link href="/about">About</Link>
            <Link href="/plans">Plans</Link>
            <Link href="/docs">Docs</Link>
            <Link href="/faqs">FAQs</Link>
            <Link href="/terms">Terms</Link>
            <Link href="/privacy">Privacy</Link>
            <Link href="/agents">Workspace</Link>
          </div>
        </div>
      </footer>
    </main>
  );
}
