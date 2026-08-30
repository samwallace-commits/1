"""
BytePlus Stage 0: Europe + Israel Company Discovery
=====================================================
Discovers ICP-fit companies across Europe and Israel.

Target verticals: gaming, adtech, creative tech, AI-native,
e-commerce, media, marketing agencies, EdTech, FinTech, HealthTech

Output: byteplus_eu_prospects.csv

Setup:
    pip3 install anthropic tavily-python pandas

Usage:
    python3 byteplus_eu_discovery.py
    python3 byteplus_eu_discovery.py --queries 20
"""

import os
import argparse
import json
import csv
import time
import random
import logging
from datetime import datetime
from pathlib import Path

try:
    import anthropic
    from tavily import TavilyClient
except ImportError as e:
    print(f"Missing dependency: {e}")
    print("Run: pip3 install anthropic tavily-python pandas")
    exit(1)

# ── API Keys ────────────────────────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]
TAVILY_API_KEY    = os.environ["TAVILY_API_KEY"]

# ── Target Geography ──────────────────────────────────────────────────────────────────────────
TARGET_COUNTRIES = [
    "United Kingdom", "Ireland", "France", "Germany", "Netherlands",
    "Belgium", "Luxembourg", "Austria", "Switzerland", "Liechtenstein",
    "Andorra", "Sweden", "Norway", "Denmark", "Finland", "Iceland",
    "Estonia", "Latvia", "Lithuania", "Spain", "Portugal", "Italy",
    "Greece", "Malta", "Cyprus", "San Marino", "Poland", "Czech Republic",
    "Slovakia", "Hungary", "Romania", "Bulgaria", "Slovenia", "Croatia",
    "Serbia", "Bosnia and Herzegovina", "Montenegro", "North Macedonia",
    "Albania", "Kosovo", "Moldova", "Ukraine", "Belarus", "Israel"
]

# ── Discovery Queries — tuned to EU + Israel ICP ──────────────────────────────────────────────
DISCOVERY_QUERIES = [
    "AI-powered gaming studio Europe generative AI 2024 2025",
    "generative AI startup UK Germany France funded 2024 2025",
    "AI video generation company Europe B2B API",
    "AI image generation platform Europe startup",
    "adtech AI creative automation Europe startup",
    "AI-native SaaS company UK Netherlands Sweden Israel",
    "mobile publisher AI tools Europe generative content",
    "AI-powered e-commerce platform Europe image generation",
    "creative AI startup Europe Series A B funded",
    "AI marketing automation company Europe B2B",
    "generative AI company Israel tech startup funded",
    "AI content creation platform UK Germany Netherlands",
    "gaming studio AI integration Europe",
    "AI video ad creative company Europe adtech",
    "AI UX design tool Europe startup",
    "AI-driven media company Europe",
    "generative AI fintech Europe startup",
    "AI image video API company Europe B2B",
    "AI-powered creative agency Europe tech",
    "machine learning computer vision startup Europe product",
    "AI education technology company Europe EdTech startup",
    "AI-powered learning platform Europe funded 2024 2025",
    "generative AI EdTech startup UK Germany Netherlands Israel",
    "AI tutoring personalised learning platform Europe",
]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(message)s",
    datefmt="%H:%M:%S"
)
log = logging.getLogger(__name__)


def human_delay(min_s=1.5, max_s=3.0):
    time.sleep(random.uniform(min_s, max_s))


class EUDiscoveryAgent:
    def __init__(self, known_domains=None):
        self.tavily = TavilyClient(api_key=TAVILY_API_KEY)
        self.claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        self.discovered = {}
        self.known_domains = known_domains or set()

    def discover(self, num_queries=10):
        log.info("=" * 55)
        log.info("BytePlus — Europe + Israel Stage 0 Discovery")
        log.info("=" * 55)
        log.info(f"Running {num_queries} searches...\n")

        queries = DISCOVERY_QUERIES[:num_queries]

        for i, query in enumerate(queries, 1):
            log.info(f"[{i}/{num_queries}] {query}")
            try:
                results = self.tavily.search(
                    query=query,
                    search_depth="advanced",
                    max_results=8,
                    include_answer=True
                )
                before = len(self.discovered)
                self._extract(results, query)
                found = len(self.discovered) - before
                if found:
                    log.info(f"  → {found} new companies found")
                human_delay(1.5, 2.5)
            except Exception as e:
                log.warning(f"  Search failed: {e}")
                continue

        log.info(f"\nDiscovery complete — {len(self.discovered)} unique companies\n")
        return self.discovered

    def _extract(self, results, source_query):
        parts = []
        if results.get("answer"):
            parts.append(f"Summary: {results['answer']}")
        for r in results.get("results", []):
            parts.append(
                f"Title: {r.get('title', '')}\n"
                f"URL: {r.get('url', '')}\n"
                f"Snippet: {r.get('content', '')[:300]}"
            )
        if not parts:
            return

        prompt = f"""Extract B2B company prospects from these search results about European and Israeli AI companies.

Search query: "{source_query}"

Results:
{chr(10).join(parts[:10])}

Return ONLY a JSON array of companies. Each object:
- "name": company name
- "website": their domain only (e.g. company.com)
- "country": European country or Israel if mentioned, else "Unknown"
- "description": one sentence on what they do
- "signals": list of ICP signals (e.g. ["AI-powered", "generative AI", "video generation", "recently funded"])

Rules:
- Only include real product/platform companies — no agencies, no news sites, no directories
- Only include companies that could plausibly use an AI image, video, or LLM API
- Only include companies based in Europe or Israel
- Exclude globally dominant companies (no Google, Meta, Microsoft, Adobe etc.)
- If no relevant companies found, return []
- Return ONLY the JSON array, nothing else"""

        try:
            response = self.claude.messages.create(
                model="claude-opus-4-5",
                max_tokens=1500,
                messages=[{"role": "user", "content": prompt}]
            )
            text = response.content[0].text.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
                text = text.strip()

            companies = json.loads(text)
            for c in companies:
                domain = c.get("website", "").lower().strip().rstrip("/")
                if not domain:
                    continue
                country = c.get("country", "Unknown")
                if country != "Unknown" and country not in TARGET_COUNTRIES:
                    continue
                if domain not in self.discovered and domain not in self.known_domains:
                    self.discovered[domain] = c
                    log.info(f"    + {c.get('name')} | {country} | {domain}")
                elif domain in self.known_domains:
                    log.info(f"    ~ Skipped (already seen): {domain}")
        except json.JSONDecodeError:
            log.warning("  Could not parse Claude response as JSON")
        except Exception as e:
            log.warning(f"  Extraction error: {e}")

    def save(self, output_file="byteplus_eu_prospects.csv"):
        if not self.discovered:
            log.warning("No companies to save.")
            return

        results = list(self.discovered.values())
        results.sort(key=lambda x: (x.get("country", "Unknown") == "Unknown", x.get("name", "")))

        fields = ["name", "website", "country", "description", "signals"]

        with open(output_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            for r in results:
                row = dict(r)
                if isinstance(row.get("signals"), list):
                    row["signals"] = " | ".join(row["signals"])
                writer.writerow(row)

        log.info(f"Saved {len(results)} companies → {Path(output_file).absolute()}")
        log.info("\nNext step: review CSV, manually check SF, then pass clean list to Stage 2.")


def load_known_domains(filepath):
    """Load previously seen domains from an existing CSV."""
    known = set()
    path = Path(filepath)
    if not path.exists():
        log.warning(f"Exclude file not found: {filepath} — skipping")
        return known
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            domain = row.get("website", "").lower().strip().rstrip("/")
            if domain:
                known.add(domain)
    log.info(f"Loaded {len(known)} known domains from {filepath}")
    return known


def main():
    parser = argparse.ArgumentParser(description="BytePlus Europe + Israel Stage 0 Discovery")
    parser.add_argument("--queries", type=int, default=10,
                        help="Number of search queries to run (default: 10, max: 20)")
    parser.add_argument("--output", type=str, default="byteplus_eu_prospects.csv",
                        help="Output CSV filename")
    parser.add_argument("--exclude", type=str, default=None,
                        help="Path to a previous output CSV to exclude already-seen companies")
    args = parser.parse_args()

    known_domains = set()
    if args.exclude:
        known_domains = load_known_domains(args.exclude)

    agent = EUDiscoveryAgent(known_domains=known_domains)
    agent.discover(num_queries=min(args.queries, len(DISCOVERY_QUERIES)))
    agent.save(output_file=args.output)


if __name__ == "__main__":
    main()
