"""Run as a separate job identity on dedicated Lakeflow compute."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "app_source" / "api"))
from app.databricks.launch import configure, main
from app.installation.base import Refused


def brief(args: list[str]) -> str:
    if args:
        raise Refused("The scheduled job takes no arguments.")
    ws = configure(job=True)
    from app.assurance import authorize

    ws.approval = authorize("brief")
    from app.databricks.job import run

    return run(ws)


if __name__ == "__main__":
    main(brief)
