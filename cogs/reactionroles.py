"""
cogs/reactionroles.py

Reaction-role system implemented with buttons (not legacy emoji reactions),
per Discord's modern UI components. `/reactionrole create` posts a message
with up to 5 toggle buttons, each bound to one role. Mappings are persisted
in SQLite so the buttons keep working after a bot restart (the views are
re-registered in main.py's `_register_persistent_views`).
"""

from __future__ import annotations

import logging
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from utils.checks import require_permissions
from utils.embeds import embeds
from utils.views import ReactionRoleView

logger = logging.getLogger("researchbot.reactionroles")


class ReactionRoles(commands.Cog):
    """Slash commands for creating button-based reaction role messages."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    reactionrole_group = app_commands.Group(
        name="reactionrole", description="Create and manage button-based reaction role messages."
    )

    @reactionrole_group.command(name="create", description="Create a new reaction role message with up to 5 roles.")
    @app_commands.describe(
        title="Title for the reaction role embed",
        description="Description/instructions for the embed",
        role1="First role",
        label1="Button label for the first role",
        role2="Second role (optional)",
        label2="Button label for the second role (optional)",
        role3="Third role (optional)",
        label3="Button label for the third role (optional)",
        role4="Fourth role (optional)",
        label4="Button label for the fourth role (optional)",
        role5="Fifth role (optional)",
        label5="Button label for the fifth role (optional)",
    )
    @app_commands.guild_only()
    @require_permissions(manage_roles=True)
    async def create(
        self,
        interaction: discord.Interaction,
        title: str,
        description: str,
        role1: discord.Role,
        label1: str,
        role2: Optional[discord.Role] = None,
        label2: Optional[str] = None,
        role3: Optional[discord.Role] = None,
        label3: Optional[str] = None,
        role4: Optional[discord.Role] = None,
        label4: Optional[str] = None,
        role5: Optional[discord.Role] = None,
        label5: Optional[str] = None,
    ) -> None:
        assert interaction.guild is not None
        bot_member = interaction.guild.me
        pairs = [(role1, label1), (role2, label2), (role3, label3), (role4, label4), (role5, label5)]
        valid_pairs: list[tuple[discord.Role, str]] = []
        for role, label in pairs:
            if role is None:
                continue
            if label is None:
                await interaction.response.send_message(
                    embed=embeds.error(
                        "Missing Label", f"You provided the role **{role.name}** without a button label."
                    ),
                    ephemeral=True,
                )
                return
            if bot_member is not None and role >= bot_member.top_role:
                await interaction.response.send_message(
                    embed=embeds.error(
                        "Role Hierarchy",
                        f"I cannot manage the **{role.name}** role because it is equal to or higher than my own top role.",
                    ),
                    ephemeral=True,
                )
                return
            valid_pairs.append((role, label))

        if not valid_pairs:
            await interaction.response.send_message(
                embed=embeds.error("No Roles Provided", "You must provide at least one role and label."),
                ephemeral=True,
            )
            return

        embed = embeds.base(title=title, description=description)
        embed.set_footer(text="Click a button below to toggle the corresponding role.")

        role_buttons = [(role.id, label, None) for role, label in valid_pairs]
        view = ReactionRoleView(role_buttons)

        if not isinstance(interaction.channel, (discord.TextChannel, discord.Thread)):
            await interaction.response.send_message(
                embed=embeds.error("Invalid Channel", "This command can't be used here."),
                ephemeral=True,
            )
            return

        message = await interaction.channel.send(embed=embed, view=view)

        for role, label in valid_pairs:
            await self.bot.db.add_reaction_role(  # type: ignore[attr-defined]
                guild_id=interaction.guild.id,
                message_id=message.id,
                channel_id=message.channel.id,
                role_id=role.id,
                label=label,
            )

        await interaction.response.send_message(
            embed=embeds.success("Reaction Role Message Created", "Your reaction role message has been posted."),
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ReactionRoles(bot))
