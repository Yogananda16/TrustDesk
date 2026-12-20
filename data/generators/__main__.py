"""Command line: python -m data.generators [options]"""

import argparse
from pathlib import Path

from backend.core.config import get_settings
from data.generators.generate import generate
from data.generators.output import load_into_database, write_files


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic TrustDesk data.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--alumni", type=int, default=5000, help="total alumni rows")
    parser.add_argument("--duplicate-rate", type=float, default=0.05)
    parser.add_argument("--lookalike-rate", type=float, default=0.01)
    parser.add_argument(
        "--out", type=Path, default=Path("data/generated"), help="folder for CSV files"
    )
    parser.add_argument("--load", action="store_true", help="also load into TRUSTDESK_DATABASE_URL")
    parser.add_argument(
        "--replace", action="store_true", help="with --load: empty the tables first"
    )
    args = parser.parse_args()

    dataset = generate(args.seed, args.alumni, args.duplicate_rate, args.lookalike_rate)
    write_files(dataset, args.out)
    print(
        f"Wrote {len(dataset.alumni)} alumni, {len(dataset.gifts)} gifts, "
        f"{len(dataset.duplicate_truth)} duplicate pairs to {args.out}"
    )
    if args.load:
        url = get_settings().database_url
        if not url:
            raise SystemExit("Set TRUSTDESK_DATABASE_URL (see .env.example) to use --load.")
        load_into_database(dataset, url, replace=args.replace)
        print("Loaded into the database. The answer key was not loaded.")


if __name__ == "__main__":
    main()
