"""Azure Functions v2 decorator binding for the weekly nudge timer trigger."""

import asyncio
import logging
import os
import sys

import azure.functions as func

log = logging.getLogger(__name__)

# Ensure the backend package (app.*) is importable.  Azure Functions runs with
# its own working directory, so we resolve the sibling backend/ folder relative
# to this file and prepend it to sys.path.
_backend_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
if _backend_path not in sys.path:
    sys.path.insert(0, _backend_path)

app = func.FunctionApp()


@app.timer_trigger(schedule="0 0 9 * * 1", arg_name="myTimer")  # Monday 9 AM UTC
def weekly_nudge(myTimer: func.TimerRequest) -> None:
    """Entry point for the weekly nudge Azure Function.

    Azure Functions invokes this on the cron schedule above.
    We delegate to the async pipeline in nudge_agent.py.
    """
    if myTimer.past_due:
        log.warning("weekly_nudge: timer is past due — running anyway")

    from weekly_agent.nudge_agent import run_nudge_pipeline

    asyncio.run(run_nudge_pipeline())
