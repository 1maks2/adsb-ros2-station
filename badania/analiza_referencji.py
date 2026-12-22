#!/usr/bin/env python3
"""Jakość danych referencyjnych i ograniczenia stacji (rozdział 6, wskaźniki W11-W15).

Liczy z wyników analiza_sesji.py (bez ponownego dekodowania, poza NACp):
  W11  częstość aktualizacji pozycji i udział VERIFIED w funkcji odległości,
  W12  błąd interpolacji pozycji między aktualizacjami (pozycja między dwiema
       sąsiednimi pozycjami VERIFIED porównana z rzeczywistą, rozdzielona na
       przedziały długości przerwy),
  W13  odległość od stacji, w której statek ma pierwszą pozycję VERIFIED, oraz
       czy pozycja była potwierdzona przed wejściem do strefy odniesienia,
  W14  dokładność pozycji deklarowana przez statki (NACp z wiadomości TC 31),
  W15  opóźnienie wewnętrzne stacji: od znacznika czasu wyniku do zapisu przez
       rosbag2 (/aircraft/state) oraz od odczytu zdania RMC do zapisu
       (/gps/time_ref).

Uruchomienie (na RPi, w ~/badania-venv, z folderu ~/ros2_sdr/badania):
  python analiza_referencji.py wyniki/R-05
  python analiza_referencji.py wyniki/R-08 --strefa 25

Wynik: wyniki/<id>/referencja/ (podsumowanie_referencji.json, CSV, wykresy PDF/PNG)
"""
import argparse
import math
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import common  # noqa: E402

VER = 3
PRZEDZIALY_ODL = [0, 10, 20, 40, 80, 160, math.inf]
PRZEDZIALY_PRZERWY = [0, 1.5, 2.5, 4, 7, 15, 30]
MAKS_PRZERWA_TOR = 60.0     # dłuższa przerwa = nowe pojawienie się statku
# DO-260B: NACp -> górna granica błędu poziomego EPU (95 %) [m]; źródło do sprawdzenia: Sun 2021
EPU_M = {11: 3, 10: 10, 9: 30, 8: 92.6, 7: 185.2, 6: 555.6, 5: 926, 4: 1852,
         3: 3704, 2: 7408, 1: 18520}


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return math.nan


def etykieta(lo, hi, jedn):
    lo_s = f'{lo:g}'.replace('.', ',')
    if math.isinf(hi):
        return f'> {lo_s} {jedn}'
    return f'{lo_s}–{f"{hi:g}".replace(".", ",")} {jedn}'


def przedzial(x, granice):
    for i in range(len(granice) - 1):
        if granice[i] <= x < granice[i + 1]:
            return i
    return None


def wczytaj_pozycje(path):
    tory = defaultdict(list)
    for r in common.read_csv(path):
        p = {'t': f(r['t_log']), 'q': int(f(r['jakosc'])) if r['jakosc'] else 0,
             'e': f(r['e_km']) * 1000, 'n': f(r['n_km']) * 1000,
             'odl_km': f(r['odl_pozioma']) / 1000}
        if not math.isnan(p['t']) and not math.isnan(p['e']):
            tory[r['icao']].append(p)
    for v in tory.values():
        v.sort(key=lambda p: p['t'])
    return tory


def w11_aktualizacja(tory):
    przerwy = defaultdict(list)
    poz = defaultdict(lambda: [0, 0])
    statki = defaultdict(set)
    for icao, tor in tory.items():
        for p in tor:
            i = przedzial(p['odl_km'], PRZEDZIALY_ODL)
            if i is None:
                continue
            poz[i][0] += 1
            poz[i][1] += p['q'] == VER
            statki[i].add(icao)
        for a, b in zip(tor, tor[1:]):
            g = b['t'] - a['t']
            i = przedzial(b['odl_km'], PRZEDZIALY_ODL)
            if 0 < g <= MAKS_PRZERWA_TOR and i is not None:
                przerwy[i].append(g)
    wyn = []
    for i in range(len(PRZEDZIALY_ODL) - 1):
        g = przerwy.get(i, [])
        n, nv = poz[i]
        wyn.append({'odleglosc': etykieta(PRZEDZIALY_ODL[i], PRZEDZIALY_ODL[i + 1], 'km'),
                    'statki': len(statki[i]), 'pozycje': n,
                    'okres_mediana_s': common.percentile(g, 50) if g else math.nan,
                    'okres_p95_s': common.percentile(g, 95) if g else math.nan,
                    'przerwy_pow_2s_proc': 100 * sum(x > 2 for x in g) / len(g) if g else math.nan,
                    'przerwy_pow_5s_proc': 100 * sum(x > 5 for x in g) / len(g) if g else math.nan,
                    'eta_V_proc': 100 * nv / n if n else math.nan})
    return wyn


def w12_interpolacja(tory):
    bledy = defaultdict(list)
    wszystkie = []
    for tor in tory.values():
        v = [p for p in tor if p['q'] == VER]
        for a, b, c in zip(v, v[1:], v[2:]):
            g = c['t'] - a['t']
            if not (0 < g <= PRZEDZIALY_PRZERWY[-1]):
                continue
            w = (b['t'] - a['t']) / g
            e = a['e'] + w * (c['e'] - a['e'])
            n = a['n'] + w * (c['n'] - a['n'])
            err = math.hypot(e - b['e'], n - b['n'])
            i = przedzial(g, PRZEDZIALY_PRZERWY)
            if i is not None:
                bledy[i].append(err)
                wszystkie.append((g, err))
    wyn = []
    for i in range(len(PRZEDZIALY_PRZERWY) - 1):
        x = bledy.get(i, [])
        wyn.append({'przerwa': etykieta(PRZEDZIALY_PRZERWY[i], PRZEDZIALY_PRZERWY[i + 1], 's'),
                    'srodek_s': (PRZEDZIALY_PRZERWY[i] + PRZEDZIALY_PRZERWY[i + 1]) / 2,
                    'n': len(x),
                    'blad_mediana_m': common.percentile(x, 50) if x else math.nan,
                    'blad_p95_m': common.percentile(x, 95) if x else math.nan,
                    'blad_max_m': max(x) if x else math.nan})
    return wyn, wszystkie


def w13_odleglosc_verified(tory, strefa_km):
    statki = []
    for icao, tor in tory.items():
        pv = next((p for p in tor if p['q'] == VER), None)
        d_min = min(p['odl_km'] for p in tor)
        wejscie = next((p for p in tor if p['odl_km'] <= strefa_km), None)
        statki.append({'icao': icao,
                       'odl_pierwszej_VER_km': pv['odl_km'] if pv else math.nan,
                       'odl_min_km': d_min,
                       'w_strefie': wejscie is not None,
                       'pierwsza_poz_w_strefie': tor[0]['odl_km'] <= strefa_km,
                       'opoznienie_VER_po_wejsciu_s': (pv['t'] - wejscie['t'])
                       if (pv and wejscie and pv['t'] > wejscie['t']) else math.nan,
                       'VER_przed_strefa': (pv is not None and wejscie is not None
                                            and pv['t'] <= wejscie['t']),
                       'zapas_s': (wejscie['t'] - pv['t']) if (pv and wejscie) else math.nan})
    return statki


def w14_nacp(ramki_path):
    import pyModeS as pms
    ost = defaultdict(Counter)
    if not os.path.exists(ramki_path):
        return {}
    for r in common.read_csv(ramki_path):
        h = r.get('ramka', '').strip().lstrip('*').rstrip(';').upper()
        if len(h) != 28:
            continue
        try:
            if (int(h[:2], 16) >> 3) != 17 or (int(h[8:10], 16) >> 3) != 31:
                continue
            d = dict(pms.decode(h))
        except Exception:
            continue
        if not d.get('crc_valid') or d.get('version', 0) < 1 or d.get('nac_p') is None:
            continue
        ost[d['icao']][d['nac_p']] += 1
    return {icao: c.most_common(1)[0][0] for icao, c in ost.items()}


def w15_opoznienia(dane_dir):
    wyn = {}
    stan = os.path.join(dane_dir, 'stan.csv')
    if os.path.exists(stan):
        x = []
        for r in common.read_csv(stan):
            t_log, st, off = f(r['t_log']), f(r['stamp']), f(r['clock_offset'])
            if r.get('time_source') in ('1', '1.0') and not math.isnan(off):
                st -= off
            if not (math.isnan(t_log) or math.isnan(st)):
                x.append(1000 * (t_log - st))
        wyn['aircraft_state_ms'] = common.stats(x) if x else {}
        if x:
            wyn['aircraft_state_ms']['p99'] = common.percentile(x, 99)
    cg = os.path.join(dane_dir, 'czas_gps.csv')
    if os.path.exists(cg):
        x = [1000 * (f(r['t_log']) - f(r['stamp'])) for r in common.read_csv(cg)]
        x = [v for v in x if not math.isnan(v)]
        wyn['gps_time_ref_ms'] = common.stats(x) if x else {}
        if x:
            wyn['gps_time_ref_ms']['p99'] = common.percentile(x, 99)
    return wyn


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('wyniki', help='folder wyników analiza_sesji.py, np. wyniki/R-05')
    ap.add_argument('--strefa', type=float, default=25.0,
                    help='promień strefy odniesienia [km] (domyślnie 25)')
    ap.add_argument('--bez-nacp', action='store_true', help='pomiń dekodowanie NACp (szybciej)')
    a = ap.parse_args()
    rid = os.path.basename(os.path.normpath(a.wyniki))
    poz_path = os.path.join(a.wyniki, 'csv', 'pozycje_odtworzone.csv')
    if not os.path.exists(poz_path):
        sys.exit(f'Brak {poz_path} - najpierw uruchom analiza_sesji.py dla tej sesji.')
    out = common.ensure_dir(os.path.join(a.wyniki, 'referencja'))
    tory = wczytaj_pozycje(poz_path)
    print(f'=== {rid}: {len(tory)} statków z pozycją ===')

    w11 = w11_aktualizacja(tory)
    common.write_csv(os.path.join(out, f'aktualizacja_odleglosc_{rid}.csv'), w11)
    print('\nW11 aktualizacja a odległość:')
    print(f'{"odległość":<14}{"statki":>7}{"okres med":>10}{"P95":>7}{">2 s":>7}{">5 s":>7}{"eta_V":>8}')
    for r in w11:
        print(f'{r["odleglosc"]:<14}{r["statki"]:>7}{common.fmt(r["okres_mediana_s"], 2):>10}'
              f'{common.fmt(r["okres_p95_s"], 1):>7}{common.fmt(r["przerwy_pow_2s_proc"], 1):>7}'
              f'{common.fmt(r["przerwy_pow_5s_proc"], 1):>7}{common.fmt(r["eta_V_proc"], 1):>8}')

    w12, pary = w12_interpolacja(tory)
    common.write_csv(os.path.join(out, f'interpolacja_{rid}.csv'), w12)
    print('\nW12 błąd interpolacji (pozycja środkowa z dwóch sąsiednich VERIFIED):')
    print(f'{"przerwa":<12}{"n":>8}{"mediana [m]":>13}{"P95 [m]":>10}{"maks [m]":>10}')
    for r in w12:
        print(f'{r["przerwa"]:<12}{r["n"]:>8}{common.fmt(r["blad_mediana_m"], 1):>13}'
              f'{common.fmt(r["blad_p95_m"], 1):>10}{common.fmt(r["blad_max_m"], 0):>10}')

    w13 = w13_odleglosc_verified(tory, a.strefa)
    common.write_csv(os.path.join(out, f'odleglosc_verified_{rid}.csv'), w13)
    dv = [s['odl_pierwszej_VER_km'] for s in w13 if not math.isnan(s['odl_pierwszej_VER_km'])]
    wst = [s for s in w13 if s['w_strefie']]
    wewn = [s for s in wst if s['pierwsza_poz_w_strefie']]
    wst = [s for s in wst if not s['pierwsza_poz_w_strefie']]
    przed = [s for s in wst if s['VER_przed_strefa']]
    zap = [s['zapas_s'] for s in przed]
    pozno = [s['opoznienie_VER_po_wejsciu_s'] for s in wst + wewn
             if not math.isnan(s['opoznienie_VER_po_wejsciu_s'])]
    print(f'\nW13 pierwsza pozycja VERIFIED: mediana odległości '
          f'{common.fmt(common.percentile(dv, 50), 0)} km (P10 {common.fmt(common.percentile(dv, 10), 0)}'
          f', P90 {common.fmt(common.percentile(dv, 90), 0)} km)')
    print(f'    strefa {common.fmt(a.strefa, 0)} km: pierwsza pozycja już w strefie (np. start, '
          f'późne wykrycie): {len(wewn)} statków')
    print(f'    wleciało z zewnątrz {len(wst)} statków, z pozycją VERIFIED przed wejściem {len(przed)} '
          f'({common.fmt(100 * len(przed) / len(wst), 1) if wst else "-"} %), zapas czasu mediana '
          f'{common.fmt(common.percentile(zap, 50), 0) if zap else "-"} s')
    print(f'    pozostałe: VERIFIED po wejściu do strefy, opóźnienie mediana '
          f'{common.fmt(common.percentile(pozno, 50), 0) if pozno else "-"} s (P90 '
          f'{common.fmt(common.percentile(pozno, 90), 0) if pozno else "-"} s); bez VERIFIED w ogóle: '
          f'{sum(1 for s in wst + wewn if math.isnan(s["odl_pierwszej_VER_km"]))}')

    nacp = {} if a.bez_nacp else w14_nacp(os.path.join(a.wyniki, 'dane', 'ramki.csv'))
    rozk = Counter(nacp.values())
    if nacp:
        common.write_csv(os.path.join(out, f'nacp_{rid}.csv'),
                         [{'nacp': k, 'epu_m': EPU_M.get(k, ''), 'statki': v}
                          for k, v in sorted(rozk.items(), reverse=True)])
        print(f'\nW14 NACp ({len(nacp)} statków z wiadomością TC 31, wersja ADS-B >= 1):')
        for k, v in sorted(rozk.items(), reverse=True):
            epu = EPU_M.get(k)
            opis = f'EPU < {common.fmt(epu, 0)} m' if epu else 'dokładność nieznana'
            print(f'    NACp {k:>2} ({opis}): '
                  f"{v} ({common.fmt(100 * v / len(nacp), 1)} %)")

    w15 = w15_opoznienia(os.path.join(a.wyniki, 'dane'))
    for k, s in w15.items():
        if s:
            print(f'\nW15 {k}: mediana {common.fmt(s["mediana"], 1)} ms, P95 '
                  f'{common.fmt(s["p95"], 1)} ms, P99 {common.fmt(s["p99"], 1)} ms, '
                  f'maks. {common.fmt(s["max"], 0)} ms')

    common.write_json(os.path.join(out, 'podsumowanie_referencji.json'), {
        'id': rid, 'strefa_km': a.strefa, 'W11': w11, 'W12': w12,
        'W13': {'odl_pierwszej_VER_mediana_km': common.percentile(dv, 50) if dv else math.nan,
                'odl_pierwszej_VER_p10_km': common.percentile(dv, 10) if dv else math.nan,
                'odl_pierwszej_VER_p90_km': common.percentile(dv, 90) if dv else math.nan,
                'statki_z_zewnatrz': len(wst), 'VER_przed_strefa': len(przed),
                'statki_pierwsza_poz_w_strefie': len(wewn),
                'opoznienie_VER_po_wejsciu_mediana_s': common.percentile(pozno, 50) if pozno else math.nan,
                'zapas_mediana_s': common.percentile(zap, 50) if zap else math.nan},
        'W14_nacp': {str(k): v for k, v in rozk.items()},
        'W15': w15})

    plt = common.setup_matplotlib()
    # W11
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(common.SZER_PELNA, 2.6))
    lab = [r['odleglosc'].replace(' km', '') for r in w11]
    x = list(range(len(w11)))
    med = [r['okres_mediana_s'] for r in w11]
    p95 = [r['okres_p95_s'] for r in w11]
    ax1.bar(x, med, color=common.KOLORY['VERIFIED'], label='mediana')
    ax1.plot(x, p95, 'o', color=common.KOLORY['linia'], ms=4, label='P95')
    ax1.set_ylabel('Okres aktualizacji [s]')
    ax1.legend(fontsize=8)
    ax2.bar(x, [r['eta_V_proc'] for r in w11], color=common.KOLORY['akcent'])
    ax2.set_ylabel(r'$\eta_V$ [%]')
    ax2.set_ylim(0, 105)
    for ax in (ax1, ax2):
        ax.set_xticks(x)
        ax.set_xticklabels(lab, fontsize=8)
        ax.set_xlabel('Odległość od stacji [km]')
        common.comma_axes(ax, x=False)
    fig.tight_layout()
    common.save_fig(fig, os.path.join(out, f'rys_aktualizacja_odleglosc_{rid}'))
    # W12
    if pary:
        fig, ax = plt.subplots(figsize=(common.SZER_PELNA, 2.6))
        ax.scatter([g for g, _ in pary], [max(e, 0.1) for _, e in pary], s=3, alpha=0.25,
                   color=common.KOLORY['brak'], label='pojedyncze pozycje')
        ok = [r for r in w12 if r['n'] >= 5]
        ax.plot([r['srodek_s'] for r in ok], [r['blad_mediana_m'] for r in ok], 'o-',
                color=common.KOLORY['VERIFIED'], label='mediana')
        ax.plot([r['srodek_s'] for r in ok], [r['blad_p95_m'] for r in ok], 's--',
                color=common.KOLORY['LOCAL'], label='P95')
        for epu, opis in ((10, 'NACp 10: 10 m'), (30, 'NACp 9: 30 m')):
            ax.axhline(epu, color=common.KOLORY['linia'], ls=':', lw=0.8)
            ax.text(0.99, epu * 1.08, opis, transform=ax.get_yaxis_transform(), ha='right',
                    va='bottom', fontsize=7, color=common.KOLORY['linia'])
        ax.set_yscale('log')
        from matplotlib.ticker import FuncFormatter
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _p: f'{v:g}'.replace('.', ',')))
        ax.set_xlabel('Odstęp między sąsiednimi pozycjami VERIFIED [s]')
        ax.set_ylabel('Błąd interpolacji [m]')
        ax.set_xlim(0, min(PRZEDZIALY_PRZERWY[-1], math.ceil(max(g for g, _ in pary)) + 1))
        ax.legend(fontsize=8)
        common.comma_axes(ax, y=False)
        common.save_fig(fig, os.path.join(out, f'rys_interpolacja_{rid}'))
    # W13
    if dv:
        fig, ax = plt.subplots(figsize=(common.SZER_PELNA, 2.6))
        top = max(dv)
        kosze = [10 * k for k in range(int(top // 10) + 2)]
        ax.hist(dv, bins=kosze, color=common.KOLORY['VERIFIED'], edgecolor='white')
        ax.axvline(a.strefa, color=common.KOLORY['linia'], ls='--', lw=1)
        ax.text(a.strefa, ax.get_ylim()[1] * 0.95, f' strefa {a.strefa:g} km', fontsize=8,
                va='top')
        ax.set_xlabel('Odległość statku od stacji przy pierwszej pozycji VERIFIED [km]')
        ax.set_ylabel('Liczba statków')
        from matplotlib.ticker import MaxNLocator
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        common.comma_axes(ax)
        common.save_fig(fig, os.path.join(out, f'rys_odleglosc_verified_{rid}'))
    # W14
    if rozk:
        fig, ax = plt.subplots(figsize=(common.SZER_PELNA, 2.4))
        ks = sorted(rozk, reverse=True)
        ax.bar(range(len(ks)), [100 * rozk[k] / len(nacp) for k in ks], color=common.KOLORY['akcent'])
        ax.set_xticks(range(len(ks)))
        ax.set_xticklabels([f'{k}\n< {common.fmt(EPU_M[k], 0)} m' if k in EPU_M else f'{k}\nnieznany'
                            for k in ks], fontsize=8)
        ax.set_xlabel('Kategoria NACp i odpowiadający jej błąd poziomy EPU (95 %)')
        ax.set_ylabel('Udział statków [%]')
        common.comma_axes(ax, x=False)
        common.save_fig(fig, os.path.join(out, f'rys_nacp_{rid}'))
    print(f'\nZapisano w {out}')


if __name__ == '__main__':
    main()