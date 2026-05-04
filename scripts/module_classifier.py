#!/usr/bin/env python3
"""
module_classifier.py — Keyword-based fallback module classifier

Used when Claude identifies module as "unknown" or when testing locally.
Called as a standalone script or imported.

Usage:
  python3 module_classifier.py "issue title here" "issue body here"

Output (stdout):
  {"module": "auth", "confidence": 0.75, "hits": {"auth": 3, "api": 1}}
"""

import sys
import json
import os
import re
from collections import defaultdict

KEYWORDS_PATH = os.path.join(os.path.dirname(__file__), "module_keywords.json")


def load_keywords():
    with open(KEYWORDS_PATH, "r") as f:
        return json.load(f)


def classify(title: str, body: str, keywords: dict = None) -> dict:
    if keywords is None:
        keywords = load_keywords()

    text = f"{title} {body}".lower()
    # Tokenize: split on non-alphanumeric, keep hyphen within words
    tokens = re.sub(r"[^a-z0-9\s\-]", " ", text)

    hit_counts = defaultdict(int)

    for module, kws in keywords.items():
        if module == "unknown":
            continue
        for kw in kws:
            # Match whole-word or phrase
            pattern = r"\b" + re.escape(kw.lower()) + r"\b"
            matches = re.findall(pattern, tokens)
            hit_counts[module] += len(matches)

    if not hit_counts or max(hit_counts.values()) == 0:
        return {"module": "unknown", "confidence": 0.0, "hits": {}}

    total_hits = sum(hit_counts.values())
    best_module = max(hit_counts, key=hit_counts.get)
    best_count  = hit_counts[best_module]
    confidence  = round(best_count / total_hits, 2) if total_hits > 0 else 0.0

    return {
        "module":     best_module,
        "confidence": confidence,
        "hits":       dict(hit_counts)
    }


def main():
    if len(sys.argv) < 3:
        print(json.dumps({"module": "unknown", "confidence": 0.0, "hits": {}}))
        sys.exit(0)

    try:
        title = sys.argv[1]
        body  = sys.argv[2]
        result = classify(title, body)
        print(json.dumps(result))
    except Exception as e:
        sys.stderr.write(f"[module_classifier] Error: {e}\n")
        print(json.dumps({"module": "unknown", "confidence": 0.0, "hits": {}}))
        sys.exit(0)


if __name__ == "__main__":
    main()
