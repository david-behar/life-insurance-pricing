"""Publish to the CTDF zone (project NOVA_POC_CTDF): results and run records, as CSV files.

Layout of the managed folders (through the public API, so it works from a recipe, a scenario
step, a plugin or a webapp backend):
    ctdf_results : /<entity>/<closing_date>/<process>.csv     (+ FROZEN marker once frozen)
    ctdf_registry: /<closing_date>/<run_id>.csv               (one row, registry.COLUMNS)
A frozen closing is never overwritten: publish() raises instead.
"""
import io

import pandas as pd

from . import registry

CTDF_PROJECT = "NOVA_POC_CTDF"


def _folder(client, name):
    project = client.get_project(CTDF_PROJECT)
    for f in project.list_managed_folders():
        if f["name"] == name:
            return project.get_managed_folder(f["id"])
    raise ValueError("Managed folder '{}' not found in {}".format(name, CTDF_PROJECT))


def _csv(df):
    return io.BytesIO(df.to_csv(index=False).encode("utf-8"))


def is_frozen(client, entity, closing_date):
    paths = [i["path"] for i in _folder(client, "ctdf_results").list_contents()["items"]]
    return "/{}/{}/FROZEN".format(entity, closing_date) in paths


def write_record(client, row):
    df = pd.DataFrame([row])[registry.COLUMNS]
    _folder(client, "ctdf_registry").put_file("/{}/{}.csv".format(row["closing_date"], row["run_id"]), _csv(df))


def publish(client, groups, row):
    """Write the contract groups and the run record. Raise if the closing is frozen."""
    if is_frozen(client, row["entity"], row["closing_date"]):
        raise PermissionError("Closing {} of entity {} is frozen: results are not overwritten".format(
            row["closing_date"], row["entity"]))
    out = groups.assign(entity=row["entity"], process=row["process"], option=row["option"], run_id=row["run_id"])
    _folder(client, "ctdf_results").put_file("/{}/{}/{}.csv".format(row["entity"], row["closing_date"], row["process"]), _csv(out))
    write_record(client, row)


def freeze(client, entity, closing_date, by):
    _folder(client, "ctdf_results").put_file("/{}/{}/FROZEN".format(entity, closing_date),
                                             io.BytesIO("frozen by {}\n".format(by).encode()))
