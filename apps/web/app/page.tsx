import Link from "next/link";
import {
  Activity,
  ArrowRight,
  BookOpen,
  Bot,
  FileText,
  Flame,
  Globe,
  MessageSquareText,
  ShieldCheck,
  Sparkles,
  Workflow,
} from "lucide-react";
import AntigravityLayer from "@/components/AntigravityLayer";
import MarketingActions from "@/components/MarketingActions";
import LandingHero from "@/components/LandingHero";
import InstantSandboxBuilder from "@/components/InstantSandboxBuilder";
import { SiteLogo, SiteName } from "@/components/SiteBranding";
import "./landing.css";
import "./marketing-nav.css";
import "./antigravity.css";
import "./features/features.css";
import "./stitch-landing.css";

export const metadata = {
  title: "Sloty — Build an AI agent for your business, store, or work in 60 seconds",
  description:
    "Upload your docs or paste your link. Your agent answers customers, captures leads, sells products, shares via QR or widget, and gets smarter from real conversations.",
};

const features = [
  {
    icon: <BookOpen size={18} />,
    title: "Connect your knowledge",
    copy: "Upload readable PDFs, DOCX, text, and Markdown files or import public web pages. Sources are chunked and indexed automatically.",
  },
  {
    icon: <Workflow size={18} />,
    title: "Design a conversation flow",
    copy: "Route questions, ask follow-up details, check conditions, call external APIs, and search your knowledge visually.",
  },
  {
    icon: <ShieldCheck size={18} />,
    title: "Cite sources & avoid guesses",
    copy: "Every answer shows numbered citations. When evidence is missing, the agent abstains safely and flags the gap for review.",
  },
  {
    icon: <Activity size={18} />,
    title: "Measure & improve quality",
    copy: "Review visitor transcripts, retrieval confidence, faithfulness checks, and turn unanswered questions into verified answers.",
  },
  {
    icon: <Bot size={18} />,
    title: "Brand & customize the chat",
    copy: "Upload and crop your agent logo, pick a hosted chat template, set your welcome greeting, and preview every detail live.",
  },
  {
    icon: <MessageSquareText size={18} />,
    title: "Share a link or embed anywhere",
    copy: "Test safely in the Playground, then publish a hosted shareable chat URL or add the lightweight script widget to your site.",
  },
];

const useCases = [
  {
    tag: "LOCAL SHOPS & CLINICS",
    title: "Timings, menus & counter QR bookings",
    copy: "Print a QR poster for your shop desk or bill so customers scan to check prices, book slots, or jump straight to WhatsApp.",
  },
  {
    tag: "E-COMMERCE & D2C",
    title: "Product advisor & order lookup workflows",
    copy: "Recommend bundles, show featured product cards inside chat, and connect order tracking APIs to slash repetitive shipping DMs.",
  },
  {
    tag: "SAAS, AGENCIES & INDIVIDUALS",
    title: "Lead capture, cited /docs & resume links",
    copy: "Capture qualified leads into your inbox, verify every SaaS answer with citations, or share an interactive portfolio or study tutor link.",
  },
];

export default function LandingPage() {
  return (
    <AntigravityLayer>
      <main className="marketing stitch-landing">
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
              <Link href="/features">Features</Link>
              <Link href="/plans">Plans</Link>
              <Link href="/about">About</Link>
              <Link href="/docs">Docs</Link>
            </nav>
            <MarketingActions />
          </div>
        </header>

        <LandingHero />

        <InstantSandboxBuilder />

        <section className="purpose-section" aria-label="What this application does">
          <div className="purpose-grid">
            <div className="purpose-copy">
              <span className="marketing-kicker">BUILT FOR REAL OUTCOMES</span>
              <h2>One AI agent workspace for customer replies, leads, sales, and personal work</h2>
              <p>
                Generic chatbots guess when information is missing. Here you upload your PDFs or
                paste your URL, pick a business workflow — bookings, product advice, lead capture, or
                tutoring — and launch with a website widget, shareable link, or printable QR poster.
              </p>
              <div className="purpose-points">
                <div className="purpose-point">
                  <span className="purpose-point-icon">
                    <FileText size={17} />
                  </span>
                  <div>
                    <strong>Built from your real files &amp; links</strong>
                    <span>
                      Upload PDFs, Word docs, Markdown, or web pages — your assistant answers from
                      your verified content and shows citations.
                    </span>
                  </div>
                </div>
                <div className="purpose-point">
                  <span className="purpose-point-icon">
                    <Sparkles size={17} />
                  </span>
                  <div>
                    <strong>Test in Playground, improve from real gaps</strong>
                    <span>
                      Try questions before publishing, inspect flagged questions the bot could not
                      answer, and add verified fixes in seconds.
                    </span>
                  </div>
                </div>
                <div className="purpose-point">
                  <span className="purpose-point-icon">
                    <Globe size={17} />
                  </span>
                  <div>
                    <strong>Your brand, ready to share or embed</strong>
                    <span>
                      Crop your logo, choose a chat template, and publish both a shareable chat page
                      and a one-line website widget.
                    </span>
                  </div>
                </div>
              </div>
              <div className="marketing-actions">
                <Link className="marketing-btn primary" href="/features">
                  See all features <ArrowRight size={15} />
                </Link>
                <Link className="marketing-btn secondary" href="/docs">
                  Read the guide
                </Link>
              </div>
            </div>

            <div className="purpose-showcase" aria-hidden="true">
              <div className="purpose-flow-bar">
                <div className="purpose-flow-node">
                  <small>01 · SOURCES</small>
                  <strong>Your Docs &amp; URLs</strong>
                  <span>PDF, DOCX, MD, Web</span>
                </div>
                <div className="purpose-flow-node">
                  <small>02 · ENGINE</small>
                  <strong>Workflow + Search</strong>
                  <span>Threshold &amp; API nodes</span>
                </div>
                <div className="purpose-flow-node">
                  <small>03 · LIVE CHAT</small>
                  <strong>Widget &amp; Link</strong>
                  <span>Branded &amp; cited</span>
                </div>
              </div>

              <div className="purpose-chat-card">
                <div className="purpose-chat-head">
                  <strong>Acme Support Assistant</strong>
                  <span>
                    <ShieldCheck size={12} /> Grounded reply
                  </span>
                </div>
                <div className="purpose-bubble-user">
                  What is your refund window and how long does shipping take?
                </div>
                <div className="purpose-bubble-bot">
                  Refunds are available within <em>30 days</em> of purchase [1]. Express shipping
                  takes <em>2 business days</em> once your order is confirmed [1].
                </div>
                <div className="purpose-citation-bar">
                  <span>
                    <strong>[1] Refund &amp; Shipping Policy.pdf</strong>
                  </span>
                  <span>96% confidence</span>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="marketing-section alt" id="features">
          <div className="marketing-inner">
            <div className="marketing-section-heading">
              <span className="marketing-kicker">ONE WORKSPACE, END TO END</span>
              <h2>Everything you need to build a helpful agent</h2>
              <p>
                Keep the knowledge, workflows, branding, and analytics for each agent together in
                one clear workspace.
              </p>
            </div>
            <div className="marketing-feature-grid">
              {features.map((feature, index) => (
                <article className="marketing-feature" data-tilt key={feature.title}>
                  <span className="marketing-feature-icon">{feature.icon}</span>
                  <h3>{feature.title}</h3>
                  <p>{feature.copy}</p>
                  <span className="feature-index">0{index + 1}</span>
                </article>
              ))}
            </div>
            <div className="features-link-row">
              <Link className="marketing-btn secondary" href="/features">
                Explore detailed feature breakdown <ArrowRight size={15} />
              </Link>
            </div>
          </div>
        </section>

        <section className="marketing-section" id="use-cases">
          <div className="marketing-inner">
            <div className="marketing-section-heading">
              <span className="marketing-kicker">WHO IT IS FOR</span>
              <h2>Designed for teams who need accurate answers</h2>
              <p>
                Start with a single support assistant or manage multiple specialized agents from one
                dashboard.
              </p>
            </div>
            <div className="usecases-grid">
              {useCases.map((item) => (
                <article className="usecase-card" key={item.title}>
                  <small>{item.tag}</small>
                  <h3>{item.title}</h3>
                  <p>{item.copy}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section className="marketing-section alt" id="how-it-works">
          <div className="marketing-inner">
            <div className="marketing-section-heading">
              <span className="marketing-kicker">A SIMPLE PATH TO LAUNCH</span>
              <h2>From your documents to a live assistant</h2>
              <p>
                Build a grounded agent in three clear steps. Start simple and add visual workflow
                logic whenever you need it.
              </p>
            </div>
            <div className="marketing-steps">
              <article className="marketing-step">
                <span>01 / ADD SOURCES</span>
                <h3>Bring your knowledge</h3>
                <p>
                  Upload support guides, policies, product documentation, or import public web
                  pages.
                </p>
              </article>
              <article className="marketing-step">
                <span>02 / SHAPE &amp; TEST</span>
                <h3>Customize and test safely</h3>
                <p>
                  Upload and crop your logo, tune prompts or workflows, and verify citations in the
                  Playground.
                </p>
              </article>
              <article className="marketing-step">
                <span>03 / GO LIVE</span>
                <h3>Share, embed, or print QR</h3>
                <p>
                  Share your <code>/chat/[slug]</code> link, download a counter QR poster, embed the website
                  widget, and get smarter from real conversations.
                </p>
              </article>
            </div>
          </div>
        </section>

        <section className="marketing-cta">
          <div>
            <span className="marketing-kicker">LAUNCH IN 60 SECONDS</span>
            <h2>Ready for your shop, store, product, agency, or portfolio.</h2>
            <p>Upload your docs or paste your link — test before signing up, then go live anywhere.</p>
          </div>
          <Link className="marketing-btn primary" data-magnetic href="/agents">
            Build your AI agent <ArrowRight size={15} />
          </Link>
        </section>

        <footer className="marketing-footer">
          <div className="marketing-footer-inner">
            <span>
              © {new Date().getFullYear()} <SiteName />
            </span>
            <div className="marketing-footer-links">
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
    </AntigravityLayer>
  );
}
