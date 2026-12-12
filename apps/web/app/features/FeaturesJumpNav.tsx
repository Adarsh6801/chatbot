"use client";

import { useState } from "react";

const CATEGORIES = [
  { href: "#knowledge", label: "Knowledge & Trust" },
  { href: "#workflows", label: "Flows & Lead Capture" },
  { href: "#testing", label: "Playground & Insights" },
  { href: "#branding", label: "QR, Cards & Storefront UI" },
  { href: "#channels", label: "WhatsApp, Telegram & Slack" },
  { href: "#control", label: "Versions & Workspace" },
];

export default function FeaturesJumpNav() {
  const [active, setActive] = useState("#knowledge");

  return (
    <nav className="features-jump-nav" aria-label="Feature categories">
      {CATEGORIES.map((item) => (
        <a
          key={item.href}
          href={item.href}
          className={active === item.href ? "is-active" : undefined}
          onClick={() => setActive(item.href)}
        >
          {item.label}
        </a>
      ))}
    </nav>
  );
}
