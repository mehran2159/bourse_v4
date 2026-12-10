# -*- coding: utf-8 -*-
"""symbol_classifier.py - دسته‌بندی نماد، فقط از config"""

MONITOR_CATS = {'gold_funds', 'silver_funds', 'commodity_funds', 'index_funds'}


def get_category(symbol, config=None):
    s = str(symbol).strip()
    cats = (config or {}).get('symbol_categories', {})
    for cat_key, symbols in cats.items():
        if s in symbols:
            return cat_key
    return 'stock'


def is_monitor_only(category):
    return category in MONITOR_CATS