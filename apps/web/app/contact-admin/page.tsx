import Link from "next/link";
import { Flame } from "lucide-react";
import ContactAdminForm from "@/components/ContactAdminForm";
import MarketingActions from "@/components/MarketingActions";
import { SiteLogo, SiteName } from "@/components/SiteBranding";
import "../landing.css";
import "../marketing-nav.css";
import "../stitch-landing.css";
import "./contact-admin.css";

export const metadata = {
  title: "Contact Admin · Customize Plan — Sloty",
  description:
    "Request a custom monthly Razorpay subscription tailored with the exact agents, knowledge sources, tokens, channels, and feature access you need.",
};

export default function ContactAdminPage() {
  return (
    <main className="marketing stitch-landing stitch-contact-admin">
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
            <Link href="/about">About</Link>
            <Link href="/docs">Docs</Link>
          </nav>
          <MarketingActions />
        </div>
      </header>

      <section className="contact-hero-band">
        <div className="hero-status-pill">
          <b>CUSTOM SUBSCRIPTION</b>
          <span>Tailored monthly pricing via Razorpay</span>
        </div>
        <h1>
          Request a <em>customized</em> plan
        </h1>
        <p>
          Share your email, phone number, and required limits or feature access. Our admin will configure a custom
          monthly Razorpay plan directly for your account.
        </p>
      </section>

      <section className="contact-band">
        <ContactAdminForm />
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
            <Link href="/contact-admin">Contact admin</Link>
            <Link href="/docs">Docs</Link>
            <Link href="/faqs">FAQs</Link>
            <Link href="/terms">Terms</Link>
            <Link href="/privacy">Privacy</Link>
          </div>
        </div>
      </footer>
    </main>
  );
}
