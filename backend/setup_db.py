"""
setup_db.py - Initialize the BlindCodeDB SQL Server LocalDB database and tables.

Creates the BlindCodeDB database (if it does not exist) on (localdb)\\MSSQLLocalDB
and ensures the Students and CodeDrafts tables exist.
"""

from __future__ import annotations

import pyodbc

MASTER_CONN_STR = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    "SERVER=(localdb)\\MSSQLLocalDB;"
    "DATABASE=master;"
    "Trusted_Connection=yes;"
    "TrustServerCertificate=yes;"
)

DB_CONN_STR = (
    "DRIVER={ODBC Driver 18 for SQL Server};"
    "SERVER=(localdb)\\MSSQLLocalDB;"
    "DATABASE=BlindCodeDB;"
    "Trusted_Connection=yes;"
    "TrustServerCertificate=yes;"
)


def ensure_database() -> None:
    with pyodbc.connect(MASTER_CONN_STR, autocommit=True) as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            IF DB_ID(N'BlindCodeDB') IS NULL
                CREATE DATABASE [BlindCodeDB];
            """
        )


def ensure_tables() -> None:
    with pyodbc.connect(DB_CONN_STR) as conn:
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
    ensure_database()
    ensure_tables()
    print("BlindCodeDB and tables (Students, CodeDrafts) are ready.")
