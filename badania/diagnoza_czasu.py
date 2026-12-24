#!/usr/bin/env python3
"""Diagnoza zmian przesunięcia zegara w sesji (skąd biorą się dwa poziomy i spadek).

Dla każdego zdania RMC liczy:
  reszta = delta_k - delta_koncowe   [ms]   (to samo co na rys_zegar)
  faza   = znacznik czasu RPi modulo 100 ms   [ms]
gps_node czyta port co 100 ms. Jeżeli zdanie było już w całości w buforze,
znacznik = chwila odczytu (zawsze ta sama faza). Jeżeli odczyt trafił w trakcie
transmisji, znacznik = koniec zdania (faza zmienia się razem z zegarem).
Porównanie reszt dla obu rodzajów odczytu i temperatury pozwala odróżnić
dryf zegara od skutków okresowego odczytu.

Uruchomienie (z ~/ros2_sdr/badania):
  python diagnoza_czasu.py wyniki/R-08
  python diagnoza_czasu.py wyniki/R-04 --od 0 --do 180
"""
import argparse
import math
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import common  # noqa: E402


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return math.nan


def med(v):
    return common.percentile(v, 50) if v else math.nan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('wyniki')
    ap.add_argument('--gps-delay', type=float, default=0.150)
    ap.add_argument('--bin', type=float, default=5.0, help='szerokość przedziału [min]')
    ap.add_argument('--od', type=float, default=0.0, help='od minuty')
    ap.add_argument('--do', type=float, default=1e9, help='do minuty')
    a = ap.parse_args()

    dane = os.path.join(a.wyniki, 'dane')
    rows = common.read_csv(os.path.join(dane, 'czas_gps.csv'))
    pts = []
    for r in rows:
        st, tr = f(r['stamp']), f(r['time_ref'])
        if not (math.isnan(st) or math.isnan(tr)):
            pts.append((st, tr - st + a.gps_delay))
    if len(pts) < 100:
        sys.exit('Za mało pomiarów czasu GPS.')
    pts.sort()
    t0 = pts[0][0]
    t_end = pts[-1][0]
    kon = [d for t, d in pts if t >= t_end - 600]
    d_kon = med(kon)

    fazy = [round(((t % 0.1) * 1000)) % 100 for t, _ in pts]
    moda, ile = Counter(fazy).most_common(1)[0]

    def odczyt_przy_tyknieciu(faza):
        r = (faza - moda) % 100
        return r <= 4 or r >= 98

    temp = {}
    tp = os.path.join(dane, 'temp_cpu.csv')
    if os.path.exists(tp):
        for r in common.read_csv(tp):
            t, v = f(r['stamp']), f(r['temp'])
            if not (math.isnan(t) or math.isnan(v)):
                temp.setdefault(int((t - t0) / 60 // a.bin), []).append(v)

    print(f'Pomiary: {len(pts)}, czas {(t_end - t0) / 60:.0f} min, '
          f'przesunięcie końcowe {d_kon:.3f} s')
    print(f'Najczęstsza faza odczytu: {moda} ms (modulo 100 ms), '
          f'{100 * ile / len(pts):.0f} % pomiarów; odczyt „przy tyknięciu” = faza {moda}±4 ms')
    print()
    print(f'{"min":>5}{"n":>6}{"reszta med":>11}{"P10":>7}{"P90":>7}'
          f'{"tyk. %":>8}{"r. tyk.":>9}{"r. inne":>9}{"faza inne":>10}{"temp":>7}')
    nb = int((t_end - t0) / 60 // a.bin) + 1
    for b in range(nb):
        lo = b * a.bin
        if lo < a.od or lo > a.do:
            continue
        sel = [(t, d) for t, d in pts if lo <= (t - t0) / 60 < lo + a.bin]
        if not sel:
            continue
        res = [1000 * (d - d_kon) for _, d in sel]
        tyk = [1000 * (d - d_kon) for t, d in sel
               if odczyt_przy_tyknieciu(round(((t % 0.1) * 1000)) % 100)]
        inne_t = [(t, d) for t, d in sel
                  if not odczyt_przy_tyknieciu(round(((t % 0.1) * 1000)) % 100)]
        inne = [1000 * (d - d_kon) for _, d in inne_t]
        faza_inne = med([((t % 0.1) * 1000) for t, _ in inne_t])
        tv = temp.get(b)
        print(f'{lo:5.0f}{len(sel):6d}{med(res):11.1f}{common.percentile(res, 10):7.1f}'
              f'{common.percentile(res, 90):7.1f}{100 * len(tyk) / len(sel):8.0f}'
              f'{med(tyk):9.1f}{med(inne):9.1f}{faza_inne:10.1f}'
              f'{(sum(tv) / len(tv)) if tv else math.nan:7.1f}')
    print('\nreszta = delta_k - przesunięcie końcowe [ms]; „r. tyk.” / „r. inne” = mediana reszty dla '
          'odczytów przy tyknięciu timera / pozostałych; „faza inne” = mediana fazy pozostałych [ms]')


if __name__ == '__main__':
    main()