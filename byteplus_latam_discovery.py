"""
BytePlus Stage 0: LATAM Company Discovery
==========================================
Discovers ICP-fit companies across Latin America similar to:
- Vexels (Uruguay) — AI graphic design platform
- StreamShop (Brazil) — AI video commerce
- UXPilot — AI UX/design tooling
- ScaleRep AI — AI sales automation
- Fly Media — digital media/content

Output: byteplus_latam_prospects.csv

Setup:
    pip3 install anthropic tavily-python pandas

Usage:
    python3 byteplus_latam_discovery.py
    python3 byteplus_latam_discovery.py --queries 20
"""

import argparse
import json
import csv
import time
import random
import logging
from datetime import datetime
from pathlib import Path
import os

try:
    import anthropic
    from tavily import TavilyClient
except ImportError as e:
    print(f"Missing dependency: {e}")
    print("Run: pip3 install anthropic tavily-python pandas")
    exit(1)

# ── API Keys ──────────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]
TAVILY_API_KEY    = os.environ["TAVILY_API_KEY"]

# ── Target Geography ──────────────────────────────────────────────────────────
LATAM_COUNTRIES = [
    "Brazil", "Mexico", "Argentina", "Colombia", "Chile", "Peru",
    "Uruguay", "Ecuador", "Bolivia", "Paraguay", "Venezuela",
    "Costa Rica", "Panama", "Guatemala", "Dominican Republic"
]

# ── Discovery Queries — tuned to LATAM ICP ───────────────────────────────────
DISCOVERY_QUERIES = [
    "AI-powered graphic design platform Latin America startup 2024 2025",
    "generative AI startup Brazil Series A funded 2024",
    "AI video generation company Brazil Mexico Argentina",
    "AI-native SaaS startup Latin America image generation",
    "e-commerce AI content automation Brazil Mexico startup",
    "AI design tools company Latin America funded startup",
    "video commerce platform Latin America AI powered",
    "AI marketing automation startup Brazil Colombia Chile",
    "generative AI creative platform Uruguay Argentina",
    "AI-powered content creation company Latin America",
    "machine learning startup Brazil Mexico product company",
    "AI image video tool startup Latin America 2024 2025",
    "adtech AI company Latin America mobile marketing",
    "AI UX design tool startup Latin America",
    "AI sales automation company Latin America B2B",
    "print on demand AI platform Latin America",
    "digital media AI company Brazil Argentina Mexico",
    "AI creative automation agency Latin America",
    "B2B AI SaaS company Latin America funded",
    "AI powered platform startup Colombia Chile Peru",
]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(message)s",
    datefmt="%H:%M:%S"
)
log = logging.getLogger(__name__)


def human_delay(min_s=1.5, max_s=3.0):
    time.sleep(random.uniform(min_s, max_s))


class LATAMDiscoveryAgent:
    def __init__(self):
        self.tavily = TavilyClient(api_key=TAVILY_API_KEY)
        self.claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        self.discovered = {}  # domain -> company data

    def discover(self, num_queries=10):
        log.info("=" * 55)
        log.info("BytePlus — LATAM Stage 0 Discovery")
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
        """Use Claude to pull company names from search results."""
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

        prompt = f"""Extract B2B company prospects from these search results about Latin American AI companies.

Search query: "{source_query}"

Results:
{chr(10).join(parts[:10])}

Return ONLY a JSON array of companies. Each object:
- "name": company name
- "website": their domain only (e.g. vexels.com)
- "country": LATAM country if mentioned, else "Unknown"
- "description": one sentence on what they do
- "signals": list of ICP signals (e.g. ["AI-powered", "generative AI", "image generation", "recently funded"])

Rules:
- Only include real product/platform companies — no agencies, no news sites, no directories
- Only include companies that could plausibly use an AI image, video, or LLM API
- Exclude companies already well-known globally (no Google, Meta, etc.)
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
                # Skip non-LATAM if country is known and not in list
                country = c.get("country", "Unknown")
                if country != "Unknown" and country not in LATAM_COUNTRIES:
                    continue
                if domain not in self.discovered:
                    self.discovered[domain] = c
                    log.info(f"    + {c.get('name')} | {country} | {domain}")
        except json.JSONDecodeError:
            log.warning("  Could not parse Claude response as JSON")
        except Exception as e:
            log.warning(f"  Extraction error: {e}")

    def save(self, output_file="byteplus_latam_prospects.csv"):
        if not self.discovered:
            log.warning("No companies to save.")
            return

        results = list(self.discovered.values())

        # Sort: known LATAM country first, then unknown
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


def main():
    parser = argparse.ArgumentParser(description="BytePlus LATAM Stage 0 Discovery")
    parser.add_argument("--queries", type=int, default=10,
                        help="Number of search queries to run (default: 10, max: 20)")
    parser.add_argument("--output", type=str, default="byteplus_latam_prospects.csv",
                        help="Output CSV filename")
    args = parser.parse_args()

    agent = LATAMDiscoveryAgent()
    agent.discover(num_queries=min(args.queries, len(DISCOVERY_QUERIES)))
    agent.save(output_file=args.output)


if __name__ == "__main__":
    main()
