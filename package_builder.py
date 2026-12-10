# -*- coding: utf-8 -*-
"""package_builder.py - ساخت ZIP + راهنمای Word"""
import os
import zipfile
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))

FILES = [
    'config.json', 'requirements.txt',
    'analysis_engine.py', 'data_fetcher.py', 'signal_database.py',
    'symbol_classifier.py', 'telegram_notifier.py', 'excel_writer.py',
    'chart_renderer.py', 'stock_analyzer.py', 'stock_scanner.py',
    'funds_monitor.py', 'market_backtester.py', 'daily_scheduler.py',
    'interactive_menu.py', 'package_builder.py',
]

MANUAL_TEXT = """
راهنمای کامل سیستم تحلیل بورس ایران
===================================

فصل ۱ — کلیات پروژه
--------------------
این سیستم یک نرم‌افزار تحلیل تکنیکال و اسکنر خودکار برای بازار بورس ایران است.
کارهای اصلی:
- تحلیل سهام بر اساس اندیکاتورهای MA, RSI, MACD, Bollinger
- شناسایی ۱۵ الگوی کندل استیک
- تشخیص ناحیه‌های حمایت و مقاومت
- پیشنهاد سیگنال خرید و فروش (بدون سفارش‌گذاری)
- اسکن روزانه کل بازار و ارسال به تلگرام
- بک‌تست استراتژی‌ها

فصل ۲ — معرفی فایل‌ها
---------------------
- update_symbols.py: دریافت لیست نمادها از tsetmc (سهام و صندوق‌ها)
- data_fetcher.py: دریافت داده تاریخی مستقیم از API tsetmc
- stock_analyzer.py: تحلیل یک سهم خاص
- chart_renderer.py: نمایش چارت با ابر الگوها
- stock_scanner.py: اسکن کل بازار
- funds_monitor.py: پایش جداگانه صندوق‌ها
- market_backtester.py: بک‌تست استراتژی
- daily_scheduler.py: اجرای خودکار روزانه ۱۹:۱۵
- interactive_menu.py: منوی تعاملی
- package_builder.py: ساخت ZIP و راهنما

فصل ۳ — شروع کار
-----------------
۱. اجرای update_symbols.py برای به‌روزرسانی لیست نمادها
۲. اجرای stock_scanner.py برای اسکن بازار
۳. یا استفاده از interactive_menu.py برای منوی ساده

نکته: برای تغییر تنظیمات، فقط فایل config.json را ویرایش کنید.
"""


def build_manual():
    md_path = os.path.join(HERE, 'README.md')
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write(MANUAL_TEXT)
    print(f'✓ {md_path}')

    try:
        from docx import Document
        from docx.shared import Pt
        doc = Document()
        style = doc.styles['Normal']
        style.font.name = 'Tahoma'
        style.font.size = Pt(11)

        for line in MANUAL_TEXT.splitlines():
            if line.strip() == '':
                continue
            if line.startswith('=') or line.startswith('-'):
                continue
            if line.startswith('فصل'):
                doc.add_heading(line, level=1)
            else:
                doc.add_paragraph(line)

        docx_path = os.path.join(HERE, 'README.docx')
        doc.save(docx_path)
        print(f'✓ {docx_path}')
    except ImportError:
        print('⚠ python-docx نصب نیست — فقط README.md ساخته شد')


def build_zip():
    stamp = datetime.now().strftime('%Y%m%d_%H%M')
    zip_path = os.path.join(HERE, f'bourse_v3_{stamp}.zip')
    
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as z:
        for fname in FILES:
            full = os.path.join(HERE, fname)
            if os.path.exists(full):
                z.write(full, arcname=f'bourse_v3/{fname}')
                print(f'  + {fname}')
                
        # اضافه کردن فایل‌های داکیومنت
        for extra in ['README.md', 'README.docx']:
            full = os.path.join(HERE, extra)
            if os.path.exists(full):
                z.write(full, arcname=f'bourse_v3/{extra}')
                print(f'  + {extra}')
                
    print(f'\n✓ {zip_path}')


if __name__ == '__main__':
    print('📝 ساخت راهنما...')
    build_manual()
    print('\n📦 ساخت ZIP...')
    build_zip()
    print('\n✅ تمام.')
