#!/usr/bin/env python3
"""Porównanie jakości danych referencyjnych w kilku sesjach (W11, W13, W14).

Czyta wyniki analiza_referencji.py (folder wyniki/<id>/referencja) i rysuje:
  rys_ref_aktualizacja_<id...>  okres aktualizacji (mediana, P95) i udział VERIFIED
                                w funkcji odległości,
  rys_ref_strefa_<id...>        odległość przy pierwszej pozycji VERIFIED oraz stan
                                pozycji statków w chwili wejścia do strefy odniesienia,
  rys_ref_nacp_<id...>          rozkład deklarowanej dokładności NACp.

Uruchomienie (na RPi, w ~/badania-venv, z folderu ~/ros2_sdr/badania):
  python porownanie_referencji.py wyniki/R-04 wyniki/R-08 wyniki/R-05 \\
      --nazwy "miasto" "pole" "miasto, duży ruch"

Kolejność sesji ustala kolory: pierwsza zielona, druga pomarańczowa, trzecia fioletowa
(tak samo jak w wykres_zasieg.py).
Wynik: wyniki/<pierwsza sesja>/referencja/porownanie/
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import common  # noqa: E402

MIN_STATKOW = 5     # przedziały odległości z mniejszą liczbą statków pomijane na wykresie
NACP_GRUPY = [('11', '< 3 m', [11]), ('10', '< 10 m', [10]), ('9', '< 30 m', [9]),
              ('8', '< 93 m', [8]), ('1–7', '≥ 93 m', list(range(1, 8))),
              ('0', 'nieznana', [0])]


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return math.nan


def tak(x):
    return str(x).strip().lower() in ('true', '1', 'tak')


def wczytaj(folder):
    rid = os.path.basename(os.path.normpath(folder))
    ref = os.path.join(folder, 'referencja')
    if not os.path.isdir(ref):
        sys.exit(f'Brak {ref} - najpierw uruchom analiza_referencji.py {folder}')
    with open(os.path.join(ref, 'podsumowanie_referencji.json'), encoding='utf-8') as fh:
        pods = json.load(fh)
    akt = common.read_csv(os.path.join(ref, f'aktualizacja_odleglosc_{rid}.csv'))
    ver = common.read_csv(os.path.join(ref, f'odleglosc_verified_{rid}.csv'))
    if ver and 'pierwsza_poz_w_strefie' not in ver[0]:
        sys.exit(f'{rid}: stara wersja wyników - uruchom ponownie analiza_referencji.py')
    p_nacp = os.path.join(ref, f'nacp_{rid}.csv')
    nacp = {int(f(r['nacp'])): int(f(r['statki'])) for r in common.read_csv(p_nacp)} \
        if os.path.exists(p_nacp) else {}
    return rid, pods, akt, ver, nacp


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('wyniki', nargs='+')
    ap.add_argument('--nazwy', nargs='*')
    a = ap.parse_args()
    sesje = [wczytaj(w) for w in a.wyniki]
    nazwy = a.nazwy if a.nazwy and len(a.nazwy) == len(sesje) else [None] * len(sesje)
    etyk = [f'{s[0]} ({n})' if n else s[0] for s, n in zip(sesje, nazwy)]
    kol = [common.KOLORY['VERIFIED'], common.KOLORY['LOCAL'], common.KOLORY['GLOBAL'],
           common.KOLORY['akcent']]
    strefa = f(sesje[0][1].get('strefa_km', 25))
    out = common.ensure_dir(os.path.join(a.wyniki[0], 'referencja', 'porownanie'))
    ids = '_'.join(s[0] for s in sesje)
    plt = common.setup_matplotlib()

    # --- W11 ---
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(common.SZER_PELNA, 2.8), layout='constrained')
    lab = [r['odleglosc'].replace(' km', '') for r in sesje[0][2]]
    x = list(range(len(lab)))
    def v(r, k):
        return f(r[k]) if f(r['statki']) >= MIN_STATKOW else math.nan

    for i, (s, e) in enumerate(zip(sesje, etyk)):
        akt = s[2]
        ax1.plot(x, [v(r, 'okres_p95_s') for r in akt], 'o-', color=kol[i], lw=1.3, ms=4, label=e)
        ax1.plot(x, [v(r, 'okres_mediana_s') for r in akt], 's--', color=kol[i], lw=0.9, ms=3,
                 mfc='white')
        ax2.plot(x, [v(r, 'eta_V_proc') for r in akt], 'o-', color=kol[i], lw=1.3, ms=4)
    ax1.set_ylabel('Okres aktualizacji [s]')
    ax1.text(0.02, 0.97, 'linia ciągła: P95\nlinia przerywana: mediana\n'
             f'(pominięto przedziały z < {MIN_STATKOW} statkami)', transform=ax1.transAxes,
             fontsize=7, va='top')
    ax2.set_ylabel(r'$\eta_V$ [%]')
    ax2.set_ylim(0, 103)
    for ax in (ax1, ax2):
        ax.set_xticks(x)
        ax.set_xticklabels(lab, fontsize=8)
        ax.set_xlabel('Odległość od stacji [km]')
        common.comma_axes(ax, x=False)
    fig.legend(*ax1.get_legend_handles_labels(), loc='outside lower center', ncol=len(sesje),
               fontsize=8, frameon=False)
    common.save_fig(fig, os.path.join(out, f'rys_ref_aktualizacja_{ids}'))

    # --- W13 ---
    print(f'W13 (strefa {common.fmt(strefa, 0)} km):')
    print(f'{"sesja":<26}{"statki":>7}{"w strefie":>10}{"z VER":>7}{"bez VER":>8}'
          f'{"pojawił się":>12}{"med. odl. 1. VER [km]":>23}')
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(common.SZER_PELNA, 2.9), layout='constrained',
                                   gridspec_kw={'width_ratios': [1.6, 1]})
    dmax = 0
    kat = []
    for i, (s, e) in enumerate(zip(sesje, etyk)):
        ver = s[3]
        dv = [f(r['odl_pierwszej_VER_km']) for r in ver]
        dv = [d for d in dv if not math.isnan(d)]
        dmax = max(dmax, max(dv) if dv else 0)
        wst = [r for r in ver if tak(r['w_strefie'])]
        wewn = [r for r in wst if tak(r['pierwsza_poz_w_strefie'])]
        zew = [r for r in wst if not tak(r['pierwsza_poz_w_strefie'])]
        przed = [r for r in zew if tak(r['VER_przed_strefa'])]
        n = len(wst)
        kat.append((len(przed), len(zew) - len(przed), len(wewn), n))
        print(f'{e:<26}{len(ver):>7}{n:>10}{len(przed):>7}{len(zew) - len(przed):>8}'
              f'{len(wewn):>12}{common.fmt(common.percentile(dv, 50), 0):>23}')
        kosze = list(range(0, int(max(dv) // 10 + 2) * 10, 10)) if dv else [0, 10]
        ax1.hist(dv, bins=kosze, weights=[100 / len(dv)] * len(dv), histtype='step', lw=1.4,
                 color=kol[i], label=e)
    ax1.axvline(strefa, color=common.KOLORY['linia'], ls='--', lw=1)
    ax1.text(strefa, ax1.get_ylim()[1] * 0.97, f' strefa {strefa:g} km', fontsize=7, va='top')
    ax1.set_xlabel('Odległość przy pierwszej pozycji VERIFIED [km]')
    ax1.set_ylabel('Udział statków [%]')
    ax1.set_xlim(0, dmax * 1.03)
    common.comma_axes(ax1)
    opisy = ['wleciał z pozycją VERIFIED', 'wleciał bez VERIFIED', 'pojawił się w strefie']
    odc = ['#4d4d4d', '#9e9e9e', '#d9d9d9']
    y = list(range(len(sesje)))[::-1]
    for j in range(3):
        lewo = [sum(100 * k[m] / k[3] for m in range(j)) if k[3] else 0 for k in kat]
        szer = [100 * k[j] / k[3] if k[3] else 0 for k in kat]
        ax2.barh(y, szer, left=lewo, color=odc[j], edgecolor='white', label=opisy[j])
        for yy, l0, w, k in zip(y, lewo, szer, kat):
            if w >= 9:
                ax2.text(l0 + w / 2, yy, str(k[j]), ha='center', va='center', fontsize=7,
                         color='white' if j < 2 else 'black')
    ax2.set_yticks(y)
    ax2.set_yticklabels([s[0] for s in sesje], fontsize=8)
    ax2.set_xlim(0, 100)
    ax2.set_xlabel(f'Statki w strefie {strefa:g} km [%]')

    for t, c in zip(ax2.get_yticklabels(), kol):
        t.set_color(c)
    common.comma_axes(ax2, y=False)
    ax1.legend(fontsize=7, loc='upper right')
    fig.legend(*ax2.get_legend_handles_labels(), loc='outside lower center', ncol=3, fontsize=7,
               frameon=False)
    common.save_fig(fig, os.path.join(out, f'rys_ref_strefa_{ids}'))

    # --- W14 ---
    if any(s[4] for s in sesje):
        print('\nW14 NACp [% statków]:')
        print(f'{"NACp":<8}' + ''.join(f'{s[0]:>10}' for s in sesje))
        fig, ax = plt.subplots(figsize=(common.SZER_PELNA, 2.6), layout='constrained')
        szer = 0.8 / len(sesje)
        udz_all = []
        for s in sesje:
            tot = sum(s[4].values()) or 1
            udz_all.append([100 * sum(s[4].get(k, 0) for k in g[2]) / tot for g in NACP_GRUPY])
        for gi, g in enumerate(NACP_GRUPY):
            print(f'{g[0]:<8}' + ''.join(f'{common.fmt(u[gi], 1):>10}' for u in udz_all))
        for i, (u, e) in enumerate(zip(udz_all, etyk)):
            ax.bar([k - 0.4 + szer * (i + 0.5) for k in range(len(NACP_GRUPY))], u, width=szer,
                   color=kol[i], label=e)
        ax.set_xticks(range(len(NACP_GRUPY)))
        ax.set_xticklabels([f'{g[0]}\n{g[1]}' for g in NACP_GRUPY], fontsize=8)
        ax.set_xlabel('Kategoria NACp i górna granica błędu poziomego (95 %)')
        ax.set_ylabel('Udział statków [%]')
        ax.legend(fontsize=8)
        common.comma_axes(ax, x=False)
        common.save_fig(fig, os.path.join(out, f'rys_ref_nacp_{ids}'))
    print(f'\nZapisano w {out}')


if __name__ == '__main__':
    main()