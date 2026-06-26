"""
cogs/utility.py

General-purpose utility commands: /ping, /help, /avatar, /userinfo,
/serverinfo, /membercount, /roleinfo, /channelinfo.
"""

from __future__ import annotations

from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from utils.embeds import embeds

CHANNEL_TYPE_LABELS = {
    discord.ChannelType.text: "Text Channel",
    discord.ChannelType.voice: "Voice Channel",
    discord.ChannelType.category: "Category",
    discord.ChannelType.news: "Announcement Channel",
    discord.ChannelType.stage_voice: "Stage Channel",
    discord.ChannelType.forum: "Forum Channel",
    discord.ChannelType.private_thread: "Private Thread",
    discord.ChannelType.public_thread: "Public Thread",
}


class Utility(commands.Cog):
    """General-purpose informational and diagnostic slash commands."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="ping", description="Check the bot's latency.")
    async def ping(self, interaction: discord.Interaction) -> None:
        latency_ms = round(self.bot.latency * 1000)
        embed = embeds.base(title="🏓 Pong!", description=f"Latency: **{latency_ms}ms**")
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="help", description="List all available commands.")
    async def help_cmd(self, interaction: discord.Interaction) -> None:
        embed = embeds.base(
            title="📖 ResearchBot Help",
            description="Below is a full list of available slash commands, grouped by category.",
        )

        categories: dict[str, list[str]] = {}
        for command in self.bot.tree.walk_commands():
            if isinstance(command, app_commands.Group):
                continue
            cog_name = command.binding.qualified_name if command.binding else "Misc"
            categories.setdefault(cog_name, []).append(f"`/{command.qualified_name}` — {command.description}")

        for category, command_lines in sorted(categories.items()):
            embed.add_field(
                name=category,
                value="\n".join(sorted(command_lines))[:1024],
                inline=False,
            )

        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="avatar", description="Display a user's avatar.")
    @app_commands.describe(user="The user whose avatar to display (defaults to you)")
    async def avatar(
        self, interaction: discord.Interaction, user: Optional[discord.User] = None
    ) -> None:
        target = user or interaction.user
        embed = embeds.base(title=f"{target.display_name}'s Avatar")
        embed.set_image(url=target.display_avatar.with_size(1024).url)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="userinfo", description="Display detailed information about a member.")
    @app_commands.describe(member="The member to look up (defaults to you)")
    @app_commands.guild_only()
    async def userinfo(
        self, interaction: discord.Interaction, member: Optional[discord.Member] = None
    ) -> None:
        assert interaction.guild is not None
        target = member or interaction.user
        if not isinstance(target, discord.Member):
            target = interaction.guild.get_member(target.id) or target  # type: ignore[assignment]

        embed = embeds.base(title=f"User Info — {target}")
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.add_field(name="Username", value=str(target), inline=True)
        embed.add_field(name="User ID", value=str(target.id), inline=True)
        embed.add_field(name="Bot Account", value="Yes" if target.bot else "No", inline=True)
        embed.add_field(
            name="Account Created", value=f"<t:{int(target.created_at.timestamp())}:F>", inline=False
        )

        if isinstance(target, discord.Member):
            if target.joined_at is not None:
                embed.add_field(
                    name="Joined Server",
                    value=f"<t:{int(target.joined_at.timestamp())}:F>",
                    inline=False,
                )
            roles = [role.mention for role in reversed(target.roles) if role.name != "@everyone"]
            embed.add_field(
                name=f"Roles ({len(roles)})",
                value=" ".join(roles[:20]) if roles else "No roles",
                inline=False,
            )
            embed.add_field(
                name="Top Role",
                value=target.top_role.mention if target.top_role.name != "@everyone" else "None",
                inline=True,
            )
            if target.premium_since:
                embed.add_field(
                    name="Boosting Since",
                    value=f"<t:{int(target.premium_since.timestamp())}:F>",
                    inline=True,
                )

        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="serverinfo", description="Display detailed information about this server.")
    @app_commands.guild_only()
    async def serverinfo(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        assert guild is not None

        text_channels = len(guild.text_channels)
        voice_channels = len(guild.voice_channels)
        categories = len(guild.categories)

        embed = embeds.base(title=f"Server Info — {guild.name}")
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)

        embed.add_field(name="Owner", value=f"<@{guild.owner_id}>", inline=True)
        embed.add_field(name="Server ID", value=str(guild.id), inline=True)
        embed.add_field(name="Created", value=f"<t:{int(guild.created_at.timestamp())}:F>", inline=False)
        embed.add_field(name="Members", value=str(guild.member_count), inline=True)
        embed.add_field(name="Roles", value=str(len(guild.roles)), inline=True)
        embed.add_field(name="Boost Level", value=str(guild.premium_tier), inline=True)
        embed.add_field(
            name="Channels",
            value=f"Text: {text_channels} | Voice: {voice_channels} | Categories: {categories}",
            inline=False,
        )
        embed.add_field(name="Verification Level", value=str(guild.verification_level).title(), inline=True)

        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="membercount", description="Show the current member count for this server.")
    @app_commands.guild_only()
    async def membercount(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        assert guild is not None
        humans = sum(1 for member in guild.members if not member.bot)
        bots = sum(1 for member in guild.members if member.bot)

        embed = embeds.base(title=f"📊 Member Count — {guild.name}")
        embed.add_field(name="Total", value=str(guild.member_count), inline=True)
        embed.add_field(name="Humans", value=str(humans), inline=True)
        embed.add_field(name="Bots", value=str(bots), inline=True)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="roleinfo", description="Display detailed information about a role.")
    @app_commands.describe(role="The role to look up")
    @app_commands.guild_only()
    async def roleinfo(self, interaction: discord.Interaction, role: discord.Role) -> None:
        embed = embeds.base(title=f"Role Info — {role.name}", color=role.color if role.color.value else embeds.default_color)
        embed.add_field(name="Role ID", value=str(role.id), inline=True)
        embed.add_field(name="Color", value=str(role.color), inline=True)
        embed.add_field(name="Position", value=str(role.position), inline=True)
        embed.add_field(name="Mentionable", value="Yes" if role.mentionable else "No", inline=True)
        embed.add_field(name="Hoisted", value="Yes" if role.hoist else "No", inline=True)
        embed.add_field(name="Managed", value="Yes" if role.managed else "No", inline=True)
        embed.add_field(name="Members", value=str(len(role.members)), inline=True)
        embed.add_field(name="Created", value=f"<t:{int(role.created_at.timestamp())}:F>", inline=False)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="channelinfo", description="Display detailed information about a channel.")
    @app_commands.describe(channel="The channel to look up (defaults to the current channel)")
    @app_commands.guild_only()
    async def channelinfo(
        self,
        interaction: discord.Interaction,
        channel: Optional[discord.abc.GuildChannel] = None,
    ) -> None:
        target = channel or interaction.channel
        if not isinstance(target, discord.abc.GuildChannel):
            await interaction.response.send_message(
                embed=embeds.error("Invalid Channel", "Could not resolve a valid guild channel."),
                ephemeral=True,
            )
            return

        type_label = CHANNEL_TYPE_LABELS.get(target.type, str(target.type).title())
        embed = embeds.base(title=f"Channel Info — #{target.name}")
        embed.add_field(name="Channel ID", value=str(target.id), inline=True)
        embed.add_field(name="Type", value=type_label, inline=True)
        embed.add_field(name="Category", value=target.category.name if target.category else "None", inline=True)
        embed.add_field(name="Position", value=str(target.position), inline=True)
        embed.add_field(name="Created", value=f"<t:{int(target.created_at.timestamp())}:F>", inline=False)

        if isinstance(target, discord.TextChannel):
            embed.add_field(name="Topic", value=target.topic or "No topic set", inline=False)
            embed.add_field(name="NSFW", value="Yes" if target.is_nsfw() else "No", inline=True)
            embed.add_field(name="Slowmode", value=f"{target.slowmode_delay}s", inline=True)

        await interaction.response.send_message(embed=embed)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Utility(bot))
