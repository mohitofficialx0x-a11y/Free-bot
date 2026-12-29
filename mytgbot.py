import os
from pathlib import Path
import sqlite3
import telebot
from telebot import types

# ==========================================
# CONFIGURATION & PERMISSIONS
# ==========================================
BOT_TOKEN = os.environ.get("9070017758:AAF9ZgifyY3Zt8cX9JI9uA8XE-oOH-MR_ek", "")
PRIMARY_SUPER_ADMIN_ID = 8472943262

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "mohit_fzx.db"

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

# In-memory wizard state for multi-step prompts
admin_states = {}


# ==========================================
# DATABASE SETUP & HELPERS
# ==========================================
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        cursor = conn.cursor()
        # Users
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Admins
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS admins (
                user_id INTEGER PRIMARY KEY,
                role TEXT DEFAULT 'admin',
                label TEXT DEFAULT ''
            )
        """)
        # Categories
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE,
                is_visible INTEGER DEFAULT 1,
                position INTEGER DEFAULT 0
            )
        """)
        # Bots
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS bots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category_id INTEGER,
                name TEXT,
                link TEXT,
                clicks INTEGER DEFAULT 0,
                is_visible INTEGER DEFAULT 1,
                position INTEGER DEFAULT 0,
                FOREIGN KEY(category_id) REFERENCES categories(id) ON DELETE CASCADE
            )
        """)
        # Force Join Channels
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS force_channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_id TEXT UNIQUE,
                title TEXT,
                invite_link TEXT
            )
        """)
        # System Settings
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        """)

        # Ensure Primary Super Admin is saved
        cursor.execute(
            "INSERT OR REPLACE INTO admins (user_id, role, label) VALUES (?, 'primary', 'Primary Super Admin')",
            (PRIMARY_SUPER_ADMIN_ID,)
        )

        # Remove legacy hardcoded/default categories from existing database
        cursor.execute("""
            DELETE FROM categories 
            WHERE name IN (
                '📁 File Sharing Bots', 
                '🛠 Utility Bots', 
                '🎮 Entertainment Bots', 
                '🌐 Other Telegram Bots'
            )
        """)

        # Default system settings
        defaults = {
            "maintenance": "0",
            "force_join_enabled": "0",
            "welcome_title": "🚀 WELCOME TO MOHIT FZX – TELEGRAM BOTS REFERRAL HUB",
            "welcome_desc": "Explore our curated network of useful Telegram bots.\n\n⚡ Fast Service | 24×7 Support\n💀 POWERED BY MOHIT™ 🚀",
            "welcome_footer": "Select a category below to browse available bots:",
            "maintenance_msg": "⚠️ <b>Bot Under Maintenance</b>\n\nWe are currently upgrading our servers. Please check back in a few minutes!"
        }
        for k, v in defaults.items():
            cursor.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (k, v))

        conn.commit()


init_db()


def is_primary_admin(user_id: int) -> bool:
    return user_id == PRIMARY_SUPER_ADMIN_ID


def is_admin(user_id: int) -> bool:
    if user_id == PRIMARY_SUPER_ADMIN_ID:
        return True
    with get_db() as conn:
        row = conn.execute("SELECT user_id FROM admins WHERE user_id = ?", (user_id,)).fetchone()
        return bool(row)


def get_admin_role(user_id: int) -> str:
    if user_id == PRIMARY_SUPER_ADMIN_ID:
        return "primary"
    with get_db() as conn:
        row = conn.execute("SELECT role FROM admins WHERE user_id = ?", (user_id,)).fetchone()
        return row["role"] if row else "none"


def get_setting(key, default=""):
    with get_db() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(key, value):
    with get_db() as conn:
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
        conn.commit()


def register_user(user: types.User):
    with get_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO users (user_id, username, first_name) VALUES (?, ?, ?)",
            (user.id, user.username or "", user.first_name or "")
        )
        conn.commit()


# ==========================================
# FORCE JOIN VERIFICATION
# ==========================================
def check_force_join(user_id: int):
    if is_admin(user_id):
        return True, []

    if get_setting("force_join_enabled", "0") != "1":
        return True, []

    missing = []
    with get_db() as conn:
        channels = conn.execute("SELECT channel_id, title, invite_link FROM force_channels").fetchall()

    for ch in channels:
        try:
            member = bot.get_chat_member(ch["channel_id"], user_id)
            if member.status in ["left", "kicked"]:
                missing.append(ch)
        except Exception:
            missing.append(ch)

    return len(missing) == 0, missing


def build_force_join_keyboard(missing_channels):
    markup = types.InlineKeyboardMarkup(row_width=1)
    for ch in missing_channels:
        markup.add(types.InlineKeyboardButton(f"📢 Join {ch['title']}", url=ch["invite_link"]))
    markup.add(types.InlineKeyboardButton("🔄 Verify Membership", callback_data="check_join"))
    return markup


# ==========================================
# PUBLIC USER INTERFACE (/start)
# ==========================================
def build_main_menu():
    title = get_setting("welcome_title")
    desc = get_setting("welcome_desc")
    footer = get_setting("welcome_footer")

    with get_db() as conn:
        cats = conn.execute(
            "SELECT id, name FROM categories WHERE is_visible = 1 ORDER BY position ASC, id ASC"
        ).fetchall()

    if not cats:
        text = f"<b>{title}</b>\n\n{desc}\n\n<i>No categories available right now. Please check back later!</i>"
        return text, None

    text = f"<b>{title}</b>\n\n{desc}\n\n{footer}"
    markup = types.InlineKeyboardMarkup(row_width=2)
    buttons = [types.InlineKeyboardButton(c["name"], callback_data=f"usercat_{c['id']}") for c in cats]
    markup.add(*buttons)
    return text, markup


@bot.message_handler(commands=["start"])
def handle_start(message: types.Message):
    register_user(message.from_user)

    if get_setting("maintenance", "0") == "1" and not is_admin(message.from_user.id):
        bot.send_message(message.chat.id, get_setting("maintenance_msg"))
        return

    passed, missing = check_force_join(message.from_user.id)
    if not passed:
        bot.send_message(
            message.chat.id,
            "⚠️ <b>Access Denied!</b>\n\nPlease join our official channel(s) below to use this bot:",
            reply_markup=build_force_join_keyboard(missing)
        )
        return

    text, markup = build_main_menu()
    bot.send_message(message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "check_join")
def callback_check_join(call: types.CallbackQuery):
    passed, missing = check_force_join(call.from_user.id)
    if not passed:
        bot.answer_callback_query(call.id, "❌ You haven't joined all required channels yet!", show_alert=True)
        return

    bot.answer_callback_query(call.id, "✅ Verified successfully!")
    text, markup = build_main_menu()
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
    except Exception:
        bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "user_home")
def callback_user_home(call: types.CallbackQuery):
    text, markup = build_main_menu()
    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
    except Exception:
        bot.send_message(call.message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("usercat_"))
def callback_open_user_category(call: types.CallbackQuery):
    cat_id = int(call.data.split("_")[1])
    with get_db() as conn:
        category = conn.execute("SELECT name FROM categories WHERE id = ?", (cat_id,)).fetchone()
        if not category:
            bot.answer_callback_query(call.id, "Category not found!")
            return

        bots = conn.execute(
            "SELECT id, name, link FROM bots WHERE category_id = ? AND is_visible = 1 ORDER BY position ASC, id ASC",
            (cat_id,)
        ).fetchall()

    cat_name = category["name"]
    if not bots:
        text = f"📂 <b>Category: {cat_name}</b>\n\n<i>No bots added in this category yet.</i>"
    else:
        text = f"📂 <b>Category: {cat_name}</b>\n\nClick any bot below to open its link:"

    markup = types.InlineKeyboardMarkup(row_width=1)
    for b in bots:
        markup.add(types.InlineKeyboardButton(f"🤖 {b['name']}", url=b["link"]))

    markup.add(types.InlineKeyboardButton("🔙 Back to Categories", callback_data="user_home"))

    try:
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)
    except Exception:
        bot.send_message(call.message.chat.id, text, reply_markup=markup)


# ==========================================
# ADMIN PANEL (/admin)
# ==========================================
def build_admin_home(user_id: int):
    maintenance = "🔴 ON" if get_setting("maintenance") == "1" else "🟢 OFF"
    fj_status = "🔴 ON" if get_setting("force_join_enabled") == "1" else "🟢 OFF"
    role = get_admin_role(user_id).replace("primary", "Primary Super Admin 👑").replace("super", "Super Admin ⚡").replace("admin", "Admin 🛡️")

    text = (
        "👑 <b>MOHIT FZX – SUPER ADMIN PANEL</b>\n\n"
        f"• <b>Your Role:</b> {role}\n"
        f"• <b>Maintenance Mode:</b> {maintenance}\n"
        f"• <b>Force Join:</b> {fj_status}\n\n"
        "Select an action below:"
    )

    markup = types.InlineKeyboardMarkup(row_width=2)
    # Direct Quick Action Buttons
    markup.add(
        types.InlineKeyboardButton("➕ Add Category", callback_data="cat_add"),
        types.InlineKeyboardButton("➕ Add Bot", callback_data="bot_add_step1")
    )
    # Management Sections
    markup.add(
        types.InlineKeyboardButton("📂 Manage Categories", callback_data="adm_cats"),
        types.InlineKeyboardButton("🤖 Manage Bots", callback_data="adm_bots")
    )
    markup.add(
        types.InlineKeyboardButton("📢 Force Join", callback_data="adm_fj"),
        types.InlineKeyboardButton("🎨 Branding & Text", callback_data="adm_text")
    )
    markup.add(
        types.InlineKeyboardButton("📊 Analytics & Stats", callback_data="adm_stats"),
        types.InlineKeyboardButton("📬 Broadcast", callback_data="adm_broadcast")
    )
    markup.add(
        types.InlineKeyboardButton(f"⚙️ Maintenance ({maintenance})", callback_data="adm_toggle_maint")
    )

    if is_primary_admin(user_id):
        markup.add(types.InlineKeyboardButton("👥 Manage Admins", callback_data="adm_admins"))

    markup.add(types.InlineKeyboardButton("❌ Close Menu", callback_data="adm_close"))
    return text, markup


@bot.message_handler(commands=["admin"])
def handle_admin(message: types.Message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ You are not authorized to view the admin panel.")
        return

    text, markup = build_admin_home(message.from_user.id)
    bot.send_message(message.chat.id, text, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "adm_home")
def callback_adm_home(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return
    text, markup = build_admin_home(call.from_user.id)
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "adm_close")
def callback_adm_close(call: types.CallbackQuery):
    bot.delete_message(call.message.chat.id, call.message.message_id)


@bot.callback_query_handler(func=lambda call: call.data == "adm_toggle_maint")
def callback_toggle_maint(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return
    current = get_setting("maintenance", "0")
    new_val = "0" if current == "1" else "1"
    set_setting("maintenance", new_val)
    bot.answer_callback_query(call.id, f"Maintenance Mode set to {'ON' if new_val == '1' else 'OFF'}")
    text, markup = build_admin_home(call.from_user.id)
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)


# ==========================================
# ADMIN: CATEGORY MANAGEMENT (ADD, EDIT, DELETE)
# ==========================================
@bot.callback_query_handler(func=lambda call: call.data == "adm_cats")
def callback_adm_cats(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return

    with get_db() as conn:
        cats = conn.execute("SELECT id, name, is_visible FROM categories ORDER BY position ASC, id ASC").fetchall()

    text = f"📂 <b>Category Management</b>\n\nTotal Categories: {len(cats)}\nSelect a category to edit/delete or add a new one:"
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(types.InlineKeyboardButton("➕ Add New Category", callback_data="cat_add"))

    for c in cats:
        status = "👁️" if c["is_visible"] == 1 else "🙈"
        markup.add(types.InlineKeyboardButton(f"{status} {c['name']}", callback_data=f"cat_manage_{c['id']}"))

    markup.add(types.InlineKeyboardButton("🔙 Back to Admin", callback_data="adm_home"))
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "cat_add")
def callback_cat_add(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return

    markup = types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("❌ Cancel", callback_data="adm_cats"))
    msg = bot.send_message(
        call.message.chat.id,
        "✏️ <b>Enter the New Category Name:</b>\n(e.g. <code>📁 Movies & Series</code>)",
        reply_markup=markup
    )
    bot.register_next_step_handler(msg, process_add_category)


def process_add_category(message: types.Message):
    if not is_admin(message.from_user.id):
        return
    name = message.text.strip()
    if not name:
        bot.reply_to(message, "❌ Invalid category name.")
        return

    try:
        with get_db() as conn:
            conn.execute("INSERT INTO categories (name) VALUES (?)", (name,))
            conn.commit()
        bot.reply_to(
            message,
            f"✅ Category <b>{name}</b> added successfully!\nIt is now live in the /start menu.",
            reply_markup=types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("📂 View Categories", callback_data="adm_cats"))
        )
    except sqlite3.IntegrityError:
        bot.reply_to(message, "❌ A category with that name already exists.")


@bot.callback_query_handler(func=lambda call: call.data.startswith("cat_manage_"))
def callback_cat_manage(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return
    cat_id = int(call.data.split("_")[2])

    with get_db() as conn:
        cat = conn.execute("SELECT * FROM categories WHERE id = ?", (cat_id,)).fetchone()
        bot_count = conn.execute("SELECT COUNT(*) as count FROM bots WHERE category_id = ?", (cat_id,)).fetchone()["count"]

    if not cat:
        bot.answer_callback_query(call.id, "Category not found!")
        return

    vis_label = "Hide Category 🙈" if cat["is_visible"] == 1 else "Show Category 👁️"
    text = (
        f"📂 <b>Category Details:</b>\n\n"
        f"• <b>Name:</b> {cat['name']}\n"
        f"• <b>Bots Inside:</b> {bot_count}\n"
        f"• <b>Visibility:</b> {'Visible 👁️' if cat['is_visible'] == 1 else 'Hidden 🙈'}"
    )

    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("✏️ Rename", callback_data=f"cat_rename_{cat_id}"),
        types.InlineKeyboardButton(vis_label, callback_data=f"cat_toggle_{cat_id}"),
        types.InlineKeyboardButton("🗑️ Delete Category", callback_data=f"cat_del_{cat_id}"),
        types.InlineKeyboardButton("🔙 Back to Categories", callback_data="adm_cats")
    )
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("cat_toggle_"))
def callback_cat_toggle(call: types.CallbackQuery):
    cat_id = int(call.data.split("_")[2])
    with get_db() as conn:
        conn.execute("UPDATE categories SET is_visible = CASE WHEN is_visible = 1 THEN 0 ELSE 1 END WHERE id = ?", (cat_id,))
        conn.commit()
    bot.answer_callback_query(call.id, "Visibility updated!")
    callback_cat_manage(call)


@bot.callback_query_handler(func=lambda call: call.data.startswith("cat_rename_"))
def callback_cat_rename(call: types.CallbackQuery):
    cat_id = int(call.data.split("_")[2])
    msg = bot.send_message(call.message.chat.id, "✏️ Enter new name for this category:")
    bot.register_next_step_handler(msg, lambda m: process_rename_category(m, cat_id))


def process_rename_category(message: types.Message, cat_id: int):
    new_name = message.text.strip()
    if new_name:
        with get_db() as conn:
            conn.execute("UPDATE categories SET name = ? WHERE id = ?", (new_name, cat_id))
            conn.commit()
        bot.reply_to(
            message,
            "✅ Category renamed successfully!",
            reply_markup=types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("📂 Back to Categories", callback_data="adm_cats"))
        )


@bot.callback_query_handler(func=lambda call: call.data.startswith("cat_del_"))
def callback_cat_del(call: types.CallbackQuery):
    cat_id = int(call.data.split("_")[2])
    with get_db() as conn:
        conn.execute("DELETE FROM categories WHERE id = ?", (cat_id,))
        conn.commit()
    bot.answer_callback_query(call.id, "Category deleted!")
    callback_adm_cats(call)


# ==========================================
# ADMIN: BOT MANAGEMENT (ADD, EDIT, DELETE)
# ==========================================
@bot.callback_query_handler(func=lambda call: call.data == "adm_bots")
def callback_adm_bots(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return

    with get_db() as conn:
        bots = conn.execute("""
            SELECT b.id, b.name, b.is_visible, c.name as cat_name
            FROM bots b
            LEFT JOIN categories c ON b.category_id = c.id
            ORDER BY b.id DESC
        """).fetchall()

    text = f"🤖 <b>Bot Management</b>\n\nTotal Bots: {len(bots)}\nSelect a bot to edit/delete or add a new one:"
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(types.InlineKeyboardButton("➕ Add New Bot", callback_data="bot_add_step1"))

    for b in bots:
        vis = "👁️" if b["is_visible"] == 1 else "🙈"
        cat_info = f"({b['cat_name']})" if b['cat_name'] else "(No Category)"
        markup.add(types.InlineKeyboardButton(f"{vis} {b['name']} {cat_info}", callback_data=f"bot_manage_{b['id']}"))

    markup.add(types.InlineKeyboardButton("🔙 Back to Admin", callback_data="adm_home"))
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "bot_add_step1")
def callback_bot_add_step1(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return

    with get_db() as conn:
        cats = conn.execute("SELECT id, name FROM categories WHERE is_visible = 1").fetchall()

    if not cats:
        bot.answer_callback_query(call.id, "Pehele category banayein!", show_alert=True)
        bot.send_message(
            call.message.chat.id,
            "⚠️ <b>Koi category nahi mili!</b>\n\nBot add karne se pehle kripya <b>➕ Add Category</b> par click karke kam se kam ek category create karein.",
            reply_markup=types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("➕ Add Category", callback_data="cat_add"))
        )
        return

    admin_states[call.from_user.id] = {}
    markup = types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("❌ Cancel", callback_data="bot_add_cancel"))
    msg = bot.send_message(call.message.chat.id, "Step 1/3: <b>Bot ka Display Name bhejein:</b>\n(e.g. <code>File Streamer Bot ⚡</code>)", reply_markup=markup)
    bot.register_next_step_handler(msg, process_bot_name)


def process_bot_name(message: types.Message):
    if not is_admin(message.from_user.id):
        return
    admin_states[message.from_user.id] = {"name": message.text.strip()}
    markup = types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("❌ Cancel", callback_data="bot_add_cancel"))
    msg = bot.send_message(
        message.chat.id,
        "Step 2/3: <b>Bot ka Telegram Referral / Direct Link bhejein:</b>\n(e.g. <code>https://t.me/ExampleBot?start=ref123</code>)",
        reply_markup=markup
    )
    bot.register_next_step_handler(msg, process_bot_link)


def process_bot_link(message: types.Message):
    if not is_admin(message.from_user.id):
        return
    link = message.text.strip()
    if not (link.startswith("https://t.me/") or link.startswith("tg://")):
        msg = bot.send_message(message.chat.id, "⚠️ Invalid Link! Link <code>https://t.me/</code> se shuru hona chahiye. Dobara try karein:")
        bot.register_next_step_handler(msg, process_bot_link)
        return

    admin_states[message.from_user.id]["link"] = link

    with get_db() as conn:
        cats = conn.execute("SELECT id, name FROM categories WHERE is_visible = 1").fetchall()

    markup = types.InlineKeyboardMarkup(row_width=1)
    for c in cats:
        markup.add(types.InlineKeyboardButton(c["name"], callback_data=f"bot_sel_cat_{c['id']}"))
    markup.add(types.InlineKeyboardButton("❌ Cancel", callback_data="bot_add_cancel"))

    bot.send_message(message.chat.id, "Step 3/3: <b>Is bot ke liye Category select karein:</b>", reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("bot_sel_cat_"))
def callback_bot_sel_cat(call: types.CallbackQuery):
    cat_id = int(call.data.split("_")[3])
    state = admin_states.get(call.from_user.id)
    if not state or "name" not in state or "link" not in state:
        bot.answer_callback_query(call.id, "Session expired. Dobara try karein.")
        return

    state["category_id"] = cat_id

    with get_db() as conn:
        cat = conn.execute("SELECT name FROM categories WHERE id = ?", (cat_id,)).fetchone()
    cat_name = cat["name"] if cat else "Unknown"
    state["cat_name"] = cat_name

    text = (
        "🔍 <b>PREVIEW & CONFIRMATION</b>\n\n"
        f"• <b>Bot Name:</b> {state['name']}\n"
        f"• <b>Referral Link:</b> {state['link']}\n"
        f"• <b>Category:</b> {cat_name}\n\n"
        "Kya aap is bot ko save aur publish karna chahte hain?"
    )

    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("✅ Confirm & Save", callback_data="bot_add_confirm"),
        types.InlineKeyboardButton("❌ Cancel", callback_data="bot_add_cancel")
    )
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "bot_add_confirm")
def callback_bot_add_confirm(call: types.CallbackQuery):
    state = admin_states.pop(call.from_user.id, None)
    if not state:
        bot.answer_callback_query(call.id, "No pending bot to save.")
        return

    with get_db() as conn:
        conn.execute(
            "INSERT INTO bots (category_id, name, link) VALUES (?, ?, ?)",
            (state["category_id"], state["name"], state["link"])
        )
        conn.commit()

    bot.edit_message_text(
        f"🎉 <b>Bot Successfully Saved!</b>\n\n<b>{state['name']}</b> has been published under <b>{state['cat_name']}</b>.",
        call.message.chat.id,
        call.message.message_id,
        reply_markup=types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("🤖 Back to Bot Management", callback_data="adm_bots"))
    )


@bot.callback_query_handler(func=lambda call: call.data == "bot_add_cancel")
def callback_bot_add_cancel(call: types.CallbackQuery):
    admin_states.pop(call.from_user.id, None)
    bot.edit_message_text(
        "❌ Action canceled.",
        call.message.chat.id,
        call.message.message_id,
        reply_markup=types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("🔙 Back to Admin", callback_data="adm_home"))
    )


@bot.callback_query_handler(func=lambda call: call.data.startswith("bot_manage_"))
def callback_bot_manage(call: types.CallbackQuery):
    bot_id = int(call.data.split("_")[2])
    with get_db() as conn:
        b = conn.execute(
            "SELECT b.*, c.name as cat_name FROM bots b LEFT JOIN categories c ON b.category_id = c.id WHERE b.id = ?",
            (bot_id,)
        ).fetchone()

    if not b:
        bot.answer_callback_query(call.id, "Bot not found!")
        return

    text = (
        f"🤖 <b>Bot Details:</b>\n\n"
        f"• <b>Name:</b> {b['name']}\n"
        f"• <b>Link:</b> {b['link']}\n"
        f"• <b>Category:</b> {b['cat_name'] or 'None'}\n"
        f"• <b>Status:</b> {'Visible 👁️' if b['is_visible'] == 1 else 'Hidden 🙈'}"
    )

    vis_label = "Hide 🙈" if b['is_visible'] == 1 else "Show 👁️"
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("✏️ Edit Link", callback_data=f"bot_editlink_{bot_id}"),
        types.InlineKeyboardButton(vis_label, callback_data=f"bot_toggle_{bot_id}"),
        types.InlineKeyboardButton("🗑️ Delete Bot", callback_data=f"bot_del_{bot_id}"),
        types.InlineKeyboardButton("🔙 Back to Bots", callback_data="adm_bots")
    )
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("bot_toggle_"))
def callback_bot_toggle(call: types.CallbackQuery):
    bot_id = int(call.data.split("_")[2])
    with get_db() as conn:
        conn.execute("UPDATE bots SET is_visible = CASE WHEN is_visible = 1 THEN 0 ELSE 1 END WHERE id = ?", (bot_id,))
        conn.commit()
    bot.answer_callback_query(call.id, "Status updated!")
    callback_bot_manage(call)


@bot.callback_query_handler(func=lambda call: call.data.startswith("bot_editlink_"))
def callback_bot_editlink(call: types.CallbackQuery):
    bot_id = int(call.data.split("_")[2])
    msg = bot.send_message(call.message.chat.id, "✏️ Enter new referral link:")
    bot.register_next_step_handler(msg, lambda m: process_bot_new_link(m, bot_id))


def process_bot_new_link(message: types.Message, bot_id: int):
    new_link = message.text.strip()
    if new_link.startswith("http"):
        with get_db() as conn:
            conn.execute("UPDATE bots SET link = ? WHERE id = ?", (new_link, bot_id))
            conn.commit()
        bot.reply_to(
            message,
            "✅ Referral link updated successfully!",
            reply_markup=types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("🤖 Back to Bots", callback_data="adm_bots"))
        )


@bot.callback_query_handler(func=lambda call: call.data.startswith("bot_del_"))
def callback_bot_del(call: types.CallbackQuery):
    bot_id = int(call.data.split("_")[2])
    with get_db() as conn:
        conn.execute("DELETE FROM bots WHERE id = ?", (bot_id,))
        conn.commit()
    bot.answer_callback_query(call.id, "Bot deleted!")
    callback_adm_bots(call)


# ==========================================
# ADMIN: MANAGE ADMINS (PRIMARY SUPER ADMIN ONLY)
# ==========================================
@bot.callback_query_handler(func=lambda call: call.data == "adm_admins")
def callback_adm_admins(call: types.CallbackQuery):
    if not is_primary_admin(call.from_user.id):
        bot.answer_callback_query(call.id, "⛔ Only Primary Super Admin can manage administrators!", show_alert=True)
        return

    with get_db() as conn:
        admins = conn.execute(
            "SELECT user_id, role, label FROM admins ORDER BY CASE WHEN role = 'primary' THEN 1 WHEN role = 'super' THEN 2 ELSE 3 END, user_id ASC"
        ).fetchall()

    text = "👥 <b>Manage Administrators</b>\n\nAdd, edit, promote, or remove bot admins:"
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(types.InlineKeyboardButton("➕ Add New Admin", callback_data="admin_add_step1"))

    for a in admins:
        badge = "👑 Primary" if a["role"] == "primary" else ("⚡ Super" if a["role"] == "super" else "🛡️ Admin")
        label = a["label"] or f"User {a['user_id']}"
        markup.add(types.InlineKeyboardButton(f"{badge} | {label} ({a['user_id']})", callback_data=f"admin_view_{a['user_id']}"))

    markup.add(types.InlineKeyboardButton("🔙 Back to Admin", callback_data="adm_home"))
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "admin_add_step1")
def callback_admin_add_step1(call: types.CallbackQuery):
    if not is_primary_admin(call.from_user.id):
        return

    admin_states[call.from_user.id] = {}
    msg = bot.send_message(
        call.message.chat.id,
        "Step 1/2: <b>Enter the Telegram User ID of the new admin:</b>\n(e.g. <code>123456789</code>)"
    )
    bot.register_next_step_handler(msg, process_admin_add_id)


def process_admin_add_id(message: types.Message):
    if not is_primary_admin(message.from_user.id):
        return

    text = message.text.strip()
    if not text.isdigit():
        msg = bot.reply_to(message, "❌ Invalid ID! Please send numbers only. Try again:")
        bot.register_next_step_handler(msg, process_admin_add_id)
        return

    target_id = int(text)
    if target_id == PRIMARY_SUPER_ADMIN_ID:
        bot.reply_to(message, "⚠️ This account is already the Primary Super Admin.")
        return

    admin_states[message.from_user.id] = {"target_id": target_id}

    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("🛡️ Admin", callback_data="admin_setrole_admin"),
        types.InlineKeyboardButton("⚡ Super Admin", callback_data="admin_setrole_super"),
        types.InlineKeyboardButton("❌ Cancel", callback_data="adm_admins")
    )
    bot.send_message(message.chat.id, f"Step 2/2: Select role for <code>{target_id}</code>:", reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("admin_setrole_"))
def callback_admin_setrole(call: types.CallbackQuery):
    if not is_primary_admin(call.from_user.id):
        return

    role = call.data.replace("admin_setrole_", "")
    state = admin_states.pop(call.from_user.id, None)
    if not state or "target_id" not in state:
        bot.answer_callback_query(call.id, "Session expired. Try again.")
        return

    target_id = state["target_id"]
    with get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO admins (user_id, role, label) VALUES (?, ?, ?)",
            (target_id, role, f"Admin {target_id}")
        )
        conn.commit()

    bot.edit_message_text(
        f"🎉 <b>Administrator Added!</b>\n\n• User ID: <code>{target_id}</code>\n• Role: {role.capitalize()}",
        call.message.chat.id,
        call.message.message_id,
        reply_markup=types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("👥 Back to Manage Admins", callback_data="adm_admins"))
    )


@bot.callback_query_handler(func=lambda call: call.data.startswith("admin_view_"))
def callback_admin_view(call: types.CallbackQuery):
    if not is_primary_admin(call.from_user.id):
        return

    target_id = int(call.data.split("_")[2])
    with get_db() as conn:
        adm = conn.execute("SELECT * FROM admins WHERE user_id = ?", (target_id,)).fetchone()

    if not adm:
        bot.answer_callback_query(call.id, "Admin not found.")
        return

    role_label = "👑 Primary Super Admin" if adm["role"] == "primary" else ("⚡ Super Admin" if adm["role"] == "super" else "🛡️ Admin")
    text = (
        f"👤 <b>Administrator Details</b>\n\n"
        f"• <b>User ID:</b> <code>{adm['user_id']}</code>\n"
        f"• <b>Role:</b> {role_label}\n"
    )

    markup = types.InlineKeyboardMarkup(row_width=2)
    if adm["user_id"] != PRIMARY_SUPER_ADMIN_ID:
        toggle_role = "admin" if adm["role"] == "super" else "super"
        toggle_label = "Demote to Admin" if adm["role"] == "super" else "Promote to Super Admin ⚡"
        markup.add(
            types.InlineKeyboardButton(toggle_label, callback_data=f"admin_toggle_{adm['user_id']}_{toggle_role}"),
            types.InlineKeyboardButton("🗑️ Remove Admin", callback_data=f"admin_del_{adm['user_id']}")
        )

    markup.add(types.InlineKeyboardButton("🔙 Back", callback_data="adm_admins"))
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("admin_toggle_"))
def callback_admin_toggle(call: types.CallbackQuery):
    if not is_primary_admin(call.from_user.id):
        return

    parts = call.data.split("_")
    target_id = int(parts[2])
    new_role = parts[3]

    if target_id == PRIMARY_SUPER_ADMIN_ID:
        bot.answer_callback_query(call.id, "Primary Super Admin ko modify nahi kiya ja sakta.")
        return

    with get_db() as conn:
        conn.execute("UPDATE admins SET role = ? WHERE user_id = ?", (new_role, target_id))
        conn.commit()

    bot.answer_callback_query(call.id, f"Role changed to {new_role}!")
    callback_adm_admins(call)


@bot.callback_query_handler(func=lambda call: call.data.startswith("admin_del_"))
def callback_admin_del(call: types.CallbackQuery):
    if not is_primary_admin(call.from_user.id):
        return

    target_id = int(call.data.split("_")[2])
    if target_id == PRIMARY_SUPER_ADMIN_ID:
        bot.answer_callback_query(call.id, "Primary Super Admin cannot be removed!", show_alert=True)
        return

    with get_db() as conn:
        conn.execute("DELETE FROM admins WHERE user_id = ?", (target_id,))
        conn.commit()

    bot.answer_callback_query(call.id, "Administrator removed.")
    callback_adm_admins(call)


# ==========================================
# ADMIN: FORCE JOIN MANAGEMENT
# ==========================================
@bot.callback_query_handler(func=lambda call: call.data == "adm_fj")
def callback_adm_fj(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return

    is_enabled = get_setting("force_join_enabled", "0") == "1"
    status_label = "🔴 Enabled (Click to Disable)" if is_enabled else "🟢 Disabled (Click to Enable)"

    with get_db() as conn:
        channels = conn.execute("SELECT * FROM force_channels").fetchall()

    text = (
        "📢 <b>Force Join Management</b>\n\n"
        f"• <b>Status:</b> {'Active' if is_enabled else 'Inactive'}\n"
        f"• <b>Channels Count:</b> {len(channels)}\n\n"
        "Users must join these channels before accessing referral bots."
    )

    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton(status_label, callback_data="fj_toggle"),
        types.InlineKeyboardButton("➕ Add Channel", callback_data="fj_add")
    )
    for ch in channels:
        markup.add(types.InlineKeyboardButton(f"🗑️ Remove: {ch['title']}", callback_data=f"fj_del_{ch['id']}"))

    markup.add(types.InlineKeyboardButton("🔙 Back to Admin", callback_data="adm_home"))
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "fj_toggle")
def callback_fj_toggle(call: types.CallbackQuery):
    curr = get_setting("force_join_enabled", "0")
    set_setting("force_join_enabled", "0" if curr == "1" else "1")
    callback_adm_fj(call)


@bot.callback_query_handler(func=lambda call: call.data == "fj_add")
def callback_fj_add(call: types.CallbackQuery):
    msg = bot.send_message(
        call.message.chat.id,
        "Step 1/3: <b>Enter Channel Username or ID:</b>\n(e.g. <code>@MyChannel</code> or <code>-1001234567890</code>)\n\n<i>Make sure the bot is an Admin in the channel first!</i>"
    )
    bot.register_next_step_handler(msg, process_fj_id)


def process_fj_id(message: types.Message):
    ch_id = message.text.strip()
    admin_states[message.from_user.id] = {"channel_id": ch_id}
    msg = bot.send_message(message.chat.id, "Step 2/3: <b>Enter Channel Title:</b> (e.g. <code>Official Updates</code>)")
    bot.register_next_step_handler(msg, process_fj_title)


def process_fj_title(message: types.Message):
    admin_states[message.from_user.id]["title"] = message.text.strip()
    msg = bot.send_message(message.chat.id, "Step 3/3: <b>Enter Channel Invite Link:</b> (e.g. <code>https://t.me/MyChannel</code>)")
    bot.register_next_step_handler(msg, process_fj_link)


def process_fj_link(message: types.Message):
    state = admin_states.pop(message.from_user.id, None)
    if not state:
        return

    link = message.text.strip()
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO force_channels (channel_id, title, invite_link) VALUES (?, ?, ?)",
                (state["channel_id"], state["title"], link)
            )
            conn.commit()
        bot.reply_to(message, f"✅ Channel <b>{state['title']}</b> added to Force Join!", reply_markup=types.InlineKeyboardMarkup().add(
            types.InlineKeyboardButton("📢 Back to Force Join", callback_data="adm_fj")
        ))
    except sqlite3.IntegrityError:
        bot.reply_to(message, "❌ That channel is already added.")


@bot.callback_query_handler(func=lambda call: call.data.startswith("fj_del_"))
def callback_fj_del(call: types.CallbackQuery):
    fid = int(call.data.split("_")[2])
    with get_db() as conn:
        conn.execute("DELETE FROM force_channels WHERE id = ?", (fid,))
        conn.commit()
    bot.answer_callback_query(call.id, "Channel removed from Force Join.")
    callback_adm_fj(call)


# ==========================================
# ADMIN: BRANDING & CUSTOM TEXT
# ==========================================
@bot.callback_query_handler(func=lambda call: call.data == "adm_text")
def callback_adm_text(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return

    text = "🎨 <b>Customization & Branding</b>\n\nChoose what text you want to edit:"
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("✏️ Edit Welcome Heading", callback_data="edit_txt_welcome_title"),
        types.InlineKeyboardButton("✏️ Edit Description & Branding", callback_data="edit_txt_welcome_desc"),
        types.InlineKeyboardButton("✏️ Edit Footer Text", callback_data="edit_txt_welcome_footer"),
        types.InlineKeyboardButton("✏️ Edit Maintenance Message", callback_data="edit_txt_maintenance_msg"),
        types.InlineKeyboardButton("🔙 Back to Admin", callback_data="adm_home")
    )
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data.startswith("edit_txt_"))
def callback_edit_txt(call: types.CallbackQuery):
    key = call.data.replace("edit_txt_", "")
    current_val = get_setting(key)
    msg = bot.send_message(
        call.message.chat.id,
        f"Current value for <code>{key}</code>:\n\n<blockquote>{current_val}</blockquote>\n\n<b>Send new text (HTML allowed):</b>"
    )
    bot.register_next_step_handler(msg, lambda m: process_update_setting(m, key))


def process_update_setting(message: types.Message, key: str):
    new_text = message.text.strip()
    set_setting(key, new_text)
    bot.reply_to(
        message,
        "✅ <b>Setting Updated!</b>",
        reply_markup=types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("🔙 Back to Customization", callback_data="adm_text"))
    )


# ==========================================
# ADMIN: STATS & BROADCAST
# ==========================================
@bot.callback_query_handler(func=lambda call: call.data == "adm_stats")
def callback_adm_stats(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return

    with get_db() as conn:
        total_users = conn.execute("SELECT COUNT(*) as count FROM users").fetchone()["count"]
        total_cats = conn.execute("SELECT COUNT(*) as count FROM categories").fetchone()["count"]
        total_bots = conn.execute("SELECT COUNT(*) as count FROM bots").fetchone()["count"]

    text = (
        "📊 <b>MOHIT FZX HUB ANALYTICS</b>\n\n"
        f"• 👥 <b>Total Users:</b> {total_users}\n"
        f"• 📂 <b>Total Categories:</b> {total_cats}\n"
        f"• 🤖 <b>Total Referral Bots:</b> {total_bots}\n"
    )
    markup = types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("🔙 Back to Admin", callback_data="adm_home"))
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data == "adm_broadcast")
def callback_adm_broadcast(call: types.CallbackQuery):
    if not is_admin(call.from_user.id):
        return

    msg = bot.send_message(call.message.chat.id, "📢 <b>Send your broadcast message:</b>\n(Text, photo, or forwarded message)")
    bot.register_next_step_handler(msg, process_broadcast_message)


def process_broadcast_message(message: types.Message):
    if not is_admin(message.from_user.id):
        return

    with get_db() as conn:
        users = conn.execute("SELECT user_id FROM users").fetchall()

    sent = 0
    failed = 0
    progress_msg = bot.send_message(message.chat.id, f"🚀 Broadcasting to {len(users)} users...")

    for u in users:
        try:
            bot.copy_message(chat_id=u["user_id"], from_chat_id=message.chat.id, message_id=message.message_id)
            sent += 1
        except Exception:
            failed += 1

    bot.edit_message_text(
        f"✅ <b>Broadcast Completed!</b>\n\n• Successfully Sent: {sent}\n• Failed/Blocked: {failed}",
        message.chat.id,
        progress_msg.message_id,
        reply_markup=types.InlineKeyboardMarkup().add(types.InlineKeyboardButton("🔙 Back to Admin", callback_data="adm_home"))
    )


# ==========================================
# BOT STARTUP
# ==========================================
if __name__ == "__main__":
    bot.infinity_polling(allowed_updates=["message", "callback_query"])
