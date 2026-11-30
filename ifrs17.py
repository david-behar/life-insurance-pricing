"""Mini IFRS 17 measurement for the NOVA architecture demo (synthetic, simplified).

Two products share one measurement:
- Savings: euro-fund single-premium contracts, projected with lifelib (euro_fund_projection).
- Loan insurance: death cover on an amortising loan, projected here in a few lines of pandas.

Each product is projected twice: a base run and a stressed run. The measurement then gives,
per group of contracts (product x cohort x onerous or not):
    BEL  = PV(claims + expenses + commissions) - PV(premiums)
    RA   = BEL(stressed) - BEL(base), floored at 0
    CSM  = max(0, -(BEL + RA))           loss component = max(0, BEL + RA)
and releases the CSM over the years in proportion to the policies in force (coverage units).
Model points share one layout for every product: contract_id, cohort, age, sex, amount (single
premium for savings, initial loan amount for loan insurance) and term_years.
Simplifications: annual flows, premiums at the start of the year, other flows mid-year,
one flat discount rate, measurement at initial recognition only.
"""
import numpy as np
import pandas as pd

from . import euro_fund_projection as savings_engine

CASHFLOW_COLUMNS = ["scenario", "contract_id", "cohort", "projection_year", "premiums",
                    "claims", "expenses", "commissions", "policies_in_force"]


def parameters(assumptions):
    """The assumptions sheet (columns parameter, value) as a float Series."""
    return assumptions.set_index("parameter")["value"].astype(float)


def project_cashflows(product, model_points, assumptions, mortality, lapse_rates=None):
    """Base and stressed cash flows per contract and year, in the common format above."""
    if product == "savings":
        return savings_cashflows(model_points, assumptions, mortality, lapse_rates)
    if product == "loan_insurance":
        return loan_cashflows(model_points, assumptions, mortality)
    raise ValueError("Unknown product '{}': expected savings or loan_insurance".format(product))


def savings_cashflows(model_points, assumptions, mortality, lapse_rates):
    a = parameters(assumptions)
    runs = pd.DataFrame([
        {"sensitivity": "base", "mortality_factor": 1.0, "lapse_factor": 1.0, "rate_shift": 0.0},
        {"sensitivity": "stressed", "mortality_factor": a["stress_mortality_factor"],
         "lapse_factor": a["stress_lapse_factor"], "rate_shift": 0.0},
    ])
    fee_grid = pd.DataFrame({"management_fee": [a["management_fee"]]})
    model_points = model_points.rename(columns={"amount": "single_premium"})
    cf = savings_engine.run_all(model_points, mortality, assumptions, lapse_rates, fee_grid, runs)
    cohort = model_points.set_index("contract_id")["cohort"]
    return pd.DataFrame({
        "scenario": cf["sensitivity"],
        "contract_id": cf["contract_id"],
        "cohort": cf["contract_id"].map(cohort).values,
        "projection_year": cf["projection_year"],
        "premiums": cf["premiums"],
        "claims": cf["death_claims"] + cf["surrender_claims"] + cf["maturity_claims"],
        "expenses": cf["expenses"],
        "commissions": cf["commissions"],
        "policies_in_force": cf["policies_in_force"],
    })[CASHFLOW_COLUMNS]


def loan_cashflows(model_points, assumptions, mortality):
    a = parameters(assumptions)
    qx = mortality.set_index(["age", "sex"])["qx"].astype(float)
    out = []
    for scenario, mort_f, prep_f in [("base", 1.0, 1.0),
                                     ("stressed", a["stress_mortality_factor"], a["stress_prepayment_factor"])]:
        for mp in model_points.itertuples(index=False):
            term = int(mp.term_years)
            years = np.arange(1, term + 1)
            q = np.minimum(qx.reindex(list(zip(np.minimum(mp.age + years - 1, 120), [mp.sex] * term))).values * mort_f, 1.0)
            prepay = min(a["prepayment_rate"] * prep_f, 1.0)
            # In force at the start of each year, and outstanding loan (linear amortisation)
            inforce = np.concatenate([[1.0], np.cumprod((1 - q) * (1 - prepay))[:-1]])
            outstanding = mp.amount * (1 - (years - 1) / term)
            premiums = a["premium_rate"] * mp.amount * inforce
            expenses = a["maintenance_expense"] * (1 + a["expense_inflation"]) ** (years - 1) * inforce
            expenses[0] += a["acquisition_expense"]
            out.append(pd.DataFrame({
                "scenario": scenario, "contract_id": mp.contract_id, "cohort": mp.cohort,
                "projection_year": years, "premiums": premiums,
                "claims": inforce * q * outstanding, "expenses": expenses,
                "commissions": a["commission_rate"] * premiums, "policies_in_force": inforce,
            }))
    return pd.concat(out, ignore_index=True)[CASHFLOW_COLUMNS]


def present_values(cashflows, discount_rate):
    """BEL per contract and scenario."""
    year = cashflows["projection_year"]
    df_start = (1 + discount_rate) ** -(year - 1)
    df_mid = (1 + discount_rate) ** -(year - 0.5)
    pv = cashflows.assign(
        bel=(cashflows["claims"] + cashflows["expenses"] + cashflows["commissions"]) * df_mid
        - cashflows["premiums"] * df_start)
    return pv.groupby(["scenario", "contract_id", "cohort"], as_index=False)["bel"].sum()


def measure(cashflows, assumptions, product, country, closing_date):
    """Return (contract_groups, csm_release): the IFRS 17 measurement at initial recognition."""
    a = parameters(assumptions)
    pv = present_values(cashflows, a["discount_rate"])
    by_contract = (pv.pivot_table(index=["contract_id", "cohort"], columns="scenario", values="bel")
                   .reset_index().rename(columns={"base": "bel", "stressed": "bel_stressed"}))
    by_contract["ra"] = (by_contract["bel_stressed"] - by_contract["bel"]).clip(lower=0)
    by_contract["fulfilment_cf"] = by_contract["bel"] + by_contract["ra"]
    # Grouping: a contract is onerous when its fulfilment cash flows are a net outflow
    by_contract["profitability"] = np.where(by_contract["fulfilment_cf"] > 0, "onerous", "profitable")
    keys = ["cohort", "profitability"]
    groups = by_contract.groupby(keys, as_index=False).agg(
        contracts=("contract_id", "count"), bel=("bel", "sum"), ra=("ra", "sum"))
    groups["csm"] = (-(groups["bel"] + groups["ra"])).clip(lower=0)
    groups["loss_component"] = (groups["bel"] + groups["ra"]).clip(lower=0)
    groups.insert(0, "contract_group", product + "_" + country + "_" + groups["cohort"].astype(str)
                  + "_" + groups["profitability"])
    for col, value in [("closing_date", closing_date), ("country", country), ("product", product)]:
        groups.insert(0, col, value)

    # CSM release in proportion to coverage units (policies in force, base run)
    base = cashflows[cashflows["scenario"] == "base"].merge(by_contract[["contract_id"] + keys[1:]], on="contract_id")
    units = base.groupby(keys + ["projection_year"], as_index=False)["policies_in_force"].sum()
    units["share"] = units["policies_in_force"] / units.groupby(keys)["policies_in_force"].transform("sum")
    release = units.merge(groups[keys + ["contract_group", "csm"]], on=keys)
    release["csm_release"] = release["csm"] * release["share"]
    release = release[["contract_group", "projection_year", "policies_in_force", "csm_release"]]
    return groups.round(2), release.round(2)
