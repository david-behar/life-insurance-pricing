"""The run matrix: one row per run, with shocks on the inputs.

Columns: run, mortality_factor, lapse_factor, discount_rate (blank = keep the assumption).
The central run has factors 1 and no discount override.
"""
import pandas as pd

from .. import ifrs17

COLUMNS = ["run", "mortality_factor", "lapse_factor", "discount_rate"]
CENTRAL = pd.DataFrame([{"run": "central", "mortality_factor": 1.0, "lapse_factor": 1.0, "discount_rate": None}])


def check(run_matrix):
    """Raise a readable error when the matrix is malformed; return it with clean types."""
    missing = [c for c in COLUMNS if c not in run_matrix.columns]
    if missing:
        raise ValueError("Run matrix: missing columns {}".format(", ".join(missing)))
    m = run_matrix[COLUMNS].copy()
    m["run"] = m["run"].astype(str).str.strip()
    if m["run"].eq("").any() or m["run"].duplicated().any():
        raise ValueError("Run matrix: every run needs a unique, non-empty name")
    for col in ["mortality_factor", "lapse_factor", "discount_rate"]:
        m[col] = pd.to_numeric(m[col], errors="coerce")
    bad = m[(m["mortality_factor"] <= 0) | (m["lapse_factor"] < 0) | m["mortality_factor"].isna() | m["lapse_factor"].isna()]
    if len(bad):
        raise ValueError("Run matrix: invalid factors for run(s) {}".format(", ".join(bad["run"])))
    return m


def apply(run, assumptions, mortality, lapse_rates):
    """Inputs of one run: shocked mortality and lapse, discount rate override."""
    mortality = mortality.assign(qx=(mortality["qx"].astype(float) * run["mortality_factor"]).clip(upper=1.0))
    if lapse_rates is not None:
        lapse_rates = lapse_rates.assign(lapse_rate=(lapse_rates["lapse_rate"].astype(float) * run["lapse_factor"]).clip(upper=1.0))
    if pd.notna(run["discount_rate"]):
        assumptions = assumptions.copy()
        assumptions.loc[assumptions["parameter"] == "discount_rate", "value"] = run["discount_rate"]
    return assumptions, mortality, lapse_rates


def project_all(product, model_points, assumptions, mortality, lapse_rates, run_matrix):
    """Cash flows of every run, with a leading 'run' column."""
    out = []
    for run in check(run_matrix).to_dict("records"):
        a, m, l = apply(run, assumptions, mortality, lapse_rates)
        out.append(ifrs17.project_cashflows(product, model_points, a, m, l).assign(run=run["run"]))
    cf = pd.concat(out, ignore_index=True)
    return cf[["run"] + [c for c in cf.columns if c != "run"]]


def measure_all(cashflows, assumptions, run_matrix, product, country, closing_date):
    """(contract_groups, csm_release) of every run, with a leading 'run' column."""
    groups, releases = [], []
    for run in check(run_matrix).to_dict("records"):
        a, _, _ = apply(run, assumptions, pd.DataFrame({"qx": []}), None)
        cf = cashflows[cashflows["run"] == run["run"]].drop(columns="run")
        if cf.empty:
            raise ValueError("No cash flows for run '{}': project it first".format(run["run"]))
        g, r = ifrs17.measure(cf, a, product, country, closing_date)
        groups.append(g.assign(run=run["run"]))
        releases.append(r.assign(run=run["run"]))
    g, r = pd.concat(groups, ignore_index=True), pd.concat(releases, ignore_index=True)
    return g[["run"] + [c for c in g.columns if c != "run"]], r[["run"] + [c for c in r.columns if c != "run"]]
