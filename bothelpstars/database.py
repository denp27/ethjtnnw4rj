# database.py
import asyncpg
import logging
from typing import Optional, List, Dict
from datetime import datetime

logger = logging.getLogger(__name__)


class Database:
    def __init__(self, dsn: str):
        self.dsn = dsn
        self.pool = None

    async def connect(self):
        """Подключение к базе данных"""
        self.pool = await asyncpg.create_pool(self.dsn, min_size=5, max_size=20)
        await self.create_tables()

    async def create_tables(self):
        """Создание таблиц"""
        async with self.pool.acquire() as conn:
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id BIGINT PRIMARY KEY,
                    username TEXT,
                    full_name TEXT,
                    created_at TIMESTAMP DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS tickets (
                    id SERIAL PRIMARY KEY,
                    user_id BIGINT REFERENCES users(id),
                    message_text TEXT,
                    status TEXT DEFAULT 'open',
                    created_at TIMESTAMP DEFAULT NOW(),
                    updated_at TIMESTAMP DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id SERIAL PRIMARY KEY,
                    ticket_id INTEGER REFERENCES tickets(id),
                    from_user TEXT,
                    text TEXT,
                    is_admin BOOLEAN DEFAULT FALSE,
                    created_at TIMESTAMP DEFAULT NOW()
                );

                CREATE INDEX IF NOT EXISTS idx_tickets_user_id ON tickets(user_id);
                CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status);
                CREATE INDEX IF NOT EXISTS idx_messages_ticket_id ON messages(ticket_id);
            """)

    async def add_user(self, user_id: int, username: str, full_name: str):
        """Добавление пользователя"""
        async with self.pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO users (id, username, full_name)
                VALUES ($1, $2, $3)
                ON CONFLICT (id) DO UPDATE
                SET username = EXCLUDED.username,
                    full_name = EXCLUDED.full_name
            """, user_id, username, full_name)

    async def create_ticket(self, user_id: int, message_text: str) -> int:
        """Создание тикета"""
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                ticket_id = await conn.fetchval("""
                    INSERT INTO tickets (user_id, message_text)
                    VALUES ($1, $2)
                    RETURNING id
                """, user_id, message_text)

                await conn.execute("""
                    INSERT INTO messages (ticket_id, from_user, text)
                    VALUES ($1, $2, $3)
                """, ticket_id, "Пользователь", message_text)

                return ticket_id

    async def add_message(self, ticket_id: int, from_user: str, text: str, is_admin: bool = False):
        """Добавление сообщения в тикет"""
        async with self.pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO messages (ticket_id, from_user, text, is_admin)
                VALUES ($1, $2, $3, $4)
            """, ticket_id, from_user, text, is_admin)

            await conn.execute("""
                UPDATE tickets SET updated_at = NOW()
                WHERE id = $1
            """, ticket_id)

    async def get_open_tickets(self) -> List[Dict]:
        """Получение открытых тикетов"""
        async with self.pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT t.*, u.full_name, u.username
                FROM tickets t
                JOIN users u ON t.user_id = u.id
                WHERE t.status = 'open'
                ORDER BY t.created_at DESC
            """)
            return [dict(row) for row in rows]

    async def get_ticket_messages(self, ticket_id: int) -> List[Dict]:
        """Получение сообщений тикета"""
        async with self.pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT * FROM messages
                WHERE ticket_id = $1
                ORDER BY created_at ASC
            """, ticket_id)
            return [dict(row) for row in rows]

    async def close_ticket(self, ticket_id: int):
        """Закрытие тикета"""
        async with self.pool.acquire() as conn:
            await conn.execute("""
                UPDATE tickets
                SET status = 'closed', updated_at = NOW()
                WHERE id = $1
            """, ticket_id)

    async def get_stats(self) -> Dict:
        """Получение статистики"""
        async with self.pool.acquire() as conn:
            total_users = await conn.fetchval("SELECT COUNT(*) FROM users")
            total_tickets = await conn.fetchval("SELECT COUNT(*) FROM tickets")
            open_tickets = await conn.fetchval("SELECT COUNT(*) FROM tickets WHERE status = 'open'")

            return {
                'total_users': total_users,
                'total_tickets': total_tickets,
                'open_tickets': open_tickets,
                'closed_tickets': total_tickets - open_tickets
            }