# -*- coding: utf-8 -*-
"""interactive_menu.py - منوی تعاملی CLI"""
import os
import sys
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))

# تبدیل pythonw به python برای دیدن خروجی در کنسول
py = sys.executable
if py.lower().endswith('pythonw.exe'):
    py = py[:-len('pythonw.exe')] + 'python.exe'


def run(cmd_list):
    """اجرای دستور به صورت لیست (برای جلوگیری از تزریق دستور و پشتیبانی از اسم‌های فارسی)"""
    print(f'\n$ {" ".join(cmd_list)}\n')
    try:
        subprocess.run(cmd_list, cwd=HERE)
    except Exception as e:
        print(f'❌ Error: {e}')


def prompt(msg, default=''):
    v = input(f'{msg} [{default}]: ').strip()
    return v or default


def menu():
    while True:
        print('\n' + '=' * 60)
        print('  📊 Iran Bourse Analysis System')
        print('=' * 60)
        print('  1) 🔍 Analyze a Stock')
        print('  2) 📈 Chart a Stock')
        print('  3) 🎯 Scan Watchlist/Market')
        print('  4) 💰 Monitor Funds')
        print('  5) 📊 Backtest Strategies')
        print('  6) ⏰ Run Daily Scheduler (Force)')
        print('  7) 🔄 Update Symbols List')
        print('  8) 📦 Build ZIP + Manual')
        print('  0) 🚪 Exit')
        c = input('\nSelect [0-8]: ').strip()

        if c == '0':
            break
        elif c == '1':
            sym = prompt('Symbol name (e.g. خودرو)')
            wc = prompt('Open chart too? (y/n)', 'n').lower()
            parts = [py, 'stock_analyzer.py']
            if sym:
                parts.append(sym)
            if wc == 'y':
                parts.append('--chart')
            run(parts)
        elif c == '2':
            sym = prompt('Symbol name (e.g. خودرو)')
            st = prompt('Strategy (A/B/C/D/E/F)', 'E').upper()
            parts = [py, 'chart_renderer.py']
            if sym:
                parts.append(sym)
            parts.append(st)
            run(parts)
        elif c == '3':
            run([py, 'stock_scanner.py'])
        elif c == '4':
            nt = prompt('Send to Telegram? (y/n)', 'n').lower()
            parts = [py, 'funds_monitor.py']
            if nt == 'y':
                parts.append('--notify')
            run(parts)
        elif c == '5':
            lim = prompt('How many symbols?', '100')
            st = prompt('Strategy', 'E').upper()
            run([py, 'market_backtester.py', '--limit', lim, '--strategy', st])
        elif c == '6':
            run([py, 'daily_scheduler.py', '--force'])
        elif c == '7':
            run([py, 'update_symbols.py'])
        elif c == '8':
            run([py, 'package_builder.py'])
        else:
            print('❌ Invalid choice')
        input('\n↵ Press Enter to continue...')


if __name__ == '__main__':
    menu()
