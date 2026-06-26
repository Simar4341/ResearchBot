"""
main.py

Entry point for ResearchBot.

Responsibilities:
    - Load environment variables (.env) and config.json
    - Construct the bot instance with proper intents
    - Attach shared resources (config, database) to the bot
    - Load all cogs
    - Register persistent views so buttons keep working after a restart
    - Sync application (slash) commands to the configured guild
    - Provide a single, centralized global error handler for app commands
    - Configure file + console logging
"""

from __future__ import annotations

import asyncio
import json
import logging
import logging.handlers
import os
import sys
from pathlib import Path
from typing import Any, Optional

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

from database.warnings import Database
from utils.checks import InsufficientPermissions, NotConfigured, TicketSystemError
from utils.embeds import embeds

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

COGS = (
    "cogs.moderation",
    "cogs.welcome",
    "cogs.announcements",
    "cogs.utility",
    "cogs.logging",
    "cogs.tickets",
    "cogs.autoroles",
    "cogs.reactionroles",
    "cogs.research",
)


def setup_logging() -> logging.Logger:
    """Configure root + bot logging to both console and a rotating file."""
    logger = logging.getLogger("researchbot")
    logger.setLevel(logging.INFO)

    formatter = logging.Formatter(
        fmt="[%(asctime)s] [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    file_handler = logging.handlers.RotatingFileHandler(
        LOG_DIR / "researchbot.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    # Quiet down discord.py's own verbose default logger to WARNING,
    # while keeping our own namespace at INFO.
    discord_logger = logging.getLogger("discord")
    discord_logger.setLevel(logging.WARNING)
    discord_logger.addHandler(console_handler)

    return logger


logger = setup_logging()


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    """Load and validate config.json, raising a clear error if it's malformed."""
    if not path.exists():
        raise FileNotFoundError(
            f"config.json not found at {path}. Copy config.json into the project root."
        )
    with path.open("r", encoding="utf-8") as fp:
        try:
            data: dict[str, Any] = json.load(fp)
        except json.JSONDecodeError as exc:
            raise ValueError(f"config.json contains invalid JSON: {exc}") from exc
    return data


class ResearchBot(commands.Bot):
    """
    The core bot class. Holds shared state (config, database) accessible to
    every cog via `self.bot.config` / `self.bot.db`.
    """

    def __init__(self, config: dict[str, Any]) -> None:
        intents = discord.Intents.default()
        intents.members = True
        intents.message_content = True
        intents.guilds = True

        super().__init__(
            command_prefix=commands.when_mentioned_or(config.get("prefix", "!")),
            intents=intents,
            help_command=None,
        )

        self.config: dict[str, Any] = config
        self.db: Database = Database()
        self.guild_id: Optional[int] = self._resolve_guild_id(config)

    @staticmethod
    def _resolve_guild_id(config: dict[str, Any]) -> Optional[int]:
        env_guild_id = os.getenv("GUILD_ID")
        if env_guild_id:
            try:
                return int(env_guild_id)
            except ValueError:
                logger.warning("GUILD_ID in .env is not a valid integer; falling back to config.json.")
        raw = config.get("guild_id")
        if isinstance(raw, int) and raw > 0:
            return raw
        return None

    async def setup_hook(self) -> None:
        """Called automatically by discord.py once, before the bot connects to the gateway."""
        await self.db.connect()
        logger.info("Database initialized.")

        for extension in COGS:
            try:
                await self.load_extension(extension)
                logger.info("Loaded extension: %s", extension)
            except Exception:
                logger.exception("Failed to load extension: %s", extension)

        await self._register_persistent_views()
        await self._sync_commands()

    async def _register_persistent_views(self) -> None:
        """Re-register persistent views (tickets, reaction roles) so buttons survive restarts."""
        from utils.views import TicketCloseView, TicketOpenView

        self.add_view(TicketOpenView())
        self.add_view(TicketCloseView())

        try:
            cursor = await self.db.connection.execute(
                "SELECT DISTINCT message_id FROM reaction_roles"
            )
            rows = await cursor.fetchall()
            from utils.views import ReactionRoleView

            for row in rows:
                message_id = row["message_id"]
                mappings = await self.db.get_reaction_roles_for_message(message_id)
                if not mappings:
                    continue
                role_buttons = [
                    (m["role_id"], m["label"], m["emoji"]) for m in mappings
                ]
                self.add_view(ReactionRoleView(role_buttons), message_id=message_id)
            if rows:
                logger.info("Re-registered %d persistent reaction role view(s).", len(rows))
        except Exception:
            logger.exception("Failed to re-register persistent reaction role views.")

        logger.info("Persistent views registered.")

    async def _sync_commands(self) -> None:
        """Sync application commands to a specific guild (fast) or globally (slow propagation)."""
        try:
            if self.guild_id:
                guild_obj = discord.Object(id=self.guild_id)
                self.tree.copy_global_to(guild=guild_obj)
                synced = await self.tree.sync(guild=guild_obj)
                logger.info(
                    "Synced %d application command(s) to guild %d.", len(synced), self.guild_id
                )
            else:
                synced = await self.tree.sync()
                logger.info(
                    "Synced %d application command(s) globally (no guild_id configured).",
                    len(synced),
                )
        except discord.HTTPException:
            logger.exception("Failed to sync application commands.")

    async def on_ready(self) -> None:
        assert self.user is not None
        logger.info("Logged in as %s (ID: %d)", self.user.name, self.user.id)
        logger.info("Connected to %d guild(s).", len(self.guilds))
        activity = discord.Activity(type=discord.ActivityType.watching, name="research operations")
        await self.change_presence(status=discord.Status.online, activity=activity)

    async def close(self) -> None:
        await self.db.close()
        await super().close()


def build_global_error_handler(bot: ResearchBot):
    """Build the global app_commands error handler closure bound to this bot instance."""

    async def on_app_command_error(
        interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        title = "Command Error"
        description = "An unexpected error occurred while running this command."

        if isinstance(error, InsufficientPermissions):
            title = "Missing Permissions"
            description = str(error)
        elif isinstance(error, app_commands.MissingPermissions):
            title = "Missing Permissions"
            missing = ", ".join(p.replace("_", " ").title() for p in error.missing_permissions)
            description = f"You need the following permission(s): **{missing}**"
        elif isinstance(error, app_commands.BotMissingPermissions):
            title = "I'm Missing Permissions"
            missing = ", ".join(p.replace("_", " ").title() for p in error.missing_permissions)
            description = f"I need the following permission(s) to do that: **{missing}**"
        elif isinstance(error, NotConfigured):
            title = "Not Configured"
            description = str(error)
        elif isinstance(error, TicketSystemError):
            title = "Ticket Error"
            description = str(error)
        elif isinstance(error, app_commands.CommandOnCooldown):
            title = "Slow Down"
            description = f"This command is on cooldown. Try again in {error.retry_after:.1f}s."
        elif isinstance(error, app_commands.CheckFailure):
            title = "Action Blocked"
            description = str(error) or "You do not meet the requirements to run this command."
        elif isinstance(error, app_commands.CommandInvokeError):
            original = error.original
            if isinstance(original, discord.Forbidden):
                title = "Permission Denied"
                description = (
                    "I don't have permission to perform that action. "
                    "Please check my role permissions and role hierarchy position."
                )
            elif isinstance(original, discord.NotFound):
                title = "Not Found"
                description = "The target of this command could not be found. It may have been deleted."
            elif isinstance(original, discord.HTTPException):
                title = "Discord API Error"
                description = f"Discord returned an error: {original.text}"
            else:
                logger.exception(
                    "Unhandled exception in command '%s'",
                    interaction.command.name if interaction.command else "unknown",
                    exc_info=original,
                )
        else:
            logger.exception(
                "Unhandled app command error in command '%s'",
                interaction.command.name if interaction.command else "unknown",
                exc_info=error,
            )

        embed = embeds.error(title, description)
        try:
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except discord.HTTPException:
            logger.exception("Failed to deliver error message to interaction.")

    return on_app_command_error


async def main() -> None:
    load_dotenv(BASE_DIR / ".env")
    token = os.getenv("DISCORD_TOKEN")

    if not token or token == "your_discord_bot_token_here":
        logger.critical(
            "DISCORD_TOKEN is not set. Copy .env.example to .env and add your bot token."
        )
        sys.exit(1)

    config = load_config()
    bot = ResearchBot(config)
    bot.tree.on_error = build_global_error_handler(bot)

    async with bot:
        await bot.start(token)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Shutdown requested via KeyboardInterrupt.")
