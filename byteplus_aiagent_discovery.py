"""
BytePlus Seed LLM Prospector — Multi-LLM Companies, Europe + Israel
=====================================================================
Discovers companies offering multiple LLMs as a service across
Europe and Israel.

Output: byteplus_multillm_outreach.csv

Setup:
    pip3 install anthropic tavily-python

Usage:
    python3 byteplus_aiagent_discovery.py
    python3 byteplus_aiagent_discovery.py --queries 35 --output multillm_march.csv
    python3 byteplus_aiagent_discovery.py --input my_list.csv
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

DISCOVERY_QUERIES = [
    "multi-LLM platform company Europe model agnostic",
    "LLM gateway API company Europe multiple models",
    "LLM routing orchestration company Europe startup",
    "model agnostic AI platform Europe B2B",
    "AI platform supports OpenAI Anthropic Mistral Europe",
    "LLM proxy gateway company Europe funded",
    "multiple language model API company Europe",
    "LLM aggregator platform Europe startup",
    "AI model router company Europe B2B",
    "unified LLM API platform Europe startup",
    "LLM comparison evaluation platform Europe company",
    "AI platform multiple LLM providers Europe",
    "model switching AI company Europe product",
    "LLM abstraction layer company Europe startup",
    "AI infrastructure multiple models Europe funded",
    "LLM marketplace platform Europe company",
    "enterprise LLM management platform Europe",
    "AI model hub company Europe startup",
    "LLM orchestration middleware company Europe",
    "multi-model inference platform Europe startup",
    "AI platform OpenAI alternative models Europe",
    "LLM API aggregator company UK Germany France",
    "model agnostic AI infrastructure Israel Europe",
    "bring your own LLM platform Europe company",
    "AI platform model selection routing Europe startup",
    "LLM fallback failover platform Europe company",
    "AI cost optimisation multiple models Europe startup",
    "LLM benchmarking evaluation company Europe",
    "AI model management platform Europe B2B funded",
    "sovereign LLM platform Europe multiple models",
]

SEED_LLM_DESC = """Seed LLM is BytePlus's large language model API (part of ByteDance).
- Significantly lower cost per token at scale
- Comparable performance on reasoning and instruction-following
- No OpenAI vendor dependency
- Fast inference, production-ready API"""

PEER_REFERENCES = [
    "AI-native companies across Europe are switching to Seed to cut LLM costs by 40-60% vs GPT-4",
    "B2B SaaS companies building on Seed are reducing their OpenAI dependency while maintaining output quality",
    "companies running high-volume LLM workloads are moving to Seed for the cost advantage at scale",
]
_peer_idx = 0

def get_peer_ref():
    global _peer_idx
    ref = PEER_REFERENCES[_peer_idx % len(PEER_REFERENCES)]
    _peer_idx += 1
    return ref

EXCLUDED_KEYWORDS = [
    "aquaculture", "fish", "salmon", "biomedical", "protein design",
    "drug discovery", "clinical trial", "pharma", "agriculture", "livestock",
    "genomics", "pathology", "radiology", "medical imaging",
]

FRAMING = """
Key framing principles:
- Lead with direct value — cost savings or removing OpenAI dependency
- Never use buzzwords like revolutionise, game-changing, cutting-edge
- Never be sycophantic or over-complimentary
- Sound like a human, not a marketing email
- Do not mention ByteDance or TikTok unprompted
"""

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger(__name__)


def human_delay(min_s=1.5, max_s=3.0):
    time.sleep(random.uniform(min_s, max_s))


def is_excluded(company):
    text = (company.get("description", "") + " " + company.get("name", "")).lower()
    return any(kw in text for kw in EXCLUDED_KEYWORDS)


def load_known_domains(filepaths=None):
    known = set()
    csv_files = set()
    script_dir = Path(__file__).parent
    for f in script_dir.glob("byteplus_*.csv"):
        csv_files.add(f)
    if filepaths:
        for fp in filepaths:
            csv_files.add(Path(fp))
    for path in sorted(csv_files):
        if not path.exists():
            continue
        count_before = len(known)
        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                domain = row.get("website", "").lower().strip().rstrip("/")
                if domain:
                    known.add(domain)
        added = len(known) - count_before
        if added:
            log.info(f"  Excluded {added} domains from {path.name}")
    log.info(f"Total domains excluded: {len(known)}")
    return known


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
    def __init__(self, known_domains=None):
        self.tavily = TavilyClient(api_key=TAVILY_API_KEY)
        self.claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
        self.discovered = {}
        self.known_domains = known_domains or set()

    def discover(self, num_queries=10):
        log.info("=" * 55)
        log.info("BytePlus Seed LLM -- Multi-LLM Discovery")
        log.info("=" * 55)
        for i, query in enumerate(DISCOVERY_QUERIES[:num_queries], 1):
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
        prompt = f"""Extract B2B companies from these search results that offer multiple LLMs as a service.

Search query: "{source_query}"

Results:
{chr(10).join(parts[:10])}

Return ONLY a JSON array. Each object:
- "name": company name
- "website": domain only
- "country": European country or Israel, else "Unknown"
- "description": one sentence about their multi-LLM product
- "llm_signal": specific evidence they offer multiple LLMs

Rules: Only Europe/Israel, only real platform companies, return [] if nothing relevant. Return ONLY the JSON array."""

        try:
            response = self.claude.messages.create(model="claude-opus-4-5", max_tokens=1500, messages=[{"role": "user", "content": prompt}])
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
                if domain not in self.discovered and domain not in self.known_domains and not is_excluded(c):
                    self.discovered[domain] = c
                    log.info(f"    + {c.get('name')} | {country} | {c.get('llm_signal', '')}")
        except Exception as e:
            log.warning(f"  Extraction error: {e}")

    def research(self, name, website):
        query = f"{name} {website} AI agent LLM OpenAI GPT product funding"
        try:
            results = self.tavily.search(query=query, search_depth="advanced", max_results=5, include_answer=True)
            parts = []
            if results.get("answer"):
                parts.append(results["answer"])
            for r in results.get("results", []):
                parts.append(r.get("content", "")[:400])
            return "\n\n".join(parts[:5])
        except Exception as e:
            log.warning(f"  Research failed: {e}")
            return ""

    def extract_signals(self, name, website, description, llm_signal, raw_research):
        prompt = f"""Sales intelligence for a Seed LLM pitch to a multi-LLM platform company.

Company: {name}\nWebsite: {website}\nDescription: {description}\nKnown multi-LLM signal: {llm_signal}

Research:
{raw_research[:2000]}

Return ONLY a JSON object:
{{
  "what_they_build": "One specific sentence about their multi-LLM platform",
  "llm_usage": "Which LLMs do they currently offer or support?",
  "recent_news": "Most recent notable event or None found",
  "cost_angle": "How adding Seed LLM benefits their platform specifically",
  "best_pitch_angle": "cost_savings OR vendor_independence OR catalogue_expansion"
}}"""
        try:
            response = self.claude.messages.create(model="claude-opus-4-5", max_tokens=600, messages=[{"role": "user", "content": prompt}])
            text = response.content[0].text.strip()
            if text.startswith("```"):
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
                text = text.strip()
            return json.loads(text)
        except Exception as e:
            log.warning(f"  Signal extraction failed: {e}")
            return {"what_they_build": description, "llm_usage": llm_signal or "Not confirmed", "recent_news": "None found", "cost_angle": "Unknown", "best_pitch_angle": "cost_savings"}

    def draft_email(self, name, signals):
        pitch_angle = signals.get("best_pitch_angle", "cost_savings")
        peer_ref = get_peer_ref()
        if pitch_angle == "vendor_independence":
            angle_instruction = "Lead with vendor independence."
        elif pitch_angle == "catalogue_expansion":
            angle_instruction = "Lead with catalogue expansion — Seed LLM is a cost-effective addition to their model catalogue."
        else:
            angle_instruction = "Lead with cost savings."
        recent_hook = ""
        if signals.get("recent_news") and signals["recent_news"] != "None found":
            recent_hook = f"Recent context: {signals['recent_news']}"
        prompt = f"""You are Sam, enterprise sales manager at BytePlus. Write a cold email pitching Seed LLM.

{FRAMING}

Company: {name}\nWhat they build: {signals['what_they_build']}\nLLM usage: {signals['llm_usage']}\n{recent_hook}
Seed LLM: {SEED_LLM_DESC}\nAngle: {angle_instruction}\nPeer reference: {peer_ref}

Write: subject line + 4-5 sentence body + Thanks, Sam.
Return ONLY JSON: {{"subject": "...", "body": "..."}}"""
        try:
            response = self.claude.messages.create(model="claude-opus-4-5", max_tokens=600, messages=[{"role": "user", "content": prompt}])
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
        log.info(f"Processing {len(companies)} companies...\n")
        results = []
        for i, company in enumerate(companies, 1):
            name = company.get("name", "")
            website = company.get("website", "")
            description = company.get("description", "")
            country = company.get("country", "")
            llm_signal = company.get("llm_signal", "")
            log.info(f"[{i}/{len(companies)}] {name}")
            raw = self.research(name, website)
            human_delay(1.0, 2.0)
            signals = self.extract_signals(name, website, description, llm_signal, raw)
            human_delay(1.0, 2.0)
            email = self.draft_email(name, signals)
            human_delay(1.5, 2.5)
            results.append({"name": name, "website": website, "country": country, "what_they_build": signals.get("what_they_build", ""), "llm_usage": signals.get("llm_usage", ""), "recent_news": signals.get("recent_news", ""), "cost_angle": signals.get("cost_angle", ""), "pitch_angle": signals.get("best_pitch_angle", ""), "email_subject": email.get("subject", ""), "email_body": email.get("body", "")})
        self._save(results, output_file)

    def _save(self, results, output_file):
        if not results:
            return
        fields = ["name", "website", "country", "what_they_build", "llm_usage", "recent_news", "cost_angle", "pitch_angle", "email_subject", "email_body"]
        with open(output_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(results)
        log.info(f"\nSaved {len(results)} companies -> {Path(output_file).absolute()}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--queries", type=int, default=10)
    parser.add_argument("--input", type=str, default=None)
    parser.add_argument("--output", type=str, default="byteplus_multillm_outreach.csv")
    parser.add_argument("--exclude", type=str, nargs="+", default=None)
    args = parser.parse_args()
    known_domains = load_known_domains(args.exclude)
    agent = SeedLLMAgent(known_domains=known_domains)
    if args.input:
        companies = load_input_csv(args.input)
    else:
        companies = agent.discover(num_queries=min(args.queries, len(DISCOVERY_QUERIES)))
    if not companies:
        log.error("No companies to process.")
        exit(1)
    agent.process(companies, args.output)


if __name__ == "__main__":
    main()
