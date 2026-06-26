"""
cogs/autoroles.py

Automatically assigns a configured role to every new member when they join,
provided the feature is enabled in config.json. Also exposes a slash
command group so administrators can inspect or toggle the behavior at
runtime without editing the config file and restarting the bot.
"""

from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

from utils.checks import require_permissions
from utils.embeds import embeds

logger = logging.getLogger("researchbot.autoroles")


class AutoRoles(commands.Cog):
    """Handles automatic role assignment for new members."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        # Runtime override layered on top of config.json, reset on restart.
        self._runtime_enabled: bool | None = None

    def _autorole_config(self) -> dict:
        return self.bot.config.get("autorole", {})  # type: ignore[attr-defined]

    def is_enabled(self) -> bool:
        if self._runtime_enabled is not None:
            return self._runtime_enabled
        return bool(self._autorole_config().get("enabled", False))

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if member.bot:
            return
        if not self.is_enabled():
            return

        role_id = self._autorole_config().get("role_id")
        if not role_id:
            return

        role = member.guild.get_role(role_id)
        if role is None:
            logger.warning(
                "Configured autorole ID %s does not exist in guild %d.", role_id, member.guild.id
            )
            return

        try:
            await member.add_roles(role, reason="Automatic role on join")
        except discord.Forbidden:
            logger.warning(
                "Missing permissions to assign autorole in guild %d. Check role hierarchy.",
                member.guild.id,
            )
        except discord.HTTPException:
            logger.exception("Failed to assign autorole to %s in guild %d.", member, member.guild.id)

    autorole_group = app_commands.Group(
        name="autorole", description="Manage the automatic role assignment feature."
    )

    @autorole_group.command(name="status", description="Check whether autorole is currently enabled.")
    @app_commands.guild_only()
    async def status(self, interaction: discord.Interaction) -> None:
        role_id = self._autorole_config().get("role_id")
        role = interaction.guild.get_role(role_id) if interaction.guild and role_id else None  # type: ignore[union-attr]
        embed = embeds.info(
            "Autorole Status",
            f"**Enabled:** {self.is_enabled()}\n"
            f"**Configured Role:** {role.mention if role else 'Not configured / role not found'}",
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @autorole_group.command(name="toggle", description="Enable or disable autorole for this session.")
    @app_commands.describe(enabled="Whether autorole should be enabled")
    @app_commands.guild_only()
    @require_permissions(manage_roles=True)
    async def toggle(self, interaction: discord.Interaction, enabled: bool) -> None:
        self._runtime_enabled = enabled
        state = "enabled" if enabled else "disabled"
        await interaction.response.send_message(
            embed=embeds.success("Autorole Updated", f"Autorole has been **{state}** for this session.")
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AutoRoles(bot))
