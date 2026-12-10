# -*- coding: utf-8 -*-
"""
update_symbols.py - دریافت لیست کامل نمادها مستقیماً از tsetmc
"""
import os
import pandas as pd
import requests
import io
import urllib3

# 🛠 خفه کردن هشدار SSL
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, 'data')
os.makedirs(DATA_DIR, exist_ok=True)

def main():
    print("⏳ دریافت لیست کامل نمادها از tsetmc ... (ممکن است ۱-۲ دقیقه طول بکشد)")
    
    url = "https://old.tsetmc.com/tsev2/excel/MarketWatchPlus.aspx?d=0"
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
    }
    
    try:
        # ⏱ زمان انتظار ۱۲۰ ثانیه (چون سرور tsetmc کند است)
        response = requests.get(url, headers=headers, timeout=300, verify=False)
        response.raise_for_status()
        
        print("✅ فایل دریافت شد. در حال خواندن ...")
        
        df = pd.read_excel(io.BytesIO(response.content), header=2)
        
        symbol_col = None
        for col in df.columns:
            if 'نماد' in str(col) or 'Ticker' in str(col):
                symbol_col = col
                break
        
        if symbol_col is None:
            print("❌ ستون نماد پیدا نشد. ستون‌های موجود:", df.columns.tolist()[:10])
            return
        
        symbols = df[symbol_col].dropna().astype(str).tolist()
        symbols = [s.strip() for s in symbols if s.strip() and s.strip() not in ['nan', '']]
        
        save_path = os.path.join(DATA_DIR, 'all_symbols.txt')
        with open(save_path, 'w', encoding='utf-8') as f:
            for s in symbols:
                f.write(s + '\n')
        
        print(f"✅ {len(symbols)} نماد در {save_path} ذخیره شد.")
        
    except requests.exceptions.Timeout:
        print("❌ سرور tsetmc دیر جواب داد (Timeout). لطفاً دوباره تلاش کنید.")
    except Exception as e:
        print(f"❌ خطا: {e}")

if __name__ == '__main__':
    main()
