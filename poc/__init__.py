"""NOVA POC helpers shared by every architecture option (apps, brick projects, plugin, webapps).

- run_matrix: one row per run (central + shocks), applied to the inputs before projection.
- launch:     a projection "job" shaped like a Databricks job run (submit -> status -> result).
              Simulated here: it runs the engine in-process. Swap _execute for a Databricks
              jobs.submit + polling to run on Databricks without changing the callers.
- registry:   one record per closing run (who, when, inputs, engine version, job, totals).
- publish:    writes results and the run record to the CTDF publication zone, and refuses to
              overwrite a frozen closing.
"""
