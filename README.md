# AI Bug Triage System

An n8n workflow that automatically categorizes, prioritizes, and routes GitHub bug reports using Claude AI — so your team spends time fixing bugs, not sorting them.

## What it does

When a GitHub issue is opened, the pipeline runs in ~20 seconds and:

1. **Analyzes severity** — Claude classifies the bug as `critical / high / medium / low` and explains why
2. **Identifies the module** — AI detects which service or component is affected
3. **Detects duplicates** — TF-IDF cosine similarity against the last 100 open issues
4. **Scores priority** — Weighted formula combining severity, affected users, reproducibility, and frequency
5. **Creates a Jira issue** — With ADF description, severity-mapped priority, and auto-labels
6. **Assigns to a developer** — Routes to the owner of the identified module
7. **Notifies Slack** — Rich Block Kit message to `#engineering` with all triage data
8. **Comments on GitHub** — Posts a triage summary table back on the original issue

## Architecture

```
GitHub Webhook (new issue)
        |
        v
[1] Webhook Trigger
        |
        v
[2] Extract Issue Fields (Set node)
        |
        v
[3] Claude AI Analysis (HTTP → Anthropic API)
        |
        v
[4] Parse AI Response (Code node)
        |
        v
[5] Run Duplicate Detector (Execute Command → Python TF-IDF)
        |
        v
[6] Score & Merge Results (Code node)
        |
        v
[7] Is Duplicate? (IF node)
       / \
   YES    NO
    |      |
[8b]      [8a]
Link     Create
Jira     Jira
Issue    Issue
    \   /
     v
[9] Assign Developer (Code node — module ownership map)
        |
        v
[10] Assign Jira Issue (HTTP PUT)
        |
        v
[11] Slack Engineering Alert (Slack node — Block Kit)
        |
        v
[12] GitHub Triage Comment (HTTP POST)
```

## Prerequisites

- Docker + Docker Compose
- GitHub account (repo with webhook access)
- [Anthropic API key](https://console.anthropic.com/account/keys)
- Jira Cloud account + API token
- Slack workspace with a bot app

## Quick start

```bash
# 1. Copy and fill in credentials
cp .env.template .env
# Edit .env with your API keys and IDs

# 2. Build and start n8n
docker-compose up -d --build

# 3. Open n8n UI
open http://localhost:5678

# 4. Import the workflow
#    Settings (gear icon) → Import from File → select n8n_workflow.json

# 5. Add your Slack credential in n8n
#    Credentials → New → Slack API → paste SLACK_BOT_TOKEN

# 6. Activate the workflow (toggle in top-right)

# 7. Configure GitHub webhook (see SETUP_GUIDE.md)
```

## File structure

```
ai-bug/
├── n8n_workflow.json          # The complete n8n workflow (import this)
├── Dockerfile                 # Extends n8n with Python + scikit-learn
├── docker-compose.yml         # Service definition
├── requirements.txt           # Python deps: scikit-learn, requests, numpy
├── .env.template              # All required environment variables
├── .env                       # Your credentials (gitignored)
├── run_pipeline.py            # Local test harness
└── scripts/
    ├── duplicate_detector.py  # TF-IDF duplicate detection (called by n8n)
    ├── module_classifier.py   # Keyword-based module classification
    └── module_keywords.json   # Module → keyword mapping (editable)
```

## Priority scoring formula

```
score = (severity × 1.5) + (affected_users × 1.0) + (impact_score × 0.3)
        + reproducible_bonus + frequency_bonus
```

| Factor | critical | high | medium | low |
|--------|----------|------|--------|-----|
| severity | 4 | 3 | 2 | 1 |
| affected_users | all=4 | many=3 | some=2 | few=1 |
| reproducible_bonus | +1 if true | | | |
| frequency_bonus | +1.5 if 3+ dupes, +0.5 if 1-2 | | | |

Score is clamped to 1–10 and maps to Jira priority: `Highest / High / Medium / Low`.

## Customization

**Add a new module to the ownership map:**
1. Add keywords to `scripts/module_keywords.json`
2. Add `DEV_<MODULE>_JIRA_ID` and `DEV_<MODULE>_SLACK` to `.env`
3. Add the module entry to the `ownershipMap` object in Node 9 ("Assign Developer")
4. Restart: `docker-compose restart n8n`

**Adjust duplicate sensitivity:**
Change `DUPLICATE_THRESHOLD` in `.env` (0.0–1.0, default 0.35).
Lower = flags more duplicates. Higher = only flags very close matches.

**Change the Slack channel:**
Edit Node 11 ("Slack Engineering Alert") → `channel` parameter.

## Local testing

```bash
# Verify all API credentials
python3 run_pipeline.py --health-check

# Send a real GitHub issue through the webhook
python3 run_pipeline.py --test-webhook 42 myorg/myrepo

# Test duplicate detection
python3 run_pipeline.py --test-duplicate "Login fails on Safari" myorg/myrepo

# Test module classification
python3 run_pipeline.py --test-classify "Payment webhook 500 error" "Stripe returns 500 on /webhook endpoint"
```

## Troubleshooting

| Problem | Fix |
|---------|-----|
| Webhook not receiving | Use ngrok for local dev: `ngrok http 5678` then set `WEBHOOK_URL=https://<ngrok-url>` in `.env` |
| Claude returns non-JSON | Node 4 handles this with fallback defaults — check `ai_raw` field in execution logs |
| Jira 403 error | Verify `JIRA_API_TOKEN` scope includes "Write" and project key is correct |
| Slack message missing | Confirm bot is added to `#engineering` channel and `SLACK_BOT_TOKEN` starts with `xoxb-` |
| Duplicate threshold too aggressive | Increase `DUPLICATE_THRESHOLD` to 0.5–0.6 |
| executeCommand not available | Ensure `N8N_ALLOW_EXEC=true` in docker-compose environment (it's on by default) |
