import telebot
from telebot import types
import threading
import time
import csv
import re
import os
import json
from datetime import datetime, timedelta

# =========================
# الإعدادات العامة# ========================
# الإعدادات العامة
# ========================
import os

BOT_TOKEN = os.getenv("BOT_TOKEN")

OWNER_ID = int(os.getenv("OWNER_ID"))
DEVELOPER_USERNAME = os.getenv("DEVELOPER_USERNAME")

ASIA_NUMBER    = os.getenv("ASIA_NUMBER")
ZAINCASH_NUMBER = os.getenv("ZAINCASH_NUMBER")
MASTER_NUMBER  = os.getenv("MASTER_NUMBER")
BINANCE_ID     = os.getenv("BINANCE_ID")

STORE_CHANNEL  = os.getenv("STORE_CHANNEL")
PROOF_CHANNEL  = os.getenv("PROOF_CHANNEL")
TARGET_NUMBER  = os.getenv("TARGET_NUMBER")

# إعدادات الخصم
# =========================
DISCOUNT_QTY_THRESHOLD = 5   # من 5 وفوك
DISCOUNT_PERCENT = 10        # خصم 10%

# =========================
# تهيئة البوت
# =========================
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="Markdown")
BOT_ID = bot.get_me().id

# =========================
# التخزين بالرام
# =========================
users = set()
chats = {}  # chat_id -> نوع الشات

ADMINS = {OWNER_ID}
BLOCKED_USERS = set()
MAINTENANCE_MODE = False

products = []      # كل سلعة: dict فيه delivery_mode + stock للحسابات التلقائية
orders = []        # الطلبات (RAM فقط)
issues = []        # المشاكل (RAM فقط)

REQUIRED_CHANNELS = []   # [{"chat_id": .., "title": ..}]

admin_states = {}  # uid -> حالة الأدمن
temp_data = {}     # uid -> بيانات مؤقتة للأدمن
user_states = {}   # uid -> {"state": ...}
issue_temp = {}    # uid -> {"desc": ...}

cards = []         # كروت تعبئة (RAM فقط)
photos = []        # صور إثبات (RAM فقط)

DATA_FILE = "bot_data.json"

# =========================
# ثابت حالات الطلب
# =========================
ORDER_STATUSES = {
    "await_payment": "💸 بإنتظار الدفع",
    "in_review": "📝 قيد المراجعة",
    "in_delivery": "🚚 قيد التسليم",
    "completed": "✅ مكتمل",
    "cancelled": "❌ ملغي",
}

# =========================
# رسالة الترحيب
# =========================
WELCOME_TEXT = f"""
*أهلاً بيك نورت بوت* `ARK STORE` 🤝

هذا البوت مختص ببيع *الحسابات والاشتراكات بالجملة* بأفضل الأسعار 💯

طرق الدفع المتاحة:
• كارت تعبئة / رصيد 📲
• حوالة (آسياسيل / زين كاش) 💸
• ماستر كارد 💳
• Binance USDT 💰

قناة المتجر:
• {STORE_CHANNEL}

قناة إثبات التسليم:
• {PROOF_CHANNEL}

*طريقة الطلب:*
1️⃣ اختار من قائمة *السلع / العروض*  
2️⃣ شوف تفاصيل السلعة والسعر والمدة  
3️⃣ اضغط على زر *شراء* وحدد عدد الحسابات  
4️⃣ اختار العملة وطريقة الدفع المناسبة إلك  
5️⃣ سوّي الدفع وابعت *صورة أو كابتشر* للتحويل هنا  
6️⃣ انتظر شوي، راح يتم تنفيذ طلبك من قبل الإدارة 🤝

للإستفسار أو المتابعة: {DEVELOPER_USERNAME}
"""

# =========================
# حفظ / تحميل
# =========================

def save_data():
    """حفظ كل البيانات المهمة (بدون الصور والمشاكل والكروت)."""
    try:
        data = {
            "products": products,
            "ADMINS": list(ADMINS),
            "BLOCKED_USERS": list(BLOCKED_USERS),
            "REQUIRED_CHANNELS": REQUIRED_CHANNELS,
            "WELCOME_TEXT": WELCOME_TEXT,
            "MAINTENANCE_MODE": MAINTENANCE_MODE,
        }
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print("Error saving data:", e)


def load_data():
    """تحميل البيانات من الملف وقت تشغيل البوت."""
    global products, ADMINS, BLOCKED_USERS, REQUIRED_CHANNELS, WELCOME_TEXT, MAINTENANCE_MODE
    if not os.path.exists(DATA_FILE):
        return
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        products = data.get("products", [])
        # تأكد من وجود المفاتيح الجديدة بالسلع القديمة
        for p in products:
            if "delivery_mode" not in p:
                p["delivery_mode"] = "manual"
            if "stock" not in p:
                p["stock"] = []
        ADMINS = set(data.get("ADMINS", []))
        BLOCKED_USERS = set(data.get("BLOCKED_USERS", []))
        REQUIRED_CHANNELS = data.get("REQUIRED_CHANNELS", [])
        WELCOME_TEXT = data.get("WELCOME_TEXT", WELCOME_TEXT)
        MAINTENANCE_MODE = data.get("MAINTENANCE_MODE", False)
        ADMINS.add(OWNER_ID)
    except Exception as e:
        print("Error loading data:", e)


load_data()

# =========================
# دوال مساعدة
# =========================

def register_user(message):
    try:
        chat_id = message.chat.id
        chat_type = message.chat.type
        if message.from_user:
            users.add(message.from_user.id)
        chats[chat_id] = chat_type
    except Exception:
        pass


def format_username(user):
    if not user:
        return "مستخدم"
    if getattr(user, "username", None):
        uname = user.username.replace("_", "\\_")
        return f"@{uname}"
    name = (user.first_name or "") + " " + (user.last_name or "")
    name = name.strip() or "مستخدم"
    if len(name) > 25:
        name = name[:25] + "..."
    return name


def main_menu_keyboard():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    row1 = [types.KeyboardButton("📦 السلع / العروض"),
            types.KeyboardButton("📞 التواصل مع المطوّر")]
    row2 = [types.KeyboardButton("📋 طلباتي"),
            types.KeyboardButton("⚠️ الإبلاغ عن مشكلة")]
    kb.row(*row1)
    kb.row(*row2)
    return kb


def products_keyboard():
    ikb = types.InlineKeyboardMarkup()
    if not products:
        return ikb
    for p in products:
        mode = p.get("delivery_mode", "manual")
        mode_emoji = "🤖" if mode == "auto" else "👤"
        text = f"{p['name']} - {p['price_label']} {mode_emoji}"
        cb = f"prod_{p['id']}"
        ikb.add(types.InlineKeyboardButton(text, callback_data=cb))
    return ikb


def check_required_subs(user_id):
    """يرجع قائمة القنوات اللي المستخدم مو مشترك بيها."""
    missing = []
    for ch in REQUIRED_CHANNELS:
        chat_id = ch.get("chat_id")
        try:
            m = bot.get_chat_member(chat_id, user_id)
            if m.status in ["left", "kicked"]:
                missing.append(ch)
        except Exception:
            missing.append(ch)
    return missing


def send_subscribe_message(chat_id):
    """يرسل رسالة الاشتراك الإجباري مع أزرار تفتح القنوات مباشرة."""
    if not REQUIRED_CHANNELS:
        bot.send_message(chat_id, "حبي، حالياً ماكو اشتراك إجباري، جرّب /start من جديد ✅")
        return

    lines = ["حبيبي 🫶", "لازم تشترك بهالقنوات حتى يشتغل وياك البوت بشكل كامل 👇"]

    ikb = types.InlineKeyboardMarkup()

    for i, ch in enumerate(REQUIRED_CHANNELS, start=1):
        chat_identifier = ch.get("chat_id")

        link_text = ch.get("title", "قناة")
        link_url = None

        try:
            chat_info = bot.get_chat(chat_identifier)
            if chat_info.username:
                link_text = f"@{chat_info.username}"
                link_url = f"https://t.me/{chat_info.username}"
            else:
                if chat_info.title:
                    link_text = chat_info.title
        except Exception:
            pass

        lines.append(f"{i}) {link_text}")

        if link_url:
            ikb.add(types.InlineKeyboardButton(link_text, url=link_url))

    lines.append("\nبعد ما تكمل الاشتراك، اضغط الزر أدناه ✅")
    ikb.add(types.InlineKeyboardButton("✅ تحقّق من الاشتراك", callback_data="check_subs"))

    bot.send_message(chat_id, "\n".join(lines), reply_markup=ikb)


def do_broadcast(kind, text):
    sent = 0
    for chat_id, ctype in list(chats.items()):
        try:
            if kind == "all":
                bot.send_message(chat_id, text, disable_notification=True)
                sent += 1
            elif kind == "private" and ctype == "private":
                bot.send_message(chat_id, text, disable_notification=True)
                sent += 1
            elif kind == "groups" and ctype in ["group", "supergroup"]:
                bot.send_message(chat_id, text, disable_notification=True)
                sent += 1
            elif kind == "channels" and ctype == "channel":
                bot.send_message(chat_id, text, disable_notification=True)
                sent += 1
        except Exception:
            continue
    return sent


def create_order(user, product, quantity):
    order_id = len(orders) + 1
    now = datetime.now()

    # --- حساب الخصم ---
    subtotal = product["price_value"] * quantity
    discount_percent = DISCOUNT_PERCENT if quantity >= DISCOUNT_QTY_THRESHOLD else 0
    discount_value = int(subtotal * discount_percent / 100) if discount_percent else 0
    total_price_value = subtotal - discount_value

    order = {
        "id": order_id,
        "user_id": user.id,
        "username": format_username(user),
        "product_id": product["id"],
        "product_name": product["name"],
        "price_label": product["price_label"],
        "price_value": product["price_value"],
        "price_usd_label": product["price_usd"],
        "quantity": quantity,
        "total_price_value": total_price_value,
        "duration_days": product["duration_days"],
        "expires_at": None,
        "expiry_notified": False,
        "status": "await_payment",
        "payment_method": None,
        "currency": None,
        "created_at": now,
        "updated_at": now,
        "client_answers": {},
        # معلومات الخصم
        "subtotal": subtotal,
        "discount_percent": discount_percent,
        "discount_value": discount_value,
    }
    orders.append(order)
    return order


def find_order(order_id):
    for o in orders:
        if o["id"] == order_id:
            return o
    return None


def get_last_open_order_for_user(user_id, status="await_payment"):
    for o in reversed(orders):
        if o["user_id"] == user_id and o["status"] == status:
            return o
    return None


def user_orders_summary(user_id):
    user_orders = [o for o in orders if o["user_id"] == user_id and o["status"] != "cancelled"]
    if not user_orders:
        return "ما عندك طلبات حالياً 🌝\nسوّيلك أول طلب من قسم *السلع / العروض* ✨"
    user_orders = sorted(user_orders, key=lambda x: x["created_at"], reverse=True)[:10]
    lines = ["*آخر طلباتك:*"]
    for o in user_orders:
        created = o["created_at"].strftime("%Y-%m-%d %H:%M")
        status_txt = ORDER_STATUSES.get(o["status"], o["status"])
        cur = o.get("currency") or "غير محددة"

        discount_percent = o.get("discount_percent", 0)
        discount_value = o.get("discount_value", 0)
        subtotal = o.get("subtotal", o["total_price_value"] + discount_value)

        base = [
            f"\n• طلب #{o['id']}",
            f"  السلعة: {o['product_name']} x{o['quantity']}",
            f"  الحالة: {status_txt}",
        ]

        if discount_percent:
            base.append(f"  المجموع قبل الخصم: {subtotal} دينار ({o['price_usd_label']})")
            base.append(f"  الخصم: {discount_percent}% (-{discount_value} دينار)")
            base.append(f"  المجموع بعد الخصم: {o['total_price_value']} دينار")
        else:
            base.append(f"  المجموع: {o['total_price_value']} دينار ({o['price_usd_label']})")

        base.append(f"  العملة المختارة: {cur}")
        base.append(f"  تاريخ الإنشاء: {created}")

        lines.append("\n".join(base))
    return "\n".join(lines)


def export_orders_csv(filename):
    headers = [
        "id", "user_id", "username", "product_id", "product_name",
        "price_label", "price_value", "price_usd_label",
        "quantity", "total_price_value",
        "duration_days", "expires_at", "expiry_notified",
        "status", "payment_method", "currency",
        "created_at", "updated_at", "client_answers",
    ]
    with open(filename, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for o in orders:
            row = [
                o["id"],
                o["user_id"],
                o["username"],
                o["product_id"],
                o["product_name"],
                o["price_label"],
                o["price_value"],
                o["price_usd_label"],
                o["quantity"],
                o["total_price_value"],
                o["duration_days"],
                o["expires_at"].isoformat() if o["expires_at"] else "",
                o["expiry_notified"],
                o["status"],
                o["payment_method"] or "",
                o["currency"] or "",
                o["created_at"].isoformat(),
                o["updated_at"].isoformat(),
                json.dumps(o.get("client_answers", {}), ensure_ascii=False),
            ]
            writer.writerow(row)


def owner_order_action_keyboard(order_id):
    ikb = types.InlineKeyboardMarkup()
    ikb.add(types.InlineKeyboardButton("🚚 تنفيذ الطلب", callback_data=f"set_status_in_delivery_{order_id}"))
    ikb.add(types.InlineKeyboardButton("❌ إلغاء الطلب", callback_data=f"set_status_cancelled_{order_id}"))
    ikb.add(types.InlineKeyboardButton("✅ مكتمل", callback_data=f"set_status_completed_{order_id}"))
    return ikb


def check_expired_orders():
    now = datetime.now()
    for o in orders:
        if o["status"] == "completed" and o["expires_at"] and not o["expiry_notified"]:
            if now >= o["expires_at"]:
                try:
                    msg = (
                        f"حبي 🌹\n"
                        f"صلاحية طلبك رقم #{o['id']} للسلعة *{o['product_name']}* انتهت ✅\n"
                        f"إذا تحتاج تجديد تواصل ويانا: {DEVELOPER_USERNAME}"
                    )
                    bot.send_message(o["user_id"], msg)
                except Exception:
                    pass
                o["expiry_notified"] = True
                o["updated_at"] = now


def expiry_worker():
    while True:
        try:
            check_expired_orders()
        except Exception:
            pass
        time.sleep(1800)


def send_owner_new_order(order, user):
    try:
        discount_percent = order.get("discount_percent", 0)
        discount_value = order.get("discount_value", 0)
        subtotal = order.get("subtotal", order["total_price_value"] + discount_value)

        if discount_percent:
            owner_text = (
                "طلب جديد 💸\n\n"
                f"رقم الطلب: #{order['id']}\n"
                f"العميل: {format_username(user)}\n"
                f"آيدي العميل: `{user.id}`\n"
                f"السلعة: {order['product_name']} x{order['quantity']}\n"
                f"المجموع قبل الخصم: {subtotal} دينار ({order['price_usd_label']})\n"
                f"الخصم: {discount_percent}% (-{discount_value} دينار)\n"
                f"المجموع بعد الخصم: {order['total_price_value']} دينار\n"
                f"الحالة: {ORDER_STATUSES[order['status']]}\n"
            )
        else:
            owner_text = (
                "طلب جديد 💸\n\n"
                f"رقم الطلب: #{order['id']}\n"
                f"العميل: {format_username(user)}\n"
                f"آيدي العميل: `{user.id}`\n"
                f"السلعة: {order['product_name']} x{order['quantity']}\n"
                f"المجموع: {order['total_price_value']} دينار ({order['price_usd_label']})\n"
                f"الحالة: {ORDER_STATUSES[order['status']]}\n"
            )

        bot.send_message(
            OWNER_ID,
            owner_text,
            reply_markup=owner_order_action_keyboard(order["id"])
        )
    except Exception as e:
        print("خطأ في إشعار المالك بطلب جديد:", e)


# =========================
# أوامر البوت الأساسية
# =========================

@bot.message_handler(commands=["start"])
def cmd_start(message):
    register_user(message)
    uid = message.from_user.id

    if MAINTENANCE_MODE and uid not in ADMINS:
        bot.reply_to(
            message,
            "حبي البوت حالياً داخل *وضع الصيانة* 🚧\n"
            "رجع جرّب بعدين، وأي استفسار راسل المطوّر: "
            f"{DEVELOPER_USERNAME}"
        )
        return

    if uid in BLOCKED_USERS and uid not in ADMINS:
        bot.reply_to(
            message,
            "آسف حبي، انت *محظور* من استخدام البوت 🚫\n"
            f"اذا تشوف هذا الشي خطأ، تواصل وي المطوّر: {DEVELOPER_USERNAME}"
        )
        return

    missing = check_required_subs(uid)
    if missing:
        send_subscribe_message(message.chat.id)
        return

    bot.send_message(
        message.chat.id,
        WELCOME_TEXT,
        reply_markup=main_menu_keyboard(),
    )


@bot.message_handler(commands=["admin"])
def cmd_admin(message):
    register_user(message)
    uid = message.from_user.id
    if uid not in ADMINS:
        bot.reply_to(message, "❌ هذا الأمر خاص بالإدارة فقط حبي.")
        return

    ikb = types.InlineKeyboardMarkup()
    ikb.add(types.InlineKeyboardButton("📊 الإحصائيات", callback_data="admin_stats"))
    ikb.add(types.InlineKeyboardButton("📦 السلع", callback_data="admin_products"))
    ikb.add(types.InlineKeyboardButton("➕ إضافة سلعة", callback_data="admin_add_product"))
    ikb.add(types.InlineKeyboardButton("🗑 حذف سلعة", callback_data="admin_delete_product"))
    ikb.add(types.InlineKeyboardButton("📥 المخزون (تلقائي)", callback_data="admin_stock"))
    ikb.add(types.InlineKeyboardButton("📦 الطلبات", callback_data="admin_orders"))
    ikb.add(types.InlineKeyboardButton("⚠️ المشاكل", callback_data="admin_issues"))
    ikb.add(types.InlineKeyboardButton("💰 الأرباح/التصدير", callback_data="admin_profit"))
    ikb.add(types.InlineKeyboardButton("👑 الأدمنية", callback_data="admin_admins"))
    ikb.add(types.InlineKeyboardButton("📢 الإذاعات", callback_data="admin_broadcast"))
    ikb.add(types.InlineKeyboardButton("📌 الاشتراك الإجباري", callback_data="admin_forcesub"))
    ikb.add(types.InlineKeyboardButton("📝 تعديل رسالة الترحيب", callback_data="admin_edit_welcome"))
    ikb.add(types.InlineKeyboardButton("🚫 الحظر / فك الحظر", callback_data="admin_block_menu"))
    ikb.add(types.InlineKeyboardButton("⚙️ وضع الصيانة", callback_data="admin_maintenance"))

    bot.send_message(message.chat.id, "👋 هلا بالإدارة، اختار شتريد تسوي من القائمة أدناه:", reply_markup=ikb)


# =========================
# هاندلر الكولباك
# =========================

@bot.callback_query_handler(func=lambda c: True)
def on_callback(call: types.CallbackQuery):
    global MAINTENANCE_MODE

    data = call.data
    uid = call.from_user.id
    chat_id = call.message.chat.id
    register_user(call.message)

    if MAINTENANCE_MODE and uid not in ADMINS:
        bot.answer_callback_query(
            call.id,
            "البوت حالياً داخل *وضع الصيانة* 🚧\nرجع جرّب بعدين حبي 🙏",
            show_alert=True,
        )
        return

    if uid in BLOCKED_USERS and uid not in ADMINS:
        bot.answer_callback_query(
            call.id,
            "انت *محظور* من استخدام البوت 🚫",
            show_alert=True,
        )
        return

    # ---------- تحقق الاشتراك ----------
    if data == "check_subs":
        missing = check_required_subs(uid)
        if missing:
            bot.answer_callback_query(
                call.id,
                "بعدك ما مكمل اشتراك بالقنوات، تأكد وجرّب مرة ثانية 🙏",
                show_alert=True,
            )
        else:
            bot.answer_callback_query(call.id, "تم ✅", show_alert=False)
            bot.send_message(chat_id, "تمام حبي ✅ تقدر هسه تستخدم البوت بكل ميزاته 👌", reply_markup=main_menu_keyboard())
        return

    # ---------- مشكلة / تعويض ----------
    if data == "issue_comp":
        user_states[uid] = {"state": "issue_desc"}
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "حبي اكتبلي شرح واضح عن المشكلة اللي عندك، شنو اللي صار بالضبط؟ ✍️")
        return

    # ---------- عرض سلعة ----------
    if data.startswith("prod_"):
        try:
            pid = int(data.split("_")[1])
        except Exception:
            bot.answer_callback_query(call.id, "خطأ بالسلعة 🚫", show_alert=True)
            return
        product = next((p for p in products if p["id"] == pid), None)
        if not product:
            bot.answer_callback_query(call.id, "ما لكيت هاي السلعة ❌", show_alert=True)
            return

        text = (
            f"*{product['name']}*\n\n"
            f"السعر: {product['price_label']} ({product['price_usd']})\n"
            f"المدة: {product['duration_days']} يوم\n"
            f"نوع التسليم: {'تلقائي 🤖' if product.get('delivery_mode','manual')=='auto' else 'يدوي 👤'}\n\n"
            f"{product['desc']}"
        )

        req_fields = product.get("required_fields") or []
        if req_fields:
            text += "\n\n*المعلومات المطلوبة من الزبون:*\n"
            for rf in req_fields:
                text += f"- {rf}\n"

        ikb = types.InlineKeyboardMarkup()
        ikb.add(types.InlineKeyboardButton("🛒 شراء", callback_data=f"buy_{product['id']}"))

        bot.answer_callback_query(call.id)

        image_id = product.get("image_file_id")
        if image_id:
            try:
                bot.delete_message(chat_id, call.message.message_id)
            except Exception:
                pass
            bot.send_photo(chat_id, image_id, caption=text, reply_markup=ikb)
        else:
            bot.edit_message_text(
                text,
                chat_id=chat_id,
                message_id=call.message.message_id,
                reply_markup=ikb,
            )
        return

    # ---------- بدء شراء ----------
    if data.startswith("buy_"):
        try:
            pid = int(data.split("_")[1])
        except Exception:
            bot.answer_callback_query(call.id, "خطأ بالسلعة 🚫", show_alert=True)
            return

        missing = check_required_subs(uid)
        if missing:
            bot.answer_callback_query(call.id)
            send_subscribe_message(chat_id)
            return

        product = next((p for p in products if p["id"] == pid), None)
        if not product:
            bot.answer_callback_query(call.id, "ما لكيت هاي السلعة ❌", show_alert=True)
            return

        user_states[uid] = {"state": "await_quantity", "product_id": pid}
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "تمام حبي ✅\nشكد عدد الحسابات اللي تحتاجها؟ ارسل رقم بس مثلاً: 5")
        return

    # ---------- إلغاء طلب من المستخدم ----------
    if data.startswith("cancel_order_"):
        try:
            oid = int(data.split("_")[2])
        except Exception:
            bot.answer_callback_query(call.id, "خطأ برقم الطلب ❌", show_alert=True)
            return
        order = find_order(oid)
        if not order:
            bot.answer_callback_query(call.id, "هذا الطلب ما موجود ❌", show_alert=True)
            return
        if order["user_id"] != uid:
            bot.answer_callback_query(call.id, "ما تقدر تلغي طلب مو مالك 🚫", show_alert=True)
            return
        if order["status"] in ["completed", "cancelled"]:
            bot.answer_callback_query(call.id, "هذا الطلب منتهي أو ملغي بالفعل ✅", show_alert=True)
            return
        order["status"] = "cancelled"
        order["updated_at"] = datetime.now()
        bot.answer_callback_query(call.id, "تم إلغاء الطلب ✅", show_alert=True)
        bot.send_message(chat_id, f"تم إلغاء طلبك رقم #{order['id']} 🌚")
        try:
            bot.send_message(OWNER_ID, f"تنبيه 🔔\nالمستخدم {order['username']} لغى الطلب رقم #{order['id']}.")
        except Exception:
            pass
        return

    # ---------- كولباكات إدارية ----------
    admin_only = (
        data.startswith("set_status_") or
        data.startswith("admin_") or
        data.startswith("stock_") or
        (data.startswith("issue_") and data != "issue_comp") or
        data.startswith("bc_") or
        data.startswith("force_") or
        data == "export_orders"
    )
    if admin_only and uid not in ADMINS:
        bot.answer_callback_query(call.id, "هاذ الخيار خاص بالإدارة فقط 🙏", show_alert=True)
        return

    # ---------- تغيير حالة الطلب (مع التسليم التلقائي) ----------
    if data.startswith("set_status_"):
        if data.startswith("set_status_in_delivery_"):
            action = "in_delivery"
            try:
                oid = int(data.split("_")[4])
            except Exception:
                bot.answer_callback_query(call.id, "خطأ برقم الطلب ❌", show_alert=True)
                return
        elif data.startswith("set_status_cancelled_"):
            action = "cancelled"
            try:
                oid = int(data.split("_")[3])
            except Exception:
                bot.answer_callback_query(call.id, "خطأ برقم الطلب ❌", show_alert=True)
                return
        elif data.startswith("set_status_completed_"):
            action = "completed"
            try:
                oid = int(data.split("_")[3])
            except Exception:
                bot.answer_callback_query(call.id, "خطأ برقم الطلب ❌", show_alert=True)
                return
        else:
            bot.answer_callback_query(call.id, "إجراء غير معروف ❌", show_alert=True)
            return

        order = find_order(oid)
        if not order:
            bot.answer_callback_query(call.id, "الطلب مو موجود 🚫", show_alert=True)
            return

        now = datetime.now()
        product = next((p for p in products if p["id"] == order["product_id"]), None)

        if action == "in_delivery":
            order["status"] = "in_delivery"
            order["updated_at"] = now
            bot.answer_callback_query(call.id, "تم تحويل الطلب إلى *قيد التسليم* ✅", show_alert=True)
            try:
                bot.send_message(order["user_id"], f"طلبك رقم #{order['id']} هسه *قيد التسليم* 🚚")
            except Exception:
                pass

        elif action == "cancelled":
            order["status"] = "cancelled"
            order["updated_at"] = now
            bot.answer_callback_query(call.id, "تم إلغاء الطلب ✅", show_alert=True)
            try:
                bot.send_message(order["user_id"], f"تم إلغاء طلبك رقم #{order['id']} من قبل الإدارة ❌")
            except Exception:
                pass

        elif action == "completed":
            # لو التسليم تلقائي لازم نتأكد من وجود مخزون كافي
            auto_delivery = product and product.get("delivery_mode", "manual") == "auto"
            delivered_accounts = None

            if auto_delivery:
                stock = product.get("stock", [])
                needed = order["quantity"]
                if len(stock) < needed:
                    bot.answer_callback_query(
                        call.id,
                        f"المخزون غير كافي لهاي الخدمة 😥\nالمتوفر: {len(stock)} / المطلوب: {needed}",
                        show_alert=True
                    )
                    try:
                        bot.send_message(
                            OWNER_ID,
                            f"⚠️ محاولة إكمال طلب #{order['id']} بخدمة {product['name']} بدون مخزون كافي.\n"
                            f"المطلوب: {needed} | المتوفر: {len(stock)}"
                        )
                    except Exception:
                        pass
                    return
                # أخذ الحسابات من بداية الليستة
                delivered_accounts = stock[:needed]
                del stock[:needed]
                product["stock"] = stock
                save_data()

            order["status"] = "completed"
            if order["duration_days"] and order["duration_days"] > 0:
                order["expires_at"] = now + timedelta(days=order["duration_days"])
            order["updated_at"] = now

            bot.answer_callback_query(call.id, "تم وضع الطلب كمكتمل ✅", show_alert=True)

            try:
                exp_txt = ""
                if order["expires_at"]:
                    exp_txt = "\nتاريخ انتهاء الصلاحية: " + order["expires_at"].strftime("%Y-%m-%d %H:%M")

                if auto_delivery and delivered_accounts:
                    acc_lines = "\n".join(
                        [f"{i+1}) {acc}" for i, acc in enumerate(delivered_accounts)]
                    )
                    msg = (
                        f"تم تنفيذ طلبك رقم #{order['id']} بنجاح ✅\n"
                        f"السلعة: {order['product_name']} x{order['quantity']}{exp_txt}\n\n"
                        f"*بيانات الحسابات (تسليم تلقائي 🤖):*\n{acc_lines}\n\n"
                        f"لأي سؤال او استفسار حول الحساب راسل المطور {DEVELOPER_USERNAME}"
                    )
                else:
                    msg = (
                        f"تم تنفيذ طلبك رقم #{order['id']} بنجاح ✅\n"
                        f"السلعة: {order['product_name']} x{order['quantity']}{exp_txt}\n"
                        f"نشكرك على تعاملك ويانه 🤝"
                    )
                bot.send_message(order["user_id"], msg)
            except Exception:
                pass

            # إشعار للمالك
            try:
                owner_msg = (
                    f"تم إكمال الطلب #{order['id']} ✅\n"
                    f"العميل: {order['username']} (`{order['user_id']}`)\n"
                    f"السلعة: {order['product_name']} x{order['quantity']}\n"
                    f"المبلغ: {order['total_price_value']} دينار ({order['price_usd_label']})\n"
                    f"نوع التسليم: {'تلقائي 🤖' if auto_delivery else 'يدوي 👤'}"
                )
                bot.send_message(OWNER_ID, owner_msg)
                if auto_delivery and delivered_accounts:
                    acc_lines = "\n".join([f"{i+1}) {acc}" for i, acc in enumerate(delivered_accounts)])
                    bot.send_message(
                        OWNER_ID,
                        f"تفاصيل الحسابات التي تم تسليمها للطلب #{order['id']}:\n{acc_lines}"
                    )
            except Exception:
                pass

            # إثبات تسليم بالقناة (لكل الطلبات)
            try:
                proof_text = (
                    f"إثبات تسليم ✅\n\n"
                    f"رقم الطلب: #{order['id']}\n"
                    f"العميل: {order['username']}\n"
                    f"السلعة: {order['product_name']}\n"
                    f"عدد الحسابات: {order['quantity']}\n"
                    f"نوع التسليم: {'تلقائي 🤖' if auto_delivery else 'يدوي 👤'}\n"
                    f"تاريخ التنفيذ: {now.strftime('%Y-%m-%d %H:%M')}"
                )
                bot.send_message(PROOF_CHANNEL, proof_text)
            except Exception:
                pass

        # تحديث رسالة الإدارة
        try:
            status_txt = ORDER_STATUSES.get(order["status"], order["status"])
            txt = (
                f"تفاصيل الطلب #{order['id']}:\n"
                f"العميل: {order['username']}\n"
                f"السلعة: {order['product_name']} x{order['quantity']}\n"
                f"المبلغ: {order['total_price_value']} دينار ({order['price_usد_label']})\n"
                f"الحالة الحالية: {status_txt}"
            )
            bot.edit_message_text(
                txt,
                chat_id=chat_id,
                message_id=call.message.message_id,
                reply_markup=owner_order_action_keyboard(order["id"])
            )
        except Exception:
            pass

        return

    # ---------- اختيار العملة ----------
    if data.startswith("cur_iqd_") or data.startswith("cur_usd_"):
        is_iqd = data.startswith("cur_iqd_")
        try:
            oid = int(data.split("_")[2])
        except Exception:
            bot.answer_callback_query(call.id, "خطأ برقم الطلب ❌", show_alert=True)
            return

        order = find_order(oid)
        if not order:
            bot.answer_callback_query(call.id, "الطلب مو موجود ❌", show_alert=True)
            return

        order["currency"] = "IQD" if is_iqd else "USD"
        order["updated_at"] = datetime.now()

        ikb = types.InlineKeyboardMarkup()
        if is_iqd:
            ikb.add(types.InlineKeyboardButton("📱 آسياسيل", callback_data=f"pay_asia_{oid}"))
            ikb.add(types.InlineKeyboardButton("💳 زين كاش", callback_data=f"pay_zain_{oid}"))
            ikb.add(types.InlineKeyboardButton("💸 ماستر كارد", callback_data=f"pay_master_{oid}"))
        else:
            ikb.add(types.InlineKeyboardButton("💰 Binance", callback_data=f"pay_binance_{oid}"))
        ikb.add(types.InlineKeyboardButton("❌ إلغاء الطلب", callback_data=f"cancel_order_{oid}"))

        cur_txt = "الدينار العراقي 🇮🇶" if is_iqd else "الدولار الأمريكي 💵"
        bot.answer_callback_query(call.id)

        discount_percent = order.get("discount_percent", 0)
        discount_value = order.get("discount_value", 0)
        subtotal = order.get("subtotal", order["total_price_value"] + discount_value)

        if discount_percent:
            price_text = (
                f"المجموع قبل الخصم: {subtotal} دينار ({order['price_usd_label']})\n"
                f"الخصم: {discount_percent}% (-{discount_value} دينار)\n"
                f"المجموع بعد الخصم: {order['total_price_value']} دينار"
            )
        else:
            price_text = (
                f"المجموع: {order['total_price_value']} دينار ({order['price_usd_label']})"
            )

        bot.edit_message_text(
            f"تمام حبي ✅\n"
            f"تفاصيل طلبك #{order['id']}:\n"
            f"السلعة: {order['product_name']} x{order['quantity']}\n"
            f"{price_text}\n"
            f"العملة المختارة: {cur_txt}\n\n"
            f"هسه اختار طريقة الدفع المناسبة إلك 👇",
            chat_id=chat_id,
            message_id=call.message.message_id,
            reply_markup=ikb,
        )
        return

    # ---------- اختيار طريقة الدفع ----------
    if data.startswith("pay_"):
        parts = data.split("_")
        if len(parts) < 3:
            bot.answer_callback_query(call.id, "خطأ بالكولباك ❌", show_alert=True)
            return
        method = parts[1]
        try:
            oid = int(parts[2])
        except Exception:
            bot.answer_callback_query(call.id, "خطأ برقم الطلب ❌", show_alert=True)
            return

        order = find_order(oid)
        if not order:
            bot.answer_callback_query(call.id, "الطلب مو موجود ❌", show_alert=True)
            return

        order["payment_method"] = method
        order["updated_at"] = datetime.now()

        bot.answer_callback_query(call.id)
        ikb = types.InlineKeyboardMarkup()
        text = ""

        if method == "asia":
            ikb.add(types.InlineKeyboardButton("📲 حوالة آسياسيل", callback_data=f"asia_transfer_{oid}"))
            ikb.add(types.InlineKeyboardButton("💳 كارت آسياسيل", callback_data=f"asia_card_{oid}"))
            ikb.add(types.InlineKeyboardButton("❌ إلغاء الطلب", callback_data=f"cancel_order_{oid}"))
            text = "طريقة الدفع: آسياسيل 📱\n\nتقدر تختار يا أما تحويل رصيد أو كارت تعبئة 👇"
        elif method == "zain":
            ikb.add(types.InlineKeyboardButton("❌ إلغاء الطلب", callback_data=f"cancel_order_{oid}"))
            text = (
                f"طريقة الدفع: زين كاش 💳\n\n"
                f"حوّل المبلغ: *{order['total_price_value']} دينار* على رقم زين كاش:\n"
                f"`{ZAINCASH_NUMBER}`\n\n"
                f"وبعدها ابعت صورة أو كابتشر لعملية التحويل هنا 🌹"
            )
        elif method == "master":
            ikb.add(types.InlineKeyboardButton("❌ إلغاء الطلب", callback_data=f"cancel_order_{oid}"))
            text = (
                f"طريقة الدفع: ماستر كارد 💳\n\n"
                f"تفاصيل الدفع:\n`{MASTER_NUMBER}`\n\n"
                f"بعد ما تكمل الدفع ابعت صورة أو كابتشر هنا 🌹"
            )
        elif method == "binance":
            ikb.add(types.InlineKeyboardButton("❌ إلغاء الطلب", callback_data=f"cancel_order_{oid}"))
            text = (
                f"طريقة الدفع: Binance 💰\n\n"
                f"حوّل المبلغ المقابل بالدولار على حسابنا:\n`{BINANCE_ID}`\n\n"
                f"وبعدها ابعت صورة أو كابتشر لعملية التحويل هنا 🌹"
            )
        else:
            bot.answer_callback_query(call.id, "طريقة دفع غير معروفة ❌", show_alert=True)
            return

        bot.edit_message_text(text, chat_id=chat_id, message_id=call.message.message_id, reply_markup=ikb)
        return

    # ---------- آسياسيل ----------
    if data.startswith("asia_transfer_"):
        try:
            oid = int(data.split("_")[2])
        except Exception:
            bot.answer_callback_query(call.id, "خطأ برقم الطلب ❌", show_alert=True)
            return
        order = find_order(oid)
        if not order:
            bot.answer_callback_query(call.id, "الطلب مو موجود ❌", show_alert=True)
            return

        bot.answer_callback_query(call.id)
        text = (
            f"حبي 🌹\n"
            f"حوّل مبلغ *{order['total_price_value']} دينار* على رقم آسياسيل التالي:\n"
            f"`{ASIA_NUMBER}`\n\n"
            f"بعد ما تكمل التحويل ابعت صورة أو كابتشر للرسالة أو التطبيق حتى نراجع طلبك ✅"
        )
        bot.edit_message_text(text, chat_id=chat_id, message_id=call.message.message_id)
        return

    if data.startswith("asia_card_"):
        try:
            oid = int(data.split("_")[2])
        except Exception:
            bot.answer_callback_query(call.id, "خطأ برقم الطلب ❌", show_alert=True)
            return
        order = find_order(oid)
        if not order:
            bot.answer_callback_query(call.id, "الطلب مو موجود ❌", show_alert=True)
            return

        ikb = types.InlineKeyboardMarkup()
        ikb.add(types.InlineKeyboardButton("📷 إرسال صورة الكارت", callback_data=f"asia_card_photo_{oid}"))
        ikb.add(types.InlineKeyboardButton("🔢 كتابة رمز الكارت", callback_data=f"asia_card_code_{oid}"))
        ikb.add(types.InlineKeyboardButton("❌ إلغاء الطلب", callback_data=f"cancel_order_{oid}"))

        bot.answer_callback_query(call.id)
        bot.edit_message_text(
            "تمام حبي ✅\nتقدر تبعث صورة الكارت أو تكتب الرمز يدوي 👇",
            chat_id=chat_id,
            message_id=call.message.message_id,
            reply_markup=ikb,
        )
        return

    if data.startswith("asia_card_photo_"):
        try:
            oid = int(data.split("_")[3])
        except Exception:
            bot.answer_callback_query(call.id, "خطأ برقم الطلب ❌", show_alert=True)
            return
        order = find_order(oid)
        if not order:
            bot.answer_callback_query(call.id, "الطلب مو موجود ❌", show_alert=True)
            return
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "حبي ابعث صورة الكارت هسه، وراح نربطها بأحدث طلب مفتوح مالك ✅")
        return

    if data.startswith("asia_card_code_"):
        try:
            oid = int(data.split("_")[3])
        except Exception:
            bot.answer_callback_query(call.id, "خطأ برقم الطلب ❌", show_alert=True)
            return
        order = find_order(oid)
        if not order:
            bot.answer_callback_query(call.id, "الطلب مو موجود ❌", show_alert=True)
            return
        user_states[uid] = {"state": "await_asia_card_code", "order_id": oid}
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "اكتب رمز الكارت بالكامل (بس أرقام)، وبدون مسافات لو ممكن ✅")
        return

    # ---------- تعديل رسالة الترحيب ----------
    if data == "admin_edit_welcome":
        admin_states[uid] = "edit_welcome"
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "ارسللي رسالة الترحيب الجديدة (Markdown)، وراح اعتمدها مباشرة ✅")
        return

    # ---------- إحصائيات ----------
    if data == "admin_stats":
        total_users = len(users)
        total_products = len(products)
        total_orders = len(orders)
        status_counts = {k: 0 for k in ORDER_STATUSES.keys()}
        for o in orders:
            if o["status"] in status_counts:
                status_counts[o["status"]] += 1

        text = (
            "📊 *إحصائيات المتجر:*\n\n"
            f"• عدد المستخدمين: `{total_users}`\n"
            f"• عدد السلع: `{total_products}`\n"
            f"• عدد الطلبات الكلي: `{total_orders}`\n\n"
            "تفصيل الحالات:\n" +
            "\n".join([f"- {ORDER_STATUSES[k]}: `{v}`" for k, v in status_counts.items()])
        )
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, text)
        return

    # ---------- قائمة السلع ----------
    if data == "admin_products":
        if not products:
            bot.answer_callback_query(call.id)
            bot.send_message(chat_id, "ماكو سلع مضافة حالياً 🌚")
            return
        lines = ["*قائمة السلع:*"]
        for p in products:
            mode = "تلقائي 🤖" if p.get("delivery_mode", "manual") == "auto" else "يدوي 👤"
            lines.append(
                f"{p['id']}) {p['name']} - {p['price_label']} / {p['price_usd']} - مدة: {p['duration_days']} يوم - {mode}"
            )
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "\n".join(lines))
        return

    # ---------- إضافة سلعة ----------
    if data == "admin_add_product":
        temp_data[uid] = {}
        admin_states[uid] = "add_name"
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "اكتب اسم السلعة اللي تريد تضيفها ✍️")
        return

    # ---------- حذف سلعة ----------
    if data == "admin_delete_product":
        if not products:
            bot.answer_callback_query(call.id)
            bot.send_message(chat_id, "ماكو سلع حتى تحذفها 🌚")
            return
        lines = ["اختار ID السلعة اللي تريد تحذفها:"]
        for p in products:
            lines.append(f"{p['id']}) {p['name']} - {p['price_label']}")
        admin_states[uid] = "delete_product"
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "\n".join(lines))
        return

    # ---------- إدارة الأدمنية ----------
    if data == "admin_admins":
        lines = ["*قائمة الأدمنية:*"]
        for a in ADMINS:
            mark = " (المالك)" if a == OWNER_ID else ""
            lines.append(f"- `{a}`{mark}")
        ikb = types.InlineKeyboardMarkup()
        ikb.add(types.InlineKeyboardButton("➕ إضافة أدمن", callback_data="admin_add_admin"))
        ikb.add(types.InlineKeyboardButton("🗑 حذف أدمن", callback_data="admin_del_admin"))
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "\n".join(lines), reply_markup=ikb)
        return

    if data == "admin_add_admin":
        admin_states[uid] = "add_admin"
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "ارسل آيدي الشخص اللي تريد تخليه أدمن (رقم) 👤")
        return

    if data == "admin_del_admin":
        admin_states[uid] = "del_admin"
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "ارسل آيدي الأدمن اللي تريد تحذفه (ما تقدر تحذف المالك) 🛑")
        return

    # ---------- إذاعات ----------
    if data == "admin_broadcast":
        ikb = types.InlineKeyboardMarkup()
        ikb.add(types.InlineKeyboardButton("🔊 للجميع", callback_data="bc_all"))
        ikb.add(types.InlineKeyboardButton("👤 للخاص", callback_data="bc_private"))
        ikb.add(types.InlineKeyboardButton("👥 للكروبات", callback_data="bc_groups"))
        ikb.add(types.InlineKeyboardButton("📣 للقنوات", callback_data="bc_channels"))
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "اختار نوع الإذاعة اللي تريد تسويها 👇", reply_markup=ikb)
        return

    if data in ["bc_all", "bc_private", "bc_groups", "bc_channels"]:
        admin_states[uid] = data
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "ارسل نص الإذاعة اللي تريد توصلها للناس ✍️")
        return

    # ---------- الاشتراك الإجباري ----------
    if data == "admin_forcesub":
        lines = ["*إعدادات الاشتراك الإجباري:*"]
        if not REQUIRED_CHANNELS:
            lines.append("ماكو قنوات مضافة حالياً.")
        else:
            for i, ch in enumerate(REQUIRED_CHANNELS, start=1):
                lines.append(f"{i}) {ch.get('title', 'قناة')} (`{ch.get('chat_id')}`)")
        ikb = types.InlineKeyboardMarkup()
        ikb.add(types.InlineKeyboardButton("➕ إضافة", callback_data="force_add"))
        ikb.add(types.InlineKeyboardButton("🗑 حذف", callback_data="force_del"))
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "\n".join(lines), reply_markup=ikb)
        return

    if data == "force_add":
        admin_states[uid] = "force_add"
        bot.answer_callback_query(call.id)
        bot.send_message(
            chat_id,
            "ارسل معلومات القناة بهالشكل:\n"
            "`@username اسم القناة`\n"
            "أو آيدي القناة مباشرة مثل: `-100xxxxxxxxxx`"
        )
        return

    if data == "force_del":
        if not REQUIRED_CHANNELS:
            bot.answer_callback_query(call.id)
            bot.send_message(chat_id, "ماكو قنوات مضافة حتى تحذفها 🌚")
            return
        lines = ["ارسل رقم القناة اللي تريد تحذفها من القائمة:"]
        for i, ch in enumerate(REQUIRED_CHANNELS, start=1):
            lines.append(f"{i}) {ch.get('title', 'قناة')} (`{ch.get('chat_id')}`)")
        admin_states[uid] = "force_del"
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "\n".join(lines))
        return

    # ---------- إدارة المخزون (التلقائي) ----------
    if data == "admin_stock":
        autos = [p for p in products if p.get("delivery_mode", "manual") == "auto"]
        if not autos:
            bot.answer_callback_query(call.id)
            bot.send_message(chat_id, "ماكو سلع تسليم تلقائي حالياً 🤖")
            return
        ikb = types.InlineKeyboardMarkup()
        for p in autos:
            cnt = len(p.get("stock", []))
            txt = f"{p['id']}) {p['name']} - مخزون: {cnt}"
            ikb.add(types.InlineKeyboardButton(txt, callback_data=f"admin_stock_{p['id']}"))
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "اختار السلعة اللي تريد تدير مخزونها 👇", reply_markup=ikb)
        return

    if data.startswith("admin_stock_"):
        try:
            pid = int(data.split("_")[2])
        except Exception:
            bot.answer_callback_query(call.id, "خطأ برقم السلعة ❌", show_alert=True)
            return
        p = next((pp for pp in products if pp["id"] == pid), None)
        if not p or p.get("delivery_mode", "manual") != "auto":
            bot.answer_callback_query(call.id, "هاي السلعة مو تسليم تلقائي ❌", show_alert=True)
            return
        cnt = len(p.get("stock", []))
        text = (
            f"*إدارة مخزون السلعة:*\n"
            f"ID: `{p['id']}`\n"
            f"الاسم: {p['name']}\n"
            f"المخزون الحالي: `{cnt}` حساب\n\n"
            "تقدر تضيف حسابات، تحذف آخر حساب، أو تمسح كل المخزون."
        )
        ikb = types.InlineKeyboardMarkup()
        ikb.add(types.InlineKeyboardButton("➕ إضافة حسابات", callback_data=f"stock_add_{pid}"))
        ikb.add(types.InlineKeyboardButton("🗑 حذف آخر حساب", callback_data=f"stock_pop_{pid}"))
        ikb.add(types.InlineKeyboardButton("🧹 حذف كل المخزون", callback_data=f"stock_clear_{pid}"))
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, text, reply_markup=ikb)
        return

    if data.startswith("stock_add_"):
        try:
            pid = int(data.split("_")[2])
        except Exception:
            bot.answer_callback_query(call.id, "خطأ برقم السلعة ❌", show_alert=True)
            return
        p = next((pp for pp in products if pp["id"] == pid), None)
        if not p:
            bot.answer_callback_query(call.id, "السلعة مو موجودة ❌", show_alert=True)
            return
        temp_data[uid] = {"stock_pid": pid}
        admin_states[uid] = "stock_add"
        bot.answer_callback_query(call.id)
        bot.send_message(
            chat_id,
            "ارسل الحسابات سطر سطر بهالشكل:\n"
            "`email:pass`\n"
            "`user|pass`\n"
            "كل حساب بسطر منفصل. لما تخلص ارسلهم برسالة وحدة ✅"
        )
        return

    if data.startswith("stock_pop_"):
        try:
            pid = int(data.split("_")[2])
        except Exception:
            bot.answer_callback_query(call.id, "خطأ برقم السلعة ❌", show_alert=True)
            return
        p = next((pp for pp in products if pp["id"] == pid), None)
        if not p:
            bot.answer_callback_query(call.id, "السلعة مو موجودة ❌", show_alert=True)
            return
        stock = p.get("stock", [])
        if not stock:
            bot.answer_callback_query(call.id, "المخزون فارغ أساساً 🌚", show_alert=True)
            return
        acc = stock.pop()
        p["stock"] = stock
        save_data()
        bot.answer_callback_query(call.id, "تم حذف آخر حساب من المخزون ✅", show_alert=True)
        bot.send_message(chat_id, f"آخر حساب تم حذفه من مخزون {p['name']}:\n`{acc}`")
        return

    if data.startswith("stock_clear_"):
        try:
            pid = int(data.split("_")[2])
        except Exception:
            bot.answer_callback_query(call.id, "خطأ برقم السلعة ❌", show_alert=True)
            return
        p = next((pp for pp in products if pp["id"] == pid), None)
        if not p:
            bot.answer_callback_query(call.id, "السلعة مو موجودة ❌", show_alert=True)
            return
        p["stock"] = []
        save_data()
        bot.answer_callback_query(call.id, "تم حذف كل مخزون هاي السلعة ✅", show_alert=True)
        bot.send_message(chat_id, f"تم مسح كل مخزون {p['name']} ✅")
        return

    # ---------- الطلبات: لوحة الإدارة ----------
    if data == "admin_orders":
        total = len(orders)
        status_counts = {k: 0 for k in ORDER_STATUSES.keys()}
        for o in orders:
            if o["status"] in status_counts:
                status_counts[o["status"]] += 1

        lines = [
            "📦 *إدارة الطلبات:*\n",
            f"إجمالي الطلبات: `{total}`",
            "",
            "اختار نوع الطلبات اللي تريد تشوفها 👇",
        ]

        ikb = types.InlineKeyboardMarkup()
        status_buttons = [
            ("await_payment", "💸 بإنتظار الدفع"),
            ("in_review", "📝 قيد المراجعة"),
            ("in_delivery", "🚚 قيد التسليم"),
            ("completed", "✅ مكتملة"),
            ("cancelled", "❌ ملغية"),
        ]
        for key, label in status_buttons:
            count = status_counts.get(key, 0)
            btn_text = f"{label} ({count})"
            ikb.add(types.InlineKeyboardButton(btn_text, callback_data=f"admin_orders_{key}"))

        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "\n".join(lines), reply_markup=ikb)
        return

    if data.startswith("admin_orders_") and data != "admin_orders":
        parts = data.split("_")

        if "prod" not in parts:
            status = "_".join(parts[2:])
            filtered = [o for o in orders if o["status"] == status]

            if not filtered:
                bot.answer_callback_query(call.id)
                bot.send_message(chat_id, "ماكو طلبات بهالحالة حالياً 🌚")
                return

            counts_by_product = {}
            for o in filtered:
                pid = o["product_id"]
                counts_by_product[pid] = counts_by_product.get(pid, 0) + 1

            ikb = types.InlineKeyboardMarkup()
            for pid, cnt in counts_by_product.items():
                p = next((pp for pp in products if pp["id"] == pid), None)
                if not p:
                    continue
                btn_text = f"{p['name']} ({cnt})"
                cb = f"admin_orders_{status}_prod_{pid}"
                ikb.add(types.InlineKeyboardButton(btn_text, callback_data=cb))

            nice_status = ORDER_STATUSES.get(status, status)
            bot.answer_callback_query(call.id)
            bot.send_message(
                chat_id,
                f"الطلبات بحالة: {nice_status}\nالخدمة: اختار الخدمة اللي تريد تشوف طلباتها 👇",
                reply_markup=ikb,
            )
            return

        idx_prod = parts.index("prod")
        status = "_".join(parts[2:idx_prod])
        try:
            pid = int(parts[idx_prod + 1])
        except Exception:
            bot.answer_callback_query(call.id, "خطأ برقم السلعة ❌", show_alert=True)
            return

        filtered = [
            o for o in orders
            if o["status"] == status and o["product_id"] == pid
        ]

        if not filtered:
            bot.answer_callback_query(call.id)
            bot.send_message(chat_id, "ماكو طلبات لهاي الخدمة بهالحالة 🌚")
            return

        ikb = types.InlineKeyboardMarkup()
        for o in sorted(filtered, key=lambda x: x["created_at"], reverse=True):
            btn_text = f"طلب #{o['id']} - {o['username']}"
            ikb.add(types.InlineKeyboardButton(btn_text, callback_data=f"admin_order_{o['id']}"))

        nice_status = ORDER_STATUSES.get(status, status)
        p = next((pp for pp in products if pp["id"] == pid), None)
        pname = p["name"] if p else "خدمة"
        bot.answer_callback_query(call.id)
        bot.send_message(
            chat_id,
            f"الطلبات بحالة: {nice_status}\nالخدمة: *{pname}*\nاختار الطلب اللي تريد تديره 👇",
            reply_markup=ikb,
        )
        return

    # ---------- تفاصيل طلب واحد ----------
    if data.startswith("admin_order_"):
        try:
            oid = int(data.split("_")[2])
        except Exception:
            bot.answer_callback_query(call.id, "خطأ برقم الطلب ❌", show_alert=True)
            return
        order = find_order(oid)
        if not order:
            bot.answer_callback_query(call.id, "الطلب مو موجود ❌", show_alert=True)
            return

        status_txt = ORDER_STATUSES.get(order["status"], order["status"])
        created = order["created_at"].strftime("%Y-%m-%d %H:%M")
        updated = order["updated_at"].strftime("%Y-%m-%d %H:%M")
        exp_txt = order["expires_at"].strftime("%Y-%m-%d %H:%M") if order["expires_at"] else "بدون صلاحية"

        client_answers = order.get("client_answers") or {}
        answers_text = ""
        if client_answers:
            answers_text = "\n\n*معلومات الزبون للطلب:*\n"
            for k, v in client_answers.items():
                answers_text += f"- *{k}:* {v}\n"

        discount_percent = order.get("discount_percent", 0)
        discount_value = order.get("discount_value", 0)
        subtotal = order.get("subtotal", order["total_price_value"] + discount_value)

        text = (
            f"*تفاصيل الطلب #{order['id']}:*\n\n"
            f"العميل: {order['username']} (`{order['user_id']}`)\n"
            f"السلعة: {order['product_name']} x{order['quantity']}\n"
            f"السعر: {order['price_label']} / {order['price_usd_label']}\n"
        )

        if discount_percent:
            text += (
                f"المجموع قبل الخصم: {subtotal} دينار\n"
                f"الخصم: {discount_percent}% (-{discount_value} دينار)\n"
                f"المجموع بعد الخصم: {order['total_price_value']} دينار\n"
            )
        else:
            text += f"المجموع: {order['total_price_value']} دينار\n"

        text += (
            f"العملة: {order.get('currency') or 'غير محددة'}\n"
            f"طريقة الدفع: {order.get('payment_method') or 'غير محددة'}\n"
            f"المدة: {order['duration_days']} يوم\n"
            f"تاريخ الإنشاء: {created}\n"
            f"آخر تحديث: {updated}\n"
            f"انتهاء الصلاحية: {exp_txt}\n"
            f"الحالة الحالية: {status_txt}"
            f"{answers_text}"
        )

        bot.answer_callback_query(call.id)
        try:
            bot.send_message(
                chat_id,
                text,
                reply_markup=owner_order_action_keyboard(order["id"])
            )
        except Exception:
            simple = (
                f"تفاصيل الطلب #{order['id']}:\n"
                f"آيدي العميل: {order['user_id']}\n"
                f"السلعة: {order['product_name']} x{order['quantity']}\n"
            )

            if discount_percent:
                simple += (
                    f"المجموع قبل الخصم: {subtotal} دينار\n"
                    f"الخصم: {discount_percent}% (-{discount_value} دينار)\n"
                    f"المجموع بعد الخصم: {order['total_price_value']} دينار\n"
                )
            else:
                simple += f"المجموع: {order['total_price_value']} دينار\n"

            simple += f"الحالة: {status_txt}"

            bot.send_message(
                chat_id,
                simple,
                reply_markup=owner_order_action_keyboard(order["id"]),
                parse_mode=None
            )
        return

    # ---------- المشاكل ----------
    if data == "admin_issues":
        if not issues:
            bot.answer_callback_query(call.id)
            bot.send_message(chat_id, "ما مسجلة عدنا مشاكل حالياً ✅")
            return
        ikb = types.InlineKeyboardMarkup()
        last_issues = issues[-10:]
        for iss in last_issues:
            btn_text = f"مشكلة #{iss['id']} - {iss['username']}"
            ikb.add(types.InlineKeyboardButton(btn_text, callback_data=f"issue_{iss['id']}"))
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "آخر المشاكل المسجلة 👇", reply_markup=ikb)
        return

    if data.startswith("issue_") and data != "issue_comp":
        try:
            iid = int(data.split("_")[1])
        except Exception:
            bot.answer_callback_query(call.id, "خطأ برقم المشكلة ❌", show_alert=True)
            return
        issue = next((i for i in issues if i["id"] == iid), None)
        if not issue:
            bot.answer_callback_query(call.id, "المشكلة مو موجودة ❌", show_alert=True)
            return

        bot.answer_callback_query(call.id)
        text = (
            f"*مشكلة #{issue['id']}:*\n"
            f"المستخدم: {issue['username']} (`{issue['user_id']}`)\n"
            f"التاريخ: {issue['created_at'].strftime('%Y-%m-%d %H:%M')}\n"
            f"الوصف:\n{issue['desc']}"
        )
        if issue.get("photo_file_id"):
            bot.send_photo(chat_id, issue["photo_file_id"], caption=text)
        else:
            bot.send_message(chat_id, text)
        return

    # ---------- الأرباح / التصدير ----------
    if data == "admin_profit":
        completed_orders = [o for o in orders if o["status"] == "completed"]
        total_revenue = sum(o["total_price_value"] for o in completed_orders)
        count = len(completed_orders)
        text = (
            "💰 *تقرير الأرباح:*\n\n"
            f"عدد الطلبات المكتملة: `{count}`\n"
            f"مجموع الأرباح (بالدينار): `{total_revenue}`\n\n"
            "تقدر تصدّر كل الطلبات إلى ملف CSV من الزر أدناه 👇"
        )
        ikb = types.InlineKeyboardMarkup()
        ikb.add(types.InlineKeyboardButton("📤 تصدير الطلبات (CSV)", callback_data="export_orders"))
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, text, reply_markup=ikb)
        return

    if data == "export_orders":
        filename = "orders_export.csv"
        export_orders_csv(filename)
        bot.answer_callback_query(call.id)
        with open(filename, "rb") as f:
            bot.send_document(chat_id, f, caption="هاذا ملف الطلبات بصيغة CSV حبي ✅")
        return

    # ---------- قائمة الحظر ----------
    if data == "admin_block_menu":
        lines = ["*إدارة الحظر:*"]
        if not BLOCKED_USERS:
            lines.append("حالياً ماكو أي مستخدم محظور ✅")
        else:
            lines.append("المستخدمين المحظورين:")
            for u in BLOCKED_USERS:
                mark = " (أدمن)" if u in ADMINS else ""
                lines.append(f"- `{u}`{mark}")
        ikb = types.InlineKeyboardMarkup()
        ikb.add(types.InlineKeyboardButton("🚫 حظر مستخدم", callback_data="admin_block_add"))
        ikb.add(types.InlineKeyboardButton("✅ فك حظر مستخدم", callback_data="admin_block_remove"))
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "\n".join(lines), reply_markup=ikb)
        return

    if data == "admin_block_add":
        admin_states[uid] = "block_add"
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "ارسل آيدي الشخص اللي تريد *تحظره* (رقم) 🚫")
        return

    if data == "admin_block_remove":
        admin_states[uid] = "block_remove"
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "ارسل آيدي الشخص اللي تريد *تفك الحظر* عنه (رقم) ✅")
        return

    # ---------- وضع الصيانة ----------
    if data == "admin_maintenance":
        state_txt = "مفعل 🚧" if MAINTENANCE_MODE else "متوقف ✅"
        lines = [
            "*إعداد وضع الصيانة:*",
            f"الحالة الحالية: {state_txt}",
            "",
            "اذا تفعل الصيانة، المستخدمين العاديين ما راح يقدرون يستخدمون البوت."
        ]
        ikb = types.InlineKeyboardMarkup()
        ikb.add(types.InlineKeyboardButton("🚧 تفعيل الصيانة", callback_data="admin_maintenance_on"))
        ikb.add(types.InlineKeyboardButton("✅ إيقاف الصيانة", callback_data="admin_maintenance_off"))
        bot.answer_callback_query(call.id)
        bot.send_message(chat_id, "\n".join(lines), reply_markup=ikb)
        return

    if data == "admin_maintenance_on":
        MAINTENANCE_MODE = True
        save_data()
        bot.answer_callback_query(call.id, "تم تفعيل وضع الصيانة 🚧", show_alert=True)
        bot.send_message(chat_id, "تم تفعيل وضع الصيانة، هسه بس الإدارة تكدر تستخدم البوت ✅")
        return

    if data == "admin_maintenance_off":
        MAINTENANCE_MODE = False
        save_data()
        bot.answer_callback_query(call.id, "تم إيقاف وضع الصيانة ✅", show_alert=True)
        bot.send_message(chat_id, "تم إيقاف وضع الصيانة، هسه كل المستخدمين يكدرون يستعملون البوت 🌟")
        return

    bot.answer_callback_query(call.id, "هاذ الزر حالياً مو مفعّل أو صار خطأ بسيط 🌚", show_alert=True)


# =========================
# هاندلر الصور
# =========================

@bot.message_handler(content_types=["photo"])
def handle_photos(message):
    register_user(message)
    uid = message.from_user.id
    chat_id = message.chat.id

    # إضافة صورة سلعة جديدة من الأدمن
    if uid in ADMINS and admin_states.get(uid) == "add_image_photo":
        file_id = message.photo[-1].file_id
        data = temp_data.get(uid, {})
        data["image_file_id"] = file_id

        pid = products[-1]["id"] + 1 if products else 1
        product = {
            "id": pid,
            "name": data["name"],
            "price_label": data["price_label"],
            "price_value": data["price_value"],
            "price_usd": data["price_usd"],
            "duration_days": data["duration_days"],
            "desc": data["desc"],
            "required_fields": data.get("required_fields", []),
            "image_file_id": data.get("image_file_id"),
            "delivery_mode": data.get("delivery_mode", "manual"),
            "stock": [],
        }
        products.append(product)
        save_data()
        admin_states.pop(uid, None)
        temp_data.pop(uid, None)
        bot.reply_to(
            message,
            f"تم إضافة السلعة مع الصورة بنجاح ✅\nID: {pid}\nالاسم: {product['name']}\nالسعر: {product['price_label']} / {product['price_usd']}"
        )
        return

    if MAINTENANCE_MODE and uid not in ADMINS:
        bot.reply_to(
            message,
            "حبي البوت حالياً داخل *وضع الصيانة* 🚧\n"
            "ما نكدر نستلم تحويلات حالياً، جرّب بعدين 🙏"
        )
        return

    if uid in BLOCKED_USERS and uid not in ADMINS:
        bot.reply_to(
            message,
            "آسف حبي، انت *محظور* من استخدام البوت 🚫\n"
            f"اذا تشوف هذا خطأ تواصل وي المطوّر: {DEVELOPER_USERNAME}"
        )
        return

    state = user_states.get(uid, {}).get("state")

    if state == "issue_photo":
        desc = issue_temp.get(uid, {}).get("desc", "- بدون وصف -")
        file_id = message.photo[-1].file_id
        issue_id = len(issues) + 1
        issue_obj = {
            "id": issue_id,
            "user_id": uid,
            "username": format_username(message.from_user),
            "desc": desc,
            "photo_file_id": file_id,
            "created_at": datetime.now(),
        }
        issues.append(issue_obj)
        user_states.pop(uid, None)
        issue_temp.pop(uid, None)

        bot.reply_to(message, f"تم تسجيل مشكلتك برقم #{issue_id} ✅\nراح تتم مراجعتها من قبل الإدارة بأقرب وقت 🙏")

        try:
            caption = (
                f"مشكلة جديدة #{issue_id} ⚠️\n"
                f"المستخدم: {issue_obj['username']} (`{issue_obj['user_id']}`)\n"
                f"الوصف:\n{desc}"
            )
            bot.send_photo(OWNER_ID, file_id, caption=caption)
        except Exception:
            pass
        return

    # إثبات تحويل
    missing = check_required_subs(uid)
    if missing:
        send_subscribe_message(chat_id)
        return

    caption = message.caption or ""
    has_target = bool(TARGET_NUMBER and TARGET_NUMBER.strip() and TARGET_NUMBER in caption)
    order = get_last_open_order_for_user(uid, status="await_payment")

    if order:
        order["status"] = "in_review"
        order["updated_at"] = datetime.now()

    photo_info = {
        "file_id": message.photo[-1].file_id,
        "user_id": uid,
        "order_id": order["id"] if order else None,
        "caption": caption,
        "has_target": has_target,
        "created_at": datetime.now(),
    }
    photos.append(photo_info)

    recv_time = datetime.now().strftime("%Y-%m-%d %H:%M")
    text_lines = [
        "استلمنا إثبات الدفع مالك ✅",
        f"وقت الاستلام: `{recv_time}`",
    ]
    if order:
        text_lines.append(f"رقم الطلب: `#{order['id']}`")
        text_lines.append("حالة الطلب: 📝 قيد المراجعة من قبل الإدارة")
    else:
        text_lines.append("ما لكينا طلب مفتوح بإنتظار الدفع، بس راح نراجع التحويل ونتواصل وياك ✅")
    text_lines.append(f"للمتابعة السريعة تواصل وي المطوّر: {DEVELOPER_USERNAME}")
    bot.reply_to(message, "\n".join(text_lines))

    try:
        bot.forward_message(OWNER_ID, chat_id, message.message_id)
    except Exception as e:
        print("خطأ أثناء تحويل صورة الإثبات للمالك:", e)

    try:
        info_lines = [
            "إثبات دفع جديد 💸",
            f"من المستخدم: {format_username(message.from_user)} (ID: {uid})",
        ]
        if order:
            info_lines.append(f"مرتبط بالطلب رقم: #{order['id']}")
        else:
            info_lines.append("⚠️ غير مرتبط بأي طلب مفتوح تلقائياً.")
        info_lines.append(f"يحتوي رقم الهدف؟ {'نعم ✅' if has_target else 'لا ❌'}")

        bot.send_message(
            OWNER_ID,
            "\n".join(info_lines),
            parse_mode=None
        )

        if order:
            bot.send_message(
                OWNER_ID,
                f"تحكم بحالة الطلب #{order['id']} 👇",
                reply_markup=owner_order_action_keyboard(order["id"]),
                parse_mode=None
            )
    except Exception as e:
        print("خطأ أثناء إرسال إشعار الإثبات للمالك:", e)


# =========================
# هاندلر النصوص
# =========================

@bot.message_handler(content_types=["text"])
def handle_text(message):
    register_user(message)
    uid = message.from_user.id
    chat_id = message.chat.id
    text = (message.text or "").strip()

    if MAINTENANCE_MODE and uid not in ADMINS:
        bot.reply_to(
            message,
            "حبي البوت حالياً داخل *وضع الصيانة* 🚧\n"
            "رجع جرّب بعدين، وأي استفسار راسل المطوّر: "
            f"{DEVELOPER_USERNAME}"
        )
        return

    if uid in BLOCKED_USERS and uid not in ADMINS:
        bot.reply_to(
            message,
            "آسف حبي، انت *محظور* من استخدام البوت 🚫\n"
            f"اذا تشوف هذا الشي خطأ، تواصل وي المطوّر: {DEVELOPER_USERNAME}"
        )
        return

    # ===== حالات الأدمن =====
    if uid in ADMINS and uid in admin_states:
        state = admin_states[uid]

        if state == "edit_welcome":
            global WELCOME_TEXT
            WELCOME_TEXT = text
            save_data()
            admin_states.pop(uid, None)
            bot.reply_to(message, "تم تحديث رسالة الترحيب بنجاح ✅")
            return

        if state == "add_name":
            temp_data[uid]["name"] = text
            admin_states[uid] = "add_price_iqd"
            bot.reply_to(message, "تمام، هسه ارسل السعر بالدينار (مثلاً: 5000 دينار) 💵")
            return

        if state == "add_price_iqd":
            temp_data[uid]["price_label"] = text
            m = re.search(r"\d+", text.replace(",", ""))
            if not m:
                bot.reply_to(message, "ما قدرت استخرج رقم من السعر، حاول تكتبه بهالشكل: 5000 دينار")
                return
            temp_data[uid]["price_value"] = int(m.group())
            admin_states[uid] = "add_price_usd"
            bot.reply_to(message, "زين، هسه ارسل السعر بالدولار (مثلاً: 5$) 💲")
            return

        if state == "add_price_usd":
            temp_data[uid]["price_usd"] = text
            admin_states[uid] = "add_duration"
            bot.reply_to(message, "كم يوم تبقى صلاحية الاشتراك؟ ارسل رقم الأيام فقط (مثلاً: 30)")
            return

        if state == "add_duration":
            m = re.search(r"\d+", text)
            if not m:
                bot.reply_to(message, "ارسل رقم الأيام بس، مثلاً: 30")
                return
            temp_data[uid]["duration_days"] = int(m.group())
            admin_states[uid] = "add_delivery_mode"
            bot.reply_to(
                message,
                "نوع التسليم؟ اكتب:\n"
                "*يدوي* = انت تسلم الحسابات\n"
                "*تلقائي* = البوت يرسل الحسابات من المخزون تلقائياً 🤖"
            )
            return

        if state == "add_delivery_mode":
            t = text.strip().lower()
            if t in ["يدوي", "manual", "1"]:
                temp_data[uid]["delivery_mode"] = "manual"
            elif t in ["تلقائي", "اوتو", "اتوماتيك", "auto", "2"]:
                temp_data[uid]["delivery_mode"] = "auto"
            else:
                bot.reply_to(message, "اختار *يدوي* أو *تلقائي* فقط حبي 🙏")
                return
            admin_states[uid] = "add_desc"
            bot.reply_to(message, "اكتب وصف مختصر عن السلعة ✍️")
            return

        if state == "add_desc":
            temp_data[uid]["desc"] = text
            admin_states[uid] = "add_required_fields"
            bot.reply_to(
                message,
                "زين حبي ✅\n"
                "هسه اكتب المعلومات اللي تحتاجها من الزبون لهاي الخدمة.\n"
                "كل معلومة بسطر وحد، مثلاً:\n"
                "الايميل\nرابط الحساب\n...\n"
                "اذا ما تحتاج معلومات اكتب *تخطي*."
            )
            return

        if state == "add_required_fields":
            if text.lower() in ["تخطي", "skip", "no", "لا"]:
                req_fields = []
            else:
                req_fields = [ln.strip() for ln in text.splitlines() if ln.strip()]
            temp_data[uid]["required_fields"] = req_fields
            admin_states[uid] = "add_image_photo"
            bot.reply_to(
                message,
                "تمام ✅\n"
                "اذا تحب تخلي *صورة للسلعة* ابعثها هسه.\n"
                "واذا ما تحتاج صورة اكتب *تخطي*."
            )
            return

        if state == "add_image_photo":
            if text.lower() in ["تخطي", "skip", "no", "لا"]:
                data = temp_data.get(uid, {})
                data["image_file_id"] = None
                pid = products[-1]["id"] + 1 if products else 1
                product = {
                    "id": pid,
                    "name": data["name"],
                    "price_label": data["price_label"],
                    "price_value": data["price_value"],
                    "price_usd": data["price_usd"],
                    "duration_days": data["duration_days"],
                    "desc": data["desc"],
                    "required_fields": data.get("required_fields", []),
                    "image_file_id": None,
                    "delivery_mode": data.get("delivery_mode", "manual"),
                    "stock": [],
                }
                products.append(product)
                save_data()
                admin_states.pop(uid, None)
                temp_data.pop(uid, None)
                bot.reply_to(
                    message,
                    f"تم إضافة السلعة بدون صورة ✅\nID: {pid}\nالاسم: {product['name']}\nالسعر: {product['price_label']} / {product['price_usd']}"
                )
                return
            else:
                bot.reply_to(message, "اذا تريد تكمل بدون صورة اكتب *تخطي*، أو ابعث صورة السلعة 🌹")
                return

        if state == "delete_product":
            try:
                pid = int(text)
            except Exception:
                bot.reply_to(message, "ارسل ID سلعة صحيح (رقم) ❌")
                return
            p = next((pr for pr in products if pr["id"] == pid), None)
            if not p:
                bot.reply_to(message, "ما لكيت سلعة بهذا ID ❌")
                return
            products.remove(p)
            save_data()
            admin_states.pop(uid, None)
            bot.reply_to(message, f"تم حذف السلعة {p['name']} (ID: {pid}) ✅")
            return

        if state == "add_admin":
            try:
                new_id = int(text)
            except Exception:
                bot.reply_to(message, "ارسل آيدي رقمي صحيح ❌")
                return
            ADMINS.add(new_id)
            save_data()
            admin_states.pop(uid, None)
            bot.reply_to(message, f"تم إضافة `{new_id}` إلى قائمة الأدمنية ✅")
            return

        if state == "del_admin":
            try:
                rem_id = int(text)
            except Exception:
                bot.reply_to(message, "ارسل آيدي رقمي صحيح ❌")
                return
            if rem_id == OWNER_ID:
                bot.reply_to(message, "ما تقدر تحذف المالك من الأدمنية 🛑")
                return
            if rem_id not in ADMINS:
                bot.reply_to(message, "هذا الآيدي مو موجود بقائمة الأدمنية ❌")
                return
            ADMINS.remove(rem_id)
            save_data()
            admin_states.pop(uid, None)
            bot.reply_to(message, f"تم حذف `{rem_id}` من قائمة الأدمنية ✅")
            return

        if state in ["bc_all", "bc_private", "bc_groups", "bc_channels"]:
            kind = state.split("_", 1)[1]
            sent = do_broadcast(kind, text)
            admin_states.pop(uid, None)
            bot.reply_to(message, f"تم إرسال الإذاعة إلى `{sent}` شات ✅")
            return

        if state == "force_add":
            parts = text.split()
            if not parts:
                bot.reply_to(message, "ارسل بيانات القناة بشكل صحيح 🙏")
                return
            identifier = parts[0]
            chat_id_candidate = identifier
            if identifier.startswith("@"):
                chat_id_candidate = identifier
            else:
                try:
                    chat_id_candidate = int(identifier)
                except Exception:
                    bot.reply_to(message, "معرّف القناة غير صحيح ❌")
                    return
            try:
                member = bot.get_chat_member(chat_id_candidate, BOT_ID)
                if member.status not in ["administrator", "creator"]:
                    bot.reply_to(message, "لازم تضيف البوت أدمن بالقناة أولاً، بعدها حاول مرة ثانية 🛑")
                    return
                chat_info = bot.get_chat(chat_id_candidate)
                REQUIRED_CHANNELS.append({
                    "chat_id": chat_info.id,
                    "title": chat_info.title or identifier,
                })
                save_data()
                admin_states.pop(uid, None)
                bot.reply_to(message, f"تم إضافة القناة {chat_info.title} للاشتراك الإجباري ✅")
            except Exception:
                bot.reply_to(message, f"ما قدرت أوصل للقناة، تأكد من المعطيات وحاول مرة ثانية ❌")
            return

        if state == "force_del":
            if not REQUIRED_CHANNELS:
                admin_states.pop(uid, None)
                bot.reply_to(message, "ماكو قنوات مضافة حالياً 🌚")
                return
            try:
                idx = int(text)
            except Exception:
                bot.reply_to(message, "ارسل رقم صحيح من القائمة ❌")
                return
            if idx < 1 or idx > len(REQUIRED_CHANNELS):
                bot.reply_to(message, "الرقم خارج نطاق القائمة ❌")
                return
            ch = REQUIRED_CHANNELS.pop(idx - 1)
            save_data()
            admin_states.pop(uid, None)
            bot.reply_to(message, f"تم حذف القناة {ch.get('title', 'قناة')} من الاشتراك الإجباري ✅")
            return

        if state == "block_add":
            try:
                ban_id = int(text)
            except Exception:
                bot.reply_to(message, "ارسل آيدي رقمي صحيح ❌")
                return
            if ban_id == OWNER_ID:
                bot.reply_to(message, "ما تقدر تحظر المالك يا ذكي 😂")
                return
            if ban_id in ADMINS:
                bot.reply_to(message, "هذا المستخدم أدمن، يفضّل ما تحظره من هنا 🙏")
            BLOCKED_USERS.add(ban_id)
            save_data()
            admin_states.pop(uid, None)
            bot.reply_to(message, f"تم حظر المستخدم `{ban_id}` من البوت 🚫")
            try:
                bot.send_message(
                    ban_id,
                    "تم حظرك من استخدام هذا البوت 🚫\n"
                    f"للاستفسار تواصل وي المطوّر: {DEVELOPER_USERNAME}"
                )
            except Exception:
                pass
            return

        if state == "block_remove":
            try:
                ban_id = int(text)
            except Exception:
                bot.reply_to(message, "ارسل آيدي رقمي صحيح ❌")
                return
            if ban_id in BLOCKED_USERS:
                BLOCKED_USERS.remove(ban_id)
                save_data()
                bot.reply_to(message, f"تم فك الحظر عن `{ban_id}` ✅")
            else:
                bot.reply_to(message, "هذا المستخدم أصلاً مو محظور 🌚")
            admin_states.pop(uid, None)
            return

        if state == "stock_add":
            pid = temp_data.get(uid, {}).get("stock_pid")
            p = next((pp for pp in products if pp["id"] == pid), None)
            if not p:
                admin_states.pop(uid, None)
                temp_data.pop(uid, None)
                bot.reply_to(message, "السلعة مو موجودة بعد، يمكن انحذفت 🌚")
                return
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            if not lines:
                bot.reply_to(message, "ما شفت أي حساب بالرسالة، ارسلهم سطر سطر 🙏")
                return
            stock = p.get("stock", [])
            stock.extend(lines)
            p["stock"] = stock
            save_data()
            added = len(lines)
            total = len(stock)
            admin_states.pop(uid, None)
            temp_data.pop(uid, None)
            bot.reply_to(
                message,
                f"تم إضافة `{added}` حساب إلى مخزون {p['name']} ✅\n"
                f"المخزون الحالي: `{total}` حساب"
            )
            return

    # ===== حالات المستخدم =====
    if uid in user_states:
        state = user_states[uid]["state"]

        if state == "await_quantity":
            if not text.isdigit():
                bot.reply_to(message, "ارسل عدد الحسابات كرقم فقط حبي، مثلاً: 3")
                return
            qty = int(text)
            if qty <= 0:
                bot.reply_to(message, "لازم يكون العدد أكبر من صفر 🌚")
                return
            pid = user_states[uid]["product_id"]
            product = next((p for p in products if p["id"] == pid), None)
            if not product:
                bot.reply_to(message, "السلعة ما عاد موجودة، جرّب تختار من جديد ❌")
                user_states.pop(uid, None)
                return

            order = create_order(message.from_user, product, qty)
            user_states.pop(uid, None)

            send_owner_new_order(order, message.from_user)

            req_fields = product.get("required_fields") or []
            if req_fields:
                user_states[uid] = {
                    "state": "await_required_info",
                    "order_id": order["id"],
                    "field_index": 0,
                }
                first_q = req_fields[0]
                bot.reply_to(
                    message,
                    f"تم إنشاء طلبك ✅\n"
                    f"رقم الطلب: `#{order['id']}`\n"
                    f"قبل ما نكمل، جاوب على هذي المعلومة لو سمحت:\n\n"
                    f"*{first_q}*"
                )
                return

            discount_percent = order.get("discount_percent", 0)
            discount_value = order.get("discount_value", 0)
            subtotal = order.get("subtotal", order["total_price_value"] + discount_value)

            if discount_percent:
                price_text = (
                    f"المجموع قبل الخصم: {subtotal} دينار ({order['price_usd_label']})\n"
                    f"الخصم: {discount_percent}% (-{discount_value} دينار)\n"
                    f"المجموع بعد الخصم: {order['total_price_value']} دينار"
                )
            else:
                price_text = (
                    f"المجموع التقريبي: {order['total_price_value']} دينار ({order['price_usd_label']})"
                )

            ikb = types.InlineKeyboardMarkup()
            ikb.add(types.InlineKeyboardButton("🇮🇶 الدينار العراقي", callback_data=f"cur_iqd_{order['id']}"))
            ikb.add(types.InlineKeyboardButton("💵 الدولار الأمريكي", callback_data=f"cur_usd_{order['id']}"))
            ikb.add(types.InlineKeyboardButton("❌ إلغاء الطلب", callback_data=f"cancel_order_{order['id']}"))

            bot.reply_to(
                message,
                f"تم إنشاء طلبك ✅\n"
                f"رقم الطلب: `#{order['id']}`\n"
                f"السلعة: {order['product_name']} x{order['quantity']}\n"
                f"{price_text}\n\n"
                f"اختار العملة اللي تحب تدفع بيها 👇",
                reply_markup=ikb,
            )
            return

        if state == "await_required_info":
            oid = user_states[uid]["order_id"]
            idx = user_states[uid]["field_index"]
            order = find_order(oid)
            if not order:
                user_states.pop(uid, None)
                bot.reply_to(message, "الطلب ما عاد موجود، حاول تنشئ طلب جديد 🌚")
                return
            product = next((p for p in products if p["id"] == order["product_id"]), None)
            if not product:
                user_states.pop(uid, None)
                bot.reply_to(message, "السلعة ما عاد موجودة، جرّب تختار من جديد ❌")
                return

            req_fields = product.get("required_fields") or []
            if idx >= len(req_fields):
                user_states.pop(uid, None)
            else:
                field_name = req_fields[idx]
                order["client_answers"][field_name] = text
                order["updated_at"] = datetime.now()
                idx += 1

                if idx < len(req_fields):
                    user_states[uid]["field_index"] = idx
                    next_q = req_fields[idx]
                    bot.reply_to(
                        message,
                        f"شكراً 🌹\n"
                        f"هسه جاوب على هذي المعلومة هم:\n\n"
                        f"*{next_q}*"
                    )
                    return
                else:
                    user_states.pop(uid, None)
                    ikb = types.InlineKeyboardMarkup()
                    ikb.add(types.InlineKeyboardButton("🇮🇶 الدينار العراقي", callback_data=f"cur_iqd_{order['id']}"))
                    ikb.add(types.InlineKeyboardButton("💵 الدولار الأمريكي", callback_data=f"cur_usd_{order['id']}"))
                    ikb.add(types.InlineKeyboardButton("❌ إلغاء الطلب", callback_data=f"cancel_order_{order['id']}"))

                    bot.reply_to(
                        message,
                        "تمام حبي ✅\n"
                        "تم تسجيل معلوماتك المطلوبة للطلب.\n"
                        "هسه اختار العملة اللي تحب تدفع بيها 👇",
                        reply_markup=ikb,
                    )
                    return

        if state == "issue_desc":
            issue_temp[uid] = {"desc": text}
            user_states[uid] = {"state": "issue_photo"}
            bot.reply_to(
                message,
                "تمام حبي ✅\n"
                "اذا عندك صورة توضح المشكلة ابعتها هسه.\n"
                "واذا ما عندك صورة اكتب كلمة *تخطي*."
            )
            return

        if state == "issue_photo":
            if text.lower() in ["تخطي", "تجاوز", "skip", "no", "لا"]:
                desc = issue_temp.get(uid, {}).get("desc", "- بدون وصف -")
                issue_id = len(issues) + 1
                issue_obj = {
                    "id": issue_id,
                    "user_id": uid,
                    "username": format_username(message.from_user),
                    "desc": desc,
                    "photo_file_id": None,
                    "created_at": datetime.now(),
                }
                issues.append(issue_obj)
                user_states.pop(uid, None)
                issue_temp.pop(uid, None)
                bot.reply_to(message, f"تم تسجيل مشكلتك برقم #{issue_id} ✅\nراح نتواصل وياك إذا احتجنا تفاصيل أكثر 🙏")
                try:
                    bot.send_message(
                        OWNER_ID,
                        f"مشكلة جديدة بدون صورة #{issue_id} ⚠️\n"
                        f"المستخدم: {issue_obj['username']} (`{issue_obj['user_id']}`)\n"
                        f"الوصف:\n{desc}"
                    )
                except Exception:
                    pass
                return
            else:
                bot.reply_to(message, "اذا تحب تضيف صورة للمشكلة ابعثها، أو اكتب *تخطي* حتى نكمل بدون صورة 🙏")
                return

        if state == "await_asia_card_code":
            code = re.sub(r"\D+", "", text)
            if not (10 <= len(code) <= 25):
                bot.reply_to(message, "يبدو الكود مو صحيح، تأكد تكتبه كامل وبس أرقام 🙏")
                return
            oid = user_states[uid].get("order_id")
            order = find_order(oid) if oid else get_last_open_order_for_user(uid, "await_payment")
            if order:
                order["status"] = "in_review"
                order["updated_at"] = datetime.now()
            user_states.pop(uid, None)

            cards.append({
                "code": code,
                "user_id": uid,
                "order_id": order["id"] if order else None,
                "created_at": datetime.now(),
            })

            bot.reply_to(
                message,
                "استلمنا كود الكارت ✅\n"
                f"{'رقم الطلب: #' + str(order['id']) if order else 'ما لكينا طلب مفتوح، راح يتم ربط الكارت يدوياً.'}\n"
                f"للمتابعة تواصل وي المطوّر: {DEVELOPER_USERNAME}"
            )
            try:
                info = [
                    "كارت آسياسيل جديد 🔐",
                    f"من المستخدم: {format_username(message.from_user)} (ID: {uid})",
                    f"الكود: `{code}`",
                ]
                if order:
                    info.append(f"مرتبط بالطلب: #{order['id']}")
                bot.send_message(OWNER_ID, "\n".join(info), parse_mode=None)
            except Exception as e:
                print("خطأ في إشعار كود الآسيا:", e)
            return

    # ===== أزرار الكيبورد =====
    if text == "📦 السلع / العروض":
        if not products:
            bot.reply_to(message, "حالياً ماكو سلع مضافة، انتظر يضيفلك المطوّر عروض 🔜")
            return
        bot.reply_to(message, "هاي السلع / العروض المتوفرة حالياً 👇", reply_markup=products_keyboard())
        return

    if text == "📞 التواصل مع المطوّر":
        bot.reply_to(
            message,
            f"للتواصل ويا المطوّر أو المالك استخدم:\n{DEVELOPER_USERNAME} 📩"
        )
        return

    if text == "📋 طلباتي":
        summary = user_orders_summary(uid)
        bot.reply_to(message, summary)
        return

    if text == "⚠️ الإبلاغ عن مشكلة":
        ikb = types.InlineKeyboardMarkup()
        ikb.add(types.InlineKeyboardButton("🎫 طلب تعويض", callback_data="issue_comp"))
        bot.reply_to(
            message,
            "اذا عندك مشكلة بحساب، اشتراك، أو طلب سابق، تقدر تطلب تعويض من هنا 👇",
            reply_markup=ikb,
        )
        return

    # ===== احتمال كارت تعبئة نصي =====
    if text.isdigit() and 10 <= len(text) <= 25:
        code = text
        order = get_last_open_order_for_user(uid, "await_payment")
        if order:
            order["status"] = "in_review"
            order["updated_at"] = datetime.now()
        cards.append({
            "code": code,
            "user_id": uid,
            "order_id": order["id"] if order else None,
            "created_at": datetime.now(),
        })
        bot.reply_to(
            message,
            "استلمنا كود الكارت ✅\n"
            f"{'رقم الطلب: #' + str(order['id']) if order else 'ما لكينا طلب مفتوح، راح يتم ربط الكارت يدوياً.'}\n"
            f"للمتابعة تواصل وي المطوّر: {DEVELOPER_USERNAME}"
        )
        try:
            info = [
                "كارت تعبئة جديد 🔐",
                f"من المستخدم: {format_username(message.from_user)} (ID: {uid})",
                f"الكود: `{code}`",
            ]
            if order:
                info.append(f"مرتبط بالطلب: #{order['id']}")
            bot.send_message(OWNER_ID, "\n".join(info), parse_mode=None)
        except Exception as e:
            print("خطأ في إشعار كارت التعبئة:", e)
        return

    bot.reply_to(
        message,
        "ما فهمت عليك حبي 🌚\n"
        "استعمل الأزرار بالأسفل حتى تتنقل بين أقسام البوت 👇",
        reply_markup=main_menu_keyboard(),
    )


# =========================
# تشغيل ثريد انتهاء الصلاحيات وبدء البوت
# =========================

if __name__ == "__main__":
    t = threading.Thread(target=expiry_worker, daemon=True)
    t.start()
    print("Bot is running...")
    bot.infinity_polling(timeout=60, skip_pending=True)