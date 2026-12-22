"""Prawdziwy poczatek i koniec sesji (czas z GPS): python godziny.py <folder sesji>"""
import statistics
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from lib.bagio import iter_messages, t_of

t, d = [], []
for topic, log, m in iter_messages(sys.argv[1], ['/gps/time_ref', '/system/cpu_temp']):
    t.append(log)
    if topic == '/gps/time_ref':
        d.append(t_of(m.time_ref) - log)
if not d:
    sys.exit('Brak czasu z GPS w tej sesji.')
p = statistics.median(d)
for nazwa, x in (('poczatek', t[0]), ('koniec', t[-1])):
    print(nazwa, datetime.fromtimestamp(x + p, ZoneInfo('Europe/Warsaw')).strftime('%d.%m.%Y %H:%M:%S'))