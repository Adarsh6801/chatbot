"use client";

import { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Building2,
  Check,
  GraduationCap,
  Layers,
  ShoppingBag,
  Sparkles,
  Store,
  UserRound,
  X,
} from "lucide-react";
import { api, Bot } from "@/lib/api";
import "@/components/persona-features.css";

export type PersonaId = "shop" | "ecommerce" | "product" | "company" | "individual" | "educator";

export const PERSONA_OPTIONS: {
  id: PersonaId;
  title: string;
  subtitle: string;
  outcome: string;
  defaultName: string;
  urlPlaceholder: string;
  icon: React.ReactNode;
}[] = [
  {
    id: "shop",
    title: "Shop Owners",
    subtitle: "Clinics, salons, cafes, gyms & local stores",
    outcome: "Printable QR poster + WhatsApp/Call handoff + booking",
    defaultName: "My Shop Concierge",
    urlPlaceholder: "https://yourshop.com (optional)",
    icon: <Store size={16} />,
  },
  {
    id: "ecommerce",
    title: "E-commerce Owners",
    subtitle: "D2C brands, online stores & catalog sellers",
    outcome: "Proactive welcome bubble + product cards + order lookup",
    defaultName: "Store Shopping Assistant",
    urlPlaceholder: "https://yourstore.com/faq (optional)",
    icon: <ShoppingBag size={16} />,
  },
  {
    id: "product",
    title: "Product Owners",
    subtitle: "SaaS founders, PMs & developer tools",
    outcome: "Cited docs + OpenAPI importer + page-aware widget",
    defaultName: "Product Docs Specialist",
    urlPlaceholder: "https://docs.yourproduct.com (optional)",
    icon: <Layers size={16} />,
  },
  {
    id: "company",
    title: "Company Owners",
    subtitle: "Agencies, consulting, real estate & B2B teams",
    outcome: "Lead qualifier workflow + Lead Inbox + ROI digest",
    defaultName: "Company Concierge",
    urlPlaceholder: "https://yourcompany.com (optional)",
    icon: <Building2 size={16} />,
  },
  {
    id: "individual",
    title: "Individuals",
    subtitle: "Job seekers, freelancers, creators & students",
    outcome: "\"Ask My Resume\" portfolio card + shareable bio link",
    defaultName: "My Portfolio Assistant",
    urlPlaceholder: "https://yourportfolio.dev (optional)",
    icon: <UserRound size={16} />,
  },
  {
    id: "educator",
    title: "Educators & Coaches",
    subtitle: "Teachers, coaching centers, bootcamps & trainers",
    outcome: "Study Coach & Quiz workflow + syllabus tutoring",
    defaultName: "Course Study Tutor",
    urlPlaceholder: "https://yourcourse.com/syllabus (optional)",
    icon: <GraduationCap size={16} />,
  },
];

function PersonaCardsGrid({
  selected,
  onSelect,
}: {
  selected: PersonaId;
  onSelect: (id: PersonaId) => void;
}) {
  return (
    <div className="persona-grid" role="radiogroup" aria-label="Choose your persona">
      {PERSONA_OPTIONS.map((item) => {
        const isSelected = selected === item.id;
        return (
          <button
            key={item.id}
            type="button"
            role="radio"
            aria-checked={isSelected}
            className={`persona-card${isSelected ? " selected" : ""}`}
            onClick={() => onSelect(item.id)}
          >
            <div className="persona-card-top">
              <span className="persona-card-icon">{item.icon}</span>
              <span className="persona-card-check" aria-hidden="true">
                <Check size={12} strokeWidth={3} />
              </span>
            </div>
            <div className="persona-card-copy">
              <strong>{item.title}</strong>
              <small>{item.subtitle}</small>
            </div>
            <div className="persona-outcome">{item.outcome}</div>
          </button>
        );
      })}
    </div>
  );
}

export function PersonaOnboardingPanel({
  onCreated,
  busy,
  setBusy,
  onError,
  onBlankModal,
}: {
  onCreated: (bot: Bot) => Promise<void>;
  busy: boolean;
  setBusy: (value: boolean) => void;
  onError: (message: string) => void;
  onBlankModal?: () => void;
}) {
  const [selected, setSelected] = useState<PersonaId>("shop");
  const [name, setName] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const active = PERSONA_OPTIONS.find((p) => p.id === selected) || PERSONA_OPTIONS[0];

  async function launchPersona(e: React.FormEvent) {
    e.preventDefault();
    onError("");
    setBusy(true);
    try {
      const bot = await api<Bot>("/bots/from-persona", {
        method: "POST",
        body: JSON.stringify({
          persona_id: selected,
          name: name.trim() || undefined,
          source_url: sourceUrl.trim() || undefined,
        }),
      });
      await onCreated(bot);
    } catch (err) {
      onError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="persona-onboarding-panel" aria-label="Role-based agent onboarding">
      <div className="persona-onboarding-head">
        <div>
          <span className="eyebrow">60-SECOND LAUNCHPAD</span>
          <h2>What are you building today?</h2>
          <p>
            Pick your role to pre-load a tailored knowledge template, chat theme, starter workflow,
            and 3 suggested prompts.
          </p>
        </div>
        {onBlankModal && (
          <button type="button" className="secondary" onClick={onBlankModal}>
            Start from blank agent
          </button>
        )}
      </div>

      <PersonaCardsGrid selected={selected} onSelect={setSelected} />

      <form className="persona-provision-bar" onSubmit={launchPersona}>
        <label>
          Agent name (optional)
          <input
            value={name}
            maxLength={80}
            placeholder={active.defaultName}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <label>
          Website URL to import (optional)
          <input
            type="url"
            value={sourceUrl}
            placeholder={active.urlPlaceholder}
            onChange={(e) => setSourceUrl(e.target.value)}
          />
        </label>
        <button className="primary" type="submit" disabled={busy}>
          <Sparkles size={15} /> {busy ? "Preparing workspace…" : `Launch ${active.title} Agent`} <ArrowRight size={15} />
        </button>
      </form>
    </section>
  );
}

export function CreateAgentModal({
  onClose,
  onCreated,
  onCreatedBlank,
  busy,
  setBusy,
  onError,
}: {
  onClose: () => void;
  onCreated: (bot: Bot) => Promise<void>;
  onCreatedBlank: (bot: Bot) => Promise<void>;
  busy: boolean;
  setBusy: (value: boolean) => void;
  onError: (message: string) => void;
}) {
  const [mode, setMode] = useState<"persona" | "blank">("persona");
  const [selected, setSelected] = useState<PersonaId>("shop");
  const [name, setName] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [blankName, setBlankName] = useState("");
  const [blankDescription, setBlankDescription] = useState("");

  const active = PERSONA_OPTIONS.find((p) => p.id === selected) || PERSONA_OPTIONS[0];

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !busy) onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [busy, onClose]);

  async function launchPersona(e: React.FormEvent) {
    e.preventDefault();
    onError("");
    setBusy(true);
    try {
      const bot = await api<Bot>("/bots/from-persona", {
        method: "POST",
        body: JSON.stringify({
          persona_id: selected,
          name: name.trim() || undefined,
          source_url: sourceUrl.trim() || undefined,
        }),
      });
      await onCreated(bot);
      onClose();
    } catch (err) {
      onError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function submitBlank(e: React.FormEvent) {
    e.preventDefault();
    onError("");
    setBusy(true);
    try {
      const bot = await api<Bot>("/bots", {
        method: "POST",
        body: JSON.stringify({ name: blankName, description: blankDescription }),
      });
      await onCreatedBlank(bot);
      onClose();
    } catch (err) {
      onError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" onClick={() => !busy && onClose()}>
      <div
        className={`persona-modal${mode === "blank" ? " is-blank" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label={mode === "persona" ? "Create agent from blueprint" : "Create blank agent"}
        onClick={(e) => e.stopPropagation()}
      >
        <header className="persona-modal-header">
          <div className="persona-modal-title">
            <span className="eyebrow">{mode === "persona" ? "60-SECOND LAUNCHPAD" : "CUSTOM AGENT"}</span>
            <h2>{mode === "persona" ? "What are you building today?" : "Create a blank agent"}</h2>
            <p>
              {mode === "persona"
                ? "Pick a role to pre-load starter knowledge, chat theme, workflow, and 3 prompts."
                : "Start with a clean slate and add your own sources and workflow."}
            </p>
          </div>
          <div className="persona-modal-header-actions">
            {mode === "persona" ? (
              <button type="button" className="secondary" onClick={() => setMode("blank")}>
                Start from blank agent
              </button>
            ) : (
              <button type="button" className="secondary" onClick={() => setMode("persona")}>
                <ArrowLeft size={14} /> Role blueprints
              </button>
            )}
            <button className="icon-button" type="button" onClick={onClose} disabled={busy} aria-label="Close">
              <X size={19} />
            </button>
          </div>
        </header>

        {mode === "persona" ? (
          <>
            <div className="persona-modal-body">
              <PersonaCardsGrid selected={selected} onSelect={setSelected} />
            </div>
            <footer className="persona-modal-footer">
              <form className="persona-provision-bar" onSubmit={launchPersona}>
                <label>
                  Agent name (optional)
                  <input
                    value={name}
                    maxLength={80}
                    placeholder={active.defaultName}
                    onChange={(e) => setName(e.target.value)}
                  />
                </label>
                <label>
                  Website URL to import (optional)
                  <input
                    type="url"
                    value={sourceUrl}
                    placeholder={active.urlPlaceholder}
                    onChange={(e) => setSourceUrl(e.target.value)}
                  />
                </label>
                <button className="primary" type="submit" disabled={busy}>
                  <Sparkles size={15} /> {busy ? "Preparing…" : `Launch ${active.title} Agent`} <ArrowRight size={15} />
                </button>
              </form>
            </footer>
          </>
        ) : (
          <form className="persona-blank-form" onSubmit={submitBlank}>
            <label>
              Agent name
              <input
                required
                maxLength={80}
                autoFocus
                placeholder="e.g. Acme support"
                value={blankName}
                onChange={(e) => setBlankName(e.target.value)}
              />
            </label>
            <label>
              Description
              <textarea
                rows={3}
                maxLength={500}
                placeholder="What will your agent help people with?"
                value={blankDescription}
                onChange={(e) => setBlankDescription(e.target.value)}
              />
            </label>
            <div className="persona-blank-actions">
              <button type="button" className="secondary" onClick={() => setMode("persona")}>
                <ArrowLeft size={14} /> Back to blueprints
              </button>
              <button className="primary" disabled={busy}>
                {busy ? "Creating…" : "Create agent"} <ArrowRight size={16} />
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
