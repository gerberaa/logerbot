from __future__ import annotations

import io
import json
import math
from datetime import datetime
from typing import Dict, List, Optional

import discord
from discord import app_commands
from discord.ext import commands

LOG_TYPE_CHOICES = [
    app_commands.Choice(name="Редаговані повідомлення", value="MESSAGE_EDIT"),
    app_commands.Choice(name="Видалені повідомлення", value="MESSAGE_DELETE"),
    app_commands.Choice(name="Масове видалення", value="MESSAGE_BULK_DELETE"),
    app_commands.Choice(name="Приєднання учасників", value="MEMBER_JOIN"),
    app_commands.Choice(name="Вихід учасників", value="MEMBER_LEAVE"),
    app_commands.Choice(name="Оновлення учасників", value="MEMBER_UPDATE"),
    app_commands.Choice(name="Бан", value="MEMBER_BAN"),
    app_commands.Choice(name="Розбан", value="MEMBER_UNBAN"),
    app_commands.Choice(name="Канали", value="CHANNEL_UPDATE"),
    app_commands.Choice(name="Створення каналу", value="CHANNEL_CREATE"),
    app_commands.Choice(name="Видалення каналу", value="CHANNEL_DELETE"),
    app_commands.Choice(name="Оновлення сервера", value="GUILD_UPDATE"),
    app_commands.Choice(name="Ролі", value="ROLE_UPDATE"),
    app_commands.Choice(name="Голос", value="VOICE_STATE"),
]


class LogsView(discord.ui.View):
    def __init__(
        self,
        interaction: discord.Interaction,
        entries: List[Dict],
        page_size: int = 5,
    ) -> None:
        super().__init__(timeout=300)
        self.entries = entries
        self.page_size = max(1, min(page_size, 10))
        self.current = 0
        self.guild = interaction.guild
        self.owner_id = interaction.user.id
        self._sync_buttons()

    def _page_count(self) -> int:
        return max(1, math.ceil(len(self.entries) / self.page_size))

    def _current_slice(self) -> List[Dict]:
        start = self.current * self.page_size
        end = start + self.page_size
        return self.entries[start:end]

    def _format_entry(self, entry: Dict) -> str:
        timestamp = datetime.fromisoformat(entry["timestamp"])
        user_text = "Невідомо"
        if entry["user_id"]:
            member = self.guild.get_member(entry["user_id"])
            user_text = member.mention if member else f"ID {entry['user_id']}"
        channel_text = "Невідомий канал"
        if entry["channel_id"]:
            channel = self.guild.get_channel(entry["channel_id"])
            channel_text = channel.mention if channel else f"ID {entry['channel_id']}"
        try:
            payload = json.loads(entry["content"])
            payload_str = json.dumps(payload, ensure_ascii=False, indent=2)
        except (json.JSONDecodeError, TypeError):
            payload_str = str(entry["content"])
        if len(payload_str) > 900:
            payload_str = payload_str[:900] + "..."
        lines = [
            f"Час: {discord.utils.format_dt(timestamp, style='F')}",
            f"Тип: `{entry['log_type']}`",
            f"Користувач: {user_text}",
            f"Канал: {channel_text}",
            "Дані:",
            f"```json\n{payload_str}\n```",
        ]
        block = "\n".join(lines)
        if len(block) > 1000:
            block = block[:1000] + "…"
        return block

    def build_embed(self) -> discord.Embed:
        total_pages = self._page_count()
        embed = discord.Embed(
            title="Перегляд журналів",
            color=discord.Color.blurple(),
        )
        page_entries = self._current_slice()
        if not page_entries:
            embed.description = "Немає записів для показу."
        else:
            for entry in page_entries:
                embed.add_field(
                    name=f"#{entry['id']} • {entry['log_type']}",
                    value=self._format_entry(entry),
                    inline=False,
                )
        embed.set_footer(
            text=f"Сторінка {self.current + 1}/{total_pages} | Всього записів: {len(self.entries)}"
        )
        return embed

    def _sync_buttons(self) -> None:
        total = self._page_count()
        first_disabled = self.current == 0
        last_disabled = self.current >= total - 1
        for child in self.children:
            if not isinstance(child, discord.ui.Button):
                continue
            if child.custom_id == "logs:first":
                child.disabled = first_disabled
            elif child.custom_id == "logs:prev":
                child.disabled = first_disabled
            elif child.custom_id == "logs:next":
                child.disabled = last_disabled
            elif child.custom_id == "logs:last":
                child.disabled = last_disabled

    async def _page_action(self, interaction: discord.Interaction) -> None:
        self._sync_buttons()
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Лише ініціатор може використовувати цю панель.",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(
        label="⏮ Перша",
        style=discord.ButtonStyle.secondary,
        custom_id="logs:first",
    )
    async def go_first(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        self.current = 0
        await self._page_action(interaction)

    @discord.ui.button(
        label="◀ Попередня",
        style=discord.ButtonStyle.secondary,
        custom_id="logs:prev",
    )
    async def go_prev(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if self.current > 0:
            self.current -= 1
        await self._page_action(interaction)

    @discord.ui.button(
        label="Наступна ▶",
        style=discord.ButtonStyle.secondary,
        custom_id="logs:next",
    )
    async def go_next(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if self.current < self._page_count() - 1:
            self.current += 1
        await self._page_action(interaction)

    @discord.ui.button(
        label="⏭ Остання",
        style=discord.ButtonStyle.secondary,
        custom_id="logs:last",
    )
    async def go_last(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        self.current = self._page_count() - 1
        await self._page_action(interaction)

    @discord.ui.button(
        label="Експорт у файл",
        style=discord.ButtonStyle.primary,
        custom_id="logs:export",
    )
    async def export_file(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        buffer = io.StringIO()
        for entry in self.entries:
            try:
                payload_pretty = json.dumps(
                    json.loads(entry["content"]),
                    ensure_ascii=False,
                    indent=2,
                )
            except (TypeError, json.JSONDecodeError):
                payload_pretty = str(entry["content"])
            buffer.write(f"#{entry['id']} [{entry['log_type']}] {entry['timestamp']}\n")
            buffer.write(f"Гільдія: {entry['guild_id']}\n")
            buffer.write(f"Користувач: {entry['user_id']}\n")
            buffer.write(f"Канал: {entry['channel_id']}\n")
            buffer.write("Дані:\n")
            buffer.write(f"{payload_pretty}\n")
            buffer.write("-" * 40 + "\n")
        buffer.seek(0)
        file = discord.File(
            fp=io.BytesIO(buffer.read().encode("utf-8")),
            filename="ultimate-logger.txt",
        )
        await interaction.response.send_message(
            content="Експорт готовий:", file=file, ephemeral=True
        )


class ViewerCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    logs = app_commands.Group(
        name="logs",
        description="Перегляд історичних логів",
        guild_only=True,
    )

    @logs.command(name="view", description="Переглянути журнали з фільтрами")
    @app_commands.describe(
        target_user="Фільтр за користувачем",
        channel="Фільтр за каналом",
        log_type="Тип події",
        limit="Скільки записів завантажити (5-100)",
    )
    @app_commands.choices(log_type=LOG_TYPE_CHOICES)
    async def view_logs(
        self,
        interaction: discord.Interaction,
        target_user: Optional[discord.Member] = None,
        channel: Optional[discord.TextChannel] = None,
        log_type: Optional[app_commands.Choice[str]] = None,
        limit: Optional[int] = 25,
    ) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message(
                "Цю команду можна запускати лише на сервері.", ephemeral=True
            )
            return
        if interaction.user.id != guild.owner_id and not await self.bot.config_repo.has_access(
            guild.id, interaction.user
        ):
            await interaction.response.send_message(
                "У вас немає дозволу на перегляд логів. Зверніться до власника сервера.",
                ephemeral=True,
            )
            return
        limit = limit or 25
        limit = max(5, min(limit, 100))
        await interaction.response.defer(ephemeral=True)
        entries = await self.bot.config_repo.fetch_logs(
            guild.id,
            limit=limit,
            user_id=target_user.id if target_user else None,
            channel_id=channel.id if channel else None,
            log_type=log_type.value if log_type else None,
        )
        if not entries:
            await interaction.followup.send("Логи за заданими фільтрами не знайдено.", ephemeral=True)
            return
        view = LogsView(interaction, entries, page_size=5)
        embed = view.build_embed()
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ViewerCog(bot))

