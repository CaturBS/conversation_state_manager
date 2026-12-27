#!/usr/bin/env python3
"""Ambil history FAILED hari ini dari database state manager.

Jalankan dengan python env conversation-state-manager:
    python ambil-log-failed.py

DATABASE_URL diambil dari environment proses yang mendengarkan port 8000
(/proc/<pid>/environ), atau dari environment/.env bila itu gagal.
Nilainya tidak pernah dicetak. Hasil ditulis ke log-failed.txt.
"""

import os
import re
import subprocess
import sys


def database_url_from_port_8000():
    out = subprocess.run(
        ["ss", "-ltnp"], capture_output=True, text=True
    ).stdout
    for line in out.splitlines():
        if ":8000" not in line:
            continue
        match = re.search(r"pid=(\d+)", line)
        if not match:
            continue
        try:
            with open(f"/proc/{match.group(1)}/environ", "rb") as handle:
                for item in handle.read().split(b"\0"):
                    if item.startswith(b"DATABASE_URL="):
                        return item.split(b"=", 1)[1].decode().strip()
        except OSError:
            continue
    return None


def database_url():
    url = os.getenv("DATABASE_URL") or database_url_from_port_8000()
    if url:
        return url.strip().strip("\"'")
    if os.path.exists(".env"):
        for line in open(".env", encoding="utf-8", errors="ignore"):
            if line.startswith("DATABASE_URL="):
                return line.split("=", 1)[1].strip().strip("\"'")
    return None


def main():
    url = database_url()
    if not url:
        print("DATABASE_URL tidak ketemu dari proses port 8000, environment, atau .env.")
        return 1
    # SQLAlchemy-style prefix tidak dikenal psycopg mentah.
    url = url.replace("postgresql+psycopg://", "postgresql://")
    url = url.replace("postgresql+asyncpg://", "postgresql://")

    import psycopg

    lines = []
    with psycopg.connect(url) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT created_at, state_id, status, api_service_name,
                       left(coalesce(result::text, ''), 1000),
                       left(coalesce(event_data::text, ''), 1000)
                FROM conversation_history
                WHERE status = 'FAILED'
                  AND created_at >= CURRENT_DATE
                ORDER BY created_at DESC
                LIMIT 20
                """
            )
            rows = cur.fetchall()
    if not rows:
        lines.append("Tidak ada history FAILED hari ini.")
    for created_at, state_id, status, service, result, event_data in rows:
        lines.append(f"{created_at} | state={state_id} | {status} | service={service}")
        if result:
            lines.append(f"  result: {result}")
        if event_data:
            lines.append(f"  event_data: {event_data}")
        lines.append("")

    with open("log-failed.txt", "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    print(f"{len(rows)} baris FAILED ditulis ke log-failed.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
