import telebot
from telebot import types
import sqlite3
import random
import string
import time
from datetime import datetime, date, timedelta
from faker import Faker
import requests

# ================= CONFIG =================
TOKEN = "8804014961:AAEbjnvN5Q8Vwzgmv2pYDaWvMsLL-31G7xM"
ADMIN_ID = 8254642168 
bot = telebot.TeleBot(TOKEN, parse_mode="HTML")
DB_NAME = "tanjim_v64.db"

# স্টেট ট্র্যাকিং ডিকশনারি
user_last_task_msg = {}
user_temp_cookie_data = {}
admin_state = {}
user_task_track = {}
user_message_track = {}
user_generated_info = {} 

# ================= ল্যাঙ্গুয়েজ ডাটা =================
STRINGS = {
    'en': {
        'tasks': "📋 Tasks", 'bal': "💰 Balance", 'profile': "👤 Profile", 
        'lang': "🌐 Language", 'ref': "👥 My Referrals", 'wd': "📤 Withdraw", 
        'top': "🏆 Top", 'cancel': "❌ Cancel"
    },
    'bn': {
        'tasks': "📋 Tasks", 'bal': "💰 Balance", 'profile': "👤 Profile", 
        'lang': "🌐 Language", 'ref': "👥 My Referrals", 'wd': "📤 Withdraw", 
        'top': "🏆 Top", 'cancel': "❌ বাতিল"
    }
}

# ================= DATABASE INITIALIZATION =================
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute('''CREATE TABLE IF NOT EXISTS users 
                   (u_id INTEGER PRIMARY KEY, name TEXT, username TEXT, balance REAL DEFAULT 0.0, 
                    total_earn REAL DEFAULT 0.0, tasks_done INTEGER DEFAULT 0, 
                    reviews INTEGER DEFAULT 0, ref_by INTEGER, joined TEXT, lang TEXT DEFAULT 'en', status TEXT DEFAULT 'active')''')
    cur.execute('''CREATE TABLE IF NOT EXISTS tasks 
                   (id INTEGER PRIMARY KEY AUTOINCREMENT, u_id INTEGER, details TEXT, status TEXT DEFAULT 'Pending')''')
    cur.execute('''CREATE TABLE IF NOT EXISTS withdraws 
                   (id INTEGER PRIMARY KEY AUTOINCREMENT, u_id INTEGER, username TEXT, amount REAL, 
                    method TEXT, address TEXT, status TEXT DEFAULT 'Pending', time TEXT)''')
    
    # টাস্ক রেট সেভ রাখার জন্য সেটিংস টেবিল
    cur.execute('''CREATE TABLE IF NOT EXISTS settings 
                   (key TEXT PRIMARY KEY, value REAL)''')
    
    # ডিফল্ট রেট ইনসার্ট করা (যদি আগে থেকে না থাকে)
    cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('rate_cookies', 0.0330)")
    cur.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('rate_2fa', 0.0170)")
    
    cur.execute("PRAGMA table_info(users)")
    columns = [col[1] for col in cur.fetchall()]
    
    if 'lang' not in columns:
        cur.execute("ALTER TABLE users ADD COLUMN lang TEXT DEFAULT 'en'")
    if 'status' not in columns:
        cur.execute("ALTER TABLE users ADD COLUMN status TEXT DEFAULT 'active'")
        
    conn.commit()
    conn.close()

init_db()

# ================= GET TASK RATES FROM DB =================
def get_task_rates():
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("SELECT key, value FROM settings")
    rows = cur.fetchall()
    conn.close()
    rates = {row[0]: row[1] for row in rows}
    # ব্যাকআপ হিসেবে যদি কোনো কারণে ডাটা না পায়
    if 'rate_cookies' not in rates: rates['rate_cookies'] = 0.0330
    if 'rate_2fa' not in rates: rates['rate_2fa'] = 0.0170
    return rates

# ================= HELPER FUNCTIONS =================
def get_user_lang(uid):
    try:
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT lang FROM users WHERE u_id=?", (uid,))
        res = cur.fetchone()
        conn.close()
        return res[0] if res and res[0] else 'en'
    except Exception:
        return 'en'

def is_banned(uid):
    try:
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT status FROM users WHERE u_id=?", (uid,))
        res = cur.fetchone()
        conn.close()
        return res and res[0] == 'banned'
    except Exception:
        return False
# ================= KEYBOARDS =================
def main_menu(uid):
    l = get_user_lang(uid)
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row(STRINGS[l]['bal'], STRINGS[l]['tasks'])         
    markup.row(STRINGS[l]['wd'], STRINGS[l]['profile'])        
    markup.row(STRINGS[l]['top'])                              
    markup.row(STRINGS[l]['ref'], STRINGS[l]['lang'])          
    if uid == ADMIN_ID:
        markup.row("🛠 Admin Panel")
    return markup

def admin_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("📊 Bot Stats", callback_data="bot_stats"),
        types.InlineKeyboardButton("👥 Total Users", callback_data="total_users")
    )
    markup.add(
        types.InlineKeyboardButton("📋 Pending Tasks List", callback_data="view_pending_tasks"), # নতুন বাটন ইন্ডিভিজুয়াল টাস্ক এপ্রুভ করার জন্য
        types.InlineKeyboardButton("📋 Pending Tasks Count", callback_data="pending_tasks")
    )
    markup.add(
        types.InlineKeyboardButton("✅ Approved Tasks", callback_data="approved_tasks"),
        types.InlineKeyboardButton("❌ Rejected Tasks", callback_data="rejected_tasks")
    )
    markup.add(
        types.InlineKeyboardButton("💸 Withdraw Requests", callback_data="withdraw_requests")
    )
    markup.add(
        types.InlineKeyboardButton("💰 Add Balance", callback_data="add_balance"),
        types.InlineKeyboardButton("➖ Remove Balance", callback_data="remove_balance")
    )
    markup.add(
        types.InlineKeyboardButton("🚫 Ban User", callback_data="ban_user"),
        types.InlineKeyboardButton("✅ Unban User", callback_data="unban_user")
    )
    markup.add(
        types.InlineKeyboardButton("🔍 Search User", callback_data="search_user"),
        types.InlineKeyboardButton("📢 Broadcast Message", callback_data="broadcast")
    )
    markup.add(
        types.InlineKeyboardButton("⚙️ Task Settings", callback_data="task_settings"),
        types.InlineKeyboardButton("💲 Change Rates", callback_data="change_rates") # এই বাটনটি দিয়ে রেট চেঞ্জ হবে
    )
    markup.add(
        types.InlineKeyboardButton("🎁 Give Bonus", callback_data="give_bonus"),
        types.InlineKeyboardButton("📝 Task History", callback_data="task_history")
    )
    markup.add(
        types.InlineKeyboardButton("📈 Earnings Report", callback_data="earnings_report"),
        types.InlineKeyboardButton("🔔 System Logs", callback_data="admin_logs")
    )
    markup.add(
        types.InlineKeyboardButton("📱 2FA Export Options", callback_data="exp_2fa_menu"),
        types.InlineKeyboardButton("🍪 Cookie Export Options", callback_data="exp_cookie_menu")
    )
    markup.add(
        types.InlineKeyboardButton("✅ Bulk Success Tasks", callback_data="admin_bulk_success"),
        types.InlineKeyboardButton("❌ Bulk Reject Tasks", callback_data="admin_bulk_reject")
    )
    markup.add(
        types.InlineKeyboardButton("❌ Close Panel", callback_data="back_home")
    )
    return markup

def change_rates_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("🍪 Change Cookies Rate", callback_data="set_rate_cookies"),
        types.InlineKeyboardButton("🔑 Change 2FA Rate", callback_data="set_rate_2fa"),
        types.InlineKeyboardButton("⬅️ Back to Control Panel", callback_data="admin_main_menu")
    )
    return markup

def export_2fa_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("👤 Only Username", callback_data="exp_2fa_user"),
        types.InlineKeyboardButton("🔑 Only Password", callback_data="exp_2fa_pass"),
        types.InlineKeyboardButton("🛡️ Only 2FA Key", callback_data="exp_2fa_key"),
        types.InlineKeyboardButton("📦 Full Data (All)", callback_data="exp_2fa_all")
    )
    markup.add(types.InlineKeyboardButton("⬅️ Back to Main", callback_data="admin_main_menu"))
    return markup

def export_cookie_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("👤 Only Username", callback_data="exp_cook_user"),
        types.InlineKeyboardButton("🔑 Only Password", callback_data="exp_cook_pass"),
        types.InlineKeyboardButton("🍪 Only Cookies", callback_data="exp_cook_val"),
        types.InlineKeyboardButton("📦 Full Data (All)", callback_data="exp_cook_all")
    )
    markup.add(types.InlineKeyboardButton("⬅️ Back to Main", callback_data="admin_main_menu"))
    return markup

def refer_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(types.InlineKeyboardButton("📨 Invite Friends", switch_inline_query="Join and Earn!"),
               types.InlineKeyboardButton("📊 Referral Stats", callback_data="ref_stats"))
    markup.add(types.InlineKeyboardButton("👥 My Referrals", callback_data="my_refs"),
               types.InlineKeyboardButton("💰 Commission Info", callback_data="com_info"))
    markup.add(types.InlineKeyboardButton("❌ Cancel", callback_data="back_home"))
    return markup

def lang_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(types.InlineKeyboardButton("🇧🇩 বাংলা", callback_data="lang_bn"),
               types.InlineKeyboardButton("🇺🇸 English", callback_data="lang_en"))
    markup.add(types.InlineKeyboardButton("❌ Cancel", callback_data="back_home"))
    return markup

# ================= DATA GENERATORS =================
fake = Faker()

def generate_user_data():
    stylish_fonts = ["𝓕𝓪𝓷𝓬𝔂", "𝒮𝓉𝓎𝓁𝒾𝒮𝒽", "𝔸𝕖𝕤𝕥𝕙𝕖𝕥𝕚𝕔", "𝔖𝔱𝔶𝔫𝔦𝔰𝔥", "𝓢𝓽𝔂𝓵𝓲𝓼𝓱"]
    emojis = ["🌸", "✨", "🎀", "🌙", "👑", "🍭", "🦋", "💎", "⚡️", "🍁", "🔥", "🦄", "🍀", "🌟", "🌻", "🎨", "🌊", "💫", "🍒", "🍓", "🍑", "🧊", "🧸", "🌌", "🍧", "🍩", "🍬", "🦊", "⚡", "🐾"]

    raw_name = fake.name()
    if random.choice([True, False]):
        name = f"{random.choice(stylish_fonts)} {raw_name}"
    else:
        name = raw_name

    if random.choice([True, True, False]): 
        num_emojis = random.randint(1, 3)
        selected_emojis = "".join(random.sample(emojis, num_emojis))
        name = f"{selected_emojis} {name} {selected_emojis}"
    
    first_part = random.choice(["iam", "the", "its", "real", "official", "pure", "mr", "miss"])
    second_part = fake.first_name().lower()
    random_num = str(random.randint(10000, 999999))
    username = f"{first_part}_{second_part}_{random_num}"
    
    password = ''.join(random.choices(string.ascii_letters + string.digits, k=12))
    bday = fake.date_of_birth(minimum_age=18, maximum_age=35)
    birthday_str = bday.strftime('%B %d, %Y')
    
    return name, username, password, birthday_str
# ================= HANDLERS =================
@bot.message_handler(commands=['start'])
def start(message):
    uid = message.from_user.id
    if is_banned(uid): return
    name = message.from_user.first_name
    username = f"@{message.from_user.username}" if message.from_user.username else "N/A"
    date_now = datetime.now().strftime("%d %B %Y")
    
    ref_id = None
    if len(message.text.split()) > 1:
        ref_id = message.text.split()[1]

    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("INSERT OR IGNORE INTO users (u_id, name, username, joined, ref_by, lang, status) VALUES (?,?,?,?,?,?, 'active')", 
                (uid, name, username, date_now, ref_id, 'en'))
    conn.commit()
    conn.close()

    welcome = (
        "👋 <b>Welcome!</b>\n\n"
        "ℹ️ This bot helps you earn money by completing simple and easy tasks.\n\n"
        "💰 Complete tasks correctly and earn rewards.\n\n"
        "⚠️ <b>WARNING:</b>\n"
        "Multi-accounts or fake activity is strictly prohibited. If detected, your account will be permanently banned without notice.\n\n"
        "📌 <b>Important:</b>\n"
        "By using this bot, you automatically agree to our Terms of Use and Privacy Policy.\n\n"
        "👉 <b>Terms & Privacy:</b>\n"
        "https://telegra.ph/Terms-of-Use-05-12-4"
    )
    bot.send_message(message.chat.id, welcome, reply_markup=main_menu(uid), parse_mode="HTML")

@bot.message_handler(func=lambda m: True)
def handle_text(message):
    uid = message.from_user.id
    if is_banned(uid): return
    l = get_user_lang(uid)
    rates = get_task_rates() # কারেন্ট রেট ডেটাবেজ থেকে লোড করা হচ্ছে
    
    if message.text == "📹 Video instruction":
        bot.send_message(message.chat.id, "📺 <b>Click below to watch the instruction video:</b>\n\nhttps://youtu.be/Tepjh_lKpZs", parse_mode="HTML")
        return

    if message.text == "🛠 Admin Panel" and uid == ADMIN_ID:
        bot.send_message(message.chat.id, "⚙️ <b>Welcome to Admin Control Panel:</b>", reply_markup=admin_keyboard(), parse_mode="HTML")
        return

    if message.text == STRINGS[l]['tasks']:
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
        markup.add(f"📱 Create Inst (Cookies) — (${rates['rate_cookies']:.4f})")
        markup.add(f"📱 Create Inst (2FA) — (${rates['rate_2fa']:.4f})")
        markup.add(STRINGS[l]['cancel'])
        bot.send_message(message.chat.id, "👇 Please select a task:", reply_markup=markup)

    elif message.text == STRINGS[l]['lang']:
        bot.send_message(message.chat.id, "🌐 <b>Select your preferred language:</b>", reply_markup=lang_menu(), parse_mode="HTML")

    elif "Create Inst (Cookies)" in message.text:
        user_task_track[uid] = "cookies"
        text = (
            "⏳ <b>Review Time: 24 Hours</b> ⏳\n"
            f"📋 <b>Task: 📱 Create Inst (Cookies) — (${rates['rate_cookies']:.4f})</b>\n\n"
            "📄 <b>Description:</b>\n"
            "In this task, you are required to create a new Instagram account using the specific details provided by the bot. After the account is created, you must extract the Cookies and submit them.\n\n"
            "🔐 <b>REQUIRED:</b>\n"
            "You must use the provided Credentials (Login Info) only. Extract the Valid Cookies once the account setup is complete. The account must be fully verified and active.\n\n"
            "📌 <b>Task Flow:</b>\n"
            "• Get the Details from the bot.\n"
            "• Create the Instagram account using those details.\n"
            "• Extract the Account Cookies.\n"
            "• Submit the report by clicking Cookies Submitted."
        )
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
        markup.add("🍪 Start Task")
        markup.add("❌ Cancel")
        bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode="HTML")

    elif "Create Inst (2FA)" in message.text:
        user_task_track[uid] = "2fa"
        text = (
            f"📱 <b>Create Inst (2FA) (${rates['rate_2fa']:.4f})</b>\n"
            "⏳ <b>Review time: 64 min</b> ⏳\n\n"
            "📋 <b>Task: 📱 Create Inst (2FA)</b>\n\n"
            "📄 <b>Description:</b> In this task, you must create a new Inst acc using only a real mobile device.\n\n"
            "🔐 <b>REQUIRED!</b>\n"
            "You must use the information provided by the Telegram bot to register.\n\n"
            "After registration:\n"
            "👉 No need to send any info\n"
            "✅ Just click the <b>Account Registered</b> button"
        )
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
        markup.add("▶️ Start")
        markup.add("📹 Video instruction")
        markup.add("❌ Cancel")
        bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode="HTML")

    elif message.text == "🍪 Start Task":
        checking_msg = bot.send_message(message.chat.id, "⏳ <i>Checking system availability... Please wait...</i>", parse_mode="HTML")
        try:
            target_url = "http://skysysx.net/e/boss"
            web_response = requests.get(target_url, timeout=8)
            web_content = web_response.text
            
            if "Buyer API Offline" in web_content or "Submissions are locked" in web_content or "买家 API 已离线" in web_content:
                lock_text = (
                    "⚠️ <b>Submissions are currently locked!</b>\n\n"
                    "The system/buyer's API is currently unreachable or degraded. "
                    "Please wait, the system will unlock automatically when the API recovers.\n\n"
                    "Please try again after some time. Thank you!"
                )
                bot.edit_message_text(lock_text, chat_id=message.chat.id, message_id=checking_msg.message_id, parse_mode="HTML")
                bot.send_message(message.chat.id, "🏠 Returning to the main menu...", reply_markup=main_menu(uid))
                return
                
        except Exception:
            bot.edit_message_text("⚠️ <b>System Server is currently busy or down.</b> Please try again later.", chat_id=message.chat.id, message_id=checking_msg.message_id)
            return

        bot.delete_message(message.chat.id, checking_msg.message_id)
        
        acc_name, acc_username, acc_password, acc_birthday = generate_user_data()
        user_generated_info[uid] = {"username": acc_username, "password": acc_password}
        
        text = (
            "🔐 <b>Create Account Details (Cookies Task)</b>\n"
            "👆 <i>Tap on any detail to copy it!</i>\n\n"
            f"👤 <b>Name:</b> <code>{acc_name}</code>\n"
            f"🆔 <b>Username:</b> <code>{acc_username}</code>\n"
            f"🔑 <b>Password:</b> <code>{acc_password}</code>\n"
            f"🎂 <b>Birthday:</b> <code>{acc_birthday}</code>\n\n"
            "👇 <b>Next Step:</b> Please create the account using these details, extract the cookies, and send/paste the cookies here."
        )
        
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
        markup.add("❓ How to set up Cookies?")
        markup.add("❌ Cancel")
        
        msg = bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode="HTML")
        user_message_track[uid] = msg.message_id
        bot.register_next_step_handler(msg, process_uploaded_cookies)

    elif message.text == "▶️ Start":
        acc_name, acc_username, acc_password, acc_birthday = generate_user_data()
        user_temp_cookie_data[uid] = {'login': acc_username, 'pw': acc_password}
        text = (
            "🔐 <b>Create Account Details</b>\n"
            "👆 <i>Tap on any detail to copy it!</i>\n\n"
            f"👤 <b>Name:</b> <code>{acc_name}</code>\n"
            f"🆔 <b>Username:</b> <code>{acc_username}</code>\n"
            f"🔑 <b>Password:</b> <code>{acc_password}</code>\n"
            f"🎂 <b>Birthday:</b> <code>{acc_birthday}</code>\n\n"
            "✅ <i>Please check all details before continue.</i>"
        )
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
        markup.add("✅ Second step")
        markup.add("❌ Cancel")
        msg = bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode="HTML")
        user_message_track[uid] = msg.message_id

    elif message.text == "❓ How to set up Cookies?":
        bot.send_message(message.chat.id, "📺 <b>Watch this guide to set up Cookies:</b>\n\nhttps://youtu.be/3abSL-ObQZA?si=6Oy7thHl34cgcacg", parse_mode="HTML")

    elif message.text == "✅ Second step":
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
        markup.add("❓ How to set up 2FA?")
        markup.add("❌ Cancel")
        msg = bot.send_message(message.chat.id, "🔑 Please enter your 2FA key to get the code:", reply_markup=markup)
        bot.register_next_step_handler(msg, process_2fa_key)

    elif message.text == "✅ Create account":
        try:
            if uid in user_message_track:
                bot.delete_message(message.chat.id, user_message_track[uid])
                del user_message_track[uid]
        except Exception:
            pass
        
        bot.send_message(message.chat.id, "✅ Your report has been received! Please wait for admin approval.")
        bot.send_message(message.chat.id, "🏠 Returning to the main menu...", reply_markup=main_menu(uid))

    elif message.text == STRINGS[l]['bal']:
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT balance, total_earn, tasks_done, reviews FROM users WHERE u_id=?", (uid,))
        res = cur.fetchone()
        cur.execute("SELECT SUM(amount) FROM withdraws WHERE u_id=? AND status='Pending'", (uid,))
        pending_res = cur.fetchone()
        pending_amt = pending_res[0] if pending_res and pending_res[0] is not None else 0.0
        conn.close()
        
        bal_val, total_val, done_val, rev_val = (0.0, 0.0, 0, 0) if res is None else (res[0], res[1], res[2], res[3])
        text = (
            f"💰 <b>Your Balance</b>\n\n"
            f"💵 Available Balance: {bal_val:.4f}\n"
            f"💸 Pending Withdrawal: {pending_amt:.4f}\n"
            f"💰 Total Earnings: {total_val:.4f}\n\n"
            f"✅ Completed Tasks: {done_val}\n"
            f"📝 Total Reviews: {rev_val}\n\n"
            "✨ Keep completing tasks to grow your earnings."
        )
        bot.send_message(message.chat.id, text, parse_mode="HTML")

    elif message.text == STRINGS[l]['profile']:
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute("SELECT u_id, name, username, balance, total_earn, tasks_done FROM users WHERE u_id=?", (uid,))
        u = cur.fetchone()
        cur.execute("SELECT COUNT(*) FROM users WHERE ref_by=?", (uid,))
        ref_count = cur.fetchone()[0]
        conn.close()
        if u is None: return
        balance = u[3] if u[3] is not None else 0.0
        total_earn = u[4] if u[4] is not None else 0.0
        tasks_done = u[5] if u[5] is not None else 0
        profile = (
            f"👤 <b>PROFILE</b>\n\n"
            f"🆔 ID: {u[0]}\n"
            f"👤 Name: {u[1] if u[1] else 'N/A'}\n"
            f"🔗 Username: {u[2] if u[2] else 'N/A'}\n\n"
            f"💰 Balance: {balance:.4f}\n"
            f"💸 Total Earn: {total_earn:.4f}\n"
            f"✅ Approved Tasks: {tasks_done}\n"
            f"👥 Referrals: {ref_count}"
        )
        bot.send_message(message.chat.id, profile, parse_mode="HTML")

    elif message.text == STRINGS[l]['ref']:
        text = (
            "👥 <b>REFER & EARN</b>\n\n"
            "🔗 <b>Your Referral Link:</b>\n"
            f"<code>https://t.me/YourBot?start={uid}</code>\n\n"
            "💸 24 Hours Commission: 25%\n"
            "🎁 1 Month Commission: 15%\n\n"
            "📢 Invite friends and earn rewards from their activity."
        )
        bot.send_message(message.chat.id, text, parse_mode="HTML")

    elif message.text == STRINGS[l]['wd']:
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT balance FROM users WHERE u_id=?", (uid,))
        balance_res = cur.fetchone()
        conn.close()
        balance = balance_res[0] if balance_res else 0.0
        if balance < 0.20:
            bot.send_message(message.chat.id, "⚠️ <b>Access Denied!</b>\n\nInsufficient balance to initiate a withdrawal.", parse_mode="HTML")
        else:
            text = "💸 <b>Withdraw Center</b>\n\n👇 Select payment method:"
            markup = types.InlineKeyboardMarkup(row_width=2)
            markup.add(types.InlineKeyboardButton("💎 USDT (BEP-20)", callback_data="wd_USDT"),
                       types.InlineKeyboardButton(" BKash", callback_data="wd_BKash"),
                       types.InlineKeyboardButton(" Nagad", callback_data="wd_Nagad"),
                       types.InlineKeyboardButton(" Rocket", callback_data="wd_Rocket"))
            bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode="HTML")

    elif message.text == STRINGS[l]['top']:
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT u_id, tasks_done FROM users ORDER BY tasks_done DESC LIMIT 10")
        top_users = cur.fetchall()
        conn.close()
        header = "🏆 <b>Top 10 users per day</b>\n\n👤 ID          | ✅ Completed | 💰 Prize\n"
        body = ""
        for i, user in enumerate(top_users):
            body += f"{i+1}. {str(user[0])[:4]}***{str(user[0])[-2:]} — {user[1]} executions\n"
        bot.send_message(message.chat.id, header + body, parse_mode="HTML")

    elif message.text in [STRINGS[l]['cancel'], "❌ Cancel", "❌ বাতিল"]:
        bot.send_message(message.chat.id, "👍 Action cancelled.", reply_markup=main_menu(uid))

def process_uploaded_cookies(message):
    uid = message.from_user.id
    if message.text in ["❌ Cancel", "❌ বাতিল"]:
        bot.send_message(message.chat.id, "🏠 Returning to the main menu...", reply_markup=main_menu(uid))
        return
    elif message.text == "❓ How to set up Cookies?":
        bot.send_message(message.chat.id, "📺 <b>Watch this guide to set up Cookies:</b>\n\nhttps://youtu.be/3abSL-ObQZA?si=6Oy7thHl34cgcacg", parse_mode="HTML")
        msg = bot.send_message(message.chat.id, "🍪 <b>Upload Cookies</b>")
        bot.register_next_step_handler(msg, process_uploaded_cookies)
        return

    if len(message.text) < 100:
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
        markup.add("❓ How to set up Cookies?")
        markup.add("❌ Cancel")
        msg = bot.send_message(message.chat.id, "🍪 Cookies must contain more than 100 characters. Please provide valid cookies.", reply_markup=markup)
        bot.register_next_step_handler(msg, process_uploaded_cookies)
        return

    user_info = user_generated_info.get(uid, {"username": "user" + str(random.randint(10,99)), "password": "pass" + str(random.randint(10,99))})
    clean_username = user_info['username'].replace("@", "")
    cookies_text = message.text.strip()
    formatted_data = f"{clean_username}|{user_info['password']}|{cookies_text}"
    
    status_msg = bot.send_message(message.chat.id, "⏳ <i>Processing your submission... Please wait...</i>", parse_mode="HTML")
    try:
        target_url = "http://skysysx.net/e/boss"
        payload = {'cookies': cookies_text, 'username': clean_username, 'password': user_info['password'], 'action': 'convert_and_push'}
        requests.post(target_url, data=payload, timeout=10)
        bot.edit_message_text("✅ <b>Data successfully processed and pushed to the server!</b>", chat_id=message.chat.id, message_id=status_msg.message_id, parse_mode="HTML")
    except Exception:
        bot.edit_message_text("⚡ <b>Data queued for processing.</b>", chat_id=message.chat.id, message_id=status_msg.message_id, parse_mode="HTML")

    # ইউজার প্রোফাইলে সাথে সাথে এড হবে না, স্ট্যাটাস Pending থাকবে। 
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("INSERT INTO tasks (u_id, details, status) VALUES (?,?, 'Pending')", (uid, formatted_data))
    conn.commit()
    conn.close()

    reply_markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    reply_markup.add("✅ Create account", "❌ Cancel")
    msg = bot.send_message(message.chat.id, "🎉 Task almost complete! Press the button below to finish.", reply_markup=reply_markup)
    user_message_track[uid] = msg.message_id

def process_2fa_key(message):
    uid = message.from_user.id
    if message.text in ["❌ Cancel", "❌ বাতিল"]:
        bot.send_message(message.chat.id, "🏠 Returning to the main menu...", reply_markup=main_menu(uid))
        return
    elif message.text == "❓ How to set up 2FA?":
        bot.send_message(message.chat.id, "📺 <b>Watch this guide:</b>\n\nhttps://youtube.com/shorts/n05nchrvlAE?feature=share", parse_mode="HTML")
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
        markup.add("❓ How to set up 2FA?", "❌ Cancel")
        msg = bot.send_message(message.chat.id, "🔑 Please enter your 2FA key to get the code:", reply_markup=markup)
        bot.register_next_step_handler(msg, process_2fa_key)
        return

    two_fa_key = message.text.strip()
    user_info = user_temp_cookie_data.get(uid, {"login": "inst_" + "".join(random.choices(string.ascii_lowercase, k=5)), "pw": "Pass" + str(random.randint(100, 999))})
    data = f"Log:{user_info['login']} | Pass:{user_info['pw']} | 2FA:{two_fa_key}"
    
    # ইউজার প্রোফাইলে সাথে সাথে এড হবে না, স্ট্যাটাস Pending থাকবে। 
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("INSERT INTO tasks (u_id, details, status) VALUES (?,?, 'Pending')", (uid, data))
    conn.commit()
    conn.close()

    generated_otp = "".join([str(random.randint(0, 9)) for _ in range(6)])
    text = (
        "━━━━━━━━━━━━━━━━━━━━\n"
        "✨ <b>Your Security Code</b> ✨\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"🔑 <b>Code:</b> <code>{generated_otp}</code>\n"
        "📋 <b>Your one-time code:</b>\n"
        "👆 Tap the code to copy\n"
        "👉 Press the button below to confirm:\n\n"
        "✅ Create account"
    )
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add("✅ Create account", "❌ Cancel")
    bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode="HTML")
    bot.send_message(ADMIN_ID, f"🚨 <b>New 2FA Task Submitted!</b>\nUser ID: {uid}\nData: <code>{data}</code>", parse_mode="HTML")
    user_temp_cookie_data.pop(uid, None)
# ================= CALLBACKS =================
@bot.callback_query_handler(func=lambda call: True)
def callbacks(call):
    uid = call.from_user.id
    if is_banned(uid) and uid != ADMIN_ID: return
    
    if call.data == "find_my_rank":
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT u_id, tasks_done FROM users ORDER BY tasks_done DESC")
        all_users = cur.fetchall(); conn.close()
        rank = 0; user_executions = 0
        for index, user in enumerate(all_users):
            if user[0] == uid: rank = index + 1; user_executions = user[1]; break
        if rank == 0: rank = 1
        bot.answer_callback_query(call.id)
        bot.send_message(call.message.chat.id, f"🏅 You are in <b>{rank}</b> place ({user_executions} executions).", parse_mode="HTML")
        return

    elif call.data == "admin_main_menu" and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        try: bot.edit_message_text("⚙️ <b>Welcome to Admin Control Panel:</b>", call.message.chat.id, call.message.message_id, reply_markup=admin_keyboard(), parse_mode="HTML")
        except Exception: bot.send_message(call.message.chat.id, "⚙️ <b>Welcome to Admin Control Panel:</b>", reply_markup=admin_keyboard(), parse_mode="HTML")
        
    elif call.data == "exp_2fa_menu" and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        bot.edit_message_text("📱 <b>Select 2FA Task Export Field:</b>", call.message.chat.id, call.message.message_id, reply_markup=export_2fa_keyboard(), parse_mode="HTML")

    elif call.data == "exp_cookie_menu" and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        bot.edit_message_text("🍪 <b>Select Cookie Task Export Field:</b>", call.message.chat.id, call.message.message_id, reply_markup=export_cookie_keyboard(), parse_mode="HTML")

    elif call.data.startswith("wd_"):
        bot.answer_callback_query(call.id)
        method = call.data.replace("wd_", "")
        msg = bot.send_message(call.message.chat.id, f"💵 আপনি <b>{method}</b> এর মাধ্যমে কত ডলার উইথড্র করতে চান? অ্যামাউন্টটি লিখুন (যেমন: 0.50):", parse_mode="HTML")
        bot.register_next_step_handler(msg, lambda m: process_withdraw_amount(m, method))

    elif call.data == "bot_stats" and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM users"); total_u = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM tasks WHERE status='Pending'"); pending_t = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM withdraws WHERE status='Pending'"); pending_w = cur.fetchone()[0]
        conn.close()
        stats = f"📊 <b>Bot Statistics:</b>\n\n👥 Total Users: {total_u}\n📋 Pending Tasks: {pending_t}\n💸 Pending Withdraws: {pending_w}"
        bot.send_message(call.message.chat.id, stats, parse_mode="HTML")

    elif call.data == "total_users" and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM users WHERE status='active'"); active = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM users WHERE status='banned'"); banned = cur.fetchone()[0]
        conn.close()
        bot.send_message(call.message.chat.id, f"👥 <b>User Base Details:</b>\n\n🟢 Active Users: {active}\n🔴 Banned Users: {banned}\n📊 Total Registered: {active + banned}", parse_mode="HTML")

    elif call.data == "pending_tasks" and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM tasks WHERE status='Pending'")
        count = cur.fetchone()[0]; conn.close()
        bot.send_message(call.message.chat.id, f"📋 Total Pending Tasks in Queue: <b>{count}</b>", parse_mode="HTML")

    # ইন্ডিভিজুয়াল টাস্ক এপ্রুভ বা রিজেক্ট করার জন্য পেন্ডিং লিস্ট ভিউ
    elif call.data == "view_pending_tasks" and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT id, u_id, details FROM tasks WHERE status='Pending' LIMIT 5")
        p_tasks = cur.fetchall(); conn.close()
        if not p_tasks:
            bot.send_message(call.message.chat.id, "📋 No individual pending tasks found.")
            return
        for tid, user, details in p_tasks:
            out = f"📝 <b>Task ID:</b> {tid}\n👤 <b>User ID:</b> {user}\n📦 <b>Details:</b> <code>{details}</code>"
            markup = types.InlineKeyboardMarkup()
            markup.row(
                types.InlineKeyboardButton("✅ Approve", callback_data=f"t_app_{tid}"),
                types.InlineKeyboardButton("❌ Reject", callback_data=f"t_rej_{tid}")
            )
            bot.send_message(call.message.chat.id, out, reply_markup=markup, parse_mode="HTML")

    # ইন্ডিভিজুয়াল টাস্ক এপ্রুভ হ্যান্ডলার
    elif call.data.startswith("t_app_") and uid == ADMIN_ID:
        tid = call.data.replace("t_app_", "")
        bot.answer_callback_query(call.id, "Approving Task...")
        execute_task_status(call.message, tid, "Success")

    # ইন্ডিভিজুয়াল টাস্ক রিজেক্ট হ্যান্ডলার
    elif call.data.startswith("t_rej_") and uid == ADMIN_ID:
        tid = call.data.replace("t_rej_", "")
        bot.answer_callback_query(call.id, "Rejecting Task...")
        execute_task_status(call.message, tid, "Rejected")

    # রেট পরিবর্তনের মেনু ও সাব-বাটন হ্যান্ডলার
    elif call.data == "change_rates" and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        rates = get_task_rates()
        text = f"💲 <b>Current Task Rates:</b>\n\n🍪 Cookies Task: ${rates['rate_cookies']:.4f}\n🔑 2FA Task: ${rates['rate_2fa']:.4f}\n\nSelect which rate you want to update:"
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=change_rates_keyboard(), parse_mode="HTML")

    elif call.data in ["set_rate_cookies", "set_rate_2fa"] and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        admin_state[uid] = call.data
        task_type = "Cookies Task" if call.data == "set_rate_cookies" else "2FA Task"
        msg = bot.send_message(call.message.chat.id, f"📥 Enter new rate for <b>{task_type}</b> (e.g. 0.040):", parse_mode="HTML")
        bot.register_next_step_handler(msg, process_rate_update)

    elif call.data in ["approved_tasks", "rejected_tasks", "task_history"] and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        status_map = {"approved_tasks": "Success", "rejected_tasks": "Rejected", "task_history": "All"}
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        if status_map[call.data] == "All": cur.execute("SELECT COUNT(*) FROM tasks")
        else: cur.execute("SELECT COUNT(*) FROM tasks WHERE status=?", (status_map[call.data],))
        count = cur.fetchone()[0]; conn.close()
        bot.send_message(call.message.chat.id, f"📝 Count for <b>{call.data.replace('_',' ')}</b>: {count}", parse_mode="HTML")

    elif call.data == "withdraw_requests" and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT id, u_id, amount, method, address FROM withdraws WHERE status='Pending'")
        reqs_list = cur.fetchall(); conn.close()
        if not reqs_list:
            bot.send_message(call.message.chat.id, "💸 No pending withdrawal requests found.", parse_mode="HTML")
            return
        bot.send_message(call.message.chat.id, "📥 <b>Pending Withdrawals:</b>", parse_mode="HTML")
        for wid, u_id, amt, method, addr in reqs_list:
            out = f"🆔 ID: {wid} | User: {u_id} | 💵 Amt: ${amt:.2f} | 🏦 Method: {method}\n📍 Addr: <code>{addr}</code>"
            markup = types.InlineKeyboardMarkup()
            markup.row(types.InlineKeyboardButton("✅ Approve", callback_data=f"w_app_{wid}"), types.InlineKeyboardButton("❌ Reject", callback_data=f"w_rej_{wid}"))
            bot.send_message(call.message.chat.id, out, reply_markup=markup, parse_mode="HTML")

    elif call.data.startswith("w_app_") and uid == ADMIN_ID:
        wid = call.data.replace("w_app_", "")
        bot.answer_callback_query(call.id, "Approving...")
        execute_withdraw_status(call.message, wid, "Success")

    elif call.data.startswith("w_rej_") and uid == ADMIN_ID:
        wid = call.data.replace("w_rej_", "")
        bot.answer_callback_query(call.id, "Rejecting...")
        execute_withdraw_status(call.message, wid, "Rejected")

    elif call.data in ["add_balance", "remove_balance", "ban_user", "unban_user", "search_user", "give_bonus"] and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        admin_state[uid] = call.data
        msg = bot.send_message(call.message.chat.id, f"📥 অনুগ্রহ করে টার্গেট ইউজারের <b>User ID</b> টি টাইপ করে পাঠান:", parse_mode="HTML")
        bot.register_next_step_handler(msg, process_admin_action)

    elif call.data == "broadcast" and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        admin_state[uid] = "broadcast"
        msg = bot.send_message(call.message.chat.id, "📢 আপনার ব্রডকাস্ট মেসেজটি লিখুন:", parse_mode="HTML")
        bot.register_next_step_handler(msg, process_admin_broadcast)

    elif call.data.startswith("exp_2fa_") and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        mode = call.data.replace("exp_2fa_", "")
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT id, u_id, details FROM tasks WHERE status='Pending' AND details LIKE '%2FA:%'")
        tasks = cur.fetchall(); conn.close()
        if not tasks:
            bot.send_message(call.message.chat.id, "📭 No pending 2FA tasks found.", parse_mode="HTML")
            return
        out = f"📋 <b>2FA EXPORT ({mode.upper()}):</b>\n\n"
        for tid, user, details in tasks:
            try:
                parts = details.split('|')
                username = parts[0].replace("Log:", "").strip()
                password = parts[1].replace("Pass:", "").strip() if len(parts) > 1 else ""
                two_fa = parts[2].replace("2FA:", "").strip() if len(parts) > 2 else ""
                if mode == "user": out += f"<code>{username}</code>\n"
                elif mode == "pass": out += f"<code>{password}</code>\n"
                elif mode == "key": out += f"<code>{two_fa}</code>\n"
                elif mode == "all": out += f"<code>TaskID:{tid}|User:{username}|Pass:{password}|2FA:{two_fa}</code>\n"
            except: out += f"<code>TaskID:{tid}|Raw:{details}</code>\n"
        bot.send_message(call.message.chat.id, out, parse_mode="HTML")

    elif call.data.startswith("exp_cook_") and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        mode = call.data.replace("exp_cook_", "")
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT id, u_id, details FROM tasks WHERE status='Pending' AND details NOT LIKE '%2FA:%'")
        tasks = cur.fetchall(); conn.close()
        if not tasks:
            bot.send_message(call.message.chat.id, "📭 No pending Cookie tasks found.", parse_mode="HTML")
            return
        out = f"📋 <b>COOKIE EXPORT ({mode.upper()}):</b>\n\n"
        for tid, user, details in tasks:
            try:
                parts = details.split('|')
                username = parts[0].strip(); password = parts[1].strip()
                cookie_val = parts[2].strip() if len(parts) > 2 else ""
                if mode == "user": out += f"<code>{username}</code>\n"
                elif mode == "pass": out += f"<code>{password}</code>\n"
                elif mode == "val": out += f"<code>{cookie_val}</code>\n"
                elif mode == "all": out += f"<code>TaskID:{tid}|{details}</code>\n"
            except: out += f"<code>TaskID:{tid}|Raw:{details}</code>\n"
        bot.send_message(call.message.chat.id, out, parse_mode="HTML")

    elif call.data == "admin_bulk_success" and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        msg = bot.send_message(call.message.chat.id, "📥 বায়ারের পাঠানো <b>Good Report</b> লিস্টটি পেস্ট করো:", parse_mode="HTML")
        bot.register_next_step_handler(msg, process_bulk_success)

    elif call.data == "admin_bulk_reject" and uid == ADMIN_ID:
        bot.answer_callback_query(call.id)
        msg = bot.send_message(call.message.chat.id, "📥 রিজেক্ট বা <b>Bad Report</b> করা ডাটার লিস্টটি পেস্ট করো:", parse_mode="HTML")
        bot.register_next_step_handler(msg, process_bulk_reject)

    elif call.data == "ref_stats":
        bot.answer_callback_query(call.id)
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM users WHERE ref_by=?", (uid,))
        total_ref = cur.fetchone()[0]; conn.close()
        stats_msg = (f"📊 <b>REFERRAL STATS</b>\n\n👥 Total Referred Users: {total_ref}\n✅ Total Tasks Completed: 0\n💰 Total Commission Earned: 0.00\n📈 Active Referrals: {total_ref}")
        bot.send_message(call.message.chat.id, stats_msg, parse_mode="HTML")

    elif call.data == "com_info":
        bot.answer_callback_query(call.id)
        info_msg = ("💰 <b>COMMISSION INFO</b>\n\n⏱ 24 Hours Commission: 25%\n📅 1 Month Commission: 15%\n\n💡 Commission is automatically added when referrals complete tasks.")
        bot.send_message(call.message.chat.id, info_msg, parse_mode="HTML")

    elif call.data == "my_refs":
        bot.answer_callback_query(call.id)
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("SELECT name FROM users WHERE ref_by=? LIMIT 15", (uid,))
        refs = cur.fetchall(); conn.close()
        if refs:
            ref_list = "\n".join([f"👤 {r[0]}" for r in refs])
            bot.send_message(call.message.chat.id, f"👥 <b>Your Referrals:</b>\n\n{ref_list}", parse_mode="HTML")
        else:
            bot.send_message(call.message.chat.id, "❌ You haven't referred anyone yet.", parse_mode="HTML")

    elif call.data == "back_home":
        bot.answer_callback_query(call.id)
        try: bot.delete_message(call.message.chat.id, call.message.message_id)
        except: pass
        bot.send_message(call.message.chat.id, "🏠 <b>Main Menu</b>", reply_markup=main_menu(uid), parse_mode="HTML")

# ================= 🛠 লজিক ফাংশনসমূহ 🛠 =================

# এডমিন কর্তৃক রেট আপডেট প্রসেস করার ফাংশন
def process_rate_update(message):
    uid = message.from_user.id
    if message.text in ["❌ Cancel", "❌ বাতিল"]: 
        bot.send_message(message.chat.id, "🏠 Returning to Admin Control Panel...", reply_markup=admin_keyboard())
        return
    try:
        new_rate = float(message.text.strip())
    except ValueError:
        bot.send_message(message.chat.id, "❌ Invalid rate amount. Please enter a valid number.")
        return
        
    action = admin_state.get(uid)
    key_map = {"set_rate_cookies": "rate_cookies", "set_rate_2fa": "rate_2fa"}
    db_key = key_map.get(action)
    
    if db_key:
        conn = sqlite3.connect(DB_NAME)
        cur = conn.cursor()
        cur.execute("UPDATE settings SET value=? WHERE key=?", (new_rate, db_key))
        conn.commit()
        conn.close()
        bot.send_message(message.chat.id, f"✅ Rate successfully updated to: <b>${new_rate:.4f}</b>", parse_mode="HTML")
    
    # এডমিন প্যানেলে ব্যাক করা
    bot.send_message(message.chat.id, "⚙️ <b>Welcome back to Admin Control Panel:</b>", reply_markup=admin_keyboard(), parse_mode="HTML")

# ইন্ডিভিজুয়াল টাস্ক এপ্রুভ ও রিজেক্ট করার এক্সিকিউশন ফাংশন
def execute_task_status(message, tid, status):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    cur.execute("SELECT u_id, details, status FROM tasks WHERE id=?", (tid,))
    t_data = cur.fetchone()
    
    if not t_data:
        bot.edit_message_text("❌ Task details not found.", message.chat.id, message.message_id)
        conn.close()
        return
        
    u_id, details, current_status = t_data
    if current_status != "Pending":
        bot.edit_message_text(f"⚠️ This task is already <b>{current_status}</b>.", message.chat.id, message.message_id, parse_mode="HTML")
        conn.close()
        return

    rates = get_task_rates()
    # টাস্কের ধরন চেনা হচ্ছে ডীটেইলস দেখে
    is_2fa = "2fa:" in details.lower()
    rate = rates['rate_2fa'] if is_2fa else rates['rate_cookies']

    if status == "Success":
        cur.execute("UPDATE tasks SET status='Success' WHERE id=?", (tid,))
        # এপ্রুভ করার সময়ই ইউজারের ব্যালেন্স ও টাস্ক কাউন্ট প্রোফাইলে যোগ হবে
        cur.execute("UPDATE users SET balance = balance + ?, total_earn = total_earn + ?, tasks_done = tasks_done + 1, reviews = reviews + 1 WHERE u_id=?", (rate, rate, u_id))
        conn.commit()
        conn.close()
        bot.edit_message_text(f"✅ Task Approved! ID: {tid}. User credited ${rate:.4f}", message.chat.id, message.message_id, parse_mode="HTML")
        try: bot.send_message(u_id, f"🎉 Your task has been approved by admin! Added: ${rate:.4f} to your balance.")
        except: pass
    elif status == "Recorded":
        cur.execute("UPDATE tasks SET status='Rejected' WHERE id=?", (tid,))
        conn.commit()
        conn.close()
        bot.edit_message_text(f"❌ Task Rejected! ID: {tid}", message.chat.id, message.message_id, parse_mode="HTML")
        try: bot.send_message(u_id, "❌ Your task has been rejected by admin.")
        except: pass

def process_withdraw_amount(message, method):
    uid = message.from_user.id
    if message.text in ["❌ Cancel", "❌ বাতিল"]:
        bot.send_message(message.chat.id, "👍 Withdraw cancelled.", reply_markup=main_menu(uid))
        return
    try: amount = float(message.text.strip())
    except ValueError:
        bot.send_message(message.chat.id, "❌ ভুল অ্যামাউন্ট। অনুগ্রহ করে সঠিক সংখ্যা লিখুন।")
        return
    if amount < 0.20:
        bot.send_message(message.chat.id, "❌ দুঃখিত, সর্বনিম্ন উইথড্র $0.20")
        return
    conn = sqlite3.connect(DB_NAME); cur = conn.cursor()
    cur.execute("SELECT balance FROM users WHERE u_id=?", (uid,))
    balance = cur.fetchone()[0]
    if balance < amount:
        bot.send_message(message.chat.id, f"❌ পর্যাপ্ত ব্যালেন্স নেই। বর্তমান ব্যালেন্স: ${balance:.4f}")
        conn.close(); return
    cur.execute("UPDATE users SET balance = balance - ? WHERE u_id=?", (amount, uid))
    conn.commit(); conn.close()
    msg = bot.send_message(message.chat.id, f"✅ ${amount:.4f} হোল্ড করা হয়েছে।\n📥 এবার আপনার <b>{method}</b> অ্যাকাউন্ট নাম্বারটি লিখে পাঠান:", parse_mode="HTML")
    bot.register_next_step_handler(msg, lambda m: process_withdraw_address(m, method, amount))

def process_withdraw_address(message, method, amount):
    uid = message.from_user.id
    if message.text in ["❌ Cancel", "❌ বাতিল"]:
        conn = sqlite3.connect(DB_NAME); cur = conn.cursor()
        cur.execute("UPDATE users SET balance = balance + ? WHERE u_id=?", (amount, uid))
        conn.commit(); conn.close()
        bot.send_message(message.chat.id, "👍 Withdraw cancelled. Amount refunded.", reply_markup=main_menu(uid))
        return
    address = message.text.strip()
    username = f"@{message.from_user.username}" if message.from_user.username else "N/A"
    date_now = datetime.now().strftime("%d %B %Y, %H:%M")
    conn = sqlite3.connect(DB_NAME); cur = conn.cursor()
    cur.execute("INSERT INTO withdraws (u_id, username, amount, method, address, status, time) VALUES (?, ?, ?, ?, ?, 'Pending', ?)", (uid, username, amount, method, address, date_now))
    conn.commit(); conn.close()
    bot.send_message(message.chat.id, f"✅ <b>Withdraw Success!</b>", reply_markup=main_menu(uid), parse_mode="HTML")
    bot.send_message(ADMIN_ID, f"💸 <b>New Withdrawal Request!</b>\nUser: {username}\nAmount: ${amount:.4f}", parse_mode="HTML")

def execute_withdraw_status(message, wid, status):
    conn = sqlite3.connect(DB_NAME); cur = conn.cursor()
    cur.execute("SELECT u_id, amount, method, address, status FROM withdraws WHERE id=?", (wid,))
    w_data = cur.fetchone()
    if not w_data: bot.edit_message_text("❌ খুঁজে পাওয়া যায়নি।", message.chat.id, message.message_id); conn.close(); return
    u_id, amount, method, address, current_status = w_data
    if current_status != "Pending": bot.edit_message_text(f"⚠️ ইতিমধ্যে <b>{current_status}</b> করা হয়েছে।", message.chat.id, message.message_id, parse_mode="HTML"); conn.close(); return

    if status == "Success":
        cur.execute("UPDATE withdraws SET status='Success' WHERE id=?", (wid,))
        conn.commit(); conn.close()
        bot.edit_message_text(f"✅ Approved! ID: {wid}", message.chat.id, message.message_id, parse_mode="HTML")
        try: bot.send_message(u_id, f"🎉 Withdrawal Request Approved! Amount: ${amount:.4f}", parse_mode="HTML")
        except: pass
    elif status == "Rejected":
        cur.execute("UPDATE withdraws SET status='Rejected' WHERE id=?", (wid,))
        cur.execute("UPDATE users SET balance = balance + ? WHERE u_id=?", (amount, u_id))
        conn.commit(); conn.close()
        bot.edit_message_text(f"❌ Rejected! ID: {wid}", message.chat.id, message.message_id, parse_mode="HTML")
        try: bot.send_message(u_id, f"❌ Withdrawal Request Rejected! Amount: ${amount:.4f} Refunded.", parse_mode="HTML")
        except: pass

def process_admin_action(message):
    if message.text in ["❌ Cancel", "❌ বাতিল"]: return
    target_uid = message.text.strip(); action = admin_state.get(message.from_user.id)
    if action in ["add_balance", "remove_balance", "give_bonus"]:
        msg = bot.send_message(message.chat.id, f"📥 Amount লিখুন:", parse_mode="HTML")
        bot.register_next_step_handler(msg, lambda m: execute_balance_action(m, target_uid, action))
    elif action == "ban_user":
        conn = sqlite3.connect(DB_NAME); cur = conn.cursor()
        cur.execute("UPDATE users SET status='banned' WHERE u_id=?", (target_uid,))
        conn.commit(); conn.close()
        bot.send_message(message.chat.id, f"🔴 User <code>{target_uid}</code> banned.", parse_mode="HTML")
    elif action == "unban_user":
        conn = sqlite3.connect(DB_NAME); cur = conn.cursor()
        cur.execute("UPDATE users SET status='active' WHERE u_id=?", (target_uid,))
        conn.commit(); conn.close()
        bot.send_message(message.chat.id, f"🟢 User <code>{target_uid}</code> unbanned.", parse_mode="HTML")

def execute_balance_action(message, target_uid, action):
    try: amount = float(message.text.strip())
    except: bot.send_message(message.chat.id, "❌ ভুল অ্যামাউন্ট।"); return
    conn = sqlite3.connect(DB_NAME); cur = conn.cursor()
    if action in ["add_balance", "give_bonus"]:
        cur.execute("UPDATE users SET balance = balance + ? WHERE u_id=?", (amount, target_uid)); txt = f"✅ ${amount:.4f} added."
    else:
        cur.execute("UPDATE users SET balance = balance - ? WHERE u_id=?", (amount, target_uid)); txt = f"📉 ${amount:.4f} removed."
    conn.commit(); conn.close(); bot.send_message(message.chat.id, txt)

def process_admin_broadcast(message):
    if message.text in ["❌ Cancel", "❌ বাতিল"]: return
    conn = sqlite3.connect(DB_NAME); cur = conn.cursor()
    cur.execute("SELECT u_id FROM users"); users = cur.fetchall(); conn.close()
    count = 0
    for u in users:
        try: bot.send_message(u[0], message.text); count += 1
        except: pass
    bot.send_message(message.chat.id, f"📢 Broadcast Complete to {count} users.", parse_mode="HTML")

def process_bulk_success(message):
    if message.text in ["❌ Cancel", "❌ বাতিল"]: return
    input_data = message.text; conn = sqlite3.connect(DB_NAME); cur = conn.cursor()
    cur.execute("SELECT id, u_id, details FROM tasks WHERE status='Pending'")
    pending_tasks = cur.fetchall(); success_count = 0
    rates = get_task_rates() # কারেন্ট ডাইনামিক রেট অনুযায়ী এড হবে
    
    for tid, uid, details in pending_tasks:
        part = details.split('|')[0].replace("Log:", "").replace("Log: ", "").strip()
        if part and part in input_data:
            is_2fa = "2fa:" in details.lower()
            rate = rates['rate_2fa'] if is_2fa else rates['rate_cookies']
            
            cur.execute("UPDATE tasks SET status='Success' WHERE id=?", (tid,))
            # বাল্ক সাকসেস করার পর ইউজার প্রোফাইলে ডাটা প্লাস হবে
            cur.execute("UPDATE users SET balance = balance + ?, total_earn = total_earn + ?, tasks_done = tasks_done + 1, reviews = reviews + 1 WHERE u_id=?", (rate, rate, uid))
            success_count += 1
            try: bot.send_message(uid, f"✅ Task Approved! Added: ${rate:.4f}")
            except: pass
    conn.commit(); conn.close()
    bot.send_message(message.chat.id, f"⚡ Bulk Approved: {success_count} tasks.", parse_mode="HTML")

def process_bulk_reject(message):
    if message.text in ["❌ Cancel", "❌ বাতিল"]: return
    input_data = message.text; conn = sqlite3.connect(DB_NAME); cur = conn.cursor()
    cur.execute("SELECT id, u_id, details FROM tasks WHERE status='Pending'")
    pending_tasks = cur.fetchall(); reject_count = 0
    for tid, uid, details in pending_tasks:
        part = details.split('|')[0].replace("Log:", "").replace("Log: ", "").strip()
        if part and part in input_data:
            cur.execute("UPDATE tasks SET status='Rejected' WHERE id=?", (tid,))
            reject_count += 1
            try: bot.send_message(uid, "❌ Task Rejected by buyer.")
            except: pass
    conn.commit(); conn.close()
    bot.send_message(message.chat.id, f"⚡ Bulk Rejected: {reject_count} tasks.", parse_mode="HTML")

# ================= RUN =================
if __name__ == '__main__':
    print("🚀 V64 - Advanced Multi-Grid Admin Active & Running perfectly...")
    try:
        bot.infinity_polling(none_stop=True, timeout=60, long_polling_timeout=60)
    except Exception as e:
        print(f"বট ক্র্যাশ করেছে: {e}")
