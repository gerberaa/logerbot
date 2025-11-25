from __future__ import annotations

from typing import Dict

import discord
from discord import app_commands
from discord.ext import commands

CATEGORY_LABELS = {
    "message": "Логи повідомлень",
    "member": "Логи учасників",
    "channel": "Логи каналів",
    "role": "Логи ролей",
    "voice": "Логи голосових подій",
    "server": "Логи сервера",
}


class ToggleButton(discord.ui.Button):
    def __init__(self, cog: "ManagerCog", category: str, enabled: bool) -> None:
        label = cog.format_toggle_label(category, enabled)
        style = discord.ButtonStyle.success if enabled else discord.ButtonStyle.danger
        super().__init__(
            label=label,
            style=style,
            custom_id=f"logger-toggle:{category}",
        )
        self.category = category
        self.cog = cog

    async def callback(self, interaction: discord.Interaction) -> None:
        view: SettingsView = self.view  # type: ignore
        if interaction.user.id != view.owner_id:
            await interaction.response.send_message(
                "Лише ініціатор може керувати цією панеллю.", ephemeral=True
            )
            return
        current = view.statuses.get(self.category, True)
        new_state = not current
        await self.cog.bot.config_repo.set_category_enabled(
            interaction.guild_id, self.category, new_state
        )
        view.statuses[self.category] = new_state
        self.label = self.cog.format_toggle_label(self.category, new_state)
        self.style = (
            discord.ButtonStyle.success if new_state else discord.ButtonStyle.danger
        )
        await view.refresh(interaction)


class SettingsView(discord.ui.View):
    def __init__(
        self,
        cog: "ManagerCog",
        interaction: discord.Interaction,
        statuses: Dict[str, bool],
        *,
        timeout: int = 180,
    ) -> None:
        super().__init__(timeout=timeout)
        self.cog = cog
        self.guild = interaction.guild
        self.owner_id = interaction.user.id
        self.statuses = statuses
        for category in cog.togglable_categories:
            self.add_item(
                ToggleButton(cog, category, statuses.get(category, True))
            )

    async def refresh(self, interaction: discord.Interaction) -> None:
        embed = self.cog.build_settings_embed(self.guild, self.statuses)
        await interaction.response.edit_message(embed=embed, view=self)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.owner_id


class ManagerCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.togglable_categories = list(CATEGORY_LABELS.keys())

    manager = app_commands.Group(
        name="manager",
        description="Адміністрування Ultimate Logger",
        guild_only=True,
        default_permissions=discord.Permissions(administrator=True),
    )

    access = app_commands.Group(
        name="access",
        description="Доступ до перегляду логів",
        parent=manager,
    )

    def format_toggle_label(self, category: str, enabled: bool) -> str:
        base = CATEGORY_LABELS.get(category, category.title())
        state = "УВІМК" if enabled else "ВИМК"
        return f"{base} [{state}]"

    def build_settings_embed(
        self, guild: discord.Guild, statuses: Dict[str, bool]
    ) -> discord.Embed:
        embed = discord.Embed(
            title="Панель налаштувань логів",
            description=guild.name,
            color=discord.Color.gold(),
        )
        for category, label in CATEGORY_LABELS.items():
            enabled = statuses.get(category, True)
            value = "Увімкнено ✅" if enabled else "Вимкнено ⛔"
            embed.add_field(name=label, value=value, inline=False)
        return embed

    async def _full_status_map(self, guild_id: int) -> Dict[str, bool]:
        flags = await self.bot.config_repo.get_category_flags(guild_id)
        return {cat: flags.get(cat, True) for cat in self.togglable_categories}

    @access.command(name="add_role", description="Надати ролі доступ до перегляду логів")
    async def add_role(
        self, interaction: discord.Interaction, role: discord.Role
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        await self.bot.config_repo.add_permission(interaction.guild_id, role.id, "role")
        await interaction.followup.send(
            f"Роль {role.mention} тепер може користуватися переглядом логів.",
            ephemeral=True,
        )

    @access.command(name="add_user", description="Надати користувачу доступ до перегляду логів")
    async def add_user(
        self, interaction: discord.Interaction, user: discord.Member
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        await self.bot.config_repo.add_permission(interaction.guild_id, user.id, "user")
        await interaction.followup.send(
            f"Користувач {user.mention} тепер має доступ до перегляду логів.",
            ephemeral=True,
        )

    @access.command(name="list", description="Показати список доступів")
    async def list_access(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        data = await self.bot.config_repo.list_permissions(interaction.guild_id)
        roles = [
            interaction.guild.get_role(role_id).mention
            for role_id in data["role"]
            if interaction.guild.get_role(role_id)
        ]
        users = [
            interaction.guild.get_member(user_id).mention
            for user_id in data["user"]
            if interaction.guild.get_member(user_id)
        ]
        embed = discord.Embed(
            title="Доступи до Ultimate Logger",
            color=discord.Color.blue(),
        )
        embed.add_field(
            name="Ролі",
            value="\n".join(roles) if roles else "_Немає призначених ролей_",
            inline=False,
        )
        embed.add_field(
            name="Користувачі",
            value="\n".join(users) if users else "_Немає призначених користувачів_",
            inline=False,
        )
        await interaction.followup.send(embed=embed, ephemeral=True)

    @manager.command(name="settings", description="Панель швидких налаштувань логів")
    async def settings(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        statuses = await self._full_status_map(interaction.guild_id)
        view = SettingsView(self, interaction, statuses)
        embed = self.build_settings_embed(interaction.guild, statuses)
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(ManagerCog(bot))

