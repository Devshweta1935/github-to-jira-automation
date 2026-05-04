#!/usr/bin/env python3
"""
duplicate_detector.py — TF-IDF based duplicate bug detection

Called by n8n's Execute Command node (Node 5) with args:
  argv[1] = issue_title (JSON-encoded string)
  argv[2] = issue_body  (JSON-encoded string, truncated to 500 chars)
  argv[3] = repo_full_name  e.g. "org/repo"
  argv[4] = github_token

Prints a single JSON line to stdout.
Always exits 0 — any error produces a safe fallback JSON so the n8n
workflow never hard-fails at this node.
"""

import sys
import json
import os

FALLBACK = json.dumps({
    "is_duplicate": False,
    "best_match_issue": None,
    "best_match_score": 0.0,
    "duplicates": []
})


def main():
    try:
        _run()
    except Exception as e:
        sys.stderr.write(f"[duplicate_detector] Error: {e}\n")
        print(FALLBACK)
        sys.exit(0)


def _run():
    if len(sys.argv) < 5:
        print(FALLBACK)
        return

    # Args come in as JSON strings from n8n's JSON.stringify()
    raw_title = sys.argv[1]
    raw_body  = sys.argv[2]
    repo      = sys.argv[3]
    token     = sys.argv[4]

    # Strip JSON encoding if present
    try:
        issue_title = json.loads(raw_title)
    except (json.JSONDecodeError, ValueError):
        issue_title = raw_title

    try:
        issue_body = json.loads(raw_body)
    except (json.JSONDecodeError, ValueError):
        issue_body = raw_body

    threshold = float(os.environ.get("DUPLICATE_THRESHOLD", "0.35"))

    # Fetch existing open issues from GitHub
    import requests
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28"
    }
    url = f"https://api.github.com/repos/{repo}/issues"
    params = {"state": "open", "per_page": 100, "page": 1}

    resp = requests.get(url, headers=headers, params=params, timeout=15)
    if resp.status_code != 200:
        sys.stderr.write(f"[duplicate_detector] GitHub API error {resp.status_code}\n")
        print(FALLBACK)
        return

    issues = resp.json()
    if not issues:
        print(FALLBACK)
        return

    # Build corpus — each issue is title + body combined
    corpus_texts  = []
    corpus_meta   = []
    for iss in issues:
        body_text = (iss.get("body") or "")[:300]
        combined  = f"{iss['title']} {body_text}"
        corpus_texts.append(combined)
        corpus_meta.append({
            "issue_number": iss["number"],
            "title":        iss["title"],
            "url":          iss["html_url"]
        })

    # Query is the new issue's text
    query_text = f"{issue_title} {issue_body}"

    # TF-IDF + cosine similarity
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    import numpy as np

    all_texts = corpus_texts + [query_text]
    vectorizer = TfidfVectorizer(
        stop_words="english",
        max_features=5000,
        ngram_range=(1, 2)
    )
    tfidf_matrix = vectorizer.fit_transform(all_texts)

    # Query vector is the last entry
    query_vec  = tfidf_matrix[-1]
    corpus_vec = tfidf_matrix[:-1]

    similarities = cosine_similarity(query_vec, corpus_vec).flatten()

    # Collect matches above threshold
    matches = []
    for idx, score in enumerate(similarities):
        if score >= threshold:
            meta = corpus_meta[idx]
            matches.append({
                "issue_number": meta["issue_number"],
                "title":        meta["title"],
                "url":          meta["url"],
                "score":        round(float(score), 4)
            })

    # Sort best first
    matches.sort(key=lambda x: x["score"], reverse=True)

    is_duplicate     = len(matches) > 0
    best_match       = matches[0] if matches else None
    best_match_issue = None  # Jira key can't be derived here; caller maps it
    best_match_score = best_match["score"] if best_match else 0.0

    result = {
        "is_duplicate":     is_duplicate,
        "best_match_issue": best_match_issue,
        "best_match_score": best_match_score,
        "best_match_github": best_match,
        "duplicates":        matches[:5]  # Return top 5 at most
    }
    print(json.dumps(result))


if __name__ == "__main__":
    main()
