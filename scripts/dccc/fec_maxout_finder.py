#!/usr/bin/env python3

import argparse
import csv
import os
import sys
import time
from collections import defaultdict

import requests


FEC_BASE = "https://api.open.fec.gov/v1"

# Individual contribution limits
LIMITS = {
    2024: 3300.00,
    2026: 3500.00,
}


def api_get(path, api_key, params=None):
    """Make a request to the FEC API with retry handling."""

    params = dict(params or {})
    params["api_key"] = api_key

    url = f"{FEC_BASE}{path}"

    for attempt in range(6):

        response = requests.get(
            url,
            params=params,
            timeout=60,
        )

        if response.status_code == 429:
            wait = 10 * (attempt + 1)

            print(
                f"FEC rate limit reached. "
                f"Waiting {wait} seconds...",
                file=sys.stderr,
            )

            time.sleep(wait)
            continue

        if response.status_code >= 400:

            try:
                error_body = response.json()
            except Exception:
                error_body = response.text

            print(
                "\nFEC API ERROR:",
                file=sys.stderr,
            )

            print(
                f"HTTP {response.status_code}",
                file=sys.stderr,
            )

            print(
                error_body,
                file=sys.stderr,
            )

            response.raise_for_status()

        return response.json()

    raise RuntimeError(
        "FEC API rate limit persisted after retries."
    )


def clean(value):
    """Convert None to an empty string."""

    if value is None:
        return ""

    return str(value).strip()


def find_candidate(name, api_key, cycle):
    """
    Find a House or Senate candidate for a specific
    election cycle.

    We intentionally exclude presidential candidates.
    """

    matches = []

    for office in ["H", "S"]:

        data = api_get(
            "/candidates/search/",
            api_key,
            {
                "q": name,
                "cycle": cycle,
                "office": office,
                "per_page": 20,
            },
        )

        matches.extend(
            data.get("results", [])
        )

    if not matches:

        print(
            f"WARNING: No House/Senate candidate "
            f"found for '{name}' in {cycle}.",
            file=sys.stderr,
        )

        return None

    search_words = set(
        name.upper()
        .replace(",", "")
        .split()
    )

    def score(candidate):

        candidate_name = clean(
            candidate.get("name")
        ).upper()

        candidate_words = set(
            candidate_name
            .replace(",", "")
            .split()
        )

        overlap = len(
            search_words & candidate_words
        )

        inactive = candidate.get(
            "candidate_inactive",
            False,
        )

        return (
            overlap,
            not inactive,
        )

    matches.sort(
        key=score,
        reverse=True,
    )

    candidate = matches[0]

    candidate_id = candidate.get(
        "candidate_id"
    )

    candidate_name = candidate.get(
        "name"
    )

    office = candidate.get(
        "office_full"
    )

    print(
        f"Resolved '{name}' for {cycle} -> "
        f"{candidate_id} "
        f"({candidate_name}, {office})"
    )

    return {
        "candidate_id": candidate_id,
        "candidate_name": candidate_name,
        "office": office,
    }


def get_principal_committees(candidate_id, api_key):
    """Get principal campaign committees."""

    data = api_get(
        f"/candidate/{candidate_id}/committees/",
        api_key,
        {
            "per_page": 100,
        },
    )

    committees = []

    for committee in data.get(
        "results",
        [],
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

    return committees


def fetch_contributions(
    committee_id,
    cycle,
    api_key,
):
    """
    Pull individual Schedule A contributions.

    We use is_individual=true.

    We do NOT use contributor_aggregate_ytd
    because that caused the 422 error in the
    previous version.
    """

    page = 1
    total = 0

    while True:

        data = api_get(
            "/schedules/schedule_a/",
            api_key,
            {
                "committee_id": committee_id,
                "two_year_transaction_period": cycle,
                "is_individual": "true",
                "per_page": 100,
                "page": page,
            },
        )

        records = data.get(
            "results",
            [],
        )

        if not records:
            break

        for record in records:
            yield record

        total += len(records)

        if total % 1000 < 100:
            print(
                f"    ...processed "
                f"{total:,} records"
            )

        pagination = data.get(
            "pagination",
            {},
        )

        pages = pagination.get(
            "pages"
        )

        if pages is not None:
            if page >= pages:
                break

        if len(records) < 100:
            break

        page += 1


def get_election_type(record):
    """
    Determine whether the contribution is primary,
    general, runoff, or other.
    """

    election_type = clean(
        record.get(
            "election_type"
        )
    ).upper()

    election_full = clean(
        record.get(
            "election_type_full"
        )
    ).upper()

    if (
        election_type.startswith("P")
        or "PRIMARY" in election_full
    ):
        return "primary"

    if (
        election_type.startswith("G")
        or "GENERAL" in election_full
    ):
        return "general"

    if (
        election_type.startswith("R")
        or "RUNOFF" in election_full
    ):
        return "runoff"

    return "other"


def donor_key(record):
    """
    Group records belonging to the same reported donor.

    The FEC does not provide a universal individual
    contributor ID, so we use identifying fields.
    """

    return (
        clean(
            record.get(
                "contributor_first_name"
            )
        ).upper(),

        clean(
            record.get(
                "contributor_last_name"
            )
        ).upper(),

        clean(
            record.get(
                "contributor_employer"
            )
        ).upper(),

        clean(
            record.get(
                "contributor_city"
            )
        ).upper(),

        clean(
            record.get(
                "contributor_state"
            )
        ).upper(),

        clean(
            record.get(
                "contributor_zip"
            )
        ).upper(),
    )


def build_donor_record(
    records,
    candidate_name,
    candidate_id,
    cycle,
):
    """Combine one donor's contributions to one candidate."""

    if not records:
        return None

    first = records[0]

    limit = LIMITS[cycle]

    primary_total = 0.0
    general_total = 0.0
    runoff_total = 0.0
    other_total = 0.0

    dates = []
    amounts = []

    for record in records:

        amount = record.get(
            "contribution_receipt_amount"
        )

        try:
            amount = float(amount)
        except (
            ValueError,
            TypeError,
        ):
            continue

        if amount <= 0:
            continue

        election = get_election_type(
            record
        )

        if election == "primary":
            primary_total += amount

        elif election == "general":
            general_total += amount

        elif election == "runoff":
            runoff_total += amount

        else:
            other_total += amount

        date = clean(
            record.get(
                "contribution_receipt_date"
            )
        )

        if date:
            dates.append(date)

        amounts.append(
            f"${amount:,.2f}"
        )

    total = (
        primary_total
        + general_total
        + runoff_total
        + other_total
    )

    primary_maxed = (
        primary_total >= limit
    )

    general_maxed = (
        general_total >= limit
    )

    runoff_maxed = (
        runoff_total >= limit
    )

    # A donor is "cycle maxed" when they reached
    # the limit in BOTH the primary and general.

    cycle_maxed = (
        primary_maxed
        and general_maxed
    )

    return {
        "first_name": clean(
            first.get(
                "contributor_first_name"
            )
        ),

        "last_name": clean(
            first.get(
                "contributor_last_name"
            )
        ),

        "employer": clean(
            first.get(
                "contributor_employer"
            )
        ),

        "occupation": clean(
            first.get(
                "contributor_occupation"
            )
        ),

        "city": clean(
            first.get(
                "contributor_city"
            )
        ),

        "state": clean(
            first.get(
                "contributor_state"
            )
        ),

        "zip": clean(
            first.get(
                "contributor_zip"
            )
        ),

        "candidate": candidate_name,

        "candidate_id": candidate_id,

        "cycle": cycle,

        "limit_per_election": limit,

        "primary_total": round(
            primary_total,
            2,
        ),

        "general_total": round(
            general_total,
            2,
        ),

        "runoff_total": round(
            runoff_total,
            2,
        ),

        "other_election_total": round(
            other_total,
            2,
        ),

        "total_cycle": round(
            total,
            2,
        ),

        "primary_maxed": (
            "YES"
            if primary_maxed
            else "NO"
        ),

        "general_maxed": (
            "YES"
            if general_maxed
            else "NO"
        ),

        "runoff_maxed": (
            "YES"
            if runoff_maxed
            else "NO"
        ),

        "cycle_maxed": (
            "YES"
            if cycle_maxed
            else "NO"
        ),

        "number_of_contributions": len(
            records
        ),

        "contribution_dates": "; ".join(
            sorted(set(dates))
        ),

        "contribution_amounts": "; ".join(
            amounts
        ),
    }


def run_cycle(
    cycle,
    candidate_names,
    api_key,
    output_file,
):
    """
    Run the complete donor search for one election cycle.
    """

    limit = LIMITS[cycle]

    print("\n")
    print("=" * 70)
    print(f"PROCESSING {cycle} ELECTION CYCLE")
    print("=" * 70)
    print(
        f"Individual limit: "
        f"${limit:,.0f} per election"
    )

    targets = []

    # --------------------------------------------------------
    # Find candidates
    # --------------------------------------------------------

    for name in candidate_names:

        candidate = find_candidate(
            name,
            api_key,
            cycle,
        )

        if candidate:
            targets.append(
                candidate
            )

    if not targets:

        print(
            f"No candidates found for {cycle}."
        )

        return

    all_donor_rows = []

    # --------------------------------------------------------
    # Process each candidate
    # --------------------------------------------------------

    for candidate in targets:

        candidate_name = candidate[
            "candidate_name"
        ]

        candidate_id = candidate[
            "candidate_id"
        ]

        print(
            f"\nProcessing: "
            f"{candidate_name} "
            f"({candidate_id})"
        )

        committees = get_principal_committees(
            candidate_id,
            api_key,
        )

        if not committees:

            print(
                "  WARNING: No principal "
                "committee found."
            )

            continue

        donors = defaultdict(list)

        for committee_id in committees:

            print(
                f"  Pulling Schedule A "
                f"from {committee_id}..."
            )

            record_count = 0

            for record in fetch_contributions(
                committee_id,
                cycle,
                api_key,
            ):

                record_count += 1

                amount = record.get(
                    "contribution_receipt_amount"
                )

                try:
                    amount = float(amount)
                except (
                    ValueError,
                    TypeError,
                ):
                    continue

                if amount <= 0:
                    continue

                first_name = clean(
                    record.get(
                        "contributor_first_name"
                    )
                )

                last_name = clean(
                    record.get(
                        "contributor_last_name"
                    )
                )

                if not first_name and not last_name:
                    continue

                donors[
                    donor_key(record)
                ].append(record)

            print(
                f"  -> "
                f"{record_count:,} individual "
                f"records processed"
            )

        print(
            f"  -> "
            f"{len(donors):,} unique donor groupings"
        )

        # ----------------------------------------------------
        # Build donor rows
        # ----------------------------------------------------

        for records in donors.values():

            row = build_donor_record(
                records=records,
                candidate_name=candidate_name,
                candidate_id=candidate_id,
                cycle=cycle,
            )

            if row:
                all_donor_rows.append(row)

    # --------------------------------------------------------
    # Keep donors who maxed at least one election
    # --------------------------------------------------------

    qualifying_rows = []

    for row in all_donor_rows:

        if (
            row["primary_maxed"] == "YES"
            or row["general_maxed"] == "YES"
            or row["runoff_maxed"] == "YES"
        ):
            qualifying_rows.append(row)

    # --------------------------------------------------------
    # Sort
    # --------------------------------------------------------

    qualifying_rows.sort(
        key=lambda row: (
            row["cycle_maxed"] == "YES",
            row["total_cycle"],
        ),
        reverse=True,
    )

    # --------------------------------------------------------
    # CSV
    # --------------------------------------------------------

    fields = [
        "first_name",
        "last_name",
        "employer",
        "occupation",
        "city",
        "state",
        "zip",
        "candidate",
        "candidate_id",
        "cycle",
        "limit_per_election",
        "primary_total",
        "general_total",
        "runoff_total",
        "other_election_total",
        "total_cycle",
        "primary_maxed",
        "general_maxed",
        "runoff_maxed",
        "cycle_maxed",
        "number_of_contributions",
        "contribution_dates",
        "contribution_amounts",
    ]

    with open(
        output_file,
        "w",
        newline="",
        encoding="utf-8",
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=fields,
        )

        writer.writeheader()

        writer.writerows(
            qualifying_rows
        )

    primary_count = sum(
        row["primary_maxed"] == "YES"
        for row in qualifying_rows
    )

    general_count = sum(
        row["general_maxed"] == "YES"
        for row in qualifying_rows
    )

    cycle_count = sum(
        row["cycle_maxed"] == "YES"
        for row in qualifying_rows
    )

    print("\n")
    print("-" * 70)
    print(f"{cycle} RESULTS")
    print("-" * 70)

    print(
        f"Qualifying donor/candidate rows: "
        f"{len(qualifying_rows):,}"
    )

    print(
        f"Primary maxed: "
        f"{primary_count:,}"
    )

    print(
        f"General maxed: "
        f"{general_count:,}"
    )

    print(
        f"Both primary + general maxed: "
        f"{cycle_count:,}"
    )

    print(
        f"Created: {output_file}"
    )


def main():

    parser = argparse.ArgumentParser(
        description=(
            "Find individual donors who maxed out "
            "to specified House/Senate candidates "
            "in both 2024 and 2026."
        )
    )

    parser.add_argument(
        "--candidates",
        nargs="+",
        required=True,
        help=(
            'Examples: '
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
        help="FEC API key.",
    )

    args = parser.parse_args()

    if not args.api_key:

        print(
            "ERROR: FEC_API_KEY is not set.",
            file=sys.stderr,
        )

        print(
            'Run: export FEC_API_KEY="YOUR_NEW_KEY"',
            file=sys.stderr,
        )

        sys.exit(1)

    # --------------------------------------------------------
    # RUN 2024
    # --------------------------------------------------------

    run_cycle(
        cycle=2024,
        candidate_names=args.candidates,
        api_key=args.api_key,
        output_file="fec_maxed_donors_2024.csv",
    )

    # --------------------------------------------------------
    # RUN 2026
    # --------------------------------------------------------

    run_cycle(
        cycle=2026,
        candidate_names=args.candidates,
        api_key=args.api_key,
        output_file="fec_maxed_donors_2026.csv",
    )

    print("\n")
    print("=" * 70)
    print("ALL DONE")
    print("=" * 70)

    print(
        "Created:"
    )

    print(
        "  fec_maxed_donors_2024.csv"
    )

    print(
        "  fec_maxed_donors_2026.csv"
    )


if __name__ == "__main__":
    main()