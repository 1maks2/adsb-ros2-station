#!/usr/bin/env python3
"""Zestawienie godzinowe sesji (do tab:bateria_obserwacje) i chwila maks. temperatury.

Uzycie (po analiza_sesji.py, czyta CSV z wyniki/<ID>/dane/):
    python tabela_godzinowa.py wyniki/R-04/dane

Dla kazdej pelnej godziny od poczatku nagrania: temperatura CPU srednia i maks.,
liczba roznych statkow powietrznych (ICAO w /aircraft/state), ramki na sekunde.
Nie wypisuje zadnych wspolrzednych.
"""
import csv
import os
import sys
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

STREFA = ZoneInfo('Europe/Warsaw')


def wczytaj(sciezka, kolumny):
    if not os.path.exists(sciezka):
        return []
    with open(sciezka, encoding='utf-8') as f:
        return [{k: r[k] for k in kolumny} for r in csv.DictReader(f)]


def lokalny(t):
    return datetime.fromtimestamp(t, STREFA).strftime('%d.%m %H:%M:%S')


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    d = sys.argv[1]
    temp = [(float(r['t_log']), float(r['temp']))
            for r in wczytaj(os.path.join(d, 'temp_cpu.csv'), ['t_log', 'temp'])]
    stan = [(float(r['t_log']), r['icao'])
            for r in wczytaj(os.path.join(d, 'stan.csv'), ['t_log', 'icao'])]
    ramki = [float(r['t_log']) for r in wczytaj(os.path.join(d, 'ramki.csv'), ['t_log'])]
    if not temp:
        print('Brak temp_cpu.csv w', d)
        sys.exit(1)
    t0 = temp[0][0]

    print('Najwyzsze temperatury (czas polski):')
    for t, v in sorted(temp, key=lambda x: -x[1])[:5]:
        print(f'  {lokalny(t)}  ({(t - t0) / 60:6.1f} min od startu nagrania)  {v:.1f} °C')

    godz_t = defaultdict(list)
    godz_icao = defaultdict(set)
    godz_ramki = defaultdict(int)
    for t, v in temp:
        godz_t[int((t - t0) // 3600)].append(v)
    for t, icao in stan:
        godz_icao[int((t - t0) // 3600)].add(icao)
    for t in ramki:
        godz_ramki[int((t - t0) // 3600)] += 1

    print('\nGodzina od startu | od (czas polski) | T_sr [°C] | T_max [°C] | statki | ramki/s')
    for h in sorted(godz_t):
        v = godz_t[h]
        print(f'{h:>17} | {lokalny(t0 + h * 3600)[6:]:>17} | {sum(v) / len(v):9.1f} | '
              f'{max(v):10.1f} | {len(godz_icao[h]):6d} | {godz_ramki[h] / (len(v) or 1):7.1f}')


if __name__ == '__main__':
    main()