import Link from "next/link";
import { Flame } from "lucide-react";
import MarketingActions from "@/components/MarketingActions";
import PublicPlansGrid from "@/components/PublicPlansGrid";
import { SiteLogo, SiteName } from "@/components/SiteBranding";
import "../landing.css";
import "../marketing-nav.css";

export default function PlansPage() {
  return <main className="marketing"><header className="marketing-nav"><Link href="/" className="marketing-logo"><SiteLogo className="marketing-logo-img" fallback={<span className="marketing-logo-mark"><Flame size={19}/></span>} alt=""/><SiteName period/></Link><nav className="marketing-links"><Link href="/">Home</Link><Link href="/features">Features</Link><Link href="/about">About</Link><Link href="/docs">Docs</Link></nav><MarketingActions /></header><section className="marketing-section"><div className="marketing-inner"><div className="marketing-section-heading"><span className="marketing-kicker">PLANS THAT GROW WITH YOUR WORKSPACE</span><h2>Start free. Upgrade when you’re ready.</h2><p>Try a grounded support agent on the Free plan. Paid plan prices are shown by the configured checkout provider.</p></div><PublicPlansGrid /></div></section><footer className="marketing-footer"><div className="marketing-footer-inner"><span>© {new Date().getFullYear()} <SiteName/></span><div className="marketing-footer-links"><Link href="/features">Features</Link><Link href="/about">About</Link><Link href="/">Home</Link><Link href="/docs">Docs</Link><Link href="/faqs">FAQs</Link><Link href="/terms">Terms</Link><Link href="/privacy">Privacy</Link><Link href="/agents">Workspace</Link></div></div></footer></main>;
}
