import argparse
import csv
import logging
import time
import random
import sys
from datetime import datetime
from pathlib import Path

try:
    import pandas as pd
    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError
except ImportError:
    print("Missing dependencies. Please run:")
    print("  pip install playwright pandas")
    print("  playwright install chromium")
    sys.exit(1)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(f"sf_automation_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"),
    ],
)
log = logging.getLogger(__name__)

DUPLICATE_KEYWORDS = [
    "duplicate",
    "already exists",
    "similar account",
    "matching account",
    "potential duplicate",
    "existing account",
]

EUROPEAN_COUNTRIES = {
    "albania", "andorra", "austria", "belarus", "belgium", "bosnia and herzegovina",
    "bulgaria", "croatia", "cyprus", "czech republic", "denmark", "estonia",
    "finland", "france", "germany", "greece", "hungary", "iceland", "ireland",
    "israel", "italy", "latvia", "liechtenstein", "lithuania", "luxembourg",
    "malta", "moldova", "monaco", "montenegro", "netherlands", "north macedonia",
    "norway", "poland", "portugal", "romania", "russia", "san marino", "serbia",
    "slovakia", "slovenia", "spain", "sweden", "switzerland", "ukraine",
    "united kingdom", "vatican city", "kosovo"
}


def human_delay(min_s=0.8, max_s=2.2):
    time.sleep(random.uniform(min_s, max_s))


def normalise(text):
    return text.strip().lower()


def is_crossborder(billing_country):
    return normalise(billing_country) not in EUROPEAN_COUNTRIES


def load_companies(csv_path):
    path = Path(csv_path)
    if not path.exists():
        log.error(f"CSV file not found: {csv_path}")
        sys.exit(1)
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]
    required = {"account name", "billing country", "website url"}
    missing = required - set(df.columns)
    if missing:
        log.error(f"CSV is missing columns: {missing}")
        sys.exit(1)
    df = df.fillna("")
    companies = df.to_dict(orient="records")
    log.info(f"Loaded {len(companies)} companies from {csv_path}")
    return companies


class SalesforceAutomation:

    def __init__(self, instance="https://login.salesforce.com"):
        self.instance = instance.rstrip("/")
        self.page = None
        self.browser = None
        self.context = None
        self.results = []

    def login(self):
        log.info("Opening Salesforce - please log in and complete MFA.")
        self.page.goto(f"{self.instance}/lightning/page/home")

        log.info("Waiting for you to log in - you have 3 minutes...")
        try:
            self.page.wait_for_function(
                "window.location.href.includes('lightning') || window.location.href.includes('salesforce.com/home')",
                timeout=180_000
            )
            human_delay(2.0, 3.0)
        except Exception:
            log.error("Login timed out.")
            sys.exit(1)

        # Check for Continue button on display flow
        log.info("Checking for Continue button...")
        deadline = time.time() + 15
        while time.time() < deadline:
            try:
                btn = self.page.locator("button:has-text('Continue')").first
                if btn.is_visible(timeout=2_000):
                    btn.click()
                    human_delay(2.0, 3.0)
                    log.info("Clicked Continue - waiting for homepage...")
                    self.page.wait_for_url("**/lightning/page/home**", timeout=30_000)
                    break
            except Exception:
                pass
            time.sleep(1)

        log.info("Logged in - starting automation.")

    def go_to_home(self):
        self.page.goto(f"{self.instance}/lightning/page/home")
        human_delay(2.0, 3.0)

    def account_exists(self, account_name, billing_country):
        log.info(f"  Checking: '{account_name}' / '{billing_country}'")
        try:
            self.go_to_home()

            # Click the search button to open search
            search_btn = self.page.locator("button[title='Search']").first
            search_btn.wait_for(state="visible", timeout=10_000)
            search_btn.click()
            human_delay(0.5, 0.8)

            # Type in search box
            search_bar = self.page.locator("input[type='search'][placeholder='Search...']").first
            search_bar.wait_for(state="visible", timeout=10_000)
            search_bar.click()
            human_delay(0.3, 0.5)
            search_bar.fill(account_name)
            human_delay(0.5, 1.0)
            search_bar.press("Enter")
            human_delay(3.0, 4.0)

            rows = self.page.locator("tr[class*='dataRow'], tbody tr").all()
            for row in rows:
                try:
                    row_text = normalise(row.inner_text())
                except Exception:
                    continue
                if normalise(account_name) in row_text and normalise(billing_country) in row_text:
                    log.info(f"  EXISTS: '{account_name}' / '{billing_country}'")
                    return True, "Matched by name and country"
                if normalise(account_name) in row_text and normalise(billing_country) not in row_text:
                    log.info(f"  Name matches but country differs - treating as new.")

        except Exception as e:
            log.debug(f"  Search error: {e}")

        log.info(f"  NOT FOUND - will create.")
        return False, ""

    def _check_for_duplicate_alert(self):
        page_text = normalise(self.page.content())
        for keyword in DUPLICATE_KEYWORDS:
            if keyword in page_text:
                log.warning(f"  Duplicate alert: '{keyword}'")
                return True
        try:
            modal = self.page.locator(
                "div[class*='modal'], div[role='alertdialog'], section[class*='modal']"
            ).first
            if modal.is_visible():
                modal_text = normalise(modal.inner_text())
                for keyword in DUPLICATE_KEYWORDS:
                    if keyword in modal_text:
                        return True
        except Exception:
            pass
        return False

    def _cancel_duplicate(self):
        for selector in ["button:has-text('Cancel')", "a:has-text('Cancel')", "button[title='Cancel']"]:
            try:
                btn = self.page.locator(selector).first
                if btn.is_visible():
                    if "cancel" in normalise(btn.inner_text()):
                        btn.click()
                        human_delay(1.0, 2.0)
                        log.info("  Cancelled duplicate - moving on.")
                        return
            except Exception:
                continue
        self.page.keyboard.press("Escape")
        human_delay(1.0, 1.5)

    def handle_crossborder(self):
        """
        Handle the crossborder approval flow:
        1. Click Submit for Approval on the account page
        2. New tab opens - click Authorize on Feishu
        3. Fill in the CBR form - type 'working' and 'na'
        4. Click Submit
        5. Close new tab and return to Salesforce tab
        """
        log.info("  Crossborder approval required - starting flow...")

        try:
            # Click Submit for Approval
            submit_btn = self.page.locator("button:has-text('Submit for Approval')").first
            submit_btn.wait_for(state="visible", timeout=10_000)
            submit_btn.click()
            log.info("  Clicked Submit for Approval.")
            human_delay(3.0, 5.0)

            # Wait for new tab to open
            new_page = None
            deadline = time.time() + 15
            while time.time() < deadline:
                pages = self.context.pages
                if len(pages) > 1:
                    new_page = pages[-1]
                    break
                time.sleep(1)

            if not new_page:
                log.warning("  New tab did not open - crossborder flow failed.")
                return False

            log.info(f"  New tab opened: {new_page.url}")
            new_page.bring_to_front()
            human_delay(2.0, 3.0)

            # Click Authorize on Feishu page if present
            try:
                authorize_btn = new_page.locator("button:has-text('Authorize')").first
                if authorize_btn.is_visible(timeout=8_000):
                    authorize_btn.click()
                    log.info("  Clicked Authorize on Feishu.")
                    human_delay(3.0, 5.0)
            except Exception:
                log.debug("  No Authorize button found - may have already authorized.")

            # Wait for CBR form to load
            log.info("  Waiting for CBR form...")
            human_delay(3.0, 5.0)

            # Fill Customer follow-up statement with 'working'
            try:
                followup_field = new_page.locator(
                    "textarea, input[placeholder*='input more information'], "
                    "textarea[placeholder*='input more information']"
                ).first
                if not followup_field.is_visible(timeout=5_000):
                    # Try finding by label proximity
                    followup_field = new_page.locator("textarea").nth(0)
                followup_field.click()
                human_delay(0.3, 0.5)
                followup_field.fill("working")
                human_delay(0.5, 0.8)
                log.info("  Filled Customer follow-up statement: 'working'")
            except Exception as e:
                log.warning(f"  Could not fill follow-up statement: {e}")

            # Fill Outstanding invoice numbers with 'na'
            try:
                invoice_field = new_page.locator("textarea").nth(1)
                invoice_field.click()
                human_delay(0.3, 0.5)
                invoice_field.fill("na")
                human_delay(0.5, 0.8)
                log.info("  Filled Outstanding invoices: 'na'")
            except Exception as e:
                log.warning(f"  Could not fill invoice field: {e}")

            # Click Submit
            try:
                submit = new_page.locator("button:has-text('Submit')").first
                submit.wait_for(state="visible", timeout=5_000)
                submit.click()
                human_delay(3.0, 5.0)
                log.info("  Submitted CBR form.")
            except Exception as e:
                log.warning(f"  Could not click Submit: {e}")

            # Close new tab and return to Salesforce
            new_page.close()
            self.page.bring_to_front()
            log.info("  Closed CBR tab - back to Salesforce.")
            human_delay(1.0, 2.0)
            return True

        except Exception as e:
            log.error(f"  Crossborder flow error: {e}")
            return False

    def create_account(self, company):
        account_name = str(company["account name"]).strip()
        billing_country = str(company["billing country"]).strip()
        website_url = str(company["website url"]).strip()
        industry = "Technology"
        crossborder = is_crossborder(billing_country)

        if crossborder:
            log.info(f"  Creating: '{account_name}' ({billing_country}) [CROSSBORDER]")
        else:
            log.info(f"  Creating: '{account_name}' ({billing_country})")

        try:
            self.page.goto(f"{self.instance}/lightning/o/Account/new")
            human_delay(3.0, 5.0)

            # Select Customer and click Next
            try:
                customer_option = self.page.locator(
                    "input[value='Customer'], label:has-text('Customer')"
                ).first
                if customer_option.is_visible(timeout=8_000):
                    customer_option.click()
                    human_delay(0.5, 1.0)
                next_btn = self.page.locator(
                    "button:has-text('Next'), button[name='Next']"
                ).first
                if next_btn.is_visible(timeout=5_000):
                    next_btn.click()
                    log.info("  Selected Customer, clicked Next.")
                    human_delay(4.0, 6.0)
            except Exception:
                log.debug("  No record type screen.")

            # Wait for form
            log.info("  Waiting for form...")
            try:
                self.page.wait_for_selector(
                    "input[name='Name']", state="visible", timeout=60_000
                )
                human_delay(1.0, 2.0)
            except Exception:
                log.error("  Form timed out.")
                return "error", "Form timed out"

            # Account Name
            name_field = self.page.locator("input[name='Name']").first
            name_field.click()
            human_delay(0.3, 0.5)
            name_field.fill(account_name)
            human_delay(0.5, 0.8)
            log.info(f"  Account Name: '{account_name}'")

            # Website
            try:
                website_field = self.page.locator("input[name='Website']").first
                if website_field.is_visible(timeout=3_000):
                    website_field.click()
                    human_delay(0.2, 0.4)
                    website_field.fill(website_url)
                    human_delay(0.3, 0.5)
                    log.info(f"  Website: '{website_url}'")
            except Exception:
                pass

            # Industry - Lightning combobox
            industry_filled = False
            try:
                industry_btn = self.page.locator("button[aria-label='Industry']").first
                industry_btn.scroll_into_view_if_needed()
                human_delay(0.5, 0.8)
                industry_btn.click()
                human_delay(0.8, 1.2)
                option = self.page.locator("span[title='Technology']").first
                option.wait_for(state="visible", timeout=5_000)
                option.click()
                human_delay(0.3, 0.6)
                industry_filled = True
            except Exception as e:
                log.warning(f"  Industry error: {e}")

            if not industry_filled:
                log.warning("  Could not set Industry to 'Technology'")
            else:
                log.info("  Industry set to: 'Technology'")

            # Billing Country - Lightning combobox
            country_filled = False
            try:
                country_input = self.page.locator("input[aria-label='Billing Country']").first
                country_input.scroll_into_view_if_needed()
                human_delay(0.5, 0.8)
                country_input.click()
                human_delay(0.8, 1.2)
                option = self.page.locator(f"span[title='{billing_country}']").first
                option.wait_for(state="visible", timeout=5_000)
                option.click()
                human_delay(0.3, 0.6)
                country_filled = True
            except Exception as e:
                log.warning(f"  Billing Country error: {e}")

            if not country_filled:
                log.warning(f"  Could not set Billing Country.")
            else:
                log.info(f"  Billing Country: '{billing_country}'")

            # Save
            self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            human_delay(0.5, 1.0)
            save_btn = self.page.locator("button:has-text('Save')").last
            save_btn.scroll_into_view_if_needed()
            human_delay(0.5, 0.8)
            save_btn.click()
            human_delay(4.0, 6.0)

            # Check for duplicate
            if self._check_for_duplicate_alert():
                self._cancel_duplicate()
                self.go_to_home()
                return "duplicate", "Flagged as duplicate - exists in another region"

            if "/Account/" in self.page.url and "/new" not in self.page.url:
                log.info(f"  Created: '{account_name}' -> {self.page.url}")

                # Handle crossborder if needed
                if crossborder:
                    try:
                        banner = self.page.locator(
                            "text=outside of your area of responsibility"
                        ).first
                        if banner.is_visible(timeout=5_000):
                            cbr_success = self.handle_crossborder()
                            if cbr_success:
                                self.go_to_home()
                                return "created_cbr", self.page.url
                            else:
                                self.go_to_home()
                                return "created_cbr_failed", "Account created but CBR approval failed"
                    except Exception:
                        log.debug("  No crossborder banner found.")

                self.go_to_home()
                return "created", self.page.url

            human_delay(2.0, 3.0)
            if self._check_for_duplicate_alert():
                self._cancel_duplicate()
                self.go_to_home()
                return "duplicate", "Flagged as duplicate on second check"

            log.warning(f"  Save unclear - URL: {self.page.url}")
            return "error", f"Did not redirect. URL: {self.page.url}"

        except Exception as e:
            log.error(f"  Error: {e}")
            return "error", str(e)

    def run(self, companies):
        with sync_playwright() as p:
            self.browser = p.chromium.launch(headless=False)
            self.context = self.browser.new_context(viewport={"width": 1440, "height": 900})
            self.page = self.context.new_page()

            try:
                self.login()

                for i, company in enumerate(companies, 1):
                    account_name = str(company.get("account name", "")).strip()
                    billing_country = str(company.get("billing country", "")).strip()

                    if not account_name:
                        self._record(company, "skipped", "Empty account name")
                        continue

                    log.info(f"\n[{i}/{len(companies)}] '{account_name}' / '{billing_country}'")

                    exists, reason = self.account_exists(account_name, billing_country)
                    if exists:
                        self._record(company, "exists", reason)
                        continue

                    status, detail = self.create_account(company)
                    self._record(company, status, detail)

            finally:
                self._write_results()
                self.browser.close()

    def _record(self, company, status, note):
        self.results.append({
            "account name":    company.get("account name", ""),
            "billing country": company.get("billing country", ""),
            "website url":     company.get("website url", ""),
            "industry":        "Technology",
            "status":          status,
            "note":            note,
            "timestamp":       datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })

    def _write_results(self):
        output_file = f"results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        with open(output_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=[
                "account name", "billing country", "website url",
                "industry", "status", "note", "timestamp"
            ])
            writer.writeheader()
            writer.writerows(self.results)

        counts = {}
        for r in self.results:
            counts[r["status"]] = counts.get(r["status"], 0) + 1

        meanings = {
            "created":          "Created successfully",
            "created_cbr":      "Created + crossborder approval submitted",
            "created_cbr_failed": "Created but CBR approval failed - check manually",
            "exists":           "Matched by name and country, skipped",
            "duplicate":        "SF flagged duplicate - exists in another region",
            "skipped":          "Row skipped",
            "error":            "Unexpected failure - check log",
        }

        log.info("\n" + "=" * 58)
        log.info("RUN COMPLETE")
        log.info("=" * 58)
        for status, count in sorted(counts.items()):
            log.info(f"  {status.upper():<20}  {count:<6}  {meanings.get(status, '')}")
        log.info(f"\nResults saved to: {output_file}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv",      required=True)
    parser.add_argument("--instance", default="https://login.salesforce.com")
    args = parser.parse_args()

    companies = load_companies(args.csv)
    automation = SalesforceAutomation(instance=args.instance)
    automation.run(companies)


if __name__ == "__main__":
    main()