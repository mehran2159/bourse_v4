# -*- coding: utf-8 -*-
"""market_backtester.py - بک‌تست تجمیعی چند نماد"""
import os
import json
import logging
import argparse
from datetime import datetime
import numpy as np
import pandas as pd

from analysis_engine import compute, today_jalali
from data_fetcher import DataFeed
from symbol_classifier import get_category, is_monitor_only
from excel_writer import write_backtest_excel

HERE = os.path.dirname(os.path.abspath(__file__))
log = logging.getLogger('backtest')


def load_config():
    with open(os.path.join(HERE, 'config.json'), encoding='utf-8') as f:
        return json.load(f)


def get_symbols(cfg, limit):
    """خواندن لیست نمادها از فایل محلی (برای بک‌تست)"""
    all_path = os.path.join(HERE, 'data', 'all_symbols.txt')
    
    if os.path.exists(all_path):
        with open(all_path, 'r', encoding='utf-8') as f:
            syms = [line.strip() for line in f if line.strip()]
        
        # 🛠 فیلتر صحیح صندوق‌ها (F-24)
        syms = [s for s in syms if not is_monitor_only(get_category(s, cfg))]
        
        return syms[:limit] if limit else syms
    
    log.warning('all_symbols.txt not found, using watchlist')
    return cfg['scanner']['watchlist'][:limit]


def _agg(df):
    if df.empty:
        return {}
    r = df['return_pct'] / 100
    eq = (1 + r).cumprod()
    # 🛠 شارپ سالانه (F-20): فرض ۲۵۰ روز معاملاتی در سال
    ann_factor = np.sqrt(250)
    sharpe = (r.mean() / r.std()) * ann_factor if r.std() else 0
    return dict(n=len(r),
                win=round((r > 0).mean() * 100, 2),
                exp=round(r.mean() * 100, 2),
                sharpe=round(sharpe, 2),
                total=round((eq.iloc[-1] - 1) * 100, 2),
                maxdd=round(((eq / eq.cummax() - 1).min()) * 100, 2))


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s | %(message)s')
    ap = argparse.ArgumentParser()
    ap.add_argument('--limit', type=int, default=20, help='تعداد نمادها (پیش‌فرض ۲۰)')
    ap.add_argument('--strategy', default='E', choices=['A', 'B', 'C', 'D', 'E', 'F'])
    ap.add_argument('--start', default='1400-01-01')
    ap.add_argument('--split', default='1404-06-01')
    args = ap.parse_args()

    cfg = load_config()
    feed = DataFeed(cfg)
    syms = get_symbols(cfg, args.limit)

    print(f'بک‌تست روی {len(syms)} نماد | استراتژی {args.strategy} | split={args.split}')

    all_rows = []
    bh_list = []

    for i, sym in enumerate(syms, 1):
        try:
            df, meta = feed.get(sym, args.start, today_jalali())
            if df is None or len(df) < 200:
                continue
            
            try:
                R = compute(df, cfg)
            except ZeroDivisionError:
                log.warning(f'{sym}: division by zero - skip')
                continue
                
            if R is None or args.strategy not in R['results']:
                continue
                
            trades = R['results'][args.strategy]
            if not trades:
                continue
                
            dates = R['dates']
            for bi, si, ret, reason, stp, tgt in trades:
                entry_date = str(dates[bi])[:10]
                all_rows.append(dict(
                    symbol=sym, entry_date=entry_date,
                    exit_date=str(dates[si])[:10],
                    return_pct=ret * 100, reason=reason,
                    is_test=(entry_date > args.split),
                ))
            bh = (R['c'][-1] * (1 - R['P']['FEE_SELL']) / (R['op'][50] * (1 + R['P']['FEE_BUY'])) - 1) * 100
            bh_list.append(bh)
            log.info(f'[{i}/{len(syms)}] {sym}: {len(trades)} trades')
        except Exception as e:
            log.warning(f'{sym}: {e}')

    if not all_rows:
        print('\n❌ هیچ معامله‌ای یافت نشد')
        return

    df = pd.DataFrame(all_rows)

    for label, sub in [('همه', df), ('Train', df[~df['is_test']]),
                       ('Test (OOS)', df[df['is_test']])]:
        a = _agg(sub)
        print(f'\n--- {label} ({len(sub)} معامله) ---')
        if a:
            print(f'  Win%={a["win"]:.1f}  Exp={a["exp"]:+.2f}%  Sharpe={a["sharpe"]:.2f}  '
                  f'Total={a["total"]:+.1f}%  MaxDD={a["maxdd"]:.1f}%')

    if bh_list:
        print(f'\nB&H میانگین: {np.mean(bh_list):+.1f}%')

    per_sym = df.groupby('symbol').agg(
        n=('return_pct', 'count'),
        win=('return_pct', lambda x: (x > 0).mean() * 100),
        avg=('return_pct', 'mean'),
        total=('return_pct', lambda x: (np.prod(1 + x / 100) - 1) * 100),
    ).round(2).reset_index()

    summary = {'all': _agg(df),
               'train': _agg(df[~df['is_test']]),
               'test': _agg(df[df['is_test']])}

    try:
        excel_dir = cfg.get('paths', {}).get('excel', 'reports')
        if not os.path.isabs(excel_dir):
            excel_dir = os.path.join(HERE, excel_dir)
        xlsx = os.path.join(excel_dir, f'backtest_{args.strategy}_{datetime.now():%Y%m%d}.xlsx')
        write_backtest_excel(xlsx, summary, per_sym, df)
        print(f'\n📊 Excel: {xlsx}')
    except Exception as e:
        log.warning(f'excel: {e}')

    csv_path = os.path.join(HERE, f'backtest_{args.strategy}_result.csv')
    df.to_csv(csv_path, index=False, encoding='utf-8-sig')
    print(f'📁 CSV: {csv_path}')


if __name__ == '__main__':
    main()
