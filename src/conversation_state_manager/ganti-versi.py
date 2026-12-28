"""Ganti APP_VERSION jadi waktu sekarang (WIB).

Jalankan setiap deploy:
    python ganti-versi.py path/ke/version.py
Tanpa argumen, menulis version.py di folder yang sama.
"""
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

now = datetime.now(ZoneInfo("Asia/Jakarta"))
version = now.strftime("%Y-%m-%d %H:%M WIB")
target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("version.py")
target.write_text(f'APP_VERSION = "{version}"\n')
print(f"{target}: APP_VERSION = {version}")
