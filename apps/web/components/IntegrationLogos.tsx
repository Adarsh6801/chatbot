import React from "react";

export type IntegrationId = "telegram" | "slack" | "whatsapp";

export const INTEGRATION_META: Record<
  IntegrationId,
  { id: IntegrationId; name: string; color: string; docSlug: string }
> = {
  telegram: {
    id: "telegram",
    name: "Telegram",
    color: "#229ED9",
    docSlug: "connect-telegram-bot",
  },
  slack: {
    id: "slack",
    name: "Slack",
    color: "#4A154B",
    docSlug: "connect-slack-workspace",
  },
  whatsapp: {
    id: "whatsapp",
    name: "WhatsApp",
    color: "#25D366",
    docSlug: "connect-whatsapp-business",
  },
};

export function IntegrationLogo({
  id,
  size = 24,
}: {
  id: string;
  size?: number;
}) {
  if (id === "telegram") {
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 24 24"
        fill="none"
        aria-hidden="true"
      >
        <circle cx="12" cy="12" r="11" fill="#229ED9" />
        <path
          d="M16.95 7.42L14.78 17.65C14.62 18.37 14.19 18.55 13.59 18.21L10.31 15.79L8.73 17.31C8.55 17.49 8.4 17.64 8.06 17.64L8.29 14.3L14.37 8.81C14.63 8.58 14.31 8.45 13.96 8.68L6.45 13.41L3.21 12.4C2.51 12.18 2.5 11.7 3.36 11.36L16.01 6.48C16.6 6.27 17.11 6.62 16.95 7.42Z"
          fill="#FFFFFF"
        />
      </svg>
    );
  }
  if (id === "slack") {
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 24 24"
        fill="none"
        aria-hidden="true"
      >
        <rect width="24" height="24" rx="6" fill="#FFFFFF" />
        <path
          d="M6.4 14.2a1.7 1.7 0 1 1-1.7-1.7h1.7v1.7zm.85 0a1.7 1.7 0 1 1 3.4 0v4.25a1.7 1.7 0 1 1-3.4 0V14.2z"
          fill="#E01E5A"
        />
        <path
          d="M9.8 6.4a1.7 1.7 0 1 1 1.7-1.7v1.7H9.8zm0 .85a1.7 1.7 0 1 1 0 3.4H5.55a1.7 1.7 0 1 1 0-3.4H9.8z"
          fill="#36C5F0"
        />
        <path
          d="M17.6 9.8a1.7 1.7 0 1 1 1.7 1.7h-1.7V9.8zm-.85 0a1.7 1.7 0 1 1-3.4 0V5.55a1.7 1.7 0 1 1 3.4 0V9.8z"
          fill="#2EB67D"
        />
        <path
          d="M14.2 17.6a1.7 1.7 0 1 1-1.7 1.7v-1.7h1.7zm0-.85a1.7 1.7 0 1 1 0-3.4h4.25a1.7 1.7 0 1 1 0 3.4H14.2z"
          fill="#ECB22E"
        />
      </svg>
    );
  }
  if (id === "whatsapp") {
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 24 24"
        fill="none"
        aria-hidden="true"
      >
        <circle cx="12" cy="12" r="11" fill="#25D366" />
        <path
          d="M17.1 14.53c-.27-.14-1.62-.8-1.87-.89-.25-.09-.43-.14-.62.14-.18.27-.71.89-.87 1.07-.16.18-.32.21-.6.07-.27-.14-1.16-.43-2.21-1.36-.82-.73-1.37-1.63-1.53-1.91-.16-.27-.02-.42.12-.56.12-.12.27-.32.41-.48.14-.16.18-.27.27-.46.09-.18.05-.34-.02-.48-.07-.14-.62-1.49-.85-2.04-.22-.53-.45-.46-.62-.47h-.53c-.18 0-.48.07-.73.34-.25.27-.96.94-.96 2.29 0 1.35.98 2.66 1.12 2.84.14.18 1.93 2.95 4.68 4.14.65.28 1.16.45 1.56.57.66.21 1.25.18 1.72.11.53-.08 1.62-.66 1.85-1.3.23-.64.23-1.19.16-1.3-.07-.11-.25-.18-.53-.32z"
          fill="#FFFFFF"
        />
      </svg>
    );
  }
  return null;
}
