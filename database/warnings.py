"""
database/warnings.py

Async SQLite database layer for ResearchBot.
Handles persistent storage of moderation warnings and ticket records.
Uses aiosqlite so that all database operations are non-blocking with respect
to the bot's event loop.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import aiosqlite

logger = logging.getLogger("researchbot.database")

DB_PATH = Path(__file__).resolve().parent.parent / "database.db"


@dataclass(slots=True)
class Warning:
    """Represents a single warning record stored in the database."""

    id: int
    guild_id: int
    user_id: int
    moderator_id: int
    reason: str
    created_at: str

    @property
    def created_at_dt(self) -> datetime:
        return datetime.fromisoformat(self.created_at)


@dataclass(slots=True)
class Ticket:
    """Represents a single support ticket record stored in the database."""

    id: int
    guild_id: int
    channel_id: int
    owner_id: int
    status: str
    created_at: str
    closed_at: Optional[str]


class Database:
    """
    Lightweight async wrapper around an SQLite database file.

    A single instance of this class is created on bot startup and attached
    to the bot instance so that every cog can share one connection pool.
    """

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = db_path
        self._connection: Optional[aiosqlite.Connection] = None

    async def connect(self) -> None:
        """Open the database connection and ensure all tables exist."""
        self._connection = await aiosqlite.connect(self.db_path)
        self._connection.row_factory = aiosqlite.Row
        await self._create_tables()
        logger.info("Connected to SQLite database at %s", self.db_path)

    async def close(self) -> None:
        """Close the underlying database connection."""
        if self._connection is not None:
            await self._connection.close()
            logger.info("Database connection closed.")

    @property
    def connection(self) -> aiosqlite.Connection:
        if self._connection is None:
            raise RuntimeError("Database connection has not been established yet.")
        return self._connection

    async def _create_tables(self) -> None:
        """Create all required tables if they do not already exist."""
        await self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS warnings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                moderator_id INTEGER NOT NULL,
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_warnings_guild_user
                ON warnings (guild_id, user_id);

            CREATE TABLE IF NOT EXISTS tickets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                owner_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'open',
                created_at TEXT NOT NULL,
                closed_at TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_tickets_guild_owner
                ON tickets (guild_id, owner_id);

            CREATE TABLE IF NOT EXISTS reaction_roles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                message_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                role_id INTEGER NOT NULL,
                emoji TEXT,
                label TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_reaction_roles_message
                ON reaction_roles (message_id);
            """
        )
        await self.connection.commit()

    # ------------------------------------------------------------------ #
    # Warnings
    # ------------------------------------------------------------------ #

    async def add_warning(
        self, guild_id: int, user_id: int, moderator_id: int, reason: str
    ) -> Warning:
        """Insert a new warning record and return it."""
        created_at = datetime.now(timezone.utc).isoformat()
        cursor = await self.connection.execute(
            """
            INSERT INTO warnings (guild_id, user_id, moderator_id, reason, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (guild_id, user_id, moderator_id, reason, created_at),
        )
        await self.connection.commit()
        warning_id = cursor.lastrowid
        assert warning_id is not None
        return Warning(
            id=warning_id,
            guild_id=guild_id,
            user_id=user_id,
            moderator_id=moderator_id,
            reason=reason,
            created_at=created_at,
        )

    async def get_warnings(self, guild_id: int, user_id: int) -> list[Warning]:
        """Return all warnings for a user in a guild, newest first."""
        cursor = await self.connection.execute(
            """
            SELECT id, guild_id, user_id, moderator_id, reason, created_at
            FROM warnings
            WHERE guild_id = ? AND user_id = ?
            ORDER BY id DESC
            """,
            (guild_id, user_id),
        )
        rows = await cursor.fetchall()
        return [Warning(**dict(row)) for row in rows]

    async def count_warnings(self, guild_id: int, user_id: int) -> int:
        """Return the total number of warnings a user currently has."""
        cursor = await self.connection.execute(
            "SELECT COUNT(*) as count FROM warnings WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        )
        row = await cursor.fetchone()
        return int(row["count"]) if row else 0

    async def remove_warning(self, guild_id: int, warning_id: int) -> bool:
        """
        Remove a specific warning by its ID, scoped to a guild.
        Returns True if a row was deleted, False if no such warning existed.
        """
        cursor = await self.connection.execute(
            "DELETE FROM warnings WHERE guild_id = ? AND id = ?",
            (guild_id, warning_id),
        )
        await self.connection.commit()
        return cursor.rowcount > 0

    async def clear_warnings(self, guild_id: int, user_id: int) -> int:
        """Remove all warnings for a user in a guild. Returns count removed."""
        cursor = await self.connection.execute(
            "DELETE FROM warnings WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        )
        await self.connection.commit()
        return cursor.rowcount

    # ------------------------------------------------------------------ #
    # Tickets
    # ------------------------------------------------------------------ #

    async def create_ticket(self, guild_id: int, channel_id: int, owner_id: int) -> Ticket:
        """Insert a new ticket record and return it."""
        created_at = datetime.now(timezone.utc).isoformat()
        cursor = await self.connection.execute(
            """
            INSERT INTO tickets (guild_id, channel_id, owner_id, status, created_at)
            VALUES (?, ?, ?, 'open', ?)
            """,
            (guild_id, channel_id, owner_id, created_at),
        )
        await self.connection.commit()
        ticket_id = cursor.lastrowid
        assert ticket_id is not None
        return Ticket(
            id=ticket_id,
            guild_id=guild_id,
            channel_id=channel_id,
            owner_id=owner_id,
            status="open",
            created_at=created_at,
            closed_at=None,
        )

    async def get_open_ticket_for_user(
        self, guild_id: int, owner_id: int
    ) -> Optional[Ticket]:
        """Return the user's currently open ticket, if one exists."""
        cursor = await self.connection.execute(
            """
            SELECT id, guild_id, channel_id, owner_id, status, created_at, closed_at
            FROM tickets
            WHERE guild_id = ? AND owner_id = ? AND status = 'open'
            ORDER BY id DESC
            LIMIT 1
            """,
            (guild_id, owner_id),
        )
        row = await cursor.fetchone()
        return Ticket(**dict(row)) if row else None

    async def get_ticket_by_channel(self, channel_id: int) -> Optional[Ticket]:
        """Return the ticket record associated with a given channel ID."""
        cursor = await self.connection.execute(
            """
            SELECT id, guild_id, channel_id, owner_id, status, created_at, closed_at
            FROM tickets
            WHERE channel_id = ?
            LIMIT 1
            """,
            (channel_id,),
        )
        row = await cursor.fetchone()
        return Ticket(**dict(row)) if row else None

    async def close_ticket(self, channel_id: int) -> bool:
        """Mark a ticket as closed. Returns True if a row was updated."""
        closed_at = datetime.now(timezone.utc).isoformat()
        cursor = await self.connection.execute(
            """
            UPDATE tickets
            SET status = 'closed', closed_at = ?
            WHERE channel_id = ? AND status = 'open'
            """,
            (closed_at, channel_id),
        )
        await self.connection.commit()
        return cursor.rowcount > 0

    # ------------------------------------------------------------------ #
    # Reaction Roles
    # ------------------------------------------------------------------ #

    async def add_reaction_role(
        self,
        guild_id: int,
        message_id: int,
        channel_id: int,
        role_id: int,
        label: str,
        emoji: Optional[str] = None,
    ) -> int:
        """Insert a reaction role button mapping and return its row ID."""
        cursor = await self.connection.execute(
            """
            INSERT INTO reaction_roles (guild_id, message_id, channel_id, role_id, emoji, label)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (guild_id, message_id, channel_id, role_id, emoji, label),
        )
        await self.connection.commit()
        row_id = cursor.lastrowid
        assert row_id is not None
        return row_id

    async def get_reaction_roles_for_message(self, message_id: int) -> list[dict]:
        """Return all reaction role mappings for a given message."""
        cursor = await self.connection.execute(
            """
            SELECT id, guild_id, message_id, channel_id, role_id, emoji, label
            FROM reaction_roles
            WHERE message_id = ?
            """,
            (message_id,),
        )
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]
