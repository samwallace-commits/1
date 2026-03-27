"""
BytePlus Seed LLM Prospecting — Europe + Israel
================================================
Finds companies already building with LLMs and drafts personalised
cold emails positioning Seed LLM as a faster, cheaper alternative
to OpenAI/GPT-4.

Input:  CSV with columns: name, website, country (description optional)
Output: byteplus_seedllm_outreach.csv

Setup:
    pip3 install anthropic tavily-python

Usage:
    python3 byteplus_seedllm.py --input research.csv
    python3 byteplus_seedllm.py --input research.csv --output seedllm_march.csv
"""

import argparse
import json
import csv
import time
import random
import logging
from pathlib import Path
import os

try:
    import anthropic
    from tavily import TavilyClient
except ImportError as e:
    print(f"Missing dependency: {e}")
    print("Run: pip3 install anthropic tavily-python")
    exit(1)

# ── API Keys ──────────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]
TAVILY_API_KEY    = os.environ["TAVILY_API_KEY"]

# ── Seed LLM Product Context ──────────────────────────────────────────────────
SEED_LLM_DESCRIPTION = """
Seed LLM is BytePlus's large language model API (part of ByteDance).
- Comparable performance to GPT-4 class models
- Significantly lower cost per token than OpenAI
- Fast inference speeds
- Simple API — drop-in replacement for most OpenAI integrations
- No vendor lock-in to a single US provider
Best for: any company currently using GPT-4, GPT-3.5, or other LLM APIs
to power their product features, automation, or AI assistants.
"""

# ── Peer References (rotating) ────────────────────────────────────────────────
PEER_REFERENCES = [
    "companies across Europe are switching to Seed LLM to cut their OpenAI costs by 40-60%",
    "AI-native SaaS companies are using Seed LLM to reduce LLM infrastructure costs significantly",
    "B2B platforms building on GPT-4 are moving to Seed LLM to improve margins without sacrificing quality",
]
_peer_idx = 0

def get_peer_ref():
    global _peer_idx
    ref = PEER_REFERENCES[_peer_idx % len(PEER_REFERENCES)]
    _peer_idx += 1
    return ref

# ── Excluded verticals ────────────────────────────────────────────────────────
EXCLUDED_KEYWORDS = [
    "aquaculture", "fish", "salmon", "biomedical", "protein design",
    "drug discovery", "clinical", "pharma", "agriculture", "livestock",
    "genomics", "pathology", "radiology", "medical imaging",
]

# ── Framing ───────────────────────────────────────────────────────────────────
FRAMING = """
Key framing principles:
- Lead with cost and speed — these are the two reasons companies switch LLM providers
- Position Seed LLM as a drop-in replacement, not a risky migration
- The angle is: you're already paying for GPT-4, you could be paying less for the same output
- Never position this as "AI transformation" or anything strategic — it's an infrastructure decision
- Keep it direct, professional, and concise
- Never use buzzwords like 'revolutionise', 'game-changing', 'cutting-edge', 'synergy'
- Never be sycophantic or complimentary about their company
- Sound like a human, not a marketing email
"""

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(message)s",
    datefmt="%H:%M:%S"
)
log = logging.getLogger(__name__)


def human_delay(min_s=1.5, max_s=3.0):
    time.sleep(random.uniform(min_s, max_s))


def is_excluded(company):
    text = (company.get("description", "") + " " + company.get("name", "")).lower()
    return any(kw in text for kw in EXCLUDED_KEYWORDS)


def load_input_csv(filepath):
    path = Path(filepath)
    if not path.exists():
        log.error(f"Input file not found: {filepath}")
        exit(1)
    companies = []
    skipped = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("name") and row.get("website"):
                if is_excluded(row):
                    skipped.append(row.get("name"))
                else:
                    companies.append(row)
    log.info(f"Loaded {len(companies)} companies")
    if skipped:
        log.info(f"Skipped {len(skipped)} out-of-ICP: {', '.join(skipped)}")
    return companies


class SeedLLMAgent:
    def __init__(self):
        self.tavily = TavilyClient(api_key=TAVILY_API_KEY)
        self.claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    def research(self, name, website):
        log.info(f"  Researching: {name}")
        query = f"{name} {website} LLM OpenAI GPT AI product features 2024 2025"
        try:
            results = self.tavily.search(
                query=query,
                search_depth="advanced",
                max_results=5,
                include_answer=True
            )
            parts = []
            if results.get("answer"):
                parts.append(results["answer"])
            for r in results.get("results", []):
                parts.append(r.get("content", "")[:400])
            return "\n\n".join(parts[:5])
        except Exception as e:
            log.warning(f"  Research failed: {e}")
            return ""

    def extract_signals(self, name, website, description, raw_research):
        prompt = f"""You are a sales intelligence analyst evaluating whether a company is a good prospect for a large language model API.

Company: {name}
Website: {website}
Description: {description}

Research:
{raw_research[:2000]}

Return ONLY a JSON object with these fields:
{{
  "what_they_build": "One specific sentence about their core product — be concrete",
  "llm_usage": "Do they currently use GPT-4, OpenAI, or any LLM in their product? What specifically? Be direct. If not mentioned say 'Not confirmed'",
  "recent_news": "Most recent notable event in last 6 months (funding, launch, hire, partnership) — or 'None found'",
  "llm_use_case": "The single most specific use case where Seed LLM would replace or enhance their current LLM usage — one sentence. If no clear LLM usage found, say 'Low fit — no confirmed LLM usage'",
  "fit": "High / Medium / Low — based on how clearly they are building with LLMs"
}}

Be specific and factual. Do not invent information. Return ONLY the JSON object."""

        try:
            response = self.claude.messages.create(
                model="claude-opus-4-5",
                max_tokens=600,
                messages=[{"role": "user", "content": prompt}]
            )
            text = response.content[0].text.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
                text = text.strip()
            return json.loads(text)
        except Exception as e:
            log.warning(f"  Signal extraction failed: {e}")
            return {
                "what_they_build": description,
                "llm_usage": "Not confirmed",
                "recent_news": "None found",
                "llm_use_case": "Low fit — no confirmed LLM usage",
                "fit": "Low"
            }

    def draft_email(self, name, signals):
        if signals.get("fit") == "Low":
            return {
                "subject": "SKIP — low LLM fit",
                "body": "SKIP — no confirmed LLM usage found. Remove or research manually."
            }

        recent_hook = ""
        if signals["recent_news"] and signals["recent_news"] != "None found":
            recent_hook = f"Recent context: {signals['recent_news']}"

        peer_ref = get_peer_ref()

        prompt = f"""You are Sam, an enterprise sales manager at BytePlus (part of ByteDance).
You are writing a cold outreach email to a prospect about Seed LLM.

{FRAMING}

Company: {name}
What they build: {signals['what_they_build']}
Their LLM usage: {signals['llm_usage']}
{recent_hook}
Specific use case: {signals['llm_use_case']}

Seed LLM product: {SEED_LLM_DESCRIPTION}
Peer reference: {peer_ref}

Write a cold email:
- Subject line: specific, no clickbait, ideally references their product or use case
- Body: 4-5 sentences
  * Open with direct value — specifically what switching to Seed LLM means for them (cost, speed)
  * Reference their specific LLM use case so it feels researched
  * One peer reference for credibility
  * CTA: book a 15-minute call
- Sign off: Thanks, Sam.

Rules:
- Do NOT open with filler like "I hope this finds you well"
- Do NOT mention ByteDance unless they ask
- Do NOT be complimentary about their company
- Frame it as an infrastructure decision, not a strategic pivot
- Keep it human and direct

Return ONLY a JSON object:
{{
  "subject": "subject line",
  "body": "full email body"
}}"""

        try:
            response = self.claude.messages.create(
                model="claude-opus-4-5",
                max_tokens=600,
                messages=[{"role": "user", "content": prompt}]
            )
            text = response.content[0].text.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
                text = text.strip()
            return json.loads(text)
        except Exception as e:
            log.warning(f"  Email drafting failed: {e}")
            return {"subject": "Review manually", "body": "Email drafting failed."}

    def process(self, companies, output_file):
        log.info("=" * 55)
        log.info("BytePlus — Seed LLM Prospecting (Europe + Israel)")
        log.info("=" * 55)
        log.info(f"Processing {len(companies)} companies...\n")

        results = []

        for i, company in enumerate(companies, 1):
            name = company.get("name", "")
            website = company.get("website", "")
            description = company.get("description", "")
            country = company.get("country", "")

            log.info(f"[{i}/{len(companies)}] {name}")

            raw = self.research(name, website)
            human_delay(1.0, 2.0)

            signals = self.extract_signals(name, website, description, raw)
            human_delay(1.0, 2.0)

            email = self.draft_email(name, signals)
            human_delay(1.0, 2.0)

            fit = signals.get("fit", "Low")
            log.info(f"  ✓ Fit: {fit} | LLM usage: {signals.get('llm_usage', 'Unknown')[:60]}")

            results.append({
                "name": name,
                "website": website,
                "country": country,
                "what_they_build": signals.get("what_they_build", ""),
                "llm_usage": signals.get("llm_usage", ""),
                "recent_news": signals.get("recent_news", ""),
                "llm_use_case": signals.get("llm_use_case", ""),
                "fit": fit,
                "email_subject": email.get("subject", ""),
                "email_body": email.get("body", ""),
            })

        # Sort: High fit first, then Medium, then Low
        fit_order = {"High": 0, "Medium": 1, "Low": 2}
        results.sort(key=lambda x: fit_order.get(x.get("fit", "Low"), 2))

        self._save(results, output_file)

        high = sum(1 for r in results if r["fit"] == "High")
        med = sum(1 for r in results if r["fit"] == "Medium")
        low = sum(1 for r in results if r["fit"] == "Low")
        log.info(f"\nFit summary — High: {high} | Medium: {med} | Low: {low} (skip these)")

    def _save(self, results, output_file):
        if not results:
            log.warning("No results to save.")
            return

        fields = [
            "fit", "name", "website", "country",
            "what_they_build", "llm_usage", "recent_news", "llm_use_case",
            "email_subject", "email_body"
        ]

        with open(output_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(results)

        log.info(f"Saved {len(results)} companies → {Path(output_file).absolute()}")
        log.info("Next step: review High/Medium fits, add contacts via Apollo, send.")


def main():
    parser = argparse.ArgumentParser(description="BytePlus Seed LLM Prospecting — Europe + Israel")
    parser.add_argument("--input", type=str, required=True,
                        help="Input CSV (name, website, country, description)")
    parser.add_argument("--output", type=str, default="byteplus_seedllm_outreach.csv",
                        help="Output CSV filename")
    args = parser.parse_args()

    companies = load_input_csv(args.input)
    if not companies:
        log.error("No companies found in input CSV.")
        exit(1)

    agent = SeedLLMAgent()
    agent.process(companies, args.output)


if __name__ == "__main__":
    main()
