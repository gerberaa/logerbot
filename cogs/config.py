from __future__ import annotations

from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

LOG_CATEGORY_CHOICES = [
    app_commands.Choice(name="Головний (резервний)", value="master"),
    app_commands.Choice(name="Повідомлення", value="message"),
    app_commands.Choice(name="Учасники", value="member"),
    app_commands.Choice(name="Канали", value="channel"),
    app_commands.Choice(name="Ролі", value="role"),
    app_commands.Choice(name="Голос", value="voice"),
    app_commands.Choice(name="Сервер", value="server"),
]

AUTO_CHANNEL_NAMES = {
    "master": "лог-усі-події",
    "message": "лог-повідомлення",
    "member": "лог-учасники",
    "channel": "лог-канали",
    "role": "лог-ролі",
    "voice": "лог-голос",
    "server": "лог-сервер",
}


class ConfigCog(commands.Cog):
    """Slash-command configuration surface for logging targets."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def _breadcrumb(
        self, interaction: discord.Interaction, category: str
    ) -> str:
        repo = self.bot.config_repo
        channel_id = await repo.get_channel_id(interaction.guild_id, category)
        if channel_id:
            channel = interaction.guild.get_channel(channel_id)
            if channel:
                return f"`{category}` → {channel.mention}"
        return f"`{category}` → _не задано_"

    setup_logging = app_commands.Group(
        name="setup_logging",
        description="Налаштувати канали логів Ultimate Logger",
        guild_only=True,
        default_permissions=discord.Permissions(administrator=True),
    )

    @setup_logging.command(name="set_channel", description="Призначити канал для категорії")
    @app_commands.describe(
        category="Яку категорію змінити",
        channel="Канал, який отримуватиме логи",
    )
    @app_commands.choices(category=LOG_CATEGORY_CHOICES)
    async def set_channel(
        self,
        interaction: discord.Interaction,
        category: app_commands.Choice[str],
        channel: discord.TextChannel,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        await self.bot.config_repo.set_channel(
            interaction.guild_id, category.value, channel.id
        )
        msg = await self._breadcrumb(interaction, category.value)
        await interaction.followup.send(f"Оновлено {msg}", ephemeral=True)

    @setup_logging.command(name="clear_channel", description="Очистити призначення каналу")
    @app_commands.describe(category="Категорія для очищення")
    @app_commands.choices(category=LOG_CATEGORY_CHOICES)
    async def clear_channel(
        self,
        interaction: discord.Interaction,
        category: app_commands.Choice[str],
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        await self.bot.config_repo.clear_channel(interaction.guild_id, category.value)
        await interaction.followup.send(
            f"Категорія `{category.value}` більше не має каналу", ephemeral=True
        )

    @setup_logging.command(name="view", description="Показати поточні налаштування логів")
    async def view(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        config = await self.bot.config_repo.get_all_for_guild(interaction.guild_id)
        lines = []
        for choice in LOG_CATEGORY_CHOICES:
            channel_id: Optional[int] = config.get(choice.value)
            channel = interaction.guild.get_channel(channel_id) if channel_id else None
            lines.append(
                f"`{choice.value}` → {channel.mention if channel else '_не задано_'}"
            )
        embed = discord.Embed(
            title=f"Налаштування логів для {interaction.guild.name}",
            description="\n".join(lines),
            color=discord.Color.blurple(),
        )
        await interaction.followup.send(embed=embed, ephemeral=True)

    @setup_logging.command(name="auto", description="Автоматично створити та привʼязати канали логів")
    async def auto(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        if guild is None:
            await interaction.followup.send(
                "Цю команду можна виконати лише на сервері.", ephemeral=True
            )
            return
        created = []
        reused = []
        for category, channel_name in AUTO_CHANNEL_NAMES.items():
            channel = discord.utils.get(guild.text_channels, name=channel_name)
            if channel is None:
                channel = await guild.create_text_channel(
                    channel_name,
                    reason="Автоматичне налаштування Ultimate Logger",
                )
                created.append(channel.mention)
            else:
                reused.append(channel.mention)
            await self.bot.config_repo.set_channel(guild.id, category, channel.id)
        await self.bot.config_repo.add_permission(guild.id, interaction.user.id, "user")
        synced = await self.bot.tree.sync(guild=guild)
        desc = []
        if created:
            desc.append(f"Створено: {', '.join(created)}")
        if reused:
            desc.append(f"Використано існуючі: {', '.join(reused)}")
        desc.append(
            f"Додано доступ користувачу {interaction.user.mention} та синхронізовано {len(synced)} команд."
        )
        embed = discord.Embed(
            title="Автоматичне налаштування завершено",
            description="\n".join(desc),
            color=discord.Color.green(),
        )
        await interaction.followup.send(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ConfigCog(bot))

