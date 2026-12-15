"use client";

import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Check, CheckCircle2, CreditCard, Eye, Mail, Phone, RefreshCw, Search, ShieldAlert, SlidersHorizontal, X } from "lucide-react";
import { api } from "@/lib/api";
import { INTEGRATION_OPTIONS, IntegrationLogo } from "@/components/IntegrationLogos";
import "./custom-plans.css";

function fmtDate(value?: string | null) {
  return value ? new Date(value).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "—";
}

export default function CustomPlansAdmin({
  refreshToken,
  onOpenUser,
  onUnreadChange,
}: {
  refreshToken?: number;
  onOpenUser?: (userId: string) => void;
  onUnreadChange?: (unread: number) => void;
}) {
  const [requests, setRequests] = useState<any[]>([]);
  const [customPlans, setCustomPlans] = useState<any[]>([]);
  const [featureCatalog, setFeatureCatalog] = useState<any[]>([]);
  const [razorpayConfigured, setRazorpayConfigured] = useState(true);
  const [statusFilter, setStatusFilter] = useState<"all" | "pending" | "configured" | "active" | "archived">("all");
  const [searchInput, setSearchInput] = useState("");
  const [submittedSearch, setSubmittedSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Selected request or user for configuring a custom Razorpay subscription
  const [activeRequest, setActiveRequest] = useState<any | null>(null);
  const [userQuery, setUserQuery] = useState("");
  const [userMatches, setUserMatches] = useState<any[]>([]);
  const [targetUser, setTargetUser] = useState<{ id: string; name: string; email: string; plan?: string } | null>(null);

  const [form, setForm] = useState({
    name: "Custom Plan",
    amount: 2499,
    currency: "INR",
    bots: 10,
    documents: 100,
    tokens: 5000000,
    crawl_pages: 100,
    catalog_products: 500,
    integrations: ["telegram", "slack"] as string[],
    features: ["workflows", "api_keys", "version_history", "analytics", "lead_inbox", "custom_branding"] as string[],
    notes: "",
  });
  const [requestAdminNotes, setRequestAdminNotes] = useState("");
  const [requestStatus, setRequestStatus] = useState("pending");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams({ page: "1", limit: "50", status: statusFilter });
      if (submittedSearch) params.set("q", submittedSearch);
      const [reqRes, plansRes] = await Promise.all([
        api<any>(`/admin/custom-plan-requests?${params.toString()}`),
        api<any>("/admin/custom-plans"),
      ]);
      setRequests(reqRes.items || []);
      setCustomPlans(plansRes.items || []);
      setFeatureCatalog(reqRes.feature_catalog || plansRes.feature_catalog || []);
      setRazorpayConfigured(Boolean(reqRes.razorpay_configured ?? plansRes.razorpay_configured));
      onUnreadChange?.(Number(reqRes.unread || 0));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, [statusFilter, submittedSearch, onUnreadChange]);

  useEffect(() => {
    void loadAll();
  }, [loadAll, refreshToken]);

  async function searchUsers(q: string) {
    setUserQuery(q);
    try {
      const res = await api<any>(`/admin/users?page=1&limit=10&q=${encodeURIComponent(q.trim())}`);
      setUserMatches(res.items || []);
    } catch {
      setUserMatches([]);
    }
  }

  function selectRequestForSetup(req: any) {
    setActiveRequest(req);
    setRequestAdminNotes(req.admin_notes || "");
    setRequestStatus(req.status || "pending");
    if (req.admin_unread) {
      void api(`/admin/custom-plan-requests/${req.id}`, {
        method: "PATCH",
        body: JSON.stringify({ mark_read: true }),
      })
        .then(() => {
          setRequests((prev) => prev.map((r) => (r.id === req.id ? { ...r, admin_unread: false } : r)));
        })
        .catch(() => {});
    }

    if (req.user_id) {
      setTargetUser({ id: req.user_id, name: req.name, email: req.email, plan: req.user_plan });
    } else {
      setTargetUser(null);
      void searchUsers(req.email || req.name || "");
    }

    const cp = req.custom_plan;
    if (cp) {
      setForm({
        name: cp.name || "Custom Plan",
        amount: Number(cp.amount || 2499),
        currency: cp.currency || "INR",
        bots: Number(cp.bots ?? 10),
        documents: Number(cp.documents ?? 100),
        tokens: Number(cp.tokens ?? 5000000),
        crawl_pages: Number(cp.crawl_pages ?? 100),
        catalog_products: Number(cp.catalog_products ?? 500),
        integrations: Array.isArray(cp.integrations) ? cp.integrations : [],
        features: Array.isArray(cp.features) ? cp.features : [],
        notes: cp.notes || "",
      });
    } else {
      setForm({
        name: req.company ? `${req.company} Custom` : "Custom Plan",
        amount: 2499,
        currency: "INR",
        bots: Number(req.desired_bots ?? 10),
        documents: Number(req.desired_documents ?? 100),
        tokens: Number(req.desired_tokens ?? 5000000),
        crawl_pages: Number(req.desired_crawl_pages ?? 100),
        catalog_products: Number(req.desired_catalog_products ?? 500),
        integrations: Array.isArray(req.desired_integrations) ? req.desired_integrations : ["telegram", "slack"],
        features: Array.isArray(req.desired_features) && req.desired_features.length
          ? req.desired_features
          : ["workflows", "api_keys", "version_history", "analytics", "lead_inbox", "custom_branding"],
        notes: "",
      });
    }
    setNotice("");
    setError("");
  }

  function selectExistingPlan(cp: any) {
    setActiveRequest(null);
    setTargetUser({ id: cp.user_id, name: cp.user_name || cp.user_email, email: cp.user_email, plan: cp.user_plan });
    setForm({
      name: cp.name || "Custom Plan",
      amount: Number(cp.amount || 2499),
      currency: cp.currency || "INR",
      bots: Number(cp.bots ?? 5),
      documents: Number(cp.documents ?? 50),
      tokens: Number(cp.tokens ?? 5000000),
      crawl_pages: Number(cp.crawl_pages ?? 100),
      catalog_products: Number(cp.catalog_products ?? 500),
      integrations: Array.isArray(cp.integrations) ? cp.integrations : [],
      features: Array.isArray(cp.features) ? cp.features : [],
      notes: cp.notes || "",
    });
    setNotice("");
    setError("");
  }

  function toggleFormIntegration(id: string) {
    setForm((cur) => ({
      ...cur,
      integrations: cur.integrations.includes(id) ? cur.integrations.filter((x) => x !== id) : [...cur.integrations, id],
    }));
  }

  function toggleFormFeature(id: string) {
    setForm((cur) => ({
      ...cur,
      features: cur.features.includes(id) ? cur.features.filter((x) => x !== id) : [...cur.features, id],
    }));
  }

  async function saveRequestMeta() {
    if (!activeRequest) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      await api(`/admin/custom-plan-requests/${activeRequest.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          status: requestStatus,
          admin_notes: requestAdminNotes,
          mark_read: true,
          user_id: targetUser?.id || undefined,
        }),
      });
      setNotice("Custom plan request updated.");
      await loadAll();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function saveCustomPlan(event: FormEvent) {
    event.preventDefault();
    if (!targetUser) {
      setError("Select or link a registered user account before creating a Razorpay custom plan.");
      return;
    }
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const result = await api<any>(`/admin/users/${encodeURIComponent(targetUser.id)}/custom-plan`, {
        method: "PUT",
        body: JSON.stringify({
          name: form.name.trim(),
          amount: Number(form.amount),
          currency: "INR",
          interval: "month",
          interval_count: 1,
          bots: Number(form.bots),
          documents: Number(form.documents),
          tokens: Number(form.tokens),
          crawl_pages: Number(form.crawl_pages),
          catalog_products: Number(form.catalog_products),
          integrations: form.integrations,
          features: form.features,
          notes: form.notes.trim(),
          request_id: activeRequest?.id || undefined,
        }),
      });
      const cp = result.custom_plan;
      setNotice(
        `Saved custom Razorpay plan "${cp.name}" (${cp.currency} ${Number(cp.amount).toLocaleString()}/month · Razorpay Plan ID: ${cp.razorpay_plan_id}) for ${targetUser.email}.`,
      );
      await loadAll();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function disableCustomPlan(userId: string, email: string) {
    if (!window.confirm(`Disable custom plan offer for ${email}?`)) return;
    setSaving(true);
    setError("");
    try {
      await api(`/admin/users/${encodeURIComponent(userId)}/custom-plan`, { method: "DELETE" });
      setNotice(`Disabled custom plan offer for ${email}.`);
      await loadAll();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="custom-plans-admin">
      {!razorpayConfigured && (
        <div className="error-banner">
          <ShieldAlert size={16} />
          <span>
            Razorpay credentials (<code>RAZORPAY_KEY_ID</code> and <code>RAZORPAY_KEY_SECRET</code>) are not configured in the API environment. Add them to create Razorpay custom plans.
          </span>
        </div>
      )}
      {error && (
        <div className="error-banner">
          <ShieldAlert size={16} />
          <span>{error}</span>
          <button type="button" onClick={() => setError("")}><X size={15} /></button>
        </div>
      )}
      {notice && (
        <div className="custom-admin-notice">
          <CheckCircle2 size={16} />
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice("")}><X size={14} /></button>
        </div>
      )}

      <section className="panel custom-setup-panel">
        <div className="panel-heading">
          <div>
            <h2>{activeRequest ? `Configure custom plan for ${activeRequest.name}` : targetUser ? `Configure custom plan for ${targetUser.email}` : "Configure custom Razorpay subscription"}</h2>
            <p>Set a monthly INR amount via Razorpay and customize exact agents, sources, tokens, channels, and feature access for a specific user.</p>
          </div>
          {(activeRequest || targetUser) && (
            <button
              type="button"
              className="secondary"
              onClick={() => {
                setActiveRequest(null);
                setTargetUser(null);
                setUserQuery("");
                setUserMatches([]);
              }}
            >
              Clear selection
            </button>
          )}
        </div>

        <div className="custom-user-picker">
          {targetUser ? (
            <div className="custom-selected-user">
              <div>
                <strong>{targetUser.name}</strong>
                <span>{targetUser.email} {targetUser.plan ? `· current plan: ${targetUser.plan}` : ""}</span>
              </div>
              {onOpenUser && (
                <button type="button" className="secondary" onClick={() => onOpenUser(targetUser.id)}>
                  <Eye size={14} /> Inspect user
                </button>
              )}
            </div>
          ) : (
            <div className="custom-user-search">
              <label>
                Select user account to assign this custom Razorpay plan
                <div className="custom-user-search-row">
                  <Search size={15} />
                  <input
                    value={userQuery}
                    onChange={(e) => void searchUsers(e.target.value)}
                    onFocus={() => {
                      if (!userMatches.length) void searchUsers(userQuery);
                    }}
                    placeholder="Search registered users by email or name…"
                  />
                </div>
              </label>
              {userMatches.length > 0 && (
                <div className="custom-user-dropdown">
                  {userMatches.map((u) => (
                    <button
                      type="button"
                      key={u.id}
                      onClick={() => {
                        setTargetUser({ id: u.id, name: u.name, email: u.email, plan: u.plan });
                        setUserMatches([]);
                      }}
                    >
                      <strong>{u.name}</strong>
                      <span>{u.email} · {u.plan}</span>
                    </button>
                  ))}
                </div>
              )}
              {activeRequest && !activeRequest.user_id && (
                <p className="custom-unlinked-hint">
                  Requester <strong>{activeRequest.email}</strong> has not registered an account yet. Link an existing user above, or save status/notes below until they sign up.
                </p>
              )}
            </div>
          )}
        </div>

        {activeRequest && (
          <div className="custom-request-summary">
            <div className="custom-request-contact">
              <span><Mail size={14} /> {activeRequest.email}</span>
              <span><Phone size={14} /> {activeRequest.phone}</span>
              {activeRequest.company && <span>Company: <strong>{activeRequest.company}</strong></span>}
              <span>Source: <strong>{activeRequest.source}</strong></span>
            </div>
            {activeRequest.message && <p className="custom-request-message">&ldquo;{activeRequest.message}&rdquo;</p>}
            <div className="custom-request-meta-controls">
              <label>
                Request status
                <select value={requestStatus} onChange={(e) => setRequestStatus(e.target.value)}>
                  <option value="pending">Pending</option>
                  <option value="configured">Configured</option>
                  <option value="active">Active</option>
                  <option value="archived">Archived</option>
                </select>
              </label>
              <label>
                Admin request notes
                <input value={requestAdminNotes} onChange={(e) => setRequestAdminNotes(e.target.value)} placeholder="Internal status or follow-up notes…" />
              </label>
              <button type="button" className="secondary" disabled={saving} onClick={() => void saveRequestMeta()}>
                Update request
              </button>
            </div>
          </div>
        )}

        <form className="custom-plan-form" onSubmit={saveCustomPlan}>
          <div className="custom-form-row">
            <label>
              Custom plan name
              <input required maxLength={80} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </label>
            <label>
              Monthly amount (INR · Razorpay)
              <input type="number" required min="1" step="0.01" value={form.amount} onChange={(e) => setForm({ ...form, amount: Number(e.target.value) })} />
            </label>
            <label>
              AI Agents limit
              <input type="number" required min="0" value={form.bots} onChange={(e) => setForm({ ...form, bots: Number(e.target.value) })} />
            </label>
            <label>
              Knowledge sources limit
              <input type="number" required min="0" value={form.documents} onChange={(e) => setForm({ ...form, documents: Number(e.target.value) })} />
            </label>
            <label>
              Tokens per billing period
              <input type="number" required min="1" value={form.tokens} onChange={(e) => setForm({ ...form, tokens: Number(e.target.value) })} />
            </label>
            <label>
              Pages crawled / site
              <input type="number" required min="1" value={form.crawl_pages} onChange={(e) => setForm({ ...form, crawl_pages: Number(e.target.value) })} />
            </label>
            <label>
              Mapped store products
              <input type="number" required min="0" value={form.catalog_products} onChange={(e) => setForm({ ...form, catalog_products: Number(e.target.value) })} />
            </label>
          </div>

          <div className="custom-access-group">
            <h3>Allowed channel integrations</h3>
            <div className="plan-integrations-grid">
              {INTEGRATION_OPTIONS.map((item) => {
                const active = form.integrations.includes(item.id);
                return (
                  <label key={item.id} className={`plan-integration-chip${active ? " active" : ""}`}>
                    <input type="checkbox" checked={active} onChange={() => toggleFormIntegration(item.id)} />
                    <IntegrationLogo id={item.id} size={17} />
                    <span>{item.name}</span>
                  </label>
                );
              })}
            </div>
          </div>

          <div className="custom-access-group">
            <h3>Allowed platform access &amp; features</h3>
            <div className="custom-features-grid">
              {featureCatalog.map((feat: any) => {
                const active = form.features.includes(feat.id);
                return (
                  <label key={feat.id} className={`custom-feature-card${active ? " active" : ""}`}>
                    <input type="checkbox" checked={active} onChange={() => toggleFormFeature(feat.id)} />
                    <div>
                      <strong>{feat.name}</strong>
                      <small>{feat.description}</small>
                    </div>
                  </label>
                );
              })}
            </div>
          </div>

          <label className="custom-notes-input">
            Notes shown on user&apos;s custom offer (optional)
            <input maxLength={2000} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} placeholder="e.g. Agreed annual/monthly rate with dedicated WhatsApp + Slack access" />
          </label>

          <div className="custom-form-actions">
            <span>Creates a dedicated Razorpay monthly plan ID and enables checkout in the user&apos;s /plans page.</span>
            <button type="submit" className="primary" disabled={saving || !targetUser || !razorpayConfigured}>
              <CreditCard size={15} />
              {saving ? "Creating Razorpay plan…" : "Create / Update Razorpay Custom Plan"}
            </button>
          </div>
        </form>
      </section>

      <section className="panel table-panel">
        <div className="panel-heading" style={{ padding: "18px 20px 10px" }}>
          <div>
            <h2>Incoming customize requests</h2>
            <p>Requests submitted from /contact-admin with requester email, phone number, and desired access.</p>
          </div>
          <button type="button" className="secondary" onClick={() => void loadAll()} disabled={loading}>
            <RefreshCw size={14} /> Refresh
          </button>
        </div>

        <div className="custom-requests-toolbar">
          <div className="sandbox-status-tabs">
            {(["all", "pending", "configured", "active", "archived"] as const).map((s) => (
              <button key={s} type="button" className={statusFilter === s ? "selected" : ""} onClick={() => setStatusFilter(s)}>
                {s[0].toUpperCase() + s.slice(1)}
              </button>
            ))}
          </div>
          <form
            className="custom-request-search"
            onSubmit={(e) => {
              e.preventDefault();
              setSubmittedSearch(searchInput.trim());
            }}
          >
            <Search size={15} />
            <input value={searchInput} onChange={(e) => setSearchInput(e.target.value)} placeholder="Search name, email, phone…" />
            <button type="submit" className="secondary">Filter</button>
          </form>
        </div>

        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>REQUESTER</th>
                <th>PHONE &amp; EMAIL</th>
                <th>REQUESTED ACCESS</th>
                <th>ACCOUNT</th>
                <th>STATUS</th>
                <th>SUBMITTED</th>
                <th>ACTION</th>
              </tr>
            </thead>
            <tbody>
              {requests.map((req) => (
                <tr key={req.id} className={req.admin_unread ? "ticket-unread" : ""}>
                  <td>
                    <strong>{req.name}</strong>
                    <small>{req.company || "Individual"} · #{String(req.id).slice(0, 8).toUpperCase()}</small>
                  </td>
                  <td>
                    <strong>{req.phone}</strong>
                    <small>{req.email}</small>
                  </td>
                  <td style={{ maxWidth: 320, whiteSpace: "normal" }}>
                    <small style={{ display: "block", color: "#2d3748" }}>
                      {req.desired_bots ?? "—"} agents · {req.desired_documents ?? "—"} docs · {req.desired_tokens ? Number(req.desired_tokens).toLocaleString() : "—"} tokens
                    </small>
                    {req.message && <small style={{ display: "block", marginTop: 3 }}>{req.message.slice(0, 120)}{req.message.length > 120 ? "…" : ""}</small>}
                  </td>
                  <td>
                    {req.user_id ? (
                      <span className="badge green">Linked ({req.user_plan || "free"})</span>
                    ) : (
                      <span className="badge gray">No account yet</span>
                    )}
                  </td>
                  <td>
                    <span className={`badge ${req.status === "active" || req.status === "configured" ? "green" : req.status === "pending" ? "amber" : "gray"}`}>
                      {req.status}
                    </span>
                  </td>
                  <td>{fmtDate(req.created_at)}</td>
                  <td>
                    <button type="button" className="primary" onClick={() => selectRequestForSetup(req)}>
                      <SlidersHorizontal size={13} /> Set up plan
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!requests.length && <div className="empty-state">No customize requests match this filter.</div>}
        </div>
      </section>

      <section className="panel table-panel">
        <div className="panel-heading" style={{ padding: "18px 20px" }}>
          <div>
            <h2>Configured user custom plans</h2>
            <p>Active and ready-to-subscribe Razorpay custom plans assigned to individual users.</p>
          </div>
        </div>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>USER</th>
                <th>PLAN &amp; AMOUNT</th>
                <th>LIMITS</th>
                <th>CHANNELS &amp; ACCESS</th>
                <th>RAZORPAY PLAN ID</th>
                <th>STATUS</th>
                <th>ACTIONS</th>
              </tr>
            </thead>
            <tbody>
              {customPlans.map((cp) => (
                <tr key={cp.id}>
                  <td>
                    <strong>{cp.user_name || cp.user_email}</strong>
                    <small>{cp.user_email}</small>
                  </td>
                  <td>
                    <strong>{cp.name}</strong>
                    <small>{cp.currency} {Number(cp.amount).toLocaleString()} / {cp.interval}</small>
                  </td>
                  <td>
                    {Number(cp.bots).toLocaleString()} agents · {Number(cp.documents).toLocaleString()} docs · {Number(cp.tokens).toLocaleString()} tokens · {Number(cp.crawl_pages ?? 100).toLocaleString()} pages · {Number(cp.catalog_products ?? 500).toLocaleString()} products
                  </td>
                  <td style={{ maxWidth: 260, whiteSpace: "normal" }}>
                    <small style={{ display: "block" }}>
                      Apps: {(cp.integrations || []).length ? cp.integrations.join(", ") : "Web only"}
                    </small>
                    <small style={{ display: "block" }}>
                      Access: {(cp.features || []).length} / {featureCatalog.length || 6} features
                    </small>
                  </td>
                  <td className="mono">{cp.razorpay_plan_id || "—"}</td>
                  <td>
                    <span className={`badge ${cp.status === "active" ? "green" : cp.status === "ready" ? "amber" : "gray"}`}>
                      {cp.status}
                    </span>
                  </td>
                  <td>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      <button type="button" className="secondary" onClick={() => selectExistingPlan(cp)}>Edit</button>
                      {onOpenUser && <button type="button" className="secondary" onClick={() => onOpenUser(cp.user_id)}><Eye size={13} /> User</button>}
                      {cp.status !== "disabled" && (
                        <button type="button" className="danger-outline" disabled={saving} onClick={() => void disableCustomPlan(cp.user_id, cp.user_email)}>Disable</button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!customPlans.length && <div className="empty-state">No user custom plans configured yet.</div>}
        </div>
      </section>
    </div>
  );
}
