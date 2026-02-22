import json
from pyrogram import Client

config = json.load(open("config.json"))

# Input manual
start = int(input("Masukkan start session (misal 8): "))
end = int(input("Masukkan end session (misal 12): "))

# Contoh: start 8 → index 7, end 12 → index 11
for i in range(start, end + 1):
    index = i - 1
    acc = config[index]

    session_name = f"session_{i}"
    api_id = acc["api_id"]
    api_hash = acc["api_hash"]

    print(f"\n📲 Membuat session: {session_name}")
    print(f"   Nomor: {acc['phone']}")

    app = Client(
        session_name,
        api_id=api_id,
        api_hash=api_hash,
        lang_code="ru"   # 🔥 INI YANG WAJIB
    )

    app.start()
    print(f"✅ {session_name}.session berhasil dibuat (RU)!")
    app.stop()
