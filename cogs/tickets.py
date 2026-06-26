"""
cogs/tickets.py

Ticket system: `/ticket` posts a persistent panel with an "Open Ticket"
button (and also supports being called directly to open one), `/close`
closes the current ticket channel. Ticket records are persisted in SQLite
so re-opening is prevented while a user already has an open ticket, and so
ticket channels can be correctly identified for closing even after a
restart.
"""

from __future__ import annotations

import asyncio
import logging

import discord
from discord import app_commands
from discord.ext import commands

from utils.embeds import embeds
from utils.views import TicketCloseView, TicketOpenView

logger = logging.getLogger("researchbot.tickets")


class Tickets(commands.Cog):
    """Slash commands and button handlers for the support ticket system."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    def _ticket_config(self) -> dict:
        return self.bot.config.get("tickets", {})  # type: ignore[attr-defined]

    async def _create_ticket_channel(
        self, guild: discord.Guild, owner: discord.Member
    ) -> discord.TextChannel | None:
        config = self._ticket_config()
        category_id = config.get("category_id")
        support_role_id = config.get("support_role_id")

        category = guild.get_channel(category_id) if category_id else None
        if not isinstance(category, discord.CategoryChannel):
            category = None

        overwrites: dict[discord.abc.Snowflake, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            owner: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True, attach_files=True
            ),
            guild.me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, manage_channels=True, read_message_history=True
            ),
        }

        support_role = guild.get_role(support_role_id) if support_role_id else None
        if support_role is not None:
            overwrites[support_role] = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            )

        channel_name = f"ticket-{owner.name}".lower().replace(" ", "-")[:90]

        try:
            channel = await guild.create_text_channel(
                name=channel_name,
                category=category,
                overwrites=overwrites,
                reason=f"Ticket opened by {owner}",
                topic=f"Support ticket for {owner} ({owner.id})",
            )
        except discord.HTTPException:
            logger.exception("Failed to create ticket channel for %s in guild %d.", owner, guild.id)
            return None

        return channel

    async def _send_ticket_welcome(self, channel: discord.TextChannel, owner: discord.Member) -> None:
        embed = embeds.base(
            title="🎫 Support Ticket",
            description=(
                f"Hello {owner.mention}, thank you for reaching out.\n\n"
                "Please describe your issue in as much detail as possible. "
                "A member of our team will be with you shortly.\n\n"
                "Click the button below when your issue has been resolved to close this ticket."
            ),
        )
        embed.set_footer(text=f"Ticket owner: {owner} ({owner.id})")
        await channel.send(content=owner.mention, embed=embed, view=TicketCloseView())

    async def open_ticket_for(
        self, guild: discord.Guild, owner: discord.Member
    ) -> tuple[discord.TextChannel | None, str | None]:
        """
        Shared logic for opening a ticket, used by both the `/ticket` command
        and the persistent panel button. Returns (channel, error_message).
        """
        existing = await self.bot.db.get_open_ticket_for_user(guild.id, owner.id)  # type: ignore[attr-defined]
        if existing is not None:
            existing_channel = guild.get_channel(existing.channel_id)
            if isinstance(existing_channel, discord.TextChannel):
                return None, f"You already have an open ticket: {existing_channel.mention}"

        channel = await self._create_ticket_channel(guild, owner)
        if channel is None:
            return None, "I could not create a ticket channel. Please check my permissions and category configuration."

        await self.bot.db.create_ticket(guild.id, channel.id, owner.id)  # type: ignore[attr-defined]
        await self._send_ticket_welcome(channel, owner)

        log_channel_id = self._ticket_config().get("log_channel_id")
        log_channel = guild.get_channel(log_channel_id) if log_channel_id else None
        if isinstance(log_channel, discord.TextChannel):
            try:
                await log_channel.send(
                    embed=embeds.info(
                        "Ticket Opened", f"{owner.mention} opened a ticket: {channel.mention}"
                    )
                )
            except discord.HTTPException:
                pass

        return channel, None

    async def handle_open_ticket_button(self, interaction: discord.Interaction) -> None:
        assert interaction.guild is not None and isinstance(interaction.user, discord.Member)
        await interaction.response.defer(ephemeral=True)
        channel, error = await self.open_ticket_for(interaction.guild, interaction.user)
        if error:
            await interaction.followup.send(embed=embeds.warning("Ticket Notice", error), ephemeral=True)
            return
        assert channel is not None
        await interaction.followup.send(
            embed=embeds.success("Ticket Created", f"Your ticket has been created: {channel.mention}"),
            ephemeral=True,
        )

    async def handle_close_ticket_button(self, interaction: discord.Interaction) -> None:
        await self._close_current_ticket(interaction)

    async def _close_current_ticket(self, interaction: discord.Interaction) -> None:
        assert interaction.guild is not None
        channel = interaction.channel
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message(
                embed=embeds.error("Invalid Channel", "This is not a valid ticket channel."),
                ephemeral=True,
            )
            return

        ticket = await self.bot.db.get_ticket_by_channel(channel.id)  # type: ignore[attr-defined]
        if ticket is None or ticket.status != "open":
            await interaction.response.send_message(
                embed=embeds.error("Not a Ticket", "This channel is not an active ticket."),
                ephemeral=True,
            )
            return

        is_owner = interaction.user.id == ticket.owner_id
        is_staff = isinstance(interaction.user, discord.Member) and interaction.user.guild_permissions.manage_channels
        if not (is_owner or is_staff):
            await interaction.response.send_message(
                embed=embeds.error("Permission Denied", "Only the ticket owner or staff can close this ticket."),
                ephemeral=True,
            )
            return

        await self.bot.db.close_ticket(channel.id)  # type: ignore[attr-defined]
        await interaction.response.send_message(
            embed=embeds.warning("Closing Ticket", "This ticket will be deleted in 5 seconds.")
        )

        log_channel_id = self._ticket_config().get("log_channel_id")
        log_channel = interaction.guild.get_channel(log_channel_id) if log_channel_id else None
        if isinstance(log_channel, discord.TextChannel):
            try:
                closed_by = interaction.user
                owner = interaction.guild.get_member(ticket.owner_id)
                await log_channel.send(
                    embed=embeds.info(
                        "Ticket Closed",
                        f"Ticket for {owner.mention if owner else ticket.owner_id} "
                        f"was closed by {closed_by.mention}.",
                    )
                )
            except discord.HTTPException:
                pass

        await asyncio.sleep(5)
        try:
            await channel.delete(reason=f"Ticket closed by {interaction.user}")
        except discord.HTTPException:
            logger.exception("Failed to delete ticket channel %d.", channel.id)

    @app_commands.command(name="ticket", description="Open a new support ticket, or post the ticket panel (staff).")
    @app_commands.describe(panel="Post a persistent ticket panel in this channel instead of opening a ticket (staff only)")
    @app_commands.guild_only()
    async def ticket(self, interaction: discord.Interaction, panel: bool = False) -> None:
        assert interaction.guild is not None and isinstance(interaction.user, discord.Member)

        if panel:
            if not interaction.user.guild_permissions.manage_channels:
                await interaction.response.send_message(
                    embed=embeds.error("Missing Permissions", "You need **Manage Channels** to post the ticket panel."),
                    ephemeral=True,
                )
                return
            embed = embeds.base(
                title="🎫 Support Tickets",
                description="Click the button below to open a private support ticket with our team.",
            )
            if not isinstance(interaction.channel, (discord.TextChannel, discord.Thread)):
                await interaction.response.send_message(
                    embed=embeds.error("Invalid Channel", "This command can't be used here."),
                    ephemeral=True,
                )
                return
            await interaction.channel.send(embed=embed, view=TicketOpenView())
            await interaction.response.send_message(
                embed=embeds.success("Panel Posted", "The ticket panel has been posted."), ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)
        channel, error = await self.open_ticket_for(interaction.guild, interaction.user)
        if error:
            await interaction.followup.send(embed=embeds.warning("Ticket Notice", error), ephemeral=True)
            return
        assert channel is not None
        await interaction.followup.send(
            embed=embeds.success("Ticket Created", f"Your ticket has been created: {channel.mention}"),
            ephemeral=True,
        )

    @app_commands.command(name="close", description="Close the current support ticket.")
    @app_commands.guild_only()
    async def close(self, interaction: discord.Interaction) -> None:
        await self._close_current_ticket(interaction)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Tickets(bot))
