"""Azure Functions v2 decorator binding for the weekly nudge timer trigger."""

import asyncio
import logging

import azure.functions as func

log = logging.getLogger(__name__)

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
