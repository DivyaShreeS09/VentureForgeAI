"""Execution: a venture's tasks, milestones, risks, actual results, experiments, legal pointers
and pitch, saved as versioned documents with approval-controlled suggestions."""

from fastapi import APIRouter

from app.api.v1.modes import add_mode_routes
from app.services import design_modes

router = APIRouter(prefix="/startups/{startup_id}/execution", tags=["execution"])
add_mode_routes(router, design_modes.EXECUTION, prefix="")
