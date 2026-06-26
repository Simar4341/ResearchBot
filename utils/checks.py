"""
utils/checks.py

Reusable permission-check decorators for slash commands, built on top of
`discord.app_commands.check`. These centralize permission logic so that
every cog enforces permissions consistently, and so that permission errors
can be caught and formatted uniformly by the global error handler.
"""

from __future__ import annotations

from typing import Callable, TypeVar

import discord
from discord import app_commands

T = TypeVar("T")


class InsufficientPermissions(app_commands.CheckFailure):
    """Raised when a user lacks the Discord permissions required for a command."""

    def __init__(self, missing_permissions: list[str]) -> None:
        self.missing_permissions = missing_permissions
        readable = ", ".join(p.replace("_", " ").title() for p in missing_permissions)
        super().__init__(f"You are missing the following permissions: {readable}")


class NotConfigured(app_commands.CheckFailure):
    """Raised when a command depends on a config value that hasn't been set."""

    def __init__(self, what: str) -> None:
        self.what = what
        super().__init__(f"This server is missing required configuration: {what}")


class TicketSystemError(app_commands.CheckFailure):
    """Raised for ticket-system-specific validation failures."""


def require_permissions(**perms: bool) -> Callable[[T], T]:
    """
    Decorator factory mirroring `app_commands.checks.has_permissions` but
    raising our own `InsufficientPermissions` exception with a friendlier
    message that the global error handler can format into an embed.
    """

    def predicate(interaction: discord.Interaction) -> bool:
        assert interaction.guild is not None and isinstance(
            interaction.user, discord.Member
        )
        member_permissions = interaction.user.guild_permissions
        missing = [
            perm_name
            for perm_name, required_value in perms.items()
            if getattr(member_permissions, perm_name, None) != required_value
        ]
        if missing:
            raise InsufficientPermissions(missing)
        return True

    def decorator(func: T) -> T:
        return app_commands.check(predicate)(func)  # type: ignore[arg-type]

    return decorator


def is_guild_owner_or_admin() -> Callable[[T], T]:
    """Allow only the guild owner or members with Administrator permission."""

    def predicate(interaction: discord.Interaction) -> bool:
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            return False
        if interaction.user.id == interaction.guild.owner_id:
            return True
        if interaction.user.guild_permissions.administrator:
            return True
        raise InsufficientPermissions(["administrator"])

    def decorator(func: T) -> T:
        return app_commands.check(predicate)(func)  # type: ignore[arg-type]

    return decorator


def guild_only() -> Callable[[T], T]:
    """Ensure a command is only usable inside a guild, never in DMs."""

    def predicate(interaction: discord.Interaction) -> bool:
        if interaction.guild is None:
            raise app_commands.CheckFailure("This command can only be used inside a server.")
        return True

    def decorator(func: T) -> T:
        return app_commands.check(predicate)(func)  # type: ignore[arg-type]

    return decorator


def bot_has_permissions(**perms: bool) -> Callable[[T], T]:
    """
    Ensure the bot itself has the required permissions in the current
    channel/guild before attempting an action that would otherwise fail
    with an opaque discord.Forbidden error.
    """

    def predicate(interaction: discord.Interaction) -> bool:
        if interaction.guild is None:
            raise app_commands.CheckFailure("This command can only be used inside a server.")
        me = interaction.guild.me
        if me is None:
            raise app_commands.CheckFailure("Could not resolve the bot's member object.")
        bot_permissions = me.guild_permissions
        missing = [
            perm_name
            for perm_name, required_value in perms.items()
            if getattr(bot_permissions, perm_name, None) != required_value
        ]
        if missing:
            readable = ", ".join(p.replace("_", " ").title() for p in missing)
            raise app_commands.BotMissingPermissions(missing)
        return True

    def decorator(func: T) -> T:
        return app_commands.check(predicate)(func)  # type: ignore[arg-type]

    return decorator
