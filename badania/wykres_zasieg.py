#!/usr/bin/env python3
"""Diagram pokrycia stacji (wskaźnik W7): odległość, wysokość i kąt elewacji.

Lewy panel: gęstość pozycji VERIFIED w układzie odległość pozioma - wysokość,
obwiednia (największa odległość w pasach wysokości co 1 km) dla każdej sesji,
obszar poniżej horyzontu ze wzoru (2.1) i linie stałego kąta elewacji.
Prawy panel: rozkład kąta elewacji pozycji VERIFIED dla każdej sesji.

Uruchomienie (na RPi, w ~/badania-venv, z folderu ~/ros2_sdr/badania):
  python wykres_zasieg.py wyniki/R-04
  python wykres_zasieg.py wyniki/R-04 wyniki/R-08 --nazwy miasto pole

Wymaga wcześniejszego uruchomienia analiza_sesji.py dla każdej sesji.
Wynik: wyniki/<pierwsza sesja>/wykresy/rys_pokrycie_<id...>.pdf/.png + tabela w terminalu.
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import common  # noqa: E402

R_KM = 6371.0
VER = 3
ELEWACJE_LINIE = [0.5, 1, 2, 5, 10, 20]
ELEWACJE_PRZEDZIALY = [0, 0.5, 1, 2, 5, 10, 20, 90]


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return math.nan


def h_horyzont_km(d_km, hs_km):
    """Najmniejsza wysokość statku widocznego z odległości d (odwrócony wzór 2.1)."""
    a = math.acos(R_KM / (R_KM + max(hs_km, 0.0)))
    th = d_km / R_KM - a
    return 0.0 if th <= 0 else R_KM / math.cos(th) - R_KM


def h_elewacja_km(d_km, hs_km, eps_deg):
    """Wysokość statku widzianego pod kątem eps z odległości d (Ziemia kulista)."""
    th = d_km / R_KM
    m = math.cos(th) - math.tan(math.radians(eps_deg)) * math.sin(th)
    return (R_KM + hs_km) / m - R_KM if m > 0 else math.inf


def wczytaj(folder):
    poz = []
    for r in common.read_csv(os.path.join(folder, 'csv', 'pozycje_odtworzone.csv')):
        if int(f(r['jakosc']) or 0) != VER:
            continue
        d, h, e = f(r['odl_pozioma']) / 1000, f(r['alt_m']) / 1000, f(r['elewacja'])
        az = f(r.get('azymut'))
        if not (math.isnan(d) or math.isnan(h) or math.isnan(e)):
            poz.append((d, h, e, az))
    hs = math.nan
    pj = os.path.join(folder, 'podsumowanie.json')
    if os.path.exists(pj):
        with open(pj, encoding='utf-8') as fh:
            hs = f(json.load(fh).get('stacja_alt_m'))
    return poz, hs


def obwiednia(poz, krok=1.0):
    pasy = {}
    licz = {}
    for d, h, e, _az in poz:
        k = int(h // krok)
        licz[k] = licz.get(k, 0) + 1
        if k not in pasy or d > pasy[k][0]:
            pasy[k] = (d, e)
    return [(k * krok + krok / 2, *pasy[k], licz[k]) for k in sorted(pasy)]


def sektory(poz, szer=10):
    m = [0.0] * (360 // szer)
    for d, _h, _e, az in poz:
        if not math.isnan(az):
            k = int((az % 360) // szer)
            m[k] = max(m[k], d)
    return m


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('wyniki', nargs='+', help='foldery wyników analiza_sesji.py')
    ap.add_argument('--nazwy', nargs='*', help='opisy sesji w legendzie (np. miasto pole)')
    ap.add_argument('--dmax', type=float, default=0, help='zakres osi odległości [km] (0 = auto)')
    a = ap.parse_args()
    ids = [os.path.basename(os.path.normpath(w)) for w in a.wyniki]
    nazwy = a.nazwy if a.nazwy and len(a.nazwy) == len(ids) else [None] * len(ids)
    etyk = [f'{i} ({n})' if n else i for i, n in zip(ids, nazwy)]
    sesje = [wczytaj(w) for w in a.wyniki]
    if not sesje[0][0]:
        sys.exit('Brak pozycji VERIFIED w pierwszej sesji.')
    hs_km = (sesje[0][1] if not math.isnan(sesje[0][1]) else 250.0) / 1000

    print(f'{"sesja":<18}{"pozycje":>9}{"d maks [km]":>13}{"eps min [°]":>13}'
          f'{"eps >= 10° [%]":>16}{"eps na obwiedni (mediana) [°]":>31}')
    obw = []
    for lab, (poz, _) in zip(etyk, sesje):
        ob = obwiednia(poz)
        obw.append(ob)
        el = [p[2] for p in poz]
        print(f'{lab:<18}{len(poz):>9}{common.fmt(max(p[0] for p in poz), 0):>13}'
              f'{common.fmt(min(el), 2):>13}'
              f'{common.fmt(100 * sum(e >= 10 for e in el) / len(el), 1):>16}'
              f'{common.fmt(common.percentile([o[2] for o in ob], 50), 2):>31}')
    print('\nObwiednia (największa odległość w pasie wysokości):')
    print('wysokość [km] ' + ''.join(f'{lab + " (n)":>24}' for lab in etyk))
    pasy = sorted({round(o[0], 1) for ob in obw for o in ob})
    for h in pasy:
        row = []
        for ob in obw:
            m = [(o[1], o[3]) for o in ob if round(o[0], 1) == h]
            row.append(f'{common.fmt(m[0][0], 0)} ({m[0][1]})' if m else '--')
        print(f'{common.fmt(h - 0.5, 0)}–{common.fmt(h + 0.5, 0):<10}' + ''.join(f'{x:>24}' for x in row))

    dmax = a.dmax or max(50.0, math.ceil(max(p[0] for s in sesje for p in s[0]) * 1.15 / 25) * 25)
    hmax = max(13.0, math.ceil(max(p[1] for s in sesje for p in s[0]) + 1))
    plt = common.setup_matplotlib()
    from matplotlib import colors
    fig = plt.figure(figsize=(common.SZER_PELNA, 3.9), layout='constrained')
    gs = fig.add_gridspec(1, 2, width_ratios=[2.5, 1])
    ax = fig.add_subplot(gs[0])
    szary = colors.LinearSegmentedColormap.from_list('szary', ['#e8e8e8', '#6e6e6e'])
    poz0 = sesje[0][0]
    hb = ax.hexbin([p[0] for p in poz0], [p[1] for p in poz0], gridsize=(45, 18),
                   extent=(0, dmax, 0, hmax), mincnt=1, cmap=szary, norm=colors.LogNorm(),
                   linewidths=0)
    ds = [dmax * k / 200 for k in range(201)]
    hh = [h_horyzont_km(d, hs_km) for d in ds]
    ax.fill_between(ds, 0, hh, color=common.KOLORY['brak'], alpha=0.25, lw=0)
    d11 = common.radio_horizon_km(hs_km * 1000, 11000)
    ax.plot(ds, hh, color=common.KOLORY['linia'], lw=1,
            label=f'horyzont, wzór (2.1); dla 11 km: {d11:.0f} km')
    for eps in ELEWACJE_LINIE:
        pts = [(d, h_elewacja_km(d, hs_km, eps)) for d in ds]
        pts = [(d, h) for d, h in pts if h <= hmax]
        if len(pts) < 2:
            continue
        ax.plot([p[0] for p in pts], [p[1] for p in pts], ls=':', lw=0.7,
                color=common.KOLORY['linia'])
        dl, hl = pts[-1]
        ax.text(dl, min(hl, hmax) - 0.1, f'{eps:g}°'.replace('.', ','), fontsize=7,
                ha='right', va='top', color=common.KOLORY['linia'],
                bbox={'fc': 'white', 'ec': 'none', 'pad': 0.3, 'alpha': 0.8})
    kol = [common.KOLORY['VERIFIED'], common.KOLORY['LOCAL'], common.KOLORY['GLOBAL'],
           common.KOLORY['akcent']]
    for i, (lab, ob) in enumerate(zip(etyk, obw)):
        xs, ys = [], []
        prev = None
        for hc, d, _e, _n in ob:
            if prev is not None and hc - prev > 1.01:
                xs.append(math.nan)
                ys.append(math.nan)
            xs += [d, d]
            ys += [hc - 0.5, hc + 0.5]
            prev = hc
        ax.plot(xs, ys, lw=1.4, color=kol[i % len(kol)], label=f'obwiednia {lab}')
    ax.set_xlim(0, dmax)
    ax.set_ylim(0, hmax)
    ax.set_xlabel('Odległość pozioma od stacji [km]')
    ax.set_ylabel('Wysokość statku [km]')
    fig.legend(*ax.get_legend_handles_labels(), loc='outside lower center', ncol=3,
               fontsize=7, frameon=False)
    cax = ax.inset_axes([0.62, 0.16, 0.34, 0.035])
    cb = fig.colorbar(hb, cax=cax, orientation='horizontal')
    cb.set_label('liczba pozycji w komórce', fontsize=7, labelpad=2)
    cb.ax.xaxis.set_label_position('top')
    cb.ax.tick_params(labelsize=6)
    from matplotlib.ticker import FuncFormatter
    cb.ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _p: f'{v:g}'))
    common.comma_axes(ax)

    ax2 = fig.add_subplot(gs[1])
    nb = len(ELEWACJE_PRZEDZIALY) - 1
    szer = 0.8 / len(sesje)
    for i, (lab, (poz, _)) in enumerate(zip(etyk, sesje)):
        el = [p[2] for p in poz]
        udz = [100 * sum(ELEWACJE_PRZEDZIALY[k] <= e < ELEWACJE_PRZEDZIALY[k + 1] for e in el) / len(el)
               for k in range(nb)]
        ax2.barh([k - 0.4 + szer * (i + 0.5) for k in range(nb)], udz, height=szer,
                 color=kol[i % len(kol)], label=lab)
    ax2.set_yticks(range(nb))
    ax2.set_yticklabels([f'{ELEWACJE_PRZEDZIALY[k]:g}–{ELEWACJE_PRZEDZIALY[k + 1]:g}'.replace('.', ',')
                         for k in range(nb)], fontsize=8)
    ax2.set_ylabel('Kąt elewacji [°]')
    ax2.set_xlabel('Udział pozycji [%]')
    common.comma_axes(ax2, y=False)

    out = common.ensure_dir(os.path.join(a.wyniki[0], 'wykresy'))
    common.save_fig(fig, os.path.join(out, 'rys_pokrycie_' + '_'.join(ids)))

    sek = [sektory(poz) for poz, _ in sesje]
    print('\nNajwiększa odległość w sektorach azymutu co 10° [km]:')
    print('sektor [°]' + ''.join(f'{lab:>18}' for lab in etyk))
    for k in range(36):
        print(f'{k * 10:>3}–{k * 10 + 10:<6}' + ''.join(f'{common.fmt(m[k], 0):>18}' for m in sek))
    fig = plt.figure(figsize=(common.SZER_PELNA * 0.62, common.SZER_PELNA * 0.62),
                     layout='constrained')
    axp = fig.add_subplot(projection='polar')
    axp.set_theta_zero_location('N')
    axp.set_theta_direction(-1)
    th = [math.radians(10 * k + 5) for k in range(37)]
    for i, (lab, m) in enumerate(zip(etyk, sek)):
        r = m + m[:1]
        axp.plot(th, r, color=kol[i % len(kol)], marker='o', ms=2.5, lw=1.2, label=lab)
        axp.fill(th, r, alpha=0.12, color=kol[i % len(kol)])
    rmax = max(max(m) for m in sek)
    krok = 100 if rmax > 200 else (50 if rmax > 80 else 25)
    kola = list(range(krok, int(rmax) + krok, krok))
    axp.set_rticks(kola)
    axp.set_yticklabels([f'{v} km' for v in kola], fontsize=7)
    axp.set_rlim(0, kola[-1])
    axp.set_rlabel_position(112)
    axp.set_xticks([math.radians(v) for v in range(0, 360, 45)])
    axp.set_xticklabels(['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'], fontsize=8)
    if len(sek) > 1:
        fig.legend(loc='outside lower center', ncol=len(sek), fontsize=8, frameon=False)
    common.save_fig(fig, os.path.join(out, 'rys_sektory_' + '_'.join(ids)))
    print(f'\nZapisano w {out}')


if __name__ == '__main__':
    main()