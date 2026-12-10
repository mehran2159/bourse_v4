# -*- coding: utf-8 -*-
"""
stock_analyzer.py - تحلیل کامل یک سهم
اجرا:
    python stock_analyzer.py              # از default_symbol در config
    python stock_analyzer.py خودرو
    python stock_analyzer.py خودرو --chart
"""
import os
import json
import argparse
import subprocess
import sys
import numpy as np

from analysis_engine import (compute, today_jalali, stats, pattern_stats)
from data_fetcher import DataFeed

HERE = os.path.dirname(os.path.abspath(__file__))


def load_config():
    with open(os.path.join(HERE, 'config.json'), encoding='utf-8') as f:
        return json.load(f)


def fmt_pct(x, sign=True):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return '-'
    return f'{x:+.1f}%' if sign else f'{x:.1f}%'


def header(txt):
    print('\n' + '═' * 62)
    print(f'  {txt}')
    print('═' * 62)


def analyze(symbol, cfg, open_chart=False, strategy='E'):
    market = cfg.get('market', {})
    start = market.get('start_date', '1400-01-01')

    print(f'⏳ دریافت داده‌ی {symbol} ...')
    feed = DataFeed(cfg)
    try:
        df, meta = feed.get(symbol, start, today_jalali())
    except Exception as e:
        raise SystemExit(f'❌ خطا در دریافت داده: {e}')

    if df is None or len(df) == 0:
        raise SystemExit(f'❌ دیتایی برای {symbol} پیدا نشد')

    R = compute(df, cfg)
    if R is None:
        raise SystemExit(f'❌ داده برای تحلیل کافی نیست ({len(df)} روز)')

    P = R['P']
    n = R['n']
    c = R['c']
    dates = R['dates']
    last = c[-1]

    cached_mark = '📦 (از کش)' if meta.get('cached') else '🌐 (تازه)'
    stale_mark = ' ⚠️ STALE' if meta.get('stale') else ''

    header(f'{symbol}  |  {dates[0]} → {dates[-1]}  |  {n} روز  {cached_mark}{stale_mark}')
    print(f'  آخرین قیمت: {last:.0f}')
    print(f'  تغییر آخرین روز: {fmt_pct(R["pct_change"][-1])}')

    warnings = []
    if R['queue_buy_flag'][-1]:
        warnings.append('⚠️ صف خرید احتمالی')
    if R['queue_sell_flag'][-1]:
        warnings.append('⚠️ صف فروش احتمالی')
    if R['illiquid_flag'][-1]:
        warnings.append('⚠️ بدون معامله')
    if meta.get('stale'):
        warnings.append('⚠️ دیتای تازه دریافت نشد، از کش قدیمی استفاده شد')
    for w in warnings:
        print(f'  {w}')

    header('📊 عملکرد استراتژی‌ها (روی همین سهم)')
    print(f'  {"":<28}{"معاملات":>8}{"برد%":>7}{"میانگین%":>10}{"کل%":>10}{"MaxDD%":>9}')
    for k, v in R['STRATS'].items():
        nt, wr, av, tot, dd = stats(R['results'][k])
        marker = ' ←' if k == strategy else ''
        print(f'  {k + ": " + v["name"]:<28}{nt:>8}{wr:>7.0f}{av:>10.1f}{tot:>10.1f}{dd:>9.1f}{marker}')

    bh = (c[-1] * (1 - P['FEE_SELL']) / (R['op'][50] * (1 + P['FEE_BUY'])) - 1) * 100
    print(f'  {"Buy & Hold (از روز ۵۰)":<28}{"":>8}{"":>7}{"":>10}{bh:>10.1f}')

    header('🎯 امتیاز (استراتژی D)')
    score = int(R['score'][-1])
    if score >= P['BUY_TH']:
        zone_txt = '🟢 خرید'
    elif score <= P['SELL_TH']:
        zone_txt = '🔴 فروش'
    else:
        zone_txt = '⚪️ خنثی'
    print(f'  امتیاز: {score:+d}  →  {zone_txt}')
    names = ['روند (MA20/MA50)', 'MACD', 'RSI', 'بولینگر', 'حجم+کندل', 'الگوی کندلی']
    comps = [R['s_trend'], R['s_macd'], R['s_rsi'], R['s_bb'], R['s_vol'], R['s_pat']]
    for nm, cp in zip(names, comps):
        bar = '█' * abs(int(cp[-1])) + ('▲' if cp[-1] > 0 else '▼' if cp[-1] < 0 else '·')
        print(f'  {nm:<20}{cp[-1]:+d}  {bar}')

    header('🎯 وضعیت استراتژی E (Pullback)')
    checks = [
        ('روند صعودی', bool(R['up_trend'][-1])),
        (f'پولبک به {P["PB_NEAR"]*100:.0f}% بالای MA20', bool(R['near_ma'][-1])),
        ('ماشه', bool(R['trigger'][-1])),
        (f'RSI < {P["PB_RSI_MAX"]}', R['rv'][-1] < P['PB_RSI_MAX']),
        (f'ریسک <= {P["PB_MAX_RISK"]*100:.0f}%', bool(R['risk_ok'][-1])),
        ('روند هفتگی', bool(R['wk_up_d'][-1]) if P['PB_WEEKLY_FILTER'] else True),
    ]
    for txt, ok in checks:
        print(f'  [{"✓" if ok else " "}] {txt}')

    if R['e_entry'][-1]:
        st = R['stop_lvl'][-1]
        tg = last + P['PB_RR'] * (last - st)
        print(f'\n  🟢 سیگنال ورود (E)')
        print(f'     ورود: {last:.0f} | stop: {st:.0f} ({(st/last-1)*100:+.1f}%) | هدف: {tg:.0f} ({(tg/last-1)*100:+.1f}%)')
    else:
        print('\n  ⚪️ سیگنال E امروز فعال نیست')

    header('📐 ناحیه‌های حمایت/مقاومت')
    for z in sorted(R['zones'], key=lambda q: -q['high']):
        flip = '↻' if z.get('role_flipped') else ' '
        delta = (z['high'] + z['low']) / 2 / last * 100 - 100
        print(f'  {z["tf"]} {flip} {z["kind"]:<10} {z["low"]:.0f}-{z["high"]:.0f} '
              f'x{z["touches"]} power={z.get("strength",0):.1f} ({delta:+.1f}%)')

    header(f'🕯 الگوهای شمعی اخیر')
    events = []
    for key, nm, label, bias in R['PAT_INFO']:
        if bias == 0:
            continue
        for i in np.where(R['pat'][key])[0]:
            events.append((int(i), nm, bias))
    events.sort()
    for i, nm, bias in events[-10:]:
        arrow = '🟢' if bias > 0 else '🔴'
        print(f'  {dates[i]}  {arrow} {nm}')

    header(f'📈 آمار الگوها روی {symbol}')
    base_up, base_avg, prows = pattern_stats(R)
    print(f'  پایه: {base_up:.0f}% صعودی، میانگین {base_avg:+.1f}%')
    for nm, bias, k, succ, avg in prows:
        if k == 0:
            continue
        s_txt = '-' if np.isnan(succ) else f'{succ:.0f}'
        a_txt = '-' if np.isnan(avg) else f'{avg:+.1f}'
        print(f'  {nm:<24}{k:>6}{s_txt:>10}{a_txt:>10}')

    header('📌 خلاصه')
    if R['e_entry'][-1]:
        st = R['stop_lvl'][-1]
        tg = last + P['PB_RR'] * (last - st)
        print(f'  🟢 سیگنال E: ورود {last:.0f} | stop {st:.0f} | هدف {tg:.0f}')
    if R['buy_sig'][-1]:
        print(f'  🟢 سیگنال D (امتیاز {score:+d})')
    if R['sell_sig'][-1]:
        print(f'  🔴 سیگنال فروش D')
    if R['e_exit'][-1]:
        print(f'  🔴 خروج E (زیر MA50)')
    if not (R['e_entry'][-1] or R['buy_sig'][-1] or R['sell_sig'][-1] or R['e_exit'][-1]):
        print('  ⚪️ سیگنال فعالی نیست')

    if open_chart:
        chart_path = os.path.join(HERE, 'chart_renderer.py')
        subprocess.Popen([sys.executable, chart_path, symbol, strategy], cwd=HERE)


def main():
    cfg = load_config()
    default_sym = cfg.get('default_symbol', '')
    ap = argparse.ArgumentParser()
    ap.add_argument('symbol', nargs='?', default=default_sym)
    ap.add_argument('--chart', action='store_true')
    ap.add_argument('--strategy', default='E')
    args = ap.parse_args()
    if not args.symbol:
        raise SystemExit('❌ نام نماد را وارد کنید یا در config.json مقدار default_symbol بگذارید')
    analyze(args.symbol, cfg, open_chart=args.chart, strategy=args.strategy)


if __name__ == '__main__':
    main()