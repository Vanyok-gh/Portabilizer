"""Замер времени по этапам: паузы не считаются, в конце работы в журнале сводка."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import portabilizer_v8 as P  # noqa: E402

fails = []


def check(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        fails.append(msg)


clock = [1000.0]
P.time.time = lambda: clock[0]
j = P.Job()
clock[0] += 2
j.stage = "Распаковка"
clock[0] += 250
j.stage = "Распаковка"
clock[0] += 10
j.stage = "Проверка на вирусы"
clock[0] += 600
j.paused, j._pause_started = True, clock[0]
clock[0] += 100
j.paused, j.paused_total = False, 100
j.stage = "Подготовка"
r = j.time_report()
check(r == ["Время по этапам:", "  Подготовка: 2 с", "  Распаковка: 4 мин 20 с",
            "  Проверка на вирусы: 10 мин 0 с", "  Всего: 14 мин 22 с"], f"сводка {r}")
check(P.fmt_duration(3725) == "1 ч 2 мин", "часы")
log = []
P.portabilize("net-takogo-fayla.zip", ".", log.append, job=P.Job())
check("Время по этапам:" in log and log[-1].startswith("  Всего:"), "сводка в конце журнала")

print("\nпровалов:", len(fails))
sys.exit(1 if fails else 0)
