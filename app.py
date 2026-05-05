import os
import sqlite3
import random
import asyncio
from datetime import datetime, timedelta
from flask import Flask
from threading import Thread
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, ContextTypes, filters, CallbackQueryHandler

# ===== FLASK ДЛЯ RENDER (НЕ ТРОГАТЬ) =====
app_flask = Flask(__name__)

@app_flask.route('/')
def home():
    return "🍌 Бананаметр бот работает!"

@app_flask.route('/health')
def health():
    return "OK"

def run_flask():
    app_flask.run(host='0.0.0.0', port=int(os.environ.get('PORT', 8080)))

# ===== БАЗА ДАННЫХ =====

def init_db():
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            size REAL DEFAULT 0.0,
            last_banan TEXT,
            extra_attempts INTEGER DEFAULT 0,
            duels_won INTEGER DEFAULT 0,
            duels_lost INTEGER DEFAULT 0,
            duels_earned REAL DEFAULT 0.0
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS chat_stats (
            chat_id INTEGER,
            user_id INTEGER,
            size REAL DEFAULT 0.0,
            PRIMARY KEY (chat_id, user_id)
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS promocodes (
            code TEXT PRIMARY KEY,
            amount REAL,
            attempt_amount INTEGER DEFAULT 0,
            max_uses INTEGER DEFAULT 1,
            used_count INTEGER DEFAULT 0,
            used_by TEXT DEFAULT '',
            created_at TEXT
        )
    ''')
    
    # Добавляем недостающие колонки
    for col in ['extra_attempts', 'duels_won', 'duels_lost', 'duels_earned']:
        try:
            cursor.execute(f'ALTER TABLE users ADD COLUMN {col} INTEGER DEFAULT 0')
        except:
            pass
    
    try:
        cursor.execute('ALTER TABLE promocodes ADD COLUMN attempt_amount INTEGER DEFAULT 0')
    except:
        pass
    
    conn.commit()
    conn.close()

init_db()

# ===== РАБОТА С ПОЛЬЗОВАТЕЛЯМИ =====

def update_user_info(user_id, username, first_name):
    """Обновляет username и first_name пользователя"""
    if not username and not first_name:
        return
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        if username and first_name:
            cursor.execute('UPDATE users SET username = ?, first_name = ? WHERE user_id = ?',
                          (username, first_name, user_id))
        elif username:
            cursor.execute('UPDATE users SET username = ? WHERE user_id = ?', (username, user_id))
        elif first_name:
            cursor.execute('UPDATE users SET first_name = ? WHERE user_id = ?', (first_name, user_id))
        conn.commit()
    finally:
        conn.close()

def get_user(user_id, username="", first_name=""):
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        cursor.execute('''
            SELECT size, last_banan, extra_attempts, duels_won, duels_lost, duels_earned, username, first_name
            FROM users WHERE user_id = ?
        ''', (user_id,))
        result = cursor.fetchone()
        if result:
            size, last_banan, extra_attempts, duels_won, duels_lost, duels_earned, db_username, db_first_name = result
            if last_banan and isinstance(last_banan, str):
                try:
                    last_banan = datetime.fromisoformat(last_banan)
                except:
                    last_banan = None
            
            # Обновляем имя и тег, если они изменились
            new_username = username or db_username
            new_first_name = first_name or db_first_name
            if (username and username != db_username) or (first_name and first_name != db_first_name):
                update_user_info(user_id, new_username, new_first_name)
            
            return {
                'size': size or 0.0,
                'last_banan': last_banan,
                'extra_attempts': extra_attempts or 0,
                'duels_won': duels_won or 0,
                'duels_lost': duels_lost or 0,
                'duels_earned': duels_earned or 0.0,
                'username': new_username,
                'first_name': new_first_name
            }
        else:
            cursor.execute('''
                INSERT INTO users (user_id, username, first_name, size, last_banan, extra_attempts, duels_won, duels_lost, duels_earned) 
                VALUES (?, ?, ?, 0, NULL, 0, 0, 0, 0)
            ''', (user_id, username, first_name))
            conn.commit()
            return {
                'size': 0.0,
                'last_banan': None,
                'extra_attempts': 0,
                'duels_won': 0,
                'duels_lost': 0,
                'duels_earned': 0.0,
                'username': username,
                'first_name': first_name
            }
    finally:
        conn.close()

def get_user_by_username(username):
    """Поиск пользователя по username (без учёта регистра)"""
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        clean_username = username.lower().lstrip('@')
        cursor.execute('SELECT user_id, first_name FROM users WHERE LOWER(username) = ?', (clean_username,))
        result = cursor.fetchone()
        if result:
            return {'user_id': result[0], 'first_name': result[1]}
        return None
    finally:
        conn.close()

def update_user_size(user_id, size):
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        cursor.execute('UPDATE users SET size = ? WHERE user_id = ?', (size, user_id))
        conn.commit()
    finally:
        conn.close()

def update_last_banan(user_id):
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        cursor.execute('UPDATE users SET last_banan = ? WHERE user_id = ?',
                      (datetime.now().isoformat(), user_id))
        conn.commit()
    finally:
        conn.close()

def add_extra_attempts(user_id, amount):
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        cursor.execute('UPDATE users SET extra_attempts = extra_attempts + ? WHERE user_id = ?', (amount, user_id))
        conn.commit()
    finally:
        conn.close()

def use_extra_attempt(user_id):
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        cursor.execute('SELECT extra_attempts FROM users WHERE user_id = ?', (user_id,))
        result = cursor.fetchone()
        if result and result[0] > 0:
            cursor.execute('UPDATE users SET extra_attempts = extra_attempts - 1 WHERE user_id = ?', (user_id,))
            conn.commit()
            return True
        return False
    finally:
        conn.close()

def update_duel_stats(user_id, won, earned):
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        if won:
            cursor.execute('''
                UPDATE users SET duels_won = duels_won + 1, duels_earned = duels_earned + ? 
                WHERE user_id = ?
            ''', (earned, user_id))
        else:
            cursor.execute('''
                UPDATE users SET duels_lost = duels_lost + 1 
                WHERE user_id = ?
            ''', (user_id,))
        conn.commit()
    finally:
        conn.close()

def update_chat_stats(chat_id, user_id, size):
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        cursor.execute('''
            INSERT INTO chat_stats (chat_id, user_id, size)
            VALUES (?, ?, ?)
            ON CONFLICT(chat_id, user_id)
            DO UPDATE SET size = ?
        ''', (chat_id, user_id, size, size))
        conn.commit()
    finally:
        conn.close()

def get_top_global(limit=10):
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        cursor.execute('''
            SELECT user_id, username, first_name, size
            FROM users
            ORDER BY size DESC
            LIMIT ?
        ''', (limit,))
        return cursor.fetchall()
    finally:
        conn.close()

def get_top_chat(chat_id, limit=10):
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        cursor.execute('''
            SELECT cs.user_id, u.username, u.first_name, cs.size
            FROM chat_stats cs
            JOIN users u ON cs.user_id = u.user_id
            WHERE cs.chat_id = ?
            ORDER BY cs.size DESC
            LIMIT ?
        ''', (chat_id, limit))
        return cursor.fetchall()
    finally:
        conn.close()

def get_top_duels_wins(limit=10):
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        cursor.execute('''
            SELECT user_id, username, first_name, duels_won
            FROM users
            WHERE duels_won > 0
            ORDER BY duels_won DESC
            LIMIT ?
        ''', (limit,))
        return cursor.fetchall()
    finally:
        conn.close()

def get_top_duels_earned(limit=10):
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        cursor.execute('''
            SELECT user_id, username, first_name, duels_earned
            FROM users
            WHERE duels_earned > 0
            ORDER BY duels_earned DESC
            LIMIT ?
        ''', (limit,))
        return cursor.fetchall()
    finally:
        conn.close()

def get_godmode(user_id):
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        cursor.execute('SELECT value FROM settings WHERE key = ?', (f"godmode_{user_id}",))
        result = cursor.fetchone()
        return result and result[0] == '1'
    finally:
        conn.close()

def set_godmode(user_id, enabled):
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        if enabled:
            cursor.execute('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', (f"godmode_{user_id}", '1'))
        else:
            cursor.execute('DELETE FROM settings WHERE key = ?', (f"godmode_{user_id}",))
        conn.commit()
    finally:
        conn.close()

# ===== ПРОМОКОДЫ =====
def create_promocode(code, amount=0, attempt_amount=0, max_uses=1):
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        cursor.execute('''
            INSERT INTO promocodes (code, amount, attempt_amount, max_uses, used_count, used_by, created_at)
            VALUES (?, ?, ?, ?, 0, '', ?)
        ''', (code, amount, attempt_amount, max_uses, datetime.now().isoformat()))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

def use_promocode(code, user_id):
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        cursor.execute('SELECT amount, attempt_amount, max_uses, used_count, used_by FROM promocodes WHERE code = ?', (code,))
        result = cursor.fetchone()
        if not result:
            return None, None, "Промокод не найден!"
        amount, attempt_amount, max_uses, used_count, used_by = result
        used_list = used_by.split(',') if used_by else []
        if str(user_id) in used_list:
            return None, None, "Ты уже использовал этот промокод!"
        if used_count >= max_uses:
            return None, None, "Этот промокод уже использовал максимальное количество раз!"
        new_used_by = used_by + f",{user_id}" if used_by else str(user_id)
        cursor.execute('UPDATE promocodes SET used_count = ?, used_by = ? WHERE code = ?',
                      (used_count + 1, new_used_by, code))
        conn.commit()
        return amount, attempt_amount, None
    finally:
        conn.close()

def delete_promocode(code):
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        cursor.execute('DELETE FROM promocodes WHERE code = ?', (code,))
        conn.commit()
        return cursor.rowcount > 0
    finally:
        conn.close()

def list_all_promos():
    conn = sqlite3.connect('banana.db')
    cursor = conn.cursor()
    try:
        cursor.execute('SELECT code, amount, attempt_amount, max_uses, used_count FROM promocodes ORDER BY created_at DESC')
        return cursor.fetchall()
    finally:
        conn.close()

# ===== КОМАНДЫ =====
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    text = """🍌 Привет! Бананаметр — бот-линейка для групп (чатов)

Раз в час игрок может ввести команду /banan, чтобы увеличить банан 🍌
Добавь бота в группу чтобы разблокировать больше функций

Мои команды — /help"""
    await update.message.reply_text(text)

async def banan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    
    user = update.effective_user
    chat = update.effective_chat
    user_id = user.id
    chat_id = chat.id
    username = user.username or ""
    first_name = user.first_name or ""

    user_data = get_user(user_id, username, first_name)
    
    can_skip_wait = use_extra_attempt(user_id)
    
    if not can_skip_wait and user_data['last_banan']:
        last_time = user_data['last_banan']
        time_diff = datetime.now() - last_time
        if time_diff < timedelta(hours=1):
            remaining = timedelta(hours=1) - time_diff
            minutes = remaining.seconds // 60
            seconds = remaining.seconds % 60
            await update.message.reply_text(
                f"[{user.first_name}](tg://user?id={user_id}), повтори через {minutes} минут {seconds} секунд\n"
                f"Текущий размер - {user_data['size']:.1f} см. 🍌",
                parse_mode='Markdown'
            )
            return

    growth = round(random.uniform(-5, 20), 1)
    new_size = round(user_data['size'] + growth, 1)
    if new_size < 0:
        new_size = 0

    update_user_size(user_id, new_size)
    update_last_banan(user_id)
    update_chat_stats(chat_id, user_id, new_size)

    if growth >= 0:
        await update.message.reply_text(
            f"[{user.first_name}](tg://user?id={user_id}), твой банан вырос на {growth} см!\n"
            f"Текущий размер - {new_size} см! 🍌",
            parse_mode='Markdown'
        )
    else:
        await update.message.reply_text(
            f"[{user.first_name}](tg://user?id={user_id}), твой банан уменьшился на {abs(growth)} см!\n"
            f"Текущий размер - {new_size} см! 🍌",
            parse_mode='Markdown'
        )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    text = """🍌 Команды бота:

/banan - начать игру или увеличить банан
/promo [код] - активировать промокод
/top - топ игроков по см
/topduels - топ дуэлянтов
/stats - топ-10 игроков в чате
/profile - твой профиль (см, победы, поражения)
/duel @user [ставка] - вызвать на дуэль (ставка 5-67 см)
/help - помощь по боту

Больше функций открываются при добавлении бота в группу (чат)"""
    await update.message.reply_text(text)

async def top_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    top_users = get_top_global(10)
    if not top_users or all(t[3] == 0 for t in top_users):
        await update.message.reply_text("🍌 ТОП лучших игроков:\n\nЧтобы попасть в этот список, начните игру с помощью команды /banan")
        return
    text = "🍌 ТОП лучших игроков по см:\n\n"
    for i, (user_id, username, first_name, size) in enumerate(top_users, 1):
        if first_name:
            name = first_name
        elif username:
            name = f"@{username}"
        else:
            name = f"User_{user_id}"
        text += f"{i}. {name} - {size:.1f} см.\n"
    await update.message.reply_text(text)

async def topduels(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    top_wins = get_top_duels_wins(10)
    top_earned = get_top_duels_earned(10)
    
    text = "🏆 ТОП-10 дуэлянтов по победам:\n\n"
    if top_wins:
        for i, (user_id, username, first_name, wins) in enumerate(top_wins, 1):
            name = first_name if first_name else (f"@{username}" if username else f"User_{user_id}")
            text += f"{i}. {name} - {wins} побед\n"
    else:
        text += "Пока никто не побеждал\n"
    
    text += "\n💰 ТОП-10 дуэлянтов по заработку:\n\n"
    if top_earned:
        for i, (user_id, username, first_name, earned) in enumerate(top_earned, 1):
            name = first_name if first_name else (f"@{username}" if username else f"User_{user_id}")
            text += f"{i}. {name} - {earned:.1f} см\n"
    else:
        text += "Пока никто не заработал"
    
    await update.message.reply_text(text)

async def profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    user = update.effective_user
    user_id = user.id
    username = user.username or ""
    first_name = user.first_name or ""
    
    user_data = get_user(user_id, username, first_name)
    
    total_duels = user_data['duels_won'] + user_data['duels_lost']
    winrate = round((user_data['duels_won'] / total_duels * 100), 1) if total_duels > 0 else 0
    
    display_name = user_data['first_name'] or user_data['username'] or f"User_{user_id}"
    display_username = f"@{user_data['username']}" if user_data['username'] else "нет username"
    
    text = f"""🍌 **Профиль игрока**

👤 {display_name}
{display_username}

📏 **Сантиметры:** {user_data['size']:.1f} см
🎯 **Доп. попытки:** {user_data['extra_attempts']}

⚔️ **Дуэли:**
• Побед: {user_data['duels_won']}
• Поражений: {user_data['duels_lost']}
• Всего боёв: {total_duels}
• Винрейт: {winrate}%
• Заработано: {user_data['duels_earned']:.1f} см"""
    
    await update.message.reply_text(text, parse_mode='Markdown')

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    chat = update.effective_chat
    chat_id = chat.id
    if chat.type not in ["group", "supergroup"]:
        await update.message.reply_text("❌ Эта команда работает только в группах!")
        return
    top_users = get_top_chat(chat_id, 10)
    if not top_users or all(t[3] == 0 for t in top_users):
        await update.message.reply_text("🍌 Топ-10 игроков чата:\n\nПока никто не играл. Начните с /banan!")
        return
    text = "🍌 Топ-10 игроков чата:\n\n"
    for i, (user_id, username, first_name, size) in enumerate(top_users, 1):
        if first_name:
            name = first_name
        elif username:
            name = f"@{username}"
        else:
            name = f"User_{user_id}"
        text += f"{i}. {name} - {size:.1f} см.\n"
    await update.message.reply_text(text)

async def promo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    user = update.effective_user
    user_id = user.id
    username = user.username or ""
    first_name = user.first_name or ""

    if not context.args:
        await update.message.reply_text("❌ Использование: /promo [код]\nПример: /promo BANANA100")
        return

    code = context.args[0].upper()
    amount, attempt_amount, error = use_promocode(code, user_id)
    if error:
        await update.message.reply_text(f"❌ {error}")
        return

    user_data = get_user(user_id, username, first_name)
    new_size = user_data['size']
    message_parts = []
    
    if amount and amount > 0:
        new_size = round(user_data['size'] + amount, 1)
        update_user_size(user_id, new_size)
        message_parts.append(f"Ты получил +{amount:.1f} см!")
    
    if attempt_amount and attempt_amount > 0:
        add_extra_attempts(user_id, attempt_amount)
        message_parts.append(f"Ты получил +{attempt_amount} дополнительных попыток!")

    if update.effective_chat.type in ["group", "supergroup"]:
        update_chat_stats(update.effective_chat.id, user_id, new_size)

    await update.message.reply_text(
        f"🎉 [{user.first_name}](tg://user?id={user_id}), ты активировал промокод {code}!\n"
        + "\n".join(message_parts) +
        f"\nТекущий размер - {new_size:.1f} см! 🍌",
        parse_mode='Markdown'
    )

async def duel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    
    user = update.effective_user
    user_id = user.id
    chat = update.effective_chat
    
    if chat.type not in ["group", "supergroup"]:
        await update.message.reply_text("❌ Дуэли доступны только в группах!")
        return
    
    # ПРОВЕРЯЕМ: есть ли ответ на сообщение (reply_to_message)
    reply_to = update.message.reply_to_message
    
    if len(context.args) < 1:
        await update.message.reply_text(
            "❌ Использование:\n\n"
            "1. Ответь на сообщение человека и напиши /duel [ставка]\n"
            "   Пример: /duel 50\n\n"
            "2. Или введи тег: /duel @username [ставка]\n"
            "   Пример: /duel @dlzcw 50\n\n"
            "💰 Ставка: любое количество см"
        )
        return
    
    # Парсим ставку
    try:
        bet = float(context.args[0])
    except:
        await update.message.reply_text("❌ Ставка должна быть числом!\nПример: /duel 50")
        return
    
    # Проверка: ставка должна быть положительной
    if bet <= 0:
        await update.message.reply_text("❌ Ставка должна быть больше 0 см!")
        return
    
    # ОПРЕДЕЛЯЕМ СОПЕРНИКА
    opponent_id = None
    opponent_name = None
    
    # Способ 1: Через ответ на сообщение
    if reply_to:
        opponent_id = reply_to.from_user.id
        opponent_name = reply_to.from_user.first_name or reply_to.from_user.username or str(opponent_id)
        
        # Проверяем, что не вызываем самого себя
        if opponent_id == user_id:
            await update.message.reply_text("❌ Нельзя вызвать на дуэль самого себя через ответ!")
            return
    
    # Способ 2: Через тег в команде
    elif len(context.args) >= 2:
        target = context.args[0]
        try:
            bet = float(context.args[1])
        except:
            await update.message.reply_text("❌ Ставка должна быть числом!")
            return
        
        # Поиск по тегу
        if target.startswith('@'):
            clean_username = target[1:].lower()
            conn = sqlite3.connect('banana.db')
            cursor = conn.cursor()
            try:
                cursor.execute('SELECT user_id, first_name FROM users WHERE LOWER(username) = ?', (clean_username,))
                result = cursor.fetchone()
                if result:
                    opponent_id = result[0]
                    opponent_name = result[1] or target
            finally:
                conn.close()
        
        if not opponent_id:
            await update.message.reply_text(f"❌ Пользователь {target} не найден!\nПопроси его написать /banan")
            return
        
        if opponent_id == user_id:
            await update.message.reply_text("❌ Нельзя вызвать на дуэль самого себя!")
            return
    
    # Если нет ни ответа, ни второго аргумента
    else:
        await update.message.reply_text(
            "❌ Укажи соперника!\n\n"
            "• Ответь на его сообщение и напиши /duel [ставка]\n"
            "• Или напиши /duel @username [ставка]"
        )
        return
    
    # Проверяем, есть ли у вызывающего достаточно см
    user_data = get_user(user_id, user.username or "", user.first_name or "")
    if user_data['size'] < bet:
        await update.message.reply_text(f"❌ У тебя не хватает см! Твой баланс: {user_data['size']:.1f} см")
        return
    
    # Проверяем, есть ли у соперника достаточно см
    opponent_data = get_user(opponent_id, "", "")
    if opponent_data['size'] < bet:
        await update.message.reply_text(f"❌ У {opponent_name} не хватает см для дуэли! Его баланс: {opponent_data['size']:.1f} см")
        return
    
    # Отправляем сообщение с кнопками
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Принять", callback_data=f"accept_{user_id}_{opponent_id}_{bet}"),
            InlineKeyboardButton("❌ Отклонить", callback_data=f"decline_{user_id}_{opponent_id}")
        ]
    ])
    
    await update.message.reply_text(
        f"⚔️ {user.first_name} вызывает на дуэль {opponent_name}!\n"
        f"💰 Ставка: {bet:.1f} см\n"
        f"⏳ У тебя 30 секунд, чтобы принять или отклонить вызов!",
        reply_markup=keyboard
    )

async def duel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    data = query.data
    user_id = query.from_user.id
    
    if data.startswith("accept_"):
        parts = data.split("_")
        challenger_id = int(parts[1])
        opponent_id = int(parts[2])
        bet = float(parts[3])
        
        # Проверяем, что принимает именно тот, кого вызвали
        if user_id != opponent_id:
            await query.edit_message_text("❌ Только тот, кого вызвали, может принять дуэль!")
            return
        
        # Получаем данные игроков
        challenger_data = get_user(challenger_id, "", "")
        opponent_data = get_user(opponent_id, "", "")
        
        # Проверяем, хватает ли см
        if challenger_data['size'] < bet:
            await query.edit_message_text(f"❌ {challenger_data['first_name']} больше не может участвовать в дуэли — у него не хватает см!")
            return
        
        if opponent_data['size'] < bet:
            await query.edit_message_text(f"❌ У тебя не хватает см для дуэли! Твой баланс: {opponent_data['size']:.1f} см")
            return
        
        # GODMODE проверка
        ADMIN_ID = 1755334942
        if challenger_id == ADMIN_ID and get_godmode(ADMIN_ID):
            winner_id = challenger_id
            loser_id = opponent_id
        elif opponent_id == ADMIN_ID and get_godmode(ADMIN_ID):
            winner_id = opponent_id
            loser_id = challenger_id
        else:
            winner_id = random.choice([challenger_id, opponent_id])
            loser_id = challenger_id if winner_id == opponent_id else opponent_id
        
        # Переводим ставку
        winner_data = get_user(winner_id, "", "")
        loser_data = get_user(loser_id, "", "")
        
        new_winner_size = round(winner_data['size'] + bet, 1)
        new_loser_size = round(loser_data['size'] - bet, 1)
        if new_loser_size < 0:
            new_loser_size = 0
        
        update_user_size(winner_id, new_winner_size)
        update_user_size(loser_id, new_loser_size)
        
        # Обновляем статистику
        update_duel_stats(winner_id, True, bet)
        update_duel_stats(loser_id, False, 0)
        
        winner_name = winner_data['first_name'] or winner_data['username'] or f"User_{winner_id}"
        loser_name = loser_data['first_name'] or loser_data['username'] or f"User_{loser_id}"
        
        # Отправляем результат
        await query.message.reply_text(
            f"⚔️ **ДУЭЛЬ СОСТОЯЛАСЬ!** ⚔️\n\n"
            f"🏆 Победитель: [{winner_name}](tg://user?id={winner_id})\n"
            f"💀 Проигравший: [{loser_name}](tg://user?id={loser_id})\n"
            f"💰 {winner_name} забирает ставку {bet:.1f} см!\n\n"
            f"📏 Новый размер победителя: {new_winner_size:.1f} см\n"
            f"📏 Новый размер проигравшего: {new_loser_size:.1f} см",
            parse_mode='Markdown'
        )
        
        # Удаляем сообщение с кнопками
        try:
            await query.message.delete()
        except:
            pass
    
    elif data.startswith("decline_"):
        parts = data.split("_")
        challenger_id = int(parts[1])
        opponent_id = int(parts[2])
        
        if user_id != opponent_id:
            await query.edit_message_text("❌ Только тот, кого вызвали, может отклонить дуэль!")
            return
        
        challenger_data = get_user(challenger_id, "", "")
        challenger_name = challenger_data['first_name'] or challenger_data['username'] or f"User_{challenger_id}"
        
        await query.edit_message_text(f"❌ {challenger_name}, твой вызов на дуэль был отклонён!")

# ===== АДМИН-КОМАНДЫ =====
ADMIN_ID = 1755334942  # ЗАМЕНИ НА СВОЙ TELEGRAM ID

async def godmode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ У тебя нет прав!")
        return
    
    current = get_godmode(ADMIN_ID)
    
    if current:
        set_godmode(ADMIN_ID, False)
        await update.message.reply_text("👑 Режим **GODMODE** выключен! Теперь ты можешь проигрывать в дуэлях.", parse_mode='Markdown')
    else:
        set_godmode(ADMIN_ID, True)
        await update.message.reply_text("👑 Режим **GODMODE** включён! Ты не можешь проиграть в дуэлях — всегда будешь победителем!", parse_mode='Markdown')

async def attempt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ У тебя нет прав!")
        return
    
    if len(context.args) < 2:
        await update.message.reply_text("❌ Использование: /attempt [@username или user_id] [кол-во]\nПример: /attempt @username 5")
        return
    
    target = context.args[0]
    try:
        amount = int(context.args[1])
    except:
        await update.message.reply_text("❌ Кол-во должно быть числом!")
        return
    
    target_user_id = None
    if target.startswith('@'):
        clean_username = target[1:].lower()
        conn = sqlite3.connect('banana.db')
        cursor = conn.cursor()
        try:
            cursor.execute('SELECT user_id FROM users WHERE LOWER(username) = ?', (clean_username,))
            result = cursor.fetchone()
            if result:
                target_user_id = result[0]
        finally:
            conn.close()
    else:
        try:
            target_user_id = int(target)
        except:
            pass
    
    if not target_user_id:
        await update.message.reply_text("❌ Пользователь не найден!")
        return
    
    add_extra_attempts(target_user_id, amount)
    await update.message.reply_text(f"✅ Пользователю {target} выдано {amount} дополнительных попыток!")

async def setbanan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ У тебя нет прав!")
        return
    
    if len(context.args) < 2:
        await update.message.reply_text("❌ Использование: /setbanan [@username или user_id] [см]\nПример: /setbanan @username 100")
        return
    
    target = context.args[0]
    try:
        new_size = float(context.args[1])
    except:
        await update.message.reply_text("❌ Сантиметры должны быть числом!")
        return
    
    if new_size < 0:
        new_size = 0
    
    target_user_id = None
    if target.startswith('@'):
        clean_username = target[1:].lower()
        conn = sqlite3.connect('banana.db')
        cursor = conn.cursor()
        try:
            cursor.execute('SELECT user_id FROM users WHERE LOWER(username) = ?', (clean_username,))
            result = cursor.fetchone()
            if result:
                target_user_id = result[0]
        finally:
            conn.close()
    else:
        try:
            target_user_id = int(target)
        except:
            pass
    
    if not target_user_id:
        await update.message.reply_text("❌ Пользователь не найден!")
        return
    
    update_user_size(target_user_id, new_size)
    
    if update.effective_chat.type in ["group", "supergroup"]:
        update_chat_stats(update.effective_chat.id, target_user_id, new_size)
    
    await update.message.reply_text(f"✅ Пользователю {target} установлено {new_size:.1f} см!")

async def create_promo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ У тебя нет прав для создания промокодов!")
        return
    
    if len(context.args) < 3:
        await update.message.reply_text("❌ Использование: /createpromo [код] [см] [попытки] [макс_использований]\n"
                                       "Примеры:\n"
                                       "/createpromo BANANA100 100 0 5 - промокод на 100 см (5 использований)\n"
                                       "/createpromo ATTEMPT10 0 10 3 - промокод на 10 доп. попыток\n"
                                       "/createpromo MEGA 100 10 1 - промокод на 100 см и 10 попыток")
        return
    code = context.args[0].upper()
    try:
        amount = float(context.args[1])
    except:
        await update.message.reply_text("❌ Сантиметры должны быть числом!")
        return
    try:
        attempt_amount = int(context.args[2])
    except:
        await update.message.reply_text("❌ Количество попыток должно быть целым числом!")
        return
    max_uses = 1
    if len(context.args) >= 4:
        try:
            max_uses = int(context.args[3])
        except:
            await update.message.reply_text("❌ Максимум использований должно быть целым числом!")
            return
    
    if not create_promocode(code, amount, attempt_amount, max_uses):
        await update.message.reply_text(f"❌ Промокод {code} уже существует!")
        return
    
    parts = []
    if amount > 0:
        parts.append(f"{amount:.1f} см")
    if attempt_amount > 0:
        parts.append(f"{attempt_amount} доп. попыток")
    
    await update.message.reply_text(f"✅ Промокод создан!\n"
                                   f"Код: {code}\n"
                                   f"Награда: {' + '.join(parts)}\n"
                                   f"Лимит: {max_uses} использований")

async def del_promo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ У тебя нет прав для удаления промокодов!")
        return
    
    if not context.args:
        await update.message.reply_text("❌ Использование: /delpromo [код]\nПример: /delpromo BANANA100")
        return
    code = context.args[0].upper()
    if delete_promocode(code):
        await update.message.reply_text(f"✅ Промокод {code} успешно удалён!")
    else:
        await update.message.reply_text(f"❌ Промокод {code} не найден!")

async def list_promos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message is None:
        return
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ У тебя нет прав!")
        return
    
    promos = list_all_promos()
    if not promos:
        await update.message.reply_text("📭 Промокодов пока нет")
        return
    text = "📋 Список промокодов:\n\n"
    for code, amount, attempt_amount, max_uses, used_count in promos:
        parts = []
        if amount > 0:
            parts.append(f"{amount:.1f} см")
        if attempt_amount > 0:
            parts.append(f"{attempt_amount} поп.")
        reward = " + ".join(parts) if parts else "0"
        text += f"🔹 {code} — {reward} (исп. {used_count}/{max_uses})\n"
    await update.message.reply_text(text)

async def createuser(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Админ-команда: добавить пользователя в БД по username"""
    if update.message is None:
        return
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("❌ У тебя нет прав для этой команды!")
        return
    
    if len(context.args) < 1:
        await update.message.reply_text("❌ Использование: /createuser @username\nПример: /createuser @dlzcw")
        return
    
    target = context.args[0]
    if not target.startswith('@'):
        await update.message.reply_text("❌ Укажи username с @\nПример: /createuser @dlzcw")
        return
    
    clean_username = target[1:]
    
    # Пробуем найти пользователя через Telegram API
    try:
        # Проверяем в текущем чате
        if update.effective_chat.type in ["group", "supergroup"]:
            try:
                chat_member = await context.bot.get_chat_member(update.effective_chat.id, target)
                user_id = chat_member.user.id
                first_name = chat_member.user.first_name or clean_username
                username = chat_member.user.username or clean_username
            except:
                await update.message.reply_text(f"❌ Не удалось найти пользователя {target} в этом чате!\n\nУбедись, что:\n• Пользователь есть в чате\n• Бот является администратором")
                return
        else:
            await update.message.reply_text("❌ Эта команда работает только в группах!")
            return
        
        # Проверяем, есть ли уже в БД
        existing = get_user(user_id, username, first_name)
        if existing['size'] > 0 or existing['last_banan'] is not None:
            await update.message.reply_text(f"✅ Пользователь {first_name} (@{username}) уже есть в базе!\n📏 Его размер: {existing['size']:.1f} см")
            return
        
        # Создаём пользователя
        get_user(user_id, username, first_name)
        
        await update.message.reply_text(f"✅ Пользователь {first_name} (@{username}) добавлен в базу данных!\n📏 Начальный размер: 0 см\n🎯 Теперь он может участвовать в дуэлях!")
        
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка: {str(e)[:150]}")

# ===== ЗАПУСК =====
def main():
    token = os.environ.get("BOT_TOKEN")
    if not token:
        print("❌ Ошибка: токен не найден! Добавь BOT_TOKEN в Environment Variables на Render")
        return
    
    app = Application.builder().token(token).build()

    # Обычные команды
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("banan", banan))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("top", top_command))
    app.add_handler(CommandHandler("topduels", topduels))
    app.add_handler(CommandHandler("profile", profile))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("promo", promo))
    app.add_handler(CommandHandler("duel", duel))
    app.add_handler(CallbackQueryHandler(duel_callback))
    
    # Админ-команды (только для ADMIN_ID)
    admin_filter = filters.User(user_id=ADMIN_ID)
    app.add_handler(CommandHandler("godmode", godmode, admin_filter))
    app.add_handler(CommandHandler("attempt", attempt, admin_filter))
    app.add_handler(CommandHandler("setbanan", setbanan, admin_filter))
    app.add_handler(CommandHandler("createpromo", create_promo, admin_filter))
    app.add_handler(CommandHandler("delpromo", del_promo, admin_filter))
    app.add_handler(CommandHandler("createuser", createuser, admin_filter))

    print("🍌 Бананаметр бот запущен!")
    app.run_polling()

if __name__ == "__main__":
    # Запускаем Flask в отдельном потоке
    thread = Thread(target=run_flask)
    thread.start()
    # Запускаем бота
    main()
