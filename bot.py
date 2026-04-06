import vk_api
import ccxt
import pandas as pd
import ta
import time
import random
import json
from datetime import datetime
import os

# ================= НАСТРОЙКИ =================
VK_TOKEN = os.getenv("VK_TOKEN")
GROUP_ID = int(os.getenv("GROUP_ID"))
SUBSCRIBERS = list(map(int, os.getenv("SUBSCRIBERS").split(",")))
SYMBOLS = ["BTC/USDT", "ETH/USDT", "SOL/USDT"]
TIMEFRAME = "5m"
HISTORY_FILE = "trades_history.json"

# ================= VK =================
vk_session = vk_api.VkApi(token=VK_TOKEN)
vk = vk_session.get_api()

def send_message(user_id, text):
    vk.messages.send(
        user_id=user_id,
        message=text,
        random_id=random.randint(1, 10**6)
    )

def broadcast(text):
    for user in SUBSCRIBERS:
        try:
            send_message(user, text)
        except:
            pass

def post(text):
    vk.wall.post(
        owner_id=-GROUP_ID,
        message=text
    )

# ================= BINANCE =================
exchange = ccxt.binance()

# ================= Открытые сделки =================
active_trades = []

# ================= История сделок =================
try:
    with open(HISTORY_FILE, "r") as f:
        trades_history = json.load(f)
except:
    trades_history = []

def save_history():
    with open(HISTORY_FILE, "w") as f:
        json.dump(trades_history, f, indent=4)

# ================= Получение данных =================
def get_data(symbol):
    ohlcv = exchange.fetch_ohlcv(symbol, TIMEFRAME, limit=200)
    df = pd.DataFrame(ohlcv, columns=['time','open','high','low','close','volume'])
    return df

# ================= Сигналы =================
def get_signal(df):
    df['ema50'] = df['close'].ewm(span=50).mean()
    df['ema200'] = df['close'].ewm(span=200).mean()
    df['rsi'] = ta.momentum.RSIIndicator(df['close']).rsi()

    price = df['close'].iloc[-1]
    rsi_now = df['rsi'].iloc[-1]
    rsi_prev = df['rsi'].iloc[-2]
    ema50 = df['ema50'].iloc[-1]
    ema200 = df['ema200'].iloc[-1]

    # LONG
    if price > ema200 and ema50 > ema200 and rsi_prev < 40 and rsi_now > rsi_prev:
        return "LONG", price
    # SHORT
    if price < ema200 and ema50 < ema200 and rsi_prev > 60 and rsi_now < rsi_prev:
        return "SHORT", price
    return None, price

# ================= Формирование сделки =================
def format_trade(symbol, direction, price):
    if direction == "LONG":
        tp = round(price * 1.012, 2)
        sl = round(price * 0.992, 2)
    else:
        tp = round(price * 0.988, 2)
        sl = round(price * 1.008, 2)

    trade = {
        "symbol": symbol,
        "direction": direction,
        "entry": price,
        "tp": tp,
        "sl": sl,
        "status": "open",
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }

    active_trades.append(trade)

    return f"""📊 Сигнал (Day Trading)

{symbol} {direction}

💰 Вход: {price}
🎯 TP: {tp}
🛑 SL: {sl}

⚡ Стратегия: EMA + RSI
"""

# ================= Проверка TP/SL =================
def check_trades(current_prices):
    global active_trades, trades_history
    closed_trades = []

    for trade in active_trades:
        symbol = trade['symbol']
        price = current_prices[symbol]
        direction = trade['direction']
        entry = trade['entry']
        tp = trade['tp']
        sl = trade['sl']

        result = None

        if direction == "LONG":
            if price >= tp:
                result = "✅ TP достигнут"
            elif price <= sl:
                result = "❌ SL сработал"
        else:
            if price <= tp:
                result = "✅ TP достигнут"
            elif price >= sl:
                result = "❌ SL сработал"

        if result:
            trade['status'] = "closed"
            trade['close_price'] = price
            trade['close_time'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            trade['result'] = result

            # сохраняем в историю
            trades_history.append(trade)
            save_history()

            # уведомления
            text = f"""📊 Сделка закрыта

{symbol} {direction}
Вход: {entry}
TP: {tp}
SL: {sl}
Закрытие: {price}

{result}
"""
            broadcast(text)
            post(text)

            closed_trades.append(trade)

    # удаляем закрытые сделки
    for t in closed_trades:
        active_trades.remove(t)

# ================= Основной цикл =================
print("PRO-бот запущен...")

while True:
    try:
        current_prices = {}
        for symbol in SYMBOLS:
            df = get_data(symbol)
            signal, price = get_signal(df)
            current_prices[symbol] = price

            if signal:
                trade_text = format_trade(symbol, signal, price)
                broadcast(trade_text)
                post(trade_text)
                print(f"Сигнал {symbol} отправлен:", signal)

        # проверяем TP/SL
        check_trades(current_prices)

        time.sleep(60)  # проверка каждую минуту

    except Exception as e:
        print("Ошибка:", e)
        time.sleep(10)