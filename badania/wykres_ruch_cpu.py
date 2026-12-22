#!/usr/bin/env python3
"""Obciążenie procesora a natężenie ruchu (T3.2, wskaźnik W8).

Łączy pomiar monitor_cpu.py z ramkami z tej samej sesji (ramki.csv z
analiza_sesji.py / bag_to_csv.py). Dla każdego okna czasu liczy liczbę ramek
na sekundę i średnie obciążenie procesów stacji, dopasowuje prostą
  CPU = a + b * f        (f - ramki/s, CPU - % jednego rdzenia)
i szacuje natężenie ruchu, przy którym proces zająłby cały rdzeń (100 %).
Węzły ROS 2 w Pythonie pracują w jednym wątku, więc to one wyznaczają granicę.

Uruchomienie (na RPi, w ~/badania-venv, z folderu ~/ros2_sdr/badania):
  python wykres_ruch_cpu.py wyniki/rpi/cpu_20261220_1335Z.csv \\
      wyniki/R-05/dane/ramki.csv --id R-05

Wynik: wyniki/<id>/obciazenie/ruch_cpu_<id>.csv, rys_ruch_cpu_<id>.pdf/.png
"""
import argparse
import bisect
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import common  # noqa: E402

PROCESY = ['decoder_node', 'sdr_node', 'rosbag2', 'display_node', 'dump1090']
NA_WYKRESIE = ['decoder_node', 'sdr_node', 'rosbag2', 'dump1090']


def czytaj_ramki(path):
    """Zwraca posortowane czasy wszystkich ramek i ramek DF17 [s od 1970]."""
    t_all, t_df17 = [], []
    with open(path, newline='', encoding='utf-8') as f:
        for r in csv.DictReader(f):
            try:
                t = float(r['t_log'])
            except (KeyError, ValueError):
                continue
            t_all.append(t)
            hexs = r.get('ramka', '').strip().lstrip('*').rstrip(';')
            try:
                if len(hexs) == 28 and (int(hexs[:2], 16) >> 3) == 17:
                    t_df17.append(t)
            except ValueError:
                pass
    t_all.sort()
    t_df17.sort()
    return t_all, t_df17


def ile(ts, a, b):
    return bisect.bisect_right(ts, b) - bisect.bisect_right(ts, a)


def prosta(x, y):
    """Metoda najmniejszych kwadratów: y = a + b x; zwraca a, b, R^2."""
    n = len(x)
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((v - mx) ** 2 for v in x)
    sxy = sum((u - mx) * (v - my) for u, v in zip(x, y))
    b = sxy / sxx if sxx > 0 else 0.0
    a = my - b * mx
    syy = sum((v - my) ** 2 for v in y)
    r2 = 1 - sum((v - a - b * u) ** 2 for u, v in zip(x, y)) / syy if syy > 0 else 0.0
    return a, b, r2


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cpu', help='CSV z rpi/monitor_cpu.py')
    ap.add_argument('ramki', help='ramki.csv tej samej sesji (wyniki/<id>/dane/ramki.csv)')
    ap.add_argument('--id', default='rpi')
    ap.add_argument('--okno', type=int, default=6,
                    help='liczba kolejnych próbek monitora w jednym oknie (6 x 5 s = 30 s)')
    a = ap.parse_args()

    rows = common.read_csv(a.cpu)
    t_all, t_df17 = czytaj_ramki(a.ramki)
    if not rows or not t_all:
        sys.exit('Brak danych w plikach wejściowych.')

    okna = []
    for i in range(1, len(rows) - a.okno + 1, a.okno):
        grp = rows[i:i + a.okno]
        t0, t1 = float(rows[i - 1]['t_utc']), float(grp[-1]['t_utc'])
        dt = t1 - t0
        if dt <= 0:
            continue
        w = {'t_utc': t1, 'ramki_s': ile(t_all, t0, t1) / dt,
             'df17_s': ile(t_df17, t0, t1) / dt,
             'cpu_calk_proc': common.mean([float(r['cpu_calk_proc']) for r in grp])}
        for p in PROCESY:
            if p in grp[0]:
                w[p] = common.mean([float(r[p]) for r in grp])
        okna.append(w)
    okna = [w for w in okna if w['ramki_s'] > 0 or w['decoder_node'] > 0]
    if len(okna) < 5:
        sys.exit('Za mało okien z ramkami - czy pliki pochodzą z tej samej sesji?')

    x = [w['ramki_s'] for w in okna]
    print(f'Okien: {len(okna)} po {a.okno} próbek; ruch: średnio {common.mean(x):.1f}, '
          f'maks. {max(x):.1f} ramek/s (DF17 średnio '
          f'{common.mean([w["df17_s"] for w in okna]):.1f}/s)')
    print(f'{"proces":<14}{"a [%]":>8}{"b [%/(ramka/s)]":>18}{"R^2":>7}'
          f'{"100 % rdzenia przy":>22}')
    wyniki = []
    for p in PROCESY:
        if p not in okna[0]:
            continue
        aa, bb, r2 = prosta(x, [w[p] for w in okna])
        fmax = (100 - aa) / bb if bb > 1e-6 else float('inf')
        txt = f'{fmax:,.0f} ramek/s'.replace(',', ' ') if fmax != float('inf') else 'nie zależy od ruchu'
        print(f'{p:<14}{aa:>8.2f}{bb:>18.4f}{r2:>7.2f}{txt:>22}')
        wyniki.append({'proces': p, 'a_proc': round(aa, 3), 'b_proc_na_ramke_s': round(bb, 5),
                       'R2': round(r2, 3), 'ramki_s_przy_100proc': round(fmax, 0)
                       if fmax != float('inf') else ''})
    zal = [w for w in wyniki if w['ramki_s_przy_100proc'] != '' and w['proces'] != 'dump1090']
    if zal:
        g = min(zal, key=lambda w: w['ramki_s_przy_100proc'])
        print(f'\nNajwcześniej nasyci się {g["proces"]}: około {g["ramki_s_przy_100proc"]:.0f} '
              f'ramek/s, czyli {g["ramki_s_przy_100proc"] / max(x):.0f}x więcej niż maksimum '
              f'zmierzone w tej sesji (ekstrapolacja liniowa).')

    out = common.ensure_dir(os.path.join(common.BADANIA_DIR, 'wyniki', a.id, 'obciazenie'))
    common.write_csv(os.path.join(out, f'ruch_cpu_okna_{a.id}.csv'), okna)
    common.write_csv(os.path.join(out, f'ruch_cpu_{a.id}.csv'), wyniki)

    plt = common.setup_matplotlib()
    fig, ax = plt.subplots(figsize=(common.SZER_PELNA, 3.0))
    kolory = {'decoder_node': common.KOLORY['VERIFIED'], 'sdr_node': common.KOLORY['LOCAL'],
              'rosbag2': common.KOLORY['GLOBAL'], 'dump1090': common.KOLORY['akcent']}
    xs = [0, max(x) * 1.05]
    for p in NA_WYKRESIE:
        if p not in okna[0]:
            continue
        ax.scatter(x, [w[p] for w in okna], s=8, color=kolory[p], alpha=0.7, label=p)
        aa, bb, _ = prosta(x, [w[p] for w in okna])
        ax.plot(xs, [aa + bb * v for v in xs], color=kolory[p], lw=1)
    ax.set_xlabel('Natężenie ruchu [ramki/s]')
    ax.set_ylabel('CPU [% rdzenia]')
    ax.set_xlim(left=0)
    ymax = max(w[p] for w in okna for p in NA_WYKRESIE if p in w)
    ax.set_ylim(0, ymax * 1.3)
    ax.legend(fontsize=8, ncol=4, loc='upper left')
    common.comma_axes(ax)
    common.save_fig(fig, os.path.join(out, f'rys_ruch_cpu_{a.id}'))
    print(f'\nZapisano w {out}')


if __name__ == '__main__':
    main()