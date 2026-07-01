import html
import logging
from collections import Counter
from typing import Any
from urllib.parse import quote_plus

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from config import load_config
from quiz_data import ANIMALS, QUESTIONS, animal_keys
from storage import Storage


logging.basicConfig(
    filename="bot.log",
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)

STATE_QUESTION = "question_index"
STATE_SCORES = "scores"
STATE_ANSWERS = "answers"
STATE_RESULT = "result"
STATE_WAITING_FEEDBACK = "waiting_feedback"


def main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("Начать викторину", callback_data="start_quiz")]]
    )


def question_keyboard(question_index: int) -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text, callback_data=f"answer:{question_index}:{answer_index}")]
        for answer_index, (text, _) in enumerate(QUESTIONS[question_index]["answers"])
    ]
    return InlineKeyboardMarkup(buttons)


def result_keyboard(animal_key: str, bot_username: str) -> InlineKeyboardMarkup:
    animal = ANIMALS[animal_key]
    share_text = (
        f"Мое тотемное животное в Московском зоопарке - {animal.short_title}! "
        "Пройди викторину и узнай свое."
    )
    share_url = f"https://t.me/{bot_username}" if bot_username else "https://moscowzoo.ru/animals/kinds"
    telegram_share = (
        "https://t.me/share/url?"
        f"url={quote_plus(share_url)}&text={quote_plus(share_text)}"
    )
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("Поделиться результатом", url=telegram_share)],
            [InlineKeyboardButton("Узнать про опеку", callback_data=f"adoption:{animal_key}")],
            [InlineKeyboardButton("Связаться с сотрудником", callback_data=f"contact:{animal_key}")],
            [InlineKeyboardButton("Оставить отзыв", callback_data="feedback")],
            [InlineKeyboardButton("Попробовать еще раз", callback_data="start_quiz")],
        ]
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.clear()
    text = (
        "Привет! Это викторина Московского зоопарка «Какое у вас тотемное животное?»\n\n"
        "Ответьте на 6 коротких вопросов, а я подберу животное, расскажу о нем "
        "и покажу, как можно поддержать программу опеки."
    )
    if update.message:
        await update.message.reply_text(text, reply_markup=main_menu_keyboard())
    elif update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=main_menu_keyboard())


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Команды:\n"
        "/start - запустить или перезапустить викторину\n"
        "/help - показать подсказку\n\n"
        "Бот хранит только ваши ответы, результат и отзыв, если вы его отправите."
    )


async def begin_quiz(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    context.user_data[STATE_QUESTION] = 0
    context.user_data[STATE_SCORES] = {key: 0 for key in animal_keys()}
    context.user_data[STATE_ANSWERS] = []
    context.user_data[STATE_WAITING_FEEDBACK] = False
    await send_question(query, context)


async def send_question(query: Any, context: ContextTypes.DEFAULT_TYPE) -> None:
    question_index = context.user_data[STATE_QUESTION]
    question = QUESTIONS[question_index]
    text = f"Вопрос {question_index + 1} из {len(QUESTIONS)}\n\n{question['text']}"
    await query.edit_message_text(text, reply_markup=question_keyboard(question_index))


async def handle_answer(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    _, question_index_raw, answer_index_raw = query.data.split(":")
    question_index = int(question_index_raw)
    answer_index = int(answer_index_raw)

    current_index = context.user_data.get(STATE_QUESTION)
    if current_index != question_index:
        await query.answer("Этот вопрос уже обработан.", show_alert=False)
        return

    answer_text, weights = QUESTIONS[question_index]["answers"][answer_index]
    scores = Counter(context.user_data.get(STATE_SCORES, {}))
    scores.update(weights)
    context.user_data[STATE_SCORES] = dict(scores)
    context.user_data[STATE_ANSWERS].append(
        {
            "question": QUESTIONS[question_index]["text"],
            "answer": answer_text,
            "weights": weights,
        }
    )

    next_index = question_index + 1
    if next_index < len(QUESTIONS):
        context.user_data[STATE_QUESTION] = next_index
        await send_question(query, context)
        return

    await show_result(query, context)


async def show_result(query: Any, context: ContextTypes.DEFAULT_TYPE) -> None:
    scores = context.user_data.get(STATE_SCORES, {})
    animal_key = max(scores, key=scores.get)
    animal = ANIMALS[animal_key]
    context.user_data[STATE_RESULT] = animal_key

    user = query.from_user
    context.application.bot_data["storage"].save_result(
        user_id=user.id,
        username=user.username,
        animal_key=animal_key,
        answers=context.user_data.get(STATE_ANSWERS, []),
    )

    caption = (
        f"<b>Ваше тотемное животное - {html.escape(animal.title)}.</b>\n\n"
        f"{html.escape(animal.description)}\n\n"
        f"<b>Как помогает опека:</b> {html.escape(animal.adoption_text)}"
    )
    await query.message.reply_photo(
        photo=animal.image_url,
        caption=caption,
        parse_mode=ParseMode.HTML,
        reply_markup=result_keyboard(animal_key, context.application.bot_data["config"].bot_username),
    )
    await query.delete_message()


async def show_adoption(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    _, animal_key = query.data.split(":")
    animal = ANIMALS[animal_key]
    text = (
        f"<b>Опека в Московском зоопарке</b>\n\n"
        "Опекун помогает оплачивать кормление, содержание и уход за выбранным животным. "
        "Это формат благотворительной поддержки для людей и компаний, которым важно "
        "участвовать в жизни зоопарка регулярно.\n\n"
        f"Для вашего результата: {html.escape(animal.adoption_text)}\n\n"
        f"Каталог животных: {animal.zoo_url}"
    )
    await query.message.reply_text(text, parse_mode=ParseMode.HTML)


async def contact_staff(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    _, animal_key = query.data.split(":")
    config = context.application.bot_data["config"]
    animal = ANIMALS[animal_key]
    user = query.from_user
    username = f"@{user.username}" if user.username else "username не указан"

    staff_text = (
        "Пользователь хочет связаться по программе опеки.\n"
        f"User ID: {user.id}\n"
        f"Username: {username}\n"
        f"Результат викторины: {animal.title}"
    )
    if config.staff_chat_id:
        await context.bot.send_message(config.staff_chat_id, staff_text)

    await query.message.reply_text(
        "Я передал ваш результат сотруднику зоопарка."
        if config.staff_chat_id
        else (
            "Для демонстрации здесь указан контакт сотрудника: "
            f"{config.contact_email}\n\n"
            f"Сообщите, что ваш результат викторины - {animal.title}."
        )
    )


async def ask_feedback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    context.user_data[STATE_WAITING_FEEDBACK] = True
    await query.message.reply_text("Напишите отзыв одним сообщением. Я сохраню его для улучшения викторины.")


async def receive_feedback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.user_data.get(STATE_WAITING_FEEDBACK):
        await update.message.reply_text("Нажмите /start, чтобы пройти викторину.")
        return

    user = update.effective_user
    context.application.bot_data["storage"].save_feedback(
        user_id=user.id,
        username=user.username,
        message=update.message.text[:2000],
    )
    context.user_data[STATE_WAITING_FEEDBACK] = False
    await update.message.reply_text("Спасибо! Отзыв сохранен.")


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Unhandled bot error", exc_info=context.error)


def build_app() -> Application:
    config = load_config()
    app = Application.builder().token(config.bot_token).build()
    app.bot_data["config"] = config
    app.bot_data["storage"] = Storage(config.database_path)

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CallbackQueryHandler(begin_quiz, pattern="^start_quiz$"))
    app.add_handler(CallbackQueryHandler(handle_answer, pattern=r"^answer:\d+:\d+$"))
    app.add_handler(CallbackQueryHandler(show_adoption, pattern=r"^adoption:[a-z_]+$"))
    app.add_handler(CallbackQueryHandler(contact_staff, pattern=r"^contact:[a-z_]+$"))
    app.add_handler(CallbackQueryHandler(ask_feedback, pattern="^feedback$"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, receive_feedback))
    app.add_error_handler(error_handler)
    return app


if __name__ == "__main__":
    application = build_app()
    logger.info("Zoo quiz bot started")
    application.run_polling(allowed_updates=Update.ALL_TYPES)
