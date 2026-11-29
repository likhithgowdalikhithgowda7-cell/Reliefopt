"""Shared FastAPI dependencies for ReliefOpt."""

from typing import Optional
from fastapi import Header, Query

DEFAULT_SCENARIO_ID = "original"


def get_scenario_id(
    scenario_id: Optional[str] = Query(None, description="Active scenario identifier"),
    x_scenario_id: Optional[str] = Header(None, alias="X-Scenario-ID"),
) -> str:
    """Resolve active scenario ID from query parameter, X-Scenario-ID header, or default 'original'."""
    val = (scenario_id or x_scenario_id or DEFAULT_SCENARIO_ID).strip()
    return val or DEFAULT_SCENARIO_ID
