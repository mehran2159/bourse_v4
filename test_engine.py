import json
from analysis_engine import compute, fetch

with open('config.json', encoding='utf-8') as f:
    cfg = json.load(f)

df, cached = fetch('خودرو', '1400-01-01', None, use_cache=True, cfg=cfg)
R = compute(df, cfg)

if R:
    print("✅ تحلیل با موفقیت انجام شد.")
    print("استراتژی‌های فعال:", list(R['STRATS'].keys()))
else:
    print("❌ خطا در تحلیل.")
