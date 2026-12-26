import os
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
import telebot
from telebot import types


API_URL = os.getenv("API_URL", "http://backend:8000").rstrip("/")
BOT_API_SECRET = os.getenv("BOT_API_SECRET", "change-this-bot-secret")
TELEGRAM_BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TIMEZONE = os.getenv("TIMEZONE", "Europe/Moscow")

bot = telebot.TeleBot(TELEGRAM_BOT_TOKEN)
access_tokens = {}
waiting_for_habit_name = {}
waiting_for_habit_time = {}
waiting_for_edit_name = {}
waiting_for_edit_time = {}
waiting_for_notification_time = {}
waiting_for_completion_goal = {}


def build_authorization_headers(
    telegram_id: int,
) -> dict:
    token = access_tokens.get(telegram_id)
    if token is None:
        raise RuntimeError("The user is not authenticated")
    return {"Authorization": f"Bearer {token}"}


def login_telegram_user(message: telebot.types.Message) -> bool:
    telegram_id = message.from_user.id
    username = message.from_user.username
    response = requests.post(
        f"{API_URL}/auth/telegram",
        json={
            "telegram_id": telegram_id,
            "telegram_username": username,
        },
        headers={"X-Bot-Secret": BOT_API_SECRET},
        timeout=10,
    )
    if response.status_code != 200:
        bot.send_message(
            telegram_id,
            "Не удалось авторизоваться "
            "в сервисе.",
        )
        return False
    access_tokens[telegram_id] = response.json()["access_token"]
    return True


def build_main_keyboard() -> types.ReplyKeyboardMarkup:
    keyboard = types.ReplyKeyboardMarkup(
        resize_keyboard=True,
        row_width=2,
    )
    keyboard.add(
        types.KeyboardButton("Мои привычки"),
        types.KeyboardButton("Добавить привычку"),
        types.KeyboardButton("Трекинг на сегодня"),
        types.KeyboardButton("Настроить напоминание"),
        types.KeyboardButton("Цель выполнения"),
    )
    return keyboard


def format_completed_days(completion_count: int) -> str:
    if completion_count % 10 == 1 and completion_count % 100 != 11:
        day_word = "день"
    elif (
        2 <= completion_count % 10 <= 4
        and completion_count % 100 not in (12, 13, 14)
    ):
        day_word = "дня"
    else:
        day_word = "дней"
    return f"Выполняется: {completion_count} {day_word}"


def build_bot_description() -> str:
    return (
        "Я — бот для трекинга привычек.\n\n"
        "Что я умею:\n"
        "• создавать привычки "
        "с временем выполнения;\n"
        "• показывать и редактировать "
        "список привычек;\n"
        "• удалять привычки;\n"
        "• отмечать привычку выполненной "
        "или невыполненной;\n"
        "• присылать напоминания "
        "в заданное для привычки время;\n"
        "• использовать общее время "
        "для привычек без расписания.\n\n"
        "• переносить невыполненные привычки "
        "на следующий день;\n"
        "• настраивать цель из выполнений "
        "(по умолчанию 21).\n\n"
        "Выберите действие на клавиатуре ниже."
    )


@bot.message_handler(commands=["start"])
def handle_start(message: telebot.types.Message) -> None:
    if login_telegram_user(message):
        display_name = (
            message.from_user.first_name
            or message.from_user.username
            or "друг"
        )
        bot.send_message(
            message.chat.id,
            f"Привет, {display_name}!\n\n"
            f"{build_bot_description()}",
            reply_markup=build_main_keyboard(),
        )


@bot.message_handler(commands=["help"])
def handle_help(message: telebot.types.Message) -> None:
    if login_telegram_user(message):
        bot.send_message(
            message.chat.id,
            build_bot_description(),
            reply_markup=build_main_keyboard(),
        )


@bot.message_handler(commands=["goal"])
@bot.message_handler(
    func=lambda message: message.text == "Цель выполнения"
)
def handle_completion_goal(
    message: telebot.types.Message,
) -> None:
    telegram_id = message.from_user.id
    if (
        telegram_id not in access_tokens
        and not login_telegram_user(message)
    ):
        return
    waiting_for_completion_goal[telegram_id] = True
    bot.send_message(
        telegram_id,
        "Введите число выполнений "
        "для завершения "
        "привычки, например 21:",
    )


@bot.message_handler(
    func=lambda message: (
        message.from_user.id in waiting_for_completion_goal
    )
)
def receive_completion_goal(
    message: telebot.types.Message,
) -> None:
    telegram_id = message.from_user.id
    waiting_for_completion_goal.pop(telegram_id, None)
    if not message.text.strip().isdigit():
        bot.send_message(
            telegram_id,
            "Введите целое число от 1 до 365.",
        )
        return
    completion_goal = int(message.text.strip())
    if not 1 <= completion_goal <= 365:
        bot.send_message(
            telegram_id,
            "Введите целое число от 1 до 365.",
        )
        return
    response = requests.put(
        f"{API_URL}/habits/completion-goal",
        json={"completion_goal": completion_goal},
        headers=build_authorization_headers(telegram_id),
        timeout=10,
    )
    if response.status_code == 200:
        bot.send_message(
            telegram_id,
            f"Цель выполнения установлена: "
            f"{completion_goal} раз.",
            reply_markup=build_main_keyboard(),
        )
    else:
        bot.send_message(
            telegram_id,
            "Не удалось сохранить "
            "цель выполнения.",
            reply_markup=build_main_keyboard(),
        )


@bot.message_handler(
    func=lambda message: message.text == "Мои привычки"
)
@bot.message_handler(commands=["habits"])
def handle_list_habits(message: telebot.types.Message) -> None:
    telegram_id = message.from_user.id
    if telegram_id not in access_tokens and not login_telegram_user(message):
        return
    response = requests.get(
        f"{API_URL}/habits",
        headers=build_authorization_headers(telegram_id),
        timeout=10,
    )
    if response.status_code != 200:
        bot.send_message(
            telegram_id,
            "Не удалось получить "
            "список привычек.",
        )
        return
    habits = response.json()
    if not habits:
        bot.send_message(
            telegram_id,
            "У вас пока нет активных привычек.",
        )
        return
    for habit in habits:
        scheduled_time = habit["scheduled_time"]
        time_description = (
            f"\nВремя: {scheduled_time}"
            if scheduled_time
            else ""
        )
        keyboard = types.InlineKeyboardMarkup()
        keyboard.add(
            types.InlineKeyboardButton(
                text="Изменить",
                callback_data=f"edit:{habit['id']}",
            ),
            types.InlineKeyboardButton(
                text="Удалить",
                callback_data=f"delete:{habit['id']}",
            ),
        )
        bot.send_message(
            telegram_id,
            f"{habit['name']}"
            f"{time_description}"
            f"\nВыполнено: {habit['completion_count']}",
            reply_markup=keyboard,
        )


@bot.message_handler(
    func=lambda message: message.text == "Добавить привычку"
)
@bot.message_handler(commands=["add"])
def handle_add_habit(message: telebot.types.Message) -> None:
    telegram_id = message.from_user.id
    if telegram_id not in access_tokens and not login_telegram_user(message):
        return
    waiting_for_habit_name[telegram_id] = True
    bot.send_message(
        telegram_id,
        "Введите название привычки:",
    )


@bot.message_handler(
    func=lambda message: message.text == "Трекинг на сегодня"
)
@bot.message_handler(commands=["today"])
def handle_today_tracking(message: telebot.types.Message) -> None:
    telegram_id = message.from_user.id
    if telegram_id not in access_tokens and not login_telegram_user(message):
        return
    response = requests.get(
        f"{API_URL}/tracking/today",
        headers=build_authorization_headers(telegram_id),
        timeout=10,
    )
    if response.status_code != 200:
        bot.send_message(
            telegram_id,
            "Не удалось загрузить трекинг.",
        )
        return
    records = response.json()
    if not records:
        bot.send_message(
            telegram_id,
            "На сегодня привычек нет.",
        )
        return
    for record in records:
        habit_response = requests.get(
            f"{API_URL}/habits/{record['habit_id']}",
            headers=build_authorization_headers(telegram_id),
            timeout=10,
        )
        if habit_response.status_code != 200:
            continue
        habit = habit_response.json()
        status_text = {
            "pending": "ожидает",
            "completed": "выполнено",
            "missed": "не выполнено",
        }[record["status"]]
        keyboard = types.InlineKeyboardMarkup(row_width=2)
        keyboard.add(
            types.InlineKeyboardButton(
                text="Выполнил",
                callback_data=f"complete:{habit['id']}",
            ),
            types.InlineKeyboardButton(
                text="Не выполнил",
                callback_data=f"miss:{habit['id']}",
            ),
        )
        bot.send_message(
            telegram_id,
            f"{habit['name']} — {status_text}\n"
            f"{format_completed_days(habit['completion_count'])}",
            reply_markup=keyboard,
        )


@bot.message_handler(commands=["notify"])
def handle_notification_settings(message: telebot.types.Message) -> None:
    telegram_id = message.from_user.id
    command_parts = message.text.split(maxsplit=1)
    if len(command_parts) != 2:
        bot.send_message(
            telegram_id,
            "Использование: /notify HH:MM",
        )
        return
    if telegram_id not in access_tokens and not login_telegram_user(message):
        return
    time_text = command_parts[1].strip()
    time_parts = time_text.split(":")
    if (
        len(time_parts) != 2
        or not all(part.isdigit() for part in time_parts)
        or not (0 <= int(time_parts[0]) <= 23)
        or not (0 <= int(time_parts[1]) <= 59)
    ):
        bot.send_message(
            telegram_id,
            "Неверный формат времени.",
        )
        return
    normalized_time = (
        f"{int(time_parts[0]):02d}:{int(time_parts[1]):02d}"
    )
    response = requests.put(
        f"{API_URL}/notifications/settings",
        json={"notification_time": normalized_time},
        headers=build_authorization_headers(telegram_id),
        timeout=10,
    )
    if response.status_code == 200:
        bot.send_message(
            telegram_id,
            "Время напоминания установлено: "
            f"{normalized_time}",
        )
    else:
        bot.send_message(
            telegram_id,
            "Не удалось сохранить "
            "время напоминания.",
        )


@bot.message_handler(
    func=lambda message: (
        message.text == "Настроить напоминание"
    )
)
def handle_notification_button(
    message: telebot.types.Message,
) -> None:
    telegram_id = message.from_user.id
    if (
        telegram_id not in access_tokens
        and not login_telegram_user(message)
    ):
        return
    waiting_for_notification_time[telegram_id] = True
    bot.send_message(
        telegram_id,
        "Введите время напоминания "
        "в формате HH:MM:",
    )


@bot.message_handler(
    func=lambda message: (
        message.from_user.id in waiting_for_notification_time
    )
)
def receive_notification_time(
    message: telebot.types.Message,
) -> None:
    telegram_id = message.from_user.id
    waiting_for_notification_time.pop(telegram_id, None)
    time_text = message.text.strip()
    time_parts = time_text.split(":")
    if (
        len(time_parts) != 2
        or not all(part.isdigit() for part in time_parts)
        or not (0 <= int(time_parts[0]) <= 23)
        or not (0 <= int(time_parts[1]) <= 59)
    ):
        bot.send_message(
            telegram_id,
            "Неверный формат времени. "
            "Введите время как HH:MM.",
        )
        return
    normalized_time = (
        f"{int(time_parts[0]):02d}:{int(time_parts[1]):02d}"
    )
    response = requests.put(
        f"{API_URL}/notifications/settings",
        json={"notification_time": normalized_time},
        headers=build_authorization_headers(telegram_id),
        timeout=10,
    )
    if response.status_code == 200:
        bot.send_message(
            telegram_id,
            "Время напоминания установлено: "
            f"{normalized_time}",
            reply_markup=build_main_keyboard(),
        )
    else:
        bot.send_message(
            telegram_id,
            "Не удалось сохранить "
            "время напоминания.",
            reply_markup=build_main_keyboard(),
        )


@bot.message_handler(
    func=lambda message: (
        message.from_user.id in waiting_for_habit_name
    )
)
def receive_habit_name(message: telebot.types.Message) -> None:
    telegram_id = message.from_user.id
    name = message.text.strip()
    if not name or len(name) > 200:
        bot.send_message(
            telegram_id,
            "Название должно содержать "
            "от 1 до 200 символов.",
        )
        return
    waiting_for_habit_name.pop(telegram_id, None)
    waiting_for_habit_time[telegram_id] = name
    bot.send_message(
        telegram_id,
        "Введите время напоминания "
        "в формате HH:MM "
        "или отправьте «-».",
    )


@bot.message_handler(
    func=lambda message: (
        message.from_user.id in waiting_for_habit_time
    )
)
def receive_habit_time(message: telebot.types.Message) -> None:
    telegram_id = message.from_user.id
    name = waiting_for_habit_time.pop(telegram_id)
    time_text = message.text.strip()
    scheduled_time = None if time_text == "-" else time_text
    if scheduled_time is not None:
        time_parts = scheduled_time.split(":")
        if (
            len(time_parts) != 2
            or not all(part.isdigit() for part in time_parts)
            or not (0 <= int(time_parts[0]) <= 23)
            or not (0 <= int(time_parts[1]) <= 59)
        ):
            bot.send_message(
                telegram_id,
                "Неверный формат времени.",
            )
            return
        scheduled_time = (
            f"{int(time_parts[0]):02d}:{int(time_parts[1]):02d}"
        )
    response = requests.post(
        f"{API_URL}/habits",
        json={
            "name": name,
            "scheduled_time": scheduled_time,
        },
        headers=build_authorization_headers(telegram_id),
        timeout=10,
    )
    if response.status_code == 201:
        bot.send_message(
            telegram_id,
            "Привычка создана.",
            reply_markup=build_main_keyboard(),
        )
    else:
        bot.send_message(
            telegram_id,
            "Не удалось создать привычку.",
        )


@bot.callback_query_handler(
    func=lambda callback: callback.data.startswith("edit:")
)
def handle_edit_choice(callback: types.CallbackQuery) -> None:
    habit_id = int(callback.data.split(":")[1])
    telegram_id = callback.from_user.id
    keyboard = types.InlineKeyboardMarkup(row_width=2)
    keyboard.add(
        types.InlineKeyboardButton(
            text="Название",
            callback_data=f"edit-name:{habit_id}",
        ),
        types.InlineKeyboardButton(
            text="Время",
            callback_data=f"edit-time:{habit_id}",
        ),
    )
    bot.answer_callback_query(callback.id)
    bot.send_message(
        telegram_id,
        "Что изменить?",
        reply_markup=keyboard,
    )


@bot.callback_query_handler(
    func=lambda callback: callback.data.startswith("edit-name:")
)
def handle_edit_name(callback: types.CallbackQuery) -> None:
    habit_id = int(callback.data.split(":")[1])
    waiting_for_edit_name[callback.from_user.id] = habit_id
    bot.answer_callback_query(callback.id)
    bot.send_message(
        callback.from_user.id,
        "Введите новое название:",
    )


@bot.message_handler(
    func=lambda message: message.from_user.id in waiting_for_edit_name
)
def receive_edit_name(message: telebot.types.Message) -> None:
    telegram_id = message.from_user.id
    habit_id = waiting_for_edit_name.pop(telegram_id)
    name = message.text.strip()
    response = requests.patch(
        f"{API_URL}/habits/{habit_id}",
        json={"name": name},
        headers=build_authorization_headers(telegram_id),
        timeout=10,
    )
    bot.send_message(
        telegram_id,
        "Название изменено."
        if response.status_code == 200
        else "Не удалось изменить название.",
    )


@bot.callback_query_handler(
    func=lambda callback: callback.data.startswith("edit-time:")
)
def handle_edit_time(callback: types.CallbackQuery) -> None:
    habit_id = int(callback.data.split(":")[1])
    waiting_for_edit_time[callback.from_user.id] = habit_id
    bot.answer_callback_query(callback.id)
    bot.send_message(
        callback.from_user.id,
        "Введите новое время в формате "
        "HH:MM или «-»:",
    )


@bot.message_handler(
    func=lambda message: message.from_user.id in waiting_for_edit_time
)
def receive_edit_time(message: telebot.types.Message) -> None:
    telegram_id = message.from_user.id
    habit_id = waiting_for_edit_time.pop(telegram_id)
    time_text = message.text.strip()
    scheduled_time = None if time_text == "-" else time_text
    response = requests.patch(
        f"{API_URL}/habits/{habit_id}",
        json={"scheduled_time": scheduled_time},
        headers=build_authorization_headers(telegram_id),
        timeout=10,
    )
    bot.send_message(
        telegram_id,
        "Время изменено."
        if response.status_code == 200
        else "Не удалось изменить время.",
    )


@bot.callback_query_handler(
    func=lambda callback: callback.data.startswith("delete:")
)
def handle_delete_habit(callback: types.CallbackQuery) -> None:
    habit_id = int(callback.data.split(":")[1])
    telegram_id = callback.from_user.id
    response = requests.delete(
        f"{API_URL}/habits/{habit_id}",
        headers=build_authorization_headers(telegram_id),
        timeout=10,
    )
    bot.answer_callback_query(callback.id)
    bot.send_message(
        telegram_id,
        "Привычка удалена."
        if response.status_code == 204
        else "Не удалось удалить привычку.",
        reply_markup=build_main_keyboard(),
    )


@bot.callback_query_handler(
    func=lambda callback: callback.data.startswith(
        ("complete:", "miss:")
    )
)
def handle_tracking(callback: types.CallbackQuery) -> None:
    action, habit_id_text = callback.data.split(":")
    habit_id = int(habit_id_text)
    telegram_id = callback.from_user.id
    completed = action == "complete"
    response = requests.post(
        f"{API_URL}/habits/{habit_id}/tracking",
        params={"completed": str(completed).lower()},
        headers=build_authorization_headers(telegram_id),
        timeout=10,
    )
    bot.answer_callback_query(callback.id)
    if response.status_code == 200:
        tracking_data = response.json()
        completion_count = tracking_data["completion_count"]
        if completed:
            bot.send_message(
                telegram_id,
                "Отметка сохранена.\n"
                f"{format_completed_days(completion_count)}",
            )
        else:
            bot.send_message(
                telegram_id,
                "Отметка сохранена.\n"
                f"{format_completed_days(completion_count)}",
            )
    else:
        bot.send_message(
            telegram_id,
            "Не удалось сохранить отметку.",
        )


def run_notification_daemon() -> None:
    checked_minute = None
    while True:
        try:
            local_datetime = datetime.now(ZoneInfo(TIMEZONE))
            current_minute = local_datetime.strftime("%Y-%m-%d %H:%M")
            if current_minute != checked_minute:
                checked_minute = current_minute
                requests.post(
                    f"{API_URL}/internal/notifications/run",
                    timeout=10,
                )
        except requests.RequestException as error:
            print(
                "Не удалось запустить "
                "проверку уведомлений:",
                error,
            )
        time.sleep(30)


def run_bot() -> None:
    bot.set_my_commands(
        [
            types.BotCommand(
                command="start",
                description="Показать возможности бота",
            ),
            types.BotCommand(
                command="habits",
                description="Показать мои привычки",
            ),
            types.BotCommand(
                command="add",
                description="Добавить привычку",
            ),
            types.BotCommand(
                command="today",
                description="Трекинг на сегодня",
            ),
            types.BotCommand(
                command="notify",
                description="Настроить напоминание",
            ),
            types.BotCommand(
                command="goal",
                description="Настроить цель выполнения",
            ),
            types.BotCommand(
                command="help",
                description="Помощь",
            ),
        ]
    )
    bot.infinity_polling(
        timeout=30,
        long_polling_timeout=30,
        skip_pending=True,
    )


if __name__ == "__main__":
    notification_thread = threading.Thread(
        target=run_notification_daemon,
        daemon=True,
    )
    notification_thread.start()
    poll_thread = threading.Thread(
        target=run_bot,
        daemon=True,
    )
    poll_thread.start()
    poll_thread.join()
