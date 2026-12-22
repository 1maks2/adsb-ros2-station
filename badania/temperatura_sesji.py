#!/usr/bin/env python3
"""Temperatura CPU i podnapięcie z sesji rosbag2 (MCAP) - bez ROS 2.

Czyta tylko tematy /system/cpu_temp i /system/undervoltage (bez lokalizacji
stacji), wypisuje podsumowanie co 10 minut i zapisuje plik CSV.
Działa także na sesji, która wciąż się nagrywa (niedokończony ostatni plik
jest czytany do miejsca, w którym się urywa).

Wymaga: pip install mcap mcap-ros2-support

Uruchomienie:
  python3 temperatura_sesji.py <folder_sesji> [plik_wyjściowy.csv]
"""
import csv
import glob
import os
import re
import statistics
import sys

from mcap.reader import NonSeekingReader
from mcap_ros2.decoder import DecoderFactory

TEMATY = ['/system/cpu_temp', '/system/undervoltage']


def pliki_sesji(folder):
    def nr(p):
        m = re.search(r'_(\d+)\.mcap$', p)
        return int(m.group(1)) if m else 0
    return sorted(glob.glob(os.path.join(folder, '*.mcap')), key=nr)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    folder = sys.argv[1].rstrip('/')
    wyj = sys.argv[2] if len(sys.argv) > 2 else os.path.basename(folder) + '_temp.csv'
    pliki = pliki_sesji(folder)
    if not pliki:
        sys.exit(f'Brak plików .mcap w {folder}')

    temp = []      # (t_log [s], temperatura [°C])
    niskie = []    # (t_log [s], 0/1)
    for p in pliki:
        try:
            with open(p, 'rb') as f:
                r = NonSeekingReader(f, decoder_factories=[DecoderFactory()])
                for _, kanal, wiad, msg in r.iter_decoded_messages(topics=TEMATY):
                    t = wiad.log_time / 1e9
                    if kanal.topic == '/system/cpu_temp':
                        temp.append((t, msg.temperature))
                    else:
                        niskie.append((t, int(msg.data)))
        except Exception as e:  # niedokończony / ucięty plik
            print(f'[uwaga] {os.path.basename(p)}: odczyt przerwany ({type(e).__name__}) '
                  f'- używam danych do tego miejsca')

    if not temp:
        sys.exit('Brak wiadomości /system/cpu_temp w sesji')

    with open(wyj, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['t_log', 'minuty_od_startu', 'temp'])
        t0 = temp[0][0]
        for t, v in temp:
            w.writerow([f'{t:.3f}', f'{(t - t0) / 60:.3f}', f'{v:.2f}'])

    t0 = temp[0][0]
    czas_min = (temp[-1][0] - t0) / 60
    print(f'Sesja: {os.path.basename(folder)}   plików: {len(pliki)}   '
          f'pomiarów: {len(temp)}   czas: {czas_min:.0f} min')
    print()
    print(' minuty    śr. [°C]  min   maks')
    okno = 10
    k = 0
    while k * okno < czas_min + 1e-9:
        v = [x for t, x in temp if k * okno <= (t - t0) / 60 < (k + 1) * okno]
        if v:
            print(f'{k*okno:4d}-{(k+1)*okno:<4d}  {statistics.mean(v):6.1f}  '
                  f'{min(v):5.1f}  {max(v):5.1f}')
        k += 1
    wszystkie = [x for _, x in temp]
    ost = [x for t, x in temp if t >= temp[-1][0] - 30 * 60]
    print()
    print(f'Cała sesja: śr. {statistics.mean(wszystkie):.1f} °C, '
          f'min {min(wszystkie):.1f} °C, maks {max(wszystkie):.1f} °C')
    print(f'Ostatnie 30 min (temperatura ustalona): śr. {statistics.mean(ost):.1f} °C, '
          f'maks {max(ost):.1f} °C')
    if niskie:
        n = sum(v for _, v in niskie)
        print(f'Podnapięcie: {n} z {len(niskie)} sekund' + ('' if n else ' (brak)'))
    print(f'\nZapisano: {wyj}')


if __name__ == '__main__':
    main()