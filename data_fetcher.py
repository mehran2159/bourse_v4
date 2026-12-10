# -*- coding: utf-8 -*-
"""data_fetcher.py - دریافت داده مستقیم از API tsetmc"""
import os
import time
import pickle
import hashlib
import requests
import urllib3
import pandas as pd

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

HERE = os.path.dirname(os.path.abspath(__file__))

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'fa-IR,fa;q=0.9,en-US;q=0.8,en;q=0.7',
    'Referer': 'https://cdn.tsetmc.com/',
}

def _safe_name(s):
    return ''.join(ch for ch in str(s) if ch not in '\\/:*?"<>|')

class DataFeed:
    def __init__(self, config):
        self.cfg = config.get('fetch', {})
        self.retries = int(self.cfg.get('retries', 3))
        self.backoff = list(self.cfg.get('backoff_seconds', [2, 5, 10]))
        self.cache_hours = float(self.cfg.get('use_same_day_cache_hours', 12))
        cache_dir = (config.get('paths', {}).get('cache') or 'cache')
        if not os.path.isabs(cache_dir):
            cache_dir = os.path.join(HERE, cache_dir)
        self.cache_dir = cache_dir
        os.makedirs(self.cache_dir, exist_ok=True)
        self._inscode_cache = {}

    def _cache_path(self, symbol, start, end):
        key = f'{symbol}__{start}__{end}'
        h = hashlib.md5(key.encode('utf-8')).hexdigest()[:8]
        return os.path.join(self.cache_dir, f'{_safe_name(symbol)}_{start}_{end}_{h}.pkl')

    def _load_cache(self, path):
        if os.path.exists(path):
            try:
                with open(path, 'rb') as f:
                    data = pickle.load(f)
                    if isinstance(data, dict) and 'version' in data:
                        return data['df'] # نسخه جدید
                    return data # نسخه قدیمی (سازگاری)
            except Exception:
                return None
        return None

    def _save_cache(self, path, df):
        try:
            # 🛠 ذخیره اتمیک (F-13)
            tmp_path = path + '.tmp'
            with open(tmp_path, 'wb') as f:
                pickle.dump({'version': 2, 'df': df}, f)
            os.replace(tmp_path, path)
        except Exception:
            pass

    def _cache_age_hours(self, path):
        try:
            return (time.time() - os.path.getmtime(path)) / 3600.0
        except Exception:
            return 1e9

    def _get_inscode(self, symbol):
        if symbol in self._inscode_cache:
            return self._inscode_cache[symbol]
        url = f"https://cdn.tsetmc.com/api/Instrument/GetInstrumentSearch/{symbol}"
        try:
            r = requests.get(url, headers=HEADERS, verify=False, timeout=15)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, dict) and 'instrumentSearch' in data:
                    for item in data['instrumentSearch']:
                        if item.get('lVal18AFC') == symbol:
                            inscode = item.get('insCode')
                            if inscode:
                                self._inscode_cache[symbol] = inscode
                                return inscode
        except Exception:
            pass
        return None

    def _try_live(self, symbol, start, end):
        try:
            inscode = self._get_inscode(symbol)
            if not inscode:
                return None, f'inscode not found for {symbol}'

            # ۱. دریافت تاریخچه قیمت
            url = f"https://cdn.tsetmc.com/api/ClosingPrice/GetClosingPriceDailyList/{inscode}/2000"
            r = requests.get(url, headers=HEADERS, verify=False, timeout=30)
            if r.status_code != 200:
                return None, f'http {r.status_code}'

            data = r.json()
            if 'closingPriceDaily' not in data:
                return None, 'no closingPriceDaily in response'

            rows = data['closingPriceDaily']
            if not rows:
                return None, 'empty rows'

            df = pd.DataFrame()
            df['date'] = [str(row.get('dEven')) for row in rows]
            df['Adj Open'] = [row.get('priceFirst', 0) for row in rows]
            df['Adj High'] = [row.get('priceMax', 0) for row in rows]
            df['Adj Low'] = [row.get('priceMin', 0) for row in rows]
            df['Adj Final'] = [row.get('pClosing', 0) for row in rows]
            df['Volume'] = [row.get('qTotTran5J', 0) for row in rows]

            df['date'] = pd.to_datetime(df['date'], format='%Y%m%d', errors='coerce')
            df = df.dropna(subset=['date'])
            df = df.sort_values('date')
            df = df.set_index('date')

            # فیلتر ردیف‌های صفر
            df = df[(df['Adj Final'] > 0) & (df['Adj Open'] > 0) & (df['Adj High'] > 0) & (df['Adj Low'] > 0)]

            # ۲. دریافت اطلاعات بنیادی (P/E, EPS, Shares)
            try:
                info_url = f"https://cdn.tsetmc.com/api/ClosingPrice/GetInstrumentInfo/{inscode}"
                info_r = requests.get(info_url, headers=HEADERS, verify=False, timeout=15)
                if info_r.status_code == 200:
                    info_data = info_r.json()
                    if isinstance(info_data, dict):
                        df['P_E'] = info_data.get('pe', np.nan)
                        df['EPS'] = info_data.get('eps', np.nan)
                        df['Shares'] = info_data.get('zTitad', np.nan)
                        df['MarketCap'] = df['Shares'] * df['Adj Final']
            except Exception:
                pass  # اگر اطلاعات بنیادی نیومد، دیتای قیمت رو خراب نکن

            return df, None
        except Exception as e:
            return None, repr(e)

    def get(self, symbol, start, end):
        cache_path = self._cache_path(symbol, start, end)
        cached = self._load_cache(cache_path)
        if cached is not None and len(cached) > 0:
            age = self._cache_age_hours(cache_path)
            if age < self.cache_hours:
                return cached, dict(cached=True, stale=False, source='cache', error=None)

        last_err = None
        for attempt in range(self.retries):
            df, err = self._try_live(symbol, start, end)
            if df is not None and len(df) > 0:
                self._save_cache(cache_path, df)
                return df, dict(cached=False, stale=False, source='live', error=None)
            
            last_err = err
            # 🛠 مدیریت خطاهای 429/5xx (F-26)
            if err and ('429' in err or '5' in err):
                wait = 30 + attempt * 30 # صبر طولانی‌تر برای rate limit
            else:
                wait = self.backoff[attempt] if attempt < len(self.backoff) else 30
                
            if attempt < self.retries - 1:
                time.sleep(wait)

        if cached is not None and len(cached) > 0:
            return cached, dict(cached=True, stale=True, source='cache', error=last_err)

        return None, dict(cached=False, stale=True, source=None, error=last_err)
