"""
BytePlus Seed LLM Prospector — Multi-LLM Companies, Europe + Israel
=====================================================================
Discovers companies offering multiple LLMs as a service across
Europe and Israel — model aggregators, LLM gateways, AI platforms
supporting multiple models, and model-agnostic infrastructure.

These companies are ideal Seed LLM prospects because they are already
in the business of evaluating, routing, and reselling LLMs.

Output: byteplus_multillm_outreach.csv

Setup:
    pip3 install anthropic tavily-python

Usage:
    python3 byteplus_aiagent_discovery.py
    python3 byteplus_aiagent_discovery.py --queries 35 --output multillm_march.csv
    python3 byteplus_aiagent_discovery.py --input my_list.csv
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

# ── Target Geography ──────────────────────────────────────────────────────────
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

# ── Discovery Queries — Multi-LLM as a Service ───────────────────────────────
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

# ── Seed LLM Product Info ─────────────────────────────────────────────────────
SEED_LLM_DESC = """Seed LLM is BytePlus's large language model API (part of ByteDance).
Key advantages over OpenAI/GPT-4:
- Significantly lower cost per token at scale
- Comparable or superior performance on reasoning and instruction-following benchmarks
- No OpenAI vendor dependency — reduces single-vendor risk
- Fast inference, production-ready API
- Used by companies building AI-native products at scale"""

# ── Peer References (rotating) ────────────────────────────────────────────────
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


# ── Excluded Verticals ────────────────────────────────────────────────────────
EXCLUDED_KEYWORDS = [
    "aquaculture", "fish", "salmon", "biomedical", "protein design",
    "drug discovery", "clinical trial", "pharma", "agriculture", "livestock",
    "genomics", "pathology", "radiology", "medical imaging",
]

# ── Framing ───────────────────────────────────────────────────────────────────
FRAMING = """
Key framing principles:
- Lead with direct value — cost savings or removing OpenAI dependency
- Pick the stronger angle based on what you know about the company:
    * If they are a funded startup burning cash on OpenAI -> lead with cost
    * If they mention GPT-4 or OpenAI specifically -> lead with vendor independence
    * If unclear -> lead with cost, mention vendor risk as secondary
- Keep it specific to their product
- Never use buzzwords like revolutionise, game-changing, cutting-edge
- Never be sycophantic or over-complimentary
- Sound like a human, not a marketing email
- Do not mention ByteDance or TikTok unprompted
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


def load_known_domains(filepaths=None):
    """
    Load previously seen domains from:
    1. Any CSVs explicitly passed via --exclude
    2. Any byteplus_*.csv files in the same folder as this script (auto-detected)
    """
    known = set()
    csv_files = set()

    # Auto-detect all byteplus CSV outputs in the script's folder
    script_dir = Path(__file__).parent
    for f in script_dir.glob("byteplus_*.csv"):
        csv_files.add(f)

    # Also include any explicitly passed files
    if filepaths:
        for fp in filepaths:
            csv_files.add(Path(fp))

    if not csv_files:
        return known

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

    log.info(f"Total domains excluded from previous runs: {len(known)}")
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

    # ── Stage 0: Discovery ────────────────────────────────────────────────────

    def discover(self, num_queries=10):
        log.info("=" * 55)
        log.info("BytePlus Seed LLM -- EUI Discovery")
        log.info("=" * 55)
        log.info(f"Running {num_queries} searches...\n")

        for i, query in enumerate(DISCOVERY_QUERIES[:num_queries], 1):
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
            parts.append(
                f"Title: {r.get('title', '')}\n"
                f"URL: {r.get('url', '')}\n"
                f"Snippet: {r.get('content', '')[:300]}"
            )
        if not parts:
            return

        prompt = f"""Extract B2B companies from these search results that offer multiple LLMs as a service — platforms, gateways, routers, aggregators, or infrastructure that lets customers access or switch between multiple language models.

Search query: "{source_query}"

Results:
{chr(10).join(parts[:10])}

Return ONLY a JSON array. Each object:
- "name": company name
- "website": domain only (e.g. company.com)
- "country": European country or Israel if mentioned, else "Unknown"
- "description": one sentence about what their multi-LLM product or platform does
- "llm_signal": specific evidence they offer multiple LLMs (e.g. "supports OpenAI + Anthropic + Mistral", "LLM gateway", "model-agnostic routing", "unified LLM API")

Rules:
- Only real product or platform companies — no pure consultancies, news sites, or directories
- Only companies based in Europe or Israel
- Must be offering, routing, aggregating, or managing multiple LLMs as part of their product
- Exclude companies that only use a single LLM internally
- Exclude globally dominant companies like Google, Microsoft, Salesforce
- Return [] if no relevant companies found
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
                if domain not in self.discovered and domain not in self.known_domains and not is_excluded(c):
                    self.discovered[domain] = c
                    log.info(f"    + {c.get('name')} | {country} | {c.get('llm_signal', '')}")
                elif domain in self.known_domains:
                    log.info(f"    ~ Skipped (already seen): {domain}")
        except json.JSONDecodeError:
            log.warning("  Could not parse response as JSON")
        except Exception as e:
            log.warning(f"  Extraction error: {e}")

    # ── Stage 2: Research + Email ─────────────────────────────────────────────

    def research(self, name, website):
        query = f"{name} {website} AI agent LLM OpenAI GPT product funding"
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

    def extract_signals(self, name, website, description, llm_signal, raw_research):
        prompt = f"""You are a sales intelligence analyst for BytePlus. Research this multi-LLM platform company for a Seed LLM pitch.

Company: {name}
Website: {website}
Description: {description}
Known multi-LLM signal: {llm_signal}

Raw research:
{raw_research[:2000]}

Return ONLY a JSON object:
{{
  "what_they_build": "One specific sentence about their multi-LLM platform or service, be concrete",
  "llm_usage": "Which LLMs do they currently offer or support? Be specific (e.g. GPT-4, Claude, Mistral, Llama etc.)",
  "recent_news": "Most recent notable event in last 6 months (funding, launch, hire) or None found",
  "cost_angle": "As a platform offering multiple LLMs, adding Seed LLM expands their catalogue and gives their customers a cost-effective alternative — be specific about the opportunity",
  "best_pitch_angle": "cost_savings OR vendor_independence OR catalogue_expansion, which is the strongest angle for this company and why in one sentence"
}}

Be specific and factual. Do not invent. Return ONLY the JSON object."""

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
                "llm_usage": llm_signal or "Not confirmed",
                "recent_news": "None found",
                "cost_angle": "Unknown",
                "best_pitch_angle": "cost_savings"
            }

    def draft_email(self, name, signals):
        pitch_angle = signals.get("best_pitch_angle", "cost_savings")
        peer_ref = get_peer_ref()

        if pitch_angle == "vendor_independence":
            angle_instruction = "Lead with vendor independence -- they are already offering multiple LLMs, adding Seed LLM reduces their customers' dependency on any single provider."
        elif pitch_angle == "catalogue_expansion":
            angle_instruction = "Lead with catalogue expansion -- they are in the business of offering LLM choice, and Seed LLM is a high-performance, cost-effective addition that gives their customers another option."
        else:
            angle_instruction = "Lead with cost savings -- Seed LLM gives their platform a significantly cheaper model option to offer customers running high-volume workloads."

        recent_hook = ""
        if signals.get("recent_news") and signals["recent_news"] != "None found":
            recent_hook = f"Recent context to reference if natural: {signals['recent_news']}"

        prompt = f"""You are Sam, an enterprise sales manager at BytePlus (part of ByteDance).
Write a cold outreach email pitching Seed LLM to this company.

{FRAMING}

Company: {name}
What they build: {signals['what_they_build']}
Their LLM usage: {signals['llm_usage']}
{recent_hook}

Seed LLM product info:
{SEED_LLM_DESC}

Pitch angle: {angle_instruction}
Peer social proof: {peer_ref}

Write a cold email:
- Subject line (specific, no clickbait)
- Body: 4-5 sentences, direct value opening referencing their agent product specifically, one peer reference, CTA to book a 15-minute call
- Sign off: Thanks, Sam.

Rules:
- Do NOT open with I hope this finds you well or any filler
- Do NOT mention ByteDance or TikTok
- Do NOT be complimentary about their company
- Reference their specific AI agent product — agents are expensive to run at scale, this is the hook
- Sound human, not like a marketing template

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

    # ── Run ───────────────────────────────────────────────────────────────────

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

            log.info(f"  Done -- Angle: {signals.get('best_pitch_angle', '')} | {signals.get('recent_news', 'No news')[:60]}")

            results.append({
                "name": name,
                "website": website,
                "country": country,
                "what_they_build": signals.get("what_they_build", ""),
                "llm_usage": signals.get("llm_usage", ""),
                "recent_news": signals.get("recent_news", ""),
                "cost_angle": signals.get("cost_angle", ""),
                "pitch_angle": signals.get("best_pitch_angle", ""),
                "email_subject": email.get("subject", ""),
                "email_body": email.get("body", ""),
            })

        self._save(results, output_file)

    def _save(self, results, output_file):
        if not results:
            log.warning("No results to save.")
            return

        fields = [
            "name", "website", "country",
            "what_they_build", "llm_usage", "recent_news",
            "cost_angle", "pitch_angle",
            "email_subject", "email_body"
        ]

        with open(output_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(results)

        log.info(f"\nSaved {len(results)} companies -> {Path(output_file).absolute()}")
        log.info("Next step: review emails, add contacts via Apollo, then send.")


def main():
    parser = argparse.ArgumentParser(description="BytePlus AI Agent Company Discovery -- Europe + Israel")
    parser.add_argument("--queries", type=int, default=10,
                        help="Discovery searches to run (default: 10, max: 25). Ignored if --input is set.")
    parser.add_argument("--input", type=str, default=None,
                        help="Skip discovery -- use your own CSV (needs name, website, country, description columns)")
    parser.add_argument("--output", type=str, default="byteplus_multillm_outreach.csv",
                        help="Output CSV filename")
    parser.add_argument("--exclude", type=str, nargs="+", default=None,
                        help="One or more previous output CSVs to exclude already-seen companies. "
                             "e.g. --exclude batch1.csv batch2.csv")
    args = parser.parse_args()

    known_domains = load_known_domains(args.exclude)
    agent = SeedLLMAgent(known_domains=known_domains)

    if args.input:
        log.info(f"Using provided input list: {args.input}")
        companies = load_input_csv(args.input)
    else:
        companies = agent.discover(num_queries=min(args.queries, len(DISCOVERY_QUERIES)))

    if not companies:
        log.error("No companies to process.")
        exit(1)

    agent.process(companies, args.output)


if __name__ == "__main__":
    main()
