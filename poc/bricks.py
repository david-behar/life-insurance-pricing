"""Corp bricks (option 2): the stable entry points that entity flows call from a short Python recipe.

A brick is a function of this library, versioned by a git tag (bricks-vN). Each entity project
pins the tag in its library git reference, so a closing keeps the brick version it was run with;
Corp moves entities to a new tag between closings, not during one.
"""
from . import launch, run_matrix

VERSION = "bricks-v2"

MODEL_POINTS = ["contract_id", "cohort", "age", "sex", "amount", "term_years"]
ASSUMPTIONS = ["parameter", "value"]
MORTALITY = ["age", "sex", "qx"]
LAPSE = ["policy_year", "lapse_rate"]


def check_format(df, columns, name):
    """The data model: the entity delivers its data in this format, whatever its source system."""
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError("{}: missing column(s) {} (expected {})".format(name, ", ".join(missing), ", ".join(columns)))
    if df.empty:
        raise ValueError("{}: no rows".format(name))
    if "amount" in columns and (df["amount"] <= 0).any():  # v2: the data model refuses non-positive amounts
        raise ValueError("{}: {} contract(s) with a non-positive amount".format(name, int((df["amount"] <= 0).sum())))
    return df[columns]


def project(product, model_points, assumptions, mortality, lapse_rates, matrix, log=print):
    """Brick 'Projection': one projection job for every run of the matrix. Returns (job, cashflows)."""
    mp = check_format(model_points, MODEL_POINTS, "model_points")
    a = check_format(assumptions, ASSUMPTIONS, "assumptions")
    m = check_format(mortality, MORTALITY, "mortality_table")
    l = check_format(lapse_rates, LAPSE, "lapse_rates") if lapse_rates is not None else None
    return launch.submit_projection(product, mp, a, m, l, matrix, log=log)


def measure(cashflows, assumptions, matrix, product, entity, closing_date):
    """Brick 'Mesure IFRS 17': (contract_groups, csm_release) for every run."""
    return run_matrix.measure_all(cashflows, check_format(assumptions, ASSUMPTIONS, "assumptions"),
                                  matrix, product, entity, closing_date)
