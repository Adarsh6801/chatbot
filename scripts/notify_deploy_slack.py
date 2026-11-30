"""Post CI/CD deployment lifecycle updates to Slack (#sloty-deploy)."""
from __future__ import annotations

import json
import os
import sys
import urllib.request


def build_deploy_payload(env: dict[str, str]) -> dict:
    webhook = env.get("SLACK_DEPLOY_WEBHOOK_URL", "").strip()
    channel = env.get("SLACK_DEPLOY_CHANNEL", "").strip() or "#sloty-deploy"
    short_sha = (env.get("SHA") or "")[:7] or "unknown"
    branch = env.get("BRANCH") or "master"
    commit_line = (env.get("COMMIT_MSG") or "Manual workflow dispatch").splitlines()[0][:200]
    title = env.get("DEPLOY_TITLE") or "Production deploy update"
    payload: dict = {
        "text": f"{title} ({branch} @ {short_sha})",
        "attachments": [
            {
                "color": env.get("DEPLOY_COLOR") or "#3b82f6",
                "title": title,
                "title_link": env.get("RUN_URL", ""),
                "fields": [
                    {"title": "Repository", "value": env.get("REPO", ""), "short": True},
                    {"title": "Branch", "value": branch, "short": True},
                    {"title": "Commit", "value": f"`{short_sha}` {commit_line}", "short": False},
                    {"title": "Triggered by", "value": env.get("ACTOR", ""), "short": True},
                    {"title": "Status", "value": (env.get("DEPLOY_STATUS") or "unknown").title(), "short": True},
                ],
                "footer": "Sloty · CI/CD",
            }
        ],
    }
    if not webhook:
        payload["channel"] = channel
    return payload


def main() -> int:
    webhook = os.environ.get("SLACK_DEPLOY_WEBHOOK_URL", "").strip()
    token = os.environ.get("SLACK_BOT_TOKEN", "").strip()
    if not webhook and not token:
        print("Slack deploy notification skipped (set SLACK_DEPLOY_WEBHOOK_URL or SLACK_BOT_TOKEN secret).")
        return 0
    payload = build_deploy_payload(dict(os.environ))
    url = webhook or "https://slack.com/api/chat.postMessage"
    headers = {"Content-Type": "application/json"}
    if not webhook:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            print(f"Slack notified ({resp.status})")
    except Exception as exc:
        print(f"Warning: Slack notification failed: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
