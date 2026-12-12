import Link from "next/link";
import {
  ArrowRight,
  BookOpen,
  Check,
  Flame,
  QrCode,
  ShieldCheck,
  Sparkles,
  Workflow,
} from "lucide-react";
import MarketingActions from "@/components/MarketingActions";
import { SiteLogo, SiteName } from "@/components/SiteBranding";
import "../landing.css";
import "../marketing-nav.css";
import "../stitch-landing.css";
import "./about.css";

export const metadata = {
  title: "About — Sloty",
  description:
    "Learn how Sloty helps shops, online stores, SaaS teams, agencies, teachers, and creators turn real knowledge into helpful, trustworthy AI assistants.",
};

const principles = [
  {
    icon: <BookOpen size={18} />,
    title: "Trained strictly on what you share",
    copy: "Upload your price list, catalog, resume, syllabus, or paste your website URL. Every reply stays anchored to your own approved materials with clickable source proof.",
    tag: "ZERO GUESSWORK",
  },
  {
    icon: <Workflow size={18} />,
    title: "Built for real customer outcomes",
    copy: "Go beyond Q&A with ready-made flows for shop slot bookings, guided product recommendations, order status checks, lead capture, and practice quizzes.",
    tag: "ACTIONABLE WORKFLOWS",
  },
  {
    icon: <QrCode size={18} />,
    title: "Useful anywhere — even without a website",
    copy: "Publish a clean bio or support link, print a 1-click QR poster for your shop counter or menu, or paste one line to embed a proactive chat bubble on your site.",
    tag: "QR · LINK · WIDGET",
  },
  {
    icon: <ShieldCheck size={18} />,
    title: "Complete ownership & safe updates",
    copy: "Test new ideas privately in Playground drafts before visitors ever see them, roll back versions anytime, and turn missed questions into verified replies in one click.",
    tag: "PRIVATE DRAFTS & CONTROL",
  },
];

export default function AboutPage() {
  return (
    <main className="marketing stitch-landing stitch-about">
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
            <Link href="/plans">Plans</Link>
            <Link href="/about" className="active-link" aria-current="page">
              About
            </Link>
            <Link href="/docs">Docs</Link>
          </nav>
          <MarketingActions />
        </div>
      </header>

      <section className="about-hero-band">
        <div className="hero-status-pill">
          <b>ABOUT SLOTY</b>
          <span>Built for businesses, stores, creators &amp; teams</span>
        </div>
        <h1>
          Useful AI starts with <em>trusted answers.</em>
        </h1>
        <p>
          Most chatbots guess smoothly even when they do not know the facts. Sloty gives every shop,
          online store, product team, agency, and individual a simple workspace to build assistants
          that speak only from real knowledge — and help visitors take the next step.
        </p>
        <div className="about-hero-actions">
          <Link className="marketing-btn primary" href="/#try-instant-builder">
            Try live in 15s <ArrowRight size={15} />
          </Link>
          <Link className="marketing-btn secondary" href="/features">
            Explore features
          </Link>
        </div>
      </section>

      <section className="about-principles-band" aria-label="Core principles">
        <div className="about-band-inner">
          <div className="about-section-head">
            <span className="marketing-kicker">WHY WE BUILT THIS</span>
            <h2>Simple enough for a corner shop, reliable enough for SaaS</h2>
            <p>
              Whether you answer customer timings via a counter QR code or troubleshoot developer docs
              with inline citations, the same four principles power every assistant.
            </p>
          </div>
          <div className="about-grid-4">
            {principles.map((item) => (
              <article className="about-card" key={item.title}>
                <div className="about-card-body">
                  <span className="marketing-feature-icon">{item.icon}</span>
                  <h3>{item.title}</h3>
                  <p>{item.copy}</p>
                </div>
                <span className="about-card-tag">{item.tag}</span>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="about-trust-band" aria-label="How reliability works">
        <div className="about-trust-grid">
          <div className="about-trust-copy">
            <span className="marketing-kicker">HONEST BY DESIGN</span>
            <h2>Every answer earns trust instead of faking confidence</h2>
            <p>
              When a visitor asks about pricing, shipping, appointment rules, or your background, your
              assistant checks your connected files first — and stays transparent about what it finds.
            </p>
            <ul className="about-trust-list">
              <li>
                <Check size={16} />
                <span>Clickable sources let any customer verify the exact policy or page</span>
              </li>
              <li>
                <Check size={16} />
                <span>Missing details trigger a safe &ldquo;I don&rsquo;t know&rdquo; reply and flag it for you</span>
              </li>
              <li>
                <Check size={16} />
                <span>Optional WhatsApp &amp; Call buttons hand complex questions straight to a human</span>
              </li>
            </ul>
            <div className="marketing-actions" style={{ marginTop: 6 }}>
              <Link className="marketing-btn primary" href="/agents">
                Open your workspace <ArrowRight size={15} />
              </Link>
              <Link className="marketing-btn secondary" href="/docs">
                Read guides
              </Link>
            </div>
          </div>

          <div className="about-trust-panel">
            <div className="about-trust-steps">
              <div className="about-trust-step">
                <small>01 · UPLOAD</small>
                <strong>Read sources</strong>
                <span>PDFs, menus, store links</span>
              </div>
              <div className="about-trust-step">
                <small>02 · CHECK</small>
                <strong>Match evidence</strong>
                <span>Verify answer confidence</span>
              </div>
              <div className="about-trust-step">
                <small>03 · REPLY</small>
                <strong>Cite or abstain</strong>
                <span>Flag gaps to Improve</span>
              </div>
            </div>

            <div className="about-trust-example">
              <div className="about-trust-example-head">
                <strong>
                  <Sparkles size={13} style={{ display: "inline", marginRight: 6 }} />
                  Safe Abstention + Human Handoff
                </strong>
                <span>Guardrail Active</span>
              </div>
              <p>
                &ldquo;I do not see custom bulk discount rates in our store policy yet. You can tap{" "}
                <strong>WhatsApp</strong> above or share your email and our team will reply right away.&rdquo;
              </p>
            </div>
          </div>
        </div>
      </section>

      <section className="marketing-cta">
        <div>
          <span className="marketing-kicker">START IN 60 SECONDS</span>
          <h2>Start with one assistant and grow from real conversations.</h2>
          <p>Drop a document or website link to test live — no credit card required.</p>
        </div>
        <Link className="marketing-btn primary" href="/agents">
          Build your agent <ArrowRight size={15} />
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
