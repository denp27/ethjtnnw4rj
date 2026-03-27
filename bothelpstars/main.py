import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from datetime import datetime
import json
import os

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Конфигурация
BOT_TOKEN = "8523294194:AAHdaPvOfR-SrdLapFn6PqwxJ9T6B5OKm18"  # Замените на ваш токен
ADMIN_IDS = [6050702990, 8429942952]  # ID администраторов

# Инициализация бота
bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# Хранилище активных диалогов
active_dialogs = {}

# Файл для сохранения данных
DATA_FILE = "support_data.json"


# Состояния FSM
class SupportStates(StatesGroup):
    waiting_for_admin_reply = State()
    waiting_for_user_message = State()


# Класс для управления данными
class SupportData:
    def __init__(self, filename=DATA_FILE):
        self.filename = filename
        self.load_data()

    def load_data(self):
        """Загрузка данных из файла"""
        if os.path.exists(self.filename):
            try:
                with open(self.filename, 'r', encoding='utf-8') as f:
                    self.data = json.load(f)
            except:
                self.data = {'users': {}, 'tickets': {}}
        else:
            self.data = {'users': {}, 'tickets': {}}

    def save_data(self):
        """Сохранение данных в файл"""
        with open(self.filename, 'w', encoding='utf-8') as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def add_user(self, user_id, username, full_name):
        """Добавление пользователя"""
        user_id_str = str(user_id)
        if user_id_str not in self.data['users']:
            self.data['users'][user_id_str] = {
                'id': user_id,
                'username': username,
                'full_name': full_name,
                'first_contact': datetime.now().isoformat(),
                'tickets': []
            }
            self.save_data()

    def add_ticket(self, user_id, message_id, text):
        """Создание нового обращения"""
        ticket_id = f"T{int(datetime.now().timestamp())}"
        ticket = {
            'id': ticket_id,
            'user_id': user_id,
            'message_id': message_id,
            'text': text,
            'status': 'open',
            'created_at': datetime.now().isoformat(),
            'messages': []
        }
        self.data['tickets'][ticket_id] = ticket
        self.data['users'][str(user_id)]['tickets'].append(ticket_id)
        self.save_data()
        return ticket_id

    def add_message(self, ticket_id, from_user, text, is_admin=False):
        """Добавление сообщения в тикет"""
        if ticket_id in self.data['tickets']:
            message = {
                'from': from_user,
                'text': text,
                'is_admin': is_admin,
                'timestamp': datetime.now().isoformat()
            }
            self.data['tickets'][ticket_id]['messages'].append(message)
            self.save_data()

    def get_ticket(self, ticket_id):
        """Получение тикета по ID"""
        return self.data['tickets'].get(ticket_id)

    def get_user_tickets(self, user_id):
        """Получение всех тикетов пользователя"""
        tickets = []
        for ticket_id, ticket in self.data['tickets'].items():
            if ticket['user_id'] == user_id:
                tickets.append(ticket)
        return tickets

    def get_all_open_tickets(self):
        """Получение всех открытых тикетов"""
        return {tid: ticket for tid, ticket in self.data['tickets'].items() if ticket['status'] == 'open'}

    def close_ticket(self, ticket_id):
        """Закрытие тикета"""
        if ticket_id in self.data['tickets']:
            self.data['tickets'][ticket_id]['status'] = 'closed'
            self.save_data()


# Инициализация хранилища данных
support_data = SupportData()


# Клавиатуры
def get_main_keyboard():
    """Главная клавиатура пользователя"""
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📝 Создать обращение")],
            [KeyboardButton(text="📋 Мои обращения")],
            [KeyboardButton(text="❓ Помощь")]
        ],
        resize_keyboard=True
    )
    return keyboard


def get_admin_keyboard():
    """Клавиатура администратора"""
    keyboard = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📋 Открытые обращения")],
            [KeyboardButton(text="📊 Статистика")],
            [KeyboardButton(text="📢 Рассылка")]
        ],
        resize_keyboard=True
    )
    return keyboard


def get_ticket_actions_keyboard(ticket_id):
    """Клавиатура действий с обращением"""
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💬 Ответить", callback_data=f"reply_{ticket_id}")],
            [InlineKeyboardButton(text="✅ Закрыть обращение", callback_data=f"close_{ticket_id}")],
            [InlineKeyboardButton(text="📋 История", callback_data=f"history_{ticket_id}")]
        ]
    )
    return keyboard


def get_back_keyboard():
    """Клавиатура возврата"""
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="back")]
        ]
    )
    return keyboard


# Обработчики команд
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    """Обработка команды /start"""
    user = message.from_user

    # Добавляем пользователя в базу
    support_data.add_user(user.id, user.username, user.full_name)

    welcome_text = (
        f"👋 Добро пожаловать в службу поддержки, {user.first_name}!\n\n"
        f"Здесь вы можете:\n"
        f"• Создать обращение в поддержку\n"
        f"• Просмотреть историю обращений\n"
        f"• Получить помощь\n\n"
        f"Выберите действие на клавиатуре ниже 👇"
    )

    if user.id in ADMIN_IDS:
        await message.answer(welcome_text, reply_markup=get_admin_keyboard())
    else:
        await message.answer(welcome_text, reply_markup=get_main_keyboard())


@dp.message(F.text == "📝 Создать обращение")
async def create_ticket(message: types.Message, state: FSMContext):
    """Создание нового обращения"""
    await state.set_state(SupportStates.waiting_for_user_message)
    await message.answer(
        "✍️ Напишите ваше обращение подробно.\n"
        "Мы постараемся ответить вам как можно скорее.\n\n"
        "Для отмены введите /cancel",
        reply_markup=get_back_keyboard()
    )


@dp.message(SupportStates.waiting_for_user_message)
async def process_user_message(message: types.Message, state: FSMContext):
    """Обработка сообщения пользователя"""
    if message.text == "/cancel":
        await state.clear()
        await message.answer("❌ Создание обращения отменено", reply_markup=get_main_keyboard())
        return

    # Сохраняем сообщение в тикет
    sent_message = await message.forward(chat_id=message.chat.id)

    # Создаем тикет
    ticket_id = support_data.add_ticket(
        user_id=message.from_user.id,
        message_id=sent_message.message_id,
        text=message.text
    )

    # Добавляем сообщение в тикет
    support_data.add_message(ticket_id, message.from_user.full_name, message.text)

    await state.clear()

    # Уведомляем пользователя
    await message.answer(
        f"✅ Обращение #{ticket_id} создано!\n\n"
        f"Наш специалист свяжется с вами в ближайшее время.\n"
        f"Вы можете отслеживать статус обращения в разделе «Мои обращения».",
        reply_markup=get_main_keyboard()
    )

    # Уведомляем администраторов
    for admin_id in ADMIN_IDS:
        try:
            admin_text = (
                f"🆕 Новое обращение!\n\n"
                f"📝 ID: {ticket_id}\n"
                f"👤 Пользователь: {message.from_user.full_name} (@{message.from_user.username})\n"
                f"💬 Сообщение: {message.text[:200]}..."
            )

            await bot.send_message(
                admin_id,
                admin_text,
                reply_markup=get_ticket_actions_keyboard(ticket_id)
            )
        except Exception as e:
            logger.error(f"Не удалось уведомить админа {admin_id}: {e}")


@dp.message(F.text == "📋 Мои обращения")
async def my_tickets(message: types.Message):
    """Просмотр обращений пользователя"""
    tickets = support_data.get_user_tickets(message.from_user.id)

    if not tickets:
        await message.answer("📭 У вас нет обращений в поддержку.")
        return

    text = "📋 Ваши обращения:\n\n"
    for ticket in tickets:
        status_emoji = "🟢" if ticket['status'] == 'open' else "🔴"
        created = datetime.fromisoformat(ticket['created_at']).strftime("%d.%m.%Y %H:%M")
        text += f"{status_emoji} #{ticket['id']} - {created}\n"
        text += f"   Статус: {'Открыто' if ticket['status'] == 'open' else 'Закрыто'}\n"
        text += f"   Сообщений: {len(ticket['messages'])}\n\n"

    await message.answer(text)


@dp.message(F.text == "📋 Открытые обращения")
async def open_tickets_admin(message: types.Message):
    """Просмотр открытых обращений (админ)"""
    if message.from_user.id not in ADMIN_IDS:
        await message.answer("⛔ Доступ запрещен")
        return

    tickets = support_data.get_all_open_tickets()

    if not tickets:
        await message.answer("📭 Нет открытых обращений.")
        return

    text = "📋 Открытые обращения:\n\n"
    for ticket_id, ticket in tickets.items():
        user = support_data.data['users'].get(str(ticket['user_id']), {})
        created = datetime.fromisoformat(ticket['created_at']).strftime("%d.%m.%Y %H:%M")
        text += (
            f"#{ticket_id}\n"
            f"👤 {user.get('full_name', 'Неизвестно')}\n"
            f"📅 {created}\n"
            f"💬 {ticket['text'][:100]}...\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
        )

    # Добавляем кнопки для выбора тикета
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"#{tid[:10]}", callback_data=f"select_{tid}")]
            for tid in list(tickets.keys())[:10]  # Ограничиваем 10 кнопками
        ]
    )

    await message.answer(text[:4000], reply_markup=keyboard)


@dp.callback_query(F.data.startswith("reply_"))
async def reply_to_ticket(callback: types.CallbackQuery, state: FSMContext):
    """Ответ на обращение"""
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("⛔ Доступ запрещен", show_alert=True)
        return

    ticket_id = callback.data.split("_")[1]
    ticket = support_data.get_ticket(ticket_id)

    if not ticket:
        await callback.answer("❌ Обращение не найдено", show_alert=True)
        return

    await state.update_data(ticket_id=ticket_id)
    await state.set_state(SupportStates.waiting_for_admin_reply)

    await callback.message.answer(
        f"✍️ Введите ответ для пользователя {ticket['user_id']}\n\n"
        f"Оригинальное сообщение:\n{ticket['text'][:300]}...\n\n"
        f"Для отмены введите /cancel",
        reply_markup=get_back_keyboard()
    )
    await callback.answer()


@dp.message(SupportStates.waiting_for_admin_reply)
async def process_admin_reply(message: types.Message, state: FSMContext):
    """Обработка ответа администратора"""
    if message.from_user.id not in ADMIN_IDS:
        return

    if message.text == "/cancel":
        await state.clear()
        await message.answer("❌ Отправка ответа отменена", reply_markup=get_admin_keyboard())
        return

    data = await state.get_data()
    ticket_id = data.get('ticket_id')
    ticket = support_data.get_ticket(ticket_id)

    if not ticket:
        await message.answer("❌ Обращение не найдено")
        await state.clear()
        return

    # Отправляем ответ пользователю
    try:
        reply_text = (
            f"💬 Ответ от службы поддержки\n\n"
            f"{message.text}\n\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"Вы можете ответить на это сообщение, и мы продолжим диалог."
        )

        await bot.send_message(ticket['user_id'], reply_text)

        # Сохраняем ответ в тикет
        support_data.add_message(ticket_id, "Администратор", message.text, is_admin=True)

        await message.answer(f"✅ Ответ отправлен пользователю в обращении #{ticket_id}")

        # Обновляем клавиатуру для администратора
        await message.answer(
            "Выберите следующее действие:",
            reply_markup=get_admin_keyboard()
        )

    except Exception as e:
        await message.answer(f"❌ Ошибка при отправке: {e}")
        logger.error(f"Error sending reply: {e}")

    await state.clear()


@dp.callback_query(F.data.startswith("close_"))
async def close_ticket(callback: types.CallbackQuery):
    """Закрытие обращения"""
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("⛔ Доступ запрещен", show_alert=True)
        return

    ticket_id = callback.data.split("_")[1]
    ticket = support_data.get_ticket(ticket_id)

    if not ticket:
        await callback.answer("❌ Обращение не найдено", show_alert=True)
        return

    support_data.close_ticket(ticket_id)

    # Уведомляем пользователя
    try:
        await bot.send_message(
            ticket['user_id'],
            f"✅ Ваше обращение #{ticket_id} закрыто.\n"
            f"Спасибо, что обратились в нашу службу поддержки!"
        )
    except Exception as e:
        logger.error(f"Error notifying user: {e}")

    await callback.message.edit_text(
        f"✅ Обращение #{ticket_id} закрыто",
        reply_markup=None
    )
    await callback.answer("Обращение закрыто")


@dp.callback_query(F.data.startswith("history_"))
async def ticket_history(callback: types.CallbackQuery):
    """История переписки"""
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("⛔ Доступ запрещен", show_alert=True)
        return

    ticket_id = callback.data.split("_")[1]
    ticket = support_data.get_ticket(ticket_id)

    if not ticket:
        await callback.answer("❌ Обращение не найдено", show_alert=True)
        return

    text = f"📜 История обращения #{ticket_id}\n\n"
    text += f"📅 Создано: {datetime.fromisoformat(ticket['created_at']).strftime('%d.%m.%Y %H:%M')}\n"
    text += f"👤 Пользователь: {ticket['user_id']}\n"
    text += f"📝 Сообщений: {len(ticket['messages'])}\n"
    text += f"━━━━━━━━━━━━━━━━━━━━━\n\n"

    for msg in ticket['messages']:
        role = "👨‍💼 Админ" if msg['is_admin'] else "👤 Пользователь"
        time = datetime.fromisoformat(msg['timestamp']).strftime("%H:%M %d.%m")
        text += f"[{time}] {role}: {msg['text'][:150]}\n\n"

    # Разбиваем длинные сообщения
    if len(text) > 4000:
        text = text[:4000] + "\n... (сообщение обрезано)"

    await callback.message.answer(text)
    await callback.answer()


@dp.message(F.text == "📊 Статистика")
async def show_stats(message: types.Message):
    """Показ статистики (админ)"""
    if message.from_user.id not in ADMIN_IDS:
        return

    total_users = len(support_data.data['users'])
    total_tickets = len(support_data.data['tickets'])
    open_tickets = len(support_data.get_all_open_tickets())

    stats_text = (
        f"📊 Статистика поддержки\n\n"
        f"👥 Всего пользователей: {total_users}\n"
        f"📋 Всего обращений: {total_tickets}\n"
        f"🟢 Открытых обращений: {open_tickets}\n"
        f"🔴 Закрытых обращений: {total_tickets - open_tickets}\n"
    )

    await message.answer(stats_text)


@dp.message(F.text == "📢 Рассылка")
async def broadcast_menu(message: types.Message, state: FSMContext):
    """Меню рассылки (админ)"""
    if message.from_user.id not in ADMIN_IDS:
        return

    await state.set_state(SupportStates.waiting_for_admin_reply)
    await state.update_data(broadcast_mode=True)

    await message.answer(
        "📢 Введите текст для рассылки всем пользователям.\n\n"
        "Для отмены введите /cancel",
        reply_markup=get_back_keyboard()
    )


@dp.message(F.text == "❓ Помощь")
async def help_command(message: types.Message):
    """Команда помощи"""
    help_text = (
        "❓ Помощь\n\n"
        "📝 Создать обращение - отправить сообщение в поддержку\n"
        "📋 Мои обращения - просмотреть историю обращений\n"
        "❓ Помощь - показать это сообщение\n\n"
        "Служба поддержки работает 24/7.\n"
        "Среднее время ответа: до 30 минут."
    )
    await message.answer(help_text)


@dp.callback_query(F.data == "back")
async def back_to_menu(callback: types.CallbackQuery, state: FSMContext):
    """Возврат в главное меню"""
    await state.clear()

    if callback.from_user.id in ADMIN_IDS:
        await callback.message.edit_text(
            "🔙 Возврат в главное меню",
            reply_markup=None
        )
        await callback.message.answer(
            "Главное меню администратора:",
            reply_markup=get_admin_keyboard()
        )
    else:
        await callback.message.edit_text(
            "🔙 Возврат в главное меню",
            reply_markup=None
        )
        await callback.message.answer(
            "Главное меню:",
            reply_markup=get_main_keyboard()
        )
    await callback.answer()


@dp.message(Command("cancel"))
async def cancel_command(message: types.Message, state: FSMContext):
    """Отмена текущего действия"""
    await state.clear()
    await message.answer(
        "❌ Действие отменено",
        reply_markup=get_main_keyboard() if message.from_user.id not in ADMIN_IDS else get_admin_keyboard()
    )


# Обработка обычных сообщений (для ответов пользователей в активных диалогах)
@dp.message(F.text)
async def handle_user_reply(message: types.Message, state: FSMContext):
    """Обработка ответов пользователя в существующем диалоге"""
    if await state.get_state():
        return  # Уже обрабатывается в других хендлерах

    # Проверяем, есть ли открытые тикеты у пользователя
    tickets = support_data.get_user_tickets(message.from_user.id)
    open_tickets = [t for t in tickets if t['status'] == 'open']

    if open_tickets:
        # Добавляем сообщение в самый новый открытый тикет
        latest_ticket = open_tickets[-1]
        support_data.add_message(latest_ticket['id'], message.from_user.full_name, message.text)

        # Уведомляем администраторов
        for admin_id in ADMIN_IDS:
            try:
                admin_text = (
                    f"💬 Новое сообщение в обращении #{latest_ticket['id']}\n\n"
                    f"👤 {message.from_user.full_name}: {message.text[:200]}..."
                )
                await bot.send_message(
                    admin_id,
                    admin_text,
                    reply_markup=get_ticket_actions_keyboard(latest_ticket['id'])
                )
            except Exception as e:
                logger.error(f"Error notifying admin: {e}")

        await message.answer("✅ Ваше сообщение отправлено в поддержку!")


# Запуск бота
async def main():
    logger.info("Starting support bot...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())