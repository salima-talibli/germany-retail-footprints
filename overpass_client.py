
import time
import logging
import requests

OVERPASS_URL = "https://overpass-api.de/api/interpreter"

MAX_RETRIES = 4
REQUEST_TIMEOUT = 240

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

logger = logging.getLogger(__name__)


def run_overpass_query(query):
    """Execute an Overpass query with retry handling."""

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Overpass query cannot be empty")

    for attempt in range(1, MAX_RETRIES + 1):

        try:
            logger.info(
                "Overpass request: attempt %s/%s",
                attempt,
                MAX_RETRIES
            )

            response = requests.post(
                OVERPASS_URL,
                data={"data": query},
                timeout=(15, REQUEST_TIMEOUT),
                headers={
                    "User-Agent": "TASK-CRE-35/1.0"
                }
            )

            response.raise_for_status()

            data = response.json()

            if not isinstance(data, dict):
                raise ValueError("Unexpected response format")

            if data.get("remark"):
                raise ValueError(
                    f"Overpass warning: {data['remark']}"
                )

            if not isinstance(data.get("elements"), list):
                raise ValueError(
                    "Response contains no valid elements list"
                )

            logger.info(
                "Successfully retrieved %s OSM elements",
                len(data["elements"])
            )

            return data

        except (requests.RequestException, ValueError) as error:

            logger.warning(
                "Request failed: %s",
                error
            )

            if attempt == MAX_RETRIES:
                logger.error("Maximum retries reached")
                raise

            wait_seconds = 30 * (2 ** (attempt - 1))

            logger.info(
                "Waiting %s seconds before retry",
                wait_seconds
            )

            time.sleep(wait_seconds)
