"""
🤖 Amazon Deals Bot - Railway Deployment Version
=================================================
Runs 24/7 on Railway cloud server.
"""

import os
import logging
import aiohttp
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters, ContextTypes

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN   = os.getenv("TELEGRAM_BOT_TOKEN", "")
WEBAPP_URL  = os.getenv("WEBAPP_URL", "")
BACKEND_URL = os.getenv("BACKEND_URL", "https://web-production-8d6c4.up.railway.app")

async def register_user(user):
    """تسجيل المستخدم تلقائياً في Supabase."""
    try:
        async with aiohttp.ClientSession() as session:
            r = await session.get(f"{BACKEND_URL}/user/register", params={
                "telegram_id": user.id,
                "first_name": user.first_name or "",
                "username": user.username or "",
            }, timeout=aiohttp.ClientTimeout(total=5))
            data = await r.json()
            # إذا كان مستخدماً جديداً أرسل رسالة ترحيب
            if data.get("success") and isinstance(data.get("user"), list):
                await session.get(f"{BACKEND_URL}/welcome/{user.id}",
                    params={"first_name": user.first_name or "there"},
                    timeout=aiohttp.ClientTimeout(total=5))
    except Exception as e:
        logger.warning(f"Register failed: {e}")


async def save_search_history(telegram_id: int, query: str, results_count: int):
    """حفظ البحث في Supabase."""
    try:
        async with aiohttp.ClientSession() as session:
            await session.get(f"{BACKEND_URL}/user/register", params={"telegram_id": telegram_id})
            # حفظ البحث عبر الباكند
            await session.post(f"{BACKEND_URL}/search/save", json={
                "telegram_id": telegram_id,
                "query": query,
                "results_count": results_count,
            }, timeout=aiohttp.ClientTimeout(total=5))
    except Exception as e:
        logger.warning(f"Save search failed: {e}")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    await register_user(user)  # ← تسجيل تلقائي
    first_name = user.first_name if user.first_name else "there"
    welcome_text = (
        f"👋 Hey {first_name}! Welcome to **DealHunter AI** 🛍️\n\n"
        "I'm your personal Amazon deals assistant powered by AI.\n\n"
        "🔍 **Search** - Find deals on any product\n"
        "🔥 **Hot Deals** - Today's top discounts\n"
        "🔔 **Alerts** - Get notified when prices drop\n\n"
        "Ready to save money? 👇"
    )
    keyboard = [
        [InlineKeyboardButton("🛍️ Open Deal Finder", web_app=WebAppInfo(url=f"{WEBAPP_URL}/index.html"))],
        [InlineKeyboardButton("🔥 Hot Deals", callback_data="hot_deals"), InlineKeyboardButton("⚡ Flash Sales", callback_data="flash_deals")],
        [InlineKeyboardButton("📂 Categories", callback_data="categories"), InlineKeyboardButton("❓ How It Works", callback_data="how_it_works")],
    ]
    await update.message.reply_text(welcome_text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode='Markdown')

async def deals_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query_text = ' '.join(context.args) if context.args else None
    if query_text:
        await search_deals(update, context, query_text)
    else:
        await update.message.reply_text(
            "🔍 Type: `/deals <product>`\nExample: `/deals wireless headphones`",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🛍️ Browse Deals", web_app=WebAppInfo(url=f"{WEBAPP_URL}/index.html"))]]),
            parse_mode='Markdown'
        )

async def search_deals(update: Update, context: ContextTypes.DEFAULT_TYPE, query: str):
    user = update.effective_user
    await register_user(user)  # ← تسجيل تلقائي عند أي بحث
    msg = await update.message.reply_text(f"🔍 Searching for **{query}** deals...")
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{BACKEND_URL}/search", params={"q": query, "limit": 5}, timeout=aiohttp.ClientTimeout(total=15)) as response:
                if response.status == 200:
                    data = await response.json()
                    deals = data.get("deals", [])
                    if not deals:
                        await msg.edit_text(f"😕 No deals found for '{query}'.")
                        return
                    # حفظ البحث في Supabase
                    await save_search_history(user.id, query, len(deals))
                    result_text = f"🎯 **Top deals for '{query}':**\n\n"
                    keyboard = []
                    for i, deal in enumerate(deals[:5], 1):
                        result_text += (
                            f"**{i}. {deal.get('title','')[:45]}...**\n"
                            f"💰 ${deal.get('price','N/A')} ~~${deal.get('original_price','N/A')}~~ | 🏷️ {deal.get('discount_percent',0)}% OFF\n\n"
                        )
                        if deal.get('affiliate_url'):
                            keyboard.append([InlineKeyboardButton(f"🛒 Buy #{i} — ${deal.get('price')}", url=deal['affiliate_url'])])
                    keyboard.append([InlineKeyboardButton("🔍 Search More", web_app=WebAppInfo(url=f"{WEBAPP_URL}/index.html?q={query}"))])
                    await msg.edit_text(result_text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode='Markdown')
                else:
                    await msg.edit_text("⚠️ Service unavailable. Try again later.")
    except Exception as e:
        logger.error(f"Search error: {e}")
        await msg.edit_text("⚠️ Connection error.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🛍️ Open App", web_app=WebAppInfo(url=f"{WEBAPP_URL}/index.html"))]]))

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "hot_deals":
        await query.message.reply_text("🔥 **Today's Hottest Deals**", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔥 View Hot Deals", web_app=WebAppInfo(url=f"{WEBAPP_URL}/index.html?category=hot"))]]), parse_mode='Markdown')
    elif query.data == "flash_deals":
        await query.message.reply_text("⚡ **Flash Deals** — Grab them fast!", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⚡ View Flash Deals", web_app=WebAppInfo(url=f"{WEBAPP_URL}/index.html?category=flash"))]]), parse_mode='Markdown')
    elif query.data == "categories":
        await query.message.reply_text("📂 Choose a category:", reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("💻 Electronics", callback_data="cat_electronics"), InlineKeyboardButton("👗 Fashion", callback_data="cat_fashion")],
            [InlineKeyboardButton("🏠 Home & Kitchen", callback_data="cat_home"), InlineKeyboardButton("🎮 Gaming", callback_data="cat_gaming")],
            [InlineKeyboardButton("📚 Books", callback_data="cat_books"), InlineKeyboardButton("💄 Beauty", callback_data="cat_beauty")],
        ]))
    elif query.data == "how_it_works":
        await query.message.reply_text("❓ **How DealHunter AI Works**\n\n1️⃣ Search any product\n2️⃣ AI analyzes thousands of listings\n3️⃣ Deals ranked by AI Score\n4️⃣ Click to buy & save! 💰", parse_mode='Markdown')
    elif query.data.startswith("cat_"):
        category = query.data.replace("cat_", "")
        await query.message.reply_text(f"📂 **{category.title()} Deals**", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(f"Browse {category.title()}", web_app=WebAppInfo(url=f"{WEBAPP_URL}/index.html?category={category}"))]]), parse_mode='Markdown')

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    if len(text) < 2:
        await update.message.reply_text("Please type a product name! 🔍")
        return
    await search_deals(update, context, text)

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 **DealHunter AI — Commands**\n\n/start - Main menu\n/deals <product> - Search deals\n/help - Show help\n\n💡 Just type any product name!",
        parse_mode='Markdown'
    )

def main():
    if not BOT_TOKEN:
        logger.error("❌ TELEGRAM_BOT_TOKEN not set!")
        return
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("deals", deals_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    logger.info("🤖 DealHunter AI Bot is running 24/7...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()
