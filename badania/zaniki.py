#!/usr/bin/env python3
"""Zaniki pozycji bliskich statków powietrznych - kiedy, gdzie i dlaczego.

Zanik = brak nowej pozycji przez ponad --przerwa s, gdy ostatnia pozycja była
bliżej niż --strefa km (odległość po ziemi). Dla każdego zaniku liczone są
ramki Mode S tego samego adresu ICAO odebrane w czasie przerwy:
  dużo ramek -> odbiór był, zabrakło pozycji,
  0 ramek    -> stacja przestała odbierać sygnał.

  python zaniki.py <folder sesji MCAP> [--strefa 40] [--przerwa 30]
"""
import argparse
import bisect
import math
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib.bagio import iter_messages  # noqa: E402


def reszta(h):
    """Reszta CRC-24 ramki Mode S (0 dla poprawnej DF17)."""
    v, n = int(h, 16), len(h) * 4
    for i in range(n - 1, 23, -1):
        if v >> i & 1:
            v ^= 0x1FFF409 << (i - 24)
    return v


def adres(h):
    if len(h) not in (14, 28):
        return None
    df = int(h[:2], 16) >> 3
    if df in (11, 17, 18):
        return h[2:8]
    if df in (0, 4, 5, 16, 20, 21):
        return f'{reszta(h):06X}'
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('sesja')
    ap.add_argument('--strefa', type=float, default=40.0)
    ap.add_argument('--przerwa', type=float, default=30.0)
    a = ap.parse_args()

    pozycje, ramki, znak, ost = defaultdict(list), defaultdict(list), {}, {}
    t0 = tk = None
    print('Czytam nagranie...', flush=True)
    for topic, t, m in iter_messages(a.sesja, ['/aircraft/state', '/aircraft/frames']):
        t0 = t if t0 is None else t0
        tk = t
        if topic == '/aircraft/frames':
            i = adres(m.data.strip().strip('*;').upper())
            if i:
                ramki[i].append(t)
            continue
        if m.callsign.strip():
            znak[m.icao] = m.callsign.strip()
        ps = (m.position_stamp.sec, m.position_stamp.nanosec)
        if not m.position_quality or not math.isfinite(m.elevation) or ost.get(m.icao) == ps:
            continue
        ost[m.icao] = ps
        pozycje[m.icao].append((t, m.ground_distance / 1000, m.altitude / 1000,
                                m.elevation, m.position_quality))
    if t0 is None:
        sys.exit('Brak danych w sesji.')

    zan, bliskie = [], 0
    for icao, p in pozycje.items():
        if min(x[1] for x in p) <= a.strefa:
            bliskie += 1
        for k, x in enumerate(p):
            nast = p[k + 1] if k + 1 < len(p) else None
            koniec = nast[0] if nast else tk
            if x[1] > a.strefa or koniec - x[0] <= a.przerwa:
                continue
            f = ramki.get(icao.upper(), [])
            w60 = bisect.bisect_right(f, x[0] + 60) - bisect.bisect_right(f, x[0] + 0.01)
            przed = bisect.bisect_right(f, x[0]) - bisect.bisect_right(f, x[0] - 60)
            zan.append((x, icao, koniec - x[0] if nast else None, przed, w60,
                        sum(1 for y in p if y[4] == 3)))
    zan.sort(key=lambda z: z[0][0])

    print(f'\nStatki blizej niz {a.strefa:g} km: {bliskie}, zaniki > {a.przerwa:g} s: {len(zan)}')
    print('Ramki: wszystkie ramki Mode S tego statku w 60 s przed zanikiem i w 60 s po nim\n')
    print(f'{"minuta":>6} {"statek":<9}{"odl[km]":>8}{"wys[km]":>8}{"elew[st]":>9}'
          f'{"przerwa[s]":>11}{"ramki przed/po":>16}{"  VERIFIED"}')
    for (t, d, h, el, _), icao, dl, przed, po, ver in zan:
        print(f'{(t - t0) / 60:6.1f} {znak.get(icao, icao):<9}{d:8.1f}{h:8.1f}{el:9.1f}'
              f'{"nie wrocil" if dl is None else format(dl, ".0f"):>11}'
              f'{f"{przed}/{po}":>16}  {"tak" if ver else "NIGDY"}')
    print('\nZaniki wedlug elewacji (kat nad horyzontem):')
    for lo, hi in ((-90, 3), (3, 10), (10, 30), (30, 60), (60, 91)):
        z = [q for q in zan if lo <= q[0][3] < hi]
        n = sum(1 for p in pozycje.values() for x in p if x[1] <= a.strefa and lo <= x[3] < hi)
        cicho = sum(1 for q in z if q[4] <= 2)
        print(f'  {max(lo, 0):>2}-{min(hi, 90):<2} st: zanikow {len(z):3d}, w tym cisza radiowa {cicho:3d},'
              f' pozycji w tym przedziale {n}')


if __name__ == '__main__':
    main()