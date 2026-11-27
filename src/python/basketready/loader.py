"""Explicit CrunchCo mappings and transactional SCO imports.

Parsing has no IRIS dependency. The supplied IRIS module is used only by load_dir.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from itertools import islice
from pathlib import Path
import csv
import re


@dataclass(frozen=True)
class FileMapping:
    table: str
    columns: dict[str, str]
    ignored: dict[str, str] = field(default_factory=dict)


# Ordered parents before children, including both order and shipment line parents.
MAPPINGS = {
    "locations.csv": FileMapping("Location", {
        "ID": "uid", "Name": "name", "Type": "type", "Status": "status",
        "Street": "street", "City": "city", "State": "stateProvince",
        "Country": "country", "Zip": "postalCode", "Coordinates": "coordinates",
    }),
    "products.csv": FileMapping("Product", {
        "ID": "uid", "Name": "name", "Type": "type", "Brand": "productBrand",
        "Category": "productCategory", "Family": "productFamily",
    }, {"ImageUrl": "SC_Data.Product has no image URL column"}),
    "carriers.csv": FileMapping("Carrier", {
        "ID": "uid", "Name": "name", "Type": "type", "Status": "status",
    }),
    "customers.csv": FileMapping("Customer", {
        "ID": "uid", "Name": "name", "Type": "type", "Status": "status",
        "PrimaryLocation": "primaryLocationId",
    }),
    "suppliers.csv": FileMapping("Supplier", {
        "ID": "uid", "Name": "name", "Type": "type", "Status": "status",
        "PrimaryLocation": "primaryLocationId",
    }),
    "BOM.csv": FileMapping("BOM", {
        "bomid": "uid", "ProductId": "productId", "ItemId": "itemId",
        "Parent Item Id": "parentItemId", "Quantity": "quantity",
        "Unit of Measure": "unitOfMeasure", "Is Alternate": "isAlternate",
        "SubstituteFor": "substituteFor",
    }),
    "productInventory.csv": FileMapping("ProductInventory", {
        "id": "uid", "LocationId": "siteLocationId", "ProductId": "productId",
        "Quantity": "quantity", "UoM": "quantityUom", "ExpirationDate": "expirationDate",
    }),
    "inventoryThresholds.csv": FileMapping("InventoryThreshold", {
        "id": "uid", "LocationId": "siteLocationId", "ProductId": "productId",
        "UpperThreshold": "quantityUpperThreshold", "LowerThreshold": "quantityLowerThreshold",
    }),
    "demandPlan.csv": FileMapping("DemandPlan", {
        "ID": "uid", "Product": "productId", "Location": "locationId",
        "StartDate": "startDate", "PeriodLength": "timeFrameDays",
        "Quantity": "quantity", "QuantityUOM": "quantityUom",
    }),
    "purchaseOrders.csv": FileMapping("PurchaseOrder", {
        "ID": "uid", "SupplierId": "supplierId", "Status": "orderStatus",
        "PlacedDate": "orderPlacedDate", "ShipTo": "shipToLocationId",
        "OrderValue": "orderValue", "ValueCurrency": "orderCurrency",
        "RequestShipDate": "requestedShipDate", "RequestedDeliveryDate": "requestedDeliveryDate",
    }),
    "salesOrders.csv": FileMapping("SalesOrder", {
        "ID": "uid", "CustomerId": "customerId", "Status": "orderStatus",
        "PlacedDate": "orderPlacedDate", "ShipTo": "shipToLocationId",
        "OrderValue": "orderValue", "ValueCurrency": "orderCurrency",
        "RequestShipDate": "requestedShipDate", "RequestedDeliveryDate": "requestedDeliveryDate",
        "CommittedShipDate": "committedShipDate", "CommittedDeliveryDate": "committedDeliveryDate",
    }, {"Type": "SC_Data.SalesOrder has no order type column"}),
    "purchaseOrderLines.csv": FileMapping("PurchaseOrderLine", {
        "ID": "uid", "OrderId": "purchaseOrderId", "lineNumber": "lineNumber",
        "ProductId": "productId", "Quantity": "quantity", "UoM": "unitOfMeasure",
        "Status": "status", "Value": "value", "Currency": "valueCurrency",
    }),
    "salesOrderLines.csv": FileMapping("SalesOrderLine", {
        "ID": "uid", "OrderId": "salesOrderId", "lineNumber": "lineNumber",
        "ProductId": "productId", "Quantity": "quantity", "UoM": "unitOfMeasure",
        "Status": "status", "Value": "value", "Currency": "valueCurrency",
    }),
    "supplyShipments.csv": FileMapping("SupplyShipment", {
        "ID": "uid", "SupplierId": "supplierId", "Status": "status", "CarrierID": "carrierId",
        "OriginId": "originLocationId", "DestinationId": "destinationLocationId",
        "ShipDate": "actualShipDate", "ETA": "estimatedTimeOfArrival",
        "DeliveryDate": "actualTimeOfArrival", "RequestedDeliveryDate": "requestedTimeOfArrival",
        "CommittedDeliveryDate": "committedTimeOfArrival", "TransportMode": "transportMode",
        "LatestCoordinate": "latestCoordinate",
    }),
    "salesShipments.csv": FileMapping("SalesShipment", {
        "ID": "uid", "CustomerId": "customerId", "Status": "status", "CarrierID": "carrierId",
        "OriginId": "originLocationId", "DestinationId": "destinationLocationId",
        "ShipDate": "actualShipDate", "ETA": "estimatedTimeOfArrival",
        "DeliveryDate": "actualTimeOfArrival", "RequestedDeliveryDate": "requestedTimeOfArrival",
        "CommittedDeliveryDate": "committedTimeOfArrival", "TransportMode": "transportMode",
        "LatestCoordinate": "latestCoordinate",
    }),
    "supplyShipmentLines.csv": FileMapping("SupplyShipmentLine", {
        "ID": "uid", "ShipmentId": "supplyShipmentId", "lineNumber": "lineNumber",
        "OrderLineId": "purchaseOrderLineId", "OrderId": "purchaseOrderId",
        "OrderLineNumber": "purchaseOrderLineNumber", "ProductId": "productId",
        "Quantity": "quantityShipped", "UoM": "unitOfMeasure",
    }),
    "salesShipmentLines.csv": FileMapping("SalesShipmentLine", {
        "ID": "uid", "ShipmentId": "salesShipmentId", "lineNumber": "lineNumber",
        "OrderLineId": "salesOrderLineId", "OrderId": "salesOrderId",
        "OrderLineNumber": "salesOrderLineNumber", "ProductId": "productId",
        "Quantity": "quantityShipped", "UoM": "unitOfMeasure",
    }),
}


def convert_value(value, data_type):
    """Return SQL external-format values, preserving numeric precision."""
    if value is None or not value.strip():
        return None
    value = value.strip()
    kind = data_type.lower()
    if kind in {"varchar", "char", "longvarchar"}:
        return value
    if kind == "bit":
        if value.upper() in {"YES", "TRUE", "1"}:
            return 1
        if value.upper() in {"NO", "FALSE", "0"}:
            return 0
        raise ValueError(f"Invalid boolean: {value!r}")
    if kind in {"integer", "bigint", "smallint"}:
        return int(value)
    if kind in {"numeric", "decimal", "double", "float", "real"}:
        try:
            result = Decimal(value)
        except InvalidOperation as exc:
            raise ValueError(f"Invalid number: {value!r}") from exc
        if not result.is_finite():
            raise ValueError(f"Non-finite number: {value!r}")
        return result
    if kind == "date":
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError(f"Invalid date: {value!r}")
        return date.fromisoformat(value).isoformat()
    if kind == "timestamp":
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return date.fromisoformat(value).isoformat() + " 00:00:00"
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", value):
            raise ValueError(f"Invalid timestamp: {value!r}")
        return datetime.fromisoformat(value).isoformat(sep=" ")
    raise ValueError(f"Unsupported SQL data type: {data_type}")


def target_columns(mapping):
    columns = list(mapping.columns.values())
    if mapping.table == "Location":
        columns.extend(["latitude", "longitude"])
    if mapping.table == "ProductInventory":
        columns.append("lotNumber")
    return columns


def validate_headers(headers, mapping):
    expected = set(mapping.columns) | set(mapping.ignored)
    if headers is None or len(headers) != len(set(headers)) or set(headers) != expected:
        actual = set(headers or [])
        raise ValueError(f"Invalid headers for {mapping.table}: "
                         f"unknown={sorted(actual - expected)}, missing={sorted(expected - actual)}")


def parse_row(row, mapping, schema):
    result = {column: convert_value(row[header], schema[column][0])
              for header, column in mapping.columns.items()}
    if not result["uid"]:
        raise ValueError("Missing uid")
    if mapping.table == "ProductInventory":
        # The source has one expiration date per row, with no separate lot ID.
        result["lotNumber"] = result["uid"]
    if mapping.table == "Location":
        result["latitude"] = result["longitude"] = None
        if result["coordinates"] is not None:
            parts = result["coordinates"].split(",")
            if len(parts) != 2:
                raise ValueError("Coordinates must contain latitude, longitude")
            lat, lon = [convert_value(part, "numeric") for part in parts]
            if lat is None or lon is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("Coordinates outside latitude/longitude bounds")
            result["latitude"], result["longitude"] = str(lat), str(lon)
    for column, value in result.items():
        if value is None and schema[column][1] == "NO":
            raise ValueError(f"Missing required column {column}")
    return result


def batches(rows, size):
    iterator = iter(rows)
    while batch := list(islice(iterator, size)):
        yield batch


def read_schema(iris):
    schema = {}
    for table, column, kind, nullable in iris.sql.exec(
        "SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE, IS_NULLABLE "
        "FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = ?", "SC_Data"
    ):
        schema.setdefault(table, {})[column] = (kind, nullable)
    return schema


def write_statement(table, record, is_update):
    """Bind non-null values and emit SQL NULL for absent values.

    SCO 2026.1 timestamp validation rejects Python None bound through
    iris.sql.exec. SQL NULL literals preserve null semantics for those columns.
    Identifiers come exclusively from the validated mapping, never CSV values.
    """
    columns = [column for column in record if not is_update or column != "uid"]
    expressions = ["NULL" if record[column] is None else "?" for column in columns]
    values = [record[column] for column in columns if record[column] is not None]
    if is_update:
        assignments = ", ".join(f'"{column}" = {expression}'
                                for column, expression in zip(columns, expressions))
        sql = f'UPDATE {table} SET {assignments} WHERE "uid" = ?'
        values.append(record["uid"])
    else:
        quoted = ", ".join(f'"{column}"' for column in columns)
        sql = f"INSERT INTO {table} ({quoted}) VALUES ({', '.join(expressions)})"
    return sql, [str(value) if isinstance(value, Decimal) else value for value in values]


def load_dir(directory, iris, batch_size=250):
    """Upsert bounded batches, committing only after an entire file succeeds.

    Each invocation owns its transactions. An outer transaction is rejected so
    callers cannot accidentally mistake a nested commit for a durable import.
    """
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    if iris.tlevel():
        raise ValueError("Loader requires no active transaction")
    directory = Path(directory)
    actual_files = {path.name for path in directory.glob("*.csv")}
    if actual_files != set(MAPPINGS):
        raise ValueError(f"CSV files differ: unknown={sorted(actual_files - set(MAPPINGS))}, "
                         f"missing={sorted(set(MAPPINGS) - actual_files)}")
    schema = read_schema(iris)
    # Validate all mappings and headers before making the first database change.
    for filename, mapping in MAPPINGS.items():
        for column in target_columns(mapping):
            if column not in schema.get(mapping.table, {}):
                raise ValueError(f"Missing schema target SC_Data.{mapping.table}.{column}")
        with (directory / filename).open(newline="", encoding="utf-8-sig") as source:
            validate_headers(next(csv.reader(source), None), mapping)

    summaries = {}
    for filename, mapping in MAPPINGS.items():
        table = f'SC_Data."{mapping.table}"'
        counts = Counter(inserted=0, updated=0, skipped=0)
        skipped_reasons = Counter()
        seen = set()
        line_number = 1
        current_uid = None
        iris.tstart()
        try:
            with (directory / filename).open(newline="", encoding="utf-8-sig") as source:
                reader = csv.DictReader(source)
                numbered = ((reader.line_num, row) for row in reader)
                for batch in batches(numbered, batch_size):
                    parsed = []
                    for line_number, row in batch:
                        if None in row or any(value is None for value in row.values()):
                            raise ValueError("CSV row has the wrong number of fields")
                        if not any(value.strip() for value in row.values()):
                            counts["skipped"] += 1
                            skipped_reasons["empty row"] += 1
                            continue
                        record = parse_row(row, mapping, schema[mapping.table])
                        if record["uid"] in seen:
                            raise ValueError(f"Duplicate CSV uid: {record['uid']}")
                        seen.add(record["uid"])
                        parsed.append((line_number, record))
                    if not parsed:
                        continue
                    ids = [record["uid"] for _, record in parsed]
                    slots = ", ".join("?" for _ in ids)
                    existing = {row[0] for row in iris.sql.exec(
                        f'SELECT "uid" FROM {table} WHERE "uid" IN ({slots})', *ids)}
                    for line_number, record in parsed:
                        current_uid = record["uid"]
                        is_update = record["uid"] in existing
                        sql, values = write_statement(table, record, is_update)
                        iris.sql.exec(sql, *values)
                        counts["updated" if is_update else "inserted"] += 1
            iris.tcommit()
        except Exception as exc:
            iris.trollbackone()
            raise RuntimeError(f"{filename}, CSV line {line_number}, uid={current_uid!r}: "
                               f"{exc}; file rolled back") from exc
        summaries[mapping.table] = dict(counts)
        reasons = ", ".join(f"{reason}: {count}" for reason, count in skipped_reasons.items()) or "none"
        print(f"SC_Data.{mapping.table}: loaded={counts['inserted'] + counts['updated']} "
              f"inserted={counts['inserted']} updated={counts['updated']} "
              f"skipped={counts['skipped']} ({reasons})", flush=True)
        for header, reason in mapping.ignored.items():
            print(f"  Ignored header {filename}.{header}: {reason}", flush=True)
    print("BasketReady data load complete.", flush=True)
    return summaries
