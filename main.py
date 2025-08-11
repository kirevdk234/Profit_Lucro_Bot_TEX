import asyncio
import os
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton
from dotenv import load_dotenv
import easyocr
from difflib import get_close_matches

from pdf_parser import load_all_pdfs
from vector_db import build_qa_chain_from_text
from errors_db import ERROR_RESPONSES, ERROR_LINKS, normalize as norm_err

def normalize(text: str) -> str:
    return (text or "").lower().strip()

# ── загрузка токена ───────────────────────────────────────────────────────────────
load_dotenv()
API_TOKEN = os.getenv("TELEGRAM_TOKEN")
if not API_TOKEN:
    raise ValueError("❌ TELEGRAM_TOKEN не установлен в .env")

bot = Bot(token=API_TOKEN)
dp = Dispatcher()
user_lang: dict[int, str] = {}

# ── RAG загрузка PDF ─────────────────────────────────────────────────────────────
print("📚 Загружаем PDF…")
corpus_text = load_all_pdfs("pdfs")
qa_chain = build_qa_chain_from_text(corpus_text)
print("✅ Готово")

# ── /start ──────────────────────────────────────────────────────────────────────
@dp.message(F.text == "/start")
async def start_cmd(message: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang_ru"),
        InlineKeyboardButton(text="🇺🇿 Узбекский (lat.)", callback_data="lang_uz"),
    ]])
    await message.answer(
        "Привет! 👋 Пришли вопрос или скриншот ошибки.\nВыбери язык для OCR:",
        reply_markup=kb
    )

@dp.callback_query(F.data.in_(["lang_ru", "lang_uz"]))
async def set_lang(call):
    user_lang[call.from_user.id] = "ru" if call.data == "lang_ru" else "uz"
    await call.answer()
    await call.message.answer(f"Язык OCR: {user_lang[call.from_user.id].upper()}")

# ── безопасное скачивание фото для aiogram v2/v3 ────────────────────────────────
async def save_photo_robust(message: Message, path: str) -> None:
    if not message.photo:
        raise ValueError("❌ В сообщении нет фото")
    
    photo = message.photo[-1]
    
    try:
        # Для aiogram v3
        file = await bot.get_file(photo.file_id)
        if file.file_path is not None:
            await bot.download_file(file.file_path, path)
            return
        else:
            raise ValueError("❌ file.file_path is None")
    except Exception as e:
        pass

    try:
        # Альтернативный метод для v3
        file = await bot.get_file(photo.file_id)
        await bot.download(file=file, destination=path)
        return
    except Exception as e:
        pass

    try:
        # Для aiogram v2
        file = await bot.get_file(photo.file_id)
        if file and file.file_path:
            data = await bot.download_file(file.file_path)
            if data:
                with open(path, "wb") as f:
                    f.write(data.read())
    except Exception as e:
        raise ValueError(f"❌ Не удалось сохранить фото: {e}")

# ── обработка фото ──────────────────────────────────────────────────────────────
@dp.message(F.photo)
async def handle_photo(message: Message):
    try:
        image_path = "temp_image.jpg"
        await save_photo_robust(message, image_path)

        user_id = message.from_user.id if message.from_user else None
        if user_id is None:
            raise ValueError("❌ Не удалось определить пользователя")

        langs = ['ru','en'] if user_lang.get(user_id, "ru") == "ru" else ['uz','en']
        reader = easyocr.Reader(langs, gpu=False)
        ocr = reader.readtext(image_path)  # [[bbox, text, conf], ...]
        texts = [t[1] for t in ocr if isinstance(t, (list, tuple)) and len(t) >= 2]
        extracted = "\n".join(texts)
        lowered = norm_err(extracted)

        # спец-комбо-проверка:
        if ("не заполнено поле договор" in lowered) and ("выгрузк" in lowered or "выгрузка" in lowered):
            await message.answer("Обратитесь к Бухгалтерии за договором")
            return

        # точное попадание по базе
        found = next((k for k in ERROR_RESPONSES if k in lowered), None)
        # если нет — приблизительный матч всей строки к ключам
        if not found:
            match = get_close_matches(lowered, list(ERROR_RESPONSES), n=1, cutoff=0.72)
            found = match[0] if match else None

        if found:
            msg = ERROR_RESPONSES[found]
            link = ERROR_LINKS.get(found)
            if link:
                msg += f"\n\n📎 Подробнее: {link}"
            await message.answer(msg, parse_mode="HTML")
            return

        # иначе — RAG-ответ
        ans = qa_chain(extracted)
        await message.answer(str(ans))

    except Exception as e:
        await message.answer(f"❌ Ошибка при обработке изображения: {e}")

# ── обработка текста ────────────────────────────────────────────────────────────
@dp.message()
async def handle_text(message: Message):
    q = norm_err(message.text or "")
    found = next((k for k in ERROR_RESPONSES if k in q), None)
    if not found:
        match = get_close_matches(q, list(ERROR_RESPONSES), n=1, cutoff=0.72)
        found = match[0] if match else None

    if found:
        msg = ERROR_RESPONSES[found]
        link = ERROR_LINKS.get(found)
        if link:
            msg += f"\n\n📎 Подробнее: {link}"
        await message.answer(msg, parse_mode="HTML")
        return

    ans = qa_chain(q)
    await message.answer(str(ans))

# ── запуск ──────────────────────────────────────────────────────────────────────
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
