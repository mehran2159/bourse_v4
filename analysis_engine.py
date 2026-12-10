# -*- coding: utf-8 -*-
"""
analysis_engine.py - موتور تحلیل (نسخه نهایی - Bourse v5)
شامل: ایچیموکو، MA200، ATR، ADX، Stochastic، P/E، پول هوشمند، ۱۸ الگو و استراتژی F
"""
import os
import time
import pickle
import datetime
import numpy as np
import pandas as pd
from scipy.signal import argrelextrema

np.seterr(invalid='ignore', divide='ignore')

HERE = os.path.dirname(os.path.abspath(__file__))

DEFAULT_PARAMS = dict(
    FEE_BUY=0.0045, FEE_SELL=0.0095, STOP=0.10,
    BUY_TH=3, SELL_TH=-3,
    PB_NEAR=0.03, PB_RSI_MAX=55, PB_STOP_DAYS=5,
    PB_MAX_RISK=0.12, PB_RR=2.0, PB_WEEKLY_FILTER=True, WK_MA=20,
    ZONE_PIVOT_W=7, ZONE_TOL=0.015, ZONE_MIN_TOUCH=2,
    ZONE_LOOKBACK=250, ZONES_PER_SIDE=3, ZONE_MAX_DIST=0.35,
    WZONE_PIVOT_W=3, WZONE_TOL=0.025, WZONE_LOOKBACK=156,
    PATTERN_H=5, QUEUE_THRESHOLD_PCT=4.8, QUEUE_VOL_RATIO_MAX=0.8,
    ADX_TH=25, STOCH_RSI_MAX=20, STOCH_RSI_MIN=80,
)

PATTERN_SPAN = {
    'eng_bull': 2, 'hammer': 1, 'pierce': 2, 'mstar': 3,
    'harami_bull': 2, 'soldiers': 3,
    'eng_bear': 2, 'shoot': 1, 'dark': 2, 'estar': 3,
    'harami_bear': 2, 'crows': 3,
    'tweezer_bull': 2, 'tweezer_bear': 2, 'doji': 1,
    'marubozu_bull': 1, 'marubozu_bear': 1, 'spinning_top': 1,
}

PATTERN_COLOR = {
    'eng_bull': '#2e7d32', 'hammer': '#1b5e20', 'pierce': '#388e3c',
    'mstar': '#43a047', 'harami_bull': '#66bb6a', 'soldiers': '#4caf50',
    'eng_bear': '#c62828', 'shoot': '#b71c1c', 'dark': '#d32f2f',
    'estar': '#e53935', 'harami_bear': '#ef5350', 'crows': '#f44336',
    'tweezer_bull': '#00796b', 'tweezer_bear': '#bf360c', 'doji': '#757575',
    'marubozu_bull': '#00695c', 'marubozu_bear': '#b71c1c', 'spinning_top': '#9e9e9e',
}

PAT_INFO = [
    ('eng_bull', 'Bullish engulfing', 'Bull Eng', 1), ('hammer', 'Hammer', 'Hammer', 1),
    ('pierce', 'Piercing line', 'Pierce', 1), ('mstar', 'Morning star', 'M-Star', 1),
    ('harami_bull', 'Bullish harami', 'B-Harami', 1), ('soldiers', 'Three white soldiers', '3 Soldiers', 1),
    ('tweezer_bull', 'Tweezer bottom', 'Twin-B', 1), ('marubozu_bull', 'Bullish Marubozu', 'Maru-B', 1),
    ('eng_bear', 'Bearish engulfing', 'Bear Eng', -1), ('shoot', 'Shooting star', 'Shooting', -1),
    ('dark', 'Dark cloud cover', 'DarkCloud', -1), ('estar', 'Evening star', 'E-Star', -1),
    ('harami_bear', 'Bearish harami', 'S-Harami', -1), ('crows', 'Three black crows', '3 Crows', -1),
    ('tweezer_bear', 'Tweezer top', 'Twin-T', -1), ('marubozu_bear', 'Bearish Marubozu', 'Maru-S', -1),
    ('doji', 'Doji', 'Doji', 0), ('spinning_top', 'Spinning Top', 'Spin', 0),
]

def jalali_to_gregorian(jy, jm, jd):
    jy += 1595
    days = -355668 + (365 * jy) + ((jy // 33) * 8) + (((jy % 33) + 3) // 4) + jd
    days += (jm - 1) * 31 if jm < 7 else ((jm - 7) * 30) + 186
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    leap = (gy % 4 == 0 and gy % 100 != 0) or (gy % 400 == 0)
    months = [0, 31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 0
    while gd > months[gm]:
        gd -= months[gm]
        gm += 1
    return gy, gm, gd

def gregorian_to_jalali(gy, gm, gd):
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = (355666 + (365 * gy) + ((gy2 + 3) // 4) - ((gy2 + 99) // 100)
            + ((gy2 + 399) // 400) + gd + g_d_m[gm - 1])
    jy = -1595 + (33 * (days // 12053))
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        jm = 1 + days // 31
        jd = 1 + (days % 31)
    else:
        jm = 7 + (days - 186) // 30
        jd = 1 + ((days - 186) % 30)
    return jy, jm, jd

def today_jalali():
    t = datetime.date.today()
    return '%04d-%02d-%02d' % gregorian_to_jalali(t.year, t.month, t.day)

def _safe_name(s):
    return ''.join(ch for ch in str(s) if ch not in '\\/:*?"<>|')

def fetch(symbol, start, end=None, use_cache=True, cfg=None):
    from data_fetcher import DataFeed
    end = end or today_jalali()
    if cfg is None:
        cfg = {}
    feed = DataFeed(cfg)
    df, meta = feed.get(symbol, start, end)
    return df, meta.get('cached', False)

def recent(arr, k=2):
    out = arr.copy()
    for s in range(1, k):
        out[s:] |= arr[:-s]
    return out

def shf(a, k):
    out = np.full(len(a), np.nan)
    out[k:] = a[:-k]
    return out

def shb(a, k):
    out = np.zeros(len(a), dtype=bool)
    out[k:] = a[:-k]
    return out

def weekly_frame(dates, op, hi, lo, c, vol):
    greg = [datetime.date(*jalali_to_gregorian(*[int(x) for x in str(d).split('-')]))
            for d in dates]
    idx = pd.DatetimeIndex(greg)
    d = pd.DataFrame({'o': op, 'h': hi, 'l': lo, 'c': c, 'v': vol}, index=idx)
    w = d.resample('W-FRI').agg({'o': 'first', 'h': 'max', 'l': 'min',
                                 'c': 'last', 'v': 'sum'}).dropna()
    return idx, w

def find_zones(hi, lo, c, last, w=7, tol=0.015, min_touch=2, lookback=250,
               per_side=3, max_dist=0.35, min_width_pct=0.004):
    n = len(hi)
    a0 = max(0, n - lookback)
    piv = []
    for i in range(max(w, a0), n - w):
        wh = hi[i - w:i + w + 1]
        wl = lo[i - w:i + w + 1]
        if int(np.argmax(wh)) == w:
            piv.append((hi[i], i, 'high'))
        if int(np.argmin(wl)) == w:
            piv.append((lo[i], i, 'low'))
    piv.sort(key=lambda x: x[0])

    tol_abs = float(last) * tol
    clusters, cur = [], []
    for p, i, kind in piv:
        if cur and (p - cur[0][0]) > tol_abs:
            clusters.append(cur)
            cur = []
        cur.append((p, i, kind))
    if cur:
        clusters.append(cur)

    zones = []
    for cl in clusters:
        if len(cl) < min_touch:
            continue
        prices = [p for p, _, _ in cl]
        idxs = [i for _, i, _ in cl]
        kinds = [k for _, _, k in cl]
        zlo, zhi = float(min(prices)), float(max(prices))
        mid = (zlo + zhi) / 2
        if (zhi - zlo) / mid < min_width_pct:
            zlo, zhi = mid * 0.998, mid * 1.002
        low_n = kinds.count('low')
        high_n = kinds.count('high')
        original_role = 'support' if low_n >= high_n else 'resistance'
        days_ago = n - 1 - max(idxs) # 🛠 زمان دقیق
        freshness = max(0.0, 1.0 - days_ago / max(lookback, 1))
        strength = round(len(cl) * (0.4 + 0.6 * freshness), 2)
        zones.append(dict(low=zlo, high=zhi, touches=len(cl),
                          first=min(idxs), last=max(idxs),
                          original_role=original_role,
                          days_ago=days_ago, strength=strength))

    sup = sorted([z for z in zones if z['high'] < last and z['high'] >= last * (1 - max_dist)],
                 key=lambda z: (-z['strength'], -z['high']))
    res = sorted([z for z in zones if z['low'] > last and z['low'] <= last * (1 + max_dist)],
                 key=lambda z: (-z['strength'], z['low']))
    ins = [z for z in zones if z['low'] <= last <= z['high']]

    out = []
    for z in sup[:per_side]:
        z['kind'] = 'support'
        z['role_flipped'] = (z['original_role'] == 'resistance')
        out.append(z)
    for z in res[:per_side]:
        z['kind'] = 'resistance'
        z['role_flipped'] = (z['original_role'] == 'support')
        out.append(z)
    for z in ins[:2]:
        z['kind'] = 'inside'
        z['role_flipped'] = False
        out.append(z)
    return out

def detect_patterns(op, hi, lo, c):
    body = np.abs(c - op)
    rng = np.maximum(hi - lo, 1e-9)
    lower = np.minimum(c, op) - lo
    upper = hi - np.maximum(c, op)
    green, red = c > op, c < op
    pc, po = shf(c, 1), shf(op, 1)
    pbody, prng = shf(body, 1), shf(rng, 1)
    pgreen, pred = shb(green, 1), shb(red, 1)
    c2, o2, body2, rng2 = shf(c, 2), shf(op, 2), shf(body, 2), shf(rng, 2)
    green2, red2 = shb(green, 2), shb(red, 2)
    down_ctx = shf(c, 1) < shf(c, 6)
    up_ctx = shf(c, 1) > shf(c, 6)
    down_ctx3 = shf(c, 2) < shf(c, 7)
    up_ctx3 = shf(c, 2) > shf(c, 7)
    big_prev = pbody >= 0.5 * prng

    p = {}
    p['eng_bull'] = pred & green & (op <= pc) & (c >= po) & down_ctx
    p['hammer'] = (lower >= 0.6 * rng) & (body <= 0.3 * rng) & down_ctx
    p['pierce'] = (pred & big_prev & green & (op <= pc) & (c > (po + pc) / 2)
                   & (c < po) & down_ctx)
    p['mstar'] = (red2 & (body2 >= 0.5 * rng2) & (pbody <= 0.5 * body2) & green
                  & (c > (o2 + c2) / 2) & down_ctx3)
    p['harami_bull'] = (pred & big_prev & green & (op >= pc) & (c <= po)
                        & (body < pbody) & down_ctx)
    p['soldiers'] = (green & pgreen & green2 & (c > pc) & (pc > c2) & (op > po)
                     & (po > o2) & (body >= 0.5 * rng) & (pbody >= 0.5 * prng)
                     & (body2 >= 0.5 * rng2))
    p['eng_bear'] = pgreen & red & (op >= pc) & (c <= po) & up_ctx
    p['shoot'] = (upper >= 0.6 * rng) & (body <= 0.3 * rng) & up_ctx
    p['dark'] = (pgreen & big_prev & red & (op >= pc) & (c < (po + pc) / 2)
                 & (c > po) & up_ctx)
    p['estar'] = (green2 & (body2 >= 0.5 * rng2) & (pbody <= 0.5 * body2) & red
                  & (c < (o2 + c2) / 2) & up_ctx3)
    p['harami_bear'] = (pgreen & big_prev & red & (op <= pc) & (c >= po)
                        & (body < pbody) & up_ctx)
    p['crows'] = (red & pred & red2 & (c < pc) & (pc < c2) & (op < po) & (po < o2)
                  & (body >= 0.5 * rng) & (pbody >= 0.5 * prng) & (body2 >= 0.5 * rng2))
    p['tweezer_bull'] = (pred & green & down_ctx
                         & (np.abs(lo - shf(lo, 1)) <= 0.003 * c)
                         & (pbody >= 0.3 * prng))
    p['tweezer_bear'] = (pgreen & red & up_ctx
                         & (np.abs(hi - shf(hi, 1)) <= 0.003 * c)
                         & (pbody >= 0.3 * prng))
    p['doji'] = body <= 0.1 * rng
    p['marubozu_bull'] = green & (body >= 0.9 * rng) & (lower <= 0.05 * rng) & (upper <= 0.05 * rng)
    p['marubozu_bear'] = red & (body >= 0.9 * rng) & (lower <= 0.05 * rng) & (upper <= 0.05 * rng)
    p['spinning_top'] = (body <= 0.3 * rng) & (lower >= 0.3 * rng) & (upper >= 0.3 * rng)
    return p
def pattern_stats(R, H=None):
    H = H or R['P']['PATTERN_H']
    c, n = R['c'], R['n']
    fwd = np.full(n, np.nan)
    fwd[:n - H] = c[H:] / c[:n - H] - 1
    valid = ~np.isnan(fwd)
    base_up = (fwd[valid] > 0).mean() * 100
    base_avg = fwd[valid].mean() * 100
    rows = []
    for key, name, label, bias in PAT_INFO:
        m = R['pat'][key] & valid
        k = int(m.sum())
        if k == 0:
            rows.append((name, bias, 0, np.nan, np.nan))
            continue
        f = fwd[m]
        succ = np.nan
        if bias > 0:
            succ = (f > 0).mean() * 100
        elif bias < 0:
            succ = (f < 0).mean() * 100
        rows.append((name, bias, k, succ, f.mean() * 100))
    return base_up, base_avg, rows


def backtest(R, entry, exit_, mode=None, rr=None, stop_arr=None):
    P = R['P']
    n, op, hi, lo, c = R['n'], R['op'], R['hi'], R['lo'], R['c']
    fee_buy, fee_sell = P['FEE_BUY'], P['FEE_SELL']
    trades = []
    pos = False
    stp = tgt = stp0 = tgt0 = None
    bi = 0
    buy = 1.0
    for i in range(1, n):
        entered_today = False
        if (not pos) and entry[i - 1]:
            buy_px = op[i]
            stp = tgt = None
            if mode == 'pct':
                stp = buy_px * (1 - P['STOP'])
            elif mode == 'level':
                stp = stop_arr[i - 1]
                if (not stp < buy_px) or (buy_px - stp) / buy_px > P['PB_MAX_RISK']:
                    continue
                tgt = buy_px + rr * (buy_px - stp)
            buy = buy_px * (1 + fee_buy)
            bi = i
            pos = True
            entered_today = True
            stp0, tgt0 = stp, tgt
        if pos:
            px = None
            reason = None
            # 🛠 اولویت به حد ضرر (F-05): اگر هم stop و هم target لمس شدن، stop رو در نظر بگیر
            if stp is not None and lo[i] <= stp:
                px, reason = stp, 'stop'
            elif stp is not None and op[i] <= stp: # گپ منفی
                px, reason = op[i], 'stop'
            elif tgt is not None and hi[i] >= tgt:
                px, reason = max(tgt, op[i]), 'target'
            elif exit_[i - 1] and not entered_today:
                px, reason = op[i], 'signal'
            if reason:
                trades.append((bi, i, px * (1 - fee_sell) / buy - 1, reason, stp0, tgt0))
                pos = False
    if pos:
        trades.append((bi, n - 1, c[-1] * (1 - fee_sell) / buy - 1, 'open', stp0, tgt0))
    return trades


def stats(trades):
    if not trades:
        return 0, 0, 0, 0, 0
    r = np.array([t[2] for t in trades])
    eq = np.cumprod(1 + r)
    dd = (eq / np.maximum.accumulate(eq) - 1).min()
    return len(r), (r > 0).mean() * 100, r.mean() * 100, (eq[-1] - 1) * 100, dd * 100


def nearest_zones(zones, last):
    sup = [z for z in zones if z['high'] < last]
    res = [z for z in zones if z['low'] > last]
    s = max(sup, key=lambda z: z['high']) if sup else None
    r = min(res, key=lambda z: z['low']) if res else None
    return s, r
def compute(df, cfg=None):
    P = {**DEFAULT_PARAMS}
    if cfg:
        P.update(cfg.get('params', {}) or {})
        mkt = cfg.get('market', {}) or {}
        if 'queue_threshold_pct' in mkt:
            P['QUEUE_THRESHOLD_PCT'] = mkt['queue_threshold_pct']
        if 'queue_vol_ratio_max' in mkt:
            P['QUEUE_VOL_RATIO_MAX'] = mkt['queue_vol_ratio_max']

    # ۱. فیلتر کردن دیتافریم در همان ابتدا
    df = df.dropna(subset=['Adj Open', 'Adj High', 'Adj Low', 'Adj Final'])
    df = df[(df['Adj Final'] > 0) & (df['Adj Open'] > 0) & (df['Adj High'] > 0) & (df['Adj Low'] > 0)]
    
    n = len(df)
    if n < 200:
        return None
    R = dict(P=P, df=df, n=n)

    dates = df.index
    op = df['Adj Open'].values.astype(float)
    hi = df['Adj High'].values.astype(float)
    lo = df['Adj Low'].values.astype(float)
    c = df['Adj Final'].values.astype(float)
    vol = df['Volume'].values.astype(float)
    price = df['Adj Final'].astype(float)
    R.update(dates=dates, op=op, hi=hi, lo=lo, c=c, vol=vol, price=price)

    # ۲. محاسبه اندیکاتورها روی همون دیتای فیلتر شده
    # (با استفاده از pd.Series روی قیمت‌های تمیز)
    s_price = pd.Series(c)
    ma20 = s_price.rolling(20).mean().values
    ma50 = s_price.rolling(50).mean().values
    ma200 = s_price.rolling(200).mean().values
    m20, m50, m200 = ma20, ma50, ma200
    
    delta = s_price.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    rs = gain.ewm(alpha=1/14, adjust=False).mean() / loss.ewm(alpha=1/14, adjust=False).mean()
    rv = (100 - 100 / (1 + rs)).values
    
    prev_c = np.r_[np.nan, c[:-1]]
    tr1 = hi - lo
    tr2 = np.abs(hi - prev_c)
    tr3 = np.abs(lo - prev_c)
    tr = np.maximum(tr1, np.maximum(tr2, tr3))
    s_tr = pd.Series(tr)
    atr = s_tr.rolling(14).mean().values
    atr_v = atr

    s_vol = pd.Series(vol)
    vol_ma = s_vol.rolling(20).mean().values
    
    std20 = s_price.rolling(20).std().values
    bb_up = ma20 + 2 * std20
    bb_dn = ma20 - 2 * std20
    
    ema12 = s_price.ewm(span=12, adjust=False).mean()
    ema26 = s_price.ewm(span=26, adjust=False).mean()
    macd_v = (ema12 - ema26).values
    macd_sig_v = pd.Series(macd_v).ewm(span=9, adjust=False).mean().values
    macd_hist = macd_v - macd_sig_v

        # 🛠 محاسبه استاندارد ADX (F-09)
    up_move = hi - np.roll(hi, 1)
    down_move = np.roll(lo, 1) - lo
    up_move[0] = 0
    down_move[0] = 0
    
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    
    tr_smooth = pd.Series(tr).rolling(14).mean()
    plus_di = 100 * (pd.Series(plus_dm).rolling(14).mean() / tr_smooth)
    minus_di = 100 * (pd.Series(minus_dm).rolling(14).mean() / tr_smooth)
    
    dx = 100 * np.abs(plus_di - minus_di) / (plus_di + minus_di).replace(0, np.nan)
    adx_v = dx.rolling(14).mean().values

    low14 = pd.Series(lo).rolling(14).min().values
    high14 = pd.Series(hi).rolling(14).max().values
    stoch_k_v = 100 * (c - low14) / (high14 - low14)
    stoch_d_v = pd.Series(stoch_k_v).rolling(3).mean().values

    tenkan_high = pd.Series(hi).rolling(9).max().values
    tenkan_low = pd.Series(lo).rolling(9).min().values
    tenkan = (tenkan_high + tenkan_low) / 2
    kijun_high = pd.Series(hi).rolling(26).max().values
    kijun_low = pd.Series(lo).rolling(26).min().values
    kijun = (kijun_high + kijun_low) / 2
    senkou_a = (tenkan + kijun) / 2
    senkou_b_high = pd.Series(hi).rolling(52).max().values
    senkou_b_low = pd.Series(lo).rolling(52).min().values
    senkou_b = (senkou_b_high + senkou_b_low) / 2
    kumo_a = pd.Series(senkou_a).shift(26).values
    kumo_b = pd.Series(senkou_b).shift(26).values
    
    R.update(ma20=ma20, ma50=ma50, ma200=ma200, m20=m20, m50=m50, m200=m200,
             rv=rv, vol_ma=vol_ma, atr=atr, atr_v=atr_v,
             bb_up=bb_up, bb_dn=bb_dn, macd_v=macd_v, macd_sig_v=macd_sig_v,
             macd_hist=macd_hist, adx_v=adx_v, stoch_k=stoch_k_v, stoch_d=stoch_d_v,
             tenkan=tenkan, kijun=kijun, 
             senkou_a=senkou_a, senkou_b=senkou_b,
             kumo_a=kumo_a, kumo_b=kumo_b)

    if cfg:
        pat_cfg = cfg.get('patterns', {})
        enabled_pats = set(pat_cfg.get('enabled', [k for k, _, _, _ in PAT_INFO]))
        color_overrides = pat_cfg.get('colors', {})
    else:
        enabled_pats = {k for k, _, _, _ in PAT_INFO}
        color_overrides = {}

    pat = detect_patterns(op, hi, lo, c)
    for k in list(pat.keys()):
        if k not in enabled_pats:
            pat[k] = np.zeros(n, dtype=bool)

    COLORS = {**PATTERN_COLOR, **color_overrides}
    bull_pat = np.zeros(n, dtype=bool)
    bear_pat = np.zeros(n, dtype=bool)
        # 🛠 الگوهای خنثی در امتیاز شمرده نشن (F-22)
    for key, name, label, bias in PAT_INFO:
        if key in ['doji', 'spinning_top']:
            continue
        if bias > 0:
            bull_pat |= pat[key]
        elif bias < 0:
            bear_pat |= pat[key]
    R.update(pat=pat, PAT_INFO=PAT_INFO, bull_pat=bull_pat, bear_pat=bear_pat,
             PATTERN_SPAN=PATTERN_SPAN, PATTERN_COLOR=COLORS)

    wk_up_d = np.ones(n, dtype=bool)
    wk = None
    idx = None
    weekly_ok = False
    try:
        idx, wk = weekly_frame(dates, op, hi, lo, c, vol)
        wma = wk['c'].rolling(P['WK_MA']).mean()
        wk_up_w = (wk['c'] > wma) & (wma > wma.shift(3))
        wk_end = idx.to_period('W-FRI').end_time.normalize()
        prev_flag = wk_up_w.astype(float).shift(1)
        wk_up_d = prev_flag.reindex(wk_end).values > 0.5
        weekly_ok = True
    except Exception as e:
        R['weekly_error'] = repr(e)
    R.update(wk=wk, wk_up_d=wk_up_d, weekly_ok=weekly_ok)

    last = c[-1]
    dz = find_zones(hi, lo, c, last, w=P['ZONE_PIVOT_W'], tol=P['ZONE_TOL'],
                    min_touch=P['ZONE_MIN_TOUCH'], lookback=P['ZONE_LOOKBACK'],
                    per_side=P['ZONES_PER_SIDE'], max_dist=P['ZONE_MAX_DIST'])
    for z in dz:
        z['tf'] = 'D'
        z['x0'] = z['first']
    wz = []
    if weekly_ok and len(wk) > 2 * P['WZONE_PIVOT_W'] + 2:
        wz = find_zones(wk['h'].values, wk['l'].values, wk['c'].values, last,
                        w=P['WZONE_PIVOT_W'], tol=P['WZONE_TOL'],
                        min_touch=P['ZONE_MIN_TOUCH'], lookback=P['WZONE_LOOKBACK'],
                        per_side=P['ZONES_PER_SIDE'], max_dist=P['ZONE_MAX_DIST'])
        for z in wz:
            z['tf'] = 'W'
            z['x0'] = min(n - 1, int(idx.searchsorted(wk.index[z['first']])))

    def overlap(a, b):
        return a['low'] <= b['high'] and b['low'] <= a['high']

    dz = [z for z in dz if not any(overlap(z, w_) for w_ in wz)]
    zones = wz + dz
    sup_zone, res_zone = nearest_zones(zones, last)
    R.update(zones=zones, sup_zone=sup_zone, res_zone=res_zone)

    prev_c2 = np.r_[np.nan, c[:-1]]
    pct_change = (c - prev_c2) / prev_c2 * 100
    vol_ok = ~np.isnan(vol_ma) & (vol_ma > 0)
    queue_buy = (pct_change >= P['QUEUE_THRESHOLD_PCT']) & vol_ok & \
                (vol < P['QUEUE_VOL_RATIO_MAX'] * vol_ma)
    queue_sell = (pct_change <= -P['QUEUE_THRESHOLD_PCT']) & vol_ok & \
                 (vol < P['QUEUE_VOL_RATIO_MAX'] * vol_ma)
    illiquid = vol < 1e-9
    R.update(queue_buy_flag=queue_buy, queue_sell_flag=queue_sell,
             illiquid_flag=illiquid, pct_change=pct_change)

    above = m20 > m50
    prev_above = np.r_[False, above[:-1]]
    ok50 = np.r_[False, ~np.isnan(m50[:-1])]
    cross_up = above & ~prev_above & ok50
    cross_down = ~above & prev_above & ok50

    prev_rv = np.r_[np.nan, rv[:-1]]
    rsi_up30 = (rv > 30) & (prev_rv <= 30)
    rsi_hi = rv > 70
    rsi_ok = rv < 70

    s_trend = np.where(m20 > m50, 1, np.where(m20 < m50, -1, 0))
    s_macd = np.where(macd_hist > 0, 1, np.where(macd_hist < 0, -1, 0))
    s_rsi = np.where(rv < 35, 1, np.where(rv > 70, -1, 0))
    s_bb = np.where(c < bb_dn, 1, np.where(c > bb_up, -1, 0))
    vol_hi = vol > 1.5 * vol_ma
    s_vol = np.where(vol_hi & (c > op), 1, np.where(vol_hi & (c < op), -1, 0))
    s_pat = recent(bull_pat).astype(int) - recent(bear_pat).astype(int)
    score = (s_trend + s_macd + s_rsi + s_bb + s_vol + s_pat).astype(int)
    score[:50] = 0
    prev_sc = np.r_[0, score[:-1]]
    buy_sig = (score >= P['BUY_TH']) & (prev_sc < P['BUY_TH'])
    sell_sig = (score <= P['SELL_TH']) & (prev_sc > P['SELL_TH'])

    prev_h = np.r_[np.nan, hi[:-1]]
    m50_5 = np.r_[np.full(5, np.nan), m50[:-5]]
    up_trend = (m20 > m50) & (c > m50) & (m50 > m50_5)
    near_ma = lo <= m20 * (1 + P['PB_NEAR'])
    trigger = (c > op) & ((c > prev_h) | recent(bull_pat, 2))
    
    sw = P['PB_STOP_DAYS']
    swing_lo = np.array([lo[max(0, i - sw + 1):i + 1].min() for i in range(n)])
    stop_lvl_atr = c - (2 * np.nan_to_num(atr_v))
    stop_lvl = np.where(atr_v > 0, stop_lvl_atr, swing_lo * 0.995)
    stop_lvl = np.maximum(stop_lvl, c * (1 - P['PB_MAX_RISK']))
    risk_ok = (stop_lvl < c) & ((c - stop_lvl) / c <= P['PB_MAX_RISK'])
    long_term_up = c > m200
    
    kumo_top = np.maximum(kumo_a, kumo_b)
    ichimoku_up = c > kumo_top

    e_entry = up_trend & near_ma & trigger & (rv < P['PB_RSI_MAX']) & risk_ok & long_term_up & ichimoku_up
    if P['PB_WEEKLY_FILTER']:
        e_entry = e_entry & wk_up_d
    e_exit = c < m50

    f_entry = (c > bb_up) & (vol_hi & (c > op)) & (adx_v > P['ADX_TH']) & (c > m50)
    f_exit = c < m20

    R.update(cross_up=cross_up, cross_down=cross_down, rsi_up30=rsi_up30, rsi_hi=rsi_hi,
             rsi_ok=rsi_ok, s_trend=s_trend, s_macd=s_macd, s_rsi=s_rsi, s_bb=s_bb,
             s_vol=s_vol, s_pat=s_pat, score=score, buy_sig=buy_sig, sell_sig=sell_sig,
             up_trend=up_trend, near_ma=near_ma, trigger=trigger, stop_lvl=stop_lvl,
             risk_ok=risk_ok, e_entry=e_entry, e_exit=e_exit, f_entry=f_entry, f_exit=f_exit,
             ichimoku_up=ichimoku_up)

    ALL_STRATS = {
        'A': dict(name='MA cross', entry=cross_up, exit=cross_down),
        'B': dict(name='MA cross + RSI<70', entry=cross_up & rsi_ok, exit=cross_down),
        'C': dict(name='RSI bounce 30 + stop %', entry=rsi_up30, exit=rsi_hi, mode='pct'),
        'D': dict(name='Score', entry=buy_sig, exit=sell_sig),
        'E': dict(name='Pullback in uptrend', entry=e_entry, exit=e_exit, mode='level', rr=P['PB_RR'], stop_arr=stop_lvl),
        'F': dict(name='Bollinger Breakout', entry=f_entry, exit=f_exit, mode='pct'),
    }

    if cfg:
        strat_cfg = cfg.get('strategies', {})
        enabled_strats = {k for k, v in strat_cfg.items() if v.get('enabled', True)}
    else:
        enabled_strats = set(ALL_STRATS.keys())

    STRATS = {k: v for k, v in ALL_STRATS.items() if k in enabled_strats}
    results = {k: backtest(R, v['entry'], v['exit'], v.get('mode'), v.get('rr'), v.get('stop_arr')) for k, v in STRATS.items()}
    R.update(STRATS=STRATS, results=results)

    peaks_idx = argrelextrema(hi, np.greater, order=10)[0]
    troughs_idx = argrelextrema(lo, np.less, order=10)[0]
    R['peaks'] = peaks_idx[-3:] if len(peaks_idx) > 0 else []
    R['troughs'] = troughs_idx[-3:] if len(troughs_idx) > 0 else []

    R['entry_zone'] = None
    R['exit_zone'] = None
    if e_entry[-1]:
        if sup_zone:
            R['entry_zone'] = (sup_zone['low'], sup_zone['high'])
    if e_exit[-1] or sell_sig[-1]:
        if res_zone:
            R['exit_zone'] = (res_zone['low'], res_zone['high'])

    return R
