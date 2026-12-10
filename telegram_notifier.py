 # -*- coding: utf-8 -*-
"""telegram_notifier.py - ارسال متن و عکس به تلگرام"""
import time
import requests


class TelegramNotifier:
    def __init__(self, config):
        tg = config.get('telegram', {}) or {}
        self.token = (tg.get('bot_token') or '').strip()
        self.chat_id = (tg.get('chat_id') or '').strip()
        self.enabled = bool(self.token and self.chat_id)

    def send(self, text, parse_mode='Markdown'):
        if not self.enabled:
            print('[notifier] telegram not configured — skipped')
            return False
        url = f'https://api.telegram.org/bot{self.token}/sendMessage'
        payload = {'chat_id': self.chat_id, 'text': text,
                   'parse_mode': parse_mode, 'disable_web_page_preview': True}
        for attempt in range(3):
            try:
                r = requests.post(url, data=payload, timeout=15)
                if r.status_code == 200 and r.json().get('ok'):
                    return True
            except Exception as e:
                print(f'[notifier] attempt {attempt+1} failed: {e}')
            time.sleep(2 + attempt * 2)
        return False

    def send_photo(self, path, caption=''):
        if not self.enabled:
            return False
        url = f'https://api.telegram.org/bot{self.token}/sendPhoto'
        try:
            with open(path, 'rb') as f:
                r = requests.post(url, data={'chat_id': self.chat_id, 'caption': caption},
                                  files={'photo': f}, timeout=30)
            return r.status_code == 200
        except Exception as e:
            print(f'[notifier] photo failed: {e}')
            return False

    def send_signal_batch(self, signals, header=None):
        if not signals:
            return False
        entries = [s for s in signals if s['action'] == 'entry']
        exits = [s for s in signals if s['action'] == 'exit']
        watches = [s for s in signals if s['action'] == 'watch']

        lines = [header or '📊 *سیگنال‌های فردا*', '']

        def fmt(s):
            line = f"• `{s['symbol']}` — {s.get('strategy','-')}"
            if s.get('price'):
                line += f"\n   ورود: {s['price']:.0f}"
            if s.get('stop'):
                line += f" | stop: {s['stop']:.0f}"
            if s.get('target'):
                line += f" | هدف: {s['target']:.0f}"
            if s.get('flags'):
                line += '\n   ⚠️ ' + '، '.join(s['flags'])
            return line

        if entries:
            lines.append('*🟢 ورود (entry)*')
            for s in entries:
                lines.append(fmt(s))
            lines.append('')
        if exits:
            lines.append('*🔴 خروج (exit)*')
            for s in exits:
                lines.append(f"• `{s['symbol']}` — {s.get('strategy','-')}")
            lines.append('')
        if watches:
            lines.append('*🟡 در انتظار ماشه (watch)*')
            for s in watches:
                lines.append(f"• `{s['symbol']}` — {s.get('strategy','-')}")
            lines.append('')
        return self.send('\n'.join(lines))