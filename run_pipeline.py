
import argparse
import json
import logging
import subprocess
import sys
import time

from pathlib import Path
from datetime import datetime, timezone


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"

logger = logging.getLogger(__name__)


PROCESSING_STEPS = [
    "validate_stores.py",
    "enrich_stores.py",
    "validate_output.py",
    "improve_parking.py",
    "deduplicate_stores.py",
    "validate_final.py"
]


def utc_now():

    return datetime.now(timezone.utc).isoformat()


def execute_step(arguments):

    start = time.perf_counter()

    command = [sys.executable] + arguments

    logger.info(
        "Starting: %s",
        " ".join(arguments)
    )

    result = subprocess.run(
        command,
        cwd=BASE_DIR,
        check=False
    )

    elapsed = round(
        time.perf_counter() - start, 2
    )

    report = {
        "step": " ".join(arguments),
        "return_code": result.returncode,
        "execution_time_seconds": elapsed,
        "passed": result.returncode == 0
    }

    if result.returncode != 0:

        logger.error(
            "Step failed: %s",
            arguments[0]
        )

    else:

        logger.info(
            "Completed: %s (%.2f seconds)",
            arguments[0],
            elapsed
        )

    return report


def check_cached_data():

    required_files = [
        DATA_DIR / "germany_stores.json",
        DATA_DIR / "germany_nearby.json"
    ]

    for path in required_files:

        if not path.is_file():

            raise FileNotFoundError(
                f"Required source file missing: {path.name}"
            )

    with open(
        required_files[1],
        encoding="utf-8"
    ) as file:

        nearby = json.load(file)

    if nearby.get("complete") is not True:

        raise ValueError(
            "Cached nationwide extraction is incomplete"
        )


def main():

    parser = argparse.ArgumentParser(
        description=(
            "TASK-CRE-35 commercial POI pipeline"
        )
    )

    parser.add_argument(
        "--mode",
        choices=[
            "tests",
            "cached",
            "full",
            "load"
        ],
        default="tests"
    )

    parser.add_argument(
        "--load-db",
        action="store_true",
        help="Load validated results into local PostGIS"
    )

    args = parser.parse_args()

    if args.load_db and args.mode not in (
        "cached", "full"
    ):
        parser.error(
            "--load-db requires cached or full mode"
        )

    logging.basicConfig(
        level=logging.INFO,
        format=(
            "%(asctime)s | %(levelname)s | %(message)s"
        )
    )

    OUTPUT_DIR.mkdir(exist_ok=True)

    started = time.perf_counter()

    report = {
        "task_id": "TASK-CRE-35",
        "mode": args.mode,
        "started_at": utc_now(),
        "steps": [],
        "success": False
    }

    try:

        if args.mode == "tests":

            steps = [
                ["-m", "pytest", "tests", "-v"]
            ]

        elif args.mode == "load":

            steps = [
                ["validate_final.py"],
                ["load_to_postgis.py"]
            ]

        elif args.mode == "cached":

            check_cached_data()

            steps = [
                [script]
                for script in PROCESSING_STEPS
            ]

        else:

            steps = [
                ["scrape_stores.py"],
                ["validate_stores.py"],
                ["scrape_nearby.py"],
                ["enrich_stores.py"],
                ["validate_output.py"],
                ["improve_parking.py"],
                ["deduplicate_stores.py"],
                ["validate_final.py"]
            ]

        if args.load_db:

            steps.append(
                ["load_to_postgis.py"]
            )

        for step in steps:

            result = execute_step(step)

            report["steps"].append(result)

            if not result["passed"]:

                raise RuntimeError(
                    f"Pipeline stopped at: {result['step']}"
                )

        report["success"] = True

    except Exception as error:

        report["error"] = str(error)

        logger.error(
            "Pipeline failed: %s",
            error
        )

    finally:

        report["finished_at"] = utc_now()

        report["execution_time_seconds"] = round(
            time.perf_counter() - started, 2
        )

        report_path = (
            OUTPUT_DIR
            / f"pipeline_{args.mode}_report.json"
        )

        with open(
            report_path,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(report, file, indent=2)

        print("\n=== PIPELINE SUMMARY ===")
        print(json.dumps(report, indent=2))

        print(f"\nReport saved: {report_path}")

    if not report["success"]:

        raise SystemExit(1)

    print("PIPELINE COMPLETED SUCCESSFULLY")


if __name__ == "__main__":
    main()
