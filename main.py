import asyncio
import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import aiosqlite
import discord
from discord.ext import commands


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

DATABASE_PATH = Path("data/log_config.db")
DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

LOG_CATEGORIES = {
    "master",
    "message",
    "member",
    "channel",
    "role",
    "voice",
    "server",
}

LOG_TYPES = [
    "MESSAGE_EDIT",
    "MESSAGE_DELETE",
    "MESSAGE_BULK_DELETE",
    "MEMBER_JOIN",
    "MEMBER_LEAVE",
    "MEMBER_UPDATE",
    "MEMBER_BAN",
    "MEMBER_UNBAN",
    "CHANNEL_CREATE",
    "CHANNEL_DELETE",
    "CHANNEL_UPDATE",
    "GUILD_UPDATE",
    "ROLE_CREATE",
    "ROLE_DELETE",
    "ROLE_UPDATE",
    "VOICE_STATE",
]


class LogConfigRepository:
    """Async SQLite repository storing per-guild logging channel choices."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._conn: Optional[aiosqlite.Connection] = None

    async def connect(self) -> None:
        if self._conn:
            return
        self._conn = await aiosqlite.connect(self.db_path)
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS log_channels (
                guild_id INTEGER NOT NULL,
                category TEXT NOT NULL,
                channel_id INTEGER NOT NULL,
                PRIMARY KEY (guild_id, category)
            )
            """
        )
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                user_id INTEGER,
                channel_id INTEGER,
                log_type TEXT NOT NULL,
                content TEXT NOT NULL,
                timestamp TEXT NOT NULL
            )
            """
        )
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bot_permissions (
                guild_id INTEGER NOT NULL,
                target_id INTEGER NOT NULL,
                target_type TEXT NOT NULL CHECK(target_type IN ('user','role')),
                PRIMARY KEY (guild_id, target_id, target_type)
            )
            """
        )
        await self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS log_settings (
                guild_id INTEGER NOT NULL,
                category TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                PRIMARY KEY (guild_id, category)
            )
            """
        )
        await self._conn.commit()

    @property
    def conn(self) -> aiosqlite.Connection:
        if not self._conn:
            raise RuntimeError("Repository not initialized")
        return self._conn

    async def set_channel(self, guild_id: int, category: str, channel_id: int) -> None:
        if category not in LOG_CATEGORIES:
            raise ValueError(f"Unknown category '{category}'")
        await self.conn.execute(
            """
            INSERT INTO log_channels (guild_id, category, channel_id)
            VALUES (?, ?, ?)
            ON CONFLICT(guild_id, category)
            DO UPDATE SET channel_id=excluded.channel_id
            """,
            (guild_id, category, channel_id),
        )
        await self.conn.commit()

    async def clear_channel(self, guild_id: int, category: str) -> None:
        await self.conn.execute(
            "DELETE FROM log_channels WHERE guild_id=? AND category=?",
            (guild_id, category),
        )
        await self.conn.commit()

    async def get_channel_id(
        self, guild_id: int, category: str
    ) -> Optional[int]:
        async with self.conn.execute(
            "SELECT channel_id FROM log_channels WHERE guild_id=? AND category=?",
            (guild_id, category),
        ) as cursor:
            row = await cursor.fetchone()
            if row:
                return row[0]
            if category != "master":
                return await self.get_channel_id(guild_id, "master")
            return None

    async def get_all_for_guild(self, guild_id: int) -> Dict[str, int]:
        async with self.conn.execute(
            "SELECT category, channel_id FROM log_channels WHERE guild_id=?",
            (guild_id,),
        ) as cursor:
            rows = await cursor.fetchall()
        return {category: channel_id for category, channel_id in rows}

    async def log_event(
        self,
        *,
        guild_id: int,
        user_id: Optional[int],
        channel_id: Optional[int],
        log_type: str,
        content: Dict,
    ) -> None:
        payload = json.dumps(content, ensure_ascii=False)
        await self.conn.execute(
            """
            INSERT INTO logs (guild_id, user_id, channel_id, log_type, content, timestamp)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                guild_id,
                user_id,
                channel_id,
                log_type,
                payload,
                datetime.utcnow().isoformat(),
            ),
        )
        await self.conn.commit()

    async def fetch_logs(
        self,
        guild_id: int,
        *,
        limit: int = 25,
        user_id: Optional[int] = None,
        channel_id: Optional[int] = None,
        log_type: Optional[str] = None,
    ) -> List[Dict]:
        clauses = ["guild_id=?"]
        params: List = [guild_id]
        if user_id:
            clauses.append("user_id=?")
            params.append(user_id)
        if channel_id:
            clauses.append("channel_id=?")
            params.append(channel_id)
        if log_type:
            clauses.append("log_type=?")
            params.append(log_type)
        query = f"""
            SELECT id, guild_id, user_id, channel_id, log_type, content, timestamp
            FROM logs
            WHERE {' AND '.join(clauses)}
            ORDER BY id DESC
            LIMIT ?
        """
        params.append(limit)
        async with self.conn.execute(query, params) as cursor:
            rows = await cursor.fetchall()
        results = []
        for row in rows:
            results.append(
                {
                    "id": row[0],
                    "guild_id": row[1],
                    "user_id": row[2],
                    "channel_id": row[3],
                    "log_type": row[4],
                    "content": row[5],
                    "timestamp": row[6],
                }
            )
        return results

    async def add_permission(self, guild_id: int, target_id: int, target_type: str) -> None:
        await self.conn.execute(
            """
            INSERT INTO bot_permissions (guild_id, target_id, target_type)
            VALUES (?, ?, ?)
            ON CONFLICT(guild_id, target_id, target_type) DO NOTHING
            """,
            (guild_id, target_id, target_type),
        )
        await self.conn.commit()

    async def list_permissions(self, guild_id: int) -> Dict[str, List[int]]:
        async with self.conn.execute(
            "SELECT target_id, target_type FROM bot_permissions WHERE guild_id=?",
            (guild_id,),
        ) as cursor:
            rows = await cursor.fetchall()
        data: Dict[str, List[int]] = {"user": [], "role": []}
        for target_id, target_type in rows:
            data[target_type].append(target_id)
        return data

    async def has_access(self, guild_id: int, member: discord.Member) -> bool:
        permissions = await self.list_permissions(guild_id)
        if member.id in permissions["user"]:
            return True
        member_role_ids = {role.id for role in member.roles}
        if member_role_ids.intersection(set(permissions["role"])):
            return True
        return False

    async def set_category_enabled(
        self, guild_id: int, category: str, enabled: bool
    ) -> None:
        if category not in LOG_CATEGORIES:
            raise ValueError(f"Unknown category '{category}'")
        await self.conn.execute(
            """
            INSERT INTO log_settings (guild_id, category, enabled)
            VALUES (?, ?, ?)
            ON CONFLICT(guild_id, category)
            DO UPDATE SET enabled=excluded.enabled
            """,
            (guild_id, category, int(enabled)),
        )
        await self.conn.commit()

    async def is_category_enabled(self, guild_id: int, category: str) -> bool:
        async with self.conn.execute(
            "SELECT enabled FROM log_settings WHERE guild_id=? AND category=?",
            (guild_id, category),
        ) as cursor:
            row = await cursor.fetchone()
        if row is None:
            return True
        return bool(row[0])

    async def get_category_flags(self, guild_id: int) -> Dict[str, bool]:
        async with self.conn.execute(
            "SELECT category, enabled FROM log_settings WHERE guild_id=?",
            (guild_id,),
        ) as cursor:
            rows = await cursor.fetchall()
        return {category: bool(enabled) for category, enabled in rows}


class UltimateLoggerBot(commands.Bot):
    """Main bot instance with shared repository injected into cogs."""

    def __init__(self) -> None:
        intents = discord.Intents.all()
        super().__init__(
            command_prefix=commands.when_mentioned_or("!"),
            intents=intents,
            application_id=int(os.getenv("DISCORD_APP_ID", "0") or 0) or None,
        )
        self.config_repo = LogConfigRepository(DATABASE_PATH)

    async def setup_hook(self) -> None:
        await self.config_repo.connect()
        await self.load_extension("cogs.config")
        await self.load_extension("cogs.logger")
        await self.load_extension("cogs.manager")
        await self.load_extension("cogs.viewer")
        logging.info("Extensions loaded")

    async def close(self) -> None:
        await super().close()
        if self.config_repo._conn:
            await self.config_repo._conn.close()


async def main() -> None:
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise RuntimeError("DISCORD_TOKEN env var not set")
    bot = UltimateLoggerBot()

    @bot.command(name="sync")
    @commands.is_owner()
    async def sync_command(ctx: commands.Context) -> None:
        guild_id = int(os.getenv("LOGGER_SYNC_GUILD", "0"))
        if guild_id:
            guild = discord.Object(id=guild_id)
            synced = await bot.tree.sync(guild=guild)
            await ctx.send(
                f"Синхронізовано {len(synced)} команд для серверу {guild_id}."
            )
        else:
            synced = await bot.tree.sync()
            await ctx.send(f"Глобально синхронізовано {len(synced)} команд.")

    async with bot:
        await bot.start(token)


if __name__ == "__main__":
    asyncio.run(main())

