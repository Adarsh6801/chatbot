"""Non-blocking Slack notifications for Sloty support, product events, and deploys."""
from __future__ import annotations

import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx

logger = logging.getLogger("agentforge.slack")

_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix="sloty-slack")

_TARGET_ENV = {
    "support": ("SLACK_SUPPORT_WEBHOOK_URL", "SLACK_SUPPORT_CHANNEL", "#sloty-support"),
    "events": ("SLACK_EVENTS_WEBHOOK_URL", "SLACK_EVENTS_CHANNEL", "#sloty-events"),
    "deploy": ("SLACK_DEPLOY_WEBHOOK_URL", "SLACK_DEPLOY_CHANNEL", "#sloty-deploy"),
}


def _mrkdwn_escape(value: Any) -> str:
    text = str(value or "")
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _truncate(value: Any, limit: int = 600) -> str:
    text = str(value or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def _resolve_destination(target: str) -> tuple[str, str, dict[str, str]] | None:
    webhook_var, channel_var, default_channel = _TARGET_ENV.get(
        target, ("SLACK_EVENTS_WEBHOOK_URL", "SLACK_EVENTS_CHANNEL", "#sloty-events")
    )
    webhook_url = os.getenv(webhook_var, "").strip()
    if webhook_url:
        return ("webhook", webhook_url, {})
    bot_token = os.getenv("SLACK_BOT_TOKEN", "").strip()
    if bot_token:
        channel = os.getenv(channel_var, "").strip() or default_channel
        return ("bot", channel, {"Authorization": f"Bearer {bot_token}"})
    return None


def _build_payload(
    *,
    summary: str,
    title: str,
    color: str = "#bf5b00",
    fields: list[tuple[str, Any, bool]] | None = None,
    body: str = "",
    title_link: str = "",
    channel: str = "",
) -> dict[str, Any]:
    env_name = "production" if os.getenv("APP_ENV", "").strip().lower() == "production" else "development"
    attachment: dict[str, Any] = {
        "color": color,
        "title": _truncate(title, 200),
        "fallback": _truncate(summary, 300),
        "mrkdwn_in": ["text", "fields"],
        "footer": f"Sloty · {env_name}",
        "ts": int(time.time()),
    }
    if title_link:
        attachment["title_link"] = title_link
    if body:
        attachment["text"] = _mrkdwn_escape(_truncate(body, 700))
    if fields:
        attachment["fields"] = [
            {
                "title": _truncate(label, 80),
                "value": _mrkdwn_escape(_truncate(val, 300)) or "—",
                "short": short,
            }
            for label, val, short in fields[:10]
            if val is not None and str(val).strip() != ""
        ]
    payload: dict[str, Any] = {
        "text": _truncate(summary, 300),
        "attachments": [attachment],
    }
    if channel:
        payload["channel"] = channel
    return payload


def _post_slack(destination: tuple[str, str, dict[str, str]], payload: dict[str, Any]) -> bool:
    mode, target_val, extra_headers = destination
    url = target_val if mode == "webhook" else "https://slack.com/api/chat.postMessage"
    try:
        response = httpx.post(url, json=payload, headers=extra_headers, timeout=5.0)
        if response.status_code >= 400:
            logger.warning("Slack notification returned HTTP %s: %s", response.status_code, response.text[:200])
            return False
        if mode == "bot":
            data = response.json()
            if not data.get("ok"):
                logger.warning("Slack API error: %s", data.get("error", "unknown"))
                return False
        return True
    except Exception as exc:
        logger.warning("Slack notification failed: %s", exc)
        return False


def send_slack_message(
    target: str,
    *,
    summary: str,
    title: str,
    color: str = "#bf5b00",
    fields: list[tuple[str, Any, bool]] | None = None,
    body: str = "",
    title_link: str = "",
    sync: bool = False,
) -> bool:
    destination = _resolve_destination(target)
    if not destination:
        return False
    channel = destination[1] if destination[0] == "bot" else ""
    payload = _build_payload(
        summary=summary,
        title=title,
        color=color,
        fields=fields,
        body=body,
        title_link=title_link,
        channel=channel,
    )
    if sync:
        return _post_slack(destination, payload)
    try:
        _EXECUTOR.submit(_post_slack, destination, payload)
        return True
    except Exception as exc:
        logger.warning("Could not schedule Slack notification: %s", exc)
        return False


def _admin_url() -> str:
    return os.getenv("ADMIN_WEB_ORIGIN", "").strip().rstrip("/")


def _user_label(name: str | None, email: str | None) -> str:
    clean_name = (name or "").strip()
    clean_email = (email or "").strip()
    if clean_name and clean_email:
        return f"{clean_name} ({clean_email})"
    return clean_email or clean_name or "Unknown user"


def _format_amount(amount: int | None, currency: str | None) -> str:
    if amount is None:
        return ""
    cur = (currency or "INR").upper()
    zero_decimal = {"JPY", "KRW", "VND"}
    if cur in zero_decimal:
        return f"{cur} {amount:,}"
    return f"{cur} {amount / 100:,.2f}"


def notify_support_ticket_created(
    *,
    ticket_id: str,
    subject: str,
    message: str,
    user_name: str,
    user_email: str,
    user_plan: str,
) -> bool:
    short_id = ticket_id[:8].upper()
    return send_slack_message(
        "support",
        summary=f"New support ticket #{short_id}: {subject} — {_user_label(user_name, user_email)}",
        title=f"New Support Ticket · #{short_id}",
        color="#bf5b00",
        title_link=_admin_url(),
        fields=[
            ("Subject", subject, False),
            ("User", _user_label(user_name, user_email), True),
            ("Plan", (user_plan or "free").title(), True),
            ("Status", "Open", True),
            ("Ticket ID", ticket_id, True),
        ],
        body=message,
    )


def notify_support_ticket_reply(
    *,
    ticket_id: str,
    subject: str,
    message: str,
    user_name: str,
    user_email: str,
) -> bool:
    short_id = ticket_id[:8].upper()
    return send_slack_message(
        "support",
        summary=f"Support ticket reply #{short_id}: {subject} — {_user_label(user_name, user_email)}",
        title=f"Support Ticket Reply · #{short_id}",
        color="#d97706",
        title_link=_admin_url(),
        fields=[
            ("Subject", subject, False),
            ("From", _user_label(user_name, user_email), True),
            ("Ticket ID", ticket_id, True),
        ],
        body=message,
    )


def notify_user_registered(
    *,
    user_id: str,
    name: str,
    email: str,
    method: str,
    plan: str = "free",
) -> bool:
    return send_slack_message(
        "events",
        summary=f"New user signed up: {_user_label(name, email)} via {method}",
        title="New User Registered",
        color="#22c55e",
        title_link=_admin_url(),
        fields=[
            ("Name", name, True),
            ("Email", email, True),
            ("Method", method, True),
            ("Plan", (plan or "free").title(), True),
            ("User ID", user_id, False),
        ],
    )


def notify_user_login(
    *,
    user_id: str,
    name: str,
    email: str,
    method: str,
    plan: str = "free",
    is_admin: bool = False,
) -> bool:
    label = "Admin Logged In" if is_admin else "User Logged In"
    return send_slack_message(
        "events",
        summary=f"{label}: {_user_label(name, email)} via {method}",
        title=label,
        color="#3b82f6",
        title_link=_admin_url(),
        fields=[
            ("Name", name, True),
            ("Email", email, True),
            ("Method", method, True),
            ("Plan", (plan or "free").title(), True),
            ("User ID", user_id, False),
        ],
    )


def notify_agent_created(
    *,
    bot_id: str,
    bot_name: str,
    bot_slug: str,
    owner_name: str,
    owner_email: str,
    owner_plan: str,
) -> bool:
    return send_slack_message(
        "events",
        summary=f"New agent created: {bot_name} by {_user_label(owner_name, owner_email)}",
        title="Agent Created",
        color="#71913c",
        title_link=_admin_url(),
        fields=[
            ("Agent", bot_name, True),
            ("Slug", bot_slug, True),
            ("Owner", _user_label(owner_name, owner_email), True),
            ("Plan", (owner_plan or "free").title(), True),
            ("Agent ID", bot_id, False),
        ],
    )


def notify_subscription_event(
    *,
    event_kind: str,
    user_id: str,
    user_name: str,
    user_email: str,
    plan: str,
    provider: str,
    amount: int | None = None,
    currency: str | None = None,
    extra: dict[str, Any] | None = None,
) -> bool:
    lower_kind = event_kind.lower()
    if "cancel" in lower_kind or "ended" in lower_kind or "halt" in lower_kind:
        color = "#ef4444" if "ended" in lower_kind or "cancelled" in lower_kind else "#f59e0b"
    else:
        color = "#10b981"
    fields: list[tuple[str, Any, bool]] = [
        ("Event", event_kind, True),
        ("Plan", (plan or "free").title(), True),
        ("Provider", provider.title() if provider else "—", True),
        ("User", _user_label(user_name, user_email), True),
    ]
    formatted_amount = _format_amount(amount, currency)
    if formatted_amount:
        fields.append(("Amount", formatted_amount, True))
    if extra:
        for k, v in extra.items():
            fields.append((k, v, True))
    fields.append(("User ID", user_id, False))
    return send_slack_message(
        "events",
        summary=f"{event_kind}: {_user_label(user_name, user_email)} ({(plan or 'free').title()} · {provider})",
        title=event_kind,
        color=color,
        title_link=_admin_url(),
        fields=fields,
    )


def notify_custom_plan_request(
    *,
    request_id: str,
    name: str,
    email: str,
    phone: str,
    company: str = "",
    message: str = "",
    source: str = "plans_page",
) -> bool:
    short_id = request_id[:8].upper()
    return send_slack_message(
        "support",
        summary=f"Custom plan request #{short_id} from {_user_label(name, email)} ({phone})",
        title=f"Custom Plan Request · #{short_id}",
        color="#3a692c",
        title_link=_admin_url(),
        fields=[
            ("Requester", _user_label(name, email), True),
            ("Phone", phone, True),
            ("Company", company or "—", True),
            ("Source", source, True),
        ],
        body=message or "No extra notes provided.",
    )
