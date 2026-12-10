# -*- coding: utf-8 -*-
"""
funds_monitor.py - پایش صندوق‌های کالا (بدون سیگنال خرید/فروش)
"""
import os
import json
import logging
import argparse
import numpy as np

from analysis_engine import compute, today_jalali
from data_fetcher import DataFeed
from excel_writer import write_funds_excel

HERE = os.path.dirname(os.path.abspath(__file__))
log = logging.getLogger('funds')

FUND_CATS = ['gold_funds', 'silver_funds', 'commodity_funds', 'index_funds']
CAT_FA = {'gold_funds': '🥇 طلا', 'silver_funds': '🥈 نقره',
          'commodity_funds': '📦 کالا', 'index_funds': '📊 شاخصی'}


def load_config():
    with open(os.path.join(HERE, 'config.json'), encoding='utf-8') as f:
        return json.load(f)


def monitor_one(symbol, R):
    c = float(R['c'][-1])
    rsi = float(R['rv'][-1])
    ma20 = float(R['m20'][-1]) if not np.isnan(R['m20'][-1]) else c
    ma50 = float(R['m50'][-1]) if not np.isnan(R['m50'][-1]) else c
    dist_ma20 = (c / ma20 - 1) * 100
    dist_ma50 = (c / ma50 - 1) * 100
    sup = R['sup_zone']
    res = R['res_zone']
    dist_sup = (c / sup['high'] - 1) * 100 if sup else None
    dist_res = (res['low'] / c - 1) * 100 if res else None
    
    alerts = []
    if rsi < 35 and dist_sup is not None and dist_sup < 2:
        alerts.append('🟢 احتمال بازگشت صعودی')
    if rsi > 65 and dist_res is not None and dist_res < 2:
        alerts.append('🔴 احتمال بازگشت نزولی')
    if dist_ma20 > 5:
        alerts.append(f'⚠️ کشش صعودی ({dist_ma20:+.1f}%)')
    if dist_ma20 < -5:
        alerts.append(f'⚠️ کشش نزولی ({dist_ma20:+.1f}%)')
    if R['illiquid_flag'][-1]:
        alerts.append('⚠️ بدون معامله')
    if R['queue_buy_flag'][-1]:
        alerts.append('⚠️ صف خرید احتمالی')
    if R['queue_sell_flag'][-1]:
        alerts.append('⚠️ صف فروش احتمالی')
        
    return dict(symbol=symbol, close=c, rsi=rsi,
                dist_ma20=dist_ma20, dist_ma50=dist_ma50,
                dist_sup=dist_sup, dist_res=dist_res, alerts=alerts)


def compute_breadth(rows_by_cat):
    out = {}
    for cat, rows in rows_by_cat.items():
        if not rows:
            continue
        above = sum(1 for r in rows if r['dist_ma20'] > 0)
        pct = above / len(rows) * 100
        avg_rsi = float(np.mean([r['rsi'] for r in rows]))
        if pct >= 70:
            d = 'قوی صعودی'
        elif pct >= 55:
            d = 'صعودی ملایم'
        elif pct <= 30:
            d = 'نزولی'
        else:
            d = 'خنثی'
        out[cat] = dict(pct_above_ma20=pct, avg_rsi=avg_rsi, n=len(rows), direction=d)
    return out


def scan_funds(cfg=None, notify=False):
    cfg = cfg or load_config()
    feed = DataFeed(cfg)
    cats_cfg = cfg.get('symbol_categories', {})
    
    all_funds = []
    for key in FUND_CATS:
        for sym in cats_cfg.get(key, []):
            all_funds.append((sym, key))
    all_funds = list(dict.fromkeys(all_funds))

    if not all_funds:
        log.warning('هیچ صندوقی تعریف نشده')
        return dict(rows_by_cat={}, breadth={}, monitored=0)

    start = cfg.get('market', {}).get('start_date', '1400-01-01')
    min_days = int(cfg.get('market', {}).get('min_days_of_data', 200))

    rows_by_cat = {}
    for sym, cat in all_funds:
        try:
            df, meta = feed.get(sym, start, today_jalali())
            if df is None or len(df) < min_days:
                continue
            try:
                R = compute(df, cfg)
            except ZeroDivisionError:
                log.warning(f'{sym}: دیتا مشکل داره (division by zero) - skip')
                continue
            
            if R is None:
                continue
            row = monitor_one(sym, R)
            row['category'] = cat
            rows_by_cat.setdefault(cat, []).append(row)
        except Exception as e:
            log.warning(f'{sym}: {e}')

    breadth = compute_breadth(rows_by_cat)

    print('\n' + '═' * 68)
    print('  💰 صندوق‌های کالا — پایش (بدون سیگنال خرید/فروش)')
    print('═' * 68)

    for cat in FUND_CATS:
        rows = rows_by_cat.get(cat, [])
        if not rows:
            continue
        b = breadth.get(cat, {})
        print(f'\n{CAT_FA[cat]} — {len(rows)} صندوق  |  '
              f'قدرت بخش: {b.get("pct_above_ma20",0):.0f}% بالای MA20 ({b.get("direction","-")})  |  '
              f'میانگین RSI: {b.get("avg_rsi",0):.0f}')
        for r in sorted(rows, key=lambda x: -x['rsi']):
            alerts = ' | '.join(r['alerts']) if r['alerts'] else '-'
            print(f'  {r["symbol"]:<12} {r["close"]:>7.0f} RSI={r["rsi"]:>3.0f} '
                  f'MA20={r["dist_ma20"]:+5.1f}%  {alerts}')

    # Excel
    try:
        excel_dir = cfg.get('paths', {}).get('excel', 'reports')
        if not os.path.isabs(excel_dir):
            excel_dir = os.path.join(HERE, excel_dir)
        xlsx = os.path.join(excel_dir, f'funds_{today_jalali()}.xlsx')
        write_funds_excel(xlsx, rows_by_cat, breadth, today_jalali())
        print(f'\n📊 Excel: {xlsx}')
    except Exception as e:
        log.warning(f'excel: {e}')

    # تلگرام
    if notify:
        try:
            from telegram_notifier import TelegramNotifier
            n = TelegramNotifier(cfg)
            if n.enabled:
                lines = ['💰 *صندوق‌های کالا*', '']
                for cat in FUND_CATS:
                    rows = rows_by_cat.get(cat, [])
                    if not rows:
                        continue
                    b = breadth.get(cat, {})
                    lines.append(f'*{CAT_FA[cat]}* — بخش {b.get("pct_above_ma20",0):.0f}% '
                                 f'({b.get("direction","-")})')
                    for r in rows:
                        if r['alerts']:
                            lines.append(f"• `{r['symbol']}` RSI {r['rsi']:.0f} — "
                                         f"{', '.join(r['alerts'])}")
                    lines.append('')
                n.send('\n'.join(lines))
        except Exception as e:
            log.error(f'telegram: {e}')

    return dict(rows_by_cat=rows_by_cat, breadth=breadth,
                monitored=sum(len(v) for v in rows_by_cat.values()))


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s')
    ap = argparse.ArgumentParser()
    ap.add_argument('--notify', action='store_true')
    args = ap.parse_args()
    scan_funds(notify=args.notify)
