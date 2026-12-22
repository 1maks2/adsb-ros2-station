#!/usr/bin/env python3
"""Sprawdzenie czasu UTC z modulu GPS (pomiar zjawiska F1: skok czasu o 2 s).

Uzycie (na RPi, przy zatrzymanej usludze ros2-adsb, z NTP):
    sudo ~/badania-venv/bin/python sprawdz_gps_ubx.py info
    sudo ~/badania-venv/bin/python sprawdz_gps_ubx.py zimny_start
    sudo ~/badania-venv/bin/python sprawdz_gps_ubx.py obserwuj 30

info        - pyta modul o typ (u-blox: UBX MON-VER; inne: PMTK605, PCAS06)
zimny_start - kasuje pamiec modulu (efemerydy, almanach, parametry UTC)
obserwuj N  - przez N minut co sekunde wypisuje: czas RMC minus zegar RPi,
              a dla u-blox takze leapS, leapSValid i validUTC

Kolumna RMC-zegar: czas z RMC minus zegar RPi (NTP) w chwili odbioru zdania.
Poprawny czas daje okolo -0,15 s (opoznienie zdania). Okolo +1,85 s oznacza,
ze modul wyprzedza UTC o 2 s.
"""
import struct
import sys
import time
from datetime import datetime, timezone

import serial

PORT = '/dev/ttyAMA0'
BAUD = 9600


def ubx_frame(cls, mid, payload=b''):
    body = bytes([cls, mid]) + struct.pack('<H', len(payload)) + payload
    a = b = 0
    for x in body:
        a = (a + x) & 0xFF
        b = (b + a) & 0xFF
    return b'\xb5\x62' + body + bytes([a, b])


def nmea_cmd(text):
    cs = 0
    for ch in text.encode('ascii'):
        cs ^= ch
    return f'${text}*{cs:02X}\r\n'.encode('ascii')


class Strumien:
    """Rozdziela strumien bajtow na ramki UBX i zdania NMEA."""

    def __init__(self, port):
        self.port = port
        self.buf = b''

    def czytaj(self, timeout=1.0):
        koniec = time.monotonic() + timeout
        wyniki = []
        while time.monotonic() < koniec:
            dane = self.port.read(self.port.in_waiting or 1)
            t = time.time()
            if dane:
                self.buf += dane
            wyniki += self._parsuj(t)
            if wyniki:
                return wyniki
        return wyniki

    def _parsuj(self, t):
        wyniki = []
        while True:
            i_ubx = self.buf.find(b'\xb5\x62')
            i_nmea = self.buf.find(b'$')
            kandydaci = [i for i in (i_ubx, i_nmea) if i >= 0]
            if not kandydaci:
                self.buf = self.buf[-1:] if self.buf.endswith(b'\xb5') else b''
                return wyniki
            i = min(kandydaci)
            self.buf = self.buf[i:]
            if self.buf.startswith(b'\xb5\x62'):
                if len(self.buf) < 6:
                    return wyniki
                n = struct.unpack('<H', self.buf[4:6])[0]
                if n > 1024:
                    self.buf = self.buf[2:]
                    continue
                if len(self.buf) < 8 + n:
                    return wyniki
                ramka = self.buf[:8 + n]
                self.buf = self.buf[8 + n:]
                if ubx_frame(ramka[2], ramka[3], ramka[6:6 + n]) == ramka:
                    wyniki.append(('ubx', (ramka[2], ramka[3]), ramka[6:6 + n], t))
            else:
                j = self.buf.find(b'\n')
                if j < 0:
                    if len(self.buf) > 200:
                        self.buf = self.buf[1:]
                    return wyniki
                linia = self.buf[:j].decode('ascii', 'replace').strip()
                self.buf = self.buf[j + 1:]
                wyniki.append(('nmea', linia[1:6], linia, t))


def rmc_minus_zegar(linia, t):
    """Roznica czas z RMC - zegar RPi [s] albo None."""
    pola = linia.split('*')[0].split(',')
    if len(pola) < 10 or pola[2] != 'A' or len(pola[1]) < 6 or len(pola[9]) != 6:
        return None
    hh, mm = int(pola[1][0:2]), int(pola[1][2:4])
    ss = float(pola[1][4:])
    dd, mo, rr = int(pola[9][0:2]), int(pola[9][2:4]), 2000 + int(pola[9][4:6])
    t_rmc = datetime(rr, mo, dd, hh, mm, tzinfo=timezone.utc).timestamp() + ss
    return t_rmc - t


def info(st, port):
    print('Pytam o UBX MON-VER (u-blox)...')
    port.write(ubx_frame(0x0A, 0x04))
    koniec = time.monotonic() + 3
    while time.monotonic() < koniec:
        for typ, klucz, dane, _ in st.czytaj(0.5):
            if typ == 'ubx' and klucz == (0x0A, 0x04):
                sw = dane[0:30].split(b'\0')[0].decode(errors='replace')
                hw = dane[30:40].split(b'\0')[0].decode(errors='replace')
                ext = [dane[k:k + 30].split(b'\0')[0].decode(errors='replace')
                       for k in range(40, len(dane), 30)]
                print(f'u-blox: oprogramowanie {sw}, sprzet {hw}')
                for e in ext:
                    print('   ', e)
                return 'ubx'
    print('Brak odpowiedzi UBX. Pytam o PMTK605 (MediaTek) i PCAS06 (CASIC)...')
    port.write(nmea_cmd('PMTK605'))
    port.write(nmea_cmd('PCAS06,0'))
    koniec = time.monotonic() + 4
    znalezione = None
    while time.monotonic() < koniec:
        for typ, klucz, dane, _ in st.czytaj(0.5):
            if typ == 'nmea' and not klucz[2:] in ('RMC', 'GGA', 'GSA', 'GSV', 'VTG', 'GLL', 'ZDA'):
                print('   ', dane)
                if 'PMTK' in dane:
                    znalezione = 'mtk'
                elif 'TXT' in dane or 'PCAS' in dane:
                    znalezione = znalezione or 'cas'
    print('Typ modulu:', znalezione or 'nieznany (zadna odpowiedz)')
    return znalezione


def zimny_start(st, port):
    typ = info(st, port)
    if typ == 'ubx':
        port.write(ubx_frame(0x06, 0x04, struct.pack('<HBB', 0xFFFF, 0x02, 0)))
        print('Wyslano UBX CFG-RST: zimny start (navBbrMask 0xFFFF).')
    elif typ == 'mtk':
        port.write(nmea_cmd('PMTK104'))
        print('Wyslano PMTK104: pelny zimny start.')
    elif typ == 'cas':
        port.write(nmea_cmd('PCAS10,2'))
        print('Wyslano PCAS10,2: zimny start.')
    else:
        print('Nie znam polecenia zimnego startu dla tego modulu. Nic nie wyslano.')
        return
    print('Od teraz modul szuka satelitow od zera. Uruchom od razu: obserwuj 30')


def obserwuj(st, port, minuty):
    t0 = time.time()
    stan = {'leapS': '', 'leapOK': '', 'utcOK': ''}
    nast_poll = 0
    print('czas_RPi_UTC   min_od_startu  RMC-zegar[s]  leapS  leapSValid  validUTC', flush=True)
    while time.time() - t0 < minuty * 60:
        if time.monotonic() >= nast_poll:
            port.write(ubx_frame(0x01, 0x20))
            nast_poll = time.monotonic() + 1
        for typ, klucz, dane, t in st.czytaj(0.3):
            if typ == 'ubx' and klucz == (0x01, 0x20) and len(dane) >= 16:
                leap, valid = struct.unpack('<bB', dane[10:12])
                stan['leapS'] = str(leap)
                stan['leapOK'] = 'tak' if valid & 0x04 else 'NIE'
                port.write(ubx_frame(0x01, 0x21))
            elif typ == 'ubx' and klucz == (0x01, 0x21) and len(dane) >= 20:
                stan['utcOK'] = 'tak' if dane[19] & 0x04 else 'NIE'
            elif typ == 'nmea' and klucz[2:] == 'RMC':
                d = rmc_minus_zegar(dane, t)
                teraz = datetime.fromtimestamp(t, timezone.utc).strftime('%H:%M:%S')
                if d is None:
                    print(f'{teraz}  {(t - t0) / 60:6.1f}     brak fixa  '
                          f'{stan["leapS"]:>5}  {stan["leapOK"]:>10}  {stan["utcOK"]:>8}',
                          flush=True)
                else:
                    print(f'{teraz}  {(t - t0) / 60:6.1f}        {d:+8.3f}     '
                          f'{stan["leapS"]:>5}  {stan["leapOK"]:>10}  {stan["utcOK"]:>8}',
                          flush=True)


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ('info', 'zimny_start', 'obserwuj'):
        print(__doc__)
        sys.exit(1)
    port = serial.Serial(PORT, BAUD, timeout=0.1)
    st = Strumien(port)
    try:
        if sys.argv[1] == 'info':
            info(st, port)
        elif sys.argv[1] == 'zimny_start':
            zimny_start(st, port)
        else:
            obserwuj(st, port, float(sys.argv[2]) if len(sys.argv) > 2 else 30)
    except KeyboardInterrupt:
        pass
    finally:
        port.close()


if __name__ == '__main__':
    main()