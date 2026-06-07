"""
Vocallabs Automated Cold-Outreach Pipeline
==========================================
Input  : one seed company domain (e.g. "wise.com")
Stages : Ocean -> Prospeo -> Eazyreach -> Brevo
Output : personalized emails sent to decision-makers at lookalike companies
"""

import sys
import argparse

# Reconfigure stdout to support UTF-8/Unicode characters on modern terminals
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

# Fallback wrapper to guarantee execution never crashes on old CP1252/ASCII terminals
def safe_print(*args, **kwargs):
    sep = kwargs.get('sep', ' ')
    text = sep.join(str(arg) for arg in args)
    try:
        sys.stdout.write(text + kwargs.get('end', '\n'))
        sys.stdout.flush()
    except UnicodeEncodeError:
        # Strip non-BMP characters (emojis) and replace unencodable characters
        encoding = sys.stdout.encoding or 'ascii'
        cleaned_text = "".join(c if ord(c) < 65536 else "?" for c in text)
        try:
            sys.stdout.write(cleaned_text.encode(encoding, errors='replace').decode(encoding) + kwargs.get('end', '\n'))
            sys.stdout.flush()
        except Exception:
            # Last-resort fallback: strip all non-ASCII
            sys.stdout.write(text.encode('ascii', errors='ignore').decode('ascii') + kwargs.get('end', '\n'))
            sys.stdout.flush()

# Override built-in print for this file
print = safe_print

from services.ocean      import find_similar_companies
from services.prospeo    import find_decision_makers
from services.eazyreach  import resolve_emails_bulk
from services.brevo      import send_outreach_bulk

# Only these seniorities get emailed — filters out Seniors/Analysts
SENIOR_SENIORITIES = {"C-Suite", "Vice President", "Founder/Owner", "Director"}

# ── Helpers ──────────────────────────────────────────────
def print_stage(n, title):
    print(f"\n{'='*55}")
    print(f"  STAGE {n}: {title}")
    print(f"{'='*55}")

def is_decision_maker(person: dict) -> bool:
    return person.get("seniority", "") in SENIOR_SENIORITIES

def safety_checkpoint(contacts: list[dict]) -> bool:
    print(f"\n{'─'*55}")
    print(f"  ⚠️   SAFETY CHECKPOINT — {len(contacts)} email(s) queued")
    print(f"{'─'*55}")
    for i, c in enumerate(contacts, 1):
        print(f"  {i:>2}. {c.get('full_name','Unknown'):<28}"
              f"  {c.get('seniority',''):<16}"
              f"  {c.get('email','')}")
    print(f"{'─'*55}")
    answer = input("\nSend all emails? [y/N]: ").strip().lower()
    return answer == "y"

# ── Pipeline ─────────────────────────────────────────────
def run_pipeline(seed_domain: str, max_companies: int, max_contacts: int):
    print(f"\n🚀  Starting pipeline for seed domain: {seed_domain}\n")

    # Stage 1: Lookalike companies
    print_stage(1, "Finding lookalike companies (Ocean / CUFinder)")
    companies = find_similar_companies(seed_domain)
    if not companies:
        print("❌  No lookalike companies found. Exiting.")
        sys.exit(1)

    companies = companies[:max_companies]
    print(f"\n→ Processing {len(companies)} companies:")
    for c in companies:
        print(f"    • {c['name']} ({c['domain']})")

    # Stage 2: Decision-makers
    print_stage(2, "Finding decision-makers (Prospeo)")
    all_persons = []
    for company in companies:
        persons = find_decision_makers(company["domain"])
        # Filter to true decision-makers only, cap per company
        decision_makers = [p for p in persons if is_decision_maker(p)]
        all_persons.extend(decision_makers[:max_contacts])

    if not all_persons:
        print("❌  No decision-makers found. Exiting.")
        sys.exit(1)

    print(f"\n→ Total decision-makers found: {len(all_persons)}")

    # Stage 3: Email resolution
    print_stage(3, "Resolving work emails (Eazyreach)")
    enriched_contacts = resolve_emails_bulk(all_persons)
    if not enriched_contacts:
        print("❌  No verified emails resolved. Exiting.")
        sys.exit(1)

    print(f"\n→ Contacts with verified emails: {len(enriched_contacts)}")

    # Safety checkpoint
    confirmed = safety_checkpoint(enriched_contacts)
    if not confirmed:
        print("\n⛔  Aborted by user. No emails sent.")
        sys.exit(0)

    # Stage 4: Send outreach
    print_stage(4, "Sending outreach emails (Brevo)")
    summary = send_outreach_bulk(enriched_contacts)

    print(f"\n✅  Pipeline complete!")
    print(f"    Sent:   {summary['sent']}")
    print(f"    Failed: {summary['failed']}")

# ── Entry point ──────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Vocallabs Cold-Outreach Automation Pipeline CLI")
    parser.add_argument("seed_domain", help="Seed domain to find similar companies for (e.g. wise.com)")
    parser.add_argument("-c", "--max-companies", type=int, default=5, help="Max similar companies to process (default: 5)")
    parser.add_argument("-m", "--max-contacts", type=int, default=3, help="Max contacts to email per company (default: 3)")

    args = parser.parse_args()

    seed = args.seed_domain.strip().lower()
    seed = seed.replace("https://", "").replace("http://", "").rstrip("/")

    run_pipeline(seed, args.max_companies, args.max_contacts)


