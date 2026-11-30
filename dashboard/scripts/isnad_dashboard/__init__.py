"""Isnād Research Dashboard data pipeline for the Jarh repository.

The pipeline reads *only* the ``narrations/`` directory (plus the dashboard's own
version-controlled configuration in ``dashboard/config/``), parses every narration
record, resolves narrator identities conservatively, deduplicates isnāds and
writes deterministic JSON datasets consumed by the static dashboard.
"""

# Bump the methodology version whenever counting or deduplication rules change,
# so that collaborators can tell which rules produced a given dataset.
METHODOLOGY_VERSION = "1.0.0"

# Bump the schema version whenever the structure of the generated JSON changes.
SCHEMA_VERSION = 1
