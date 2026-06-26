"""
cogs/research.py

Research-community specific commands: /resources, /guidelines, /submission,
/about, /contact. All content is sourced from the "research" section of
config.json, so server admins can update links and text without touching code.
"""

from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from utils.embeds import embeds


class Research(commands.Cog):
    """Slash commands providing quick access to research-community information."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    def _research_config(self) -> dict:
        return self.bot.config.get("research", {})  # type: ignore[attr-defined]

    @app_commands.command(name="resources", description="Get a link to our research resources.")
    async def resources(self, interaction: discord.Interaction) -> None:
        url = self._research_config().get("resources_url")
        if not url:
            await interaction.response.send_message(
                embed=embeds.error("Not Configured", "No resources URL has been configured."),
                ephemeral=True,
            )
            return
        embed = embeds.base(
            title="📚 Research Resources",
            description=f"You can find our full collection of research resources here:\n{url}",
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="guidelines", description="Get a link to our research guidelines.")
    async def guidelines(self, interaction: discord.Interaction) -> None:
        url = self._research_config().get("guidelines_url")
        if not url:
            await interaction.response.send_message(
                embed=embeds.error("Not Configured", "No guidelines URL has been configured."),
                ephemeral=True,
            )
            return
        embed = embeds.base(
            title="📋 Research Guidelines",
            description=f"Please review our research guidelines before submitting any work:\n{url}",
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="submission", description="Get a link to submit your research.")
    async def submission(self, interaction: discord.Interaction) -> None:
        url = self._research_config().get("submission_url")
        if not url:
            await interaction.response.send_message(
                embed=embeds.error("Not Configured", "No submission URL has been configured."),
                ephemeral=True,
            )
            return
        embed = embeds.base(
            title="📝 Submit Your Research",
            description=f"Ready to submit your work? Use the link below:\n{url}",
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="about", description="Learn about this research community.")
    async def about(self, interaction: discord.Interaction) -> None:
        text = self._research_config().get(
            "about_text", "This server is dedicated to supporting our research community."
        )
        embed = embeds.base(title="ℹ️ About This Community", description=text)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="contact", description="Get contact information for the research team.")
    async def contact(self, interaction: discord.Interaction) -> None:
        email = self._research_config().get("contact_email")
        if not email:
            await interaction.response.send_message(
                embed=embeds.error("Not Configured", "No contact email has been configured."),
                ephemeral=True,
            )
            return
        embed = embeds.base(
            title="📧 Contact Us",
            description=f"For inquiries, please reach out to us at:\n**{email}**\n\n"
            "You can also open a support ticket using `/ticket`.",
        )
        await interaction.response.send_message(embed=embed)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Research(bot))
