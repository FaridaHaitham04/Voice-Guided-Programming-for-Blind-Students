"""
database.py – Environment-driven SQL Server connection helper for BlindCode.

Reads DB settings from backend/.env (gitignored) so each developer's local
SQL Server instance ((localdb)\\MSSQLLocalDB, .\\SQLEXPRESS, .\\SQLEXPRESS01, etc.)
works without git conflicts. If DB_SERVER is omitted, auto-probes common local
SQL Server instances and caches the first working one.
"""

from __future__ import annotations

import os
import re
import threading
from pathlib import Path

import pyodbc
from dotenv import load_dotenv

_BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(_BACKEND_DIR / ".env")

DEFAULT_DB_DRIVER = "ODBC Driver 18 for SQL Server"
DEFAULT_DB_NAME = "BlindCodeDB"
FALLBACK_SERVERS: tuple[str, ...] = (
    r"(localdb)\MSSQLLocalDB",
    r".\SQLEXPRESS",
    r".\SQLEXPRESS01",
)

_server_lock = threading.Lock()
_resolved_server: str | None = None
_RE_SAFE_DB_NAME = re.compile(r"^[A-Za-z0-9_]+$")


def get_db_name() -> str:
    """Return the configured database name after validating identifier safety."""
    name = os.getenv("DB_NAME", DEFAULT_DB_NAME).strip() or DEFAULT_DB_NAME
    if not _RE_SAFE_DB_NAME.fullmatch(name):
        raise ValueError(f"Unsafe DB_NAME '{name}'. Only letters, digits, and underscores are allowed.")
    return name


def _format_conn_str(server: str, database: str) -> str:
    driver = os.getenv("DB_DRIVER", DEFAULT_DB_DRIVER).strip() or DEFAULT_DB_DRIVER
    trusted = os.getenv("DB_TRUSTED_CONNECTION", "yes").strip() or "yes"
    trust_cert = os.getenv("DB_TRUST_SERVER_CERTIFICATE", "yes").strip() or "yes"
    return (
        f"DRIVER={{{driver}}};"
        f"SERVER={server};"
        f"DATABASE={database};"
        f"Trusted_Connection={trusted};"
        f"TrustServerCertificate={trust_cert};"
    )


def resolve_db_server() -> str:
    """
    Resolve the SQL Server instance name.

    Uses DB_SERVER from environment if set; otherwise probes common local
    instances and caches the first reachable server.
    """
    global _resolved_server
    configured = os.getenv("DB_SERVER", "").strip()
    if configured:
        return configured

    if _resolved_server is not None:
        return _resolved_server

    with _server_lock:
        if _resolved_server is not None:
            return _resolved_server

        for candidate in FALLBACK_SERVERS:
            try:
                conn = pyodbc.connect(_format_conn_str(candidate, "master"), timeout=2)
                conn.close()
                _resolved_server = candidate
                return _resolved_server
            except Exception:
                continue

        _resolved_server = FALLBACK_SERVERS[0]
        return _resolved_server


def build_connection_string(database: str | None = None, server: str | None = None) -> str:
    """Build an ODBC connection string from environment configuration."""
    custom_full = os.getenv("DB_CONNECTION_STRING", "").strip()
    if custom_full and database is None and server is None:
        return custom_full

    target_db = database if database is not None else get_db_name()
    target_server = server if server is not None else resolve_db_server()
    return _format_conn_str(target_server, target_db)


def get_connection(
    database: str | None = None,
    autocommit: bool = False,
    timeout: int = 5,
):
    """Open and return a pyodbc connection using configured local DB settings."""
    conn_str = build_connection_string(database=database)
    return pyodbc.connect(conn_str, autocommit=autocommit, timeout=timeout)


def check_db_health() -> dict:
    """
    Check SQL Server connectivity without raising exceptions.

    Returns dict with keys: connected, server, database, error.
    """
    db_name = DEFAULT_DB_NAME
    server: str | None = None
    try:
        db_name = get_db_name()
        server = resolve_db_server()
        with get_connection(timeout=2) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return {
            "connected": True,
            "server": server,
            "database": db_name,
            "error": None,
        }
    except Exception as exc:
        return {
            "connected": False,
            "server": server,
            "database": db_name,
            "error": str(exc),
        }
