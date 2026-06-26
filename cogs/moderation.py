"""
cogs/moderation.py

Moderation commands: ban, unban, kick, timeout, untimeout, warn, warnings,
removewarn, clear, lock, unlock, slowmode, nickname.

All warnings are persisted permanently in SQLite via the shared `Database`
instance attached to the bot.
"""

from __future__ import annotations

import logging
import re
from datetime import timedelta
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from utils.checks import bot_has_permissions, require_permissions
from utils.embeds import embeds

logger = logging.getLogger("researchbot.moderation")

DURATION_PATTERN = re.compile(r"(\d+)([smhd])")
DURATION_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}
MAX_TIMEOUT_SECONDS = 28 * 86400  # Discord's hard limit is 28 days.


def parse_duration(raw: str) -> Optional[int]:
    """
    Parse a duration string like "10m", "2h", "1d", or "30s" into seconds.
    Returns None if the string cannot be parsed.
    """
    raw = raw.strip().lower()
    match = DURATION_PATTERN.fullmatch(raw)
    if not match:
        return None
    amount, unit = match.groups()
    return int(amount) * DURATION_UNITS[unit]


class Moderation(commands.Cog):
    """All moderation-related slash commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def _log_action(
        self,
        guild: discord.Guild,
        title: str,
        description: str,
        color: discord.Color = embeds.default_color,
    ) -> None:
        """Send a moderation action embed to the configured logs channel, if set."""
        channel_id = self.bot.config.get("channels", {}).get("logs_channel_id")  # type: ignore[attr-defined]
        if not channel_id:
            return
        channel = guild.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel):
            return
        embed = embeds.base(title=title, description=description, color=color)
        try:
            await channel.send(embed=embed)
        except discord.HTTPException:
            logger.exception("Failed to send moderation log to logs channel.")

    # ------------------------------------------------------------------ #
    # /ban
    # ------------------------------------------------------------------ #

    @app_commands.command(name="ban", description="Ban a member from the server.")
    @app_commands.describe(member="The member to ban", reason="Reason for the ban")
    @app_commands.guild_only()
    @require_permissions(ban_members=True)
    @bot_has_permissions(ban_members=True)
    async def ban(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: str = "No reason provided",
    ) -> None:
        assert interaction.guild is not None
        if member.id == interaction.user.id:
            await interaction.response.send_message(
                embed=embeds.error("Invalid Target", "You cannot ban yourself."), ephemeral=True
            )
            return
        bot_member = interaction.guild.me
        if bot_member is not None and member.top_role >= bot_member.top_role:
            await interaction.response.send_message(
                embed=embeds.error(
                    "Role Hierarchy",
                    "I cannot ban this member because their role is equal to or higher than mine.",
                ),
                ephemeral=True,
            )
            return

        try:
            await member.send(
                embed=embeds.error(
                    f"You were banned from {interaction.guild.name}", f"**Reason:** {reason}"
                )
            )
        except discord.HTTPException:
            pass  # The member may have DMs disabled; this is non-fatal.

        await interaction.guild.ban(member, reason=f"{interaction.user}: {reason}")
        embed = embeds.success(
            "Member Banned", f"**{member}** has been banned.\n**Reason:** {reason}"
        )
        await interaction.response.send_message(embed=embed)
        await self._log_action(
            interaction.guild,
            "🔨 Member Banned",
            f"**User:** {member} ({member.id})\n**Moderator:** {interaction.user}\n**Reason:** {reason}",
        )

    # ------------------------------------------------------------------ #
    # /unban
    # ------------------------------------------------------------------ #

    @app_commands.command(name="unban", description="Unban a user by their user ID.")
    @app_commands.describe(user_id="The Discord user ID to unban", reason="Reason for the unban")
    @app_commands.guild_only()
    @require_permissions(ban_members=True)
    @bot_has_permissions(ban_members=True)
    async def unban(
        self, interaction: discord.Interaction, user_id: str, reason: str = "No reason provided"
    ) -> None:
        assert interaction.guild is not None
        try:
            user_id_int = int(user_id)
        except ValueError:
            await interaction.response.send_message(
                embed=embeds.error("Invalid User ID", "Please provide a valid numeric user ID."),
                ephemeral=True,
            )
            return

        try:
            ban_entry = await interaction.guild.fetch_ban(discord.Object(id=user_id_int))
        except discord.NotFound:
            await interaction.response.send_message(
                embed=embeds.error("Not Banned", "That user is not currently banned."),
                ephemeral=True,
            )
            return

        await interaction.guild.unban(ban_entry.user, reason=f"{interaction.user}: {reason}")
        embed = embeds.success(
            "Member Unbanned", f"**{ban_entry.user}** has been unbanned.\n**Reason:** {reason}"
        )
        await interaction.response.send_message(embed=embed)
        await self._log_action(
            interaction.guild,
            "✅ Member Unbanned",
            f"**User:** {ban_entry.user} ({user_id_int})\n**Moderator:** {interaction.user}\n**Reason:** {reason}",
        )

    # ------------------------------------------------------------------ #
    # /kick
    # ------------------------------------------------------------------ #

    @app_commands.command(name="kick", description="Kick a member from the server.")
    @app_commands.describe(member="The member to kick", reason="Reason for the kick")
    @app_commands.guild_only()
    @require_permissions(kick_members=True)
    @bot_has_permissions(kick_members=True)
    async def kick(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: str = "No reason provided",
    ) -> None:
        assert interaction.guild is not None
        if member.id == interaction.user.id:
            await interaction.response.send_message(
                embed=embeds.error("Invalid Target", "You cannot kick yourself."), ephemeral=True
            )
            return
        bot_member = interaction.guild.me
        if bot_member is not None and member.top_role >= bot_member.top_role:
            await interaction.response.send_message(
                embed=embeds.error(
                    "Role Hierarchy",
                    "I cannot kick this member because their role is equal to or higher than mine.",
                ),
                ephemeral=True,
            )
            return

        try:
            await member.send(
                embed=embeds.error(
                    f"You were kicked from {interaction.guild.name}", f"**Reason:** {reason}"
                )
            )
        except discord.HTTPException:
            pass

        await interaction.guild.kick(member, reason=f"{interaction.user}: {reason}")
        embed = embeds.success(
            "Member Kicked", f"**{member}** has been kicked.\n**Reason:** {reason}"
        )
        await interaction.response.send_message(embed=embed)
        await self._log_action(
            interaction.guild,
            "👢 Member Kicked",
            f"**User:** {member} ({member.id})\n**Moderator:** {interaction.user}\n**Reason:** {reason}",
        )

    # ------------------------------------------------------------------ #
    # /timeout & /untimeout
    # ------------------------------------------------------------------ #

    @app_commands.command(name="timeout", description="Temporarily time out a member.")
    @app_commands.describe(
        member="The member to time out",
        duration="Duration, e.g. 10m, 2h, 1d (max 28d)",
        reason="Reason for the timeout",
    )
    @app_commands.guild_only()
    @require_permissions(moderate_members=True)
    @bot_has_permissions(moderate_members=True)
    async def timeout(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        duration: str,
        reason: str = "No reason provided",
    ) -> None:
        assert interaction.guild is not None
        seconds = parse_duration(duration)
        if seconds is None or seconds <= 0:
            await interaction.response.send_message(
                embed=embeds.error(
                    "Invalid Duration",
                    "Use a format like `10m`, `2h`, or `1d` (seconds, minutes, hours, days).",
                ),
                ephemeral=True,
            )
            return
        if seconds > MAX_TIMEOUT_SECONDS:
            await interaction.response.send_message(
                embed=embeds.error("Duration Too Long", "Timeouts cannot exceed 28 days."),
                ephemeral=True,
            )
            return
        bot_member = interaction.guild.me
        if bot_member is not None and member.top_role >= bot_member.top_role:
            await interaction.response.send_message(
                embed=embeds.error(
                    "Role Hierarchy",
                    "I cannot time out this member because their role is equal to or higher than mine.",
                ),
                ephemeral=True,
            )
            return

        await member.timeout(timedelta(seconds=seconds), reason=f"{interaction.user}: {reason}")
        embed = embeds.success(
            "Member Timed Out",
            f"**{member}** has been timed out for **{duration}**.\n**Reason:** {reason}",
        )
        await interaction.response.send_message(embed=embed)
        await self._log_action(
            interaction.guild,
            "⏱️ Member Timed Out",
            f"**User:** {member} ({member.id})\n**Moderator:** {interaction.user}\n"
            f"**Duration:** {duration}\n**Reason:** {reason}",
        )

    @app_commands.command(name="untimeout", description="Remove an active timeout from a member.")
    @app_commands.describe(member="The member to remove the timeout from", reason="Reason")
    @app_commands.guild_only()
    @require_permissions(moderate_members=True)
    @bot_has_permissions(moderate_members=True)
    async def untimeout(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: str = "No reason provided",
    ) -> None:
        if member.timed_out_until is None:
            await interaction.response.send_message(
                embed=embeds.error("Not Timed Out", "That member does not currently have an active timeout."),
                ephemeral=True,
            )
            return

        assert interaction.guild is not None
        await member.timeout(None, reason=f"{interaction.user}: {reason}")
        embed = embeds.success("Timeout Removed", f"**{member}**'s timeout has been removed.")
        await interaction.response.send_message(embed=embed)
        await self._log_action(
            interaction.guild,
            "✅ Timeout Removed",
            f"**User:** {member} ({member.id})\n**Moderator:** {interaction.user}\n**Reason:** {reason}",
        )

    # ------------------------------------------------------------------ #
    # /warn, /warnings, /removewarn, /clear (warnings)
    # ------------------------------------------------------------------ #

    @app_commands.command(name="warn", description="Issue a warning to a member.")
    @app_commands.describe(member="The member to warn", reason="Reason for the warning")
    @app_commands.guild_only()
    @require_permissions(moderate_members=True)
    async def warn(
        self, interaction: discord.Interaction, member: discord.Member, reason: str
    ) -> None:
        assert interaction.guild is not None
        warning = await self.bot.db.add_warning(  # type: ignore[attr-defined]
            interaction.guild.id, member.id, interaction.user.id, reason
        )
        total = await self.bot.db.count_warnings(interaction.guild.id, member.id)  # type: ignore[attr-defined]

        try:
            await member.send(
                embed=embeds.warning(
                    f"You were warned in {interaction.guild.name}",
                    f"**Reason:** {reason}\n**Total warnings:** {total}",
                )
            )
        except discord.HTTPException:
            pass

        embed = embeds.success(
            "Warning Issued",
            f"**{member}** has been warned.\n**Reason:** {reason}\n**Warning ID:** #{warning.id}\n**Total warnings:** {total}",
        )
        await interaction.response.send_message(embed=embed)
        await self._log_action(
            interaction.guild,
            "⚠️ Member Warned",
            f"**User:** {member} ({member.id})\n**Moderator:** {interaction.user}\n"
            f"**Reason:** {reason}\n**Warning ID:** #{warning.id}\n**Total warnings:** {total}",
        )

        max_warnings = self.bot.config.get("moderation", {}).get("max_warnings_before_action", 0)  # type: ignore[attr-defined]
        if max_warnings and total >= max_warnings:
            await interaction.followup.send(
                embed=embeds.warning(
                    "Warning Threshold Reached",
                    f"**{member}** has reached **{total}** warnings, "
                    f"which meets or exceeds the configured threshold of **{max_warnings}**. "
                    "Consider taking further action.",
                )
            )

    @app_commands.command(name="warnings", description="View all warnings for a member.")
    @app_commands.describe(member="The member whose warnings you want to view")
    @app_commands.guild_only()
    @require_permissions(moderate_members=True)
    async def warnings_cmd(self, interaction: discord.Interaction, member: discord.Member) -> None:
        assert interaction.guild is not None
        warning_list = await self.bot.db.get_warnings(interaction.guild.id, member.id)  # type: ignore[attr-defined]

        if not warning_list:
            await interaction.response.send_message(
                embed=embeds.info("No Warnings", f"**{member}** has no warnings on record."),
                ephemeral=True,
            )
            return

        embed = embeds.base(
            title=f"Warnings for {member}",
            description=f"Total warnings: **{len(warning_list)}**",
        )
        for warn_entry in warning_list[:25]:
            moderator = interaction.guild.get_member(warn_entry.moderator_id)
            moderator_text = str(moderator) if moderator else f"ID: {warn_entry.moderator_id}"
            embed.add_field(
                name=f"Warning #{warn_entry.id} • {warn_entry.created_at_dt.strftime('%Y-%m-%d %H:%M UTC')}",
                value=f"**Reason:** {warn_entry.reason}\n**Moderator:** {moderator_text}",
                inline=False,
            )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="removewarn", description="Remove a specific warning by its ID.")
    @app_commands.describe(warning_id="The numeric ID of the warning to remove")
    @app_commands.guild_only()
    @require_permissions(moderate_members=True)
    async def removewarn(self, interaction: discord.Interaction, warning_id: int) -> None:
        assert interaction.guild is not None
        removed = await self.bot.db.remove_warning(interaction.guild.id, warning_id)  # type: ignore[attr-defined]
        if removed:
            embed = embeds.success("Warning Removed", f"Warning **#{warning_id}** has been deleted.")
        else:
            embed = embeds.error(
                "Warning Not Found", f"No warning with ID **#{warning_id}** exists in this server."
            )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="clear", description="Clear messages or all warnings for a member.")
    @app_commands.describe(
        target="What to clear: 'messages' or 'warnings'",
        amount="Number of messages to delete (only used for 'messages')",
        member="The member whose warnings to clear (only used for 'warnings')",
    )
    @app_commands.choices(
        target=[
            app_commands.Choice(name="messages", value="messages"),
            app_commands.Choice(name="warnings", value="warnings"),
        ]
    )
    @app_commands.guild_only()
    async def clear(
        self,
        interaction: discord.Interaction,
        target: app_commands.Choice[str],
        amount: app_commands.Range[int, 1, 100] = 10,
        member: Optional[discord.Member] = None,
    ) -> None:
        assert interaction.guild is not None and isinstance(interaction.user, discord.Member)

        if target.value == "messages":
            if not interaction.user.guild_permissions.manage_messages:
                await interaction.response.send_message(
                    embed=embeds.error("Missing Permissions", "You need **Manage Messages** to clear messages."),
                    ephemeral=True,
                )
                return
            if not isinstance(interaction.channel, discord.TextChannel):
                await interaction.response.send_message(
                    embed=embeds.error("Invalid Channel", "Messages can only be cleared in text channels."),
                    ephemeral=True,
                )
                return
            await interaction.response.defer(ephemeral=True)
            deleted = await interaction.channel.purge(limit=amount)
            await interaction.followup.send(
                embed=embeds.success("Messages Cleared", f"Deleted **{len(deleted)}** message(s)."),
                ephemeral=True,
            )
        else:
            if not interaction.user.guild_permissions.moderate_members:
                await interaction.response.send_message(
                    embed=embeds.error("Missing Permissions", "You need **Moderate Members** to clear warnings."),
                    ephemeral=True,
                )
                return
            if member is None:
                await interaction.response.send_message(
                    embed=embeds.error("Missing Argument", "You must specify a member to clear warnings for."),
                    ephemeral=True,
                )
                return
            count = await self.bot.db.clear_warnings(interaction.guild.id, member.id)  # type: ignore[attr-defined]
            await interaction.response.send_message(
                embed=embeds.success(
                    "Warnings Cleared", f"Removed **{count}** warning(s) from **{member}**."
                )
            )

    # ------------------------------------------------------------------ #
    # /lock, /unlock, /slowmode
    # ------------------------------------------------------------------ #

    @app_commands.command(name="lock", description="Lock the current channel, preventing @everyone from sending messages.")
    @app_commands.describe(reason="Reason for locking the channel")
    @app_commands.guild_only()
    @require_permissions(manage_channels=True)
    @bot_has_permissions(manage_channels=True)
    async def lock(self, interaction: discord.Interaction, reason: str = "No reason provided") -> None:
        assert interaction.guild is not None
        channel = interaction.channel
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message(
                embed=embeds.error("Invalid Channel", "This command can only be used in a text channel."),
                ephemeral=True,
            )
            return
        overwrite = channel.overwrites_for(interaction.guild.default_role)
        overwrite.send_messages = False
        await channel.set_permissions(
            interaction.guild.default_role, overwrite=overwrite, reason=reason
        )
        embed = embeds.success("Channel Locked", f"🔒 This channel has been locked.\n**Reason:** {reason}")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="unlock", description="Unlock the current channel, allowing @everyone to send messages again.")
    @app_commands.describe(reason="Reason for unlocking the channel")
    @app_commands.guild_only()
    @require_permissions(manage_channels=True)
    @bot_has_permissions(manage_channels=True)
    async def unlock(self, interaction: discord.Interaction, reason: str = "No reason provided") -> None:
        assert interaction.guild is not None
        channel = interaction.channel
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message(
                embed=embeds.error("Invalid Channel", "This command can only be used in a text channel."),
                ephemeral=True,
            )
            return
        overwrite = channel.overwrites_for(interaction.guild.default_role)
        overwrite.send_messages = None
        await channel.set_permissions(
            interaction.guild.default_role, overwrite=overwrite, reason=reason
        )
        embed = embeds.success("Channel Unlocked", f"🔓 This channel has been unlocked.\n**Reason:** {reason}")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="slowmode", description="Set the slowmode delay for the current channel.")
    @app_commands.describe(seconds="Slowmode delay in seconds (0 to disable, max 21600)")
    @app_commands.guild_only()
    @require_permissions(manage_channels=True)
    @bot_has_permissions(manage_channels=True)
    async def slowmode(
        self, interaction: discord.Interaction, seconds: app_commands.Range[int, 0, 21600]
    ) -> None:
        channel = interaction.channel
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message(
                embed=embeds.error("Invalid Channel", "This command can only be used in a text channel."),
                ephemeral=True,
            )
            return
        await channel.edit(slowmode_delay=seconds)
        if seconds == 0:
            description = "Slowmode has been disabled for this channel."
        else:
            description = f"Slowmode set to **{seconds} second(s)** for this channel."
        await interaction.response.send_message(embed=embeds.success("Slowmode Updated", description))

    # ------------------------------------------------------------------ #
    # /nickname
    # ------------------------------------------------------------------ #

    @app_commands.command(name="nickname", description="Change a member's nickname.")
    @app_commands.describe(member="The member to rename", nickname="New nickname (leave blank to reset)")
    @app_commands.guild_only()
    @require_permissions(manage_nicknames=True)
    @bot_has_permissions(manage_nicknames=True)
    async def nickname(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        nickname: Optional[str] = None,
    ) -> None:
        old_nick = member.display_name
        await member.edit(nick=nickname, reason=f"Changed by {interaction.user}")
        new_nick = nickname or member.name
        embed = embeds.success(
            "Nickname Updated", f"**{old_nick}**'s nickname has been changed to **{new_nick}**."
        )
        await interaction.response.send_message(embed=embed)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Moderation(bot))
