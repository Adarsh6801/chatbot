"""First-run customer handbook content. Admins can fully edit it after seeding."""

DEFAULT_DOCUMENTATION = [
    {
        'title': 'Start here', 'slug': 'start-here', 'description': 'A quick orientation to AgentForge.', 'position': 0,
        'pages': [
            {'title': 'AgentForge at a glance', 'slug': 'agentforge-at-a-glance', 'summary': 'Understand what AgentForge does and how the pieces fit together.', 'position': 0, 'content': '''AgentForge helps you build support agents grounded in your own knowledge. You create an agent, add trusted sources, test its answers, then publish it as a hosted chat page or website widget.

## The main parts

- **Workspace:** manage agents, sources, conversations, account usage, and API credentials.
- **Knowledge:** uploaded documents and public URLs are indexed so an agent can retrieve relevant passages and cite sources.
- **Workflow Studio:** optionally route questions, collect information, evaluate conditions, call your own APIs, and send a final response.
- **Deployment:** publish a tested agent and add its widget to your website.
- **Admin console:** platform administrators manage accounts, billing, support, site settings, and documentation.

## A recommended first run

1. Create an account and open your workspace.
2. Create an agent with a clear name and purpose.
3. Add a small, representative set of help documents.
4. Wait for indexing to finish, then ask questions in the playground.
5. Check citations and test questions your sources do not answer.
6. Publish only after the answers and fallback behavior look right.

## What the agent can answer

The retrieval based answer flow uses the sources attached to that agent. If the available passages do not provide enough evidence, the agent may say it cannot answer rather than inventing a policy. Review conversations and improve the knowledge when it misses an important question.'''}
        ]
    },
    {
        'title': 'Build an agent', 'slug': 'build-an-agent', 'description': 'Create agents and prepare their knowledge.', 'position': 1,
        'pages': [
            {'title': 'Create and configure an agent', 'slug': 'create-an-agent', 'summary': 'Choose an agent name, describe its purpose, and test its response behavior.', 'position': 0, 'content': '''An agent is an independent assistant with its own instructions, knowledge sources, workflow, conversations, and deployment settings.

## Create an agent

Open **Agents** in the workspace and choose the create action. Give the agent a recognizable name and a short description that explains who it helps. Keep each agent focused on one service, product, or team so its knowledge stays relevant.

## Set its behavior

In agent settings, configure the greeting, appearance, and response instructions. Tell the agent what role it serves, what tone to use, and what it should do when the knowledge does not contain an answer. Keep factual product or policy material in knowledge sources so staff can update it without rewriting the agent instructions.

## Test before publishing

Use the playground to try common questions, variations in wording, and questions that are outside the agent's scope. Check that citations point to the expected source. Update the source or workflow when the result needs improvement, then repeat the same test questions.'''}
        ]
    },
    {
        'title': 'Knowledge', 'slug': 'knowledge', 'description': 'Add, index, and maintain the content your agent can use.', 'position': 2,
        'pages': [
            {'title': 'Add knowledge sources', 'slug': 'add-knowledge-sources', 'summary': 'Upload supported documents or import content from a public URL.', 'position': 0, 'content': '''Knowledge sources give an agent evidence to retrieve when it answers. Add sources from the agent's **Knowledge** page.

## Supported sources

- Upload PDF, DOCX, TXT, or Markdown files.
- Import a public web page by URL. The page must be reachable by the API server without signing in.
- Add text directly when you need to provide a short, manually maintained reference.

## Indexing and status

After adding a source, AgentForge extracts and splits its text, creates embeddings, and saves searchable chunks. The source appears as processing until indexing succeeds. If it fails, open the source record and review its error before retrying.

Scanned PDFs may contain no selectable text. Run OCR before uploading those files. For web pages, check that the URL is public and that the important content is present in the page's main text.

## Keep knowledge reliable

Upload the current approved version of policies and product information. Remove or replace outdated sources so conflicting revisions do not lead to uncertain answers. Use separate agents when teams need different source sets. After changing material, re-run the questions that depend on it.'''}
        ]
    },
    {
        'title': 'Workflows', 'slug': 'workflows', 'description': 'Shape conversations with visual workflow steps.', 'position': 3,
        'pages': [
            {'title': 'Design a workflow', 'slug': 'design-a-workflow', 'summary': 'Connect workflow nodes to route, collect, retrieve, and respond.', 'position': 0, 'content': '''The Visual Workflow Studio lets you define how a conversation proceeds. Workflows are optional; a published agent without an enabled workflow uses the standard knowledge grounded chat path.

## Common nodes

- **Start:** begins the workflow.
- **Message:** sends a fixed message or a message using captured variables.
- **Intent:** routes a conversation based on configured intents and examples.
- **Capture:** asks for and validates a value such as an email address.
- **Condition:** chooses an outcome based on a captured value.
- **API request:** calls an endpoint you configure and makes its response available to later steps.
- **Knowledge retrieval:** searches this agent's indexed sources.
- **End:** finishes the workflow path.

## Build and test

Connect each required output to a next node, including fallback paths. Add clear prompts and error messages for captured values and external requests. Test the draft with representative inputs in the workflow studio before publishing. Review API logs for request status and failures.

## Protect external integrations

Use HTTPS endpoints and only send the information the connected service needs. Store authorization using the workflow's protected credential field. Do not put secrets in message text, public widget configuration, or knowledge documents.'''}
        ]
    },
    {
        'title': 'Publish your agent', 'slug': 'publish-agent', 'description': 'Test, publish, and connect the website chat widget.', 'position': 4,
        'pages': [
            {'title': 'Publish and embed the chat widget', 'slug': 'publish-and-embed', 'summary': 'Make an agent public and add its small embed script to your website.', 'position': 0, 'content': '''Publishing makes an agent available to visitors. Review its name, greeting, color, sources, and test responses before publishing.

## Publish

Open the agent's **Deploy** page and publish the tested configuration. A draft change does not affect visitors until you publish it. Unpublishing disables public chat for that agent.

## Add the widget

Copy the embed snippet from the Deploy page and paste it before the closing `</body>` tag on your site. The generated code uses the agent's public widget key, not an account API secret. Keep the snippet's `data-agent-key` value intact.

```html
<script src="https://YOUR-API-HOST/widget.js"
        data-agent-key="YOUR_PUBLISHED_AGENT_PUBLIC_KEY"
        async></script>
```

Replace the example API host with the host serving your AgentForge API. For local development, the API commonly runs at `http://localhost:8000`; production should use HTTPS. You can preview the widget from the Deploy page before adding it to a live site.

## Common deployment checks

- The agent is published.
- The public key belongs to the intended agent.
- The API host is reachable from the visitor's browser.
- Production pages and API calls use HTTPS.
- Your site allows the API host through its content security policy, if one is configured.'''}
        ]
    },
    {
        'title': 'Conversations and analytics', 'slug': 'operations', 'description': 'Review customer conversations and improve the service.', 'position': 5,
        'pages': [
            {'title': 'Review conversations and improve answers', 'slug': 'review-conversations', 'summary': 'Inspect visitor messages, citations, and unanswered questions.', 'position': 0, 'content': '''Conversation history helps you understand what visitors ask and whether the agent has useful evidence.

## Review a conversation

Open the agent's **Conversations** page to view recent interactions. Select a conversation to inspect the message sequence, timestamps, and citations. Access to conversations is restricted to the agent's workspace owner and authorized administrators.

## Improve an answer

When a response is weak, identify the reason before changing configuration. The source may be missing, stale, difficult to extract, or phrased differently from the visitor's question. Add or update the approved source, then re-run the question in the playground.

## Analytics and evaluation

Agent analytics summarize message volume, response performance, and quality signals available to the workspace. Evaluation runs can sample questions and measure retrieval or answer quality. Treat evaluation results as a review aid: inspect individual examples before relying on a score to make a release decision.'''}
        ]
    },
    {
        'title': 'API and integrations', 'slug': 'api-integrations', 'description': 'Connect automation and monitor model usage.', 'position': 6,
        'pages': [
            {'title': 'Use API keys and the API', 'slug': 'api-keys-and-api', 'summary': 'Create account credentials for authenticated API calls and distinguish them from widget keys.', 'position': 0, 'content': '''Account API keys let an account authenticate supported AgentForge API requests without using a browser session. Use them for trusted server-side automation.

## Create and revoke a key

Open **API keys** in your workspace. Give each key a descriptive name, copy the secret when it is created, and store it in a secret manager. The full secret is shown only at creation. Revoke keys that are no longer used or may have been exposed.

## Authenticate a request

Send an account API key as a Bearer token from your server:

```sh
curl https://YOUR-API-HOST/api/v1/bots -H "Authorization: Bearer YOUR_ACCOUNT_API_KEY"
```

The API key grants the account-level permissions enforced by the endpoint. Never embed an account API key in browser code, a public repository, or the public widget snippet. Use the website's `/api-docs` page for the supported chat and workspace endpoints intended for users.

## Account API key versus widget key

An **account API key** authenticates trusted API requests as the account. An **agent public key** is used by the published chat widget. The widget key is designed to appear in a webpage; the account API key is a secret and must remain on your server.'''}
        ]
    },
    {
        'title': 'Plans and billing', 'slug': 'billing', 'description': 'Understand plan limits, subscriptions, and payments.', 'position': 7,
        'pages': [
            {'title': 'Plans, subscriptions, and payments', 'slug': 'plans-subscriptions-payments', 'summary': 'Compare plan access and manage recurring billing.', 'position': 0, 'content': '''Plan availability and limits are shown in the workspace and on the Plans page. Current application defaults include Free, Pro, and Team tiers; the configured production pricing and provider plan IDs determine checkout amounts.

## Upgrade or manage billing

Open **Plans** in your workspace, select the plan, and complete the hosted checkout. Subscription state can take time to update while the payment provider authorizes it. Use the in-app status check if checkout returns before the provider's subscription becomes active.

## Payment status and help

The platform processes provider webhooks and can also refresh the signed-in user's subscription status from the provider. Do not start another checkout while an existing subscription is being authorized. If status remains pending after the provider reports success, contact support with your account email and the provider subscription ID; never send a payment card number or API secret.

Administrators can review subscriptions and payments in the admin console. Provider credentials and webhook secrets belong only in the API server environment.'''}
        ]
    },
    {
        'title': 'Privacy and troubleshooting', 'slug': 'privacy-troubleshooting', 'description': 'Protect your account and solve common setup issues.', 'position': 8,
        'pages': [
            {'title': 'Security and data handling', 'slug': 'security-and-data', 'summary': 'Handle account credentials, knowledge, conversations, and integrations safely.', 'position': 0, 'content': '''Keep account and integration credentials private. AgentForge stores account API keys as hashes; the full key is shown only when it is created. Workflow authorization is protected separately from ordinary workflow settings.

## Information sent to external services

Uploaded sources and visitor messages are stored by the AgentForge service so the agent can retrieve knowledge and keep conversation history. If optional model providers, embedding providers, or Langfuse are configured, data needed for those services is sent to the configured provider. Langfuse traces can include visitor input and agent output. Configure providers according to your organization's privacy requirements and do not put secrets or unnecessary personal information in prompts or source files.

## Account safety

- Use a unique password or the configured single sign-on method.
- Store account API keys and provider credentials in server-side secret storage.
- Revoke credentials that are no longer needed.
- Restrict access to production admin accounts and review administrator activity.
- Use HTTPS in production and configure origins for your own domains.

Contact the platform administrator for questions about retention, backups, or deletion policies for your deployment.'''}
        ]
    },
    {
        'title': 'Troubleshooting', 'slug': 'troubleshooting', 'description': 'Resolve common indexing, publishing, and billing issues.', 'position': 9,
        'pages': [
            {'title': 'Common issues', 'slug': 'common-issues', 'summary': 'A checklist for indexing, agent answers, widgets, APIs, and subscriptions.', 'position': 0, 'content': '''## A source stays in processing or fails

Check the source's error message and confirm the file is a supported PDF, DOCX, TXT, or Markdown document. Scanned PDFs need OCR. URL imports must be reachable from the API server without a login. Retry after correcting the source.

## The answer is inaccurate or has no citation

Confirm that the relevant source is indexed and belongs to this agent. Check for conflicting or outdated source material. Test a direct question in the playground, then improve the source wording or workflow and try again.

## The widget does not appear

Confirm the agent is published, the correct agent public key is in the embed code, and the API URL is reachable from your page. Check the browser console for blocked scripts or content security policy errors. Use HTTPS for production.

## An API request returns unauthorized

Check the `Authorization: Bearer …` header, confirm the key is still active, and ensure you are using an account API key rather than an agent widget key. Revoke and replace a key if it might have been exposed.

## A subscription still shows pending

The provider may still be authorizing the subscription. Wait briefly, then refresh status in the Plans page. If the provider dashboard shows an active subscription but the workspace does not, contact support with the provider subscription ID and account email.

## Where to get help

Open **Support** in the workspace and create a ticket. Include the affected agent, approximate time, and a short description. Do not include passwords, full API keys, card details, or private customer data.'''}
        ]
    },
]

INTEGRATIONS_DOCUMENTATION = {
    'title': 'Integrations',
    'slug': 'integrations',
    'description': 'Step-by-step guides to connect Telegram, Slack, and WhatsApp Business to your subscribed agents.',
    'position': 6,
    'pages': [
        {
            'title': 'Connect Telegram Bot',
            'slug': 'connect-telegram-bot',
            'summary': 'Create a Telegram bot with @BotFather and connect 2-way AI replies and owner alerts in under 3 minutes.',
            'position': 0,
            'content': '''Connect your Sloty agent to Telegram so customers, students, or community members can message your bot directly inside Telegram while conversations and leads sync to your Sloty workspace.

## Before you begin

- Make sure your subscription plan includes **Telegram**. (If it is locked, upgrade in **Plans** or ask an administrator to enable Telegram on your plan.)
- Make sure your agent has indexed **Knowledge** sources and is **Published**.

## Step 1: Create your bot in Telegram

1. Open Telegram and search for **`@BotFather`** (verified blue checkmark).
2. Send `/newbot` and follow the prompts:
   - Enter a display name (for example, `Acme Support Bot`).
   - Enter a unique username ending in `bot` (for example, `acme_support_bot`).
3. `@BotFather` will reply with an HTTP API token looking like `123456789:AAH...`. Copy this token and keep it secret.

## Step 2: Connect the token in Sloty

1. Open your agent in Sloty and go to the **Integrations** tab.
2. Click **Connect** on the **Telegram** card.
3. Paste your `@BotFather` bot token.
4. *(Optional for local development)* If your Sloty API runs on `localhost`, paste your HTTPS tunnel URL (for example `https://your-tunnel.ngrok-free.app`) in **Public Webhook Base URL** so Telegram can reach your webhook. On a live HTTPS domain, leave it blank.
5. Click **Connect Telegram Bot**.

Sloty validates the token with Telegram (`getMe`), encrypts it at rest, registers the webhook with a signed `X-Telegram-Bot-Api-Secret-Token`, and verifies connection health.

## Step 3: Enable Lead & Gap Alerts *(Optional)*

1. To receive new Lead Inbox captures or unanswered-question (`Flag`) alerts inside a Telegram chat or group:
   - Send `/start` to your bot in that Telegram chat (or add the bot to your team group), then copy the numeric **Alert Chat ID** shown in recent logs or `@userinfobot`.
   - Enter the **Alert Chat ID** in the Telegram connection settings and toggle **Send lead & gap alerts**.

## Step 4: Test and take over anytime

1. Open `https://t.me/<your_bot_username>` and send a question grounded in your agent's knowledge.
2. View the full thread inside **Conversations** with the `Telegram` badge.
3. Click **Take over chat** whenever a human needs to reply manually—your replies go straight back to the customer on Telegram.

## Troubleshooting

- **Bot does not reply on `localhost`:** Telegram requires a public **HTTPS** webhook URL. Run a tunnel (`ngrok` or Cloudflare Tunnel) and save the HTTPS URL via **Sync Webhook**.
- **`403` Plan error:** Telegram is enabled per subscription plan in Admin → Plans.'''
        },
        {
            'title': 'Connect Slack Workspace',
            'slug': 'connect-slack-workspace',
            'summary': 'Install your agent in Slack for @mentions, DMs, threaded AI answers, and #channel lead alerts.',
            'position': 1,
            'content': '''Connect your Sloty agent to a Slack workspace so teammates or shared Slack Connect customers can `@mention` or DM your agent, and qualified leads or knowledge gaps route automatically into a chosen Slack channel.

## Before you begin

- Make sure your subscription plan includes **Slack**.
- Have workspace permissions to install a Slack App.

## Option A: 1-Click Connect with Slack *(when Slack OAuth is configured)*

1. Open your agent in Sloty and navigate to the **Integrations** tab.
2. On the **Slack** card, click **Connect with Slack**.
3. Authorize the requested bot scopes (`app_mentions:read`, `chat:write`, `im:history`, `im:read`, `channels:history`) and choose your workspace.
4. You are redirected back to Sloty with your Slack workspace connected.

## Option B: Connect with your own Slack App Token (`xoxb-...`)

If you prefer a dedicated branded Slack app under your own company name (or are running in a self-hosted environment):

1. Go to [api.slack.com/apps](https://api.slack.com/apps) and click **Create New App → From scratch**.
2. Under **OAuth & Permissions → Bot Token Scopes**, add:
   - `app_mentions:read`
   - `chat:write`
   - `im:history`
   - `im:read`
   - `channels:history` *(if you want replies in public channels)*
3. Click **Install to Workspace** and copy the **Bot User OAuth Token** (`xoxb-...`).
4. Under **Basic Information → App Credentials**, copy the **Signing Secret**.
5. In Sloty (**Integrations → Slack**), paste the **Bot Token** and **Signing Secret** and click **Connect Slack Workspace**.
6. Copy the generated **Slack Events Request URL** shown in Sloty, then in Slack open **Event Subscriptions**:
   - Toggle **Enable Events** ON and paste the Request URL (Slack verifies `url_verification` automatically).
   - Under **Subscribe to bot events**, add `app_mention` and `message.im`, then click **Save Changes**.

## Step 3: Route Lead & Gap Alerts to a Slack Channel

1. Invite your Slack bot to your alerts channel (for example, type `/invite @YourAgent` inside `#sales-leads`).
2. In Sloty's Slack connection settings, enter the Channel ID or `#sales-leads` under **Alert Channel** and enable **Lead & Flag Alerts**.

## Troubleshooting

- **Slack retries or says `dispatch_failed`:** Ensure your Slack Events URL points to the live HTTPS backend (`/api/v1/channels/slack/events` or connection-specific URL).
- **Bot does not reply in a channel:** Invite the bot into that channel first (`/invite @BotName`) and mention it (`@BotName your question`).'''
        },
        {
            'title': 'Connect WhatsApp Business',
            'slug': 'connect-whatsapp-business',
            'summary': 'Overview and preparation steps for connecting official WhatsApp Business Cloud API numbers.',
            'position': 2,
            'content': '''Connect an official **WhatsApp Business** phone number via the **Meta Cloud API** so customers can chat with your Sloty agent directly on WhatsApp—complete with 24/7 grounded answers, interactive quick buttons, and human takeover.

> **Availability:** WhatsApp Business Cloud API is available for plans with **WhatsApp Business** enabled. Administrators can toggle WhatsApp eligibility per subscription tier in **Admin → Plans**.

## Before you begin

- Confirm your subscription plan includes **WhatsApp Business**.
- Have a **Meta Business Portfolio** (business.facebook.com) and a phone number not currently registered to the regular WhatsApp mobile app (or ready to migrate to Cloud API).

## Step 1: Prepare your Meta App & WhatsApp Number

1. Open [developers.facebook.com](https://developers.facebook.com) and create a **Business** app with the **WhatsApp** product added.
2. Add or verify your business phone number inside **WhatsApp → API Setup** (keep your **Phone Number ID** and **WhatsApp Business Account ID** handy).
3. Create a **System User** in Meta Business Settings with `whatsapp_business_messaging` and `whatsapp_business_management` permissions and generate a permanent access token.
4. Under **App Settings → Basic**, copy your **App Secret**.

## Step 2: Connect & Configure the Meta Webhook

1. Open your agent in Sloty → **Integrations → WhatsApp Business**.
2. Enter your **Phone Number ID**, **WABA ID**, **Permanent Token**, and **App Secret**, then click **Connect WhatsApp Business**.
3. Copy Sloty's **Callback URL** and **Verify Token** into Meta **WhatsApp → Configuration → Webhook**, verify, and subscribe to the `messages` field.

## Best Practices & Meta Policy Rules

- **Free 24-Hour Window:** Customer-initiated messages are free inbound, and each business phone number receives Meta's monthly Service message allowance for replies inside the 24-hour window.
- **Outside 24 Hours:** Proactive follow-ups (order updates or cart recovery) require a Meta-approved Template Message.
- **Human Takeover:** Use **Conversations → Take over chat** inside Sloty to pause AI replies when an agent speaks directly with the customer.'''
        },
    ],
}

DEFAULT_DOCUMENTATION.insert(6, INTEGRATIONS_DOCUMENTATION)
