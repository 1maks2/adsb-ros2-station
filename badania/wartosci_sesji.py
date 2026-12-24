#!/usr/bin/env python3
"""Wypisuje z podsumowanie.json wartości potrzebne do tabel rozdziału 6.

Uruchomienie (z folderu ~/ros2_sdr/badania):
  python wartosci_sesji.py wyniki/R-05 wyniki/R-07 wyniki/R-08
"""
import json
import os
import sys


def g(d, *klucze):
    for k in klucze:
        if not isinstance(d, dict) or k not in d:
            return None
        d = d[k]
    return d


def fm(x, n=2):
    if x is None:
        return '--'
    if isinstance(x, (int, float)):
        return f'{x:.{n}f}'.replace('.', ',')
    return str(x)


def main():
    for p in sys.argv[1:]:
        plik = os.path.join(p, 'podsumowanie.json')
        if not os.path.exists(plik):
            print(f'\n=== {p}: brak podsumowanie.json (uruchom analiza_sesji.py) ===')
            continue
        with open(plik, encoding='utf-8') as f:
            r = json.load(f)
        cz = r.get('czas', {})
        h = r.get('czas_trwania_h') or 0
        ramki = g(r, 'ramki', 'ramki') or 0
        print(f"\n=== {r.get('id')} ===")
        print(f"czas trwania [h]          {fm(h)}")
        print(f"MB/h                      {fm(r.get('MB_na_h'), 1)}")
        print(f"ramki / DF17              {ramki} / {g(r, 'ramki', 'df17')}"
              f"  ({fm(ramki / (h * 3600) if h else None, 1)} ramek/s)")
        print(f"statki DF17/poz/VER       {r.get('statki_df17')} / {r.get('statki_z_pozycja')}"
              f" / {r.get('statki_verified')}")
        print(f"kappa dek/dump1090 [%]    {fm(r.get('W4_kappa_dek_proc'), 1)} / "
              f"{fm(r.get('W4_kappa_sbs_proc'), 1)}")
        print(f"eta_V / eta_R [%]         {fm(r.get('W2_eta_V_proc'), 1)} / "
              f"{fm(r.get('W2_eta_R_proc'), 2)}")
        print(f"T1 L / V / SBS [s]        {fm(r.get('W3_T1_local_s_mediana'))} / "
              f"{fm(r.get('W3_T1_verified_s_mediana'), 1)} / {fm(r.get('W3_T1_sbs_s_mediana'), 1)}")
        print(f"okres aktualizacji [s]    {fm(r.get('W6_okres_aktualizacji_mediana_s'))}")
        print(f"roznica dump1090 med/P95  {fm(g(r, 'W1_sbs', 'mediana'))} / {fm(g(r, 'W1_sbs', 'p95'))}"
              f"  (<1 m: {fm(r.get('W1_sbs_ponizej_1m_proc'), 2)} %)")
        print(f"zasieg max / P95 [km]     {fm(r.get('W7_zasieg_max_km'), 0)} / "
              f"{fm(r.get('W7_zasieg_p95_km'), 0)}")
        print(f"czas GPS dostepny         {cz.get('dostepny')}")
        print(f"delta / sigma [s]         {fm(cz.get('delta_hat'), 3)} / {fm(cz.get('sigma'), 3)}")
        print(f"skoki                     {[(round(s.get('od_startu_min', 0), 1), round(s.get('skok_s', 0), 3)) for s in cz.get('skoki', [])]}")
        print(f"korekta zywo vs zmienne  {fm(r.get('korekta_na_zywo_blad_mediana_s'), 4)} / "
              f"{fm(r.get('korekta_na_zywo_blad_max_s'), 4)}")
        print(f"zmiana przesuniecia [ms]  {fm(1000 * cz['zmiana_przesuniecia_s'] if cz.get('zmiana_przesuniecia_s') is not None else None, 1)}"
              f"  (blad jednego przesuniecia maks. "
              f"{fm(1000 * cz['blad_stalego_przesuniecia_max_s'] if cz.get('blad_stalego_przesuniecia_max_s') is not None else None, 1)} ms, "
              f"na zywo vs stale med/max {fm(r.get('korekta_na_zywo_vs_stala_mediana_s'), 4)} / "
              f"{fm(r.get('korekta_na_zywo_vs_stala_max_s'), 4)} s)")
        print(f"eta_GPS [%]               {fm(r.get('eta_gps_proc'), 1)}  (najdluzsza przerwa "
              f"{fm(r.get('gps_najdluzsza_przerwa_s'), 0)} s, stan z czasem GPS "
              f"{fm(r.get('stan_z_czasem_gps_proc'), 1)} %)")
        print(f"temp max / sr [C]         {fm(r.get('temp_max'), 1)} / {fm(r.get('temp_sr'), 1)}")
        print(f"niskie napiecie           {r.get('niskie_napiecie_zdarzenia')}")
        print(f"metadata.yaml             {r.get('metadata_yaml')}")


if __name__ == '__main__':
    main()