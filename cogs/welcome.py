"""
cogs/welcome.py

Welcome / goodbye system. Listens for member join and leave events, then
posts beautiful embeds to the configured welcome/goodbye channels, including
account creation date and live member count. Pings the new member directly
(outside the embed) so they receive a notification.
"""

from __future__ import annotations

import logging

import discord
from discord.ext import commands

from utils.embeds import embeds

logger = logging.getLogger("researchbot.welcome")


class Welcome(commands.Cog):
    """Handles member join/leave notifications."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    def _get_channel(self, guild: discord.Guild, key: str) -> discord.TextChannel | None:
        channel_id = self.bot.config.get("channels", {}).get(key)  # type: ignore[attr-defined]
        if not channel_id:
            return None
        channel = guild.get_channel(channel_id)
        return channel if isinstance(channel, discord.TextChannel) else None

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        guild = member.guild
        channel = self._get_channel(guild, "welcome_channel_id")
        if channel is None:
            return

        account_age_days = (discord.utils.utcnow() - member.created_at).days
        embed = embeds.base(
            title=f"👋 Welcome to {guild.name}!",
            description=(
                f"Hey {member.mention}, we're glad you're here!\n\n"
                f"You are member **#{guild.member_count}**."
            ),
            color=embeds.default_color,
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(
            name="Account Created",
            value=f"<t:{int(member.created_at.timestamp())}:F>\n({account_age_days} days ago)",
            inline=True,
        )
        embed.add_field(name="Member Count", value=f"{guild.member_count}", inline=True)
        embed.set_footer(text=f"User ID: {member.id}")

        try:
            await channel.send(content=member.mention, embed=embed)
        except discord.HTTPException:
            logger.exception("Failed to send welcome message for %s in guild %d.", member, guild.id)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        guild = member.guild
        channel = self._get_channel(guild, "goodbye_channel_id")
        if channel is None:
            return

        joined_text = "Unknown"
        if member.joined_at is not None:
            days_in_server = (discord.utils.utcnow() - member.joined_at).days
            joined_text = f"<t:{int(member.joined_at.timestamp())}:F> ({days_in_server} days)"

        embed = embeds.base(
            title=f"👋 {member.name} has left {guild.name}",
            description=f"We now have **{guild.member_count}** member(s).",
            color=discord.Color.dark_grey(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="Joined Server", value=joined_text, inline=True)
        embed.add_field(name="Member Count", value=f"{guild.member_count}", inline=True)
        embed.set_footer(text=f"User ID: {member.id}")

        try:
            await channel.send(embed=embed)
        except discord.HTTPException:
            logger.exception("Failed to send goodbye message for %s in guild %d.", member, guild.id)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Welcome(bot))
