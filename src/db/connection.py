"""Database connection and management utilities."""

import logging
from contextlib import contextmanager
from typing import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages database connections and operations."""

    def __init__(self, database_url: str):
        """Initialize database manager.

        Args:
            database_url: SQLAlchemy database URL
        """
        self.database_url = database_url
        self.engine: Engine = create_engine(database_url)
        self.SessionLocal = sessionmaker(bind=self.engine)

        logger.info(f"Database engine created: {database_url}")

    @contextmanager
    def get_session(self) -> Generator[Session, None, None]:
        """Get a database session with automatic commit/rollback.

        Yields:
            SQLAlchemy Session object

        Usage:
            with db_manager.get_session() as session:
                session.execute(query)
        """
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
            logger.debug("Session committed")
        except Exception as e:
            session.rollback()
            logger.error(f"Session rollback due to error: {e}")
            raise
        finally:
            session.close()

    def execute_sql_file(self, filepath: str) -> None:
        """Execute SQL file.

        Args:
            filepath: Path to SQL file to execute

        Raises:
            FileNotFoundError: If file doesn't exist
            Exception: If SQL execution fails
        """
        try:
            with open(filepath, "r") as f:
                sql_content = f.read()

            with self.engine.connect() as conn:
                # Execute statements separated by semicolons
                for statement in sql_content.split(";"):
                    statement = statement.strip()
                    if statement:
                        conn.execute(text(statement))
                conn.commit()

            logger.info(f"Successfully executed SQL file: {filepath}")

        except FileNotFoundError:
            logger.error(f"SQL file not found: {filepath}")
            raise
        except Exception as e:
            logger.error(f"Error executing SQL file {filepath}: {e}")
            raise

    def table_exists(self, table_name: str, schema: str = "public") -> bool:
        """Check if a table exists in the database.

        Args:
            table_name: Name of the table
            schema: Schema name (default: public)

        Returns:
            True if table exists, False otherwise
        """
        query = text(
            f"""
            SELECT EXISTS (
                SELECT 1 FROM information_schema.tables
                WHERE table_schema = :schema
                AND table_name = :table_name
            )
            """
        )

        with self.engine.connect() as conn:
            result = conn.execute(query, {"schema": schema, "table_name": table_name})
            return result.scalar()

    def get_row_count(self, table_name: str) -> int:
        """Get row count for a table.

        Args:
            table_name: Name of the table

        Returns:
            Number of rows in table
        """
        query = text(f"SELECT COUNT(*) FROM {table_name}")

        with self.engine.connect() as conn:
            result = conn.execute(query)
            return result.scalar()

    def close(self) -> None:
        """Close database connections."""
        self.engine.dispose()
        logger.info("Database connections closed")
