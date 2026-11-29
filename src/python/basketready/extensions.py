"""Synthetic, insert-only extension fixtures installed through the SCO model API."""
import csv
from pathlib import Path

DEFINITIONS = {
    "PackDisposition": [("lotUid", "String"), ("quantity", "Numeric"), ("disposition", "String"), ("decisionUid", "String")],
    "PackLotZone": [("lotUid", "String"), ("zone", "String")],
    "PackComponent": [("productId", "String"), ("humiditySensitive", "Boolean")],
    "PackAssumption": [("value", "Numeric"), ("rationale", "String")],
    "PackExpedite": [("purchaseOrderId", "String"), ("arrivalDate", "Date"), ("expedited", "Boolean")],
}


def create_objects():
    import iris
    from .install import api
    for name, fields in DEFINITIONS.items():
        if not iris.cls("%Dictionary.ClassDefinition")._ExistsId("SC.Data." + name):
            api("/api/SC/scmodel/v1/objects", {
                "objectName": name, "description": "BasketReady packing " + name,
                "attributes": [dict(name=k, dataType=t, required=0, description=k,
                                    **({"maxLength": 256} if t == "String" else {})) for k, t in fields]})


def load(directory):
    import iris
    from .loader import write_statement
    tables = {"bom-alternates.csv": "BOM", "lot-zones.csv": "PackLotZone",
              "component-sensitivity.csv": "PackComponent", "assumptions.csv": "PackAssumption"}
    iris.tstart()
    try:
        for filename, table in tables.items():
            count = 0
            with (Path(directory) / filename).open(newline="") as source:
                for row in csv.DictReader(source):
                    if list(iris.sql.exec(f'SELECT uid FROM SC_Data.{table} WHERE uid=?', row['uid'])):
                        continue
                    sql, args = write_statement('SC_Data.' + table, row, False)
                    iris.sql.exec(sql, *args)
                    count += 1
            print(f"Packing extension {table}: inserted {count}", flush=True)
        iris.tcommit()
    except Exception:
        iris.trollbackone()
        raise
