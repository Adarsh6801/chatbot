"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  BookOpen,
  Check,
  Copy,
  ExternalLink,
  Lock,
  Play,
  Power,
  RefreshCw,
  Trash2,
} from "lucide-react";
import { api, Bot } from "@/lib/api";
import { IntegrationLogo } from "@/components/IntegrationLogos";
import "./channels.css";

type CatalogItem = {
  id: string;
  name: string;
  tagline: string;
  doc_slug: string;
  available: boolean;
  phase?: string;
  allowed_by_plan: boolean;
};

type Connection = {
  id: string;
  bot_id: string;
  channel: string;
  status: string;
  external_account_id: string;
  display_name: string;
  webhook_url: string;
  config: Record<string, any>;
  last_error?: string | null;
  last_event_at?: string | null;
};

export default function ChannelsPanel({
  bot,
  notify,
  onUpgrade,
}: {
  bot: Bot;
  notify: (msg: string) => void;
  onUpgrade: () => void;
}) {
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [plan, setPlan] = useState("free");
  const [slackOAuthEnabled, setSlackOAuthEnabled] = useState(false);
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [connections, setConnections] = useState<Connection[]>([]);

  const [tgToken, setTgToken] = useState("");
  const [tgBaseUrl, setTgBaseUrl] = useState("");
  const [tgAlertChat, setTgAlertChat] = useState("");
  const [tgNotifyLeads, setTgNotifyLeads] = useState(true);
  const [tgNotifyFlags, setTgNotifyFlags] = useState(true);

  const [slackToken, setSlackToken] = useState("");
  const [slackSecret, setSlackSecret] = useState("");
  const [slackAlertChannel, setSlackAlertChannel] = useState("");
  const [slackNotifyLeads, setSlackNotifyLeads] = useState(true);
  const [slackNotifyFlags, setSlackNotifyFlags] = useState(true);
  const [slackReplyChannels, setSlackReplyChannels] = useState(true);

  const [testResults, setTestResults] = useState<Record<string, string>>({});

  const loadChannels = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api<any>(`/bots/${bot.id}/channels`);
      setPlan(data.plan || "free");
      setSlackOAuthEnabled(Boolean(data.slack_oauth_enabled));
      setCatalog(Array.isArray(data.integration_catalog) ? data.integration_catalog : []);
      const conns: Connection[] = Array.isArray(data.connections) ? data.connections : [];
      setConnections(conns);
      const tg = conns.find((c) => c.channel === "telegram");
      if (tg) {
        setTgBaseUrl(String(tg.config?.public_base_url || ""));
        setTgAlertChat(String(tg.config?.alert_chat_id || ""));
        setTgNotifyLeads(tg.config?.notify_leads !== false);
        setTgNotifyFlags(tg.config?.notify_flags !== false);
      }
      const sl = conns.find((c) => c.channel === "slack");
      if (sl) {
        setSlackAlertChannel(String(sl.config?.alert_channel || ""));
        setSlackNotifyLeads(sl.config?.notify_leads !== false);
        setSlackNotifyFlags(sl.config?.notify_flags !== false);
        setSlackReplyChannels(sl.config?.reply_in_channels !== false);
      }
      setError("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, [bot.id]);

  useEffect(() => {
    void loadChannels();
  }, [loadChannels]);

  async function runAction(fn: () => Promise<void>, successMessage?: string) {
    setBusy(true);
    setError("");
    try {
      await fn();
      await loadChannels();
      if (successMessage) notify(successMessage);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function copyValue(value: string, label: string) {
    navigator.clipboard
      .writeText(value)
      .then(() => notify(`${label} copied.`))
      .catch(() => notify(`Copy ${label} manually.`));
  }

  const tgConn = connections.find((c) => c.channel === "telegram");
  const slackConn = connections.find((c) => c.channel === "slack");

  return (
    <section className="panel channels-panel" data-tour="channels-panel">
      <div className="channels-header">
        <div>
          <span className="eyebrow">CHANNELS & CONNECTED APPS</span>
          <h2>Connect Telegram, Slack & messaging apps</h2>
          <p>
            Turn on 2-way AI conversations, unified inbox takeover, and instant lead/gap alerts. App access follows your{" "}
            <strong className="channels-plan-pill">{plan}</strong> subscription plan.
          </p>
        </div>
        <button type="button" className="secondary" disabled={loading || busy} onClick={() => void loadChannels()}>
          <RefreshCw size={14} /> Refresh
        </button>
      </div>

      {error && (
        <div className="channels-error" role="alert">
          <AlertCircle size={16} />
          <span>{error}</span>
        </div>
      )}

      {loading && !catalog.length ? (
        <p className="channels-loading">Loading available integrations…</p>
      ) : (
        <div className="channels-grid">
          {catalog.map((item) => {
            const conn = connections.find((c) => c.channel === item.id);
            const locked = !item.allowed_by_plan;
            const isConnected = conn && conn.status === "connected";
            const isDisabled = conn && conn.status === "disabled";

            return (
              <article
                className={`channel-card${locked ? " is-locked" : ""}${isConnected ? " is-connected" : ""}`}
                key={item.id}
              >
                <div className="channel-card-top">
                  <div className="channel-identity">
                    <div className="channel-logo-wrap">
                      <IntegrationLogo id={item.id} size={30} />
                    </div>
                    <div>
                      <div className="channel-title-row">
                        <h3>{item.name}</h3>
                        {!item.available ? (
                          <span className="channel-badge is-soon">Next phase</span>
                        ) : locked ? (
                          <span className="channel-badge is-locked">
                            <Lock size={11} /> Subscription required
                          </span>
                        ) : isConnected ? (
                          <span className="channel-badge is-live">Connected</span>
                        ) : isDisabled ? (
                          <span className="channel-badge is-paused">Paused</span>
                        ) : (
                          <span className="channel-badge is-ready">Included in plan</span>
                        )}
                      </div>
                      <p>{item.tagline}</p>
                    </div>
                  </div>
                  <Link className="channel-doc-link" href={`/docs/${item.doc_slug}`} target="_blank">
                    <BookOpen size={13} /> Setup guide <ExternalLink size={12} />
                  </Link>
                </div>

                {!item.available ? (
                  <div className="channel-lock-box">
                    <p>
                      {locked
                        ? `WhatsApp Business is not enabled on your ${plan} plan yet. Upgrade to a plan with WhatsApp enabled or review the preparation guide.`
                        : "Your plan already unlocks WhatsApp Business. Cloud API connection rolls out next right after Telegram and Slack."}
                    </p>
                    <div className="channel-actions-row">
                      {locked && (
                        <button type="button" className="secondary" onClick={onUpgrade}>
                          View plans
                        </button>
                      )}
                      <Link className="secondary" href={`/docs/${item.doc_slug}`} target="_blank">
                        Read Meta Cloud guide
                      </Link>
                    </div>
                  </div>
                ) : locked ? (
                  <div className="channel-lock-box">
                    <p>
                      Only subscribed users on plans with <strong>{item.name}</strong> enabled can connect this integration.
                    </p>
                    <button type="button" className="primary" onClick={onUpgrade}>
                      Upgrade plan to unlock {item.name}
                    </button>
                  </div>
                ) : item.id === "telegram" ? (
                  <div className="channel-body">
                    {tgConn ? (
                      <div className="channel-connected-box">
                        <div className="channel-meta-row">
                          <div>
                            <strong>{tgConn.display_name}</strong>
                            <small>
                              Webhook:{" "}
                              {tgConn.config?.webhook_registered
                                ? "Active on Telegram"
                                : "Needs HTTPS public URL"}
                            </small>
                          </div>
                          <div className="channel-actions-row">
                            <button
                              type="button"
                              className="secondary"
                              disabled={busy}
                              onClick={() =>
                                void runAction(
                                  () =>
                                    api(`/bots/${bot.id}/channels/${tgConn.id}`, {
                                      method: "PATCH",
                                      body: JSON.stringify({ enabled: tgConn.status !== "connected" }),
                                    }),
                                  tgConn.status === "connected" ? "Telegram paused." : "Telegram resumed.",
                                )
                              }
                            >
                              <Power size={13} /> {tgConn.status === "connected" ? "Pause" : "Resume"}
                            </button>
                            <button
                              type="button"
                              className="secondary"
                              disabled={busy}
                              onClick={() =>
                                void runAction(
                                  () => api(`/bots/${bot.id}/channels/${tgConn.id}`, { method: "DELETE" }),
                                  "Telegram disconnected.",
                                )
                              }
                            >
                              <Trash2 size={13} /> Disconnect
                            </button>
                          </div>
                        </div>

                        {tgConn.webhook_url && (
                          <div className="channel-copy-row">
                            <code>{tgConn.webhook_url}</code>
                            <button type="button" className="secondary" onClick={() => copyValue(tgConn.webhook_url, "Telegram webhook URL")}>
                              <Copy size={13} /> Copy
                            </button>
                          </div>
                        )}
                        {tgConn.last_error && <p className="channel-hint-warn">{tgConn.last_error}</p>}

                        <div className="channel-form-grid">
                          <label>
                            Public HTTPS Webhook Base URL *(for live Telegram on localhost)*
                            <input
                              placeholder="https://your-tunnel.ngrok-free.app"
                              value={tgBaseUrl}
                              onChange={(e) => setTgBaseUrl(e.target.value)}
                            />
                          </label>
                          <label>
                            Alert Chat ID *(optional — for Lead & Flag notifications)*
                            <input
                              placeholder="e.g. 123456789 or -100..."
                              value={tgAlertChat}
                              onChange={(e) => setTgAlertChat(e.target.value)}
                            />
                          </label>
                        </div>
                        <div className="channel-check-row">
                          <label>
                            <input type="checkbox" checked={tgNotifyLeads} onChange={(e) => setTgNotifyLeads(e.target.checked)} />
                            Send new leads to alert chat
                          </label>
                          <label>
                            <input type="checkbox" checked={tgNotifyFlags} onChange={(e) => setTgNotifyFlags(e.target.checked)} />
                            Send unanswered questions to alert chat
                          </label>
                        </div>
                        <div className="channel-actions-row">
                          <button
                            type="button"
                            className="secondary"
                            disabled={busy}
                            onClick={() =>
                              void runAction(
                                () =>
                                  api(`/bots/${bot.id}/channels/${tgConn.id}`, {
                                    method: "PATCH",
                                    body: JSON.stringify({
                                      alert_chat_id: tgAlertChat,
                                      notify_leads: tgNotifyLeads,
                                      notify_flags: tgNotifyFlags,
                                    }),
                                  }),
                                "Telegram alert settings saved.",
                              )
                            }
                          >
                            <Check size={13} /> Save alert settings
                          </button>
                          <button
                            type="button"
                            className="secondary"
                            disabled={busy}
                            onClick={() =>
                              void runAction(
                                () =>
                                  api(`/bots/${bot.id}/channels/telegram/sync`, {
                                    method: "POST",
                                    body: JSON.stringify({ public_base_url: tgBaseUrl }),
                                  }),
                                "Telegram webhook synced.",
                              )
                            }
                          >
                            <RefreshCw size={13} /> Sync webhook
                          </button>
                          <button
                            type="button"
                            className="primary"
                            disabled={busy}
                            onClick={() =>
                              void runAction(async () => {
                                const res = await api<any>(`/bots/${bot.id}/channels/${tgConn.id}/test`, {
                                  method: "POST",
                                  body: JSON.stringify({ message: "What can you help me with?" }),
                                });
                                setTestResults((prev) => ({ ...prev, telegram: res.answer || "Test completed." }));
                              }, "Telegram turn test completed.")
                            }
                          >
                            <Play size={13} /> Test bot reply
                          </button>
                        </div>
                        {testResults.telegram && (
                          <div className="channel-test-output">
                            <strong>Test response:</strong> {testResults.telegram}
                          </div>
                        )}
                      </div>
                    ) : (
                      <form
                        className="channel-form"
                        onSubmit={(e) => {
                          e.preventDefault();
                          void runAction(
                            () =>
                              api(`/bots/${bot.id}/channels/telegram`, {
                                method: "POST",
                                body: JSON.stringify({
                                  bot_token: tgToken,
                                  public_base_url: tgBaseUrl,
                                  alert_chat_id: tgAlertChat,
                                  notify_leads: tgNotifyLeads,
                                  notify_flags: tgNotifyFlags,
                                }),
                              }).then(() => setTgToken("")),
                            "Telegram bot connected.",
                          );
                        }}
                      >
                        <label>
                          Telegram Bot Token *(from @BotFather)*
                          <input
                            required
                            type="password"
                            placeholder="123456789:AAH..."
                            value={tgToken}
                            onChange={(e) => setTgToken(e.target.value)}
                          />
                        </label>
                        <div className="channel-form-grid">
                          <label>
                            Public HTTPS Webhook Base URL *(optional)*
                            <input
                              placeholder="https://your-tunnel.ngrok-free.app"
                              value={tgBaseUrl}
                              onChange={(e) => setTgBaseUrl(e.target.value)}
                            />
                          </label>
                          <label>
                            Alert Chat ID *(optional)*
                            <input
                              placeholder="e.g. 123456789"
                              value={tgAlertChat}
                              onChange={(e) => setTgAlertChat(e.target.value)}
                            />
                          </label>
                        </div>
                        <button type="submit" className="primary" disabled={busy || !tgToken.trim()}>
                          Connect Telegram Bot
                        </button>
                      </form>
                    )}
                  </div>
                ) : (
                  <div className="channel-body">
                    {slackConn ? (
                      <div className="channel-connected-box">
                        <div className="channel-meta-row">
                          <div>
                            <strong>{slackConn.display_name}</strong>
                            <small>Workspace ID: {slackConn.external_account_id || "—"}</small>
                          </div>
                          <div className="channel-actions-row">
                            <button
                              type="button"
                              className="secondary"
                              disabled={busy}
                              onClick={() =>
                                void runAction(
                                  () =>
                                    api(`/bots/${bot.id}/channels/${slackConn.id}`, {
                                      method: "PATCH",
                                      body: JSON.stringify({ enabled: slackConn.status !== "connected" }),
                                    }),
                                  slackConn.status === "connected" ? "Slack paused." : "Slack resumed.",
                                )
                              }
                            >
                              <Power size={13} /> {slackConn.status === "connected" ? "Pause" : "Resume"}
                            </button>
                            <button
                              type="button"
                              className="secondary"
                              disabled={busy}
                              onClick={() =>
                                void runAction(
                                  () => api(`/bots/${bot.id}/channels/${slackConn.id}`, { method: "DELETE" }),
                                  "Slack disconnected.",
                                )
                              }
                            >
                              <Trash2 size={13} /> Disconnect
                            </button>
                          </div>
                        </div>

                        {slackConn.webhook_url && (
                          <div className="channel-copy-row">
                            <code>{slackConn.webhook_url}</code>
                            <button type="button" className="secondary" onClick={() => copyValue(slackConn.webhook_url, "Slack Events URL")}>
                              <Copy size={13} /> Copy Events URL
                            </button>
                          </div>
                        )}

                        <div className="channel-form-grid">
                          <label>
                            Alert Channel *(ID or #channel for Lead & Gap pings)*
                            <input
                              placeholder="e.g. #sales-leads or C0123456"
                              value={slackAlertChannel}
                              onChange={(e) => setSlackAlertChannel(e.target.value)}
                            />
                          </label>
                        </div>
                        <div className="channel-check-row">
                          <label>
                            <input type="checkbox" checked={slackReplyChannels} onChange={(e) => setSlackReplyChannels(e.target.checked)} />
                            Reply to @mentions in channels
                          </label>
                          <label>
                            <input type="checkbox" checked={slackNotifyLeads} onChange={(e) => setSlackNotifyLeads(e.target.checked)} />
                            Send new leads to Slack channel
                          </label>
                          <label>
                            <input type="checkbox" checked={slackNotifyFlags} onChange={(e) => setSlackNotifyFlags(e.target.checked)} />
                            Send unanswered questions to Slack
                          </label>
                        </div>
                        <div className="channel-actions-row">
                          <button
                            type="button"
                            className="secondary"
                            disabled={busy}
                            onClick={() =>
                              void runAction(
                                () =>
                                  api(`/bots/${bot.id}/channels/${slackConn.id}`, {
                                    method: "PATCH",
                                    body: JSON.stringify({
                                      alert_channel: slackAlertChannel,
                                      notify_leads: slackNotifyLeads,
                                      notify_flags: slackNotifyFlags,
                                      reply_in_channels: slackReplyChannels,
                                    }),
                                  }),
                                "Slack settings saved.",
                              )
                            }
                          >
                            <Check size={13} /> Save settings
                          </button>
                          <button
                            type="button"
                            className="primary"
                            disabled={busy}
                            onClick={() =>
                              void runAction(async () => {
                                const res = await api<any>(`/bots/${bot.id}/channels/${slackConn.id}/test`, {
                                  method: "POST",
                                  body: JSON.stringify({ message: "What can you help me with?" }),
                                });
                                setTestResults((prev) => ({ ...prev, slack: res.answer || "Test completed." }));
                              }, "Slack turn test completed.")
                            }
                          >
                            <Play size={13} /> Test bot reply
                          </button>
                        </div>
                        {testResults.slack && (
                          <div className="channel-test-output">
                            <strong>Test response:</strong> {testResults.slack}
                          </div>
                        )}
                      </div>
                    ) : (
                      <div className="channel-slack-setup">
                        {slackOAuthEnabled && (
                          <button
                            type="button"
                            className="primary channel-oauth-btn"
                            disabled={busy}
                            onClick={() =>
                              void (async () => {
                                try {
                                  const res = await api<{ url: string }>(`/bots/${bot.id}/channels/slack/install-url`);
                                  window.location.href = res.url;
                                } catch (e) {
                                  setError((e as Error).message);
                                }
                              })()
                            }
                          >
                            <IntegrationLogo id="slack" size={18} /> Add to Slack (1-Click OAuth)
                          </button>
                        )}
                        <form
                          className="channel-form"
                          onSubmit={(e) => {
                            e.preventDefault();
                            void runAction(
                              () =>
                                api(`/bots/${bot.id}/channels/slack`, {
                                  method: "POST",
                                  body: JSON.stringify({
                                    bot_token: slackToken,
                                    signing_secret: slackSecret,
                                    alert_channel: slackAlertChannel,
                                    notify_leads: slackNotifyLeads,
                                    notify_flags: slackNotifyFlags,
                                    reply_in_channels: slackReplyChannels,
                                  }),
                                }).then(() => {
                                  setSlackToken("");
                                  setSlackSecret("");
                                }),
                              "Slack workspace connected.",
                            );
                          }}
                        >
                          <div className="channel-form-grid">
                            <label>
                              Slack Bot User OAuth Token
                              <input
                                required
                                type="password"
                                placeholder="xoxb-..."
                                value={slackToken}
                                onChange={(e) => setSlackToken(e.target.value)}
                              />
                            </label>
                            <label>
                              Slack Signing Secret
                              <input
                                required
                                type="password"
                                placeholder="32-char signing secret"
                                value={slackSecret}
                                onChange={(e) => setSlackSecret(e.target.value)}
                              />
                            </label>
                          </div>
                          <label>
                            Alert Channel *(optional — e.g. #sales-leads or C0123456)*
                            <input
                              placeholder="#sales-leads"
                              value={slackAlertChannel}
                              onChange={(e) => setSlackAlertChannel(e.target.value)}
                            />
                          </label>
                          <button type="submit" className="primary" disabled={busy || !slackToken.trim() || !slackSecret.trim()}>
                            Connect Slack Workspace
                          </button>
                        </form>
                      </div>
                    )}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
