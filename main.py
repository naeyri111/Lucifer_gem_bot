import os
import time
import json
import hmac
import hashlib
import random
import string
import urllib.parse
from datetime import datetime
import requests
from threading import Thread
from flask import Flask, request, jsonify
import telebot
from telebot import types

# غیرفعال کردن هشدارهای SSL
requests.packages.urllib3.disable_warnings()

# ==================== وب‌سرور زنده نگه داشتن (Render) + اپ داخلی (Mini App) ====================
app = Flask('')

@app.route('/')
def home():
    return "Bot is alive!"

def validate_webapp_init_data(init_data_str, bot_token):
    """
    داده‌ی initData که تلگرام از داخل Mini App برای ما می‌فرستد را طبق مستندات رسمی
    تلگرام اعتبارسنجی می‌کند (امضای HMAC) تا مطمئن شویم درخواست واقعاً از طرف
    خود تلگرام و همان کاربر است، نه یک درخواست جعلی.
    """
    try:
        parsed = dict(urllib.parse.parse_qsl(init_data_str))
        received_hash = parsed.pop('hash', None)
        if not received_hash:
            return None
        data_check_string = '\n'.join(f"{k}={v}" for k, v in sorted(parsed.items()))
        secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
        computed_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
        if computed_hash != received_hash:
            return None
        user_json = parsed.get('user')
        if not user_json:
            return None
        return json.loads(user_json)
    except Exception as e:
        print(f"[validate_webapp_init_data] خطا: {e}")
        return None

@app.route('/api/my_services')
def api_my_services():
    init_data = request.args.get('initData', '')
    user_info = validate_webapp_init_data(init_data, BOT_TOKEN)
    if not user_info:
        return jsonify({"error": "invalid_init_data"}), 403

    user_id = user_info['id']
    u_data = get_user_data(user_id)

    services_out = []
    for srv in u_data.get('services', []):
        username = srv.get('username')
        used_gb, total_gb, days_left = 0, None, None
        success, res = fetch_user_traffic_status(username)
        if success:
            used_gb = round(res.get('used_traffic', 0) / (1024**3), 2)
            dl = res.get('data_limit', 0)
            total_gb = round(dl / (1024**3), 2) if dl > 0 else None
            exp = res.get('expire', 0)
            if exp:
                days_left = max(0, int((exp - time.time()) // 86400))
        services_out.append({
            "username": username,
            "plan_name": srv.get('plan_name', ''),
            "sub_url": make_absolute_sub_url(srv.get('sub_url'), username),
            "used_gb": used_gb,
            "total_gb": total_gb,
            "days_left": days_left,
        })

    return jsonify({"services": services_out, "wallet": u_data.get('wallet', 0)})

MINI_APP_HTML = """
<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no">
<title>LUCIFER VPN</title>
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: 'Segoe UI', Tahoma, sans-serif;
    background: linear-gradient(135deg, #6a11cb 0%, #2575fc 45%, #ff5f6d 100%);
    min-height: 100vh;
    padding: 16px;
    color: #fff;
  }
  h1 {
    text-align: center;
    font-size: 22px;
    margin-bottom: 6px;
    text-shadow: 0 2px 8px rgba(0,0,0,0.3);
  }
  .wallet-badge {
    text-align: center;
    background: rgba(255,255,255,0.15);
    backdrop-filter: blur(6px);
    border-radius: 16px;
    padding: 10px;
    margin: 12px 0 20px;
    font-size: 15px;
    font-weight: bold;
  }
  .card {
    background: rgba(255,255,255,0.14);
    backdrop-filter: blur(14px);
    -webkit-backdrop-filter: blur(14px);
    border: 1px solid rgba(255,255,255,0.25);
    color: #fff;
    border-radius: 18px;
    padding: 16px;
    margin-bottom: 14px;
    box-shadow: 0 8px 24px rgba(0,0,0,0.25);
    animation: fadeIn 0.4s ease;
    cursor: pointer;
    transition: background 0.2s ease;
  }
  .card:active { background: rgba(255,255,255,0.22); }
  @keyframes fadeIn { from {opacity:0; transform: translateY(10px);} to {opacity:1; transform: translateY(0);} }
  .card-title { font-size: 17px; font-weight: bold; margin-bottom: 0; display:flex; justify-content:space-between; align-items:center;}
  .card-title.custom-volume span:first-child { color:#ff5f6d; }
  .badge { background: linear-gradient(90deg,#ff5f6d,#ffc371); color:#fff; padding:4px 10px; border-radius:20px; font-size:12px; font-weight:bold;}
  .card-body { max-height:0; overflow:hidden; opacity:0; transition: max-height 0.35s ease, opacity 0.3s ease, margin-top 0.35s ease; }
  .card.open .card-body { max-height:600px; opacity:1; margin-top:14px; }
  .chevron { display:inline-block; margin-left:8px; transition: transform 0.3s ease; opacity:0.8; font-size:12px; }
  .card.open .chevron { transform: rotate(180deg); }
  .progress-wrap { background:#eee; border-radius:10px; height:10px; overflow:hidden; margin:10px 0; }
  .progress-bar { height:100%; background: linear-gradient(90deg,#6a11cb,#2575fc); border-radius:10px; transition: width 0.5s; }
  .row { display:flex; justify-content:space-between; font-size:13px; color:rgba(255,255,255,0.85); margin-top:4px;}
  .btn {
    display:block; width:100%; text-align:center; padding:12px; margin-top:10px;
    border-radius:12px; border:none; font-weight:bold; font-size:14px; cursor:pointer;
    text-decoration:none; color:#fff;
  }
  .btn-open { background: linear-gradient(90deg,#2575fc,#6a11cb); }
  .btn-copy { background: linear-gradient(90deg,#ff5f6d,#ffc371); }
  .qr { text-align:center; margin-top:10px; }
  .qr img { border-radius:12px; width:140px; height:140px; }
  .empty { text-align:center; margin-top:60px; font-size:15px; opacity:0.85; }
  .loading { text-align:center; margin-top:60px; font-size:15px; }
</style>
</head>
<body>
  <h1>🚀 سرویس‌های من</h1>
  <div id="wallet" class="wallet-badge">در حال بارگذاری...</div>
  <div id="content" class="loading">⏳ در حال دریافت اطلاعات...</div>

<script>
  const tg = window.Telegram.WebApp;
  tg.ready();
  tg.expand();

  function copyText(text, btn) {
    navigator.clipboard.writeText(text).then(() => {
      const old = btn.innerText;
      btn.innerText = "✅ کپی شد!";
      setTimeout(() => { btn.innerText = old; }, 1500);
    });
  }

  fetch('/api/my_services?initData=' + encodeURIComponent(tg.initData))
    .then(r => r.json())
    .then(data => {
      const walletEl = document.getElementById('wallet');
      const contentEl = document.getElementById('content');

      if (data.error) {
        walletEl.style.display = 'none';
        contentEl.innerHTML = '<div class="empty">❌ خطا در احراز هویت. لطفاً اپ را از داخل ربات باز کنید.</div>';
        return;
      }

      walletEl.innerText = '💰 موجودی کیف پول: ' + data.wallet.toLocaleString('fa-IR') + ' تومان';

      if (!data.services || data.services.length === 0) {
        contentEl.innerHTML = '<div class="empty">📭 شما هنوز هیچ سرویسی خریداری نکرده‌اید.</div>';
        return;
      }

      contentEl.innerHTML = '';
      data.services.forEach(srv => {
        const percent = srv.total_gb ? Math.min(100, (srv.used_gb / srv.total_gb) * 100) : 0;
        const volumeText = srv.total_gb ? (srv.used_gb + ' / ' + srv.total_gb + ' GB') : (srv.used_gb + ' GB (نامحدود)');
        const daysText = srv.days_left !== null ? (srv.days_left + ' روز مانده') : 'نامحدود';
        const qrUrl = 'https://api.qrserver.com/v1/create-qr-code/?size=200x200&data=' + encodeURIComponent(srv.sub_url);
        const isCustomVolume = (srv.plan_name || '').indexOf('حجم دلخواه') !== -1;
        const titleClass = isCustomVolume ? 'card-title custom-volume' : 'card-title';

        const card = document.createElement('div');
        card.className = 'card';
        card.innerHTML = `
          <div class="${titleClass}" onclick="this.parentElement.classList.toggle('open')">
            <span>📦 ${srv.plan_name || srv.username}<span class="chevron">▼</span></span>
            <span class="badge">${daysText}</span>
          </div>
          <div class="card-body">
            <div class="progress-wrap"><div class="progress-bar" style="width:${percent}%"></div></div>
            <div class="row"><span>مصرف: ${volumeText}</span><span>یوزرنیم: ${srv.username}</span></div>
            <div class="qr"><img src="${qrUrl}"></div>
            <a class="btn btn-open" href="${srv.sub_url}" target="_blank" onclick="event.stopPropagation()">🔗 باز کردن لینک ساب</a>
            <button class="btn btn-copy" onclick="event.stopPropagation(); copyText('${srv.sub_url}', this)">📋 کپی لینک ساب</button>
          </div>
        `;
        contentEl.appendChild(card);
      });
    })
    .catch(() => {
      document.getElementById('content').innerHTML = '<div class="empty">❌ خطا در برقراری ارتباط با سرور.</div>';
    });
</script>
</body>
</html>
"""

@app.route('/app')
def mini_app():
    return MINI_APP_HTML

def run_flask():
    port = int(os.environ.get("PORT", 8080))
    app.run(host='0.0.0.0', port=port)

Thread(target=run_flask).start()

# ==================== تنظیمات اصلی ====================
BOT_TOKEN = "8548698395:AAGdqr0JOGEylVpEdsAnSHYr5AOhNJUqDLQ"
telebot.apihelper.ENABLE_MIDDLEWARE = True
bot = telebot.TeleBot(BOT_TOKEN)

# آدرس عمومی خود سرویس ربات روی Render (برای باز شدن اپ داخلی).
# Render این متغیر را خودش موقع اجرا تنظیم می‌کند؛ نیازی به دست‌کاری دستی نیست.
PUBLIC_URL = os.environ.get("RENDER_EXTERNAL_URL", os.environ.get("PUBLIC_URL", ""))


ADMIN_IDS = [8738097569, 7384095755]
CARD_NUMBER = "5859831139452311"
CARD_HOLDER = "امید جوادی"
MIN_CHARGE_AMOUNT = 20000
REFERRAL_REWARD = 8000  # پاداش دعوت از دوستان به تومان (به معرف، بعد از اولین خرید واقعی زیرمجموعه)
REFERRAL_WELCOME_BONUS = 5000  # پاداش خوش‌آمدگویی فوری به کاربری که با لینک دعوت وارد می‌شود

# کانال‌های عضویت اجباری
CHANNELS = [
    {"chat_id": "@LUCIFERSHOPFF", "url": "https://t.me/LUCIFERSHOPFF", "name": "کانال اول"},
    {"chat_id": "@LUCIFERSHOPVPN", "url": "https://t.me/LUCIFERSHOPVPN", "name": "کانال دوم"}
]

# کانال گزارش خریدها (این ربات هم باید جداگانه ادمین این کانال شود، چون اکانت رباتش با ربات جم فرق دارد)
REPORT_CHANNEL_ID = "@lucifer_GEM_ETEMAD"
STORE_BOT_USERNAME = "@LICIFERFFX_VPN_BOT"

def send_channel_purchase_report(volume_gb, price_num):
    volume_str = "نامحدود" if volume_gb == 0 else f"{volume_gb} گیگ"
    text = (
        f"🛒 خرید کانفینگ **{volume_str}**\n"
        f"💰 به ارزش **{price_num:,} تومان**\n\n"
        f"جهت خرید کانفینگ 👇\n{STORE_BOT_USERNAME}"
    )
    try:
        bot.send_message(REPORT_CHANNEL_ID, fmt(text), parse_mode="HTML")
    except Exception as e:
        print(f"خطا در ارسال گزارش به کانال: {e}")

# ==================== تنظیمات پنل ====================
PANEL_URL = "https://panel.mamad-imnix.ir:8000"
PANEL_USERNAME = "DARKSTORE"
PANEL_PASSWORD = "l@9p89tmIZ*m"

PLANS = {
    "1": {"name": "۱ گیگابایت (۳۰ روزه)", "price": "15,000 تومان", "volume": 1, "days": 30},
    "5": {"name": "۵ گیگابایت", "price": "25,000 تومان", "volume": 5, "days": 30},
    "10": {"name": "۱۰ گیگابایت", "price": "50,000 تومان", "volume": 10, "days": 30},
    "20": {"name": "۲۰ گیگابایت", "price": "100,000 تومان", "volume": 20, "days": 30},
    "30": {"name": "۳۰ گیگابایت", "price": "150,000 تومان", "volume": 30, "days": 30},
    "40": {"name": "۴۰ گیگابایت", "price": "200,000 تومان", "volume": 40, "days": 30},
    "50": {"name": "۵۰ گیگابایت", "price": "250,000 تومان", "volume": 50, "days": 30},
    "unlim": {"name": "نامحدود ۳۰ روزه", "price": "350,000 تومان", "volume": 0, "days": 30}
}

# ==================== تنظیمات تست رایگان ====================
FREE_TEST_VOLUME_MB = 150   # حجم تست رایگان به مگابایت
FREE_TEST_DAYS = 1          # اعتبار تست رایگان (۱ روز = ۲۴ ساعت)

# ==================== تنظیمات حجم دلخواه ====================
CUSTOM_VOLUME_MIN_GB = 15
CUSTOM_VOLUME_MAX_GB = 500
CUSTOM_VOLUME_PRICE_PER_GB = 4000
CUSTOM_DAYS_MIN = 1
CUSTOM_DAYS_MAX = 365
CUSTOM_DAY_PRICE = 500


# ==================== ایموجی‌های سفارشی ====================
import re as _re

CUSTOM_EMOJI_IDS = {
    "VIP": "5958726498486590755",
    "GREETING": "6043964389378232788",
    "SHOP": "5951952789599949277",
    "ACCOUNT": "5258362837411045098",
    "MY_SERVICES": "6044334774472937842",
    "FREE_TEST": "6044184811394831904",
    "WALLET": "5258204546391351475",
    "REFERRAL": "5258513401784573443",
    "SUPPORT": "6044169027390017839",
    "HELP_DL": "5258336354642697821",
    "FIRE": "6044260346984665434",
    "STAR": "4904512323118433736",
    "DIAMOND": "4904603114432104767",
    "STATUS": "5364147817487033286",
    "MONEY": "6044376336871461902",
    "LIGHTNING": "5958348403925590763",
    "MEGAPHONE": "5260268501515377807",
    "LOADING": "5990038824414093770",
    "APPLE": "5370722600668382252",
    "GOOGLE": "5373130604147654226",
    "CLICK": "5363925664598614217",
    "CROWN": "5958726498486590755",
    "ROCKET": "5868354562603097623",
    "CHECK": "6043843112386694943",
    "CROSS": "5960620123797593722",
    "SUBSET": "5958413958011428474",
    "HEART": "5316963916658522983",
    "WARNING": "5440739793182937488",
    "CHART": "5771669505830821030",
    "GIFT": "5235695112419303615",
    "CELEBRATION": "5818866927216369505",
}

# نگاشت هر ایموجی معمولی که در متن پیام‌ها استفاده شده، به ایموجی سفارشی متناظرش
EMOJI_MAP = {
    "👋": CUSTOM_EMOJI_IDS["GREETING"],
    "🛒": CUSTOM_EMOJI_IDS["SHOP"],
    "🪪": CUSTOM_EMOJI_IDS["ACCOUNT"],
    "📂": CUSTOM_EMOJI_IDS["MY_SERVICES"],
    "🧪": CUSTOM_EMOJI_IDS["FREE_TEST"],
    "💳": CUSTOM_EMOJI_IDS["WALLET"],
    "🎁": CUSTOM_EMOJI_IDS["GIFT"],
    "🎧": CUSTOM_EMOJI_IDS["SUPPORT"],
    "📱": CUSTOM_EMOJI_IDS["HELP_DL"],
    "🔥": CUSTOM_EMOJI_IDS["FIRE"],
    "📊": CUSTOM_EMOJI_IDS["CHART"],
    "💰": CUSTOM_EMOJI_IDS["MONEY"],
    "💵": CUSTOM_EMOJI_IDS["MONEY"],
    "⚡️": CUSTOM_EMOJI_IDS["LIGHTNING"],
    "⚡": CUSTOM_EMOJI_IDS["LIGHTNING"],
    "📢": CUSTOM_EMOJI_IDS["MEGAPHONE"],
    "⌛": CUSTOM_EMOJI_IDS["LOADING"],
    "⏳": CUSTOM_EMOJI_IDS["LOADING"],
    "🍏": CUSTOM_EMOJI_IDS["APPLE"],
    "🟩": CUSTOM_EMOJI_IDS["GOOGLE"],
    "👇": CUSTOM_EMOJI_IDS["CLICK"],
    "🚀": CUSTOM_EMOJI_IDS["ROCKET"],
    "✅": CUSTOM_EMOJI_IDS["CHECK"],
    "❌": CUSTOM_EMOJI_IDS["CROSS"],
    "🔗": CUSTOM_EMOJI_IDS["SUBSET"],
    "🔑": CUSTOM_EMOJI_IDS["SUBSET"],
    "📦": CUSTOM_EMOJI_IDS["DIAMOND"],
    "📌": CUSTOM_EMOJI_IDS["STAR"],
    "👑": CUSTOM_EMOJI_IDS["CROWN"],
    "❤️": CUSTOM_EMOJI_IDS["HEART"],
    "❤": CUSTOM_EMOJI_IDS["HEART"],
    "⚠️": CUSTOM_EMOJI_IDS["WARNING"],
    "⚠": CUSTOM_EMOJI_IDS["WARNING"],
    "🎉": CUSTOM_EMOJI_IDS["CELEBRATION"],
    "✨": CUSTOM_EMOJI_IDS["STAR"],
    "👤": CUSTOM_EMOJI_IDS["ACCOUNT"],
    "👥": CUSTOM_EMOJI_IDS["REFERRAL"],
    "✍️": CUSTOM_EMOJI_IDS["STAR"],
    "✍": CUSTOM_EMOJI_IDS["STAR"],
    "🧾": CUSTOM_EMOJI_IDS["MONEY"],
    "🟢": CUSTOM_EMOJI_IDS["CHECK"],
    "🔴": CUSTOM_EMOJI_IDS["CROSS"],
    "➕": CUSTOM_EMOJI_IDS["CHECK"],
    "➖": CUSTOM_EMOJI_IDS["CROSS"],
    "🔄": CUSTOM_EMOJI_IDS["LOADING"],
    "📍": CUSTOM_EMOJI_IDS["STAR"],
    "📷": CUSTOM_EMOJI_IDS["CLICK"],
    "⚙️": CUSTOM_EMOJI_IDS["STATUS"],
    "⚙": CUSTOM_EMOJI_IDS["STATUS"],
    "📈": CUSTOM_EMOJI_IDS["STATUS"],
    "📅": CUSTOM_EMOJI_IDS["STATUS"],
    "🛍": CUSTOM_EMOJI_IDS["SHOP"],
    "🔹": CUSTOM_EMOJI_IDS["DIAMOND"],
    "👆": CUSTOM_EMOJI_IDS["CLICK"],
    "🎲": CUSTOM_EMOJI_IDS["GIFT"],
    "🧮": CUSTOM_EMOJI_IDS["STATUS"],
    "🆓": CUSTOM_EMOJI_IDS["FREE_TEST"],
    "🧪": CUSTOM_EMOJI_IDS["FREE_TEST"],
    "🧑‍💻": CUSTOM_EMOJI_IDS["ACCOUNT"],
}

def fmt(text):
    """
    متن با فرمت مارک‌داون قدیمی (**بولد**، `کد`) را می‌گیرد،
    آن را به HTML تلگرام تبدیل می‌کند و ایموجی‌های معمولی داخل متن را
    با ایموجی‌های سفارشی شاپ جایگزین می‌کند.
    خروجی این تابع باید همیشه با parse_mode="HTML" ارسال شود.
    """
    # ابتدا کاراکترهای خاص HTML اسکیپ می‌شوند تا محتوای دینامیک (یوزرنیم و...) خراب نشود
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    # **بولد** -> <b>بولد</b>
    text = _re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    # `کد` -> <code>کد</code>
    text = _re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    # جایگزینی ایموجی‌های معمولی با نسخه سفارشی (طولانی‌ترین کلید اول، تا ⚡️ قبل از ⚡ چک شود)
    for emoji, cid in sorted(EMOJI_MAP.items(), key=lambda x: -len(x[0])):
        if emoji in text:
            text = text.replace(emoji, f'<tg-emoji emoji-id="{cid}">{emoji}</tg-emoji>')
    return text

def sub_link_block(url, title="لینک اتصال"):
    """
    یک بلوک HTML شامل لینک کلیک‌پذیر (برای باز شدن در مرورگر) به همراه
    متن کپی‌شونده لینک ساب می‌سازد. باید در انتهای متنی که از fmt() عبور کرده
    اضافه شود (چون خودش HTML خام دارد و نباید دوباره اسکیپ شود).
    """
    safe_url = url.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    return (
        f"🔗 <b>{title}:</b>\n"
        f'<a href="{safe_url}">برای مشاهده لینک ضربه بزنید 👆</a>\n\n'
        f"کپی لینک:\n<code>{safe_url}</code>"
    )

def send_sub_qr_photo(chat_id, sub_url, caption, reply_markup=None):
    """
    لینک ساب را همراه با عکس QR Code متناظرش ارسال می‌کند (متن لینک به‌عنوان
    کپشن زیر عکس قرار می‌گیرد). اگر ساخت/دریافت عکس QR با خطا مواجه شود،
    به‌صورت پیام متنی معمولی (بدون عکس) ارسال می‌شود تا کاربر بی‌پاسخ نماند.
    """
    try:
        qr_api_url = "https://api.qrserver.com/v1/create-qr-code/?size=300x300&data=" + urllib.parse.quote(sub_url, safe='')
        qr_res = requests.get(qr_api_url, timeout=15, verify=False)
        if qr_res.status_code == 200 and qr_res.content:
            bot.send_photo(chat_id, qr_res.content, caption=caption, reply_markup=reply_markup, parse_mode="HTML")
            return
    except Exception as e:
        print(f"[send_sub_qr_photo] خطا در ساخت/ارسال عکس QR: {e}")
    bot.send_message(chat_id, caption, reply_markup=reply_markup, parse_mode="HTML")

user_orders = {}
user_data_store = {}
discount_codes = {}  # ساختار: {"CODE": {"percent": 10, "max_uses": 50, "used_count": 0}}
sales_history = []   # ساختار: [{"user_id": 123, "amount": 50000, "timestamp": 1722500000}]
wallet_transactions = []  # ساختار: [{"user_id": 123, "amount": 20000, "type": "شارژ کیف پول", "timestamp": ...}]
gift_cards = {}      # ساختار: {"CODE": {"amount": 20000, "used": False, "used_by": None}}

# ==================== ذخیره‌سازی دائمی (تا با آپدیت کد، کیف پول و اطلاعات کاربران پاک نشود) ====================
# نکته مهم: روی پلن رایگان Render، فضای دیسک بین دیپلوی‌های جدید (آپدیت کد) پاک می‌شود.
# این فایل باعث می‌شود اطلاعات بین ری‌استارت‌های ساده (کرش، اسپین‌داون به‌خاطر بی‌کاری) حفظ شود،
# ولی برای حفظ ۱۰۰٪ تضمینی حتی موقع آپدیت کد، باید DATA_FILE را روی یک دیسک دائمی
# (Persistent Disk در Render - پولی و خیلی ارزان) یا یک دیتابیس بیرونی ذخیره کنید.
DATA_FILE = os.environ.get("DATA_FILE", "bot_data.json")

def save_data():
    try:
        data = {
            "users": user_data_store,
            "sales_history": sales_history,
            "wallet_transactions": wallet_transactions,
            "gift_cards": gift_cards,
            "discount_codes": discount_codes,
        }
        tmp_file = DATA_FILE + ".tmp"
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp_file, DATA_FILE)  # نوشتن اتمی، تا در صورت قطع برنامه وسط نوشتن، فایل خراب نشود
    except Exception as e:
        print(f"[save_data] خطا در ذخیره‌سازی: {e}")

def load_data():
    if not os.path.exists(DATA_FILE):
        print("[load_data] فایل داده قبلی پیدا نشد، با داده خالی شروع می‌شود.")
        return
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        for uid_str, udata in data.get("users", {}).items():
            user_data_store[int(uid_str)] = udata
        sales_history.extend(data.get("sales_history", []))
        wallet_transactions.extend(data.get("wallet_transactions", []))
        gift_cards.update(data.get("gift_cards", {}))
        discount_codes.update(data.get("discount_codes", {}))
        print(f"[load_data] {len(user_data_store)} کاربر با موفقیت از فایل ذخیره‌شده بازیابی شد.")
    except Exception as e:
        print(f"[load_data] خطا در بازیابی داده‌ها: {e}")

load_data()

def autosave_loop():
    while True:
        time.sleep(20)
        save_data()

Thread(target=autosave_loop, daemon=True).start()

def get_user_data(user_id):
    if user_id not in user_data_store:
        user_data_store[user_id] = {
            "wallet": 0, 
            "services": [], 
            "referred_by": None,
            "referrals_count": 0,
            "is_vip": False,
            "joined_at": time.time(),
            "phone": None
        }
        save_data()
    return user_data_store[user_id]

def reset_service_notification_flags(u_data, username, new_plan_name=None):
    """
    بعد از تمدید موفق یک سرویس، پرچم‌های «قبلاً هشدار داده شد» (انقضا / اتمام حجم)
    را ریست می‌کند تا کاربر برای دور جدید اعتبار سرویس دوباره در زمان مناسب هشدار بگیرد.
    """
    for srv in u_data.get("services", []):
        if srv.get("username") == username:
            srv["expiry_notified"] = False
            srv["volume_warning_notified"] = False
            if new_plan_name:
                srv["plan_name"] = new_plan_name
            break

def credit_referral_reward_if_applicable(user_id):
    """
    پاداش رفرال را فقط یک‌بار و فقط بعد از اولین خرید *واقعی و موفق* کاربرِ دعوت‌شده
    به معرف او می‌دهد (نه صرفاً عضویت در ربات). این کار از تقلب با ساخت اکانت‌های
    الکی برای گرفتن پاداش رفرال جلوگیری می‌کند.
    """
    u_data = get_user_data(user_id)
    referrer_id = u_data.get("referred_by")
    if not referrer_id or u_data.get("referral_rewarded"):
        return
    u_data["referral_rewarded"] = True
    ref_data = get_user_data(referrer_id)
    ref_data["wallet"] += REFERRAL_REWARD
    wallet_transactions.append({"user_id": referrer_id, "amount": REFERRAL_REWARD, "type": "پاداش دعوت زیرمجموعه (اولین خرید)", "timestamp": time.time()})
    try:
        bot.send_message(
            referrer_id,
            fmt(f"🎉 زیرمجموعه شما اولین خریدش رو انجام داد!\n💰 مبلغ {REFERRAL_REWARD:,} تومان به کیف پول شما اضافه شد."),
            parse_mode="HTML"
        )
    except Exception:
        pass

def get_user_title(user_id, name):
    u_data = get_user_data(user_id)
    if u_data.get("is_vip", False):
        return f"👑 {name} (VIP)"
    return name

def build_admin_contact_block(user_id, tg_username):
    """
    برای پیام‌های مدیریتی (رسید کارت‌به‌کارت و...) به‌جای فقط آیدی عددی که
    برای پیگیری و تماس با کاربر به‌درد نمی‌خورد، آیدی تلگرام (@username) و
    شماره موبایل ثبت‌شده کاربر را هم نشان می‌دهد.
    """
    u_data = get_user_data(user_id)
    phone = u_data.get("phone") or "ثبت نشده"
    username_line = f"@{tg_username}" if tg_username else "ندارد (کاربر یوزرنیم تلگرام ندارد)"
    return (
        f"🆔 آیدی تلگرام: {username_line}\n"
        f"📱 شماره موبایل: `{phone}`\n"
        f"🔢 آیدی عددی: `{user_id}`"
    )

if hasattr(bot, "middleware_handler"):
    @bot.middleware_handler(update_types=['message', 'callback_query'])
    def track_activity(bot_instance, update):
        try:
            tg_user = getattr(update, "from_user", None)
            if tg_user:
                u_data = get_user_data(tg_user.id)
                u_data["last_active"] = time.time()
                if u_data.get("winback_sent"):
                    u_data["winback_sent"] = False
        except Exception as e:
            print(f"[track_activity] خطا: {e}")
    # ==================== بررسی عضویت اجباری ====================
def is_user_member(user_id):
    if user_id in ADMIN_IDS:
        return True

    for ch in CHANNELS:
        try:
            member = bot.get_chat_member(ch["chat_id"], user_id)
            if member.status in ['left', 'kicked', 'restricted']:
                return False
        except Exception as e:
            print(f"Error checking channel {ch['chat_id']}: {e}")
            continue
    return True

def join_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=1)
    for ch in CHANNELS:
        markup.add(types.InlineKeyboardButton(ch["name"], url=ch["url"]))
    markup.add(types.InlineKeyboardButton("عضو شدم / بررسی مجدد", callback_data="check_join"))
    return markup


# ==================== ساخت دکمه رنگی + ایموجی پرمیوم (Bot API 9.4) ====================
def make_button(cls, text, style=None, icon=None, **kwargs):
    """
    دکمه رنگی (primary/success/danger) و ایموجی پرمیوم کنار متن دکمه می‌سازد.
    توجه: این قابلیت فقط از نسخه‌های اخیر pyTelegramBotAPI (بعد از Bot API 9.4 - بهمن ۱۴۰۴)
    پشتیبانی می‌شود. اگر نسخه کتابخانه قدیمی باشد، به‌صورت خودکار دکمه ساده (بدون رنگ) ساخته می‌شود
    تا ربات کرش نکند. برای فعال شدن رنگ‌ها حتماً دستور زیر را اجرا کنید:
    pip install --upgrade pyTelegramBotAPI
    همچنین ایموجی پرمیوم کنار دکمه فقط زمانی نمایش داده می‌شود که اکانت سازنده ربات
    (در BotFather) عضو تلگرام پرمیوم باشد؛ در غیر این‌صورت تلگرام آن را نادیده می‌گیرد.
    """
    try:
        return cls(text=text, style=style, icon_custom_emoji_id=icon, **kwargs)
    except TypeError:
        return cls(text=text, **kwargs)

# منوی اصلی
def main_reply_keyboard():
    markup = types.ReplyKeyboardMarkup(row_width=2, resize_keyboard=True)
    b1 = make_button(types.KeyboardButton, "خرید سرویس جدید", style="primary", icon=CUSTOM_EMOJI_IDS["SHOP"])
    b2 = make_button(types.KeyboardButton, "سرویس‌های من", style="success", icon=CUSTOM_EMOJI_IDS["MY_SERVICES"])
    b3 = make_button(types.KeyboardButton, "کیف پول", style="success", icon=CUSTOM_EMOJI_IDS["WALLET"])
    b4 = make_button(types.KeyboardButton, "زیر مجموعه", style="danger", icon=CUSTOM_EMOJI_IDS["REFERRAL"])
    b5 = make_button(types.KeyboardButton, "راهنما و دانلود", style="success", icon=CUSTOM_EMOJI_IDS["HELP_DL"])
    b6 = make_button(types.KeyboardButton, "پشتیبانی آنلاین", style="danger", icon=CUSTOM_EMOJI_IDS["SUPPORT"])
    b7 = make_button(types.KeyboardButton, "حساب کاربری", style="primary", icon=CUSTOM_EMOJI_IDS["ACCOUNT"])
    b8 = make_button(types.KeyboardButton, "تست رایگان", style="danger", icon=CUSTOM_EMOJI_IDS["FREE_TEST"])
    
    markup.add(b1, b2)
    markup.add(b3, b4)
    markup.add(b5, b6)
    markup.add(b7, b8)
    return markup

def plans_keyboard(is_renew=False, admin_free=False):
    markup = types.InlineKeyboardMarkup(row_width=3)
    if admin_free:
        prefix = "adminfree_"
    else:
        prefix = "renewplan_" if is_renew else "buy_"

    # ردیف هدر جدول
    markup.row(
        make_button(types.InlineKeyboardButton, "حجم", style="primary", callback_data="noop"),
        make_button(types.InlineKeyboardButton, "زمان", style="primary", callback_data="noop"),
        make_button(types.InlineKeyboardButton, "قیمت", style="primary", callback_data="noop"),
    )

    colors = ["primary", "success"]
    for i, (plan_id, plan_info) in enumerate(PLANS.items()):
        color = colors[i % 2]
        volume_text = "نامحدود" if plan_info["volume"] == 0 else f"{plan_info['volume']}GB"
        days_text = f"{plan_info['days']} روز"
        price_text = plan_info["price"]
        cb = f"{prefix}{plan_id}"
        markup.row(
            make_button(types.InlineKeyboardButton, volume_text, style=color, callback_data=cb),
            make_button(types.InlineKeyboardButton, days_text, style=color, callback_data=cb),
            make_button(types.InlineKeyboardButton, price_text, style=color, callback_data=cb),
        )

    if not admin_free:
        markup.row(make_button(types.InlineKeyboardButton, "📦 حجم دلخواه", style="danger",
                                callback_data="customvol_renew" if is_renew else "customvol_buy"))
    markup.row(make_button(types.InlineKeyboardButton, "بازگشت", style="danger", callback_data="cancel_order"))
    return markup

@bot.callback_query_handler(func=lambda call: call.data == "noop")
def noop_callback(call):
    # فقط برای ردیف هدر جدول پلن‌ها (حجم/زمان/قیمت) که قابل انتخاب نیست
    bot.answer_callback_query(call.id)

def support_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=1)
    btn1 = make_button(types.InlineKeyboardButton, "پشتیبانی سرویس VPN", style="primary", icon=CUSTOM_EMOJI_IDS["SUPPORT"], url="https://t.me/LUCIFER_FFX")
    btn2 = make_button(types.InlineKeyboardButton, "پشتیبانی مشکلات فنی ربات", style="primary", icon=CUSTOM_EMOJI_IDS["SUPPORT"], url="https://t.me/NAEYRI1")
    markup.add(btn1, btn2)
    return markup

def help_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=1)
    btn_and = make_button(types.InlineKeyboardButton, "دانلود V2Box برای اندروید (گوگل پلی)", style="success", icon=CUSTOM_EMOJI_IDS["GOOGLE"], url="https://play.google.com/store/apps/details?id=dev.hexasoftware.v2box")
    btn_ios = make_button(types.InlineKeyboardButton, "دانلود V2Box برای آیفون (اپ استور)", style="primary", icon=CUSTOM_EMOJI_IDS["APPLE"], url="https://apps.apple.com/us/app/v2box-v2ray-client/id6446814690")
    markup.add(btn_and, btn_ios)
    return markup

# ==================== دریافت توکن و نشست پنل ====================
def get_panel_session():
    session = requests.Session()
    session.verify = False
    headers = {
        "User-Agent": "Mozilla/5.0",
        "Accept": "application/json",
        "Content-Type": "application/json"
    }
    token = None
    try:
        login_res = session.post(
            f"{PANEL_URL}/api/admin/token",
            data={"username": PANEL_USERNAME, "password": PANEL_PASSWORD},
            timeout=15,
            verify=False
        )
        if login_res.status_code == 200:
            token = login_res.json().get("access_token")
            headers["Authorization"] = f"Bearer {token}"
        else:
            login_res = session.post(
                f"{PANEL_URL}/api/admin/token",
                json={"username": PANEL_USERNAME, "password": PANEL_PASSWORD},
                timeout=15,
                verify=False
            )
            if login_res.status_code == 200:
                token = login_res.json().get("access_token")
                headers["Authorization"] = f"Bearer {token}"
    except Exception as e:
        print(f"Login Exception: {e}")
    return session, headers

# ==================== تابع ساخت/تمدید کاربر (ارسال اجباری group1) ====================
def make_absolute_sub_url(url_from_panel, username):
    """
    برخی پنل‌ها فیلد subscription_url را به‌صورت مسیر نسبی (مثلاً /sub/xxxxx)
    برمی‌گردانند، نه لینک کامل. این تابع همیشه یک لینک کامل و قابل‌کلیک برمی‌گرداند.
    """
    if not url_from_panel:
        return f"{PANEL_URL}/sub/{username}"
    if url_from_panel.startswith("http://") or url_from_panel.startswith("https://"):
        return url_from_panel
    # مسیر نسبی است -> دامنه پنل را به ابتدای آن اضافه می‌کنیم
    return f"{PANEL_URL}{url_from_panel}" if url_from_panel.startswith("/") else f"{PANEL_URL}/{url_from_panel}"

def create_panel_client(username, volume_gb, days, is_renew=False):
    session, headers = get_panel_session()
    total_bytes = int(volume_gb * 1024 * 1024 * 1024) if volume_gb > 0 else 0
    expire_timestamp = int(time.time()) + (days * 86400) if days > 0 else 0

    group_ids = []
    group_names = []

    # پنل PasarGuard برای ادمین‌های "operator" (غیر sudo) دسترسی به endpoint کامل
    # /api/groups را نمی‌دهد (خطای 403 - Permission denied: groups.read).
    # به همین دلیل ابتدا از نسخه سبک /api/groups/simple استفاده می‌کنیم که
    # برای همه‌ی ادمین‌ها (حتی غیر sudo) در دسترس است؛ اگر آن هم جواب نداد،
    # به‌عنوان fallback نسخه کامل را هم امتحان می‌کنیم.
    groups_endpoints_to_try = [f"{PANEL_URL}/api/groups/simple", f"{PANEL_URL}/api/groups"]

    for endpoint in groups_endpoints_to_try:
        try:
            groups_res = session.get(endpoint, headers=headers, timeout=10, verify=False)
            if groups_res.status_code == 200:
                groups_data = groups_res.json()
                # پنل‌های مختلف (از جمله PasarGuard) لیست گروه‌ها را با کلیدهای متفاوتی
                # برمی‌گردانند: مستقیم، یا داخل "items"/"groups"/"data"/"result"
                if isinstance(groups_data, dict):
                    for wrap_key in ("items", "groups", "data", "result"):
                        if wrap_key in groups_data and isinstance(groups_data[wrap_key], list):
                            groups_data = groups_data[wrap_key]
                            break
                if isinstance(groups_data, list):
                    for g in groups_data:
                        if isinstance(g, dict):
                            if "id" in g: group_ids.append(g["id"])
                            if "name" in g: group_names.append(g["name"])
                        elif isinstance(g, str):
                            group_names.append(g)
                        elif isinstance(g, int):
                            group_ids.append(g)
                if group_ids or group_names:
                    print(f"[create_panel_client] گروه‌ها با موفقیت از {endpoint} دریافت شد.")
                    break
            else:
                print(f"Fetch groups failed on {endpoint}. Status: {groups_res.status_code}, Response: {groups_res.text}")
        except Exception as e:
            print(f"Error fetching groups from {endpoint}: {e}")

    print(f"[create_panel_client] گروه‌های دریافت‌شده از پنل -> ids: {group_ids} | names: {group_names}")
    if not group_ids and not group_names:
        print("[create_panel_client] ⚠️ هشدار: هیچ گروه/لوکیشنی از پنل دریافت نشد! کاربر ساخته‌شده احتمالاً بدون لوکیشن خواهد بود. لاگ بالا (Fetch groups failed...) را بررسی کنید تا مسیر یا فرمت پاسخ API دقیق مشخص شود.")

    payload = {
        "data_limit": total_bytes,
        "expire": expire_timestamp,
        "status": "active",
        "group_names": group_names
    }

    if group_ids:
        payload["group_ids"] = group_ids

    if is_renew:
        try:
            ren_res = session.put(f"{PANEL_URL}/api/user/{username}", json=payload, headers=headers, timeout=15, verify=False)
            if ren_res.status_code in [200, 201]:
                user_data = ren_res.json()
                sub_url = make_absolute_sub_url(user_data.get("subscription_url"), username)
                return True, sub_url
        except Exception as e:
            print(f"Renew Exception: {e}")

    payload["username"] = username
    try:
        user_res = session.post(f"{PANEL_URL}/api/user", json=payload, headers=headers, timeout=15, verify=False)
        if user_res.status_code in [200, 201]:
            user_data = user_res.json()
            sub_url = make_absolute_sub_url(user_data.get("subscription_url"), username)
            return True, sub_url
        else:
            print(f"Create user failed. Status: {user_res.status_code}, Response: {user_res.text}")
    except Exception as e:
        print(f"Create Exception: {e}")

    return False, "خطا در ساخت کاربر در پنل"

# ==================== استعلام وضعیت آنلاین کاربر ====================
def fetch_user_traffic_status(username):
    session, headers = get_panel_session()
    try:
        res = session.get(f"{PANEL_URL}/api/user/{username}", headers=headers, timeout=15, verify=False)
        if res.status_code == 200:
            try:
                return True, res.json()
            except ValueError as e:
                print(f"[fetch_user_traffic_status] پاسخ پنل JSON معتبر نبود: {e} | body: {res.text[:300]}")
                return False, "پاسخ نامعتبر از پنل دریافت شد."
        else:
            print(f"[fetch_user_traffic_status] پنل استاتوس {res.status_code} برگرداند: {res.text[:300]}")
            return False, f"پنل خطای {res.status_code} برگرداند (شاید نام کاربری در پنل وجود ندارد یا نشست ادمین منقضی شده)."
    except Exception as e:
        print(f"Fetch status error: {e}")
    return False, "امکان دریافت اطلاعات از پنل وجود ندارد."

def _parse_panel_expire_to_timestamp(expire_value):
    """
    پنل‌های مختلف (Marzban/PasarGuard/Marzneshin) فیلد انقضا را با نام‌ها و
    فرمت‌های متفاوتی برمی‌گردانند: گاهی timestamp عددی (ثانیه از اپوک) و
    گاهی رشته تاریخ ISO. این تابع همه را به یک timestamp عددی یکسان تبدیل می‌کند.
    """
    if expire_value in (None, "", 0, "0"):
        return 0
    if isinstance(expire_value, (int, float)):
        return float(expire_value)
    if isinstance(expire_value, str):
        try:
            return float(expire_value)
        except ValueError:
            pass
        cleaned = expire_value.replace("Z", "").strip()
        for date_format in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                return datetime.strptime(cleaned, date_format).timestamp()
            except ValueError:
                continue
    return 0

# ==================== تست رایگان (فقط یک‌بار برای هر کاربر) ====================
def give_free_test(chat_id, user_id):
    u_data = get_user_data(user_id)

    if u_data.get("free_test_used"):
        bot.send_message(
            chat_id,
            fmt("⚠️ شما قبلاً از **تست رایگان** استفاده کرده‌اید.\nهر کاربر فقط یک‌بار امکان دریافت تست رایگان را دارد."),
            parse_mode="HTML"
        )
        return

    bot.send_message(chat_id, fmt("⌛ در حال ساخت اکانت تست رایگان برای شما..."), parse_mode="HTML")

    username = f"test_{user_id}_{int(time.time())}"
    volume_gb = FREE_TEST_VOLUME_MB / 1024

    success, result = create_panel_client(
        username=username,
        volume_gb=volume_gb,
        days=FREE_TEST_DAYS,
        is_renew=False
    )

    if success:
        u_data["free_test_used"] = True
        u_data["services"].append({
            "username": username,
            "sub_url": result,
            "plan_name": f"تست رایگان ({FREE_TEST_VOLUME_MB}MB / {FREE_TEST_DAYS * 24} ساعته)"
        })
        save_data()

        text = (
            f"🧪 **اکانت تست رایگان شما با موفقیت ساخته شد!**\n\n"
            f"📦 حجم: **{FREE_TEST_VOLUME_MB} مگابایت**\n"
            f"⏳ اعتبار: **{FREE_TEST_DAYS * 24} ساعت**\n\n"
        )
        send_sub_qr_photo(chat_id, result, fmt(text) + sub_link_block(result, "لینک اتصال تست رایگان"))
    else:
        bot.send_message(chat_id, fmt(f"❌ خطا در ساخت اکانت تست رایگان:\n{result}"), parse_mode="HTML")

# ==================== احراز هویت با شماره موبایل ====================
def show_main_menu(chat_id):
    welcome_text = (
        f"✨ به فروشگاه **LUCIFER VPN** خوش آمدید!\n\n"
        f"🚀 ارائه انواع سرویس‌های VPN با کیفیت عالی\n"
        f"✅ تضمین امنیت ارتباطات شما\n"
        f"🎧 پشتیبانی حرفه‌ای ۲۴ ساعته\n\n"
        f"از منوی زیر بخش مورد نظر خود را انتخاب کنید."
    )
    bot.send_message(chat_id, fmt(welcome_text), reply_markup=main_reply_keyboard(), parse_mode="HTML")

def request_phone_number(chat_id):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
    markup.add(types.KeyboardButton("📱 ارسال شماره موبایل من", request_contact=True))
    bot.send_message(
        chat_id,
        fmt(
            "📱 **احراز هویت**\n\n"
            "برای تکمیل ثبت‌نام و استفاده از ربات، لطفاً با دکمه زیر شماره موبایل خودتان را ارسال کنید:"
        ),
        reply_markup=markup,
        parse_mode="HTML"
    )

def proceed_after_membership(chat_id, user_id):
    # نکته: احراز هویت با شماره موبایل حذف شد؛ کاربر بدون ارسال شماره مستقیم وارد منوی اصلی می‌شود.
    show_main_menu(chat_id)

@bot.message_handler(content_types=['contact'])
def handle_contact(message):
    user_id = message.from_user.id
    contact = message.contact
    if not contact:
        return
    # فقط شماره موبایل خودِ کاربر پذیرفته می‌شود، نه شماره فرد دیگر
    if contact.user_id and contact.user_id != user_id:
        bot.send_message(message.chat.id, fmt("⚠️ لطفاً فقط شماره موبایل خودتان را ارسال کنید."), parse_mode="HTML")
        return

    u_data = get_user_data(user_id)
    u_data["phone"] = contact.phone_number
    save_data()

    bot.send_message(message.chat.id, fmt("✅ شماره شما با موفقیت ثبت شد."), parse_mode="HTML")
    show_main_menu(message.chat.id)

            # ==================== دستور Start و زیرمجموعه‌گیری ====================
pending_referral_captcha = {}  # ساختار: {user_id: {"referrer_id": 123, "answer": 15}}

def finish_start_flow(chat_id, user_id, first_name):
    display_name = get_user_title(user_id, first_name)

    if not is_user_member(user_id):
        text = (
            f"سلام {display_name} عزیز! 👋\n\n"
            f"⚠️ جهت استفاده از خدمات ربات، لطفاً ابتدا در کانال‌های زیر عضو شوید:\n\n"
            f"👇 پس از عضویت، دکمه **«✅ عضو شدم / بررسی مجدد»** را لمس کنید."
        )
        bot.send_message(chat_id, fmt(text), reply_markup=join_keyboard(), parse_mode="HTML")
        return

    proceed_after_membership(chat_id, user_id)

def grant_referral(user_id, referrer_id, chat_id):
    """پس از پاسخ صحیح به کپچا، کاربر را واقعاً به‌عنوان زیرمجموعه ثبت می‌کند."""
    u_data = get_user_data(user_id)
    u_data["referred_by"] = referrer_id
    ref_data = get_user_data(referrer_id)
    ref_data["referrals_count"] += 1

    # پاداش خوش‌آمدگویی فوری به کاربر دعوت‌شده (جدای از پاداش معرف که بعد از اولین خرید داده می‌شود)
    u_data["wallet"] += REFERRAL_WELCOME_BONUS
    wallet_transactions.append({
        "user_id": user_id,
        "amount": REFERRAL_WELCOME_BONUS,
        "type": "پاداش خوش‌آمدگویی (ورود با لینک دعوت)",
        "timestamp": time.time()
    })
    save_data()

    # نکته ضدتقلب: پاداش رفرال به *معرف* اینجا داده نمی‌شود؛ فقط بعد از اولین خرید واقعی
    # کاربر دعوت‌شده به معرف تعلق می‌گیرد (تابع credit_referral_reward_if_applicable)
    try:
        bot.send_message(
            referrer_id,
            fmt(
                f"👥 یک کاربر جدید با لینک اختصاصی شما وارد ربات شد!\n"
                f"💰 پاداش {REFERRAL_REWARD:,} تومانی بعد از اولین خرید این کاربر به کیف پول شما اضافه می‌شود."
            ),
            parse_mode="HTML"
        )
    except:
        pass

    try:
        referrer_chat = bot.get_chat(referrer_id)
        referrer_name = referrer_chat.first_name or "یکی از دوستان شما"
    except Exception:
        referrer_name = "یکی از دوستان شما"

    try:
        bot.send_message(
            chat_id,
            fmt(
                f"🎉 شما با دعوت **{referrer_name}** وارد ربات شدید!\n"
                f"💰 به همین مناسبت مبلغ **{REFERRAL_WELCOME_BONUS:,} تومان** هدیه به کیف پول شما اضافه شد."
            ),
            parse_mode="HTML"
        )
    except Exception:
        pass

def process_referral_captcha_answer(message):
    user_id = message.from_user.id
    pending = pending_referral_captcha.pop(user_id, None)
    if not pending:
        finish_start_flow(message.chat.id, user_id, message.from_user.first_name)
        return

    answer_text = message.text.strip() if message.text else ""
    try:
        user_answer = int(answer_text)
    except ValueError:
        user_answer = None

    if user_answer is not None and user_answer == pending["answer"]:
        grant_referral(user_id, pending["referrer_id"], message.chat.id)
    else:
        bot.send_message(
            message.chat.id,
            fmt("❌ پاسخ کپچا اشتباه بود؛ به همین دلیل شما به‌عنوان زیرمجموعه ثبت نشدید."),
            parse_mode="HTML"
        )

    finish_start_flow(message.chat.id, user_id, message.from_user.first_name)

@bot.message_handler(commands=['start'])
def start_handler(message):
    bot.clear_step_handler_by_chat_id(message.chat.id)
    user_id = message.from_user.id
    u_data = get_user_data(user_id)

    args = message.text.split()
    if len(args) > 1 and args[1].isdigit():
        referrer_id = int(args[1])
        if referrer_id != user_id and u_data["referred_by"] is None:
            if len(u_data["services"]) == 0 and u_data["wallet"] == 0:
                # کپچای ریاضی ساده قبل از ثبت زیرمجموعه (جلوگیری از ثبت رباتی/اشتباهی)
                a = random.randint(1, 15)
                b = random.randint(1, 15)
                pending_referral_captcha[user_id] = {"referrer_id": referrer_id, "answer": a + b}
                msg = bot.send_message(
                    message.chat.id,
                    fmt(
                        f"🧮 برای تایید ورود شما به عنوان زیرمجموعه، لطفاً حاصل این عبارت را وارد کنید:\n\n"
                        f"**{a} + {b} = ?**"
                    ),
                    parse_mode="HTML"
                )
                bot.register_next_step_handler(msg, process_referral_captcha_answer)
                return

    finish_start_flow(message.chat.id, user_id, message.from_user.first_name)

@bot.callback_query_handler(func=lambda call: call.data == "check_join")
def check_join_callback(call):
    user_id = call.from_user.id
    display_name = get_user_title(user_id, call.from_user.first_name)
    
    if is_user_member(user_id):
        bot.answer_callback_query(call.id, "✅ عضویت شما تایید شد!", show_alert=True)
        bot.delete_message(call.message.chat.id, call.message.message_id)
        proceed_after_membership(call.message.chat.id, user_id)
    else:
        bot.answer_callback_query(call.id, "❌ شما هنوز در تمام کانال‌ها عضو نشده‌اید!", show_alert=True)

# ==================== مدیریت منوی اصلی ====================
@bot.message_handler(func=lambda message: message.text in [
    "خرید سرویس جدید", "سرویس‌های من", "کیف پول", "زیر مجموعه", "راهنما و دانلود", "پشتیبانی آنلاین", "حساب کاربری", "تست رایگان"
])
def handle_text_buttons(message):
    user_id = message.from_user.id
    
    if not is_user_member(user_id):
        bot.send_message(message.chat.id, fmt("⚠️ جهت ادامه استفاده، لطفاً ابتدا در کانال‌ها عضو شوید:"), reply_markup=join_keyboard(), parse_mode="HTML")
        return

    bot.clear_step_handler_by_chat_id(message.chat.id)

    if message.text == "خرید سرویس جدید":
        bot.send_message(message.chat.id, fmt("🛒 لطفاً پلن مورد نظر خود را انتخاب کنید:"), reply_markup=plans_keyboard(), parse_mode="HTML")

    elif message.text == "سرویس‌های من":
        show_my_services(message.chat.id, user_id)


    elif message.text == "کیف پول":
        wallet_show(message.chat.id, user_id)

    elif message.text == "زیر مجموعه":
        u_data = get_user_data(user_id)
        bot_info = bot.get_me()
        ref_link = f"https://t.me/{bot_info.username}?start={user_id}"
        text = (
            f"🎁 **سیستم زیر مجموعه‌گیری (کسب درآمد)**\n\n"
            f"با دعوت هر یک از دوستان خود به ربات، **{REFERRAL_REWARD:,} تومان** به کیف پول شما پاداش اضافه می‌شود!\n\n"
            f"👥 تعداد زیرمجموعه‌های شما: `{u_data['referrals_count']} نفر`\n\n"
            f"🔗 **لینک اختصاصی شما:**\n`{ref_link}`\n\n"
            f"👇 لینک را برای دوستان خود بفرستید."
        )
        bot.send_message(message.chat.id, fmt(text), parse_mode="HTML")

    elif message.text == "راهنما و دانلود":
        text = (
            "📱 **راهنمای اتصال و دانلود برنامه V2Box**\n\n"
            "۱. با توجه به سیستم‌عامل خود، برنامه **V2Box** را از لینک‌های زیر دانلود کنید.\n"
            "۲. لینک کانکشن تحویل داده شده را کپی کنید.\n"
            "۳. وارد نرم‌افزار V2Box شده و از بخش **Configs** گزینه **+** و سپس **Import v2ray URL from Clipboard** را بزنید.\n"
            "۴. روی کانکشن کلیک کرده و متصل شوید. 🚀"
        )
        bot.send_message(message.chat.id, fmt(text), reply_markup=help_keyboard(), parse_mode="HTML")

    elif message.text == "پشتیبانی آنلاین":
        text = "🎧 جهت ارتباط با تیم پشتیبانی LUCIFER VPN بخش مورد نظر را انتخاب کنید:"
        bot.send_message(message.chat.id, fmt(text), reply_markup=support_keyboard(), parse_mode="HTML")

    elif message.text == "حساب کاربری":
        show_account_info(message.chat.id, message.from_user)

    elif message.text == "تست رایگان":
        give_free_test(message.chat.id, user_id)

# ==================== حساب کاربری ====================
def gregorian_to_jalali(g_y, g_m, g_d):
    g_days_in_month = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    j_days_in_month = [31, 31, 31, 31, 31, 31, 30, 30, 30, 30, 30, 29]
    gy = g_y - 1600
    gm = g_m - 1
    gd = g_d - 1
    g_day_no = 365 * gy + (gy + 3) // 4 - (gy + 99) // 100 + (gy + 399) // 400
    for i in range(gm):
        g_day_no += g_days_in_month[i]
    if gm > 1 and ((g_y % 4 == 0 and g_y % 100 != 0) or (g_y % 400 == 0)):
        g_day_no += 1
    g_day_no += gd
    j_day_no = g_day_no - 79
    j_np = j_day_no // 12053
    j_day_no %= 12053
    jy = 979 + 33 * j_np + 4 * (j_day_no // 1461)
    j_day_no %= 1461
    if j_day_no >= 366:
        jy += (j_day_no - 1) // 365
        j_day_no = (j_day_no - 1) % 365
    jm, jd = 12, j_day_no + 1
    for i in range(11):
        if j_day_no < j_days_in_month[i]:
            jm, jd = i + 1, j_day_no + 1
            break
        j_day_no -= j_days_in_month[i]
    return jy, jm, jd

def format_jalali_date(timestamp):
    import datetime
    dt = datetime.datetime.fromtimestamp(timestamp)
    jy, jm, jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
    return f"{jy}-{jm:02d}-{jd:02d}"

def account_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(make_button(types.InlineKeyboardButton, "افزایش موجودی", style="primary", icon=CUSTOM_EMOJI_IDS["WALLET"], callback_data="charge_wallet_start"))
    markup.add(make_button(types.InlineKeyboardButton, "تراکنش‌های من", style="success", icon=CUSTOM_EMOJI_IDS["STATUS"], callback_data="my_transactions"))
    markup.add(make_button(types.InlineKeyboardButton, "ثبت کارت هدیه", style="danger", icon=CUSTOM_EMOJI_IDS["REFERRAL"], callback_data="redeem_giftcard_start"))
    markup.add(make_button(types.InlineKeyboardButton, "بازگشت", callback_data="account_back"))
    return markup

def show_account_info(chat_id, tg_user):
    user_id = tg_user.id
    u_data = get_user_data(user_id)
    if "joined_at" not in u_data:
        u_data["joined_at"] = time.time()

    username_str = f"@{tg_user.username}" if tg_user.username else "ثبت نشده"
    join_date_str = format_jalali_date(u_data["joined_at"])

    text = (
        f"🪪 پروفایل کاربری\n\n"
        f"نام: {tg_user.first_name}\n"
        f"نام کاربری: {username_str}\n"
        f"آیدی: `{user_id}`\n\n"
        f"تعداد سرویس: {len(u_data.get('services', []))}\n\n"
        f"موجودی: {u_data['wallet']:,} تومان\n\n"
        f"تاریخ ورود به بات: {join_date_str}"
    )
    bot.send_message(chat_id, fmt(text), reply_markup=account_keyboard(), parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data == "account_back")
def account_back_callback(call):
    bot.answer_callback_query(call.id)
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass

@bot.callback_query_handler(func=lambda call: call.data == "my_transactions")
def my_transactions_callback(call):
    bot.answer_callback_query(call.id)
    user_id = call.from_user.id
    my_tx = [t for t in wallet_transactions if t["user_id"] == user_id]
    if not my_tx:
        bot.send_message(call.message.chat.id, fmt("ℹ️ تاکنون هیچ تراکنشی برای شما ثبت نشده است."), parse_mode="HTML")
        return
    my_tx = sorted(my_tx, key=lambda x: -x["timestamp"])[:15]
    text = "📊 **آخرین تراکنش‌های شما:**\n\n"
    for t in my_tx:
        sign = "➕" if t["amount"] >= 0 else "➖"
        date_str = format_jalali_date(t["timestamp"])
        text += f"{sign} {abs(t['amount']):,} تومان | {t['type']} | {date_str}\n"
    bot.send_message(call.message.chat.id, fmt(text), parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data == "redeem_giftcard_start")
def redeem_giftcard_start(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, fmt("🎁 لطفاً **کد کارت هدیه** خود را ارسال کنید:"), parse_mode="HTML")
    bot.register_next_step_handler(msg, process_redeem_giftcard)

def process_redeem_giftcard(message):
    code = message.text.strip().upper()
    user_id = message.from_user.id
    card = gift_cards.get(code)
    if not card:
        bot.send_message(message.chat.id, fmt("❌ کد کارت هدیه نامعتبر است."), parse_mode="HTML")
        return
    if card["used"]:
        bot.send_message(message.chat.id, fmt("❌ این کارت هدیه قبلاً استفاده شده است."), parse_mode="HTML")
        return
    card["used"] = True
    card["used_by"] = user_id
    u_data = get_user_data(user_id)
    u_data["wallet"] += card["amount"]
    wallet_transactions.append({"user_id": user_id, "amount": card["amount"], "type": "کارت هدیه", "timestamp": time.time()})
    save_data()
    bot.send_message(
        message.chat.id,
        fmt(f"🎉 کارت هدیه با موفقیت ثبت شد!\n💰 مبلغ **{card['amount']:,} تومان** به کیف پول شما اضافه شد."),
        parse_mode="HTML"
    )

# ==================== سرویس‌های من و استعلام آنلاین ====================
def show_my_services(chat_id, user_id):
    u_data = get_user_data(user_id)
    services = u_data.get("services", [])

    if not services:
        bot.send_message(chat_id, fmt("ℹ️ شما در حال حاضر هیچ سرویس فعال یا ثبتی ندارید."), parse_mode="HTML")
        return

    bot.send_message(chat_id, fmt(f"📂 **سرویس‌های شما ({len(services)} عدد):**"), parse_mode="HTML")
    for idx, srv in enumerate(services, 1):
        markup = types.InlineKeyboardMarkup(row_width=2)
        markup.add(
            types.InlineKeyboardButton("تمدید سرویس", callback_data=f"start_renew_{srv['username']}"),
            types.InlineKeyboardButton("استعلام وضعیت", callback_data=f"status_{srv['username']}")
        )

        msg = (
            f"📌 **سرویس شماره {idx}**\n"
            f"🔑 نام کاربری: `{srv['username']}`\n"
            f"📦 آخرین پلن: {srv.get('plan_name', 'مشخص نشده')}\n\n"
        )
        send_sub_qr_photo(chat_id, srv['sub_url'], fmt(msg) + sub_link_block(srv['sub_url']), reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith("status_"))
def check_service_status(call):
    username = call.data.replace("status_", "")
    bot.answer_callback_query(call.id, "⌛ در حال دریافت اطلاعات از پنل...")

    try:
        success, res_data = fetch_user_traffic_status(username)
        if not success or not isinstance(res_data, dict):
            bot.send_message(call.message.chat.id, fmt(f"❌ خطا در استعلام سرویس:\n{res_data}"), parse_mode="HTML")
            return

        status = res_data.get("status", "active")
        used_traffic = res_data.get("used_traffic") or res_data.get("lifetime_used_traffic") or 0
        data_limit = res_data.get("data_limit") or res_data.get("data_limit_bytes") or 0
        expire_raw = res_data.get("expire")
        if expire_raw in (None, 0, "0"):
            expire_raw = res_data.get("expire_date") or res_data.get("expire_at")
        expire_time = _parse_panel_expire_to_timestamp(expire_raw)

        used_gb = used_traffic / (1024 ** 3)
        total_gb = data_limit / (1024 ** 3) if data_limit > 0 else 0

        if data_limit > 0:
            rem_gb = max(0, total_gb - used_gb)
            volume_str = f"📊 مصرفی: `{used_gb:.2f} GB` از `{total_gb:.1f} GB`\n🟢 باقی‌مانده: `{rem_gb:.2f} GB`"
        else:
            volume_str = f"📊 مصرفی: `{used_gb:.2f} GB` (حجم نامحدود 🚀)"

        if expire_time > 0:
            rem_seconds = expire_time - time.time()
            days_left = max(0, int(rem_seconds // 86400))
            expire_str = f"⏳ روزهای باقی‌مانده: `{days_left} روز`"
        else:
            expire_str = "⏳ انقضا: نامحدود"

        status_fa = "🟢 فعال" if status == "active" else "🔴 غیرفعال"

        card_text = (
            f"📊 **کارت استعلام وضعیت سرویس**\n"
            f"👤 نام کاربری: `{username}`\n\n"
            f"📌 وضعیت: {status_fa}\n"
            f"{volume_str}\n"
            f"{expire_str}"
        )
        bot.send_message(call.message.chat.id, fmt(card_text), parse_mode="HTML")
    except Exception as e:
        print(f"[check_service_status] خطای پیش‌بینی‌نشده: {e}")
        bot.send_message(call.message.chat.id, fmt("❌ خطایی در دریافت وضعیت سرویس رخ داد. لطفاً دوباره تلاش کنید یا با پشتیبانی تماس بگیرید."), parse_mode="HTML")

# ==================== خرید و تمدید ====================
@bot.callback_query_handler(func=lambda call: call.data == "cancel_order")
def cancel_order(call):
    bot.clear_step_handler_by_chat_id(call.message.chat.id)
    if call.from_user.id in user_orders:
        del user_orders[call.from_user.id]
    bot.answer_callback_query(call.id, "عملیات لغو شد.")
    bot.edit_message_text(fmt("❌ عملیات با موفقیت لغو شد."), chat_id=call.message.chat.id, message_id=call.message.message_id, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("start_renew_"))
def start_renew_process(call):
    target_username = call.data.replace("start_renew_", "")
    user_orders[call.from_user.id] = {"username": target_username, "is_renew": True}

    bot.answer_callback_query(call.id)
    bot.send_message(
        call.message.chat.id,
        fmt(f"🔄 در حال تمدید برای نام کاربری: `{target_username}`\nلطفاً پلن جدید را جهت تمدید انتخاب کنید:"),
        reply_markup=plans_keyboard(is_renew=True),
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("renewplan_"))
def select_renew_plan(call):
    plan_id = call.data.replace("renewplan_", "")
    if plan_id not in PLANS:
        return
    bot.answer_callback_query(call.id)
    
    user_id = call.from_user.id
    if user_id not in user_orders:
        user_orders[user_id] = {}
        
    user_orders[user_id]["plan"] = PLANS[plan_id]
    user_orders[user_id]["is_renew"] = True
    ask_payment_invoice(call.message.chat.id, user_id)

@bot.callback_query_handler(func=lambda call: call.data.startswith("buy_"))
def select_plan(call):
    plan_id = call.data.replace("buy_", "")
    if plan_id not in PLANS:
        return

    bot.answer_callback_query(call.id)
    user_orders[call.from_user.id] = {"plan": PLANS[plan_id], "is_renew": False}

    msg = bot.edit_message_text(
        fmt(
            f"📌 شما پلن **{PLANS[plan_id]['name']}** را انتخاب نمودید.\n\n"
            f"✍️ لطفاً یک **نام کاربری انگلیسی** دلخواه ارسال کنید (مثلاً: `john_doe`):"
        ),
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        parse_mode="HTML"
    )
    bot.register_next_step_handler(msg, process_username)

# ==================== حجم دلخواه (انتخاب آزاد حجم و مدت) ====================
@bot.callback_query_handler(func=lambda call: call.data in ("customvol_buy", "customvol_renew"))
def custom_volume_start(call):
    is_renew = call.data == "customvol_renew"
    user_id = call.from_user.id

    if is_renew:
        if user_id not in user_orders or "username" not in user_orders[user_id]:
            bot.answer_callback_query(call.id, "⚠️ لطفاً دوباره تلاش کنید.", show_alert=True)
            return
    else:
        user_orders[user_id] = {"is_renew": False}

    bot.answer_callback_query(call.id)
    msg = bot.send_message(
        call.message.chat.id,
        fmt(
            f"📦 لطفاً **حجم دلخواه** خود را بین **{CUSTOM_VOLUME_MIN_GB}** تا **{CUSTOM_VOLUME_MAX_GB}** گیگابایت وارد کنید (فقط عدد، مثلاً `50`):\n\n"
            f"💰 قیمت هر گیگابایت: **{CUSTOM_VOLUME_PRICE_PER_GB:,} تومان**"
        ),
        parse_mode="HTML"
    )
    bot.register_next_step_handler(msg, process_custom_volume_gb, is_renew)

def process_custom_volume_gb(message, is_renew):
    user_id = message.from_user.id
    if user_id not in user_orders:
        return

    text = message.text.strip()
    if not text.isdigit():
        msg = bot.send_message(message.chat.id, fmt("⚠️ لطفاً فقط عدد صحیح وارد کنید. دوباره حجم را وارد کنید:"), parse_mode="HTML")
        bot.register_next_step_handler(msg, process_custom_volume_gb, is_renew)
        return

    gb = int(text)
    if gb < CUSTOM_VOLUME_MIN_GB or gb > CUSTOM_VOLUME_MAX_GB:
        msg = bot.send_message(
            message.chat.id,
            fmt(f"⚠️ حجم باید بین **{CUSTOM_VOLUME_MIN_GB}** تا **{CUSTOM_VOLUME_MAX_GB}** گیگابایت باشد. دوباره وارد کنید:"),
            parse_mode="HTML"
        )
        bot.register_next_step_handler(msg, process_custom_volume_gb, is_renew)
        return

    user_orders[user_id]["custom_volume_gb"] = gb

    msg = bot.send_message(
        message.chat.id,
        fmt(
            f"⏳ حالا **مدت اعتبار** سرویس را بین **{CUSTOM_DAYS_MIN}** تا **{CUSTOM_DAYS_MAX}** روز وارد کنید (فقط عدد، مثلاً `30`):\n\n"
            f"💰 قیمت هر روز: **{CUSTOM_DAY_PRICE:,} تومان**"
        ),
        parse_mode="HTML"
    )
    bot.register_next_step_handler(msg, process_custom_volume_days, is_renew)

def process_custom_volume_days(message, is_renew):
    user_id = message.from_user.id
    if user_id not in user_orders or "custom_volume_gb" not in user_orders[user_id]:
        return

    text = message.text.strip()
    if not text.isdigit():
        msg = bot.send_message(message.chat.id, fmt("⚠️ لطفاً فقط عدد صحیح وارد کنید. دوباره تعداد روز را وارد کنید:"), parse_mode="HTML")
        bot.register_next_step_handler(msg, process_custom_volume_days, is_renew)
        return

    days = int(text)
    if days < CUSTOM_DAYS_MIN or days > CUSTOM_DAYS_MAX:
        msg = bot.send_message(
            message.chat.id,
            fmt(f"⚠️ تعداد روز باید بین **{CUSTOM_DAYS_MIN}** تا **{CUSTOM_DAYS_MAX}** روز باشد. دوباره وارد کنید:"),
            parse_mode="HTML"
        )
        bot.register_next_step_handler(msg, process_custom_volume_days, is_renew)
        return

    gb = user_orders[user_id].pop("custom_volume_gb")
    # قیمت روزهای حجم دلخواه به نزدیک‌ترین ۱۰۰ تک تومان گرد می‌شود (اعداد تمیز بدون کسری)
    days_price = round((days * CUSTOM_DAY_PRICE) / 100) * 100
    price = gb * CUSTOM_VOLUME_PRICE_PER_GB + days_price

    custom_plan = {
        "name": f"{gb} گیگابایت / {days} روزه (حجم دلخواه)",
        "price": f"{price:,} تومان",
        "volume": gb,
        "days": days
    }
    user_orders[user_id]["plan"] = custom_plan

    if is_renew:
        ask_payment_invoice(message.chat.id, user_id)
    else:
        msg = bot.send_message(
            message.chat.id,
            fmt(
                f"📌 شما پلن **{gb} گیگابایت / {days} روزه** را انتخاب نمودید.\n\n"
                f"✍️ لطفاً یک **نام کاربری انگلیسی** دلخواه ارسال کنید (مثلاً: `john_doe`):"
            ),
            parse_mode="HTML"
        )
        bot.register_next_step_handler(msg, process_username)

def process_username(message):
    user_id = message.from_user.id
    if user_id not in user_orders:
        return

    username_input = message.text.strip().replace(" ", "_")
    user_orders[user_id]["username"] = username_input
    ask_payment_invoice(message.chat.id, user_id)

def ask_payment_invoice(chat_id, user_id):
    order = user_orders[user_id]
    selected_plan = order["plan"]

        # اگر قبلاً کد تخفیف اعمال نشده بود، قیمت اصلی پلن رو بذار
    if "price_num" not in order:
        price_num = int(selected_plan['price'].replace("تومان", "").replace(",", "").strip())
        order["price_num"] = price_num
        

    u_data = get_user_data(user_id)
    wallet_balance = u_data["wallet"]

    markup = types.InlineKeyboardMarkup()
    if wallet_balance >= price_num:
        markup.add(types.InlineKeyboardButton("پرداخت و فعال‌سازی از کیف پول", callback_data="pay_with_wallet"))
    markup.add(types.InlineKeyboardButton("اعمال کد تخفیف", callback_data="apply_discount"))
    markup.add(make_button(types.InlineKeyboardButton, "انصراف از خرید", style="danger", callback_data="cancel_order"))

    title = "🧾 **فاکتور تمدید سرویس**" if order.get("is_renew") else "🧾 **فاکتور خرید سرویس**"

    invoice_text = (
        f"{title}\n\n"
        f"👤 **نام کاربری:** `{order['username']}`\n"
        f"📦 **سرویس:** {selected_plan['name']}\n"
        f"💰 **قیمت:** {price_num:,} تومان\n"
        f"💵 **موجودی کیف پول شما:** {wallet_balance:,} تومان\n\n"
        f"💳 **شماره کارت جهت واریز:** `{CARD_NUMBER}` ({CARD_HOLDER})\n"
    )

    if wallet_balance >= price_num:
        invoice_text += "\n✅ موجودی کافی است! می‌توانید با دکمه زیر به صورت آنی پرداخت کنید:"
    else:
        invoice_text += "\nپس از واریز به کارت فوق، تصویر رسید پرداخت را ارسال کنید."

    msg = bot.send_message(chat_id, fmt(invoice_text), reply_markup=markup, parse_mode="HTML")
    bot.register_next_step_handler(msg, process_receipt)

@bot.callback_query_handler(func=lambda call: call.data == "apply_discount")
def apply_discount_start(call):
    bot.answer_callback_query(call.id)
    user_id = call.from_user.id
    order = user_orders.get(user_id)
    if not order or "price_num" not in order:
        bot.send_message(call.message.chat.id, fmt("⚠️ لطفاً مراحل خرید را از ابتدا دنبال کنید."), parse_mode="HTML")
        return
    msg = bot.send_message(call.message.chat.id, fmt("🎁 لطفاً **کد تخفیف** خود را ارسال کنید:"), parse_mode="HTML")
    bot.register_next_step_handler(msg, process_apply_discount)

def process_apply_discount(message):
    user_id = message.from_user.id
    order = user_orders.get(user_id)
    if not order or "price_num" not in order:
        bot.send_message(message.chat.id, fmt("⚠️ لطفاً مراحل خرید را از ابتدا دنبال کنید."), parse_mode="HTML")
        return

    code = message.text.strip().upper()
    if code in discount_codes:
        disc_info = discount_codes[code]
        if disc_info["used_count"] < disc_info["max_uses"]:
            percent = disc_info["percent"]
            discount_amount = int(order["price_num"] * (percent / 100))

            # 🟢 بروزرسانی مستقیم قیمت اصلی با قیمت تخفیف خورده
            order["price_num"] = max(0, order["price_num"] - discount_amount)
            disc_info["used_count"] += 1

            bot.send_message(
                message.chat.id,
                fmt(
                    f"🎉 کد تخفیف با موفقیت اعمال شد!\n"
                    f"🔥 **{percent}%** تخفیف کسر گردید.\n"
                    f"💰 **مبلغ جدید قابل پرداخت:** {order['price_num']:,} تومان"
                ),
                parse_mode="HTML"
            )
            # نمایش دوباره فاکتور با قیمت جدید
            ask_payment_invoice(message.chat.id, user_id)
            return
        else:
            bot.send_message(message.chat.id, fmt("❌ کد تخفیف به پایان رسیده است."), parse_mode="HTML")
    else:
        bot.send_message(message.chat.id, fmt("❌ کد تخفیف وارد شده معتبر نیست."), parse_mode="HTML")

# ==================== پرداخت کیف پول و رسید ====================
@bot.callback_query_handler(func=lambda call: call.data == "pay_with_wallet")
def pay_via_wallet(call):
    bot.clear_step_handler_by_chat_id(call.message.chat.id)
    user_id = call.from_user.id
    order_info = user_orders.get(user_id)

    if not order_info or "plan" not in order_info or "username" not in order_info:
        bot.answer_callback_query(call.id, "⚠️ اطلاعات سفارش یافت نشد.", show_alert=True)
        return

    u_data = get_user_data(user_id)
    price_num = order_info.get("price_num", 0)

    if u_data["wallet"] < price_num:
        bot.answer_callback_query(call.id, "❌ موجودی کیف پول شما کافی نیست!", show_alert=True)
        return

    is_renew = order_info.get("is_renew", False)
    bot.answer_callback_query(call.id, "⌛ در حال اعمال در پنل...")
    u_data["wallet"] -= price_num

    success, result = create_panel_client(
        username=order_info["username"],
        volume_gb=order_info["plan"]["volume"],
        days=order_info["plan"]["days"],
        is_renew=is_renew
    )

    if success:
        # ثبت فروش در آمار مالی
        sales_history.append({"user_id": user_id, "amount": price_num, "timestamp": time.time()})
        wallet_transactions.append({"user_id": user_id, "amount": -price_num, "type": "خرید سرویس (کیف پول)", "timestamp": time.time()})
        credit_referral_reward_if_applicable(user_id)
        save_data()

        if not is_renew:
            u_data["services"].append({
                "username": order_info["username"],
                "sub_url": result,
                "plan_name": order_info["plan"]["name"]
            })
        else:
            reset_service_notification_flags(u_data, order_info["username"], order_info["plan"]["name"])

        msg_title = "🎉 **تمدید سرویس با موفقیت انجام شد!**" if is_renew else "🎉 **پرداخت با موفقیت انجام شد!**"
        bot.edit_message_text(
            fmt(
                f"{msg_title}\n\n"
                f"💵 **مبلغ کسر شده:** {price_num:,} تومان\n"
                f"💰 **موجودی باقیمانده:** {u_data['wallet']:,} تومان"
            ),
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            parse_mode="HTML"
        )
        send_sub_qr_photo(call.message.chat.id, result, sub_link_block(result))
        send_channel_purchase_report(order_info["plan"]["volume"], price_num)
        if user_id in user_orders:
            del user_orders[user_id]
    else:
        u_data["wallet"] += price_num
        wallet_transactions.append({"user_id": user_id, "amount": price_num, "type": "بازگشت وجه (خطای پنل)", "timestamp": time.time()})
        save_data()
        bot.send_message(call.message.chat.id, fmt(f"❌ خطایی رخ داد و مبلغ به کیف پول برگشت داده شد:\n{result}"), parse_mode="HTML")

@bot.message_handler(content_types=['photo'])
def process_receipt(message):
    user_id = message.from_user.id
    order_info = user_orders.get(user_id)

    if not order_info or "plan" not in order_info:
        bot.send_message(message.chat.id, fmt("⚠️ سفارشی یافت نشد. لطفاً از دکمه‌های منو استفاده کنید."), parse_mode="HTML")
        return

    photo_id = message.photo[-1].file_id
    bot.send_message(message.chat.id, fmt("✅ رسید دریافت شد و برای مدیریت ارسال گردید."), parse_mode="HTML")

    is_renew = order_info.get("is_renew", False)
    req_type = "تمدید سرویس" if is_renew else "خرید سرویس"

    display_name = get_user_title(user_id, message.from_user.first_name)

    admin_caption = (
        f"💳 **درخواست {req_type} (کارت‌به‌کارت)**\n"
        f"👤 کاربر: {display_name}\n"
        f"{build_admin_contact_block(user_id, message.from_user.username)}\n"
        f"📦 پلن: **{order_info['plan']['name']}**\n"
        f"💰 مبلغ: **{order_info.get('price_num', 0):,} تومان**\n"
        f"🔑 نام کاربری: `{order_info.get('username', 'ثبت نشده')}`"
    )

    markup = types.InlineKeyboardMarkup()
    markup.row(
        types.InlineKeyboardButton("تایید و اعمال", callback_data=f"approve_{user_id}"),
        types.InlineKeyboardButton("رد سفارش", callback_data=f"reject_{user_id}")
    )

    for admin_id in ADMIN_IDS:
        try:
            bot.send_photo(admin_id, photo_id, caption=fmt(admin_caption), reply_markup=markup, parse_mode="HTML")
        except Exception as e:
            print(f"خطا در ارسال به ادمین: {e}")

@bot.callback_query_handler(func=lambda call: call.data.startswith("approve_"))
def approve_order(call):
    if call.from_user.id not in ADMIN_IDS:
        return

    user_id = int(call.data.replace("approve_", ""))
    order_info = user_orders.get(user_id)

    if not order_info or "username" not in order_info or "plan" not in order_info:
        bot.answer_callback_query(call.id, "⚠️ اطلاعات این سفارش منقضی شده است.", show_alert=True)
        return

    bot.answer_callback_query(call.id, "⌛ در حال ساخت/تمدید اکانت در پنل...")
    is_renew = order_info.get("is_renew", False)

    success, result = create_panel_client(
        username=order_info["username"],
        volume_gb=order_info["plan"]["volume"],
        days=order_info["plan"]["days"],
        is_renew=is_renew
    )

    if success:
        # ثبت فروش در آمار
        sales_history.append({"user_id": user_id, "amount": order_info.get("price_num", 0), "timestamp": time.time()})

        u_data = get_user_data(user_id)
        credit_referral_reward_if_applicable(user_id)
        if not is_renew:
            u_data["services"].append({
                "username": order_info["username"],
                "sub_url": result,
                "plan_name": order_info["plan"]["name"]
            })
        else:
            reset_service_notification_flags(u_data, order_info["username"], order_info["plan"]["name"])

        action_title = "تمدید" if is_renew else "خرید"
        user_msg = (
            f"🎉 **پرداخت شما تایید شد! ({action_title})**\n\n"
            f"📦 **سرویس:** {order_info['plan']['name']}\n\n"
        )
        send_sub_qr_photo(user_id, result, fmt(user_msg) + sub_link_block(result, "لینک اتصال (Subscription)"))
        send_channel_purchase_report(order_info["plan"]["volume"], order_info.get("price_num", 0))
        
        if user_id in user_orders:
            del user_orders[user_id]
            
        bot.edit_message_caption(
            caption=fmt(call.message.caption + f"\n\n✅ **تایید و انجام شد.**") + "\n" + sub_link_block(result),
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            parse_mode="HTML"
        )
    else:
        bot.send_message(call.message.chat.id, fmt(f"❌ **خطا در انجام عملیات پنل:**\n{result}"), parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("reject_"))
def reject_order(call):
    if call.from_user.id not in ADMIN_IDS:
        return
    user_id = int(call.data.replace("reject_", ""))
    bot.send_message(user_id, fmt("❌ **پرداخت شما توسط ادمین تایید نشد.**"), parse_mode="HTML")
    bot.edit_message_caption(fmt(call.message.caption + "\n\n❌ **رد شد.**"), chat_id=call.message.chat.id, message_id=call.message.message_id, parse_mode="HTML")

# ==================== کیف پول ====================
def wallet_show(chat_id, user_id):
    u_data = get_user_data(user_id)
    balance = u_data["wallet"]

    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("افزایش موجودی", callback_data="charge_wallet_start"))

    text = (
        f"💳 **کیف پول شما**\n\n"
        f"💵 **موجودی فعلی:** {balance:,} تومان\n\n"
        f"⚡ با شارژ کیف پول می‌توانید خریدهای خود را سریع‌تر انجام دهید!"
    )
    bot.send_message(chat_id, fmt(text), reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data == "charge_wallet_start")
def charge_wallet_start(call):
    bot.answer_callback_query(call.id)
    msg = bot.send_message(
        call.message.chat.id,
        fmt(
            f"✍️ لطفاً مبلغ مورد نظر برای شارژ را به تومان وارد کنید:\n"
            f"📍 حداقل مبلغ شارژ: **{MIN_CHARGE_AMOUNT:,} تومان** است."
        ),
        parse_mode="HTML"
    )
    bot.register_next_step_handler(msg, process_wallet_amount)

def process_wallet_amount(message):
    try:
        amount_text = message.text.strip().translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹', '0123456789'))
        amount = int(amount_text)

        if amount < MIN_CHARGE_AMOUNT:
            bot.send_message(message.chat.id, fmt(f"❌ حداقل مبلغ شارژ {MIN_CHARGE_AMOUNT:,} تومان است. عملیات لغو شد."), parse_mode="HTML")
            return

        user_orders[message.from_user.id] = {"charge_amount": amount}

        invoice_text = (
            f"📌 **درخواست شارژ کیف پول**\n\n"
            f"💵 **مبلغ درخواست:** {amount:,} تومان\n"
            f"💳 لطفاً مبلغ فوق را به کارت زیر واریز نمایید:\n"
            f"`{CARD_NUMBER}` ({CARD_HOLDER})\n\n"
            f"📷 سپس **تصویر رسید پرداخت** را ارسال فرمایید."
        )
        msg = bot.send_message(message.chat.id, fmt(invoice_text), parse_mode="HTML")
        bot.register_next_step_handler(msg, process_wallet_receipt)

    except ValueError:
        bot.send_message(message.chat.id, fmt("❌ لطفاً یک عدد معتبر وارد کنید. عملیات لغو شد."), parse_mode="HTML")
        return

def process_wallet_receipt(message):
    if not message.photo:
        bot.send_message(message.chat.id, fmt("⚠️ لطفاً تصویر رسید را ارسال بفرمایید."), parse_mode="HTML")
        return

    order_info = user_orders.get(message.from_user.id, {})
    amount = order_info.get("charge_amount", 0)
    photo_id = message.photo[-1].file_id

    bot.send_message(message.chat.id, fmt("✅ رسید شارژ دریافت شد و پس از تایید ادمین اعمال می‌گردد."), parse_mode="HTML")

    display_name = get_user_title(message.from_user.id, message.from_user.first_name)

    admin_caption = (
        f"💰 **درخواست شارژ کیف پول**\n"
        f"👤 کاربر: {display_name}\n"
        f"{build_admin_contact_block(message.from_user.id, message.from_user.username)}\n"
        f"💵 مبلغ درخواست: **{amount:,} تومان**"
    )

    markup = types.InlineKeyboardMarkup()
    markup.row(
        types.InlineKeyboardButton("تایید شارژ", callback_data=f"addwall_{message.from_user.id}_{amount}"),
        types.InlineKeyboardButton("رد", callback_data=f"rejectwall_{message.from_user.id}")
    )

    for admin_id in ADMIN_IDS:
        try:
            bot.send_photo(admin_id, photo_id, caption=fmt(admin_caption), reply_markup=markup, parse_mode="HTML")
        except Exception as e:
            print(f"خطا در ارسال شارژ به ادمین: {e}")

@bot.callback_query_handler(func=lambda call: call.data.startswith("addwall_"))
def approve_wallet_charge(call):
    if call.from_user.id not in ADMIN_IDS:
        return

    _, target_user_id, amount = call.data.split("_")
    target_user_id = int(target_user_id)
    amount = int(amount)

    u_data = get_user_data(target_user_id)
    u_data["wallet"] += amount
    wallet_transactions.append({"user_id": target_user_id, "amount": amount, "type": "شارژ کیف پول", "timestamp": time.time()})
    save_data()
    bot.send_message(target_user_id, fmt(f"🎉 کیف پول شما با موفقیت به مبلغ **{amount:,} تومان** شارژ شد."), parse_mode="HTML")
    bot.edit_message_caption(fmt(call.message.caption + f"\n\n✅ **تایید شد ({amount:,} تومان اضافه شد).**"), chat_id=call.message.chat.id, message_id=call.message.message_id, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data.startswith("rejectwall_"))
def reject_wallet_charge(call):
    if call.from_user.id not in ADMIN_IDS:
        return

    target_user_id = int(call.data.replace("rejectwall_", ""))
    bot.send_message(target_user_id, fmt("❌ درخواست شارژ کیف پول شما تایید نشد."), parse_mode="HTML")
    bot.edit_message_caption(fmt(call.message.caption + "\n\n❌ **رد شد.**"), chat_id=call.message.chat.id, message_id=call.message.message_id, parse_mode="HTML")
# ==================== پنل مدیریت پیشرفته ادمین (/admin) ====================
@bot.message_handler(commands=['admin'])
def admin_panel_handler(message):
    if message.from_user.id not in ADMIN_IDS:
        return
    
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        make_button(types.InlineKeyboardButton, "آمار مالی و کاربران", style="primary", icon=CUSTOM_EMOJI_IDS["CHART"], callback_data="adm_full_stats"),
        make_button(types.InlineKeyboardButton, "لیست خرید کاربران", style="success", icon=CUSTOM_EMOJI_IDS["MONEY"], callback_data="adm_user_purchases"),
        make_button(types.InlineKeyboardButton, "آمار و لیست تست‌گرفته‌ها", style="danger", icon=CUSTOM_EMOJI_IDS["FREE_TEST"], callback_data="adm_test_stats"),
        make_button(types.InlineKeyboardButton, "مدیریت کدهای تخفیف", style="primary", icon=CUSTOM_EMOJI_IDS["GIFT"], callback_data="adm_discounts_menu"),
        make_button(types.InlineKeyboardButton, "مدیریت کاربران ویژه (VIP)", style="success", icon=CUSTOM_EMOJI_IDS["VIP"], callback_data="adm_vip_menu"),
        make_button(types.InlineKeyboardButton, "ارسال پیام همگانی", style="danger", icon=CUSTOM_EMOJI_IDS["MEGAPHONE"], callback_data="adm_broadcast"),
        make_button(types.InlineKeyboardButton, "شارژ دستی کیف پول", style="primary", icon=CUSTOM_EMOJI_IDS["WALLET"], callback_data="adm_chargetx"),
        make_button(types.InlineKeyboardButton, "ساخت کارت هدیه شانسی", style="success", icon=CUSTOM_EMOJI_IDS["GIFT"], callback_data="adm_create_giftcard"),
        make_button(types.InlineKeyboardButton, "دریافت سرویس رایگان (تست ادمین)", style="danger", icon=CUSTOM_EMOJI_IDS["ROCKET"], callback_data="adm_free_service"),
        make_button(types.InlineKeyboardButton, "پیام همگانی زمان‌بندی‌شده", style="primary", icon=CUSTOM_EMOJI_IDS["STATUS"], callback_data="adm_schedule_broadcast")
    )
    bot.send_message(message.chat.id, fmt("⚙️ **پنل مدیریت اختصاصی ادمین:**"), reply_markup=markup, parse_mode="HTML")

# ----------------- آمار و لیست کاربران تست‌گرفته -----------------
@bot.callback_query_handler(func=lambda call: call.data == "adm_test_stats")
def admin_test_stats_callback(call):
    if call.from_user.id not in ADMIN_IDS:
        return
    bot.answer_callback_query(call.id)

    testers = [uid for uid, u in user_data_store.items() if u.get("free_test_used")]

    text = f"🧪 **تعداد کاربرانی که تست رایگان گرفته‌اند: `{len(testers)} نفر`**\n\n"
    if not testers:
        text += "هنوز هیچ کاربری تست رایگان دریافت نکرده است."
        bot.send_message(call.message.chat.id, fmt(text), parse_mode="HTML")
        return

    text += "👥 **لیست کاربران تست‌گرفته:**\n\n"
    for uid in testers:
        u_data = user_data_store[uid]
        vip_mark = " 👑" if u_data.get("is_vip", False) else ""
        text += f"🆔 `{uid}`{vip_mark}\n"

    chunk_size = 3800
    if len(text) > chunk_size:
        for i in range(0, len(text), chunk_size):
            bot.send_message(call.message.chat.id, fmt(text[i:i + chunk_size]), parse_mode="HTML")
    else:
        bot.send_message(call.message.chat.id, fmt(text), parse_mode="HTML")

# ----------------- دریافت سرویس رایگان توسط ادمین (فقط جهت تست ربات) -----------------
@bot.callback_query_handler(func=lambda call: call.data == "adm_free_service")
def admin_free_service_start(call):
    if call.from_user.id not in ADMIN_IDS:
        return
    bot.answer_callback_query(call.id)
    bot.send_message(
        call.message.chat.id,
        fmt("🆓 **دریافت سرویس رایگان تست ادمین**\n\nیکی از پلن‌های زیر را انتخاب کنید؛ این سرویس رایگان ساخته می‌شود و در آمار فروش ثبت نخواهد شد:"),
        reply_markup=plans_keyboard(admin_free=True),
        parse_mode="HTML"
    )

@bot.callback_query_handler(func=lambda call: call.data.startswith("adminfree_"))
def admin_free_service_create(call):
    if call.from_user.id not in ADMIN_IDS:
        return
    plan_id = call.data.replace("adminfree_", "")
    if plan_id not in PLANS:
        return

    bot.answer_callback_query(call.id, "⌛ در حال ساخت سرویس تست...")
    plan_info = PLANS[plan_id]
    admin_id = call.from_user.id
    username = f"admtest_{admin_id}_{int(time.time())}"

    success, result = create_panel_client(
        username=username,
        volume_gb=plan_info["volume"],
        days=plan_info["days"],
        is_renew=False
    )

    if success:
        # توجه: این سرویس عمداً در sales_history ثبت نمی‌شود چون فروش واقعی نیست، فقط تست ادمین است
        volume_str = "نامحدود" if plan_info["volume"] == 0 else f"{plan_info['volume']} گیگابایت"
        text = (
            f"✅ **سرویس تست ادمین ساخته شد.**\n\n"
            f"📦 حجم: **{volume_str}**\n"
            f"⏳ مدت اعتبار: **{plan_info['days']} روز**\n\n"
        )
        send_sub_qr_photo(call.message.chat.id, result, fmt(text) + sub_link_block(result, "لینک اتصال تست ادمین"))
    else:
        bot.send_message(call.message.chat.id, fmt(f"❌ خطا در ساخت سرویس تست ادمین:\n{result}"), parse_mode="HTML")

# ----------------- ۱. آمار مالی و کاربران -----------------
@bot.callback_query_handler(func=lambda call: call.data == "adm_full_stats")
def admin_stats_callback(call):
    if call.from_user.id not in ADMIN_IDS:
        return
    
    now = time.time()
    one_day_ago = now - 86400
    one_month_ago = now - (30 * 86400)

    total_users = len(user_data_store)
    vip_users = sum(1 for u in user_data_store.values() if u.get("is_vip", False))
    
    sales_today = sum(item["amount"] for item in sales_history if item["timestamp"] >= one_day_ago)
    sales_month = sum(item["amount"] for item in sales_history if item["timestamp"] >= one_month_ago)
    total_sales = sum(item["amount"] for item in sales_history)

    stats_text = (
        f"📈 **آمار جامع پنل و فروش:**\n\n"
        f"👥 **تعداد کل کاربران:** `{total_users} نفر`\n"
        f"👑 **کاربران ویژه (VIP):** `{vip_users} نفر`\n\n"
        f"💵 **فروش امروز (۲۴ ساعت اخیر):** `{sales_today:,} تومان`\n"
        f"📅 **درآمد این ماه (۳۰ روز اخیر):** `{sales_month:,} تومان`\n"
        f"💰 **کل فروش ثبت شده:** `{total_sales:,} تومان`"
    )
    bot.send_message(call.message.chat.id, fmt(stats_text), parse_mode="HTML")

# ----------------- ۱.۱ لیست خرید کاربران (با آیدی عددی) -----------------
@bot.callback_query_handler(func=lambda call: call.data == "adm_user_purchases")
def admin_user_purchases_callback(call):
    if call.from_user.id not in ADMIN_IDS:
        return
    bot.answer_callback_query(call.id)

    if not sales_history:
        bot.send_message(call.message.chat.id, fmt("ℹ️ تاکنون هیچ خریدی در ربات ثبت نشده است."), parse_mode="HTML")
        return

    per_user = {}
    for item in sales_history:
        uid = item["user_id"]
        stat = per_user.setdefault(uid, {"total": 0, "count": 0})
        stat["total"] += item["amount"]
        stat["count"] += 1

    sorted_users = sorted(per_user.items(), key=lambda x: -x[1]["total"])

    text = "🧾 **لیست خرید کاربران (بیشترین خرید بالاتر):**\n\n"
    for uid, info in sorted_users:
        u_data = get_user_data(uid)
        vip_mark = " 👑" if u_data.get("is_vip", False) else ""
        text += (
            f"🆔 `{uid}`{vip_mark}\n"
            f"🛍 تعداد خرید: `{info['count']}` | 💰 مجموع خرید: `{info['total']:,} تومان` | 💳 کیف پول: `{u_data['wallet']:,} تومان`\n\n"
        )

    # به دلیل محدودیت طول پیام تلگرام (۴۰۹۶ کاراکتر)، در صورت طولانی بودن، تکه‌تکه ارسال می‌شود
    chunk_size = 3800
    if len(text) > chunk_size:
        for i in range(0, len(text), chunk_size):
            bot.send_message(call.message.chat.id, fmt(text[i:i + chunk_size]), parse_mode="HTML")
    else:
        bot.send_message(call.message.chat.id, fmt(text), parse_mode="HTML")

# ----------------- ۲. مدیریت کاربران VIP -----------------
@bot.callback_query_handler(func=lambda call: call.data == "adm_vip_menu")
def admin_vip_menu(call):
    if call.from_user.id not in ADMIN_IDS:
        return
    msg = bot.send_message(
        call.message.chat.id,
        fmt(
            "👑 **تنظیم کاربر ویژه (VIP):**\n"
            "لطفاً **آیدی عددی کاربر** مورد نظر را ارسال کنید:"
        ),
        parse_mode="HTML"
    )
    bot.register_next_step_handler(msg, process_toggle_vip)

def process_toggle_vip(message):
    if message.from_user.id not in ADMIN_IDS:
        return
    try:
        target_uid = int(message.text.strip())
        u_data = get_user_data(target_uid)
        
        u_data["is_vip"] = not u_data.get("is_vip", False)
        status_str = "فعال 👑" if u_data["is_vip"] else "غیرفعال ❌"
        
        bot.send_message(message.chat.id, fmt(f"✅ وضعیت VIP برای کاربر `{target_uid}` به **{status_str}** تغییر یافت."), parse_mode="HTML")
        if u_data["is_vip"]:
            try:
                bot.send_message(target_uid, fmt("🎉 تبریک! حساب شما توسط ادمین به **کاربر ویژه (VIP 👑)** ارتقا یافت."), parse_mode="HTML")
            except:
                pass
    except Exception as e:
        bot.send_message(message.chat.id, fmt(f"❌ آیدی عددی نامعتبر است: {e}"), parse_mode="HTML")

# ----------------- ۳. مدیریت و ساخت کد تخفیف -----------------
@bot.callback_query_handler(func=lambda call: call.data == "adm_discounts_menu")
def admin_discounts_menu(call):
    if call.from_user.id not in ADMIN_IDS:
        return
    
    text = "🎁 **کدهای تخفیف فعال:**\n\n"
    if not discount_codes:
        text += "هیچ کد تخفیفی ثبت نشده است.\n"
    else:
        for code, info in discount_codes.items():
            text += f"🔹 کد: `{code}` | درصد: `{info['percent']}%` | استفاده: `{info['used_count']}/{info['max_uses']}`\n"

    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("ساخت کد تخفیف جدید", callback_data="adm_add_discount"))
    
    bot.send_message(call.message.chat.id, fmt(text), reply_markup=markup, parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data == "adm_add_discount")
def admin_add_discount_start(call):
    if call.from_user.id not in ADMIN_IDS:
        return
    msg = bot.send_message(
        call.message.chat.id,
        fmt(
            "✍️ اطلاعات کد تخفیف را با فرمت زیر ارسال کنید:\n\n"
            "`کد درصد تعداد`\n\n"
            "مثال ساخت کد نوروزی ۲۰٪ با ۵0 بار استفاده:\n"
            "`NOROOZ 20 50`"
        ),
        parse_mode="HTML"
    )
    bot.register_next_step_handler(msg, process_create_discount)

def process_create_discount(message):
    if message.from_user.id not in ADMIN_IDS:
        return
    try:
        parts = message.text.strip().split()
        code = parts[0].upper()
        percent = int(parts[1])
        max_uses = int(parts[2])

        discount_codes[code] = {
            "percent": percent,
            "max_uses": max_uses,
            "used_count": 0
        }
        bot.send_message(message.chat.id, fmt(f"✅ کد تخفیف `{code}` با **{percent}%** تخفیف برای **{max_uses}** بار استفاده ساخته شد."), parse_mode="HTML")
    except Exception as e:
        bot.send_message(message.chat.id, fmt(f"❌ فرمت ورودی اشتباه است. مثال صحیح: `OFF10 10 100`\nخطا: {e}"), parse_mode="HTML")

# ----------------- ۴. همگانی و شارژ دستی -----------------
@bot.callback_query_handler(func=lambda call: call.data == "adm_broadcast")
def admin_broadcast_callback(call):
    if call.from_user.id not in ADMIN_IDS:
        return
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, fmt("📢 لطفاً متن پیام همگانی خود را ارسال کنید:"), parse_mode="HTML")
    bot.register_next_step_handler(msg, process_broadcast_message)

def process_broadcast_message(message):
    if message.from_user.id not in ADMIN_IDS:
        return
    text = message.text
    success_count = 0
    for uid in user_data_store.keys():
        try:
            bot.send_message(uid, fmt(f"📢 **اطلاعیه مهم:**\n\n{text}"), parse_mode="HTML")
            success_count += 1
        except:
            pass
    bot.send_message(message.chat.id, fmt(f"✅ پیام همگانی با موفقیت به `{success_count}` کاربر ارسال شد."), parse_mode="HTML")

@bot.callback_query_handler(func=lambda call: call.data == "adm_chargetx")
def admin_charge_wallet_callback(call):
    if call.from_user.id not in ADMIN_IDS:
        return
    bot.answer_callback_query(call.id)
    msg = bot.send_message(call.message.chat.id, fmt("✍️ لطفاً **آیدی عددی کاربر** و **مبلغ (تومان)** را با فاصله وارد کنید:\nمثال: `123456789 50000`"), parse_mode="HTML")
    bot.register_next_step_handler(msg, process_manual_charge)

def process_manual_charge(message):
    if message.from_user.id not in ADMIN_IDS:
        return
    try:
        parts = message.text.strip().split()
        target_uid = int(parts[0])
        amount = int(parts[1])

        u_data = get_user_data(target_uid)
        u_data["wallet"] += amount
        wallet_transactions.append({"user_id": target_uid, "amount": amount, "type": "شارژ دستی توسط ادمین", "timestamp": time.time()})
        save_data()

        bot.send_message(message.chat.id, fmt(f"✅ کیف پول کاربر `{target_uid}` به مبلغ `{amount:,} تومان` شارژ شد."), parse_mode="HTML")
        try:
            bot.send_message(target_uid, fmt(f"🎉 کیف پول شما توسط ادمین به مبلغ **{amount:,} تومان** شارژ شد."), parse_mode="HTML")
        except:
            pass
    except Exception as e:
        bot.send_message(message.chat.id, fmt(f"❌ فرمت وارد شده اشتباه است. خطا: {e}"), parse_mode="HTML")

def generate_lucky_giftcard_code():
    """یک کد کارت هدیه شانسی تصادفی و یکتا می‌سازد (پیشوند LUCKY + ۶ کاراکتر تصادفی)."""
    while True:
        suffix = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
        code = f"LUCKY{suffix}"
        if code not in gift_cards:
            return code

@bot.callback_query_handler(func=lambda call: call.data == "adm_create_giftcard")
def admin_create_giftcard_start(call):
    if call.from_user.id not in ADMIN_IDS:
        return
    bot.answer_callback_query(call.id)
    msg = bot.send_message(
        call.message.chat.id,
        fmt("🎁 لطفاً فقط **مبلغ (تومان)** کارت هدیه شانسی را وارد کنید؛ کد آن به‌صورت خودکار ساخته می‌شود:\nمثال: `50000`"),
        parse_mode="HTML"
    )
    bot.register_next_step_handler(msg, process_create_giftcard)

def process_create_giftcard(message):
    if message.from_user.id not in ADMIN_IDS:
        return
    try:
        amount = int(message.text.strip())
        code = generate_lucky_giftcard_code()
        gift_cards[code] = {"amount": amount, "used": False, "used_by": None}
        save_data()
        bot.send_message(
            message.chat.id,
            fmt(f"🎲 کارت هدیه شانسی با کد `{code}` به مبلغ **{amount:,} تومان** با موفقیت ساخته شد."),
            parse_mode="HTML"
        )
    except Exception as e:
        bot.send_message(message.chat.id, fmt(f"❌ فرمت ورودی اشتباه است. فقط عدد مبلغ را وارد کنید.\nخطا: {e}"), parse_mode="HTML")

# ==================== وظایف دوره‌ای (کرون‌جاب داخلی) ====================
scheduled_broadcasts = []  # ساختار: [{"send_at": ts, "text": "...", "sent": False}]
_daily_report_state = {"last_date": None}

INACTIVITY_DAYS = 5
INACTIVITY_DISCOUNT_PERCENT = 15
USAGE_REPORT_INTERVAL_DAYS = 7
EXPIRY_REMINDER_HOURS_BEFORE = 24

USAGE_WARNING_PERCENT = 80

def check_service_expiry_reminders():
    for user_id, u_data in list(user_data_store.items()):
        for srv in u_data.get("services", []):
            username = srv.get("username")
            if not username or srv.get("expiry_notified"):
                continue
            success, res_data = fetch_user_traffic_status(username)
            if not success or not isinstance(res_data, dict):
                continue
            expire_raw = res_data.get("expire") or res_data.get("expire_date") or res_data.get("expire_at")
            expire_time = _parse_panel_expire_to_timestamp(expire_raw)
            if not expire_time:
                continue
            hours_left = (expire_time - time.time()) / 3600
            if 0 < hours_left <= EXPIRY_REMINDER_HOURS_BEFORE:
                srv["expiry_notified"] = True
                try:
                    bot.send_message(
                        user_id,
                        fmt(
                            f"⏰ **یادآوری انقضای سرویس**\n\n"
                            f"سرویس شما (`{username}`) کمتر از ۲۴ ساعت دیگر منقضی می‌شود!\n"
                            f"برای جلوگیری از قطعی، همین حالا از بخش «سرویس‌های من» تمدیدش کنید."
                        ),
                        parse_mode="HTML"
                    )
                except Exception:
                    pass

def check_volume_usage_warnings():
    for user_id, u_data in list(user_data_store.items()):
        for srv in u_data.get("services", []):
            username = srv.get("username")
            if not username or srv.get("volume_warning_notified"):
                continue
            success, res_data = fetch_user_traffic_status(username)
            if not success or not isinstance(res_data, dict):
                continue
            used_traffic = res_data.get("used_traffic") or res_data.get("lifetime_used_traffic") or 0
            data_limit = res_data.get("data_limit") or res_data.get("data_limit_bytes") or 0
            if not data_limit or data_limit <= 0:
                continue  # سرویس‌های نامحدود هشدار اتمام حجم نمی‌گیرند
            percent_used = (used_traffic / data_limit) * 100
            if percent_used >= USAGE_WARNING_PERCENT:
                srv["volume_warning_notified"] = True
                remaining_gb = max(0, (data_limit - used_traffic) / (1024 ** 3))
                try:
                    bot.send_message(
                        user_id,
                        fmt(
                            f"⚠️ **هشدار اتمام حجم سرویس**\n\n"
                            f"شما تاکنون **{percent_used:.0f} درصد** از حجم سرویس (`{username}`) را مصرف کرده‌اید.\n"
                            f"📦 حجم باقی‌مانده: **{remaining_gb:.2f} GB**\n\n"
                            f"برای جلوگیری از قطعی، همین حالا از بخش «سرویس‌های من» تمدیدش کنید."
                        ),
                        parse_mode="HTML"
                    )
                except Exception:
                    pass

def send_weekly_usage_reports():
    now = time.time()
    for user_id, u_data in list(user_data_store.items()):
        services = u_data.get("services", [])
        if not services:
            continue
        last_report = u_data.get("last_usage_report", 0)
        if now - last_report < USAGE_REPORT_INTERVAL_DAYS * 86400:
            continue
        lines = ["📊 **گزارش هفتگی مصرف سرویس‌های شما:**\n"]
        has_data = False
        for srv in services:
            username = srv.get("username")
            success, res_data = fetch_user_traffic_status(username)
            if not success:
                continue
            has_data = True
            used_gb = res_data.get("used_traffic", 0) / (1024**3)
            data_limit = res_data.get("data_limit", 0)
            total_str = f"{data_limit / (1024**3):.1f} GB" if data_limit > 0 else "نامحدود"
            lines.append(f"🔹 `{username}`: مصرف `{used_gb:.2f} GB` از `{total_str}`")
        if has_data:
            u_data["last_usage_report"] = now
            try:
                bot.send_message(user_id, fmt("\n".join(lines)), parse_mode="HTML")
            except Exception:
                pass

def send_winback_messages():
    now = time.time()
    for user_id, u_data in list(user_data_store.items()):
        last_active = u_data.get("last_active", now)
        if u_data.get("winback_sent"):
            continue
        if now - last_active < INACTIVITY_DAYS * 86400:
            continue
        code = f"BACK{user_id}"
        discount_codes[code] = {"percent": INACTIVITY_DISCOUNT_PERCENT, "max_uses": 1, "used_count": 0}
        u_data["winback_sent"] = True
        try:
            bot.send_message(
                user_id,
                fmt(
                    f"🎁 دلمون براتون تنگ شده!\n\n"
                    f"با کد تخفیف اختصاصی `{code}` می‌تونید **{INACTIVITY_DISCOUNT_PERCENT}٪** تخفیف روی خرید بعدیتون بگیرید.\n"
                    f"این کد فقط برای شما و فقط یک‌بار قابل استفاده است."
                ),
                parse_mode="HTML"
            )
        except Exception:
            pass

def send_daily_admin_report():
    today_str = time.strftime("%Y-%m-%d")
    if _daily_report_state["last_date"] == today_str:
        return
    _daily_report_state["last_date"] = today_str

    day_ago = time.time() - 86400
    sales_today = [s for s in sales_history if s["timestamp"] >= day_ago]
    revenue_today = sum(s["amount"] for s in sales_today)
    new_users_today = sum(1 for u in user_data_store.values() if u.get("joined_at", 0) >= day_ago)

    text = (
        f"📈 **گزارش روزانه ربات**\n\n"
        f"🛍 تعداد فروش امروز: {len(sales_today)}\n"
        f"💰 درآمد امروز: {revenue_today:,} تومان\n"
        f"👥 کاربران جدید امروز: {new_users_today}\n"
        f"👤 کل کاربران ثبت‌شده: {len(user_data_store)}"
    )
    for admin_id in ADMIN_IDS:
        try:
            bot.send_message(admin_id, fmt(text), parse_mode="HTML")
        except Exception:
            pass

def process_scheduled_broadcasts():
    now = time.time()
    for item in scheduled_broadcasts:
        if item["sent"] or item["send_at"] > now:
            continue
        item["sent"] = True
        for user_id in list(user_data_store.keys()):
            try:
                bot.send_message(user_id, fmt(item["text"]), parse_mode="HTML")
            except Exception:
                pass

def periodic_tasks_loop():
    while True:
        time.sleep(1800)  # هر ۳۰ دقیقه
        try:
            check_service_expiry_reminders()
            check_volume_usage_warnings()
            send_weekly_usage_reports()
            send_winback_messages()
            send_daily_admin_report()
        except Exception as e:
            print(f"[periodic_tasks_loop] خطا: {e}")

def broadcast_scheduler_loop():
    while True:
        time.sleep(30)  # برای دقت زمان‌بندی پیام همگانی، بازه کوتاه‌تر
        try:
            process_scheduled_broadcasts()
        except Exception as e:
            print(f"[broadcast_scheduler_loop] خطا: {e}")

Thread(target=periodic_tasks_loop, daemon=True).start()
Thread(target=broadcast_scheduler_loop, daemon=True).start()

# ---- دستور ادمین برای زمان‌بندی پیام همگانی ----
@bot.callback_query_handler(func=lambda call: call.data == "adm_schedule_broadcast")
def admin_schedule_broadcast_start(call):
    if call.from_user.id not in ADMIN_IDS:
        return
    bot.answer_callback_query(call.id)
    msg = bot.send_message(
        call.message.chat.id,
        fmt(
            "⏰ لطفاً به این فرمت ارسال کنید:\n\n"
            "`دقیقه‌های_تاخیر متن پیام`\n\n"
            "مثال (ارسال بعد از ۶۰ دقیقه دیگر):\n"
            "`60 امشب تخفیف ویژه داریم!`"
        ),
        parse_mode="HTML"
    )
    bot.register_next_step_handler(msg, process_schedule_broadcast)

def process_schedule_broadcast(message):
    if message.from_user.id not in ADMIN_IDS:
        return
    try:
        parts = message.text.strip().split(maxsplit=1)
        delay_minutes = int(parts[0])
        text = parts[1]
        send_at = time.time() + delay_minutes * 60
        scheduled_broadcasts.append({"send_at": send_at, "text": text, "sent": False})
        bot.send_message(message.chat.id, fmt(f"✅ پیام همگانی برای {delay_minutes} دقیقه دیگر زمان‌بندی شد."), parse_mode="HTML")
    except Exception as e:
        bot.send_message(message.chat.id, fmt(f"❌ فرمت ورودی اشتباه است. خطا: {e}"), parse_mode="HTML")


@bot.message_handler(func=lambda msg: True)
def fallback_handler(message):
    bot.clear_step_handler_by_chat_id(message.chat.id)
    if not is_user_member(message.from_user.id):
        text = "⚠️ برای استفاده از ربات لطفاً ابتدا در کانال‌ها عضو شوید:"
        bot.send_message(message.chat.id, fmt(text), reply_markup=join_keyboard(), parse_mode="HTML")
    else:
        bot.send_message(message.chat.id, fmt("⚠️ لطفاً جهت استفاده از ربات، از دکمه‌های منو استفاده کنید:"), reply_markup=main_reply_keyboard(), parse_mode="HTML")

if PUBLIC_URL:
    try:
        bot.set_chat_menu_button(
            menu_button=types.MenuButtonWebApp(
                text="🚀 سرویس‌های من",
                web_app=types.WebAppInfo(url=f"{PUBLIC_URL}/app")
            )
        )
        print(f"[menu_button] دکمه اپ داخلی با موفقیت روی {PUBLIC_URL}/app تنظیم شد.")
    except Exception as e:
        print(f"[menu_button] خطا در تنظیم دکمه اپ: {e}")
else:
    print("[menu_button] PUBLIC_URL تنظیم نشده؛ دکمه اپ داخلی فعال نشد.")

print("🤖 ربات با موفقیت روشن شد...")
bot.infinity_polling(none_stop=True)
    
