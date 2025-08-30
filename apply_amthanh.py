import requests
from datetime import datetime
from zoneinfo import ZoneInfo
import time
import traceback

# Các thư viện cho TTS chất lượng cao
import torch
from transformers import VitsModel, AutoTokenizer
import sounddevice as sd

# ========== CẤU HÌNH ==========
VIETNAM_TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")
TELEGRAM_BOT_TOKEN = "8371675744:AAEGtu-477FoXe95zZzE5pSG8jbkwrtc7tg"
TELEGRAM_CHAT_ID = "1652088640"
WICK_PERCENT_THRESHOLD = 0.25
SMALL_WICK_THRESHOLD = 0.05
CHART_TYPE = "5m"

SYMBOLS = [
    {"symbol": s, "candle_interval": CHART_TYPE, "limit": 2}
    for s in ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT"]
]

# ======= KHỞI TẠO MODEL TTS (TỐI ƯU HÓA) =======
def load_tts_model():
    """
    Tải model và tokenizer TTS một lần duy nhất.
    Trả về (model, tokenizer) nếu thành công, hoặc (None, None) nếu thất bại.
    """
    try:
        print("🔊 Đang tải model TTS của Facebook (có thể mất vài phút)...")
        model_id = "facebook/mms-tts-vie"
        model = VitsModel.from_pretrained(model_id)
        tokenizer = AutoTokenizer.from_pretrained(model_id)
        print("   ✅ Tải model TTS thành công!")
        return model, tokenizer
    except Exception as e:
        print(f"⚠️ Lỗi nghiêm trọng khi tải model TTS: {e}.")
        print("   Bot sẽ tiếp tục chạy mà không có chức năng âm thanh.")
        return None, None

# ======= PHÁT ÂM THANH VỚI MODEL FACEBOOK =======
def speak_alert_mms(model, tokenizer, text):
    """Tạo và phát âm thanh trực tiếp từ model MMS-TTS."""
    if not model or not tokenizer:
        print("   Lỗi: Model TTS không có sẵn để phát âm thanh.")
        return
    try:
        print(f"🔊 Đang tổng hợp giọng nói cho: '{text}'...")
        inputs = tokenizer(text, return_tensors="pt")
        with torch.no_grad():
            output = model(**inputs).waveform
        
        speech = output.cpu().numpy().squeeze()
        sampling_rate = model.config.sampling_rate
        
        print("   >>> Đang phát âm thanh...")
        sd.play(speech, sampling_rate)
        sd.wait()
        print("   >>> Đã phát xong.")
    except Exception as e:
        print(f"❌ Lỗi khi phát âm thanh TTS: {e}")

# ... (Các hàm còn lại: send_telegram_alert, send_telegram_notification, fetch_last_two_candles, analyze_candle giữ nguyên không đổi) ...
# ======= TELEGRAM =======
def send_telegram_alert(message, is_critical=False):
    try:
        prefix = "🚨 *CẢNH BÁO NGHIÊM TRỌNG* 🚨\n" if is_critical else "⚠️ *CẢNH BÁO* ⚠️\n"
        formatted_message = prefix + message
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": formatted_message, "parse_mode": "Markdown"},
            timeout=10
        )
    except Exception as e:
        print(f"⚠️ Telegram alert error: {e}")

def send_telegram_notification(symbol, candle, analysis):
    if analysis["candle_type"] == "other": return
    msg = f"""
📊 *{symbol} - Nến {analysis['candle_type'].upper()}* ⏰ Thời gian: {candle['close_time'].astimezone(VIETNAM_TIMEZONE).strftime('%Y-%m-%d %H:%M:%S')}
━━━━━━━━━━━━━━
📈 Open: {analysis['open']:.8f}, 📉 Close: {analysis['close']:.8f}
🔺 High: {analysis['high']:.8f}, 🔻 Low: {analysis['low']:.8f}
━━━━━━━━━━━━━━
🔼 Râu trên: {analysis['upper_wick_percent']:.4f}%, 🔽 Râu dưới: {analysis['lower_wick_percent']:.4f}%
🎯 Tín hiệu: {analysis['trend_direction']}"""
    try:
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "Markdown"},
            timeout=10
        )
        print(f"   ✅ Đã gửi cảnh báo Telegram cho {symbol}")
    except Exception as e:
        print(f"❌ Lỗi gửi Telegram: {e}")

# ======= LẤY DỮ LIỆU NẾN =======
def fetch_last_two_candles(symbol_config):
    try:
        url = "https://fapi.binance.com/fapi/v1/klines"
        params = {"symbol": symbol_config["symbol"], "interval": symbol_config["candle_interval"], "limit": 2}
        response = requests.get(url, params=params, timeout=10)
        data = response.json()
        def parse_candle(candle):
            return {
                "open_time": datetime.fromtimestamp(candle[0] / 1000, tz=ZoneInfo("UTC")),
                "open": float(candle[1]), "high": float(candle[2]),
                "low": float(candle[3]), "close": float(candle[4]),
                "volume": float(candle[5]),
                "close_time": datetime.fromtimestamp(candle[6] / 1000, tz=ZoneInfo("UTC")),
                "symbol": symbol_config["symbol"]
            }
        return [parse_candle(data[-2]), parse_candle(data[-1])]
    except Exception as e:
        print(f"Lỗi lấy nến {symbol_config['symbol']}: {e}")
        return []

# ======= PHÂN TÍCH NẾN =======
def analyze_candle(candle):
    try:
        open_price, high_price, low_price, close_price = candle["open"], candle["high"], candle["low"], candle["close"]
        symbol = candle["symbol"]
        print(f"\n📊 Phân tích nến {symbol}:")
        print(f"   Open: {open_price:.8f}, High: {high_price:.8f}, Low: {low_price:.8f}, Close: {close_price:.8f}")
        print(f"   Loại nến: {'🔴 Đỏ (Giảm)' if close_price < open_price else '🟢 Xanh (Tăng)'}")
        
        upper_wick = high_price - max(open_price, close_price)
        upper_wick_percent = (upper_wick / max(open_price, close_price)) * 100 if max(open_price, close_price) > 0 else 0
        
        lower_wick = min(open_price, close_price) - low_price
        lower_wick_percent = (lower_wick / min(open_price, close_price)) * 100 if min(open_price, close_price) > 0 else 0
        
        print(f"   Râu trên: {upper_wick_percent:.4f}%, Râu dưới: {lower_wick_percent:.4f}%")
        
        candle_type = "other"
        trend_direction = "Sideways"
        if (close_price < open_price and upper_wick_percent >WICK_PERCENT_THRESHOLD and lower_wick_percent < SMALL_WICK_THRESHOLD):
            candle_type = "Râu nến trên"
            trend_direction = "Short"
            print(f"   ⚡ PHÁT HIỆN: Râu nến trên - Tín hiệu Short")
        elif (close_price > open_price and lower_wick_percent > WICK_PERCENT_THRESHOLD and upper_wick_percent < SMALL_WICK_THRESHOLD):
            candle_type = "Râu nến dưới"
            trend_direction = "Long"
            print(f"   ⚡ PHÁT HIỆN: Râu nến dưới - Tín hiệu Long")
        else:
            print(f"   ➖ Không có tín hiệu")

        return {
            "candle_type": candle_type, "open": open_price, "high": high_price,
            "low": low_price, "close": close_price, "upper_wick_percent": round(upper_wick_percent, 4),
            "lower_wick_percent": round(lower_wick_percent, 4), "trend_direction": trend_direction,
        }
    except Exception as e:
        print(f"Lỗi phân tích nến {candle.get('symbol', 'unknown')}: {e}")
        return None

# ======= MAIN LOOP =======
def main():
    # Gọi hàm để tải model TTS MỘT LẦN DUY NHẤT
    tts_model, tts_tokenizer = load_tts_model()
    
    print("🟢 Bot đang chạy...")
    send_telegram_alert("Bot phân tích nến 5m đã khởi động", is_critical=False)
    speak_alert_mms(tts_model, tts_tokenizer, "Bot phân tích nến 5m đã khởi động")
    
    last_checked_candle_time = None

    while True:
        try:
            now_utc = datetime.now(ZoneInfo("UTC"))
            
            if now_utc.minute % 5 == 0 and now_utc.second < 5:
                current_candle_start_time = now_utc.replace(second=0, microsecond=0)
                if current_candle_start_time != last_checked_candle_time:
                    last_checked_candle_time = current_candle_start_time
                    
                    print(f"\n{'='*50}")
                    print(f"🕒 Đang kiểm tra nến đóng lúc: {now_utc.astimezone(VIETNAM_TIMEZONE).strftime('%Y-%m-%d %H:%M:%S')}")
                    print(f"{'='*50}")

                    for sym_config in SYMBOLS:
                        candles = fetch_last_two_candles(sym_config)
                        if not candles: continue

                        previous_candle = candles[0]
                        analysis = analyze_candle(previous_candle)
                        
                        if analysis and analysis["candle_type"] != "other":
                            print(f"✔️ {sym_config['symbol']} | {analysis['candle_type']} | Râu trên: {analysis['upper_wick_percent']:.4f}% | Râu dưới: {analysis['lower_wick_percent']:.4f}%")
                            send_telegram_notification(sym_config['symbol'], previous_candle, analysis)
                            
                            # Phát âm thanh nếu model đã được tải thành công
                            alert_text = f"Tín hiệu {analysis['trend_direction']} cho {sym_config['symbol']}"
                            speak_alert_mms(tts_model, tts_tokenizer, alert_text)

                    print(f"\n⏳ Kiểm tra xong, chờ nến tiếp theo...")
            
            time.sleep(1)

        except Exception as e:
            error_msg = f"LỖI VÒNG LẶP:\n{e}\n{traceback.format_exc()}"
            print(error_msg)
            send_telegram_alert(f"```{error_msg}```", is_critical=True)
            time.sleep(10)

if __name__ == "__main__":
    main()