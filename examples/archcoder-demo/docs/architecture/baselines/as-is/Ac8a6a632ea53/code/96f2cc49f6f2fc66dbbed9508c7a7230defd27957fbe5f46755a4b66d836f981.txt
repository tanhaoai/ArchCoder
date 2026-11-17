"""Run the order demo with SQLite and a simulated payment provider."""

import argparse
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Order:
    id: str
    total: int


def connect(database: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(database)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize(database: Path) -> None:
    database.parent.mkdir(parents=True, exist_ok=True)
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    with closing(connect(database)) as connection:
        connection.executescript(schema)


def charge(order: Order, *, decline: bool = False) -> int:
    """Return the simulated charge amount in minor currency units."""
    return 0 if decline else order.total


def lookup(connection: sqlite3.Connection, order_id: str) -> dict | None:
    row = connection.execute(
        "SELECT orders.id, orders.total, orders.status, payments.charged "
        "FROM orders LEFT JOIN payments ON orders.id = payments.order_id "
        "WHERE orders.id = ?",
        (order_id,),
    ).fetchone()
    return dict(row) if row else None


def submit(order: Order, database: Path, *, decline: bool = False) -> dict:
    if not order.id.strip() or type(order.total) is not int or order.total <= 0:
        raise ValueError("Provide an order ID and a positive integer amount")

    with closing(connect(database)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        existing = lookup(connection, order.id)
        if existing is not None:
            if existing["total"] != order.total:
                raise ValueError("The order ID already belongs to a different amount")
            return existing

        connection.execute(
            "INSERT INTO orders (id, total, status) VALUES (?, ?, 'pending')",
            (order.id, order.total),
        )
        charged = charge(order, decline=decline)
        status = "paid" if charged else "declined"
        connection.execute(
            "INSERT INTO payments (order_id, charged) VALUES (?, ?)",
            (order.id, charged),
        )
        connection.execute(
            "UPDATE orders SET status = ? WHERE id = ?", (status, order.id)
        )
        return {"id": order.id, "total": order.total, "status": status, "charged": charged}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--db", type=Path, default=Path(__file__).parent / ".cache/demo/orders.sqlite3"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    submit_command = commands.add_parser("submit", help="Submit or replay an order")
    submit_command.add_argument("order_id")
    submit_command.add_argument("total", type=int)
    submit_command.add_argument("--decline", action="store_true")
    status_command = commands.add_parser("status", help="Look up an order")
    status_command.add_argument("order_id")
    args = parser.parse_args()

    try:
        initialize(args.db)
        if args.command == "submit":
            result = submit(Order(args.order_id, args.total), args.db, decline=args.decline)
        else:
            with closing(connect(args.db)) as connection:
                result = lookup(connection, args.order_id)
            if result is None:
                parser.exit(1, "Order not found\n")
    except (ValueError, sqlite3.Error) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
