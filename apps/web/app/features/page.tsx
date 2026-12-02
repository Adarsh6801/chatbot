import Link from "next/link";
import {
  Activity,
  ArrowRight,
  BarChart3,
  BookOpen,
  Bot,
  Check,
  Code2,
  Crop,
  FileText,
  Flame,
  GitBranch,
  Globe,
  History,
  KeyRound,
  MessageSquareText,
  Palette,
  Play,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Upload,
  Webhook,
  Workflow,
} from "lucide-react";
import MarketingActions from "@/components/MarketingActions";
import { SiteLogo, SiteName } from "@/components/SiteBranding";
import "../landing.css";
import "../marketing-nav.css";
import "./features.css";

export const metadata = {
  title: "Features — AgentForge",
  description:
    "Explore how AgentForge turns your documents and workflows into branded, cited AI support agents you can test, measure, and embed anywhere.",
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
  highlights: string[];
  cards: DetailCard[];
  alt?: boolean;
  reverse?: boolean;
};

const sections: FeatureSection[] = [
  {
    id: "knowledge",
    kicker: "01 · KNOWLEDGE & GROUNDING",
    title: "Answers come from your approved content — never guesses",
    intro:
      "Connect the guides, policies, and documentation your team already trusts. Every question is matched against your indexed content, with citations people can click and verify.",
    highlights: [
      "Upload readable PDF, DOCX, TXT, and Markdown files or import public web pages",
      "Every reply displays numbered source citations and retrieval confidence",
      "When evidence is missing, the agent honestly abstains instead of making things up",
      "Built-in prompt-injection checks protect your instructions and flag suspicious prompts",
    ],
    cards: [
      {
        icon: <Upload size={18} />,
        title: "Document & URL ingestion",
        description:
          "Drop files or paste website URLs directly in the Knowledge tab. Content is extracted, chunked, and indexed with live status tracking.",
        tag: "PDF · DOCX · MD · TXT · URL",
      },
      {
        icon: <FileText size={18} />,
        title: "Inline citations & evidence",
        description:
          "Visitors can expand source excerpts on any response to inspect the exact document section that backed the answer.",
        tag: "TRANSPARENT REPLIES",
      },
      {
        icon: <ShieldAlert size={18} />,
        title: "Confidence threshold & abstention",
        description:
          "Control how strict your agent should be. Raise the retrieval threshold so weak matches safely abstain and route to your Improve queue.",
        tag: "NO HALLUCINATIONS",
      },
      {
        icon: <ShieldCheck size={18} />,
        title: "Prompt-injection protection",
        description:
          "Attempts to override system rules or leak internal prompts are detected automatically, safely refused, and logged for your review.",
        tag: "GUARDRAILS INCLUDED",
      },
    ],
  },
  {
    id: "workflows",
    kicker: "02 · VISUAL WORKFLOW STUDIO",
    title: "Guide conversations step by step with visual flows",
    intro:
      "Go beyond basic Q&A when a visitor needs structured help. Build visual flows that ask follow-up questions, branch on conditions, call your APIs, and combine knowledge search.",
    highlights: [
      "Connect Start, Message, Ask Question, Condition, Knowledge Search, API Call, and End blocks",
      "Collect visitor details such as order IDs, emails, or topic choices before answering",
      "Call external HTTPS endpoints with encrypted credentials stored safely on the server",
      "Inspect step-by-step execution traces and API request/response logs",
    ],
    alt: true,
    reverse: true,
    cards: [
      {
        icon: <Workflow size={18} />,
        title: "Drag-and-drop canvas",
        description:
          "Arrange nodes visually on the Workflow Studio canvas, connect paths between steps, and validate your flow before publishing.",
        tag: "NO-CODE BUILDER",
      },
      {
        icon: <GitBranch size={18} />,
        title: "Smart routing & conditions",
        description:
          "Branch conversations based on what a visitor asks or enters — send billing questions one way and technical setup another.",
        tag: "CONDITIONAL LOGIC",
      },
      {
        icon: <Webhook size={18} />,
        title: "Live API calls with secrets",
        description:
          "Fetch live status or submit tickets to your own public APIs. API secrets stay encrypted and never leave the backend.",
        tag: "EXTERNAL ACTIONS",
      },
      {
        icon: <Activity size={18} />,
        title: "Execution & API logs",
        description:
          "See every workflow run, latency timing, HTTP status, and error detail in the Logs tab so debugging takes seconds.",
        tag: "FULL TRACEABILITY",
      },
    ],
  },
  {
    id: "testing",
    kicker: "03 · PLAYGROUND, IMPROVE & ANALYTICS",
    title: "Test safely, spot gaps, and make answers better every week",
    intro:
      "Try every change in a private Playground first. Once your agent is live, real visitor conversations show you what people ask and where your docs need another detail.",
    highlights: [
      "Chat with your draft agent in the Playground with live citations and confidence scores",
      "Turn unanswered questions in the Improve queue into verified knowledge in one click",
      "Read full visitor conversation transcripts and trace details from your inbox",
      "Monitor message volume, abstention rate, and retrieval faithfulness/relevancy checks",
    ],
    cards: [
      {
        icon: <Play size={18} />,
        title: "Private Playground",
        description:
          "Ask real customer questions against your draft workflow and logo before anyone outside your team sees changes.",
        tag: "DRAFT SANDBOX",
      },
      {
        icon: <Sparkles size={18} />,
        title: "One-click Improve fixes",
        description:
          "Whenever the agent cannot answer confidently, it flags the question. Write a verified reply and it becomes searchable knowledge.",
        tag: "CONTINUOUS LEARNING",
      },
      {
        icon: <MessageSquareText size={18} />,
        title: "Visitor conversation inbox",
        description:
          "Browse conversations grouped by visitor or signed-in user ID, complete with message timestamps and source traces.",
        tag: "CONVERSATION HISTORY",
      },
      {
        icon: <BarChart3 size={18} />,
        title: "Analytics & quality evals",
        description:
          "Track daily message trends, abstention rates, and retrieval quality scores to measure how reliably your agent performs.",
        tag: "MEASURABLE QUALITY",
      },
    ],
  },
  {
    id: "branding",
    kicker: "04 · BRANDING, TEMPLATES & DEPLOYMENT",
    title: "Make every chat feel native to your brand — anywhere you share it",
    intro:
      "Customize your agent's colors, welcome message, cropped logo, and hosted layout, then publish both a shareable chat page and an embeddable website widget.",
    highlights: [
      "Upload your agent logo to S3 with an interactive square cropper, zoom, and margin trim",
      "Pick from curated chat templates and fine-tune colors, copy, and visible UI elements",
      "Publish a clean shareable link (/chat/your-agent) for customers, teams, or QR codes",
      "Embed the lightweight chat bubble widget on any site with one script tag",
    ],
    alt: true,
    reverse: true,
    cards: [
      {
        icon: <Crop size={18} />,
        title: "Cropped S3 agent logos",
        description:
          "Frame, zoom, and trim your logo right in Agent Settings before uploading to S3 so it looks crisp in Playground, widgets, and shareable links.",
        tag: "PERFECT 1:1 CROP",
      },
      {
        icon: <Palette size={18} />,
        title: "Templates & theme studio",
        description:
          "Choose layouts like Classic, Minimal, Studio, Support Desk, or Night Shift and customize accent colors, headers, and quick replies.",
        tag: "CUSTOMIZABLE UI",
      },
      {
        icon: <Globe size={18} />,
        title: "Instant shareable chat link",
        description:
          "Every published agent gets a dedicated hosted chat URL you can share in emails, help centers, or onboarding flows.",
        tag: "HOSTED PAGE",
      },
      {
        icon: <Code2 size={18} />,
        title: "One-line website widget",
        description:
          "Paste a single script tag before </body>. Optionally pass data-user-id and data-user-name to link signed-in customer chats.",
        tag: "EMBED ANYWHERE",
      },
    ],
  },
  {
    id: "control",
    kicker: "05 · VERSIONING, API & WORKSPACE CONTROL",
    title: "Built for teams who want control over releases and data",
    intro:
      "Keep drafts separate from what visitors see, connect your own apps through documented streaming endpoints, and manage usage and team plans transparently.",
    highlights: [
      "Draft vs published snapshots keep experiments private until you publish a release",
      "Save minor drafts, inspect version snapshots, and restore previous major versions",
      "Generate scoped account API keys for programmatic agent management and automation",
      "Workspace isolation ensures each owner's documents, logs, and keys stay separated",
    ],
    cards: [
      {
        icon: <History size={18} />,
        title: "Version history & rollback",
        description:
          "Save draft checkpoints as you iterate, publish major versions intentionally, and restore any prior release with one click.",
        tag: "SAFE RELEASES",
      },
      {
        icon: <KeyRound size={18} />,
        title: "API keys & streaming REST API",
        description:
          "Manage agents, upload knowledge, and stream SSE chat responses directly from your own backend or CI workflows.",
        tag: "DEVELOPER READY",
      },
      {
        icon: <BookOpen size={18} />,
        title: "Built-in guides & API docs",
        description:
          "Step-by-step documentation and interactive API reference live right inside the app so your team always has answers.",
        tag: "CLEAR DOCS",
      },
      {
        icon: <Bot size={18} />,
        title: "Multi-agent workspace",
        description:
          "Run separate agents for support, sales, onboarding, or internal docs — each with its own knowledge, branding, and thresholds.",
        tag: "ISOLATED WORKSPACES",
      },
    ],
  },
];

export default function FeaturesPage() {
  return (
    <main className="marketing">
      <header className="marketing-nav">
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
          <Link href="/features" className="active-link">
            Features
          </Link>
          <Link href="/plans">Plans</Link>
          <Link href="/about">About</Link>
          <Link href="/docs">Docs</Link>
        </nav>
        <MarketingActions />
      </header>

      <section className="features-hero">
        <span className="marketing-kicker">EVERYTHING INCLUDED IN AGENTFORGE</span>
        <h1>
          Simple to set up. <em>Built to trust.</em>
        </h1>
        <p>
          Explore how every part of the workspace works together — from uploading your documents and
          shaping conversation flows to customizing your chat widget and tracking real customer
          questions.
        </p>
        <div className="marketing-hero-actions" style={{ justifyContent: "center" }}>
          <Link className="marketing-btn primary" href="/agents">
            Open your workspace <ArrowRight size={15} />
          </Link>
          <Link className="marketing-btn secondary" href="/plans">
            View plans
          </Link>
        </div>
        <nav className="features-jump-nav" aria-label="Feature categories">
          <a href="#knowledge">Knowledge &amp; Grounding</a>
          <a href="#workflows">Visual Workflows</a>
          <a href="#testing">Playground &amp; Analytics</a>
          <a href="#branding">Branding &amp; Embeds</a>
          <a href="#control">Versioning &amp; API</a>
        </nav>
      </section>

      <section className="features-summary-strip" aria-label="Quick overview">
        <div className="features-summary-grid">
          <article className="features-summary-item">
            <span className="marketing-feature-icon">
              <BookOpen size={17} />
            </span>
            <strong>1. Add your knowledge</strong>
            <p>Upload PDFs, DOCX, text, Markdown, or web pages in seconds.</p>
          </article>
          <article className="features-summary-item">
            <span className="marketing-feature-icon">
              <Workflow size={17} />
            </span>
            <strong>2. Design behavior</strong>
            <p>Shape tone, abstention rules, and visual workflow paths.</p>
          </article>
          <article className="features-summary-item">
            <span className="marketing-feature-icon">
              <Palette size={17} />
            </span>
            <strong>3. Brand &amp; test</strong>
            <p>Crop your logo, pick a chat template, and test in Playground.</p>
          </article>
          <article className="features-summary-item">
            <span className="marketing-feature-icon">
              <Globe size={17} />
            </span>
            <strong>4. Share &amp; improve</strong>
            <p>Embed on your site or share a link, then turn flags into answers.</p>
          </article>
        </div>
      </section>

      {sections.map((section) => (
        <section
          key={section.id}
          id={section.id}
          className={`features-band${section.alt ? " alt" : ""}`}
        >
          <div className="features-band-inner">
            <div className={`features-band-grid${section.reverse ? " reverse" : ""}`}>
              <div className="features-band-copy">
                <span className="marketing-kicker">{section.kicker}</span>
                <h2>{section.title}</h2>
                <p>{section.intro}</p>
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
                    <span className="marketing-feature-icon">{card.icon}</span>
                    <h3>{card.title}</h3>
                    <p>{card.description}</p>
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
