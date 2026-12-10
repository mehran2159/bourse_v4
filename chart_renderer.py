def render(symbol, strategy='E', save_path=None, cfg=None):
    if save_path:
        matplotlib.use('Agg')
    cfg = cfg or load_config()
    chart_cfg = cfg.get('chart', {}) or {}
    market_cfg = cfg.get('market', {}) or {}
    setup_persian_font()

    start = market_cfg.get('start_date', '1400-01-01')
    df, cached = fetch(symbol, start, None, use_cache=True, cfg=cfg)
    R = compute(df, cfg)
    if R is None:
        raise SystemExit(f'Not enough data for {symbol}')

    P = R['P']
    dates, op, hi, lo, c, vol = R['dates'], R['op'], R['hi'], R['lo'], R['c'], R['vol']
    m20, m50, rv = R['m20'], R['m50'], R['rv']
    bb_up, bb_dn = R['bb_up'], R['bb_dn']
    macd_v, macd_sig_v, macd_hist = R['macd_v'], R['macd_sig_v'], R['macd_hist']
    score = R['score']
    zones = R['zones']
    STRATS = R['STRATS']
    results = R['results']
    e_entry = R['e_entry']
    stop_lvl = R['stop_lvl']
    wk_up_d = R['wk_up_d']
    n = R['n']

    tenkan = R.get('tenkan')
    kijun = R.get('kijun')
    kumo_a = R.get('kumo_a')
    kumo_b = R.get('kumo_b')

    pe = df['P_E'].iloc[-1] if 'P_E' in df.columns else np.nan
    eps = df['EPS'].iloc[-1] if 'EPS' in df.columns else np.nan

    if strategy not in STRATS:
        strategy = list(STRATS.keys())[0] if STRATS else 'E'

    print(f'\n{symbol} | {dates[0]} -> {dates[-1]} | {n} days (cached={cached})')
    for k, v in STRATS.items():
        nt, wr, av, tot, dd = stats(results[k])
        print(f'  {k}: {v["name"]:<28} n={nt:>3} win={wr:>3.0f}% tot={tot:>7.1f}%')

    FORECAST_DAYS = int(chart_cfg.get('forecast_days', 30))
    SHOW_DAYS = int(chart_cfg.get('show_days', 250))
    x = np.arange(n)
    a0 = max(0, n - SHOW_DAYS)
    col = np.where(c >= op, 'green', 'red')

    panels = ['price']
    if chart_cfg.get('show_vol', True): panels.append('vol')
    panels.append('rsi')
    if chart_cfg.get('show_macd', True): panels.append('macd')
    if chart_cfg.get('show_score', True): panels.append('score')

    ratios = [3 if p == 'price' else 1 for p in panels]
    fig, axes = plt.subplots(len(panels), 1, figsize=(14, 10), sharex=True, gridspec_kw={'height_ratios': ratios})
    if len(panels) == 1: axes = [axes]
    ax = dict(zip(panels, axes))
    ax1 = ax['price']
    try:
        fig.canvas.manager.set_window_title(f'{symbol} - {strategy}')
    except Exception:
        pass

    if chart_cfg.get('candles', True):
        bd = np.maximum(np.abs(c - op), c * 0.0005)
        ax1.vlines(x, lo, hi, colors=col, linewidth=0.8)
        ax1.bar(x, bd, bottom=np.minimum(c, op), width=0.7, color=col)
    else:
        ax1.plot(x, c, color='black')

    ax1.plot(x, m20, color='blue', lw=1.2, label='MA20')
    ax1.plot(x, m50, color='orange', lw=1.2, label='MA50')

    if tenkan is not None and kijun is not None and kumo_a is not None and kumo_b is not None:
        ax1.plot(x, tenkan, color='red', lw=1, label='Tenkan')
        ax1.plot(x, kijun, color='blue', lw=1, label='Kijun')
        kumo_top = np.maximum(kumo_a, kumo_b)
        kumo_bot = np.minimum(kumo_a, kumo_b)
        valid = ~np.isnan(kumo_top) & ~np.isnan(kumo_bot)
        if valid.any():
            ax1.fill_between(x, kumo_top, kumo_bot, where=valid, color='#a3e4d7', alpha=0.5, label='Ichimoku Cloud')

    if chart_cfg.get('show_bb', True):
        ax1.plot(x, bb_up, color='steelblue', lw=0.8, ls='--', label='Bollinger')
        ax1.plot(x, bb_dn, color='steelblue', lw=0.8, ls='--')
        ax1.fill_between(x, bb_dn, bb_up, color='steelblue', alpha=0.06)

    if chart_cfg.get('show_zones', True):
        for z in zones:
            kind = z['kind']
            zc = ('teal' if kind == 'support' else 'crimson' if kind == 'resistance' else 'goldenrod')
            wk_z = z['tf'] == 'W'
            flipped = z.get('role_flipped', False)
            zx0 = max(z.get('x0', 0), 0)
            strength = z.get('strength', z.get('touches', 2))
            base_alpha = 0.28 if wk_z else 0.16
            alpha = min(base_alpha, 0.05 + 0.035 * strength)
            linestyle = '--' if flipped else '-'
            lw = 2.2 if wk_z else 1.3
            zone_label = 'Support Zone' if kind == 'support' else 'Resistance Zone' if kind == 'resistance' else None
            ax1.add_patch(Rectangle((zx0, z['low']), n + FORECAST_DAYS - zx0, z['high'] - z['low'],
                facecolor=zc, alpha=alpha, edgecolor=zc, linewidth=lw, linestyle=linestyle, zorder=1, label=zone_label))
            flip_mark = '*' if flipped else ''
            label = f'{z["tf"]} {flip_mark}{z["low"]:.0f}-{z["high"]:.0f} ({z["touches"]}x)'
            ax1.text(n + FORECAST_DAYS, z['high'], label, color=zc, fontsize=7, ha='right', va='bottom', fontweight='bold' if flipped else 'normal')

    trs = results.get(strategy, [])
    if trs:
        bi = np.array([t[0] for t in trs], dtype=int)
        si = np.array([t[1] for t in trs], dtype=int)
        ax1.scatter(bi, lo[bi] * 0.985, marker='^', color='cyan', edgecolors='black', s=110, zorder=5, label=f'Entry ({strategy})')
        ax1.scatter(si, hi[si] * 1.015, marker='v', color='magenta', edgecolors='black', s=110, zorder=5, label=f'Exit ({strategy})')

    if 'entry_zone' in R and R['entry_zone'] is not None:
        ep = R['entry_zone']
        ax1.axhspan(ep[0], ep[1], color='#00ff00', alpha=0.2, label='Entry Zone (Suggested)')
    if 'exit_zone' in R and R['exit_zone'] is not None:
        xp = R['exit_zone']
        ax1.axhspan(xp[0], xp[1], color='#ff6600', alpha=0.2, label='Exit Zone (Suggested)')

    if e_entry[-1]:
        ref = c[-1]
        st_ = stop_lvl[-1]
        tg_ = ref + P['PB_RR'] * (ref - st_)
        ax1.scatter([n - 1], [lo[-1] * 0.97], marker='^', color='lime', edgecolors='black', s=240, zorder=8, label='NEW entry (E)')
        ax1.hlines(st_, n - 1, n + FORECAST_DAYS, colors='red', linestyles='dashed', linewidth=1.3, label=f'stop {st_:.0f}')
        ax1.hlines(tg_, n - 1, n + FORECAST_DAYS, colors='green', linestyles='dashed', linewidth=1.3, label=f'target {tg_:.0f}')

    # ابر الگوها
    used_pats = {}
    if chart_cfg.get('show_patterns', True):
        _, used_pats = draw_pattern_clouds(ax1, R, a0, n, zones, chart_cfg)

    ax1.minorticks_on()
    ax1.grid(which='major', alpha=0.4, linestyle='-')
    ax1.grid(which='minor', alpha=0.1, linestyle='--')

    zone_txt = ('BUY' if score[-1] >= P['BUY_TH'] else 'SELL' if score[-1] <= P['SELL_TH'] else 'NEUTRAL')
    info_txt = f'Score {score[-1]:+d}: {zone_txt} | Wk: {"UP" if wk_up_d[-1] else "-"}'
    if not np.isnan(pe):
        info_txt += f' | P/E: {pe:.1f}'
    if not np.isnan(eps):
        info_txt += f' | EPS: {eps:.0f}'
        
    ax1.text(0.99, 0.02, info_txt, transform=ax1.transAxes, ha='right', va='bottom', fontsize=10, fontweight='bold',
             bbox=dict(facecolor='white', alpha=0.85, edgecolor='gray'))
    
    ax1.set_title(f'{symbol}  |  Strategy {strategy}: {STRATS.get(strategy, {}).get("name", "-")}', fontsize=14, fontweight='bold')
    
    # لجند اصلی (بدون الگوها)
    handles, labels = ax1.get_legend_handles_labels()
    unique = dict(zip(labels, handles))
    ax1.legend(unique.values(), unique.keys(), loc='upper left', fontsize=7, ncol=2)

    # 🛠 لجند الگوها داخل چارت (بالا سمت راست)
    if used_pats:
        legend_lines = ["Candlestick Patterns:"]
        for key, (abbr, color, full_name) in sorted(used_pats.items()):
            legend_lines.append(f"{abbr}: {full_name}")
        
        legend_text = "\n".join(legend_lines)
        ax1.text(0.99, 0.97, legend_text, transform=ax1.transAxes, 
                 ha='right', va='top', fontsize=7, 
                 bbox=dict(facecolor='white', alpha=0.9, edgecolor='gray', boxstyle='round,pad=0.3'))

    if 'vol' in ax:
        ax['vol'].bar(x, vol, color=col, width=0.7)
        ax['vol'].plot(x, R['vol_ma'], color='black', lw=1)
        ax['vol'].set_ylabel('Volume')
        ax['vol'].grid(alpha=0.3)

    ax['rsi'].plot(x, rv, color='purple')
    ax['rsi'].axhline(70, color='red', linestyle='--')
    ax['rsi'].axhline(30, color='green', linestyle='--')
    ax['rsi'].set_ylabel('RSI')
    ax['rsi'].grid(alpha=0.3)

    if 'macd' in ax:
        hc = np.where(macd_hist >= 0, 'green', 'red')
        ax['macd'].bar(x, macd_hist, color=hc, width=0.7)
        ax['macd'].plot(x, macd_v, color='blue', lw=1, label='MACD')
        ax['macd'].plot(x, macd_sig_v, color='orange', lw=1, label='Signal')
        ax['macd'].axhline(0, color='gray', lw=0.8)
        ax['macd'].set_ylabel('MACD')
        ax['macd'].legend(loc='upper left', fontsize=7)
        ax['macd'].grid(alpha=0.3)

    if 'score' in ax:
        sc = ax['score']
        sc.bar(x, score, color=np.where(score >= 0, 'green', 'red'), width=0.7)
        sc.axhline(P['BUY_TH'], color='green', linestyle='--', linewidth=0.8)
        sc.axhline(P['SELL_TH'], color='red', linestyle='--', linewidth=0.8)
        sc.set_ylim(-6.5, 6.5)
        sc.set_ylabel('Score')
        sc.grid(alpha=0.3)

    step = max(1, (n - a0) // 10)
    ticks = list(x[a0::step]) + [n - 1 + FORECAST_DAYS]
    labels = list(dates[a0::step]) + [f'+{FORECAST_DAYS}d']
    axes[-1].set_xticks(ticks)
    axes[-1].set_xticklabels(labels, rotation=45)
    axes[-1].set_xlim(a0 - 1, n + FORECAST_DAYS)

    plt.tight_layout()

    if save_path:
        os.makedirs(os.path.dirname(save_path) or '.', exist_ok=True)
        fig.savefig(save_path, dpi=110, bbox_inches='tight')
        plt.close(fig)
        print(f'Saved: {save_path}')
        return save_path

    def fmt(xv, yv):
        i = int(round(xv))
        if 0 <= i < n:
            return (f'Date: {dates[i]}  |  O:{op[i]:.0f} H:{hi[i]:.0f} L:{lo[i]:.0f} C:{c[i]:.0f}  |  Price: {yv:.0f}')
        return f'Price: {yv:.0f}'
    ax1.format_coord = fmt

    plt.show()
    return None
