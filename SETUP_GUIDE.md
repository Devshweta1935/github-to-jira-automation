# Setup Guide — AI Bug Triage System

Step-by-step instructions for getting every integration connected.

---

## 1. Clone and configure environment

```bash
cd ai-bug
cp .env.template .env
```

Open `.env` and fill in each section as described below.

---

## 2. Anthropic API Key

1. Go to [console.anthropic.com/account/keys](https://console.anthropic.com/account/keys)
2. Click **Create Key**
3. Copy the key (starts with `sk-ant-`)
4. Paste into `.env`:
   ```
   ANTHROPIC_API_KEY=sk-ant-...
   ```

---

## 3. GitHub Token and Webhook

### 3a. Personal Access Token

1. GitHub → **Settings** → **Developer Settings** → **Personal access tokens** → **Tokens (classic)**
2. Click **Generate new token (classic)**
3. Name: `n8n-bug-triage`
4. Scopes: check `repo` and `read:org`
5. Click **Generate token** and copy it
6. Paste into `.env`:
   ```
   GITHUB_TOKEN=ghp_...
   ```

### 3b. Webhook Secret

Generate a random secret:
```bash
python3 -c "import secrets; print(secrets.token_hex(32))"
```
Paste it into `.env`:
```
GITHUB_WEBHOOK_SECRET=<your-generated-secret>
```

### 3c. Create the GitHub Webhook

After n8n is running:

1. Go to your GitHub repo → **Settings** → **Webhooks** → **Add webhook**
2. **Payload URL**: `http://YOUR_SERVER_IP:5678/webhook/github-issue`
   - For local dev with ngrok: `https://<ngrok-subdomain>.ngrok.io/webhook/github-issue`
3. **Content type**: `application/json`
4. **Secret**: paste the same value as `GITHUB_WEBHOOK_SECRET`
5. **Which events?** → Select individual events → check **Issues** only
6. Click **Add webhook**

GitHub will send a ping — you'll see a green checkmark if n8n received it.

---

## 4. Jira Setup

### 4a. API Token

1. Go to [id.atlassian.com/manage-profile/security/api-tokens](https://id.atlassian.com/manage-profile/security/api-tokens)
2. Click **Create API token**
3. Name: `n8n-bug-triage`
4. Copy the token and paste into `.env`:
   ```
   JIRA_BASE_URL=https://yourorg.atlassian.net
   JIRA_EMAIL=your@email.com
   JIRA_API_TOKEN=<your-token>
   JIRA_PROJECT_KEY=BUG
   ```

### 4b. Find Developer Jira Account IDs

For each developer who owns a module, find their Jira Account ID:

**Option A — API:**
```bash
curl -u "your@email.com:YOUR_JIRA_API_TOKEN" \
  "https://yourorg.atlassian.net/rest/api/3/user/search?query=devname" \
  | python3 -m json.tool | grep accountId
```

**Option B — UI:**
Go to any Jira issue → click on the assignee's avatar → their profile URL contains the accountId:
```
.../jira/people/5f7e3c1a2b3d4e5f6a7b8c9d
                ^^^^^^^^^^^^^^^^^^^^^^^^^
                this is the accountId
```

Fill in `.env`:
```
DEV_AUTH_JIRA_ID=5f7e3c1a2b3d4e5f6a7b8c9d
DEV_PAYMENT_JIRA_ID=...
DEV_API_JIRA_ID=...
DEV_DB_JIRA_ID=...
DEV_FRONTEND_JIRA_ID=...
DEV_INFRA_JIRA_ID=...
DEV_DEFAULT_JIRA_ID=...   # fallback for unknown modules
```

### 4c. Verify Project Key

Your `JIRA_PROJECT_KEY` is the prefix on issue keys (e.g., if your issues are `ENG-42`, the key is `ENG`). Confirm it in Jira: **Project settings** → **Details** → **Key**.

---

## 5. Slack Setup

### 5a. Create a Slack App

1. Go to [api.slack.com/apps](https://api.slack.com/apps) → **Create New App** → **From scratch**
2. Name: `Bug Triage Bot`, select your workspace

### 5b. Add Bot Token Scopes

In **OAuth & Permissions** → **Bot Token Scopes**, add:
- `chat:write` — post messages
- `chat:write.public` — post to channels the bot isn't in

### 5c. Install to Workspace

Click **Install to Workspace** → **Allow**.

Copy the **Bot User OAuth Token** (starts with `xoxb-`) and paste into `.env`:
```
SLACK_BOT_TOKEN=xoxb-...
```

### 5d. Invite Bot to Channel

In Slack, go to `#engineering` and type:
```
/invite @Bug Triage Bot
```

### 5e. Add Slack Credential in n8n

After importing the workflow:
1. n8n → **Credentials** → **New** → search for **Slack API**
2. Paste your Bot Token
3. Save and name it `Slack Bot`
4. In Node 11 ("Slack Engineering Alert"), select this credential

### 5f. Find Developer Slack Member IDs

For each developer:
1. In Slack, click on the developer's name
2. Click **View full profile**
3. Click the **...** menu → **Copy member ID**
4. It looks like `U01AB2CD3EF`

Fill in `.env`:
```
DEV_AUTH_SLACK=U01AB2CD3EF
DEV_PAYMENT_SLACK=...
# etc.
```

---

## 6. Start n8n

```bash
docker-compose up -d --build
```

First build takes 3–5 minutes (downloading n8n + compiling scikit-learn).

Check it's running:
```bash
docker-compose logs -f n8n
```

Access the UI at [http://localhost:5678](http://localhost:5678) and log in with your `N8N_BASIC_AUTH_USER` / `N8N_BASIC_AUTH_PASSWORD`.

---

## 7. Import the workflow

1. In n8n, click the **+** button or go to **Workflows**
2. Click the **...** menu → **Import from File**
3. Select `n8n_workflow.json`
4. The workflow opens with all 12 nodes

---

## 8. Configure the Slack node credential

The Slack node (Node 11) requires a credential to be set:

1. Double-click Node 11 ("Slack Engineering Alert")
2. In the **Credential** dropdown, select the Slack credential you created in step 5e
3. Close the node

---

## 9. Activate the workflow

Click the **Active** toggle in the top-right corner. The workflow is now listening for GitHub webhooks.

---

## 10. Verify the end-to-end pipeline

### Quick test (no real issue needed):
```bash
python3 run_pipeline.py --health-check
```

### Full test with a real GitHub issue:
```bash
# Replace with a real issue number and your repo
python3 run_pipeline.py --test-webhook 1 myorg/myrepo
```

Watch n8n's **Executions** tab — you should see a successful run with all nodes green.

Within 20 seconds you should see:
- A new Jira issue created in your project
- A Slack message in `#engineering`
- A comment posted on the GitHub issue

---

## Exposing n8n for GitHub webhooks (local development)

GitHub can't reach `localhost`. Use ngrok:

```bash
# Install ngrok from https://ngrok.com/download
ngrok http 5678
```

Copy the HTTPS URL (e.g., `https://abc123.ngrok.io`) and:
1. Update `WEBHOOK_URL` in `.env`: `WEBHOOK_URL=https://abc123.ngrok.io`
2. Update your GitHub webhook Payload URL to: `https://abc123.ngrok.io/webhook/github-issue`
3. Restart n8n: `docker-compose restart n8n`

Note: ngrok URLs change each restart on the free plan. For persistent URLs, use a VPS or ngrok's paid plan.
