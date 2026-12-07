"""
setup_db.py - Initialize the BlindCodeDB SQL Server database and tables.

Reads database configuration from backend/.env via database.py (or auto-detects
LocalDB / SQLEXPRESS / SQLEXPRESS01) and ensures the target database and the
Students and CodeDrafts tables exist.
"""

from __future__ import annotations

from database import get_connection, get_db_name, resolve_db_server


def ensure_database() -> None:
    db_name = get_db_name()
    with get_connection(database="master", autocommit=True) as conn:
        cursor = conn.cursor()
        cursor.execute(
            f"""
            IF DB_ID(N'{db_name}') IS NULL
                CREATE DATABASE [{db_name}];
            """
        )


def ensure_tables() -> None:
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            IF OBJECT_ID(N'dbo.Students', N'U') IS NULL
            BEGIN
                CREATE TABLE dbo.Students (
                    StudentID INT IDENTITY(1,1) PRIMARY KEY,
                    Name NVARCHAR(100) NOT NULL,
                    Email NVARCHAR(255) NOT NULL UNIQUE,
                    PasswordHash NVARCHAR(255) NOT NULL,
                    CreatedAt DATETIME2 NOT NULL DEFAULT SYSDATETIME()
                );
            END;
            """
        )
        cursor.execute(
            """
            IF OBJECT_ID(N'dbo.CodeDrafts', N'U') IS NULL
            BEGIN
                CREATE TABLE dbo.CodeDrafts (
                    DraftID INT IDENTITY(1,1) PRIMARY KEY,
                    StudentID INT NOT NULL REFERENCES dbo.Students(StudentID) ON DELETE CASCADE,
                    FileID NVARCHAR(100) NOT NULL,
                    CodeContent NVARCHAR(MAX) NOT NULL,
                    UpdatedAt DATETIME2 NOT NULL DEFAULT SYSDATETIME(),
                    CONSTRAINT UQ_CodeDrafts_Student_File UNIQUE (StudentID, FileID)
                );
            END;
            """
        )
        conn.commit()


if __name__ == "__main__":
    server = resolve_db_server()
    db_name = get_db_name()
    ensure_database()
    ensure_tables()
    print(f"{db_name} on '{server}' and tables (Students, CodeDrafts) are ready.")
