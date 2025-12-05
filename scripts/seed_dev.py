"""Seed dev data for manual reporting prototype."""
import os
from datetime import date, timedelta

import psycopg

from app.security import get_password_hash

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/ads_manual")


def upsert_org(cur, name: str) -> int:
    cur.execute("SELECT id FROM org WHERE name=%s", (name,))
    row = cur.fetchone()
    if row:
        return row[0]
    cur.execute("INSERT INTO org (name) VALUES (%s) RETURNING id", (name,))
    return cur.fetchone()[0]


def upsert_user(cur, org_id: int, email: str, role: str, password: str) -> int:
    cur.execute("SELECT id FROM app_user WHERE email=%s", (email,))
    row = cur.fetchone()
    if row:
        return row[0]
    cur.execute(
        "INSERT INTO app_user (org_id, email, role, password_hash) VALUES (%s,%s,%s,%s) RETURNING id",
        (org_id, email, role, get_password_hash(password)),
    )
    return cur.fetchone()[0]


def upsert_client(cur, org_id: int, name: str, currency: str = "USD") -> str:
    cur.execute("SELECT id FROM client_account WHERE name=%s AND org_id=%s", (name, org_id))
    row = cur.fetchone()
    if row:
        return row[0]
    cur.execute(
        "INSERT INTO client_account (org_id, name, currency) VALUES (%s,%s,%s) RETURNING id",
        (org_id, name, currency),
    )
    return cur.fetchone()[0]


def ensure_user_client_link(cur, user_id: int, client_id: str):
    cur.execute(
        "SELECT 1 FROM user_client_account WHERE user_id=%s AND client_account_id=%s",
        (user_id, client_id),
    )
    if cur.fetchone():
        return
    cur.execute(
        "INSERT INTO user_client_account (user_id, client_account_id) VALUES (%s,%s)",
        (user_id, client_id),
    )


def ensure_campaign(cur, client_id: str, name: str, channel: str, start: date, end: date) -> str:
    cur.execute(
        "SELECT id FROM campaign WHERE client_account_id=%s AND name=%s",
        (client_id, name),
    )
    row = cur.fetchone()
    if row:
        return row[0]
    cur.execute(
        """
        INSERT INTO campaign (client_account_id, name, channel, objective, start_date, end_date)
        VALUES (%s,%s,%s,%s,%s,%s) RETURNING id
        """,
        (client_id, name, channel, "lead_gen", start, end),
    )
    return cur.fetchone()[0]


def main():
    print(f"Connecting to {DATABASE_URL}")
    with psycopg.connect(DATABASE_URL) as conn:
        conn.autocommit = False
        with conn.cursor() as cur:
            org_id = upsert_org(cur, "Demo Agency")
            admin_id = upsert_user(cur, org_id, "admin@example.com", "admin", "admin123")
            client_user_id = upsert_user(cur, org_id, "client@example.com", "client", "client123")

            acme_id = upsert_client(cur, org_id, "Acme Co", "USD")
            globex_id = upsert_client(cur, org_id, "Globex", "EUR")

            ensure_user_client_link(cur, client_user_id, acme_id)

            today = date.today()
            ensure_campaign(cur, acme_id, "Brand Search", "search", today - timedelta(days=30), today + timedelta(days=30))
            ensure_campaign(cur, acme_id, "Retargeting", "display", today - timedelta(days=45), today + timedelta(days=45))
            ensure_campaign(cur, globex_id, "EU Awareness", "video", today - timedelta(days=20), today + timedelta(days=40))

        conn.commit()
    print("Seed complete: admin=admin@example.com / admin123, client=client@example.com / client123")


if __name__ == "__main__":
    main()
