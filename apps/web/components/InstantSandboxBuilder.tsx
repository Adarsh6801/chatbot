"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  Building2,
  CheckCircle2,
  ChevronRight,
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
  workflowSummary: string;
  highlights: string[];
  previewTheme: Record<string, any>;
  previewGreeting: string;
  previewPrompts: string[];
  personaConfig: Record<string, any>;
  sourceName: string;
  qa: { keywords: string[]; answer: string; excerpt: string }[];
  fallbackAnswer: string;
  fallbackExcerpt: string;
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
      "I would like to book an appointment",
    ],
    workflowSummary: "Timings / Pricing / Book intent -> Collect phone -> Confirm slot",
    highlights: ["Printable QR poster", "WhatsApp & Call handoff", "Booking inquiry flow"],
    personaConfig: {
      persona_id: "shop",
      whatsapp_number: "+15550148",
      call_phone: "+15550148",
    },
    sourceName: "Glow_Studio_Rate_Card.pdf",
    qa: [
      {
        keywords: ["price", "service", "cost", "facial", "haircut", "massage", "menu"],
        answer:
          "Here are our popular services [1]:\n- **Signature Facial (60 min):** $55\n- **Haircut & Styling:** $35\n- **Deep Tissue Massage (60 min):** $70\n- **Bridal & Event Package:** From $220 (includes trial session)",
        excerpt: "Signature Facial $55, Haircut & Styling $35, Deep Tissue Massage $70, Bridal Package from $220.",
      },
      {
        keywords: ["hour", "timing", "open", "close", "location", "address", "parking"],
        answer:
          "We are open **Tuesday to Sunday, 10:00 AM – 8:00 PM** (closed Mondays) at **42 Parkview Lane, Indiranagar**, with free parking behind the building [1].",
        excerpt: "Tue–Sun 10:00 AM – 8:00 PM. Closed Mondays. 42 Parkview Lane with rear parking.",
      },
      {
        keywords: ["book", "appointment", "slot", "reserve", "schedule"],
        answer:
          "I can start your booking right away! Share your **name** and **phone/WhatsApp number**, or tap the WhatsApp / Call button in the header [1].",
        excerpt: "Reserve online or via WhatsApp +1-555-0148. Free rescheduling up to 6 hours before your slot.",
      },
    ],
    fallbackAnswer:
      "We are open Tue–Sun (10 AM–8 PM), offer facials from $55 and haircuts from $35, and reschedule free up to 6 hours before your slot [1].",
    fallbackExcerpt: "Glow Studio: Open Tue–Sun 10 AM–8 PM, Signature Facial $55, free reschedule 6h prior.",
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
      "Recommend a bundle under $60",
    ],
    workflowSummary: "Product Finder -> Match need & budget -> Product cards & Order API",
    highlights: ["Featured product cards", "Proactive widget bubble", "Order lookup API"],
    personaConfig: {
      persona_id: "ecommerce",
      showcase_cards: [
        {
          title: "Barrier Repair Ceramide Cream",
          price: "$28",
          badge: "Dry Skin Pick",
          description: "Fragrance-free moisturizer for sensitive skin.",
          image_url:
            "data:image/svg+xml;utf8," +
            encodeURIComponent(
              '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200"><defs><linearGradient id="g1" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#f9e6e2"/><stop offset="100%" stop-color="#f1cfc9"/></linearGradient></defs><rect width="320" height="200" fill="url(#g1)"/><circle cx="160" cy="105" r="60" fill="#ffffff" opacity="0.6"/><rect x="115" y="72" width="90" height="72" rx="16" fill="#fffaf9" stroke="#bf6572" stroke-width="3"/><rect x="122" y="54" width="76" height="20" rx="8" fill="#bf6572"/><text x="160" y="114" text-anchor="middle" font-family="Arial" font-size="11" font-weight="700" fill="#432d34">CERAMIDE</text></svg>'
            ),
          url: "#try-instant-builder",
        },
        {
          title: "Complete Morning Bundle",
          price: "$54",
          badge: "Save $8",
          description: "Vitamin C Serum + Ceramide Cream.",
          image_url:
            "data:image/svg+xml;utf8," +
            encodeURIComponent(
              '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200"><defs><linearGradient id="g2" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#fdf0e6"/><stop offset="100%" stop-color="#f3d6c4"/></linearGradient></defs><rect width="320" height="200" fill="url(#g2)"/><circle cx="160" cy="105" r="62" fill="#ffffff" opacity="0.55"/><rect x="108" y="66" width="40" height="82" rx="10" fill="#fff8f2" stroke="#c86b52" stroke-width="3"/><rect x="118" y="48" width="20" height="18" rx="4" fill="#c86b52"/><rect x="158" y="84" width="54" height="64" rx="12" fill="#fffaf9" stroke="#bf6572" stroke-width="3"/><rect x="163" y="70" width="44" height="14" rx="6" fill="#bf6572"/><text x="160" y="175" text-anchor="middle" font-family="Arial" font-size="11" font-weight="700" fill="#432d34">GLOW DUO</text></svg>'
            ),
          url: "#try-instant-builder",
        },
      ],
    },
    sourceName: "aura-botanicals-catalog.html",
    qa: [
      {
        keywords: ["dry", "sensitive", "ceramide", "cream"],
        answer:
          "For dry or sensitive skin, choose the **Barrier Repair Ceramide Cream ($28)** [1] — it is fragrance-free and formulated for daily hydration.",
        excerpt: "Barrier Repair Ceramide Cream ($28): Fragrance-free moisturizer ideal for dry or sensitive skin.",
      },
      {
        keywords: ["ship", "delivery", "return", "exchange", "refund"],
        answer:
          "Standard shipping (3–5 business days) is **free over $45** (otherwise $5), and every order carries a **30-day money-back guarantee** [1].",
        excerpt: "Free standard shipping over $45 (3–5 days). Express $12. 30-day money-back returns.",
      },
      {
        keywords: ["bundle", "morning", "60", "recommend", "serum"],
        answer:
          "The **Complete Morning Routine Bundle ($54)** pairs Vitamin C Glow Serum + Ceramide Cream, saving **$8** with free standard shipping [1].",
        excerpt: "Complete Morning Routine Bundle ($54): Vitamin C Glow Serum + Ceramide Cream (saves $8).",
      },
    ],
    fallbackAnswer:
      "Orders over $45 ship free, returns have a 30-day guarantee, and the Complete Morning Routine Bundle ($54) saves $8 [1].",
    fallbackExcerpt: "Aura Botanicals: Free shipping over $45, 30-day returns, Morning Bundle $54.",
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
      "Why aren't events appearing yet?",
    ],
    workflowSummary: "Pricing / Docs / Support intent -> Cited /docs search or email capture",
    highlights: ["Cited /docs answers", "OpenAPI spec importer", "Page-aware widget context"],
    personaConfig: { persona_id: "product" },
    sourceName: "docs.flowmetrics.dev/quickstart",
    qa: [
      {
        keywords: ["install", "snippet", "setup", "key", "script"],
        answer:
          "Copy your project key from **Settings -> API Keys**, then paste the 1-line JavaScript snippet inside your app `<head>` tag [1]. Events appear within 10 seconds.",
        excerpt: "Quickstart: Copy key from Settings -> API Keys and paste 1-line JS snippet in <head> (~10s live).",
      },
      {
        keywords: ["growth", "plan", "price", "limit", "seats"],
        answer:
          "The **Growth Plan ($49/month)** includes up to **250,000 monthly events**, unlimited team seats, Slack alerts, and 1-year retention [1].",
        excerpt: "Growth Plan ($49/mo): 250,000 monthly events, unlimited seats, Slack alerts, 1-year retention.",
      },
      {
        keywords: ["not appear", "troubleshoot", "error", "event", "block"],
        answer:
          "Disable ad-blockers during local testing and verify your domain is listed under **Project Settings -> Allowed Origins** [1].",
        excerpt: "Troubleshooting: Disable ad-blockers while testing and list your domain in Allowed Origins.",
      },
    ],
    fallbackAnswer:
      "Install the 1-line `<head>` snippet using your API key, add your domain to Allowed Origins, or upgrade to Growth ($49/mo) for 250k events [1].",
    fallbackExcerpt: "FlowMetrics Quickstart: 10s ingestion, Allowed Origins check, Growth $49/mo.",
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
      "I want to request a quote or book a call",
    ],
    workflowSummary: "Quote / Demo intent -> Collect name, email, need -> CRM webhook",
    highlights: ["Lead Qualifier flow", "Built-in Lead Inbox", "Weekly ROI Digest"],
    personaConfig: { persona_id: "company" },
    sourceName: "Northstar_Services_Deck.pdf",
    qa: [
      {
        keywords: ["engagement", "model", "sprint", "retainer", "price", "cost"],
        answer:
          "We offer two clear models [1]:\n- **4-Week Growth Sprint ($4,500 fixed):** Full site audit, conversion redesign, and CRM automation.\n- **Monthly Retainer (from $3,000/mo):** Ongoing design, SEO content, and acquisition.",
        excerpt: "Engagement Models: 4-Week Growth Sprint ($4,500 fixed) or Monthly Retainer from $3,000/month.",
      },
      {
        keywords: ["kickoff", "process", "how", "work", "timeline"],
        answer:
          "Every project starts with a **30-minute discovery call** [1]. Within **48 hours** of kickoff, clients receive a shared Slack channel and weekly milestone tracker.",
        excerpt: "Starts with a 30-minute discovery call; shared Slack channel & weekly tracker within 48 hours.",
      },
      {
        keywords: ["quote", "demo", "book", "call", "proposal", "hire"],
        answer:
          "I'd be glad to connect you! Share your **name**, **work email**, and **goal** — this role workflow logs it to Lead Inbox and triggers your CRM webhook [1].",
        excerpt: "Lead Qualifier captures name, email, and project requirement for your team.",
      },
    ],
    fallbackAnswer:
      "Northstar offers a 4-week Growth Sprint ($4,500) and monthly retainers from $3,000/mo, kicking off with a 30-minute discovery call [1].",
    fallbackExcerpt: "Northstar Digital: 4-Week Sprint $4,500, Monthly Retainer $3,000/mo, 30-min discovery.",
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
      "What stack do you specialize in?",
    ],
    workflowSummary: "Upload Resume / Portfolio -> Portfolio Card -> Shareable /chat/your-name link",
    highlights: ["Ask My Resume card", "LinkedIn / Bio link", "Verified resume citations"],
    personaConfig: {
      persona_id: "individual",
      portfolio_card: {
        enabled: true,
        headline: "Aarav Mehta · Senior Full-Stack & AI Engineer",
        skills: ["Python / FastAPI", "Next.js", "Hybrid RAG", "PostgreSQL"],
        availability: "Open to Senior Roles",
        cta_label: "LinkedIn",
        cta_url: "#try-instant-builder",
      },
    },
    sourceName: "Aarav_Mehta_Resume.pdf",
    qa: [
      {
        keywords: ["experience", "project", "background", "summary", "docpilot"],
        answer:
          "Aarav has **4+ years** building APIs and AI systems [1] — cutting p95 latency by **42%** at CloudScale and building **DocPilot** (hybrid RAG) and **StudyFlow**.",
        excerpt: "Senior SWE at CloudScale (cut p95 latency 42%); built DocPilot & StudyFlow.",
      },
      {
        keywords: ["touch", "contact", "email", "reach", "hire"],
        answer:
          "Open to senior full-stack or AI product roles (remote or Bengaluru). Reach out via **aarav.mehta@example.com** or click **LinkedIn** above [1].",
        excerpt: "Open to senior roles (remote or Bengaluru). Contact: aarav.mehta@example.com.",
      },
      {
        keywords: ["stack", "skill", "tech", "python", "next"],
        answer:
          "Core skills from the resume include **Python / FastAPI**, **TypeScript / Next.js**, hybrid BM25 + vector retrieval, and high-throughput payment pipelines [1].",
        excerpt: "Python/FastAPI, TypeScript/Next.js, hybrid RAG pipelines, high-volume payment processing.",
      },
    ],
    fallbackAnswer:
      "Aarav is a senior full-stack & AI engineer experienced with FastAPI, Next.js, and DocPilot (hybrid RAG), open to senior roles [1].",
    fallbackExcerpt: "Aarav Mehta Resume: CloudScale Senior SWE, FinPulse, DocPilot.",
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
      "When are live office hours?",
    ],
    workflowSummary: "Quiz / Study Roadmap / Explain intent -> Syllabus-grounded tutoring",
    highlights: ["Practice Quiz flow", "7-day Study Roadmap", "Cohort QR & link share"],
    personaConfig: {
      persona_id: "educator",
      study_mode: true,
    },
    sourceName: "Bootcamp_Syllabus_2026.md",
    qa: [
      {
        keywords: ["explain", "module", "rag", "concept", "step", "roadmap"],
        answer:
          "**Module 2 (RAG)** breaks down into 3 core steps [1]:\n1. Split documents cleanly into chunks.\n2. Combine keyword (BM25) + vector similarity.\n3. Show inline citations and abstain cleanly if evidence is missing.",
        excerpt: "Module 2: Document chunking, hybrid BM25 + vector search, citations, and safe abstention.",
      },
      {
        keywords: ["quiz", "test", "question", "practice"],
        answer:
          "Quick 3-question check [1]:\n1. Why pair BM25 with vector embeddings?\n2. What happens when retrieval confidence is below threshold?\n3. What status codes and validation belong in REST endpoints?",
        excerpt: "Complete all 3 module quizzes before capstone submission; covers APIs and Hybrid RAG.",
      },
      {
        keywords: ["office", "hour", "live", "when", "doubt"],
        answer: "Live doubt-clearing office hours run every **Wednesday and Saturday at 6:00 PM IST** [1].",
        excerpt: "Office Hours: Live doubt-clearing sessions every Wednesday and Saturday at 6:00 PM IST.",
      },
    ],
    fallbackAnswer:
      "The course covers APIs & Databases (Module 1) and Hybrid RAG & Citations (Module 2), with live office hours Wed & Sat at 6 PM IST [1].",
    fallbackExcerpt: "Bootcamp Syllabus: Module 1 APIs, Module 2 RAG, Office Hours Wed & Sat 6 PM IST.",
  },
];

export default function InstantSandboxBuilder() {
  const router = useRouter();
  const [wizardStep, setWizardStep] = useState<1 | 2 | 3>(1);
  const [slideDir, setSlideDir] = useState<"next" | "prev">("next");
  const [role, setRole] = useState<SandboxRole>("shop");
  const [sourceMode, setSourceMode] = useState<SourceMode>("url");
  const [url, setUrl] = useState("");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [agentName, setAgentName] = useState("");
  const [busy, setBusy] = useState(false);
  const [stitchPhase, setStitchPhase] = useState(0);
  const [stitchLabel, setStitchLabel] = useState("");
  const [claiming, setClaiming] = useState(false);
  const [error, setError] = useState("");
  const [sandbox, setSandbox] = useState<SandboxSession | null>(null);

  const selectedRole = ROLES.find((r) => r.id === role) || ROLES[0];

  function goToStep(next: 1 | 2 | 3) {
    setSlideDir(next >= wizardStep ? "next" : "prev");
    setWizardStep(next);
    setError("");
  }

  useEffect(() => {
    let active = true;
    fetch(`${API}/api/v1/sandbox/current`, { credentials: "include" })
      .then((res) => (res.ok ? res.json() : { sandbox: null }))
      .then((data) => {
        if (active && data?.sandbox) {
          setSandbox(data.sandbox);
          setRole(data.sandbox.role as SandboxRole);
          setWizardStep(3);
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

  function deriveStitchDisplayName(): string {
    if (agentName.trim()) return agentName.trim();
    if (sourceMode === "url" && url.trim()) {
      try {
        const parsed = new URL(url.trim().startsWith("http") ? url.trim() : `https://${url.trim()}`);
        const brand = parsed.hostname.replace(/^www\./, "").split(".")[0];
        if (brand) return `${brand[0].toUpperCase()}${brand.slice(1)} Assistant`;
      } catch {
        // Fallback below
      }
    }
    if (sourceMode === "file" && file?.name) {
      return `${file.name.replace(/\.(pdf|docx|txt|md)$/i, "").slice(0, 32)} Bot`;
    }
    return selectedRole.sampleName;
  }

  function deriveSourceSummary(): string {
    if (sourceMode === "url" && url.trim()) {
      return url.trim().replace(/^https?:\/\//i, "").slice(0, 42);
    }
    if (sourceMode === "file" && file?.name) {
      return file.name.slice(0, 42);
    }
    return "Pasted business notes";
  }

  async function buildSandbox(e: React.FormEvent) {
    e.preventDefault();
    setError("");

    const rawUrl = url.trim();
    const preparedUrl = rawUrl && !/^https?:\/\//i.test(rawUrl) ? `https://${rawUrl}` : rawUrl;
    if (sourceMode === "url" && !preparedUrl) {
      setError("Paste a website URL (or switch to Paste Text and click Load sample).");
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
    setStitchPhase(0);
    setStitchLabel(deriveSourceSummary());

    const phaseTimers = [
      window.setTimeout(() => setStitchPhase(1), 1050),
      window.setTimeout(() => setStitchPhase(2), 2100),
      window.setTimeout(() => setStitchPhase(3), 3250),
      window.setTimeout(() => setStitchPhase(4), 4300),
    ];
    const minChoreography = new Promise((resolve) => window.setTimeout(resolve, 5200));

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
            url: sourceMode === "url" ? preparedUrl : undefined,
            text: sourceMode === "text" ? text.trim() : undefined,
          }),
        });
      }

      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(typeof data.detail === "string" ? data.detail : "Could not build the sandbox preview.");
      }
      await minChoreography;
      setSandbox(data);
      savePendingSandbox(data.sandbox_id, data.sandbox_token);
      goToStep(3);
    } catch (err) {
      setError((err as Error).message);
      setWizardStep(2);
    } finally {
      phaseTimers.forEach((t) => window.clearTimeout(t));
      setBusy(false);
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
    goToStep(1);
  }

  const stitchSteps = [
    `Reading ${stitchLabel || "your knowledge source"}…`,
    `Styling ${selectedRole.label} theme & welcome…`,
    role === "ecommerce" ? "Extracting products, images & pricing…" : "Chunking evidence & building search index…",
    "Wiring starter prompts & business workflow…",
    "Locking citations & safe abstention guardrails…",
  ];
  const stitchProgress = [18, 38, 62, 82, 96][stitchPhase] ?? 96;

  const slideAnimClass = slideDir === "next" ? "sandbox-slide-next" : "sandbox-slide-prev";
  const previewTitle = deriveStitchDisplayName();
  const accentColor = selectedRole.previewTheme.accent_color || "#5d8c2f";
  const showLiveChat = Boolean(sandbox && !busy && wizardStep === 3);

  return (
    <section className="sandbox-section" id="try-instant-builder" aria-label="15-second AI agent builder">
      <div className="sandbox-inner">
        <div className="sandbox-header">
          <span className="marketing-kicker">TRY IT LIVE · NO SIGNUP REQUIRED</span>
          <h2>Test an AI agent on your own business in 15 seconds</h2>
          <p>
            Answer two quick steps — pick your role, drop a link or file, and watch your agent assemble live before testing it.
          </p>
        </div>

        <nav className="sandbox-stepper" aria-label="Builder steps">
          <div className="sandbox-stepper-pill">
            <button
              type="button"
              className={`sandbox-step-chip${wizardStep === 1 && !busy ? " active" : wizardStep > 1 || busy ? " done" : ""}`}
              onClick={() => !busy && goToStep(1)}
              disabled={busy}
            >
              <span>01</span> Role
            </button>
            <ChevronRight size={15} className="sandbox-step-chevron" aria-hidden="true" />
            <button
              type="button"
              className={`sandbox-step-chip${wizardStep === 2 && !busy ? " active" : wizardStep === 3 || busy ? " done" : ""}`}
              onClick={() => !busy && goToStep(2)}
              disabled={busy}
            >
              <span>02</span> Knowledge
            </button>
            <ChevronRight size={15} className="sandbox-step-chevron" aria-hidden="true" />
            <button
              type="button"
              className={`sandbox-step-chip${wizardStep === 3 || busy ? " active" : ""}`}
              onClick={() => sandbox && !busy && goToStep(3)}
              disabled={!sandbox || busy}
            >
              <span>03</span> Live Agent
            </button>
          </div>
        </nav>

        <div className="sandbox-workspace">
          <div className="sandbox-builder-card">

            {busy ? (
              <div className="sandbox-slide sandbox-slide-next" key="slide-building">
                <div className="sandbox-build-hero">
                  <div className="sandbox-build-head">
                    <span className="sandbox-build-tag">
                      <Loader2 size={13} className="sandbox-spin" /> STITCHING LIVE AGENT
                    </span>
                    <span className="sandbox-build-pct">{stitchProgress}%</span>
                  </div>
                  <h3>Building {previewTitle}…</h3>
                  <p>Assembling your grounded knowledge base, custom UI theme, and prompt flows from {stitchLabel}.</p>
                  <div className="sandbox-build-bar" role="progressbar" aria-valuenow={stitchProgress} aria-valuemin={0} aria-valuemax={100}>
                    <div style={{ width: `${stitchProgress}%` }} />
                  </div>
                </div>

                <div className="sandbox-build-timeline" aria-live="polite">
                  {stitchSteps.map((stepText, idx) => {
                    const done = stitchPhase > idx;
                    const current = stitchPhase === idx;
                    return (
                      <div
                        key={stepText}
                        className={`sandbox-build-row${done ? " done" : current ? " active" : ""}`}
                      >
                        <div className="sandbox-build-icon">
                          {done ? (
                            <CheckCircle2 size={15} />
                          ) : current ? (
                            <Loader2 size={15} className="sandbox-spin" />
                          ) : (
                            <span className="sandbox-build-dot" />
                          )}
                        </div>
                        <span>{stepText}</span>
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : wizardStep === 1 ? (
              <div className={`sandbox-slide ${slideAnimClass}`} key="slide-1">
                <div className="sandbox-step-block">
                  <div className="sandbox-step-label">
                    <span>1 · Who is this agent for?</span>
                    <span>Step 1 of 2</span>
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
                        <span
                          className="sandbox-role-icon"
                          style={{ "--role-accent": item.previewTheme.accent_color } as React.CSSProperties}
                        >
                          {item.icon}
                        </span>
                        <span className="sandbox-role-copy">
                          <strong>{item.label}</strong>
                          <small>{item.highlights[0]}</small>
                        </span>
                      </button>
                    ))}
                  </div>
                  <p className="sandbox-role-hint">{selectedRole.hint}</p>
                  <div className="sandbox-role-pack">
                    <div className="sandbox-role-pack-chips">
                      {selectedRole.highlights.map((item) => (
                        <span key={item}>
                          <CheckCircle2 size={12} /> {item}
                        </span>
                      ))}
                    </div>
                    <small>
                      <b>Workflow:</b> {selectedRole.workflowSummary}
                    </small>
                  </div>
                </div>

                <button
                  type="button"
                  className="sandbox-submit-btn"
                  onClick={() => goToStep(2)}
                >
                  Continue with {selectedRole.label} <ArrowRight size={16} />
                </button>
              </div>
            ) : wizardStep === 2 ? (
              <form className={`sandbox-slide ${slideAnimClass}`} key="slide-2" onSubmit={buildSandbox}>
                <div className="sandbox-slide-backrow">
                  <button type="button" className="sandbox-back-btn" onClick={() => goToStep(1)}>
                    <ArrowLeft size={14} /> Change role
                  </button>
                  <span className="sandbox-selected-role-pill">
                    <i style={{ background: accentColor }} /> {selectedRole.label}
                  </span>
                </div>

                <div className="sandbox-step-block">
                  <div className="sandbox-step-label">
                    <span>2 · Add your knowledge source</span>
                    <span>Step 2 of 2</span>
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
                        <label htmlFor="sandbox-url-input">Public webpage or store URL</label>
                        <button type="button" className="sandbox-sample-link" onClick={loadRoleSample}>
                          Or try a sample
                        </button>
                      </div>
                      <input
                        id="sandbox-url-input"
                        type="text"
                        inputMode="url"
                        autoFocus
                        placeholder={selectedRole.urlPlaceholder}
                        value={url}
                        onChange={(e) => setUrl(e.target.value)}
                      />
                    </div>
                  )}

                  {sourceMode === "file" && (
                    <div className="sandbox-field">
                      <div className="sandbox-field-head">
                        <span>Menu, catalog, policy, or resume</span>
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
                          Load sample text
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

                <button type="submit" className="sandbox-submit-btn">
                  <Sparkles size={16} /> Build &amp; launch 15-second agent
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
            ) : (
              <div className={`sandbox-slide ${slideAnimClass}`} key="slide-3">
                <div className="sandbox-ready-card">
                  <span className="sandbox-ready-badge">
                    <CheckCircle2 size={14} /> READY TO TEST RIGHT NOW
                  </span>
                  <h3>{sandbox?.bot_name}</h3>
                  <p>
                    Trained on <strong>{sandbox?.source_label}</strong> using the <strong>{selectedRole.label}</strong> blueprint.
                    Ask any question in the chat window to test citations and response quality.
                  </p>
                  <div className="sandbox-ready-metrics">
                    <div>
                      <strong>{sandbox?.chunk_count ?? 0}</strong>
                      <span>Chunks</span>
                    </div>
                    <div>
                      <strong>{sandbox?.word_count ?? 0}</strong>
                      <span>Words</span>
                    </div>
                    <div>
                      <strong>{sandbox?.messages_remaining ?? 0}</strong>
                      <span>Trial chats</span>
                    </div>
                  </div>
                  <div className="sandbox-role-pack">
                    <div className="sandbox-role-pack-chips">
                      {selectedRole.highlights.map((item) => (
                        <span key={item}>
                          <CheckCircle2 size={12} /> {item}
                        </span>
                      ))}
                    </div>
                    <small>
                      <b>Workflow included on save:</b> {selectedRole.workflowSummary}
                    </small>
                  </div>
                </div>

                <div className="sandbox-ready-actions">
                  <button type="button" className="sandbox-claim-btn" onClick={saveAndClaim} disabled={claiming}>
                    {claiming ? (
                      <>
                        <Loader2 size={15} className="sandbox-spin" /> Saving to workspace…
                      </>
                    ) : (
                      <>
                        Save, customize &amp; get QR / share link <ArrowRight size={15} />
                      </>
                    )}
                  </button>
                  <div className="sandbox-ready-subactions">
                    <button type="button" className="sandbox-reset-btn" onClick={() => goToStep(2)} disabled={claiming}>
                      Change URL / source
                    </button>
                    <button type="button" className="sandbox-reset-btn" onClick={resetSandbox} disabled={claiming}>
                      <RotateCcw size={13} /> Start over
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>

          <div className="sandbox-preview-card">
            <div className="sandbox-preview-top">
              <span className={`sandbox-status-pill${showLiveChat ? "" : busy ? " building" : " draft"}`}>
                {busy ? <Loader2 size={13} className="sandbox-spin" /> : <Sparkles size={13} />}
                {busy
                  ? `Stitching · ${selectedRole.label}`
                  : showLiveChat
                    ? `Live Agent · ${sandbox!.role_label}`
                    : `Agent Blueprint · ${selectedRole.label}`}
              </span>

              {busy ? (
                <div className="sandbox-meta-strip">
                  <span>{stitchSteps[stitchPhase]}</span>
                </div>
              ) : showLiveChat ? (
                <div className="sandbox-meta-strip">
                  <span>{sandbox!.source_label}</span>
                  <span>{sandbox!.chunk_count} chunks</span>
                  <span>{sandbox!.messages_remaining} chats left</span>
                </div>
              ) : (
                <div className="sandbox-meta-strip">
                  <span>{wizardStep === 1 ? "Step 1: Choose role" : "Step 2: Add source & launch"}</span>
                </div>
              )}
            </div>

            <div className="sandbox-chat-frame">
              {busy ? (
                <div
                  className="sandbox-stitch-stage"
                  style={
                    {
                      "--stitch-surface": selectedRole.previewTheme.surface_color || "#ffffff",
                      "--stitch-accent": accentColor,
                      "--stitch-ink": selectedRole.previewTheme.text_color || "#1f261e",
                    } as React.CSSProperties
                  }
                  aria-label="Assembling your custom AI agent"
                >
                  <div className={`sandbox-stitch-cursor phase-${stitchPhase}`} aria-hidden="true">
                    <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
                      <path
                        d="M4.5 3.5L19.5 10.5L12.6 12.8L10.3 19.7L4.5 3.5Z"
                        fill="#1d2b1c"
                        stroke="#ffffff"
                        strokeWidth="1.8"
                        strokeLinejoin="round"
                      />
                    </svg>
                    <span>AI Builder</span>
                  </div>

                  <div className={`sandbox-stitch-header visible${stitchPhase === 0 ? " is-target" : ""}`}>
                    <div className="sandbox-stitch-avatar">
                      <Sparkles size={16} />
                    </div>
                    <div className="sandbox-stitch-headtext">
                      <strong>{previewTitle}</strong>
                      <span>
                        <i /> {stitchPhase === 0 ? `Reading ${stitchLabel}…` : selectedRole.previewTheme.header_subtitle}
                      </span>
                    </div>
                    <em className="sandbox-stitch-pilltag">{selectedRole.label}</em>
                  </div>

                  <div className="sandbox-stitch-body">
                    <div className={`sandbox-stitch-welcome${stitchPhase >= 1 ? " visible" : ""}${stitchPhase === 1 ? " is-target" : ""}`}>
                      <strong>{selectedRole.previewTheme.welcome_title}</strong>
                      <p>{selectedRole.previewGreeting}</p>
                    </div>

                    <div className={`sandbox-stitch-block${stitchPhase >= 2 ? " visible" : ""}${stitchPhase === 2 ? " is-target" : ""}`}>
                      <span className="sandbox-stitch-label">
                        {role === "ecommerce" ? "Catalog & product cards" : "Grounded chunks & vector index"}
                      </span>
                      {role === "ecommerce" ? (
                        <div className="sandbox-stitch-product-pair">
                          <div className="sandbox-stitch-mini-card">
                            <div className="sandbox-mini-thumb" />
                            <div className="sandbox-shimmer-line w-70" />
                            <div className="sandbox-shimmer-line w-40" />
                          </div>
                          <div className="sandbox-stitch-mini-card">
                            <div className="sandbox-mini-thumb" />
                            <div className="sandbox-shimmer-line w-70" />
                            <div className="sandbox-shimmer-line w-40" />
                          </div>
                        </div>
                      ) : (
                        <div className="sandbox-stitch-shimmer-card">
                          <div className="sandbox-shimmer-line w-70" />
                          <div className="sandbox-shimmer-line w-90" />
                          <div className="sandbox-shimmer-line w-55" />
                        </div>
                      )}
                    </div>

                    <div className={`sandbox-stitch-prompts${stitchPhase >= 3 ? " visible" : ""}${stitchPhase === 3 ? " is-target" : ""}`}>
                      <span>Starter questions &amp; workflow</span>
                      <div className="sandbox-stitch-prompt-chips">
                        {selectedRole.previewPrompts.slice(0, 3).map((q) => (
                          <b key={q}>{q}</b>
                        ))}
                      </div>
                    </div>
                  </div>

                  <div className={`sandbox-stitch-footer${stitchPhase >= 4 ? " visible" : ""}${stitchPhase === 4 ? " is-target" : ""}`}>
                    <div className="sandbox-stitch-input-mock">
                      <span>{stitchPhase >= 4 ? "Guardrails & citations armed — unlocking chat…" : "Preparing live chat…"}</span>
                      <div>
                        <ArrowRight size={14} />
                      </div>
                    </div>
                  </div>
                </div>
              ) : showLiveChat ? (
                <div className="sandbox-chat-reveal" key={sandbox!.sandbox_id}>
                  <Chat
                    key={sandbox!.sandbox_id}
                    publicKey={sandbox!.sandbox_id}
                    name={sandbox!.bot_name}
                    greeting={sandbox!.widget_config?.greeting || selectedRole.previewGreeting}
                    color={sandbox!.widget_config?.color || accentColor}
                    theme={sandbox!.chat_theme}
                    starterPrompts={sandbox!.starter_questions}
                    personaConfig={sandbox!.widget_config?.persona}
                    customSend={(msg, visitor, convId, onEvent) =>
                      streamSandboxChat(sandbox!.sandbox_id, sandbox!.sandbox_token, msg, visitor, convId, onEvent)
                    }
                    onDone={(meta) => {
                      if (typeof meta?.messages_remaining === "number") {
                        setSandbox((old) => (old ? { ...old, messages_remaining: meta.messages_remaining } : old));
                      }
                    }}
                  />
                </div>
              ) : (
                <div
                  className="sandbox-blueprint-card"
                  style={
                    {
                      "--bp-surface": selectedRole.previewTheme.surface_color || "#ffffff",
                      "--bp-accent": accentColor,
                      "--bp-ink": selectedRole.previewTheme.text_color || "#1f261e",
                      "--bp-muted": selectedRole.previewTheme.muted_color || "#6b7365",
                    } as React.CSSProperties
                  }
                >
                  <div className="sandbox-blueprint-top">
                    <div className="sandbox-blueprint-avatar">{selectedRole.icon}</div>
                    <div>
                      <strong>{previewTitle}</strong>
                      <span>
                        {selectedRole.previewTheme.layout} theme · {selectedRole.label}
                      </span>
                    </div>
                    <em className="sandbox-blueprint-badge">Pre-launch</em>
                  </div>

                  <div className="sandbox-blueprint-section">
                    <small>GREETING PREVIEW</small>
                    <p>&ldquo;{selectedRole.previewGreeting}&rdquo;</p>
                  </div>

                  <div className="sandbox-blueprint-section">
                    <small>STARTER QUESTIONS ({selectedRole.previewPrompts.length})</small>
                    <div className="sandbox-blueprint-prompts">
                      {selectedRole.previewPrompts.map((prompt) => (
                        <span key={prompt}>{prompt}</span>
                      ))}
                    </div>
                  </div>

                  <div className="sandbox-blueprint-section">
                    <small>INCLUDED CAPABILITIES &amp; WORKFLOW</small>
                    <div className="sandbox-blueprint-chips">
                      {selectedRole.highlights.map((chip) => (
                        <span key={chip}>
                          <CheckCircle2 size={12} /> {chip}
                        </span>
                      ))}
                    </div>
                    <div className="sandbox-blueprint-workflow">{selectedRole.workflowSummary}</div>
                  </div>

                  <div className="sandbox-blueprint-foot">
                    <span>
                      {wizardStep === 1
                        ? "Step 1: Confirm your role, then add your link, file, or text"
                        : url.trim() || file?.name || text.trim()
                          ? "Source ready — click Build & launch to assemble your live agent"
                          : "Add your link, file, or sample text on the left and click Launch"}
                    </span>
                    {wizardStep === 1 && (
                      <button type="button" onClick={() => goToStep(2)}>
                        Next step <ArrowRight size={13} />
                      </button>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
