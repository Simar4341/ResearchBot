"""
utils/views.py

All persistent and ephemeral `discord.ui.View` subclasses used across the
bot: ticket control panels, reaction-role button groups, polls, and a
generic yes/no confirmation view.

Views that need to survive a bot restart (ticket panel, reaction roles) are
designed to be re-registered as persistent views in `main.py` using a fixed
`custom_id`, per discord.py's persistent-views pattern.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Optional

import discord

from utils.embeds import embeds

if TYPE_CHECKING:
    from database.warnings import Database

logger = logging.getLogger("researchbot.views")


# --------------------------------------------------------------------------- #
# Generic confirmation view
# --------------------------------------------------------------------------- #


class ConfirmView(discord.ui.View):
    """A simple two-button Yes/No confirmation prompt with an authorization check."""

    def __init__(self, author_id: int, timeout: float = 30.0) -> None:
        super().__init__(timeout=timeout)
        self.author_id = author_id
        self.value: Optional[bool] = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(
                "Only the person who triggered this action can respond.", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="Confirm", style=discord.ButtonStyle.danger, emoji="✅")
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.value = True
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.disabled = True
        await interaction.response.edit_message(view=self)
        self.stop()

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary, emoji="✖️")
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        self.value = False
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.disabled = True
        await interaction.response.edit_message(view=self)
        self.stop()

    async def on_timeout(self) -> None:
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.disabled = True


# --------------------------------------------------------------------------- #
# Ticket system views
# --------------------------------------------------------------------------- #


class TicketOpenView(discord.ui.View):
    """
    Persistent view attached to the ticket panel message. A single button
    lets users open a new private support ticket channel.
    """

    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Open Ticket",
        style=discord.ButtonStyle.primary,
        emoji="🎫",
        custom_id="researchbot:ticket:open",
    )
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        cog = interaction.client.get_cog("Tickets")
        if cog is None:
            await interaction.response.send_message(
                "The ticket system is currently unavailable.", ephemeral=True
            )
            return
        await cog.handle_open_ticket_button(interaction)  # type: ignore[attr-defined]


class TicketCloseView(discord.ui.View):
    """
    Persistent view attached inside every ticket channel, allowing the
    ticket owner or staff to close the ticket with a single click.
    """

    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Close Ticket",
        style=discord.ButtonStyle.danger,
        emoji="🔒",
        custom_id="researchbot:ticket:close",
    )
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        cog = interaction.client.get_cog("Tickets")
        if cog is None:
            await interaction.response.send_message(
                "The ticket system is currently unavailable.", ephemeral=True
            )
            return
        await cog.handle_close_ticket_button(interaction)  # type: ignore[attr-defined]


# --------------------------------------------------------------------------- #
# Reaction roles (button based)
# --------------------------------------------------------------------------- #


class ReactionRoleButton(discord.ui.Button):
    """A single button inside a `ReactionRoleView` bound to one role."""

    def __init__(self, role_id: int, label: str, emoji: Optional[str], style: discord.ButtonStyle) -> None:
        super().__init__(
            label=label,
            emoji=emoji,
            style=style,
            custom_id=f"researchbot:reactionrole:{role_id}",
        )
        self.role_id = role_id

    async def callback(self, interaction: discord.Interaction) -> None:
        assert interaction.guild is not None
        member = interaction.user
        if not isinstance(member, discord.Member):
            await interaction.response.send_message(
                "This action can only be performed inside a server.", ephemeral=True
            )
            return

        role = interaction.guild.get_role(self.role_id)
        if role is None:
            await interaction.response.send_message(
                "That role no longer exists on this server.", ephemeral=True
            )
            return

        try:
            if role in member.roles:
                await member.remove_roles(role, reason="Reaction role button toggle")
                embed = embeds.info(
                    "Role Removed", f"The **{role.name}** role has been removed from you."
                )
            else:
                await member.add_roles(role, reason="Reaction role button toggle")
                embed = embeds.success(
                    "Role Added", f"You now have the **{role.name}** role."
                )
            await interaction.response.send_message(embed=embed, ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message(
                "I do not have permission to manage that role. Please contact an administrator.",
                ephemeral=True,
            )
        except discord.HTTPException as exc:
            logger.exception("Failed to toggle reaction role: %s", exc)
            await interaction.response.send_message(
                "Something went wrong while updating your roles. Please try again later.",
                ephemeral=True,
            )


class ReactionRoleView(discord.ui.View):
    """
    A persistent view holding one or more `ReactionRoleButton`s. Built
    dynamically from the role/label/emoji combinations supplied by the
    `/reactionrole create` command, and rebuilt from the database on bot
    startup so buttons keep working after a restart.
    """

    def __init__(
        self,
        role_buttons: list[tuple[int, str, Optional[str]]],
        style: discord.ButtonStyle = discord.ButtonStyle.secondary,
    ) -> None:
        super().__init__(timeout=None)
        for role_id, label, emoji in role_buttons:
            self.add_item(ReactionRoleButton(role_id, label, emoji, style))


# --------------------------------------------------------------------------- #
# Polls
# --------------------------------------------------------------------------- #


class PollView(discord.ui.View):
    """
    Interactive poll view. Supports up to 5 options, each represented by a
    button. Vote counts are tracked in-memory (keyed by user ID, so a user
    can change their vote) and reflected live in the embed.
    """

    def __init__(self, question: str, options: list[str], author_id: int) -> None:
        super().__init__(timeout=60 * 60 * 24)  # Polls stay open for 24 hours.
        self.question = question
        self.options = options
        self.author_id = author_id
        self.votes: dict[int, int] = {}  # user_id -> option_index
        self.message: Optional[discord.Message] = None

        emojis = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣"]
        for index, option_text in enumerate(options):
            button: discord.ui.Button = discord.ui.Button(
                label=option_text[:80],
                emoji=emojis[index],
                style=discord.ButtonStyle.primary,
                custom_id=f"researchbot:poll:{index}",
                row=index // 5,
            )
            button.callback = self._make_callback(index)
            self.add_item(button)

    def _make_callback(self, option_index: int):
        async def callback(interaction: discord.Interaction) -> None:
            self.votes[interaction.user.id] = option_index
            await interaction.response.send_message(
                f"Your vote for **{self.options[option_index]}** has been recorded.",
                ephemeral=True,
            )
            if self.message is not None:
                await self.message.edit(embed=self.build_results_embed())

        return callback

    def build_results_embed(self) -> discord.Embed:
        total_votes = len(self.votes)
        tally = [0] * len(self.options)
        for option_index in self.votes.values():
            tally[option_index] += 1

        description_lines = [f"**{self.question}**\n"]
        for index, option_text in enumerate(self.options):
            count = tally[index]
            percentage = (count / total_votes * 100) if total_votes else 0.0
            bar_length = round(percentage / 5)
            bar = "█" * bar_length + "░" * (20 - bar_length)
            description_lines.append(f"`{bar}` **{percentage:.1f}%** — {option_text} ({count})")

        embed = embeds.base(
            title="📊 Poll",
            description="\n".join(description_lines),
        )
        embed.set_footer(text=f"Total votes: {total_votes} • Poll closes in 24 hours")
        return embed

    async def on_timeout(self) -> None:
        for child in self.children:
            if isinstance(child, discord.ui.Button):
                child.disabled = True
        if self.message is not None:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass
