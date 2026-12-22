#!/usr/bin/env python3
"""Obraz ekranu stacji odtworzony z nagranej sesji (rysunek do rozdziału 5).

Uruchamia PRAWDZIWY kod display_node.py (bez ROS, wyświetlacza i GPIO):
podaje mu wiadomości z nagrania w tej samej kolejności i z tym samym czasem,
a obraz, który poszedłby na ekran ILI9341 (320 x 240), zapisuje do pliku PNG.
Współrzędne stacji w dolnym pasku są zamazywane (nie trafiają do pracy).

Uruchomienie (na RPi, w ~/badania-venv, z folderu ~/ros2_sdr/badania):
  python ekran_z_sesji.py ~/ros2_sdr/ros2_ws/bags/sesja_20261220_132122Z
      (sam wybiera chwilę z największą liczbą samolotów z pozycją VERIFIED)
  python ekran_z_sesji.py <sesja> --czas 14:52:30
      (czas lokalny polski; działa dla sesji z poprawnym zegarem RPi)
  python ekran_z_sesji.py <sesja> --minuta 45
      (45 minut od początku nagrania)

Wynik: wyniki/ekran/ekran_<sesja>_<czas>.png (powiększony 3x) i _1x.png (oryginał).
"""
import argparse
import contextlib
import datetime as dt
import importlib.util
import math
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import bagio, common  # noqa: E402

TEMATY = ['/aircraft/state', '/gps/fix', '/system/cpu_temp', '/system/undervoltage']
DISPLAY_DOMYSLNY = os.path.expanduser(
    '~/ros2_sdr/ros2_ws/src/aircraft_tracker/aircraft_tracker/display_node.py')
STREFA = dt.timezone(dt.timedelta(hours=1))
ZEGAR = [0.0]


def zaladuj_display(sciezka):
    """Wczytuje display_node.py z podmienionymi modułami ROS, GPIO i luma."""
    from PIL import Image, ImageDraw

    class Node:
        def __init__(self, *a, **k):
            pass

        def create_subscription(self, *a, **k):
            pass

        def create_timer(self, *a, **k):
            pass

        def get_logger(self):
            return types.SimpleNamespace(info=lambda *a, **k: None,
                                         warn=lambda *a, **k: None)

        def get_node_names(self):
            return ['rosbag2_recorder']

    class Urzadzenie:
        def __init__(self, *a, width=320, height=240, **k):
            self.width, self.height = width, height
            self.bounding_box = (0, 0, width - 1, height - 1)
            self.obraz = None

    @contextlib.contextmanager
    def canvas(dev):
        img = Image.new('RGB', (dev.width, dev.height), 'black')
        yield ImageDraw.Draw(img)
        dev.obraz = img

    class AircraftState:
        POSITION_NONE, POSITION_LOCAL, POSITION_GLOBAL, POSITION_VERIFIED = 0, 1, 2, 3

    def mod(nazwa, **attr):
        m = types.ModuleType(nazwa)
        m.__dict__.update(attr)
        sys.modules[nazwa] = m
        return m

    mod('rclpy', init=lambda *a, **k: None, ok=lambda: False, spin=lambda *a: None,
        shutdown=lambda: None)
    mod('rclpy.node', Node=Node)
    mod('rclpy.executors', ExternalShutdownException=Exception)
    mod('std_msgs')
    mod('std_msgs.msg', Bool=object)
    mod('sensor_msgs')
    mod('sensor_msgs.msg', NavSatFix=object, Temperature=object)
    mod('aircraft_interfaces')
    mod('aircraft_interfaces.msg', AircraftState=AircraftState)
    gpio = mod('RPi.GPIO', setwarnings=lambda *a: None)
    mod('RPi', GPIO=gpio)
    mod('luma')
    mod('luma.core')
    mod('luma.core.interface')
    mod('luma.core.interface.serial', spi=lambda *a, **k: None)
    mod('luma.core.render', canvas=canvas)
    mod('luma.lcd')
    mod('luma.lcd.device', ili9341=Urzadzenie)

    spec = importlib.util.spec_from_file_location('display_node_odtw', sciezka)
    dn = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dn)
    dn.time = types.SimpleNamespace(monotonic=lambda: ZEGAR[0], time=lambda: ZEGAR[0])
    try:
        dn.ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 12)
    except OSError:
        f = dn.ImageFont.load_default()
        dn.ImageFont = types.SimpleNamespace(truetype=lambda *a, **k: f)
    return dn


def nowy_ekran(dn, t0):
    ZEGAR[0] = t0
    return dn.DisplayNode()


def podaj(node, temat, msg):
    if temat == '/aircraft/state':
        node.state_callback(msg)
    elif temat == '/gps/fix':
        node.gps_callback(msg)
    elif temat == '/system/cpu_temp':
        node.temp_callback(msg)
    elif temat == '/system/undervoltage':
        node.uv_callback(msg)


def ocena(node, t):
    widoczne = [m for m, seen in node.aircraft.values() if t - seen < 60]
    ver = sum(1 for m in widoczne if m.position_quality == 3)
    pelne = sum(1 for m in widoczne if m.position_quality == 3 and m.callsign)
    return (min(pelne, 9), min(ver, 9), len(widoczne))


def zamaz_wspolrzedne(node, img):
    if node.gps is None or ZEGAR[0] - node.gps_time >= 5.0 or (
            node.undervoltage and ZEGAR[0] - node.uv_time < 5.0):
        return img
    from PIL import ImageFilter
    lat, lon, alt, ls, los = node.gps
    font = node.font_big
    pelny = f"Pozycja GPS {lat:.4f}{ls} {lon:.4f}{los} {alt:.0f}m"
    prefiks = "Pozycja GPS "
    szer = font.getlength(pelny)
    x0 = 160 - szer / 2 + font.getlength(prefiks)
    x1 = 160 + szer / 2
    box = (int(x0) - 1, 211, int(math.ceil(x1)) + 1, 230)
    fragment = img.crop(box)
    w, h = fragment.size
    fragment = fragment.resize((max(1, w // 6), max(1, h // 6))).resize((w, h))
    img.paste(fragment.filter(ImageFilter.GaussianBlur(1.5)), box)
    return img


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('sesja')
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--czas', help='HH:MM:SS czasu lokalnego (PL, zima UTC+1)')
    g.add_argument('--minuta', type=float, help='minuta od początku nagrania')
    ap.add_argument('--display', default=DISPLAY_DOMYSLNY, help='ścieżka do display_node.py')
    ap.add_argument('--skala', type=int, default=3)
    a = ap.parse_args()
    if not os.path.exists(a.display):
        sys.exit(f'Nie ma {a.display} - podaj --display <ścieżka do display_node.py>')
    dn = zaladuj_display(a.display)
    cicho = lambda *x, **k: None  # noqa: E731

    cel = None
    t0 = None
    if a.czas or a.minuta is not None:
        for _tm, t, _m in bagio.iter_messages(a.sesja, TEMATY, warn=cicho):
            t0 = t
            break
        if a.minuta is not None:
            cel = t0 + 60 * a.minuta
        else:
            d0 = dt.datetime.fromtimestamp(t0, STREFA)
            hh, mm, ss = (int(x) for x in (a.czas.split(':') + ['0'])[:3])
            c = d0.replace(hour=hh, minute=mm, second=ss)
            if c < d0:
                c += dt.timedelta(days=1)
            cel = c.timestamp()
    else:
        print('Szukam chwili z największą liczbą samolotów z pozycją VERIFIED...')
        node = None
        nast = None
        najl = ((-1, -1, -1), None)
        for temat, t, msg in bagio.iter_messages(a.sesja, TEMATY, warn=cicho):
            if node is None:
                t0, node, nast = t, nowy_ekran(dn, t), t + 120
            while t >= nast:
                ZEGAR[0] = nast
                s = ocena(node, nast)
                if s > najl[0]:
                    najl = (s, nast)
                nast += 5
            ZEGAR[0] = t
            podaj(node, temat, msg)
        if najl[1] is None:
            sys.exit('Sesja za krótka albo bez samolotów.')
        cel = najl[1]
        print(f'  wybrano: {najl[0][0]} samolotów VERIFIED ze znakiem wywoławczym, '
              f'{najl[0][2]} na liście')

    node = None
    for temat, t, msg in bagio.iter_messages(a.sesja, TEMATY, warn=cicho):
        if node is None:
            node = nowy_ekran(dn, t)
        if t > cel:
            continue
        ZEGAR[0] = t
        podaj(node, temat, msg)
    if node is None:
        sys.exit('Brak wiadomości w sesji.')
    ZEGAR[0] = cel
    node.blink = False
    node.render()
    img = zamaz_wspolrzedne(node, node.device.obraz)

    nazwa = os.path.basename(os.path.normpath(a.sesja))
    kiedy = dt.datetime.fromtimestamp(cel, STREFA).strftime('%H%M%S')
    out = common.ensure_dir(os.path.join(common.BADANIA_DIR, 'wyniki', 'ekran'))
    p1 = os.path.join(out, f'ekran_{nazwa}_{kiedy}_1x.png')
    img.save(p1)
    from PIL import Image
    p3 = os.path.join(out, f'ekran_{nazwa}_{kiedy}.png')
    img.resize((img.width * a.skala, img.height * a.skala), Image.NEAREST).save(p3, dpi=(300, 300))
    print(f'Chwila: {dt.datetime.fromtimestamp(cel, STREFA):%Y-%m-%d %H:%M:%S} (czas PL), '
          f'{(cel - t0) / 60:.1f} min od początku nagrania')
    print(f'Zapisano {p3}')


if __name__ == '__main__':
    main()