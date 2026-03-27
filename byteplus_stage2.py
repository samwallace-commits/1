"""
BytePlus Stage 2: Deep Research & Email Drafting
=================================================
Takes a Stage 0 CSV, researches each company, and drafts
a personalised cold email for each one.

Input:  Stage 0 CSV (byteplus_eu_prospects.csv or byteplus_latam_prospects.csv)
Output: byteplus_stage2_outreach.csv

Setup:
    pip3 install anthropic tavily-python pandas

Usage:
    python3 byteplus_stage2.py --input batch1_reviewed.csv
    python3 byteplus_stage2.py --input batch1_reviewed.csv --output outreach_march.csv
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
    print("Run: pip3 install anthropic tavily-python")
    exit(1)

# ── API Keys ──────────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]
TAVILY_API_KEY    = os.environ["TAVILY_API_KEY"]

# ── BytePlus Products ─────────────────────────────────────────────────────────
PRODUCTS = {
    "Seedream": "AI image generation API — generates high-quality images at scale from text or image inputs. Best for: gaming asset creation, e-commerce product imagery, creative content at volume.",
    "Seedance": "AI video generation API — generates short-form video from text or images. Best for: game trailers, ad creatives, product videos, social content at scale.",
    "Seed LLM": "Large language model API — powerful LLM for building AI-native products. Best for: AI assistants, content generation, intelligent automation, document processing.",
}

# ── Peer Social Proof ─────────────────────────────────────────────────────────
PEER_REFERENCES = {
    "Seedream": "platforms like Freepik and Fal are already using Seedream to generate images at scale",
    "Seedance": "companies like Freepik are using Seedance to power video generation at volume",
    "Seed LLM": "AI-native companies are using Seed to power their core product experiences",
}

# ── Email Framing ─────────────────────────────────────────────────────────────
FRAMING = """
Key framing principles:
- Position generative AI as revenue infrastructure, not creative tooling
- Lead with direct value — what specifically it does for them
- Use peer social proof to create competitive urgency
- Keep it professional but personable
- Never use buzzwords like 'revolutionise', 'game-changing', 'cutting-edge'
- Never be sycophantic or over-complimentary about their company
- Sound like a human, not a marketing email
"""

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(message)s",
    datefmt="%H:%M:%S"
)
log = logging.getLogger(__name__)


def human_delay(min_s=2.0, max_s=4.0):
    time.sleep(random.uniform(min_s, max_s))


def load_input_csv(filepath):
    """Load Stage 0 CSV."""
    path = Path(filepath)
    if not path.exists():
        log.error(f"Input file not found: {filepath}")
        exit(1)
    companies = []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("name") and row.get("website"):
                companies.append(row)
    log.info(f"Loaded {len(companies)} companies from {filepath}")
    return companies


class ResearchAndEmailAgent:
    def __init__(self):
        self.tavily = TavilyClient(api_key=TAVILY_API_KEY)
        self.claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    def research_company(self, name, website):
        """Pull four targeted research signals for a company."""
        log.info(f"  Researching: {name} ({website})")

        query = f"{name} {website} product launch funding AI 2024 2025"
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
        """Use Claude to extract the four key signals."""
        prompt = f"""You are a sales intelligence analyst. Extract four specific research signals about this company.

Company: {name}
Website: {website}
Description: {description}

Raw research:
{raw_research[:2000]}

Return ONLY a JSON object with exactly these four fields:
{{
  "what_they_build": "One specific sentence about their core product or feature — be concrete, not generic",
  "recent_news": "Most recent notable event in last 6 months (funding, product launch, new hire, partnership) — or 'None found' if nothing recent",
  "ai_usage": "Do they currently use or mention AI in their product? What specifically? — or 'Not mentioned' if unclear",
  "product_fit": "Which BytePlus product fits best (Seedream / Seedance / Seed LLM) and one sentence on the specific use case for this company"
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
                "recent_news": "None found",
                "ai_usage": "Not mentioned",
                "product_fit": "Seedream or Seedance — review manually"
            }

    def draft_email(self, name, signals):
        """Draft a personalised cold email from the four signals."""
        product_name = signals["product_fit"].split("—")[0].strip().split()[0]
        if product_name not in PRODUCTS:
            product_name = "Seedance"

        product_desc = PRODUCTS.get(product_name, PRODUCTS["Seedance"])
        peer_ref = PEER_REFERENCES.get(product_name, PEER_REFERENCES["Seedance"])

        recent_hook = ""
        if signals["recent_news"] and signals["recent_news"] != "None found":
            recent_hook = f"Recent context: {signals['recent_news']}"

        prompt = f"""You are Sam, an enterprise sales manager at BytePlus (part of ByteDance).
You are writing a cold outreach email to a prospect.

{FRAMING}

Company: {name}
What they build: {signals['what_they_build']}
Their AI usage: {signals['ai_usage']}
{recent_hook}
Best product fit: {signals['product_fit']}

BytePlus product to pitch: {product_name}
Product description: {product_desc}
Peer social proof: {peer_ref}

Write a cold email with:
- Subject line (concise, specific, no clickbait)
- Body: 4-5 sentences, direct value opening, one peer reference for urgency, clear CTA to book a call
- Sign off: Thanks, Sam.

Rules:
- Open with direct value — what specifically {product_name} does for a company like theirs
- Do NOT open with "I hope this finds you well" or any similar filler
- Do NOT be complimentary about their company
- Do NOT use the word "revolutionise", "game-changing", or "cutting-edge"
- Make it sound human, not like a marketing template
- The CTA should be a simple ask to book a short call

Return ONLY a JSON object:
{{
  "subject": "subject line here",
  "body": "full email body here"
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
            return {"subject": "Review manually", "body": "Email drafting failed — review manually."}

    def process(self, companies, output_file):
        """Run research and email drafting for all companies."""
        log.info("=" * 55)
        log.info("BytePlus — Stage 2: Research & Email Drafting")
        log.info("=" * 55)
        log.info(f"Processing {len(companies)} companies...\n")

        results = []

        for i, company in enumerate(companies, 1):
            name = company.get("name", "")
            website = company.get("website", "")
            description = company.get("description", "")
            country = company.get("country", "")

            log.info(f"[{i}/{len(companies)}] {name}")

            # Step 1: Research
            raw_research = self.research_company(name, website)
            human_delay(1.0, 2.0)

            # Step 2: Extract signals
            signals = self.extract_signals(name, website, description, raw_research)
            human_delay(1.0, 2.0)

            # Step 3: Draft email
            email = self.draft_email(name, signals)
            human_delay(1.5, 2.5)

            log.info(f"  ✓ Done — Product fit: {signals.get('product_fit', '').split('—')[0].strip()}")

            results.append({
                "name": name,
                "website": website,
                "country": country,
                "what_they_build": signals.get("what_they_build", ""),
                "recent_news": signals.get("recent_news", ""),
                "ai_usage": signals.get("ai_usage", ""),
                "product_fit": signals.get("product_fit", ""),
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
            "what_they_build", "recent_news", "ai_usage", "product_fit",
            "email_subject", "email_body"
        ]

        with open(output_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(results)

        log.info(f"\nSaved {len(results)} companies → {Path(output_file).absolute()}")
        log.info("Next step: review emails, add contacts via Apollo, then send.")


def main():
    parser = argparse.ArgumentParser(description="BytePlus Stage 2: Research & Email Drafting")
    parser.add_argument("--input", type=str, required=True,
                        help="Input CSV from Stage 0 (your manually reviewed list)")
    parser.add_argument("--output", type=str, default="byteplus_stage2_outreach.csv",
                        help="Output CSV filename")
    args = parser.parse_args()

    companies = load_input_csv(args.input)
    if not companies:
        log.error("No companies found in input CSV.")
        exit(1)

    agent = ResearchAndEmailAgent()
    agent.process(companies, args.output)


if __name__ == "__main__":
    main()
