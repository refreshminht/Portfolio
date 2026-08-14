#!/usr/bin/env python3

import argparse
import csv
import os
import sys
import time
import requests
from collections import defaultdict

FEC_BASE = "https://api.open.fec.gov/v1"

LIMITS = {
    2024: 3300.00,
    2026: 3500.00,
}


def api_get(path, api_key, params=None, retries=8):
    params = dict(params or {})
    params["api_key"] = api_key

    url = f"{FEC_BASE}{path}"

    for attempt in range(retries):
        try:
            response = requests.get(
                url,
                params=params,
                timeout=90
            )
        except requests.RequestException as e:
            wait = 5 * (attempt + 1)
            print(f"Network error. Waiting {wait} seconds...")
            time.sleep(wait)
            continue

        if response.status_code == 429:
            wait = 10 * (attempt + 1)
            print(f"Rate limited. Waiting {wait} seconds...")
            time.sleep(wait)
            continue

        if response.status_code == 422:
            try:
                body = response.json()
                error_code = body.get("error", {}).get("code", "")
                if error_code == "OVER_RATE_LIMIT":
                    wait = 10 * (attempt + 1)
                    print(f"Rate limited. Waiting {wait} seconds...")
                    time.sleep(wait)
                    continue
            except Exception:
                pass

        if response.status_code >= 400:
            try:
                print(response.json(), file=sys.stderr)
            except Exception:
                print(response.text, file=sys.stderr)

            response.raise_for_status()

        return response.json()

    raise RuntimeError("FEC API request failed after multiple attempts.")


def paginate(path, api_key, params):
    page = 1

    while True:
        request_params = dict(params)
        request_params["page"] = page
        request_params["per_page"] = 100

        data = api_get(
            path,
            api_key,
            request_params
        )

        results = data.get("results", [])

        if not results:
            break

        for record in results:
            yield record

        pagination = data.get("pagination", {})

        pages = pagination.get("pages")

        if pages is not None and page >= pages:
            break

        if len(results) < 100:
            break

        page += 1


def find_candidate(name, cycle, api_key):

    matches = []

    # IMPORTANT:
    # Only search House and Senate.
    # This prevents presidential candidates
    # from being selected.

    for office in ["H", "S"]:

        data = api_get(
            "/candidates/search/",
            api_key,
            {
                "q": name,
                "cycle": cycle,
                "office": office,
                "per_page": 20,
            }
        )

        matches.extend(
            data.get("results", [])
        )

    if not matches:
        print(
            f"No House/Senate candidate found for "
            f"'{name}' in {cycle}"
        )
        return None

    search_words = set(
        name.upper()
        .replace(",", "")
        .split()
    )

    def score(candidate):

        candidate_name = (
            candidate.get("name", "")
            .upper()
            .replace(",", "")
        )

        candidate_words = set(
            candidate_name.split()
        )

        overlap = len(
            search_words & candidate_words
        )

        inactive = candidate.get(
            "candidate_inactive",
            False
        )

        return (
            overlap,
            not inactive
        )

    matches.sort(
        key=score,
        reverse=True
    )

    candidate = matches[0]

    result = {
        "candidate_id": candidate.get(
            "candidate_id"
        ),
        "candidate_name": candidate.get(
            "name"
        ),
        "office": candidate.get(
            "office_full"
        ),
    }

    print(
        f"Resolved '{name}' -> "
        f"{result['candidate_id']} "
        f"({result['candidate_name']}, "
        f"{result['office']})"
    )

    return result


def get_principal_committees(
    candidate_id,
    api_key
):

    data = api_get(
        f"/candidate/{candidate_id}/committees/",
        api_key,
        {
            "per_page": 100
        }
    )

    committees = []

    for committee in data.get(
        "results",
        []
    ):

        if committee.get(
            "designation"
        ) == "P":

            committee_id = committee.get(
                "committee_id"
            )

            if committee_id:
                committees.append(
                    committee_id
                )

    return list(
        dict.fromkeys(committees)
    )


def fetch_contributions(
    committee_id,
    cycle,
    api_key
):

    params = {
        "committee_id": committee_id,
        "two_year_transaction_period": cycle,
        "is_individual": "true",
    }

    yield from paginate(
        "/schedules/schedule_a/",
        api_key,
        params
    )


def get_first_last(record):

    first = (
        record.get(
            "contributor_first_name"
        )
        or ""
    ).strip()

    last = (
        record.get(
            "contributor_last_name"
        )
        or ""
    ).strip()

    if first or last:
        return first, last

    full = (
        record.get(
            "contributor_name"
        )
        or ""
    ).strip()

    if "," in full:
        last, first = full.split(
            ",",
            1
        )
        return first.strip(), last.strip()

    parts = full.split()

    if len(parts) >= 2:
        return (
            " ".join(parts[:-1]),
            parts[-1]
        )

    return full, ""


def get_election_type(record):

    election_type = (
        record.get(
            "election_type"
        )
        or ""
    ).upper()

    election_full = (
        record.get(
            "election_type_full"
        )
        or ""
    ).upper()

    if (
        election_type.startswith("P")
        or "PRIMARY" in election_full
    ):
        return "Primary"

    if (
        election_type.startswith("G")
        or "GENERAL" in election_full
    ):
        return "General"

    if (
        election_type.startswith("R")
        or "RUNOFF" in election_full
    ):
        return "Runoff"

    return "Other"


def transaction_key(record):

    transaction_id = (
        record.get(
            "transaction_id"
        )
        or record.get(
            "tran_id"
        )
        or ""
    )

    committee_id = (
        record.get(
            "committee_id"
        )
        or ""
    )

    if transaction_id:
        return (
            committee_id,
            transaction_id
        )

    # Fallback if the FEC record
    # doesn't provide a transaction ID.

    return (
        committee_id,
        record.get(
            "contributor_name",
            ""
        ),
        record.get(
            "contribution_receipt_date",
            ""
        ),
        record.get(
            "contribution_receipt_amount",
            ""
        ),
    )


def clean_duplicates(records):

    unique = {}

    for record in records:

        key = transaction_key(
            record
        )

        # Keep only one copy of each
        # transaction.

        if key not in unique:
            unique[key] = record

    return list(
        unique.values()
    )


def make_row(
    record,
    candidate,
    cycle
):

    try:
        amount = float(
            record.get(
                "contribution_receipt_amount"
            )
            or 0
        )
    except (TypeError, ValueError):
        amount = 0

    limit = LIMITS[cycle]

    # THIS IS THE IMPORTANT FILTER.
    #
    # We are looking for ONE donation
    # that individually reaches the
    # legal per-election limit.
    #
    # We are NOT adding multiple donations.

    if amount < limit:
        return None

    election = get_election_type(
        record
    )

    if election == "Other":
        return None

    first, last = get_first_last(
        record
    )

    return {
        "first_name": first,
        "last_name": last,
        "contributor_name": record.get(
            "contributor_name",
            ""
        ),
        "employer": record.get(
            "contributor_employer",
            ""
        ),
        "occupation": record.get(
            "contributor_occupation",
            ""
        ),
        "city": record.get(
            "contributor_city",
            ""
        ),
        "state": record.get(
            "contributor_state",
            ""
        ),
        "zip": record.get(
            "contributor_zip",
            ""
        ),
        "candidate": candidate[
            "candidate_name"
        ],
        "candidate_id": candidate[
            "candidate_id"
        ],
        "office": candidate[
            "office"
        ],
        "cycle": cycle,
        "election": election,
        "contribution_date": record.get(
            "contribution_receipt_date",
            ""
        ),
        "contribution_amount": round(
            amount,
            2
        ),
        "legal_limit": limit,
        "single_donation_maxed": "YES",
        "committee_id": record.get(
            "committee_id",
            ""
        ),
        "transaction_id": (
            record.get(
                "transaction_id"
            )
            or record.get(
                "tran_id"
            )
            or ""
        ),
    }


FIELDS = [
    "first_name",
    "last_name",
    "contributor_name",
    "employer",
    "occupation",
    "city",
    "state",
    "zip",
    "candidate",
    "candidate_id",
    "office",
    "cycle",
    "election",
    "contribution_date",
    "contribution_amount",
    "legal_limit",
    "single_donation_maxed",
    "committee_id",
    "transaction_id",
]


def write_csv(
    filename,
    rows
):

    with open(
        filename,
        "w",
        newline="",
        encoding="utf-8"
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=FIELDS
        )

        writer.writeheader()

        writer.writerows(rows)


def process_cycle(
    cycle,
    candidate_names,
    api_key
):

    print()
    print("=" * 60)
    print(f"PROCESSING {cycle}")
    print("=" * 60)

    print(
        f"One-donation threshold: "
        f"${LIMITS[cycle]:,.0f}"
    )

    candidates = []

    for name in candidate_names:

        candidate = find_candidate(
            name,
            cycle,
            api_key
        )

        if candidate:
            candidates.append(
                candidate
            )

    # Remove duplicate candidate IDs.

    unique_candidates = {}

    for candidate in candidates:

        unique_candidates[
            candidate["candidate_id"]
        ] = candidate

    candidates = list(
        unique_candidates.values()
    )

    maxers = []

    for candidate in candidates:

        print()
        print(
            f"Processing: "
            f"{candidate['candidate_name']} "
            f"({candidate['candidate_id']})"
        )

        committees = get_principal_committees(
            candidate["candidate_id"],
            api_key
        )

        if not committees:
            print(
                "No principal committee found."
            )
            continue

        for committee_id in committees:

            print(
                f"Pulling Schedule A for "
                f"{committee_id}..."
            )

            records = list(
                fetch_contributions(
                    committee_id,
                    cycle,
                    api_key
                )
            )

            print(
                f"Downloaded "
                f"{len(records):,} records."
            )

            records = clean_duplicates(
                records
            )

            print(
                f"After removing duplicate "
                f"transactions: "
                f"{len(records):,}"
            )

            committee_maxers = []

            for record in records:

                row = make_row(
                    record,
                    candidate,
                    cycle
                )

                if row:
                    committee_maxers.append(
                        row
                    )

            print(
                f"ONE-DONATION MAXERS: "
                f"{len(committee_maxers):,}"
            )

            maxers.extend(
                committee_maxers
            )

    # Final duplicate protection.

    final_unique = {}

    for row in maxers:

        key = (
            row["candidate_id"],
            row["cycle"],
            row["transaction_id"],
            row["first_name"].upper(),
            row["last_name"].upper(),
            row["contribution_date"],
            row["contribution_amount"],
        )

        final_unique[key] = row

    maxers = list(
        final_unique.values()
    )

    maxers.sort(
        key=lambda x: (
            x["last_name"].upper(),
            x["first_name"].upper(),
            x["candidate"].upper(),
        )
    )

    filename = (
        f"fec_one_donation_maxers_{cycle}.csv"
    )

    write_csv(
        filename,
        maxers
    )

    print()
    print(
        f"Created: {filename}"
    )

    print(
        f"Total unique one-donation maxers: "
        f"{len(maxers):,}"
    )

    return maxers


def build_cross_candidate_file(
    rows
):

    donors = defaultdict(list)

    for row in rows:

        key = (
            row["first_name"]
            .strip()
            .upper(),

            row["last_name"]
            .strip()
            .upper(),

            row["state"]
            .strip()
            .upper(),
        )

        donors[key].append(row)

    output = []

    for key, donor_rows in donors.items():

        candidates = sorted(
            set(
                row["candidate"]
                for row in donor_rows
            )
        )

        if len(candidates) < 2:
            continue

        first = donor_rows[0]

        output.append({
            "first_name": first[
                "first_name"
            ],

            "last_name": first[
                "last_name"
            ],

            "employer": first[
                "employer"
            ],

            "occupation": first[
                "occupation"
            ],

            "state": first[
                "state"
            ],

            "candidates": " | ".join(
                candidates
            ),

            "number_of_candidates": len(
                candidates
            ),

            "number_of_max_donations": len(
                donor_rows
            ),

            "cycles": " | ".join(
                sorted(
                    set(
                        str(
                            row["cycle"]
                        )
                        for row in donor_rows
                    )
                )
            ),

            "total_donated": round(
                sum(
                    row[
                        "contribution_amount"
                    ]
                    for row in donor_rows
                ),
                2
            ),
        })

    output.sort(
        key=lambda x: (
            -x["number_of_candidates"],
            x["last_name"].upper()
        )
    )

    filename = (
        "fec_cross_candidate_max_donors.csv"
    )

    fields = [
        "first_name",
        "last_name",
        "employer",
        "occupation",
        "state",
        "candidates",
        "number_of_candidates",
        "number_of_max_donations",
        "cycles",
        "total_donated",
    ]

    with open(
        filename,
        "w",
        newline="",
        encoding="utf-8"
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=fields
        )

        writer.writeheader()
        writer.writerows(output)

    print()
    print(
        f"Created: {filename}"
    )

    print(
        f"People who maxed out to 2+ "
        f"target candidates: "
        f"{len(output):,}"
    )


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Find individuals who made "
            "a single maximum-size "
            "contribution to selected "
            "House/Senate candidates."
        )
    )

    parser.add_argument(
        "--candidates",
        nargs="+",
        required=True,
        help=(
            'Example: '
            '"Ro Khanna" '
            '"Alexandria Ocasio-Cortez" '
            '"Bernie Sanders"'
        ),
    )

    parser.add_argument(
        "--api-key",
        default=os.environ.get(
            "FEC_API_KEY"
        ),
    )

    args = parser.parse_args()

    if not args.api_key:

        print(
            "ERROR: FEC_API_KEY is not set."
        )

        print(
            'Run: export FEC_API_KEY="YOUR_KEY"'
        )

        sys.exit(1)

    rows_2024 = process_cycle(
        2024,
        args.candidates,
        args.api_key
    )

    rows_2026 = process_cycle(
        2026,
        args.candidates,
        args.api_key
    )

    combined = (
        rows_2024 +
        rows_2026
    )

    write_csv(
        "fec_one_donation_maxers_2024_2026.csv",
        combined
    )

    build_cross_candidate_file(
        combined
    )

    print()
    print("=" * 60)
    print("DONE")
    print("=" * 60)

    print(
        f"2024 unique one-donation maxers: "
        f"{len(rows_2024):,}"
    )

    print(
        f"2026 unique one-donation maxers: "
        f"{len(rows_2026):,}"
    )

    print()
    print("Files created:")

    print(
        "fec_one_donation_maxers_2024.csv"
    )

    print(
        "fec_one_donation_maxers_2026.csv"
    )

    print(
        "fec_one_donation_maxers_2024_2026.csv"
    )

    print(
        "fec_cross_candidate_max_donors.csv"
    )


if __name__ == "__main__":
    main()