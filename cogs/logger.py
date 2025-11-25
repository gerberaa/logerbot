from __future__ import annotations

from datetime import datetime
from typing import Dict, Iterable, Optional

import discord
from discord.ext import commands

GREEN = discord.Color.green()
RED = discord.Color.red()
ORANGE = discord.Color.orange()
BLUE = discord.Color.blue()


def epoch_ts(dt: datetime) -> str:
    return discord.utils.format_dt(dt, style="F")


class LoggerCog(commands.Cog):
    """Listeners covering every requested logging surface."""

    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    async def _resolve_channel(
        self, guild: discord.Guild, category: str
    ) -> Optional[discord.TextChannel]:
        channel_id = await self.bot.config_repo.get_channel_id(guild.id, category)
        if not channel_id:
            return None
        channel = guild.get_channel(channel_id)
        if isinstance(channel, discord.TextChannel):
            return channel
        return None

    async def _dispatch(
        self,
        guild: discord.Guild,
        category: str,
        embed: discord.Embed,
    ) -> None:
        if not await self.bot.config_repo.is_category_enabled(guild.id, category):
            return
        channel = await self._resolve_channel(guild, category)
        if not channel:
            return
        try:
            await channel.send(embed=embed)
        except discord.HTTPException:
            pass

    async def _store(
        self,
        guild_id: int,
        *,
        user_id: Optional[int],
        channel_id: Optional[int],
        log_type: str,
        content: Dict,
    ) -> None:
        await self.bot.config_repo.log_event(
            guild_id=guild_id,
            user_id=user_id,
            channel_id=channel_id,
            log_type=log_type,
            content=content,
        )

    def _footer(
        self, embed: discord.Embed, user: discord.abc.Snowflake, ref_id: Optional[int] = None
    ) -> None:
        embed.set_footer(
            text=f"ID користувача: {getattr(user, 'id', 'н/д')} | ID повідомлення: {ref_id or 'н/д'}"
        )

    # -------------------- Message events --------------------

    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message) -> None:
        if before.guild is None or before.author.bot:
            return
        if before.content == after.content:
            return
        await self._store(
            before.guild.id,
            user_id=before.author.id,
            channel_id=before.channel.id,
            log_type="MESSAGE_EDIT",
            content={
                "author_id": before.author.id,
                "channel_id": before.channel.id,
                "before": before.content,
                "after": after.content,
            },
        )
        embed = discord.Embed(
            title="Повідомлення змінено",
            color=ORANGE,
            timestamp=datetime.utcnow(),
        )
        embed.add_field(name="Автор", value=before.author.mention, inline=False)
        embed.add_field(name="Канал", value=before.channel.mention, inline=False)
        embed.add_field(name="Було", value=before.content or "*Немає тексту*", inline=False)
        embed.add_field(name="Стало", value=after.content or "*Немає тексту*", inline=False)
        self._footer(embed, before.author, before.id)
        await self._dispatch(before.guild, "message", embed)

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message) -> None:
        if message.guild is None or message.author.bot:
            return
        await self._store(
            message.guild.id,
            user_id=message.author.id,
            channel_id=message.channel.id,
            log_type="MESSAGE_DELETE",
            content={
                "author_id": message.author.id,
                "channel_id": message.channel.id,
                "content": message.content,
                "attachments": [att.url for att in message.attachments],
            },
        )
        embed = discord.Embed(
            title="Повідомлення видалено",
            color=RED,
            timestamp=datetime.utcnow(),
        )
        embed.add_field(name="Автор", value=message.author.mention, inline=False)
        embed.add_field(name="Канал", value=message.channel.mention, inline=False)
        embed.add_field(name="Вміст", value=message.content or "*Немає тексту*", inline=False)
        if message.attachments:
            attachments = "\n".join(att.url for att in message.attachments)
            embed.add_field(name="Вкладення", value=attachments, inline=False)
        self._footer(embed, message.author, message.id)
        await self._dispatch(message.guild, "message", embed)

    @commands.Cog.listener()
    async def on_bulk_message_delete(self, messages: Iterable[discord.Message]) -> None:
        messages = list(messages)
        if not messages or messages[0].guild is None:
            return
        guild = messages[0].guild
        channel = messages[0].channel
        moderator_info = None
        embed = discord.Embed(
            title="Масове видалення повідомлень",
            color=RED,
            timestamp=datetime.utcnow(),
            description=f"{len(messages)} повідомлень очищено в {channel.mention}",
        )
        try:
            entry = await guild.audit_logs(
                limit=1, action=discord.AuditLogAction.message_delete
            ).flatten()
            if entry:
                moderator_info = entry[0].user
                embed.add_field(
                    name="Модератор",
                    value=f"{entry[0].user.mention} ({entry[0].user.id})",
                    inline=False,
                )
        except discord.Forbidden:
            embed.add_field(
                name="Модератор",
                value="Немає доступу до журналу аудиту",
                inline=False,
            )
        await self._store(
            guild.id,
            user_id=moderator_info.id if moderator_info else None,
            channel_id=channel.id,
            log_type="MESSAGE_BULK_DELETE",
            content={
                "channel_id": channel.id,
                "count": len(messages),
                "message_ids": [msg.id for msg in messages],
            },
        )
        ref_message = messages[0] if messages else None
        self._footer(
            embed,
            guild.me or guild.owner or guild,
            ref_message.id if ref_message else None,
        )
        await self._dispatch(guild, "message", embed)

    # -------------------- Member events --------------------

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        await self._store(
            member.guild.id,
            user_id=member.id,
            channel_id=None,
            log_type="MEMBER_JOIN",
            content={
                "created_at": member.created_at.isoformat(),
                "joined_at": (member.joined_at or datetime.utcnow()).isoformat(),
            },
        )
        embed = discord.Embed(
            title="Учасник приєднався",
            color=GREEN,
            timestamp=datetime.utcnow(),
        )
        embed.add_field(name="Акаунт створено", value=epoch_ts(member.created_at), inline=True)
        embed.add_field(
            name="Приєднався",
            value=epoch_ts(member.joined_at or datetime.utcnow()),
            inline=True,
        )
        embed.add_field(name="Користувач", value=member.mention, inline=False)
        self._footer(embed, member)
        await self._dispatch(member.guild, "member", embed)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        await self._store(
            member.guild.id,
            user_id=member.id,
            channel_id=None,
            log_type="MEMBER_LEAVE",
            content={
                "joined_at": member.joined_at.isoformat() if member.joined_at else None,
                "created_at": member.created_at.isoformat(),
            },
        )
        embed = discord.Embed(
            title="Учасник покинув сервер",
            color=RED,
            timestamp=datetime.utcnow(),
        )
        embed.add_field(
            name="Приєднався",
            value=epoch_ts(member.joined_at) if member.joined_at else "Невідомо",
            inline=True,
        )
        embed.add_field(name="Акаунт створено", value=epoch_ts(member.created_at), inline=True)
        embed.add_field(name="Користувач", value=str(member), inline=False)
        self._footer(embed, member)
        await self._dispatch(member.guild, "member", embed)

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        guild = after.guild
        changes = []
        payload: Dict[str, Dict] = {}
        if before.nick != after.nick:
            changes.append(("Прізвисько", before.nick or "Немає", after.nick or "Немає"))
            payload["nickname"] = {"before": before.nick, "after": after.nick}
        before_roles = set(before.roles)
        after_roles = set(after.roles)
        added = [role.mention for role in after_roles - before_roles if role != guild.default_role]
        removed = [role.mention for role in before_roles - after_roles if role != guild.default_role]
        if added:
            changes.append(("Додані ролі", ", ".join(added), ""))
            payload["roles_added"] = added
        if removed:
            changes.append(("Вилучені ролі", ", ".join(removed), ""))
            payload["roles_removed"] = removed
        if before.display_avatar.url != after.display_avatar.url:
            changes.append(
                (
                    "Аватар",
                    f"[До]({before.display_avatar.url})",
                    f"[Після]({after.display_avatar.url})",
                )
            )
            payload["avatar"] = {
                "before": before.display_avatar.url,
                "after": after.display_avatar.url,
            }
        if not changes:
            return
        embed = discord.Embed(
            title="Профіль учасника змінено",
            color=ORANGE,
            timestamp=datetime.utcnow(),
        )
        embed.add_field(name="Користувач", value=after.mention, inline=False)
        for title, before_val, after_val in changes:
            if after_val:
                embed.add_field(name=f"{title} (було)", value=before_val, inline=True)
                embed.add_field(name=f"{title} (стало)", value=after_val, inline=True)
            else:
                embed.add_field(name=title, value=before_val, inline=False)
        await self._store(
            guild.id,
            user_id=after.id,
            channel_id=None,
            log_type="MEMBER_UPDATE",
            content=payload,
        )
        self._footer(embed, after)
        await self._dispatch(guild, "member", embed)

    async def _log_banlike(
        self,
        guild: discord.Guild,
        user: discord.User,
        action: discord.AuditLogAction,
        title: str,
        color: discord.Color,
        log_type: str,
    ) -> None:
        embed = discord.Embed(
            title=title,
            color=color,
            timestamp=datetime.utcnow(),
        )
        embed.add_field(name="Користувач", value=str(user), inline=False)
        try:
            entry = await guild.audit_logs(limit=1, action=action).flatten()
            if entry:
                moderator = entry[0].user
                reason = entry[0].reason or "Причину не вказано"
                embed.add_field(
                    name="Модератор",
                    value=f"{moderator} ({moderator.id})",
                    inline=False,
                )
                embed.add_field(name="Причина", value=reason, inline=False)
                await self._store(
                    guild.id,
                    user_id=user.id,
                    channel_id=None,
                    log_type=log_type,
                    content={
                        "moderator_id": moderator.id,
                        "reason": reason,
                    },
                )
            else:
                await self._store(
                    guild.id,
                    user_id=user.id,
                    channel_id=None,
                    log_type=log_type,
                    content={},
                )
        except discord.Forbidden:
            embed.add_field(name="Журнал аудиту", value="Немає дозволу", inline=False)
            await self._store(
                guild.id,
                user_id=user.id,
                channel_id=None,
                log_type=log_type,
                content={"error": "forbidden"},
            )
        self._footer(embed, user)
        await self._dispatch(guild, "member", embed)

    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User) -> None:
        await self._log_banlike(
            guild, user, discord.AuditLogAction.ban, "Учасника заблоковано", RED, "MEMBER_BAN"
        )

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User) -> None:
        await self._log_banlike(
            guild, user, discord.AuditLogAction.unban, "Учасника розблоковано", GREEN, "MEMBER_UNBAN"
        )

    # -------------------- Channel & server structure --------------------

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
        await self._store(
            channel.guild.id,
            user_id=None,
            channel_id=getattr(channel, "id", None),
            log_type="CHANNEL_CREATE",
            content={"name": channel.name, "type": str(channel.type)},
        )
        embed = discord.Embed(
            title="Канал створено",
            description=f"{channel.mention} ({channel.id})",
            color=GREEN,
            timestamp=datetime.utcnow(),
        )
        self._footer(embed, channel.guild.me or channel.guild.owner or channel.guild, channel.id)
        await self._dispatch(channel.guild, "channel", embed)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        await self._store(
            channel.guild.id,
            user_id=None,
            channel_id=channel.id,
            log_type="CHANNEL_DELETE",
            content={"name": channel.name, "type": str(channel.type)},
        )
        embed = discord.Embed(
            title="Канал видалено",
            description=f"{channel.name} ({channel.id})",
            color=RED,
            timestamp=datetime.utcnow(),
        )
        self._footer(embed, channel.guild.me or channel.guild.owner or channel.guild, channel.id)
        await self._dispatch(channel.guild, "channel", embed)

    @commands.Cog.listener()
    async def on_guild_channel_update(
        self,
        before: discord.abc.GuildChannel,
        after: discord.abc.GuildChannel,
    ) -> None:
        embed = discord.Embed(
            title="Канал змінено",
            color=ORANGE,
            timestamp=datetime.utcnow(),
        )
        changes = []
        payload: Dict[str, Dict] = {}
        if before.name != after.name:
            changes.append(("Назва", before.name, after.name))
            payload["name"] = {"before": before.name, "after": after.name}
        if isinstance(before, discord.TextChannel) and isinstance(after, discord.TextChannel):
            if before.topic != after.topic:
                changes.append(("Тема", before.topic or "Немає", after.topic or "Немає"))
                payload["topic"] = {"before": before.topic, "after": after.topic}
        if before.position != after.position:
            changes.append(("Позиція", str(before.position), str(after.position)))
            payload["position"] = {"before": before.position, "after": after.position}
        if before.overwrites != after.overwrites:
            diff_lines = []
            before_over = before.overwrites
            after_over = after.overwrites
            keys = set(before_over.keys()) | set(after_over.keys())
            for target in keys:
                b = before_over.get(target)
                a = after_over.get(target)
                if b == a:
                    continue
                diff_lines.append(f"{target}: {b} → {a}")
            if diff_lines:
                embed.add_field(
                    name="Зміни прав",
                    value="\n".join(diff_lines)[:1000],
                    inline=False,
                )
                payload["overwrites"] = diff_lines
        if not changes and len(embed.fields) == 0:
            return
        for name, old, new in changes:
            embed.add_field(name=f"{name} (було)", value=old, inline=True)
            embed.add_field(name=f"{name} (стало)", value=new, inline=True)
        await self._store(
            after.guild.id,
            user_id=None,
            channel_id=after.id,
            log_type="CHANNEL_UPDATE",
            content=payload,
        )
        self._footer(embed, after.guild.me or after.guild.owner or after.guild, after.id)
        await self._dispatch(after.guild, "channel", embed)

    @commands.Cog.listener()
    async def on_guild_update(self, before: discord.Guild, after: discord.Guild) -> None:
        embed = discord.Embed(
            title="Сервер змінено",
            color=ORANGE,
            timestamp=datetime.utcnow(),
        )
        payload: Dict[str, Dict] = {}
        if before.name != after.name:
            embed.add_field(name="Назва (було)", value=before.name, inline=True)
            embed.add_field(name="Назва (стало)", value=after.name, inline=True)
            payload["name"] = {"before": before.name, "after": after.name}
        if before.icon != after.icon:
            embed.add_field(name="Іконка", value="Оновлено іконку", inline=False)
            payload["icon_changed"] = True
        if getattr(before, "region", None) != getattr(after, "region", None):
            embed.add_field(name="Регіон (було)", value=str(before.region), inline=True)
            embed.add_field(name="Регіон (стало)", value=str(after.region), inline=True)
            payload["region"] = {"before": str(before.region), "after": str(after.region)}
        if len(embed.fields) == 0:
            return
        await self._store(
            after.id,
            user_id=None,
            channel_id=None,
            log_type="GUILD_UPDATE",
            content=payload,
        )
        self._footer(embed, after.owner or after.me or after, after.id)
        await self._dispatch(after, "server", embed)

    # -------------------- Role events --------------------

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role) -> None:
        await self._store(
            role.guild.id,
            user_id=None,
            channel_id=None,
            log_type="ROLE_CREATE",
            content={"role_id": role.id, "name": role.name, "color": role.color.value},
        )
        embed = discord.Embed(
            title="Роль створено",
            color=GREEN,
            timestamp=datetime.utcnow(),
            description=f"{role.mention} ({role.id})",
        )
        self._footer(embed, role.guild.me or role.guild.owner or role.guild, role.id)
        await self._dispatch(role.guild, "role", embed)

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role) -> None:
        await self._store(
            role.guild.id,
            user_id=None,
            channel_id=None,
            log_type="ROLE_DELETE",
            content={"role_id": role.id, "name": role.name, "color": role.color.value},
        )
        embed = discord.Embed(
            title="Роль видалено",
            color=RED,
            timestamp=datetime.utcnow(),
            description=f"{role.name} ({role.id})",
        )
        self._footer(embed, role.guild.me or role.guild.owner or role.guild, role.id)
        await self._dispatch(role.guild, "role", embed)

    @commands.Cog.listener()
    async def on_guild_role_update(self, before: discord.Role, after: discord.Role) -> None:
        changes = []
        payload: Dict[str, Dict] = {}
        if before.name != after.name:
            changes.append(("Назва", before.name, after.name))
            payload["name"] = {"before": before.name, "after": after.name}
        if before.color != after.color:
            changes.append(("Колір", str(before.color), str(after.color)))
            payload["color"] = {"before": before.color.value, "after": after.color.value}
        if before.permissions != after.permissions:
            before_perms = {perm for perm, value in before.permissions if value}
            after_perms = {perm for perm, value in after.permissions if value}
            toggled_on = after_perms - before_perms
            toggled_off = before_perms - after_perms
            perm_lines = []
            if toggled_on:
                perm_lines.append(f"Увімкнено: {', '.join(sorted(toggled_on))}")
            if toggled_off:
                perm_lines.append(f"Вимкнено: {', '.join(sorted(toggled_off))}")
            changes.append(("Дозволи", "\n".join(perm_lines) or "Без змін", ""))
            payload["permissions"] = {
                "enabled": sorted(toggled_on),
                "disabled": sorted(toggled_off),
            }
        if not changes:
            return
        embed = discord.Embed(
            title="Роль змінено",
            color=ORANGE,
            timestamp=datetime.utcnow(),
            description=after.mention,
        )
        for name, old, new in changes:
            if new:
                embed.add_field(name=f"{name} (було)", value=old, inline=True)
                embed.add_field(name=f"{name} (стало)", value=new, inline=True)
            else:
                embed.add_field(name=name, value=old, inline=False)
        await self._store(
            after.guild.id,
            user_id=None,
            channel_id=None,
            log_type="ROLE_UPDATE",
            content=payload,
        )
        self._footer(embed, after.guild.me or after.guild.owner or after.guild, after.id)
        await self._dispatch(after.guild, "role", embed)

    # -------------------- Voice events --------------------

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        embed = discord.Embed(
            title="Голосова активність змінена",
            color=BLUE,
            timestamp=datetime.utcnow(),
            description=member.mention,
        )
        payload: Dict[str, Dict] = {}
        if before.channel != after.channel:
            embed.add_field(
                name="Канал",
                value=f"{before.channel.mention if before.channel else 'Немає'} → "
                f"{after.channel.mention if after.channel else 'Немає'}",
                inline=False,
            )
            payload["channel"] = {
                "before": before.channel.id if before.channel else None,
                "after": after.channel.id if after.channel else None,
            }
        if before.self_mute != after.self_mute:
            embed.add_field(
                name="Самомют",
                value=f"{before.self_mute} → {after.self_mute}",
                inline=True,
            )
            payload["self_mute"] = {"before": before.self_mute, "after": after.self_mute}
        if before.self_deaf != after.self_deaf:
            embed.add_field(
                name="Самоглухота",
                value=f"{before.self_deaf} → {after.self_deaf}",
                inline=True,
            )
            payload["self_deaf"] = {"before": before.self_deaf, "after": after.self_deaf}
        if before.mute != after.mute:
            embed.add_field(
                name="Серверний мют",
                value=f"{before.mute} → {after.mute}",
                inline=True,
            )
            payload["server_mute"] = {"before": before.mute, "after": after.mute}
        if before.deaf != after.deaf:
            embed.add_field(
                name="Серверна глухота",
                value=f"{before.deaf} → {after.deaf}",
                inline=True,
            )
            payload["server_deaf"] = {"before": before.deaf, "after": after.deaf}
        if before.self_stream != after.self_stream:
            embed.add_field(
                name="Стрім",
                value=f"{before.self_stream} → {after.self_stream}",
                inline=True,
            )
            payload["stream"] = {
                "before": before.self_stream,
                "after": after.self_stream,
            }
        if len(embed.fields) == 0:
            return
        await self._store(
            member.guild.id,
            user_id=member.id,
            channel_id=after.channel.id if after.channel else (before.channel.id if before.channel else None),
            log_type="VOICE_STATE",
            content=payload,
        )
        self._footer(embed, member)
        await self._dispatch(member.guild, "voice", embed)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(LoggerCog(bot))

