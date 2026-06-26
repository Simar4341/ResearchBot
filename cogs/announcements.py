"""
cogs/announcements.py

Announcement-related commands: /announce, /say, /embed, /poll.
"""

from __future__ import annotations

import logging
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from utils.checks import require_permissions
from utils.embeds import embeds
from utils.views import PollView

logger = logging.getLogger("researchbot.announcements")


class Announcements(commands.Cog):
    """Slash commands for posting announcements, raw messages, custom embeds, and polls."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="announce", description="Post an announcement to the configured announcements channel.")
    @app_commands.describe(
        title="The announcement title",
        message="The announcement body text",
        ping_everyone="Whether to ping @everyone with the announcement",
    )
    @app_commands.guild_only()
    @require_permissions(manage_guild=True)
    async def announce(
        self,
        interaction: discord.Interaction,
        title: str,
        message: str,
        ping_everyone: bool = False,
    ) -> None:
        assert interaction.guild is not None
        channel_id = self.bot.config.get("channels", {}).get("announcements_channel_id")  # type: ignore[attr-defined]
        channel = interaction.guild.get_channel(channel_id) if channel_id else None
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message(
                embed=embeds.error(
                    "Not Configured",
                    "The announcements channel has not been configured correctly in config.json.",
                ),
                ephemeral=True,
            )
            return

        embed = embeds.base(title=f"📢 {title}", description=message)
        embed.set_footer(text=f"Announced by {interaction.user.display_name}")

        content = "@everyone" if ping_everyone else None
        allowed_mentions = discord.AllowedMentions(everyone=ping_everyone)

        try:
            await channel.send(content=content, embed=embed, allowed_mentions=allowed_mentions)
        except discord.HTTPException:
            await interaction.response.send_message(
                embed=embeds.error("Failed to Send", "I could not send the announcement. Check my permissions."),
                ephemeral=True,
            )
            return

        await interaction.response.send_message(
            embed=embeds.success("Announcement Sent", f"Your announcement was posted in {channel.mention}."),
            ephemeral=True,
        )

    @app_commands.command(name="say", description="Make the bot say something in the current channel.")
    @app_commands.describe(message="The message for the bot to send")
    @app_commands.guild_only()
    @require_permissions(manage_messages=True)
    async def say(self, interaction: discord.Interaction, message: str) -> None:
        if not isinstance(interaction.channel, (discord.TextChannel, discord.Thread)):
            await interaction.response.send_message(
                embed=embeds.error("Invalid Channel", "This command can't be used here."), ephemeral=True
            )
            return
        try:
            await interaction.channel.send(message, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException:
            await interaction.response.send_message(
                embed=embeds.error("Failed to Send", "I could not send that message."), ephemeral=True
            )
            return
        await interaction.response.send_message(
            embed=embeds.success("Message Sent", "Your message has been posted."), ephemeral=True
        )

    @app_commands.command(name="embed", description="Post a fully custom embed message.")
    @app_commands.describe(
        title="Embed title",
        description="Embed body text",
        color="Hex color code, e.g. #5865F2 (optional)",
        image_url="URL of an image to display (optional)",
        thumbnail_url="URL of a thumbnail image (optional)",
    )
    @app_commands.guild_only()
    @require_permissions(manage_messages=True)
    async def embed_cmd(
        self,
        interaction: discord.Interaction,
        title: str,
        description: str,
        color: Optional[str] = None,
        image_url: Optional[str] = None,
        thumbnail_url: Optional[str] = None,
    ) -> None:
        embed_color = embeds.default_color
        if color:
            try:
                embed_color = discord.Color.from_str(color if color.startswith("#") else f"#{color}")
            except ValueError:
                await interaction.response.send_message(
                    embed=embeds.error("Invalid Color", "Please provide a valid hex color, e.g. `#5865F2`."),
                    ephemeral=True,
                )
                return

        custom_embed = embeds.base(title=title, description=description, color=embed_color)
        if image_url:
            custom_embed.set_image(url=image_url)
        if thumbnail_url:
            custom_embed.set_thumbnail(url=thumbnail_url)
        custom_embed.set_footer(text=f"Posted by {interaction.user.display_name}")

        if not isinstance(interaction.channel, (discord.TextChannel, discord.Thread)):
            await interaction.response.send_message(
                embed=embeds.error("Invalid Channel", "This command can't be used here."), ephemeral=True
            )
            return

        try:
            await interaction.channel.send(embed=custom_embed)
        except discord.HTTPException:
            await interaction.response.send_message(
                embed=embeds.error(
                    "Failed to Send", "I could not send that embed. Double check your image URLs."
                ),
                ephemeral=True,
            )
            return

        await interaction.response.send_message(
            embed=embeds.success("Embed Sent", "Your custom embed has been posted."), ephemeral=True
        )

    @app_commands.command(name="poll", description="Create an interactive button-based poll.")
    @app_commands.describe(
        question="The poll question",
        option1="First option",
        option2="Second option",
        option3="Third option (optional)",
        option4="Fourth option (optional)",
        option5="Fifth option (optional)",
    )
    @app_commands.guild_only()
    async def poll(
        self,
        interaction: discord.Interaction,
        question: str,
        option1: str,
        option2: str,
        option3: Optional[str] = None,
        option4: Optional[str] = None,
        option5: Optional[str] = None,
    ) -> None:
        options = [opt for opt in (option1, option2, option3, option4, option5) if opt]
        if len(options) < 2:
            await interaction.response.send_message(
                embed=embeds.error("Not Enough Options", "A poll needs at least 2 options."),
                ephemeral=True,
            )
            return

        view = PollView(question=question, options=options, author_id=interaction.user.id)
        await interaction.response.send_message(embed=view.build_results_embed(), view=view)
        view.message = await interaction.original_response()


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Announcements(bot))
