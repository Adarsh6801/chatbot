"use client";

import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { API } from "@/lib/api";

export type BrandDisplayMode = "both" | "image" | "text";
type Branding = { name: string; logoUrl: string; brandDisplay: BrandDisplayMode; ready: boolean };
const STORAGE_KEY = "af_site_branding_v1";
const defaults: Branding = { name: "Sloty", logoUrl: "", brandDisplay: "both", ready: false };
const BrandingContext = createContext<Branding>(defaults);
const useIsomorphicLayoutEffect = typeof window !== "undefined" ? useLayoutEffect : useEffect;

export function SiteBrandingProvider({ children }: { children: ReactNode }) {
  const [branding, setBranding] = useState<Branding>(defaults);
  const originalTitle = useRef("");

  useIsomorphicLayoutEffect(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      const cached = JSON.parse(raw);
      if (cached && typeof cached.name === "string") {
        const mode: BrandDisplayMode =
          cached.brandDisplay === "image" || cached.brandDisplay === "text" ? cached.brandDisplay : "both";
        setBranding({
          name: cached.name || defaults.name,
          logoUrl: typeof cached.logoUrl === "string" ? cached.logoUrl : "",
          brandDisplay: mode,
          ready: true,
        });
      }
    } catch {
      // Ignore storage read errors
    }
  }, []);

  const loadBranding = useCallback(() => {
    fetch(`${API}/api/v1/public/site-settings`, { credentials: "omit", cache: "no-store" })
      .then((response) => (response.ok ? response.json() : Promise.reject()))
      .then((data) => {
        const mode: BrandDisplayMode =
          data.brand_display === "image" || data.brand_display === "text" ? data.brand_display : "both";
        const nextName = data.name && data.name !== "AgentForge" ? data.name : data.name || defaults.name;
        const nextLogo = data.logo_url || "";
        const nextState: Branding = {
          name: nextName,
          logoUrl: nextLogo,
          brandDisplay: mode,
          ready: true,
        };
        setBranding(nextState);
        try {
          localStorage.setItem(
            STORAGE_KEY,
            JSON.stringify({ name: nextName, logoUrl: nextLogo, brandDisplay: mode })
          );
        } catch {
          // Ignore storage quota errors
        }
      })
      .catch(() => {
        setBranding((old) => (old.ready ? old : { ...old, ready: true }));
      });
  }, []);

  useEffect(() => {
    originalTitle.current = document.title;
    loadBranding();
    const onFocus = () => loadBranding();
    const onVisibility = () => {
      if (document.visibilityState === "visible") loadBranding();
    };
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [loadBranding]);

  useEffect(() => {
    if (originalTitle.current && branding.ready) {
      document.title = originalTitle.current
        .replaceAll("AgentForge", branding.name)
        .replaceAll("Sloty", branding.name);
    }
  }, [branding.name, branding.ready]);

  return <BrandingContext.Provider value={branding}>{children}</BrandingContext.Provider>;
}

export function useSiteBranding() {
  return useContext(BrandingContext);
}

export function SiteLogo({ fallback, className = "", alt = "" }: { fallback: ReactNode; className?: string; alt?: string }) {
  const { name, logoUrl, brandDisplay, ready } = useSiteBranding();
  const [failedUrl, setFailedUrl] = useState("");
  if (brandDisplay === "text") return null;
  if (!ready) return <span className="site-brand-skeleton" aria-hidden="true" />;
  if (!logoUrl || failedUrl === logoUrl) return <>{fallback}</>;
  const modeClass = brandDisplay === "image" ? " brand-mode-image" : "";
  return (
    <img
      className={`${className}${modeClass}`.trim()}
      src={logoUrl}
      alt={alt || name}
      fetchPriority="high"
      decoding="async"
      onError={() => setFailedUrl(logoUrl)}
    />
  );
}

export function SiteName({ period = false }: { period?: boolean }) {
  const { name, logoUrl, brandDisplay, ready } = useSiteBranding();
  if (!ready && period) return null;
  if (brandDisplay === "image" && logoUrl) return null;
  return <>{name}{period && <span className="marketing-logo-period">.</span>}</>;
}
