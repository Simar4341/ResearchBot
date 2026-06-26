"""
utils/embeds.py

Centralized embed-building helpers so that every cog produces visually
consistent, "beautiful" embeds without duplicating formatting logic.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

import discord


class EmbedColors:
    """Semantic color palette used across the bot for consistent theming."""

    DEFAULT = discord.Color.from_str("#5865F2")
    SUCCESS = discord.Color.from_str("#57F287")
    ERROR = discord.Color.from_str("#ED4245")
    WARNING = discord.Color.from_str("#FEE75C")
    INFO = discord.Color.from_str("#5BC0DE")


class EmbedFactory:
    """
    Factory class that produces pre-styled `discord.Embed` objects.

    Centralizing embed creation here means every part of the bot shares the
    same footer, timestamp behavior, and color conventions.
    """

    def __init__(self, default_color: discord.Color = EmbedColors.DEFAULT) -> None:
        self.default_color = default_color

    def base(
        self,
        title: Optional[str] = None,
        description: Optional[str] = None,
        color: Optional[discord.Color] = None,
    ) -> discord.Embed:
        embed = discord.Embed(
            title=title,
            description=description,
            color=color or self.default_color,
            timestamp=datetime.now(timezone.utc),
        )
        return embed

    def success(self, title: str, description: Optional[str] = None) -> discord.Embed:
        embed = self.base(title=f"✅ {title}", description=description, color=EmbedColors.SUCCESS)
        return embed

    def error(self, title: str, description: Optional[str] = None) -> discord.Embed:
        embed = self.base(title=f"❌ {title}", description=description, color=EmbedColors.ERROR)
        return embed

    def warning(self, title: str, description: Optional[str] = None) -> discord.Embed:
        embed = self.base(title=f"⚠️ {title}", description=description, color=EmbedColors.WARNING)
        return embed

    def info(self, title: str, description: Optional[str] = None) -> discord.Embed:
        embed = self.base(title=f"ℹ️ {title}", description=description, color=EmbedColors.INFO)
        return embed

    def with_footer(
        self,
        embed: discord.Embed,
        text: str,
        icon_url: Optional[str] = None,
    ) -> discord.Embed:
        embed.set_footer(text=text, icon_url=icon_url)
        return embed

    def with_author_footer(self, embed: discord.Embed, author: discord.abc.User) -> discord.Embed:
        embed.set_footer(
            text=f"Requested by {author.display_name}",
            icon_url=author.display_avatar.url if hasattr(author, "display_avatar") else None,
        )
        return embed


# A module-level singleton so cogs can simply `from utils.embeds import embeds`.
embeds = EmbedFactory()
