# -*- coding: utf-8 -*-
"""stock_scanner.py - اسکن سهام و صندوق‌ها"""
import os
import json
import time
import logging

from analysis_engine import compute, today_jalali
from data_fetcher import DataFeed
from signal_database import Storage
from excel_writer import write_signals_excel

HERE = os.path.dirname(os.path.abspath(__file__))
log = logging.getLogger('scanner')


def load_config():
    with open(os.path.join(HERE, 'config.json'), encoding='utf-8') as f:
        return json.load(f)


def get_all_symbols(cfg):
    """خواندن لیست نمادها از فایل محلی"""
    source = cfg.get('scanner', {}).get('source', 'LIST')
    
    if source == 'ALL':
        file_name = 'data/all_symbols.txt'
    elif source == 'STOCKS':
        file_name = 'data/stocks_symbols.txt'
    elif source == 'FUNDS':
        file_name = 'data/funds_symbols.txt'
    else:
        return list(cfg.get('scanner', {}).get('watchlist', []))
    
    file_path = os.path.join(HERE, file_name)
    
    if os.path.exists(file_path):
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                symbols = [line.strip() for line in f if line.strip()]
            
            if symbols:
                log.info(f"Loaded {len(symbols)} symbols from {file_name}")
                return symbols
        except Exception as e:
            log.warning(f'Failed to read {file_name}: {e}')
    
    log.warning(f"{file_name} not found, using watchlist")
    return list(cfg.get('scanner', {}).get('watchlist', []))


def extract_signals(symbol, R, cfg):
    P = R['P']
    signals = []
    flags = []
    if R['queue_buy_flag'][-1]:
        flags.append('⚠️ صف خرید احتمالی')
    if R['queue_sell_flag'][-1]:
        flags.append('⚠️ صف فروش احتمالی')
    if R['illiquid_flag'][-1]:
        return signals
    c = float(R['c'][-1])
    score = int(R['score'][-1])

    # 🛠 اعمال پرچم‌های فعال بودن استراتژی‌ها (F-06)
    strategies_cfg = cfg.get('strategies', {}) if cfg else {}
    e_enabled = strategies_cfg.get('E', {}).get('enabled', True)
    d_enabled = strategies_cfg.get('D', {}).get('enabled', True)
    f_enabled = strategies_cfg.get('F', {}).get('enabled', True)

    if e_enabled and R['e_entry'][-1]:
        stop = float(R['stop_lvl'][-1])
        target = c + P['PB_RR'] * (c - stop)
        signals.append(dict(symbol=symbol, strategy='E', action='entry',
                            price=c, stop=stop, target=target, score=score, flags=list(flags)))
    if e_enabled and R['e_exit'][-1]:
        signals.append(dict(symbol=symbol, strategy='E', action='exit',
                            price=c, score=score, flags=list(flags)))
    if e_enabled and (R['up_trend'][-1] and R['near_ma'][-1] and R['rv'][-1] < P['PB_RSI_MAX']
            and R['risk_ok'][-1] and not R['trigger'][-1]
            and (R['wk_up_d'][-1] or not P['PB_WEEKLY_FILTER'])):
        signals.append(dict(symbol=symbol, strategy='E', action='watch',
                            price=c, score=score, flags=list(flags)))
    if d_enabled and R['buy_sig'][-1]:
        signals.append(dict(symbol=symbol, strategy='D', action='entry',
                            price=c, score=score, flags=list(flags)))
    if d_enabled and R['sell_sig'][-1]:
        signals.append(dict(symbol=symbol, strategy='D', action='exit',
                            price=c, score=score, flags=list(flags)))
    if f_enabled and R.get('f_entry') is not None and R['f_entry'][-1]:
        stop = c * (1 - P['STOP'])
        target = c + P['PB_RR'] * (c - stop)
        signals.append(dict(symbol=symbol, strategy='F', action='entry',
                            price=c, stop=stop, target=target, score=score, flags=list(flags)))
    if f_enabled and R.get('f_exit') is not None and R['f_exit'][-1]:
        signals.append(dict(symbol=symbol, strategy='F', action='exit',
                            price=c, score=score, flags=list(flags)))
    return signals


def scan(cfg=None, notify=False):
    cfg = cfg or load_config()
    feed = DataFeed(cfg)
    db = Storage(cfg)

    scfg = cfg.get('scanner', {})
    source = scfg.get('source', 'LIST')
    all_limit = int(scfg.get('all_limit', 0))
    sleep_s = float(scfg.get('sleep_between_symbols_seconds', 0.5))
    save_excel = bool(scfg.get('save_excel', True))

    # 🛠 حداقل داده (F-08): ۲۵۰ روز
    min_days = int(cfg.get('market', {}).get('min_days_of_data', 250))

    if source == 'ALL':
        symbols = get_all_symbols(cfg)
        if all_limit:
            symbols = symbols[:all_limit]
    else:
        symbols = list(dict.fromkeys(scfg.get('watchlist', [])))

    log.info(f'scanning {len(symbols)} symbols ({source})')

    analyzed, skipped, failed = [], [], []
    all_signals = []
    start = cfg.get('market', {}).get('start_date', '1400-01-01')

    for k, sym in enumerate(symbols, 1):
        try:
            df, meta = feed.get(sym, start, today_jalali())
            if df is None or len(df) < min_days:
                skipped.append((sym, 'not enough data'))
                time.sleep(sleep_s)
                continue

            # 🛠 فیلتر نقدشوندگی (F-15)
            min_val_b = float(cfg.get('market', {}).get('min_avg_value_billion_rial', 0))
            if min_val_b > 0 and 'Value' in df.columns:
                avg_val = df['Value'].tail(20).mean() / 1e9
                if avg_val < min_val_b:
                    skipped.append((sym, 'low liquidity'))
                    log.info(f'[{k}/{len(symbols)}] {sym}: low liquidity - skip')
                    time.sleep(sleep_s)
                    continue

            try:
                R = compute(df, cfg)
            except ZeroDivisionError:
                failed.append((sym, 'division by zero'))
                time.sleep(sleep_s)
                continue
                
            if R is None:
                skipped.append((sym, 'compute failed'))
                time.sleep(sleep_s)
                continue
                
            analyzed.append((sym, R))
            sigs = extract_signals(sym, R, cfg)
            for s in sigs:
                signal_date = str(R['dates'][-1])[:10]
                if db.add_signal(symbol=sym, strategy=s['strategy'],
                                 signal_date=signal_date, action=s['action'],
                                 price=s.get('price'), stop=s.get('stop'),
                                 target=s.get('target'), score=s.get('score'),
                                 meta={'flags': s.get('flags', [])}):
                    all_signals.append(s)
            log.info(f'[{k}/{len(symbols)}] {sym}: {len(sigs)} sig')
        except Exception as e:
            failed.append((sym, repr(e)[:80]))
            log.warning(f'[{k}/{len(symbols)}] {sym} failed: {e}')
        time.sleep(sleep_s)

    if not analyzed:
        log.warning('هیچ سهمی تحلیل نشد')
        return dict(total=len(symbols), analyzed=0, signals=[])

    latest_date = max(str(R['dates'][-1])[:10] for _, R in analyzed)

    analyzed_rows = []
    for sym, R in analyzed:
        avg_value_b = 0.0
        if 'Value' in R['df'].columns:
            avg_value_b = float(R['df']['Value'].tail(20).mean()) / 1e9
            
        analyzed_rows.append(dict(
            symbol=sym, last_date=str(R['dates'][-1])[:10],
            close=float(R['c'][-1]), score=int(R['score'][-1]),
            rsi=float(R['rv'][-1]),
            dist_ma20=float((R['c'][-1] / R['m20'][-1] - 1) * 100) if R['m20'][-1] else 0,
            dist_ma50=float((R['c'][-1] / R['m50'][-1] - 1) * 100) if R['m50'][-1] else 0,
            risk=float((R['c'][-1] - R['stop_lvl'][-1]) / R['c'][-1] * 100),
            stop=float(R['stop_lvl'][-1]),
            target=float(R['c'][-1] + R['P']['PB_RR'] * (R['c'][-1] - R['stop_lvl'][-1])),
            weekly_up=bool(R['wk_up_d'][-1]),
            avg_value_b=avg_value_b,
        ))

    # Excel
    if save_excel:
        excel_dir = cfg.get('paths', {}).get('excel', 'reports')
        if not os.path.isabs(excel_dir):
            excel_dir = os.path.join(HERE, excel_dir)
        xlsx = os.path.join(excel_dir, f'signals_{latest_date}.xlsx')
        try:
            write_signals_excel(xlsx, all_signals, analyzed_rows, latest_date)
            log.info(f'Excel: {xlsx}')
        except Exception as e:
            log.warning(f'excel failed: {e}')

    # signals.txt
    txt_path = os.path.join(HERE, f'signals_{latest_date}.txt')
    with open(txt_path, 'w', encoding='utf-8') as f:
        f.write(f'# سیگنال‌های {latest_date}\n\n')
        for s in all_signals:
            f.write(f"python chart_renderer.py {s['symbol']} {s['strategy']}   # {s['action']}\n")
        f.write('\n# دستور تحلیل کامل:\n')
        for s in all_signals:
            f.write(f"python stock_analyzer.py {s['symbol']} --chart\n")
    log.info(f'txt: {txt_path}')

    return dict(total=len(symbols), analyzed=len(analyzed),
                new_signals=len(all_signals), latest_date=latest_date,
                signals=all_signals)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s')
    scan(notify=True)
