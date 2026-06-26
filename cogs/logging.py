"""
cogs/logging.py

Server event logging cog. Listens for message deletions/edits and role
updates and posts formatted embeds to the configured logs channel. Joins,
leaves, bans, kicks, timeouts, and warnings are logged directly from the
cogs that perform those actions (welcome.py and moderation.py) since they
already have full context there; this cog focuses on passive Discord
gateway events that no other cog observes: message edits/deletes and role
changes.
"""

from __future__ import annotations

import logging

import discord
from discord.ext import commands

from utils.embeds import embeds

logger = logging.getLogger("researchbot.logging")

MAX_CONTENT_LENGTH = 1000


class Logging(commands.Cog):
    """Passive server-event logging: deleted/edited messages and role changes."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    def _log_channel(self, guild: discord.Guild) -> discord.TextChannel | None:
        config = self.bot.config.get("channels", {})  # type: ignore[attr-defined]
        channel_id = config.get("logs_channel_id")
        if not channel_id:
            return None
        channel = guild.get_channel(channel_id)
        return channel if isinstance(channel, discord.TextChannel) else None

    def _logging_enabled(self, key: str) -> bool:
        return bool(self.bot.config.get("logging", {}).get(key, True))  # type: ignore[attr-defined]

    @staticmethod
    def _truncate(text: str | None) -> str:
        if not text:
            return "*No content (likely an embed, attachment, or system message)*"
        if len(text) > MAX_CONTENT_LENGTH:
            return text[:MAX_CONTENT_LENGTH] + "… *(truncated)*"
        return text

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message) -> None:
        if message.guild is None or message.author.bot:
            return
        if not self._logging_enabled("log_deleted_messages"):
            return
        channel = self._log_channel(message.guild)
        if channel is None or channel.id == message.channel.id:
            return

        embed = embeds.base(title="🗑️ Message Deleted", color=discord.Color.red())
        embed.add_field(name="Author", value=f"{message.author} ({message.author.id})", inline=False)
        embed.add_field(name="Channel", value=message.channel.mention, inline=False)
        embed.add_field(name="Content", value=self._truncate(message.content), inline=False)
        if message.attachments:
            attachment_names = ", ".join(a.filename for a in message.attachments)
            embed.add_field(name="Attachments", value=attachment_names, inline=False)

        try:
            await channel.send(embed=embed)
        except discord.HTTPException:
            logger.exception("Failed to log deleted message in guild %d.", message.guild.id)

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message) -> None:
        if before.guild is None or before.author.bot:
            return
        if before.content == after.content:
            return  # Edits to embeds/pins fire this event too; ignore no-content-change edits.
        if not self._logging_enabled("log_edited_messages"):
            return
        channel = self._log_channel(before.guild)
        if channel is None or channel.id == before.channel.id:
            return

        embed = embeds.base(title="✏️ Message Edited", color=discord.Color.orange())
        embed.add_field(name="Author", value=f"{before.author} ({before.author.id})", inline=False)
        embed.add_field(name="Channel", value=before.channel.mention, inline=False)
        embed.add_field(name="Before", value=self._truncate(before.content), inline=False)
        embed.add_field(name="After", value=self._truncate(after.content), inline=False)
        if before.jump_url:
            embed.add_field(name="Jump To Message", value=f"[Click here]({after.jump_url})", inline=False)

        try:
            await channel.send(embed=embed)
        except discord.HTTPException:
            logger.exception("Failed to log edited message in guild %d.", before.guild.id)

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        if not self._logging_enabled("log_role_updates"):
            return
        if before.roles == after.roles:
            return
        channel = self._log_channel(after.guild)
        if channel is None:
            return

        added = [role for role in after.roles if role not in before.roles]
        removed = [role for role in before.roles if role not in after.roles]
        if not added and not removed:
            return

        embed = embeds.base(title="🎭 Member Roles Updated", color=discord.Color.blurple())
        embed.add_field(name="Member", value=f"{after} ({after.id})", inline=False)
        if added:
            embed.add_field(name="Roles Added", value=", ".join(r.mention for r in added), inline=False)
        if removed:
            embed.add_field(name="Roles Removed", value=", ".join(r.mention for r in removed), inline=False)

        try:
            await channel.send(embed=embed)
        except discord.HTTPException:
            logger.exception("Failed to log role update in guild %d.", after.guild.id)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Logging(bot))
