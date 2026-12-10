#!/usr/bin/env python3
"""Wykres na slajd wyników: ile samolotów ma już pozycję po danym czasie
od pierwszej odebranej ramki (dystrybuanta). Ten sam wygląd dla danych
syntetycznych i rzeczywistych, żeby dało się je porównać obok siebie.

Użycie (w środowisku venv z katalogu badania/):
  python wykres_t1poz_slajd.py syntetyczne wyniki/syntetyczne/csv/utrata_loty.csv t1poz_syntetyczne.pdf
  python wykres_t1poz_slajd.py sesja wyniki/R-02/csv/statki.csv wyniki/R-02/t1poz_sesja.pdf

Na końcu skrypt wypisuje liczby do podpisu pod wykresem.
"""
import csv
import glob
import math
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.ticker import FixedLocator, FuncFormatter

KOLORY = {'LOCAL': '#d95f02', 'VERIFIED': '#1b9e77', 'SBS': '#e7298a'}


def ustaw_czcionke():
    """Latin Modern Sans (jak w prezentacji), a gdy jej brak: DejaVu Sans."""
    wzorce = ['/usr/share/texmf/fonts/opentype/public/lm/lmsans10-regular.otf',
              '/usr/share/texlive/texmf-dist/fonts/opentype/public/lm/lmsans10-regular.otf',
              '/usr/local/texlive/*/texmf-dist/fonts/opentype/public/lm/lmsans10-regular.otf',
              os.path.expanduser('~/.local/share/fonts/lmsans10-regular.otf')]
    nazwa = 'DejaVu Sans'
    for w in wzorce:
        pliki = glob.glob(w)
        if pliki:
            font_manager.fontManager.addfont(pliki[0])
            nazwa = font_manager.FontProperties(fname=pliki[0]).get_name()
            break
    plt.rcParams.update({
        'font.family': nazwa, 'font.size': 9, 'axes.labelsize': 9,
        'legend.fontsize': 8, 'xtick.labelsize': 8, 'ytick.labelsize': 8,
        'axes.grid': True, 'grid.alpha': 0.3, 'axes.spines.top': False,
        'axes.spines.right': False, 'pdf.fonttype': 3, 'savefig.dpi': 300,
        'axes.unicode_minus': False,
    })


def liczba(s):
    try:
        v = float(s)
    except (TypeError, ValueError):
        return math.nan
    return v


def mediana(v):
    v = sorted(x for x in v if not math.isnan(x))
    if not v:
        return math.nan
    n = len(v)
    return v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])


def przecinek(x):
    return f'{x:.1f}'.replace('.', ',')


def krzywa(ax, wartosci, n_wszystkich, kolor, styl, etykieta):
    v = sorted(x for x in wartosci if not math.isnan(x))
    if not v:
        return
    xs = [0.0] + v + [10000.0]
    ys = [0.0] + [100.0 * (i + 1) / n_wszystkich for i in range(len(v))] + [100.0 * len(v) / n_wszystkich]
    ax.step(xs, ys, where='post', color=kolor, linestyle=styl, linewidth=1.6, label=etykieta)


def os_wykresu(ax):
    ax.set_xscale('symlog', linthresh=1, linscale=0.8)
    ax.set_xlim(0, 300)
    ax.set_ylim(0, 102)
    ax.xaxis.set_major_locator(FixedLocator([0, 0.5, 1, 2, 5, 10, 30, 60, 300]))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _p: f'{v:g}'.replace('.', ',')))
    ax.xaxis.set_minor_locator(FixedLocator([]))
    ax.set_xlabel('czas od pierwszej ramki samolotu [s]')
    ax.set_ylabel('samoloty z pozycją [%]')
    ax.legend(loc='upper center', bbox_to_anchor=(0.42, -0.3), ncol=2, frameon=False,
              columnspacing=1.0, handlelength=1.8)


def syntetyczne(sciezka):
    wiersze = list(csv.DictReader(open(sciezka, newline='', encoding='utf-8')))
    fig, ax = plt.subplots(figsize=(3.0, 1.8))
    w0 = [r for r in wiersze if abs(float(r['p'])) < 1e-9]
    w50 = [r for r in wiersze if abs(float(r['p']) - 0.5) < 1e-9]
    krzywa(ax, [liczba(r['t1_local']) for r in w0], len(w0), KOLORY['LOCAL'], '-', '1. pozycja')
    krzywa(ax, [liczba(r['t1_verified']) for r in w0], len(w0), KOLORY['VERIFIED'], '-', 'VERIFIED')
    krzywa(ax, [liczba(r['t1_verified']) for r in w50], len(w50), KOLORY['VERIFIED'], '--', 'VERIFIED, 50 % strat')
    os_wykresu(ax)
    opis = (f'loty: {len(wiersze)} ({len(w0)} na każdy poziom strat); mediana: pierwsza pozycja '
            f'{przecinek(mediana([liczba(r["t1_local"]) for r in w0]))} s, VERIFIED '
            f'{przecinek(mediana([liczba(r["t1_verified"]) for r in w0]))} s (0 % strat), '
            f'{przecinek(mediana([liczba(r["t1_verified"]) for r in w50]))} s (50 % strat)')
    return fig, opis


def sesja(sciezka):
    wiersze = list(csv.DictReader(open(sciezka, newline='', encoding='utf-8')))
    n = len(wiersze)
    loc = [liczba(r.get('T1_local_s')) for r in wiersze]
    ver = [liczba(r.get('T1_verified_s')) for r in wiersze]
    sbs = [liczba(r.get('T1_sbs_s')) for r in wiersze]
    fig, ax = plt.subplots(figsize=(3.0, 1.8))
    krzywa(ax, loc, n, KOLORY['LOCAL'], '-', '1. pozycja')
    krzywa(ax, ver, n, KOLORY['VERIFIED'], '-', 'VERIFIED')
    krzywa(ax, sbs, n, KOLORY['SBS'], ':', 'dump1090 (SBS)')
    os_wykresu(ax)
    ile_v = sum(1 for x in ver if not math.isnan(x))
    opis = (f'samoloty: {n}; z pozycją VERIFIED: {ile_v} ({100.0 * ile_v / n:.0f} %); mediana: '
            f'pierwsza pozycja {przecinek(mediana(loc))} s, VERIFIED {przecinek(mediana(ver))} s'
            if n else 'brak samolotów w pliku')
    return fig, opis


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in ('syntetyczne', 'sesja'):
        print(__doc__)
        sys.exit(1)
    ustaw_czcionke()
    fig, opis = (syntetyczne if sys.argv[1] == 'syntetyczne' else sesja)(sys.argv[2])
    wyj = sys.argv[3]
    os.makedirs(os.path.dirname(wyj) or '.', exist_ok=True)
    fig.savefig(wyj, bbox_inches='tight')
    fig.savefig(os.path.splitext(wyj)[0] + '.png', bbox_inches='tight')
    plt.close(fig)
    print(f'Zapisano {wyj}')
    print('Do podpisu:', opis)


if __name__ == '__main__':
    main()
