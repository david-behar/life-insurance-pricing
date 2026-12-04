"""One record per closing run, so every number can be traced and the run reproduced."""
import uuid
from datetime import datetime, timezone

COLUMNS = ["run_id", "run_time", "run_by", "entity", "process", "option", "closing_date", "status",
           "engine_version", "job_id", "job_platform", "job_status", "runs", "input_files",
           "contract_groups", "bel", "ra", "csm", "loss_component", "message"]


def record(*, run_by, entity, process, option, closing_date, engine_version, job=None,
           input_files="", groups=None, status="SUCCESS", message=""):
    """A registry row. groups = contract_groups of the run (central run used for totals)."""
    row = {c: "" for c in COLUMNS}
    row.update(run_id=uuid.uuid4().hex[:12], run_time=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
               run_by=run_by, entity=entity, process=process, option=option, closing_date=closing_date,
               status=status, engine_version=engine_version, input_files=input_files, message=message)
    if job is not None:
        s = job.summary()
        row.update(job_id=s["job_id"], job_platform=s["platform"], job_status=s["status"], runs=s["runs"])
    if groups is not None and len(groups):
        central = groups[groups["run"] == "central"] if "run" in groups.columns else groups
        central = central if len(central) else groups
        row.update(contract_groups=len(central), bel=round(central["bel"].sum(), 2), ra=round(central["ra"].sum(), 2),
                   csm=round(central["csm"].sum(), 2), loss_component=round(central["loss_component"].sum(), 2))
    return row
