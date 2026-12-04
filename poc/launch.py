"""A projection "job", shaped like a Databricks job run: submit -> status -> result.

At Cardif the projection runs on Databricks, launched from Dataiku. In the POC the job runs
in-process, but callers only see the job interface (job id, life-cycle states, duration,
error), so replacing _execute with a Databricks submit + poll leaves them unchanged.
"""
import time
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from . import run_matrix as rm

STATES = ["SUBMITTED", "RUNNING", "SUCCESS", "FAILED"]


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


@dataclass
class ProjectionJob:
    product: str
    runs: int
    job_id: str = field(default_factory=lambda: "sim-" + uuid.uuid4().hex[:10])
    platform: str = "simulated (Databricks-shaped)"
    status: str = "SUBMITTED"
    submitted_at: str = field(default_factory=_now)
    finished_at: str = ""
    duration_s: float = 0.0
    error: str = ""
    history: list = field(default_factory=list)

    def _set(self, status):
        self.status = status
        self.history.append((status, _now()))

    def summary(self):
        return {"job_id": self.job_id, "platform": self.platform, "status": self.status,
                "submitted_at": self.submitted_at, "finished_at": self.finished_at,
                "duration_s": round(self.duration_s, 1), "runs": self.runs, "error": self.error}


def _execute(product, model_points, assumptions, mortality, lapse_rates, run_matrix):
    return rm.project_all(product, model_points, assumptions, mortality, lapse_rates, run_matrix)


def submit_projection(product, model_points, assumptions, mortality, lapse_rates, run_matrix, log=print):
    """Run the projection of every run of the matrix as one job. Returns (job, cashflows or None)."""
    job = ProjectionJob(product=product, runs=len(run_matrix))
    job._set("SUBMITTED")
    log("Projection job {} submitted ({} runs, {})".format(job.job_id, job.runs, job.platform))
    start = time.time()
    job._set("RUNNING")
    try:
        cashflows = _execute(product, model_points, assumptions, mortality, lapse_rates, run_matrix)
        job._set("SUCCESS")
    except Exception as e:  # the job fails, the caller decides what to do
        cashflows = None
        job.error = "{}: {}".format(type(e).__name__, e)
        job._set("FAILED")
        log(traceback.format_exc())
    job.duration_s, job.finished_at = time.time() - start, _now()
    log("Projection job {} {} in {:.1f}s".format(job.job_id, job.status, job.duration_s))
    return job, cashflows
