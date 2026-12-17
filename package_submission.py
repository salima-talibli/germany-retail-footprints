
import zipfile
import json

from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent

ZIP_PATH = BASE_DIR.parent / "TASK-CRE-35-submission.zip"


ROOT_FILES = [
    "README.md",
    "SCHEMA_MAPPING.md",
    "LIMITATIONS.md",
    "DATA_LICENSE.md",
    "Dockerfile",
    "docker-compose.yml",
    "docker-compose.test.yml",
    ".dockerignore",
    ".gitignore",
    ".env.example",
    "requirements.txt",
    "requirements-lock.txt"
]


DATA_FILES = [
    "germany_stores_raw.json",
    "germany_stores.json",
    "germany_nearby.json",
    "export.json",
    "berlin_buildings_parking.json"
]


OUTPUT_FILES = [
    "commercial_poi_final.json",
    "commercial_poi_final.csv",
    "commercial_poi_locations.json",
    "commercial_poi_germany.json",
    "commercial_poi_germany.csv",
    "commercial_poi_enhanced.json",
    "commercial_poi_sample.json",
    "commercial_poi_sample.csv",
    "fixture_results.json",
    "fixture_report.json",
    "data_quality_report.json",
    "geometry_quality_report.json",
    "enrichment_report.json",
    "final_validation_report.json",
    "parking_quality_report.json",
    "deduplication_report.json",
    "submission_validation_report.json",
    "database_load_report.json",
    "database_validation.txt",
    "pytest_results.txt",
    "docker_pytest_results.txt",
    "docker_fixture_results.txt",
    "pipeline_tests_report.json",
    "pipeline_cached_report.json",
    "improvement_comparison_report.json",
    "selective_update_report.json",
]


FRESH_DB_FILES = [
    "first_load_report.json",
    "second_load_report.json",
    "database_validation.txt"
]


REQUIRED_FILES = [
    "README.md",
    "SCHEMA_MAPPING.md",
    "LIMITATIONS.md",
    "DATA_LICENSE.md",
    "Dockerfile",
    "docker-compose.yml",
    "docker-compose.test.yml",
    ".env.example",
    ".dockerignore",
    ".gitignore",
    "requirements.txt",
    "requirements-lock.txt",
    "run_pipeline.py",
    "run_fixture.py",
    "load_to_postgis.py",
    "geometry_utils.py",
    "overpass_client.py",
    "scrape_stores.py",
    "scrape_nearby.py",
    "validate_stores.py",
    "spatial_index.py",
    "enrich_stores.py",
    "validate_output.py",
    "improve_parking.py",
    "deduplicate_stores.py",
    "validate_final.py",
    "fixtures/berlin_stores.json",
    "fixtures/berlin_nearby.json",
    "sql/01_create_staging.sql",
    "sql/02_validate_staging.sql",
    "data/germany_stores.json",
    "data/germany_nearby.json",
    "output/commercial_poi_final.json",
    "output/commercial_poi_final.csv",
    "output/submission_validation_report.json",
    "output/database_validation.txt",
    "output/docker_pytest_results.txt",
    "output/docker_fixture_results.txt",
    "output/fresh_db_test/first_load_report.json",
    "output/fresh_db_test/second_load_report.json",
    "output/improvement_comparison_report.json",
    "output/selective_update_report.json",
]


def main():

    print("=== TASK-CRE-35 SUBMISSION PACKAGING ===")

    missing = [
        name for name in REQUIRED_FILES
        if not (BASE_DIR / name).is_file()
    ]

    if missing:

        print("Required files are missing:")

        for name in missing:
            print(f" - {name}")

        raise SystemExit(1)

    selected = set()

    for name in ROOT_FILES:

        path = BASE_DIR / name

        if path.is_file():
            selected.add(path)

    # Include Python source code
    for path in BASE_DIR.glob("*.py"):

        selected.add(path)

    # Include tests, SQL and offline fixtures
    for folder, extension in [
        ("tests", "*.py"),
        ("sql", "*.sql"),
        ("fixtures", "*.json")
    ]:

        for path in (BASE_DIR / folder).glob(extension):

            if path.is_file():
                selected.add(path)

    # Include nationwide source data
    for name in DATA_FILES:

        path = BASE_DIR / "data" / name

        if path.is_file():
            selected.add(path)

    # Include deliverables and validation evidence
    for name in OUTPUT_FILES:

        path = BASE_DIR / "output" / name

        if path.is_file():
            selected.add(path)

    for name in FRESH_DB_FILES:

        path = (
            BASE_DIR / "output"
            / "fresh_db_test" / name
        )

        if path.is_file():
            selected.add(path)

    # Verify validation reports before packaging
    validation = json.loads(
        (
            BASE_DIR / "output"
            / "submission_validation_report.json"
        ).read_text(encoding="utf-8")
    )

    if (
        validation.get("passed") is not True
        or validation.get("validation_issues") != 0
    ):
        raise RuntimeError(
            "Final dataset validation did not pass"
        )

    first = json.loads(
        (
            BASE_DIR / "output"
            / "fresh_db_test"
            / "first_load_report.json"
        ).read_text(encoding="utf-8")
    )

    second = json.loads(
        (
            BASE_DIR / "output"
            / "fresh_db_test"
            / "second_load_report.json"
        ).read_text(encoding="utf-8")
    )

    if not (
        first["inserted"] == 400
        and first["rows_after"] == 400
        and first["transaction_committed"]
        and second["inserted"] == 0
        and second["updated"] == 0
        and second["unchanged"] == 400
        and second["rows_after"] == 400
        and second["transaction_committed"]
    ):
        raise RuntimeError(
            "Database idempotency evidence is inconsistent"
        )

    # Create clean ZIP archive
    with zipfile.ZipFile(
        ZIP_PATH,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=6
    ) as archive:

        for path in sorted(selected):

            relative = path.relative_to(BASE_DIR)

            archive_name = (
                Path("TASK-CRE-35") / relative
            ).as_posix()

            archive.write(path, archive_name)

            print(f"Included: {relative}")

    # Audit archive contents
    with zipfile.ZipFile(ZIP_PATH, "r") as archive:

        names = archive.namelist()

        forbidden = [
            ".env",
            ".venv",
            "__pycache__",
            ".pytest_cache",
            "nearby_cache",
            ".git"
        ]

        violations = [
            name for name in names
            if any(
                part in forbidden
                for part in Path(name).parts
            )
            or name.endswith(".pyc")
        ]

        if violations:
            raise RuntimeError(
                f"Forbidden archive contents: {violations}"
            )

        for name in REQUIRED_FILES:

            expected = f"TASK-CRE-35/{name}"

            if expected not in names:
                raise RuntimeError(
                    f"Missing archive file: {expected}"
                )

        if archive.testzip() is not None:
            raise RuntimeError(
                "Archive integrity check failed"
            )

    size_mb = ZIP_PATH.stat().st_size / 1024**2

    print("\n=== SUBMISSION SUMMARY ===")
    print(f"Included files: {len(names)}")
    print(f"ZIP size: {size_mb:.2f} MB")
    print("Required files: PRESENT")
    print("Forbidden files: NONE")
    print("Dataset validation: PASSED")
    print("Database idempotency evidence: PASSED")
    print("ZIP integrity: PASSED")
    print(f"Archive: {ZIP_PATH}")

    print("\nSUBMISSION PACKAGE CREATED SUCCESSFULLY")


if __name__ == "__main__":
    main()
