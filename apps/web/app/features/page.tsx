import Link from "next/link";
import {
  Activity,
  ArrowRight,
  BookOpen,
  Bot,
  Check,
  FileText,
  Flame,
  History,
  KeyRound,
  MessageCircle,
  MessageSquareText,
  Palette,
  Play,
  QrCode,
  ShieldAlert,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  TrendingUp,
  Upload,
  Users,
  Webhook,
  Workflow,
} from "lucide-react";
import MarketingActions from "@/components/MarketingActions";
import { IntegrationLogo } from "@/components/IntegrationLogos";
import { SiteLogo, SiteName } from "@/components/SiteBranding";
import FeaturesJumpNav from "./FeaturesJumpNav";
import "../landing.css";
import "../marketing-nav.css";
import "../stitch-landing.css";
import "./features.css";

export const metadata = {
  title: "Features — Sloty",
  description:
    "See everything included in Sloty: ready-made AI assistants for shops, stores, SaaS, agencies, creators, and coaches — with QR posters, product cards, lead inbox, and trusted answers.",
};

type DetailCard = {
  icon: React.ReactNode;
  title: string;
  description: string;
  tag: string;
};

type FeatureSection = {
  id: string;
  kicker: string;
  title: string;
  intro: string;
  apps?: Array<{ id: "whatsapp" | "telegram" | "slack"; name: string }>;
  highlights: string[];
  cards: DetailCard[];
  alt?: boolean;
  reverse?: boolean;
  tertiary?: boolean;
};

const sections: FeatureSection[] = [
  {
    id: "knowledge",
    kicker: "01 · KNOWLEDGE & TRUST",
    alt: true,
    title: "Answers trained strictly on your info — never guesses",
    intro:
      "Upload PDFs, Word files, menus, notes, or simply paste your website link. Your assistant finds the right facts automatically and shows visitors exactly where the answer came from.",
    highlights: [
      "Upload PDF, DOCX, TXT, and Markdown files or paste any public website link",
      "Online store URLs automatically pull featured products, prices, and photos",
      "Every reply shows clickable proof so visitors trust pricing, timings, and policies",
      "When information is missing, it honestly says so and saves the question for you",
    ],
    cards: [
      {
        icon: <Upload size={18} />,
        title: "Files, notes & store links",
        description:
          "Drop brochures, price lists, or resume PDFs, or paste your website URL. Content is organized cleanly so your assistant answers accurately from day one.",
        tag: "PDF · DOCX · MD · TXT · URL",
      },
      {
        icon: <FileText size={18} />,
        title: "Clickable source proof",
        description:
          "Visitors can expand the sources below any reply to see the exact file name and paragraph used to answer their question.",
        tag: "VERIFIED ANSWERS",
      },
      {
        icon: <ShieldAlert size={18} />,
        title: "Honest answers, zero guessing",
        description:
          "Adjust how strict your assistant should be. If your docs do not cover a question, it safely admits it instead of making up an answer.",
        tag: "NO MADE-UP FACTS",
      },
      {
        icon: <ShieldCheck size={18} />,
        title: "Built-in safety boundaries",
        description:
          "Blocks attempts by visitors to override your rules or extract private setup instructions, keeping every chat helpful and on-topic.",
        tag: "SAFE BY DEFAULT",
      },
    ],
  },
  {
    id: "workflows",
    kicker: "02 · FLOWS, LEADS & AUTOMATION",
    title: "Collect bookings, recommend products & capture leads automatically",
    intro:
      "Start with 6 role blueprints and 7 outcome-ready templates — bookings, product advisor, order tracking, lead capture, or study quizzes — without writing a single line of code.",
    highlights: [
      "6 role blueprints: Shop, E-commerce, Product/SaaS, Agency, Personal Bio, and Educator",
      "Ready-made flows collect names, phone numbers, emails, or budgets step by step",
      "Save every qualified inquiry in your Lead Inbox with the page the visitor came from",
      "Connect external order status lookups, CRM webhooks, or OpenAPI specs in seconds",
    ],
    alt: false,
    reverse: true,
    tertiary: true,
    cards: [
      {
        icon: <Workflow size={18} />,
        title: "Visual conversation builder",
        description:
          "Design step-by-step paths using Messages, Questions, Intent detection, Conditions, Knowledge Search, and API calls — or pick a ready-made template.",
        tag: "7 OUTCOME TEMPLATES",
      },
      {
        icon: <Users size={18} />,
        title: "Built-in Lead Inbox",
        description:
          "Every visitor inquiry (name, email, need, active page, and plan) is saved cleanly in your dashboard so your team never misses a hot lead.",
        tag: "AUTOMATIC LEAD CAPTURE",
      },
      {
        icon: <Webhook size={18} />,
        title: "Order tracking & CRM webhooks",
        description:
          "Look up live order status or notify Slack/CRM systems automatically when a lead submits details. Import APIs directly from OpenAPI specs.",
        tag: "LIVE LOOKUPS",
      },
      {
        icon: <Activity size={18} />,
        title: "Activity & connection logs",
        description:
          "Track every workflow step, timing, and external API response clearly inside Logs so troubleshooting takes seconds.",
        tag: "CLEAR VISIBILITY",
      },
    ],
  },
  {
    id: "testing",
    kicker: "03 · PLAYGROUND & INSIGHTS",
    alt: true,
    title: "Test safely, measure time saved & improve from real chats",
    intro:
      "Try every change privately before customers see it. Once live, see what visitors ask, how many hours you saved, and teach new answers with one click.",
    highlights: [
      "Try a 15-second live agent on the homepage before even creating an account",
      "Follow a simple 3-step Go Live checklist from knowledge to Playground to sharing",
      "Turn unanswered questions in Improve into permanent verified answers in one click",
      "View Weekly ROI Digest showing conversations handled and staff hours saved",
    ],
    cards: [
      {
        icon: <Play size={18} />,
        title: "Private Playground tester",
        description:
          "Ask tricky questions against your draft knowledge, flows, and branding in a safe sandbox before publishing changes to live visitors.",
        tag: "TEST BEFORE PUBLISHING",
      },
      {
        icon: <Sparkles size={18} />,
        title: "1-click Improve fixes",
        description:
          "Whenever your assistant cannot find an answer, it flags the question for you. Type the reply once and it learns it immediately.",
        tag: "GETS SMARTER DAILY",
      },
      {
        icon: <TrendingUp size={18} />,
        title: "Weekly ROI & hours saved",
        description:
          "Track total chats, captured leads, response reliability checks, and estimated team hours saved every week at a glance.",
        tag: "PROVE REAL VALUE",
      },
      {
        icon: <MessageSquareText size={18} />,
        title: "Full conversation inbox",
        description:
          "Read complete visitor conversations grouped by customer or browser session, including timestamps and cited sources.",
        tag: "VISITOR HISTORY",
      },
    ],
  },
  {
    id: "branding",
    kicker: "04 · QR POSTERS, CARDS & BRANDING",
    title: "Look native to your brand — on your website, store counter, or bio",
    intro:
      "Share a clean link, print a counter QR poster, show shoppable product cards with images, hand off to WhatsApp/Phone, or embed a proactive chat bubble on your site.",
    highlights: [
      "Generate printable QR posters for shop counters, menus, clinic desks, or resumes",
      "Add 1-tap WhatsApp and Call buttons right in the chat header for instant human handover",
      "Showcase featured product cards with photos, prices, and Ask AI / View buttons",
      "Show an interactive Ask My Resume portfolio card on hosted /chat/[slug] bio links",
    ],
    alt: false,
    reverse: true,
    tertiary: true,
    cards: [
      {
        icon: <QrCode size={18} />,
        title: "Printable QR posters & bio links",
        description:
          "Every assistant gets a hosted /chat/[slug] link and a downloadable counter QR poster — perfect even if you have no website.",
        tag: "SCAN TO CHAT",
      },
      {
        icon: <ShoppingBag size={18} />,
        title: "Product cards & proactive nudge",
        description:
          "Display up to 4 product/offer cards with thumbnails and prices inside chat, plus a friendly pop-up greeting bubble after 3.5 seconds.",
        tag: "BUILT FOR STORES",
      },
      {
        icon: <MessageCircle size={18} />,
        title: "WhatsApp, Call & Resume cards",
        description:
          "Give local shoppers 1-tap WhatsApp or Call handover buttons, or pin an interactive Ask My Resume skills card for recruiters and clients.",
        tag: "HUMAN HANDOVER & BIO",
      },
      {
        icon: <Palette size={18} />,
        title: "11 styles, logo cropper & embed",
        description:
          "Pick from 11 chat layouts, crop your 1:1 logo cleanly, customize colors and quick prompts, and embed anywhere with one script line.",
        tag: "CUSTOMIZE & EMBED",
      },
    ],
  },
  {
    id: "channels",
    kicker: "05 · CONNECTED APPS & CHANNELS",
    alt: true,
    title: "Connect WhatsApp, Telegram & Slack to every agent",
    intro:
      "Meet customers and teammates where they already message. Link official WhatsApp Business numbers, Telegram bots, and Slack workspaces with 2-way AI answers, lead alerts, and instant human takeover.",
    apps: [
      { id: "whatsapp", name: "WhatsApp Business" },
      { id: "telegram", name: "Telegram" },
      { id: "slack", name: "Slack" },
    ],
    highlights: [
      "Connect WhatsApp Business via Meta Cloud API for 24/7 customer replies & button flows",
      "Launch a 2-way Telegram bot with @BotFather in minutes for support or storefront Q&A",
      "Add your agent to Slack via 1-click OAuth or Bot Token for @mentions, DMs & #channel alerts",
      "Manage Web, WhatsApp, Telegram, and Slack threads in one inbox with 1-click human takeover",
    ],
    cards: [
      {
        icon: <IntegrationLogo id="whatsapp" size={24} />,
        title: "WhatsApp Business Cloud API",
        description:
          "Verify your Meta Phone Number ID, handle customer messages and interactive buttons automatically, and hand off to your team anytime.",
        tag: "META CLOUD API",
      },
      {
        icon: <IntegrationLogo id="telegram" size={24} />,
        title: "Telegram 2-way bots",
        description:
          "Paste your @BotFather token to answer customers inside Telegram, send /start greetings, and route lead alerts to a team group.",
        tag: "@BOTFATHER READY",
      },
      {
        icon: <IntegrationLogo id="slack" size={24} />,
        title: "Slack workspace & alerts",
        description:
          "Reply to @mentions and DMs in-thread, and automatically ping #sales-leads or support channels on new leads and unanswered questions.",
        tag: "OAUTH & ALERTS",
      },
      {
        icon: <MessageCircle size={18} />,
        title: "Unified inbox & human takeover",
        description:
          "Pause AI auto-replies on any WhatsApp, Telegram, or Slack conversation and reply manually straight from your Sloty dashboard.",
        tag: "SEAMLESS HANDOFF",
      },
    ],
  },
  {
    id: "control",
    kicker: "06 · VERSIONS & WORKSPACE CONTROL",
    alt: false,
    reverse: true,
    tertiary: true,
    title: "Safe updates, multiple assistants & developer tools when you grow",
    intro:
      "Experiment freely in drafts without touching what visitors see, manage separate assistants for different teams or clients, and connect your own apps when ready.",
    highlights: [
      "Separate Draft and Published snapshots keep works-in-progress hidden until ready",
      "Restore any previous published release with one click if you ever need to roll back",
      "Run dedicated agents for support, sales, storefronts, or courses in one dashboard",
      "Connect custom apps via scoped API keys, streaming endpoints, and built-in docs",
    ],
    cards: [
      {
        icon: <History size={18} />,
        title: "Safe drafts & version rollback",
        description:
          "Update prompts, designs, or workflows in private drafts, publish major versions intentionally, and roll back anytime with one click.",
        tag: "WORRY-FREE UPDATES",
      },
      {
        icon: <Bot size={18} />,
        title: "Multiple specialized agents",
        description:
          "Create separate assistants for your storefront, help center, client portal, or personal portfolio — each with its own sources and rules.",
        tag: "ISOLATED AGENTS",
      },
      {
        icon: <BookOpen size={18} />,
        title: "Step-by-step guides & docs",
        description:
          "Clear setup guides, FAQs, and interactive API reference live right inside the app so anyone on your team can get unstuck fast.",
        tag: "GUIDED HELP",
      },
      {
        icon: <KeyRound size={18} />,
        title: "API keys & team billing",
        description:
          "Create scoped API keys for automated workflows, pass visitor/page context from your app, and scale cleanly across plans or top-ups.",
        tag: "SCALE READY",
      },
    ],
  },
];

export default function FeaturesPage() {
  return (
    <main className="marketing stitch-landing stitch-features">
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
            <Link href="/features" className="active-link" aria-current="page">
              Features
            </Link>
            <Link href="/plans">Plans</Link>
            <Link href="/about">About</Link>
            <Link href="/docs">Docs</Link>
          </nav>
          <MarketingActions />
        </div>
      </header>

      <section className="features-hero">
        <span className="marketing-kicker">
          EVERYTHING INCLUDED IN <SiteName />
        </span>
        <h1>
          Simple to set up. <em>Built to trust.</em>
        </h1>
        <p>
          Whether you run a local shop, online store, software product, agency, or personal portfolio —
          see everything included to launch, customize, and improve your AI assistant in minutes.
        </p>
        <div className="marketing-hero-actions" style={{ justifyContent: "center" }}>
          <Link className="marketing-btn primary" href="/#try-instant-builder">
            Try live in 15s <ArrowRight size={15} />
          </Link>
          <Link className="marketing-btn secondary" href="/agents">
            Open workspace
          </Link>
        </div>
        <FeaturesJumpNav />
      </section>

      <section className="features-summary-strip" aria-label="Quick overview">
        <div className="features-summary-grid">
          <article className="features-summary-item">
            <span className="marketing-feature-icon">
              <BookOpen size={17} />
            </span>
            <strong>1. Pick a role &amp; add sources</strong>
            <p>Upload PDFs, Word docs, or paste your link — stores auto-import product cards.</p>
          </article>
          <article className="features-summary-item">
            <span className="marketing-feature-icon">
              <Workflow size={17} />
            </span>
            <strong>2. Automate bookings &amp; leads</strong>
            <p>Use pre-built flows for shop slots, product advice, order lookups, or demo requests.</p>
          </article>
          <article className="features-summary-item">
            <span className="marketing-feature-icon">
              <Palette size={17} />
            </span>
            <strong>3. Match your brand &amp; test</strong>
            <p>Crop your logo, choose from 11 chat themes, and test safely in Playground.</p>
          </article>
          <article className="features-summary-item">
            <span className="marketing-feature-icon">
              <QrCode size={17} />
            </span>
            <strong>4. Share, print QR &amp; improve</strong>
            <p>Go live via site bubble, bio link, or counter QR poster — and track hours saved.</p>
          </article>
        </div>
      </section>

      {sections.map((section) => (
        <section
          key={section.id}
          id={section.id}
          className={`features-band${section.alt ? " alt" : ""}${section.tertiary ? " is-tertiary" : ""}`}
        >
          <div className="features-band-inner">
            <div className={`features-band-grid${section.reverse ? " reverse" : ""}`}>
              <div className="features-band-copy">
                <span className="marketing-kicker features-mono-kicker">{section.kicker}</span>
                <h2>{section.title}</h2>
                <p>{section.intro}</p>
                {section.apps && (
                  <div className="features-app-pills" aria-label="Supported messaging apps">
                    {section.apps.map((app) => (
                      <span className="features-app-pill" key={app.id}>
                        <IntegrationLogo id={app.id} size={20} />
                        <span>{app.name}</span>
                      </span>
                    ))}
                  </div>
                )}
                <ul className="features-checklist">
                  {section.highlights.map((item) => (
                    <li key={item}>
                      <Check size={16} />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="features-detail-cards">
                {section.cards.map((card) => (
                  <article className="features-detail-card" key={card.title}>
                    <div className="features-detail-card-body">
                      <span className={section.id === "channels" ? "features-app-icon" : "marketing-feature-icon"}>
                        {card.icon}
                      </span>
                      <h3>{card.title}</h3>
                      <p>{card.description}</p>
                    </div>
                    <span className="features-detail-tag">{card.tag}</span>
                  </article>
                ))}
              </div>
            </div>
          </div>
        </section>
      ))}

      <section className="marketing-cta">
        <div>
          <span className="marketing-kicker">READY TO TRY IT YOURSELF?</span>
          <h2>Create your first grounded AI agent in minutes.</h2>
          <p>Start free with your own documents, test in Playground, and publish when ready.</p>
        </div>
        <div className="marketing-actions">
          <Link className="marketing-btn primary" href="/agents">
            Build an agent <ArrowRight size={15} />
          </Link>
        </div>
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
