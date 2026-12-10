# -*- coding: utf-8 -*-
"""daily_scheduler.py - اجرای خودکار روزانه ۱۹:۱۵"""
import os
import json
import logging
import argparse
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))


def load_config():
    with open(os.path.join(HERE, 'config.json'), encoding='utf-8') as f:
        return json.load(f)


def setup_logging(cfg):
    log_dir = cfg.get('paths', {}).get('log', 'logs')
    if not os.path.isabs(log_dir):
        log_dir = os.path.join(HERE, log_dir)
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, f'live_{datetime.now():%Y%m%d}.log')
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s | %(levelname)-7s | %(name)s | %(message)s',
        handlers=[logging.FileHandler(log_file, encoding='utf-8'),
                  logging.StreamHandler()],
    )


def is_market_day(cfg):
    live = cfg.get('live', {})
    days = live.get('market_days_weekday', [5, 6, 0, 1, 2])
    return datetime.now().weekday() in days


def run_once(cfg=None, force=False):
    cfg = cfg or load_config()
    if not force and not is_market_day(cfg):
        logging.info('روز معاملاتی نیست — skip')
        return None

    logging.info('▶ شروع اسکن روزانه')
    from stock_scanner import scan
    scan_result = scan(cfg=cfg, notify=True)
    logging.info(f'✓ اسکن: {scan_result}')

    try:
        from funds_monitor import scan_funds
        fund_result = scan_funds(cfg=cfg, notify=True)
        logging.info(f'✓ صندوق‌ها: {fund_result["monitored"]} پایش')
    except Exception as e:
        logging.warning(f'funds failed: {e}')

    return scan_result


def run_daemon(cfg):
    try:
        from apscheduler.schedulers.blocking import BlockingScheduler
    except ImportError:
        raise SystemExit('apscheduler نصب نیست. pip install apscheduler')

    live = cfg.get('live', {})
    tstr = live.get('schedule_time_local', '19:15')
    hh, mm = [int(x) for x in tstr.split(':')]
    tz = live.get('timezone', 'Asia/Tehran')

    sched = BlockingScheduler(timezone=tz)
    sched.add_job(run_once, 'cron', hour=hh, minute=mm, args=[cfg],
                  id='eod_scan', name='EOD Scan')
    logging.info(f'⏰ daemon فعال: {hh:02d}:{mm:02d} {tz}')
    logging.info('   برای خروج: Ctrl+C')
    try:
        sched.start()
    except (KeyboardInterrupt, SystemExit):
        logging.info('daemon متوقف شد')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--daemon', action='store_true')
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()
    
    cfg = load_config()
    setup_logging(cfg)
    
    if args.daemon:
        run_daemon(cfg)
    else:
        run_once(cfg, force=args.force)


if __name__ == '__main__':
    main()
