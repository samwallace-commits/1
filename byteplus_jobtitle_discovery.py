"""
BytePlus — Job Title Based Company Discovery
=============================================
Finds companies that have hired for senior AI roles across
Europe, Israel, and LATAM.

Output: byteplus_jobtitle_prospects.csv

Setup:
    pip3 install anthropic tavily-python

Usage:
    python3 byteplus_jobtitle_discovery.py
    python3 byteplus_jobtitle_discovery.py --queries 30 --output prospects.csv
"""

import os
import argparse
import json
import csv
import time
import random
import logging
from pathlib import Path

try:
    import anthropic
    from tavily import TavilyClient
except ImportError as e:
    print(f"Missing dependency: {e}")
    print("Run: pip3 install anthropic tavily-python")
    exit(1)

ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]
TAVILY_API_KEY    = os.environ["TAVILY_API_KEY"]

EU_ISRAEL_COUNTRIES = [
    "UK", "United Kingdom", "Germany", "France", "Netherlands", "Sweden",
    "Israel", "Spain", "Italy", "Denmark", "Norway", "Finland", "Poland",
    "Belgium", "Austria", "Switzerland", "Ireland", "Portugal", "Czech Republic",
    "Romania", "Hungary", "Greece", "Croatia", "Estonia", "Latvia", "Lithuania",
    "Bulgaria", "Slovakia", "Slovenia", "Serbia", "Ukraine", "Belarus",
]

LATAM_COUNTRIES = [
    "Brazil", "Mexico", "Argentina", "Colombia", "Chile", "Peru",
    "Uruguay", "Ecuador", "Costa Rica", "Panama", "Guatemala",
    "Dominican Republic", "Bolivia", "Paraguay",
]

ALL_TARGET_COUNTRIES = EU_ISRAEL_COUNTRIES + LATAM_COUNTRIES

TARGET_TITLES = [
    "Head of Generative AI", "Head of Gen AI", "Head of AI", "VP of AI", "VP AI",
    "Director of AI", "Chief AI Officer", "CAIO", "Head of Machine Learning", "AI Product Lead",
]

EU_QUERIES = [
    '"Head of AI" company Europe 2024 2025',
    '"Head of Generative AI" Europe company',
    '"VP of AI" company UK Germany France Netherlands',
    '"Director of AI" company Europe startup',
    '"Chief AI Officer" Europe company 2024 2025',
    '"Head of Machine Learning" company Europe',
    '"Head of Gen AI" Europe company LinkedIn',
    '"AI Product Lead" company Europe startup',
    '"Head of AI" Israel company tech startup',
    '"VP AI" company UK Germany Sweden Israel',
    '"Director of AI" company Netherlands France Spain',
    '"Head of Generative AI" UK company hired',
    '"Chief AI Officer" startup Europe funded',
    '"Head of Machine Learning" company Germany Netherlands',
    '"Head of AI" company Poland Czech Republic Romania',
]

LATAM_QUERIES = [
    '"Head of AI" company Brazil Mexico Argentina',
    '"Head of Generative AI" Latin America company',
    '"VP of AI" company LATAM Brazil Mexico',
    '"Director of AI" company Brazil startup 2024',
    '"Chief AI Officer" company Latin America',
    '"Head of Machine Learning" Brazil Mexico Colombia',
    '"Head of Gen AI" company LATAM',
    '"AI Product Lead" Brazil Mexico Argentina company',
    '"Head of AI" Colombia Chile Peru company',
    '"Head of Generative AI" Brazil tech company',
]

ALL_QUERIES = EU_QUERIES + LATAM_QUERIES

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger(__name__)


def human_delay(min_s=1.5, max_s=3.0):
    time.sleep(random.uniform(min_s, max_s))


class JobTitleDiscoveryAgent:
    def __init__(self):
        self.tavily = TavilyClient(api_key=TAVILY_API_KEY)
        self.claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        self.discovered = {}

    def discover(self, num_queries=25):
        log.info("=" * 55)
        log.info("BytePlus — Job Title Based Company Discovery")
        log.info("=" * 55)
        log.info(f"Running {num_queries} searches...\n")
        for i, query in enumerate(ALL_QUERIES[:num_queries], 1):
            log.info(f"[{i}/{num_queries}] {query}")
            try:
                results = self.tavily.search(query=query, search_depth="advanced", max_results=8, include_answer=True)
                before = len(self.discovered)
                self._extract(results, query)
                found = len(self.discovered) - before
                if found:
                    log.info(f"  -> {found} new companies")
                human_delay(1.5, 2.5)
            except Exception as e:
                log.warning(f"  Search failed: {e}")
        log.info(f"\nDiscovery complete -- {len(self.discovered)} unique companies\n")
        return list(self.discovered.values())

    def _extract(self, results, source_query):
        parts = []
        if results.get("answer"):
            parts.append(f"Summary: {results['answer']}")
        for r in results.get("results", []):
            parts.append(f"Title: {r.get('title', '')}\nURL: {r.get('url', '')}\nSnippet: {r.get('content', '')[:300]}")
        if not parts:
            return

        prompt = f"""Extract companies from these search results that employ people with senior AI titles.

Search query: "{source_query}"

Results:
{chr(10).join(parts[:10])}

Return ONLY a JSON array. Each object:
- "name": company name
- "website": domain only (not linkedin.com or news sites)
- "country": country if mentioned, else "Unknown"
- "title_found": the AI job title spotted
- "person_name": person's name if mentioned, else ""

Rules:
- Only real product/platform companies
- Only Europe, Israel, or Latin America
- Exclude Google, Meta, Microsoft, Amazon, Apple
- Return [] if nothing relevant
- Return ONLY the JSON array"""

        try:
            response = self.claude.messages.create(model="claude-opus-4-5", max_tokens=1500, messages=[{"role": "user", "content": prompt}])
            text = response.content[0].text.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
                text = text.strip()
            companies = json.loads(text)
            skip_domains = ["linkedin.com", "glassdoor.com", "indeed.com", "twitter.com", "x.com", "crunchbase.com", "techcrunch.com", "forbes.com", "bloomberg.com"]
            for c in companies:
                domain = c.get("website", "").lower().strip().rstrip("/")
                if not domain or any(s in domain for s in skip_domains):
                    continue
                country = c.get("country", "Unknown")
                if country != "Unknown" and country not in ALL_TARGET_COUNTRIES:
                    continue
                if domain not in self.discovered:
                    self.discovered[domain] = c
                    log.info(f"    + {c.get('name')} | {country} | {c.get('title_found', '')}")
        except Exception as e:
            log.warning(f"  Extraction error: {e}")

    def save(self, output_file="byteplus_jobtitle_prospects.csv"):
        if not self.discovered:
            log.warning("No companies to save.")
            return
        results = list(self.discovered.values())
        results.sort(key=lambda x: (x.get("country", "Unknown") == "Unknown", x.get("country", ""), x.get("name", "")))
        fields = ["name", "website", "country", "title_found", "person_name"]
        with open(output_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(results)
        log.info(f"Saved {len(results)} companies -> {Path(output_file).absolute()}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--queries", type=int, default=25)
    parser.add_argument("--output", type=str, default="byteplus_jobtitle_prospects.csv")
    args = parser.parse_args()
    agent = JobTitleDiscoveryAgent()
    agent.discover(num_queries=min(args.queries, len(ALL_QUERIES)))
    agent.save(output_file=args.output)


if __name__ == "__main__":
    main()
