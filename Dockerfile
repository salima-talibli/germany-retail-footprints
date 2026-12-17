
FROM python:3.13.3-slim

LABEL description="TASK-CRE-35 - Nationwide commercial POI spatial data pipeline"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install dependencies from the pinned environment
COPY requirements-lock.txt .

RUN python -m pip install \
    --no-cache-dir \
    -r requirements-lock.txt \
    && python -m pip check

# Copy project source code and tests
COPY *.py ./
COPY tests/ ./tests/
COPY sql/ ./sql/
COPY fixtures/ ./fixtures/

# Create directories for runtime data and outputs
RUN mkdir -p /app/data /app/output

# Default command: run automated tests
CMD ["python", "-m", "pytest", "tests", "-v"]
