"""The cluster Python only launches the pre-provisioned locked environment."""

import os
import subprocess
from pathlib import Path

from pyspark.sql import SparkSession

session = SparkSession.getActiveSession() or SparkSession.builder.getOrCreate()
if session.sql("SELECT current_user()").first()[0] != os.environ["DATABRICKS_CLIENT_ID"]:
    raise SystemExit("Unexpected job execution identity")

root = Path("/Workspace/Shared/restricted-workbench")
environment = {
    key: os.environ[key]
    for key in (
        "DATABRICKS_HOST",
        "DATABRICKS_WORKSPACE_ID",
        "DATABRICKS_CLIENT_ID",
        "DATABRICKS_CLIENT_SECRET",
        "WORKBENCH_TRUST",
        "WORKBENCH_APPROVAL",
        "UW_PROFILE",
        "UW_JOB",
    )
}
subprocess.run(
    ["/local_disk0/uw-workbench/bin/python", "-I", "-B", str(root / "brief.py")],
    check=True,
    cwd=root,
    env=environment,
    timeout=540,
)
