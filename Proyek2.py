from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters

from db_proyek2 import init_db, tambah_produk, get_produk, kurangi_stok
from service_proyek2 import simpan_pesanan, ambil_pesanan, hapus_pesanan

from groq import Groq
from dotenv import load_dotenv

import os
import logging
import random

load_dotenv()

TOKEN = os.getenv("TOKEN")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

OWNER_ID = 8660243218

client = Groq(api_key=GROQ_API_KEY)

logging.basicConfig(
    filename="error_log.txt",
    level=logging.ERROR,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

isi_paket = {
    "Paket Hemat": "Beras 2kg, Minyak 1L, Gula 1kg",
    "Paket Keluarga": "Beras 5kg, Minyak 2L, Gula 2kg, Mie Instan 10"
}

init_db()
tambah_produk()

def menu():
    return ReplyKeyboardMarkup(
        [
            ["Paket", "Stok"]
        ],
        resize_keyboard=True
    )

def buat_order_id():
    return f"ORD{random.randint(1000, 9999)}"

def tanya_ai(user_input):
    try:
        data = get_produk()

        produk_text = ""

        for d in data:
            nama = d[0]
            harga = d[1]
            stok = d[2]
            isi = isi_paket.get(nama, "-")

            produk_text += (
                f"{nama} - Rp{harga}\n"
                f"Isi: {isi}\n"
                f"Stok: {stok}\n\n"
            )

        system_prompt = f"""
Kamu adalah customer service UMKM sembako.

DATA PRODUK:
{produk_text}

INFO PEMBAYARAN:
- Transfer BCA: 123456789
- DANA/OVO: 08123456789

ATURAN:
- Jawab hanya seputar paket, harga, isi paket, dan pembelian
- Jangan mengarang produk
- Jangan mengubah harga
- Jika pertanyaan tidak relevan, arahkan ke menu bot
"""

        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=[
                {
                    "role": "system",
                    "content": system_prompt
                },
                {
                    "role": "user",
                    "content": user_input
                }
            ]
        )

        return response.choices[0].message.content

    except Exception as e:
        logging.error(f"AI ERROR: {e}")
        raise e

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Selamat datang di Bot UMKM",
        reply_markup=menu()
    )

async def paket(update: Update, context: ContextTypes.DEFAULT_TYPE):
    data = get_produk()

    teks = "DAFTAR PAKET\n\n"
    keyboard = []

    for d in data:
        nama = d[0]
        harga = d[1]
        stok = d[2]
        isi = isi_paket.get(nama, "-")

        teks += (
            f"{nama}\n"
            f"Rp{harga:,}\n"
            f"{isi}\n"
            f"Stok: {stok}\n\n"
        )

        keyboard.append([
            InlineKeyboardButton(
                f"Beli {nama}",
                callback_data=f"beli_{nama}"
            )
        ])

    await update.message.reply_text(
        teks,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    data = query.data

    if data.startswith("beli_"):
        nama = data.replace("beli_", "")

        simpan_pesanan(user_id, nama)

        keyboard = [[
            InlineKeyboardButton(
                "Pesan Sekarang",
                callback_data="checkout"
            )
        ]]

        await query.edit_message_text(
            f"{nama} ditambahkan ke keranjang",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif data == "checkout":
        nama = ambil_pesanan(user_id)

        data_produk = get_produk()

        harga = 0

        for p in data_produk:
            if p[0] == nama:
                harga = p[1]

        await query.edit_message_text(
            f"""
KERANJANG BELANJA

Produk:
{nama}

Total:
Rp{harga:,}

Silakan kirim alamat pengiriman.
"""
        )

        context.user_data["menunggu_alamat"] = True

    elif data.startswith("acc_"):
        uid = int(data.split("_")[1])

        nama = ambil_pesanan(uid)

        data_produk = get_produk()

        harga = 0

        for p in data_produk:
            if p[0] == nama:
                harga = p[1]

        order_id = buat_order_id()

        kurangi_stok(nama)

        await context.bot.send_message(
            uid,
            f"""
PESANAN DISETUJUI

Order ID: {order_id}
Produk: {nama}
User ID: {uid}
Total: Rp{harga:,}

Pesanan sedang diproses.
"""
        )

        hapus_pesanan(uid)

        await query.edit_message_text(
            "Pesanan berhasil disetujui"
        )

    elif data.startswith("tolak_"):
        uid = int(data.split("_")[1])

        nama = ambil_pesanan(uid)

        data_produk = get_produk()

        harga = 0

        for p in data_produk:
            if p[0] == nama:
                harga = p[1]

        order_id = buat_order_id()

        await context.bot.send_message(
            uid,
            f"""
PESANAN DITOLAK

Order ID: {order_id}
Produk: {nama}
User ID: {uid}
Total: Rp{harga:,}

Silakan hubungi admin.
"""
        )

        hapus_pesanan(uid)

        await query.edit_message_text(
            "Pesanan ditolak"
        )

async def stok(update: Update, context: ContextTypes.DEFAULT_TYPE):
    data = get_produk()

    teks = "STOK PRODUK\n\n"

    for d in data:
        teks += f"{d[0]} : {d[2]}\n"

    await update.message.reply_text(teks)

async def handle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.lower()
    user_id = update.message.from_user.id
    nama_user = update.message.from_user.full_name

    if text == "paket":
        await paket(update, context)
        return

    elif text == "stok":
        await stok(update, context)
        return

    if context.user_data.get("menunggu_alamat"):
        nama_produk = ambil_pesanan(user_id)

        data_produk = get_produk()

        harga = 0

        for p in data_produk:
            if p[0] == nama_produk:
                harga = p[1]

        order_id = buat_order_id()

        await context.bot.send_message(
            chat_id=OWNER_ID,
            text=f"""
PESANAN BARU

Order ID: {order_id}
Nama: {nama_user}

Pesanan:
- {nama_produk}

Total: Rp{harga:,}
Pembayaran: COD
Alamat: {text}

User ID: {user_id}

Segera proses pesanan.
""",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "ACC",
                        callback_data=f"acc_{user_id}"
                    ),
                    InlineKeyboardButton(
                        "Tolak",
                        callback_data=f"tolak_{user_id}"
                    )
                ]
            ])
        )

        await update.message.reply_text(
            "Pesanan berhasil dikirim ke admin"
        )

        context.user_data["menunggu_alamat"] = False
        return

    elif text == "error":
        raise Exception("Simulasi error manual")

    jawaban = tanya_ai(text)

    await update.message.reply_text(jawaban)

async def error_handler(update, context):
    logging.error(
        "ERROR TERJADI:",
        exc_info=context.error
    )

    try:
        await context.bot.send_message(
            chat_id=OWNER_ID,
            text=f"ERROR TERJADI:\n{context.error}"
        )
    except:
        pass

app = ApplicationBuilder().token(TOKEN).build()

app.add_handler(CommandHandler("start", start))
app.add_handler(CallbackQueryHandler(button))
app.add_handler(MessageHandler(filters.TEXT, handle))

app.add_error_handler(error_handler)

print("Bot berjalan...")

app.run_polling()