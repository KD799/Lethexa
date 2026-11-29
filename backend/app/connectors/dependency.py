
from collections import deque

from psycopg import sql


# Only tables explicitly approved for deletion.
ALLOWED_TABLES = {
    "customers": "customer_id",
    "addresses": "address_id",
    "app_logs": "log_id",
    "orders": "order_id",
    "delivery_logs": "log_id",
    "order_items": "item_id",
    "payments": "payment_id",
    "support_tickets": "ticket_id",
}

# Child table, child FK column, parent table, parent PK column.
# Products and employees are deliberately excluded.
FOREIGN_KEYS = (
    ("addresses", "customer_id", "customers", "customer_id"),
    ("app_logs", "customer_id", "customers", "customer_id"),
    ("orders", "customer_id", "customers", "customer_id"),
    ("delivery_logs", "order_id", "orders", "order_id"),
    ("order_items", "order_id", "orders", "order_id"),
    ("payments", "order_id", "orders", "order_id"),
    ("support_tickets", "customer_id", "customers", "customer_id"),
)

MAX_EXPANDED_RECORDS = 10000


def _record_key(table, reference):
    return table, tuple(sorted(reference.items()))


def expand_deletion_records(conn, direct_records):
    """
    Expand direct matching records through the approved FK graph.

    Returns child-first deletion records. This function only performs
    SELECT queries; it never deletes or modifies source records.
    """

    if not direct_records:
        return []

    records = {}
    queue = deque()

    for record in direct_records:
        table = record.get("table")
        reference = record.get("record_reference")

        if table not in ALLOWED_TABLES:
            raise ValueError(
                f"Direct record table is not approved: {table}"
            )

        expected_pk = ALLOWED_TABLES[table]

        if (
            not isinstance(reference, dict)
            or set(reference) != {expected_pk}
            or reference[expected_pk] is None
        ):
            raise ValueError(
                f"Invalid primary-key reference for {table}"
            )

        key = _record_key(table, reference)

        if key not in records:
            records[key] = {
                "table": table,
                "record_reference": reference,
                "related_record": None,
                "_depth": 0,
            }
            queue.append(key)

    while queue:
        parent_key = queue.popleft()
        parent = records[parent_key]

        parent_table = parent["table"]
        parent_reference = parent["record_reference"]
        parent_depth = parent["_depth"]

        parent_pk = ALLOWED_TABLES[parent_table]
        parent_value = parent_reference[parent_pk]

        for child_table, child_fk, fk_parent, fk_parent_pk in FOREIGN_KEYS:
            if fk_parent != parent_table:
                continue

            if child_table not in ALLOWED_TABLES:
                raise ValueError(
                    f"Foreign-key child is not approved: {child_table}"
                )

            if fk_parent_pk != parent_pk:
                raise ValueError(
                    f"Unexpected parent key for {parent_table}"
                )

            child_pk = ALLOWED_TABLES[child_table]

            query = sql.SQL(
                "SELECT {child_pk} FROM public.{child_table} "
                "WHERE {child_fk} = %s"
            ).format(
                child_pk=sql.Identifier(child_pk),
                child_table=sql.Identifier(child_table),
                child_fk=sql.Identifier(child_fk),
            )

            rows = conn.execute(query, (parent_value,)).fetchall()

            for row in rows:
                child_value = row[0]

                if child_value is None:
                    continue

                child_reference = {child_pk: child_value}
                child_key = _record_key(
                    child_table,
                    child_reference,
                )

                if child_key in records:
                    continue

                records[child_key] = {
                    "table": child_table,
                    "record_reference": child_reference,
                    "related_record": {
                        "table": parent_table,
                        "record_reference": parent_reference,
                    },
                    "_depth": parent_depth + 1,
                }

                if len(records) > MAX_EXPANDED_RECORDS:
                    raise ValueError(
                        "Dependency expansion exceeded the "
                        f"{MAX_EXPANDED_RECORDS}-record safety limit."
                    )

                queue.append(child_key)

    # Descendants must be deleted before their parents.
    max_depth = max(
        record["_depth"] for record in records.values()
    )

    result = []

    for record in records.values():
        depth = record.pop("_depth")

        result.append({
            **record,
            "deletion_order": max_depth - depth,
        })

    result.sort(
        key=lambda item: (
            item["deletion_order"],
            item["table"],
            str(next(iter(item["record_reference"].values()))),
        )
    )

    return result
