import time

class Scheduler:
    def __init__(self):
        self.tasks = []

    def add_task(self, func, period_ms, priority=1):
        self.tasks.append({
            'func': func,
            'period': period_ms / 1000.0,
            'last': 0,
            'priority': priority
        })
        # Yüksek öncelikliler (büyük sayı) önce çalışır
        self.tasks.sort(key=lambda x: x['priority'], reverse=True)

    def run_forever(self):
        print(f"\033[96m[SCHEDULER] Master Clock Aktif: 1000Hz hassasiyet.\033[0m")
        while True:
            t_baslangic = time.perf_counter()
            for task in self.tasks:
                t_su_an = time.perf_counter()
                if (t_su_an - task['last']) >= task['period']:
                    try:
                        task['func']()
                        task['last'] = t_su_an
                    except Exception as e:
                        print(f"\033[91m[TASK ERROR] {task['func'].__name__}: {e}\033[0m")

            t_bitis = time.perf_counter()
            islem_suresi = t_bitis - t_baslangic
            # İşlemciyi %100 yükte bırakmamak için 1ms'lik mikro-uyku
            time.sleep(max(0, 0.001 - islem_suresi))