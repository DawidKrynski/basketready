"""Validate against the SCO schema exported from the local 2026.1 instance."""

from collections import defaultdict
from decimal import Decimal
from pathlib import Path
import csv
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "python"))
from basketready.loader import (  # noqa: E402
    MAPPINGS, batches, convert_value, parse_row, target_columns, validate_headers, write_statement,
)


@pytest.fixture(scope="module")
def schema():
    result = defaultdict(dict)
    with (ROOT / "tests/fixtures/sc_data_columns.tsv").open() as source:
        for table, column, kind, nullable in csv.reader(source, delimiter="\t"):
            result[table][column] = (kind, nullable)
    return result


def test_every_csv_has_explicit_mapping():
    assert {p.name for p in (ROOT / "data/crunchco").glob("*.csv")} == set(MAPPINGS)


@pytest.mark.parametrize("filename", MAPPINGS)
def test_headers_targets_and_every_source_row(filename, schema):
    mapping = MAPPINGS[filename]
    assert not (set(mapping.columns) & set(mapping.ignored))
    assert set(target_columns(mapping)) <= set(schema[mapping.table])
    assert len(target_columns(mapping)) == len(set(target_columns(mapping)))
    with (ROOT / "data/crunchco" / filename).open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        validate_headers(reader.fieldnames, mapping)
        ids = set()
        for row in reader:
            record = parse_row(row, mapping, schema[mapping.table])
            assert record["uid"] not in ids
            ids.add(record["uid"])
            if mapping.table == "ProductInventory":
                assert record["lotNumber"] == record["uid"]


def test_foreign_key_order_and_source_references(schema):
    order = {mapping.table: index for index, mapping in enumerate(MAPPINGS.values())}
    records = {}
    for filename, mapping in MAPPINGS.items():
        with (ROOT / "data/crunchco" / filename).open(newline="", encoding="utf-8-sig") as source:
            records[mapping.table] = [parse_row(row, mapping, schema[mapping.table])
                                      for row in csv.DictReader(source)]
    ids = {table: {row["uid"] for row in rows} for table, rows in records.items()}
    with (ROOT / "tests/fixtures/sc_data_fks.tsv").open() as source:
        for table, column, parent, parent_column in csv.reader(source, delimiter="\t"):
            if table not in records:
                continue
            if table != parent:
                assert order[parent] < order[table], (table, parent)
            assert parent_column == "uid"
            for row in records[table]:
                if row.get(column) is not None:
                    assert row[column] in ids[parent], (table, row["uid"], column, row[column])


@pytest.mark.parametrize("value,kind,expected", [
    ("", "timestamp", None), ("  ", "numeric", None), (None, "bit", None),
    (" 00123 ", "varchar", "00123"), ("0", "integer", 0), ("-23", "bigint", -23),
    ("123.4500", "numeric", Decimal("123.4500")), ("1e3", "decimal", Decimal("1000")),
    ("YES", "bit", 1), ("no", "bit", 0), ("true", "bit", 1), ("FALSE", "bit", 0),
    ("1", "bit", 1), ("0", "bit", 0), ("2026-12-07", "date", "2026-12-07"),
    ("2026-12-07", "timestamp", "2026-12-07 00:00:00"),
    ("2026-12-07 09:02:03", "timestamp", "2026-12-07 09:02:03"),
])
def test_conversions(value, kind, expected):
    assert convert_value(value, kind) == expected


@pytest.mark.parametrize("value,kind", [
    ("maybe", "bit"), ("1.5", "integer"), ("no", "numeric"), ("NaN", "numeric"),
    ("Infinity", "numeric"), ("2026-02-30", "date"), ("12/07/2026", "date"),
    ("2026-12-07 25:00:00", "timestamp"), ("20261207", "timestamp"),
    ("2026-12-07T09:00:00Z", "timestamp"), ("value", "unsupported"),
])
def test_invalid_conversions(value, kind):
    with pytest.raises(ValueError):
        convert_value(value, kind)


def test_derived_coordinates_and_nulls(schema):
    mapping = MAPPINGS["locations.csv"]
    row = {header: "" for header in mapping.columns}
    row.update(ID="LOC-TEST", Coordinates="40.264070, -76.795410")
    result = parse_row(row, mapping, schema["Location"])
    assert result["coordinates"] == "40.264070, -76.795410"
    assert result["latitude"] == "40.264070"
    assert result["longitude"] == "-76.795410"
    row["Coordinates"] = ""
    result = parse_row(row, mapping, schema["Location"])
    assert result["latitude"] is result["longitude"] is None
    for invalid in ["91,0", "0,-181", "1", "1,2,3", "NaN,0", ","]:
        row["Coordinates"] = invalid
        with pytest.raises(ValueError):
            parse_row(row, mapping, schema["Location"])


def test_unknown_missing_and_duplicate_headers_rejected():
    mapping = MAPPINGS["carriers.csv"]
    for headers in [None, ["ID"], list(mapping.columns) + ["Unknown"],
                    list(mapping.columns) + ["ID"]]:
        with pytest.raises(ValueError):
            validate_headers(headers, mapping)


def test_required_uid_and_line_number(schema):
    mapping = MAPPINGS["salesOrderLines.csv"]
    row = {header: "" for header in mapping.columns}
    with pytest.raises(ValueError, match="Missing uid"):
        parse_row(row, mapping, schema[mapping.table])
    row["ID"] = "LINE-1"
    with pytest.raises(ValueError, match="lineNumber"):
        parse_row(row, mapping, schema[mapping.table])


def test_bounded_batches():
    assert list(batches(iter(range(7)), 3)) == [[0, 1, 2], [3, 4, 5], [6]]


@pytest.mark.parametrize("is_update", [False, True])
def test_null_literals_and_parameterized_values(is_update):
    record = {"uid": "O'Brien", "actualTimeOfArrival": None, "weight": Decimal("0.10")}
    sql, params = write_statement('SC_Data."SupplyShipment"', record, is_update)
    assert "O'Brien" not in sql
    assert "NULL" in sql
    assert None not in params
    assert sql.count("?") == len(params)
    assert params == (["0.10", "O'Brien"] if is_update else ["O'Brien", "0.10"])


@pytest.fixture
def isolated_loader(monkeypatch):
    """Exercise real SQL and rollback on the host without an IRIS dependency."""
    import sqlite3
    import basketready.loader as loader

    class Database:
        def __init__(self):
            self.connection = sqlite3.connect(":memory:", isolation_level=None)
            self.connection.execute("ATTACH DATABASE ':memory:' AS SC_Data")
            self.connection.execute("CREATE TABLE SC_Data.Carrier "
                                    "(uid TEXT PRIMARY KEY, name TEXT, type TEXT, status TEXT)")
            self.sql = self

        def exec(self, sql, *params):
            return self.connection.execute(sql, params).fetchall()

        def tlevel(self):
            return int(self.connection.in_transaction)

        def tstart(self):
            self.connection.execute("BEGIN")

        def tcommit(self):
            self.connection.execute("COMMIT")

        def trollbackone(self):
            self.connection.execute("ROLLBACK")

    monkeypatch.setattr(loader, "MAPPINGS", {"carriers.csv": MAPPINGS["carriers.csv"]})
    monkeypatch.setattr(loader, "read_schema", lambda _: {
        "Carrier": {"uid": ("varchar", "NO"), "name": ("varchar", "YES"),
                    "type": ("varchar", "YES"), "status": ("varchar", "YES")}})
    db = Database()
    yield loader, db
    db.connection.close()


def test_upsert_changes_existing_values_and_skips_empty_rows(tmp_path, isolated_loader):
    loader, db = isolated_loader
    source = tmp_path / "carriers.csv"
    source.write_text("ID,Name,Type,Status\nC1,Original,Common,Active\n,,,\n")
    first = loader.load_dir(tmp_path, db, batch_size=1)
    assert first["Carrier"] == {"inserted": 1, "updated": 0, "skipped": 1}
    source.write_text("ID,Name,Type,Status\nC1,Changed,,Active\nC2,New,Common,Active\n")
    second = loader.load_dir(tmp_path, db, batch_size=1)
    assert second["Carrier"] == {"inserted": 1, "updated": 1, "skipped": 0}
    assert db.exec("SELECT uid,name,type FROM SC_Data.Carrier ORDER BY uid") == [
        ("C1", "Changed", None), ("C2", "New", "Common")]
    third = loader.load_dir(tmp_path, db, batch_size=1)
    assert third["Carrier"] == {"inserted": 0, "updated": 2, "skipped": 0}


@pytest.mark.parametrize("bad_row", ["C1,Duplicate,Common,Active", ",Missing,Common,Active",
                                         "C2,TooFew", "C2,Too,Many,Fields,Extra"])
def test_late_bad_row_rolls_back_entire_file(tmp_path, isolated_loader, bad_row):
    loader, db = isolated_loader
    db.exec("INSERT INTO SC_Data.Carrier (uid,name) VALUES (?,?)", "C1", "Original")
    (tmp_path / "carriers.csv").write_text(
        "ID,Name,Type,Status\nC1,Changed,Common,Active\n" + bad_row + "\n")
    with pytest.raises(RuntimeError, match="file rolled back"):
        loader.load_dir(tmp_path, db, batch_size=1)
    assert db.exec("SELECT uid,name FROM SC_Data.Carrier") == [("C1", "Original")]
    assert db.tlevel() == 0
