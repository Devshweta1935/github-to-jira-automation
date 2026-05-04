#!/usr/bin/env python3
"""
run_pipeline.py — Local test harness for the AI Bug Triage System

Commands:
  python3 run_pipeline.py --health-check
      Verify all API credentials (GitHub, Anthropic, Jira, Slack) are working.

  python3 run_pipeline.py --test-webhook <issue_number> <owner/repo>
      Fetch a real GitHub issue and POST it to the n8n webhook as GitHub would.
      Example: python3 run_pipeline.py --test-webhook 42 myorg/myrepo

  python3 run_pipeline.py --test-duplicate "<title>" <owner/repo>
      Run duplicate detection against existing issues and print matches.
      Example: python3 run_pipeline.py --test-duplicate "Login fails on Safari" myorg/myrepo

  python3 run_pipeline.py --test-classify "<title>" "<body>"
      Run keyword-based module classification and print result.
"""

import argparse
import json
import os
import sys
import subprocess

import requests


def _load_dotenv(path: str = ".env") -> None:
    """Minimal .env loader — no external dependency required."""
    if not os.path.exists(path):
        return
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_dotenv()

GITHUB_TOKEN    = os.environ.get("GITHUB_TOKEN", "")
ANTHROPIC_KEY   = os.environ.get("ANTHROPIC_API_KEY", "")
JIRA_BASE_URL   = os.environ.get("JIRA_BASE_URL", "")
JIRA_EMAIL      = os.environ.get("JIRA_EMAIL", "")
JIRA_API_TOKEN  = os.environ.get("JIRA_API_TOKEN", "")
SLACK_BOT_TOKEN = os.environ.get("SLACK_BOT_TOKEN", "")
N8N_WEBHOOK_URL = os.environ.get("N8N_WEBHOOK_URL", "https://excruciatingly-aggregately-jesica.ngrok-free.dev/webhook/github-issue")

SCRIPTS_DIR = os.path.join(os.path.dirname(__file__), "scripts")


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

def check_github():
    resp = requests.get(
        "https://api.github.com/user",
        headers={"Authorization": f"Bearer {GITHUB_TOKEN}",
                 "Accept": "application/vnd.github+json"},
        timeout=10
    )
    if resp.status_code == 200:
        print(f"  [OK] GitHub — authenticated as: {resp.json()['login']}")
        return True
    print(f"  [FAIL] GitHub — status {resp.status_code}: {resp.text[:100]}")
    return False


def check_anthropic():
    resp = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": ANTHROPIC_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        },
        json={
            "model": "claude-haiku-4-5-20251001",
            "max_tokens": 10,
            "messages": [{"role": "user", "content": "hi"}]
        },
        timeout=15
    )
    if resp.status_code == 200:
        print("  [OK] Anthropic — API key valid")
        return True
    print(f"  [FAIL] Anthropic — status {resp.status_code}: {resp.text[:100]}")
    return False


def check_jira():
    import base64
    creds = base64.b64encode(f"{JIRA_EMAIL}:{JIRA_API_TOKEN}".encode()).decode()
    resp = requests.get(
        f"{JIRA_BASE_URL}/rest/api/3/myself",
        headers={"Authorization": f"Basic {creds}", "Accept": "application/json"},
        timeout=10
    )
    if resp.status_code == 200:
        data = resp.json()
        print(f"  [OK] Jira — authenticated as: {data.get('displayName', data.get('emailAddress'))}")
        return True
    print(f"  [FAIL] Jira — status {resp.status_code}: {resp.text[:100]}")
    return False


def check_slack():
    resp = requests.post(
        "https://slack.com/api/auth.test",
        headers={"Authorization": f"Bearer {SLACK_BOT_TOKEN}"},
        timeout=10
    )
    data = resp.json()
    if data.get("ok"):
        print(f"  [OK] Slack — bot: {data.get('bot_id')}, team: {data.get('team')}")
        return True
    print(f"  [FAIL] Slack — error: {data.get('error')}")
    return False


def health_check():
    print("\n=== Health Check ===\n")
    results = []
    results.append(("GitHub",    check_github()))
    results.append(("Anthropic", check_anthropic()))
    results.append(("Jira",      check_jira()))
    results.append(("Slack",     check_slack()))
    print()
    passed = sum(1 for _, ok in results if ok)
    print(f"Results: {passed}/{len(results)} checks passed")
    if passed < len(results):
        print("Fix failing credentials in your .env file before running the workflow.")
        sys.exit(1)
    print("All checks passed. Ready to run the workflow.")


# ---------------------------------------------------------------------------
# Test webhook
# ---------------------------------------------------------------------------

def test_webhook(issue_number: int, repo: str):
    print(f"\n=== Test Webhook: issue #{issue_number} from {repo} ===\n")

    # Fetch real issue from GitHub
    resp = requests.get(
        f"https://api.github.com/repos/{repo}/issues/{issue_number}",
        headers={"Authorization": f"Bearer {GITHUB_TOKEN}",
                 "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28"},
        timeout=10
    )
    if resp.status_code != 200:
        print(f"[ERROR] Could not fetch issue: {resp.status_code} — {resp.text[:200]}")
        sys.exit(1)

    issue = resp.json()
    print(f"Fetched: [{issue['number']}] {issue['title']}")
    print(f"  State: {issue['state']}")
    print(f"  Labels: {[l['name'] for l in issue.get('labels', [])]}")
    print()

    # Build GitHub webhook payload (simulates "issues" event with action "opened")
    payload = {
        "action": "opened",
        "issue": issue,
        "repository": {
            "full_name": repo,
            "name":       repo.split("/")[-1],
            "owner":      {"login": repo.split("/")[0]}
        },
        "sender": issue.get("user", {})
    }

    print(f"POSTing to n8n webhook: {N8N_WEBHOOK_URL}")
    try:
        resp = requests.post(
            N8N_WEBHOOK_URL,
            json={"body": payload},
            headers={"Content-Type": "application/json"},
            timeout=60
        )
        print(f"Response status: {resp.status_code}")
        try:
            print(f"Response body: {json.dumps(resp.json(), indent=2)}")
        except Exception:
            print(f"Response text: {resp.text[:500]}")
    except requests.exceptions.ConnectionError:
        print(f"[ERROR] Could not connect to {N8N_WEBHOOK_URL}")
        print("Make sure n8n is running: docker-compose up -d")
        sys.exit(1)


# ---------------------------------------------------------------------------
# Test duplicate detection
# ---------------------------------------------------------------------------

def test_duplicate(title: str, repo: str):
    print(f"\n=== Test Duplicate Detection ===")
    print(f"  Title: {title}")
    print(f"  Repo:  {repo}\n")

    script = os.path.join(SCRIPTS_DIR, "duplicate_detector.py")
    result = subprocess.run(
        ["python3", script, json.dumps(title), json.dumps(""), repo, GITHUB_TOKEN],
        capture_output=True, text=True, timeout=30
    )

    if result.returncode != 0:
        print(f"[ERROR] Script exited {result.returncode}")
        print(result.stderr)
        sys.exit(1)

    data = json.loads(result.stdout.strip())
    print(f"Is duplicate: {data['is_duplicate']}")
    print(f"Best match score: {data['best_match_score']}")
    if data["duplicates"]:
        print(f"\nTop matches:")
        for m in data["duplicates"]:
            print(f"  [{m['score']:.3f}] #{m['issue_number']}: {m['title']}")
            print(f"           {m['url']}")
    else:
        print("No duplicates found above threshold.")


# ---------------------------------------------------------------------------
# Test module classification
# ---------------------------------------------------------------------------

def test_classify(title: str, body: str):
    print(f"\n=== Test Module Classification ===")
    print(f"  Title: {title}\n")

    script = os.path.join(SCRIPTS_DIR, "module_classifier.py")
    result = subprocess.run(
        ["python3", script, title, body],
        capture_output=True, text=True, timeout=10
    )

    if result.returncode != 0:
        print(f"[ERROR] Script exited {result.returncode}")
        print(result.stderr)
        sys.exit(1)

    data = json.loads(result.stdout.strip())
    print(f"Module:     {data['module']}")
    print(f"Confidence: {data['confidence']}")
    if data.get("hits"):
        print(f"Keyword hits: {data['hits']}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="AI Bug Triage — local test harness",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    parser.add_argument("--health-check",   action="store_true", help="Verify all API credentials")
    parser.add_argument("--test-webhook",   nargs=2, metavar=("ISSUE_NUMBER", "OWNER/REPO"), help="Send a real GitHub issue through the webhook")
    parser.add_argument("--test-duplicate", nargs=2, metavar=("TITLE", "OWNER/REPO"), help="Run duplicate detection for a title")
    parser.add_argument("--test-classify",  nargs=2, metavar=("TITLE", "BODY"), help="Run keyword module classification")

    args = parser.parse_args()

    if args.health_check:
        health_check()
    elif args.test_webhook:
        issue_number, repo = args.test_webhook
        test_webhook(int(issue_number), repo)
    elif args.test_duplicate:
        title, repo = args.test_duplicate
        test_duplicate(title, repo)
    elif args.test_classify:
        title, body = args.test_classify
        test_classify(title, body)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
