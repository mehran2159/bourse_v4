 # -*- coding: utf-8 -*-
"""excel_writer.py - تولید Excel با فرمت"""
import os
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

ACTION_FA = {'entry': 'ورود', 'exit': 'خروج', 'watch': 'در انتظار'}
ACTION_COLOR = {'entry': 'C6EFCE', 'exit': 'FFC7CE', 'watch': 'FFEB9C'}


def _style_header(ws, row_num=1):
    for c in ws[row_num]:
        c.font = Font(bold=True, color='FFFFFF')
        c.fill = PatternFill('solid', fgColor='4472C4')
        c.alignment = Alignment(horizontal='center', vertical='center')


def write_signals_excel(path, signals, analyzed_rows, latest_date):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    wb = Workbook()

    ws = wb.active
    ws.title = 'سیگنال‌ها'
    ws.append(['نماد', 'استراتژی', 'اکشن', 'قیمت', 'حد ضرر', 'هدف',
               'امتیاز', 'هشدارها'])
    _style_header(ws)
    for s in signals:
        ws.append([s['symbol'], s['strategy'],
                   ACTION_FA.get(s['action'], s['action']),
                   s.get('price'), s.get('stop'), s.get('target'),
                   s.get('score'), ', '.join(s.get('flags') or [])])
        fill = PatternFill('solid', fgColor=ACTION_COLOR.get(s['action'], 'FFFFFF'))
        for c in ws[ws.max_row]:
            c.fill = fill
    for col, w in zip('ABCDEFGH', [14, 10, 12, 12, 12, 12, 10, 40]):
        ws.column_dimensions[col].width = w

    ws2 = wb.create_sheet('همه سهام')
    ws2.append(['نماد', 'تاریخ', 'قیمت', 'امتیاز', 'RSI', 'MA20%', 'MA50%',
                'ریسک%', 'stop', 'هدف', 'هفتگی', 'میانگین ارزش(B)'])
    _style_header(ws2)
    for r in analyzed_rows:
        ws2.append([r['symbol'], r['last_date'], r['close'], r['score'], r['rsi'],
                    r.get('dist_ma20', 0), r.get('dist_ma50', 0),
                    r.get('risk', 0), r.get('stop'), r.get('target'),
                    'UP' if r.get('weekly_up') else '-',
                    r.get('avg_value_b', 0)])
    for col, w in zip('ABCDEFGHIJKL', [14, 12, 10, 8, 6, 10, 10, 10, 10, 10, 8, 14]):
        ws2.column_dimensions[col].width = w

    ws3 = wb.create_sheet('اطلاعات')
    ws3['A1'] = 'تاریخ اسکن:'
    ws3['B1'] = latest_date
    ws3['A2'] = 'تعداد سیگنال:'
    ws3['B2'] = len(signals)
    ws3['A3'] = 'تعداد تحلیل‌شده:'
    ws3['B3'] = len(analyzed_rows)
    for c in ws3['A']:
        c.font = Font(bold=True)

    wb.save(path)
    return path


def write_backtest_excel(path, summary, per_symbol_df, trades_df):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    wb = Workbook()

    ws = wb.active
    ws.title = 'خلاصه'
    ws.append(['معیار', 'همه', 'Train', 'Test (OOS)'])
    _style_header(ws)
    for label, key in [('تعداد معاملات', 'n'),
                       ('Win%', 'win'),
                       ('Expectancy%', 'exp'),
                       ('Sharpe', 'sharpe'),
                       ('کل بازده%', 'total'),
                       ('MaxDD%', 'maxdd')]:
        row = [label]
        for split in ['all', 'train', 'test']:
            row.append(summary.get(split, {}).get(key, '-'))
        ws.append(row)
    ws.column_dimensions['A'].width = 20
    for col in ['B', 'C', 'D']:
        ws.column_dimensions[col].width = 15

    ws2 = wb.create_sheet('آمار هر نماد')
    if not per_symbol_df.empty:
        cols = list(per_symbol_df.columns)
        ws2.append(cols)
        _style_header(ws2)
        for _, row in per_symbol_df.iterrows():
            ws2.append([row[c] for c in cols])
        for i in range(len(cols)):
            ws2.column_dimensions[chr(65+i)].width = 14

    ws3 = wb.create_sheet('همه معاملات')
    if not trades_df.empty:
        cols = list(trades_df.columns)
        ws3.append(cols)
        _style_header(ws3)
        for _, row in trades_df.iterrows():
            ws3.append([row[c] for c in cols])
        for i in range(len(cols)):
            ws3.column_dimensions[chr(65+i)].width = 14

    wb.save(path)
    return path


def write_funds_excel(path, rows_by_cat, breadth, date_str):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    wb = Workbook()
    cat_fa = {'gold_funds': 'طلا', 'silver_funds': 'نقره',
              'commodity_funds': 'کالا', 'index_funds': 'شاخصی'}

    ws = wb.active
    ws.title = 'پایش صندوق‌ها'
    ws.append(['دسته', 'نماد', 'قیمت', 'RSI', 'MA20%', 'MA50%',
               'فاصله حمایت%', 'فاصله مقاومت%', 'هشدارها'])
    _style_header(ws)
    for cat, rows in rows_by_cat.items():
        for r in rows:
            alerts = ' | '.join(r['alerts']) if r['alerts'] else '-'
            ws.append([cat_fa.get(cat, cat), r['symbol'], r['close'], r['rsi'],
                       r['dist_ma20'], r['dist_ma50'],
                       r['dist_sup'] if r['dist_sup'] is not None else '-',
                       r['dist_res'] if r['dist_res'] is not None else '-',
                       alerts])
    for col, w in zip('ABCDEFGHI', [10, 14, 10, 6, 10, 10, 14, 14, 40]):
        ws.column_dimensions[col].width = w

    ws2 = wb.create_sheet('قدرت بخش')
    ws2.append(['دسته', 'درصد بالای MA20', 'میانگین RSI', 'تعداد', 'جهت'])
    _style_header(ws2)
    for cat, b in breadth.items():
        ws2.append([cat_fa.get(cat, cat), b['pct_above_ma20'],
                    b['avg_rsi'], b['n'], b['direction']])
    ws2.column_dimensions['A'].width = 12
    for col in 'BCDE':
        ws2.column_dimensions[col].width = 16

    wb.save(path)
    return path