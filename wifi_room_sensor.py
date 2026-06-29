#!/usr/bin/env python3
"""
WiFi Room Object Detection System
===================================
Обнаруживает движение и объекты в комнате через изменения WiFi сигналов.

КАК ЭТО РАБОТАЕТ:
  WiFi сигналы отражаются от людей/предметов. Когда объект движется,
  он изменяет пути распространения сигнала — RSSI (уровень сигнала)
  меняется. Анализируя эти изменения от нескольких точек доступа,
  можно определить примерное местоположение объектов.

ДЛЯ РЕАЛЬНОГО ИСПОЛЬЗОВАНИЯ НУЖНО:
  1. WiFi адаптер с поддержкой Monitor Mode (Alfa AWUS036ACH, Panda PAU09)
  2. Linux с пакетом aircrack-ng
  3. Запуск от root: sudo python wifi_room_sensor.py
  4. Минимум 3 точки доступа (роутера) в разных углах комнаты

ДЛЯ ТЕСТА (без специального оборудования):
  python wifi_room_sensor.py --simulate

УСТАНОВКА:
  pip install scapy numpy matplotlib scipy

ОГРАНИЧЕНИЯ:
  - Точность позиционирования: 0.5–2 метра
  - Определение ФОРМЫ объекта требует CSI данных (специальный firmware)
  - Один роутер даёт только детекцию движения, не позицию
  - 3+ роутера позволяют триангулировать позицию
"""

import os
import sys
import time
import math
import argparse
import logging
import threading
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Optional

import numpy as np

# ── внешние зависимости ──────────────────────────────────────────────────────

import matplotlib
# пробуем GUI бэкенды по очереди; Agg — последний резерв (без окна)
for _backend in ('Qt5Agg', 'TkAgg', 'GTK3Agg', 'wxAgg', 'Agg'):
    try:
        matplotlib.use(_backend)
        import matplotlib.pyplot as _plt_test
        _plt_test.figure()
        _plt_test.close('all')
        break
    except Exception:
        continue

import matplotlib.pyplot as plt
import matplotlib.animation as animation
from matplotlib.patches import Circle, FancyArrowPatch

try:
    from scipy.ndimage import maximum_filter, gaussian_filter
    from scipy.optimize import minimize
    SCIPY_OK = True
except ImportError:
    SCIPY_OK = False

try:
    from scapy.all import sniff, RadioTap, Dot11
    SCAPY_OK = True
except ImportError:
    SCAPY_OK = False

# ── логирование ──────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s  %(levelname)-8s  %(message)s',
    datefmt='%H:%M:%S',
)
log = logging.getLogger('wifi_sensor')


# ═══════════════════════════════════════════════════════════════════════════════
#  КОНФИГУРАЦИЯ
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class RoomConfig:
    """Размеры комнаты и разрешение сетки"""
    width: float = 6.0        # ширина, метры
    depth: float = 5.0        # глубина, метры
    resolution: float = 0.1   # метров на ячейку сетки

    @property
    def grid_shape(self) -> Tuple[int, int]:
        """(rows=Y, cols=X)"""
        return (int(self.depth / self.resolution),
                int(self.width / self.resolution))


@dataclass
class AccessPoint:
    """Одна точка доступа (роутер или репитер)"""
    name: str
    x: float          # метры от левого нижнего угла
    y: float
    mac: str          # MAC-адрес — по нему фильтруем пакеты
    tx_power: float = 20.0   # dBm, мощность передатчика


@dataclass
class SensorConfig:
    """Параметры захвата"""
    interface: str = 'wlan0mon'   # monitor-mode интерфейс
    channel: int = 6
    fps: float = 10.0             # кадров визуализации в секунду
    history: int = 200            # глубина истории RSSI на точку
    motion_sigma: float = 3.0     # порог σ для детекции движения
    simulate: bool = False        # режим симуляции без реального железа


# ═══════════════════════════════════════════════════════════════════════════════
#  ЗАХВАТ WIFI ПАКЕТОВ
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class Measurement:
    ts: float    # время
    mac: str     # от кого (MAC точки доступа)
    rssi: float  # dBm


class WiFiCapture:
    """
    Захватывает WiFi кадры и извлекает RSSI из RadioTap заголовка.
    В режиме симуляции — генерирует реалистичные данные с движущимися объектами.
    """

    def __init__(self, cfg: SensorConfig, room: RoomConfig,
                 aps: List[AccessPoint]):
        self.cfg = cfg
        self.room = room
        self.aps = {ap.mac: ap for ap in aps}

        # RSSI история: mac → deque[Measurement]
        self._data: Dict[str, deque] = defaultdict(
            lambda: deque(maxlen=cfg.history)
        )
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self.running = False

    # ── публичный интерфейс ──────────────────────────────────────────────────

    def start(self):
        self.running = True
        target = self._simulate if self.cfg.simulate else self._capture
        self._thread = threading.Thread(target=target, daemon=True)
        self._thread.start()

    def stop(self):
        self.running = False
        if self._thread:
            self._thread.join(timeout=3)

    def snapshot(self) -> Dict[str, List[Measurement]]:
        """Атомарная копия текущих данных для обработчика."""
        with self._lock:
            return {mac: list(q) for mac, q in self._data.items()}

    # ── реальный захват (scapy) ──────────────────────────────────────────────

    def _capture(self):
        if not SCAPY_OK:
            log.warning("scapy не найден — переключаюсь на симуляцию.")
            self._simulate()
            return
        try:
            log.info(f"Слушаю {self.cfg.interface} (канал {self.cfg.channel})…")
            sniff(
                iface=self.cfg.interface,
                prn=self._on_packet,
                stop_filter=lambda _: not self.running,
                store=False,
            )
        except Exception as exc:
            log.error(f"Ошибка захвата: {exc} — переключаюсь на симуляцию.")
            self._simulate()

    def _on_packet(self, pkt):
        if not (pkt.haslayer(RadioTap) and pkt.haslayer(Dot11)):
            return
        rssi = getattr(pkt[RadioTap], 'dBm_AntSignal', None)
        mac = pkt[Dot11].addr2 or pkt[Dot11].addr3
        if rssi is None or mac is None:
            return
        m = Measurement(ts=time.time(), mac=mac.lower(), rssi=float(rssi))
        with self._lock:
            self._data[m.mac].append(m)

    # ── симуляция ────────────────────────────────────────────────────────────

    def _simulate(self):
        """
        Два «объекта» движутся по комнате.
        Каждая точка доступа измеряет сигнал, отражённый от объектов.
        Модель: free-space path loss + шум + мультипатевые замирания.
        """
        log.info("Режим симуляции — генерирую WiFi данные…")

        W, D = self.room.width, self.room.depth
        # объекты: [x, y, vx, vy]
        objects = [
            [W * 0.3, D * 0.4,  0.15, 0.08],
            [W * 0.7, D * 0.6, -0.10, 0.12],
        ]

        rng = np.random.default_rng(42)
        dt = 1.0 / self.cfg.fps

        while self.running:
            t = time.time()

            # двигаем объекты
            for obj in objects:
                obj[0] += obj[2] * dt + 0.02 * math.sin(t * 0.7 + obj[0])
                obj[1] += obj[3] * dt + 0.02 * math.cos(t * 0.5 + obj[1])
                if obj[0] < 0.3 or obj[0] > W - 0.3:
                    obj[2] *= -1
                if obj[1] < 0.3 or obj[1] > D - 0.3:
                    obj[3] *= -1
                obj[0] = float(np.clip(obj[0], 0.1, W - 0.1))
                obj[1] = float(np.clip(obj[1], 0.1, D - 0.1))

            for mac, ap in self.aps.items():
                # суммируем отражения от всех объектов
                rssi_reflected = -90.0  # фоновый шум
                for obj in objects:
                    dx, dy = obj[0] - ap.x, obj[1] - ap.y
                    dist = max(math.hypot(dx, dy), 0.3)
                    # двупутевая модель: AP→объект→AP
                    pl = 40 * math.log10(dist) + 40 * math.log10(2437e6) - 295.1
                    # мультипатевые замирания (Rayleigh fading)
                    fading = -5 * abs(rng.standard_normal())
                    rssi_obj = ap.tx_power - pl + fading
                    # добавляем к суммарному (log-domain)
                    rssi_reflected = 10 * math.log10(
                        10 ** (rssi_reflected / 10) + 10 ** (rssi_obj / 10)
                    )

                rssi = rssi_reflected + rng.normal(0, 1.5)
                m = Measurement(ts=t, mac=mac, rssi=rssi)
                with self._lock:
                    self._data[mac].append(m)

            time.sleep(dt)


# ═══════════════════════════════════════════════════════════════════════════════
#  ОБРАБОТКА СИГНАЛОВ → ТЕПЛОВАЯ КАРТА
# ═══════════════════════════════════════════════════════════════════════════════

class SignalProcessor:
    """
    Строит тепловую карту вероятности нахождения объекта.

    Алгоритм:
      1. Для каждой AP считаем текущий RSSI и его дисперсию.
      2. По модели path loss оцениваем расстояние до «источника изменений».
      3. Рисуем кольцо вероятности вокруг AP (объект где-то на этом радиусе).
      4. Дисперсия RSSI — вес кольца (чем больше изменений, тем ярче).
      5. Перемножаем/суммируем кольца от всех AP → получаем пятно в точке объекта.
    """

    FREQ_HZ = 2_437_000_000  # 2.4 GHz

    def __init__(self, room: RoomConfig, aps: List[AccessPoint]):
        self.room = room
        self.aps = aps
        rows, cols = room.grid_shape
        self.heatmap = np.zeros((rows, cols), dtype=np.float32)

        # предвычисляем координатные сетки
        xs = np.linspace(0, room.width, cols)
        ys = np.linspace(0, room.depth, rows)
        self.gx, self.gy = np.meshgrid(xs, ys)  # shape (rows, cols)

        # дистанционные сетки для каждой AP
        self._dist_grids = {}
        for ap in aps:
            d = np.hypot(self.gx - ap.x, self.gy - ap.y)
            d = np.clip(d, 0.1, None)
            self._dist_grids[ap.mac] = d

        self._prev_mean: Dict[str, float] = {}

    def update(self, snapshot: Dict[str, List[Measurement]]) -> np.ndarray:
        contribution = np.zeros_like(self.heatmap)

        for ap in self.aps:
            meas = snapshot.get(ap.mac, [])
            if len(meas) < 5:
                continue

            rssi_vals = np.array([m.rssi for m in meas[-30:]])
            mean_rssi = float(np.mean(rssi_vals))
            std_rssi  = float(np.std(rssi_vals))

            # изменение среднего относительно предыдущего кадра
            delta = abs(mean_rssi - self._prev_mean.get(ap.mac, mean_rssi))
            self._prev_mean[ap.mac] = mean_rssi

            # дисперсия + изменение → вес (чем больше движения, тем ярче)
            weight = std_rssi * 0.5 + delta * 2.0

            if weight < 0.5:
                continue  # нет значимого движения от этой AP

            # расстояние по path loss
            est_dist = self._rssi_to_dist(mean_rssi, ap.tx_power)
            est_dist = max(0.2, min(est_dist, max(self.room.width, self.room.depth)))

            # гауссово кольцо: пик на расстоянии est_dist от AP
            dist_grid = self._dist_grids[ap.mac]
            sigma = max(0.3, est_dist * 0.25)   # неопределённость растёт с расстоянием
            ring = np.exp(-0.5 * ((dist_grid - est_dist) / sigma) ** 2)

            contribution += ring * weight

        # экспоненциальное затухание старого → плавная анимация
        self.heatmap = self.heatmap * 0.75 + contribution * 0.25

        # размываем для красоты
        if SCIPY_OK:
            blurred = gaussian_filter(self.heatmap, sigma=2)
        else:
            blurred = self.heatmap

        # нормализуем в [0, 1]
        mx = blurred.max()
        return blurred / mx if mx > 1e-6 else blurred

    @staticmethod
    def _rssi_to_dist(rssi: float, tx_power: float, n: float = 2.7) -> float:
        """Free-space path loss → расстояние."""
        diff = tx_power - rssi
        if diff <= 0:
            return 0.1
        return 10 ** (diff / (10 * n))


# ═══════════════════════════════════════════════════════════════════════════════
#  ТРЕКЕР ОБЪЕКТОВ
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class TrackedObject:
    id: int
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    conf: float = 0.0
    trail: list = field(default_factory=list)
    last_seen: float = field(default_factory=time.time)
    age: int = 0          # кадров жизни


class ObjectTracker:
    """
    Упрощённый tracker: находит пики на тепловой карте,
    сопоставляет с существующими треками (ближайший сосед),
    применяет экспоненциальное сглаживание к позиции и скорости.
    """

    MAX_MATCH_DIST = 1.5   # м: максимальная дистанция для ассоциации
    MIN_CONF       = 0.25  # минимальная нормированная высота пика
    MAX_LOST_SEC   = 2.0   # через сколько секунд удаляем трек
    MAX_TRAIL      = 60    # точек в следе

    def __init__(self, room: RoomConfig):
        self.room = room
        self._objects: Dict[int, TrackedObject] = {}
        self._next_id = 0

    def update(self, heatmap: np.ndarray) -> List[TrackedObject]:
        peaks = self._find_peaks(heatmap)
        self._associate(peaks)
        self._prune()
        return list(self._objects.values())

    # ── внутренние методы ────────────────────────────────────────────────────

    def _find_peaks(self, hm: np.ndarray) -> List[Tuple[float, float, float]]:
        """Возвращает список (x_м, y_м, conf) пиков."""
        if SCIPY_OK:
            local_max = maximum_filter(hm, size=20)
            mask = (hm == local_max) & (hm > self.MIN_CONF)
        else:
            # fallback без scipy: грубая сетка 3×3
            rows, cols = hm.shape
            mask = np.zeros_like(hm, dtype=bool)
            for r in range(1, rows - 1):
                for c in range(1, cols - 1):
                    block = hm[r-1:r+2, c-1:c+2]
                    if hm[r, c] == block.max() and hm[r, c] > self.MIN_CONF:
                        mask[r, c] = True

        rows, cols = hm.shape
        peaks = []
        for r, c in zip(*np.where(mask)):
            x = c / (cols - 1) * self.room.width
            y = r / (rows - 1) * self.room.depth
            peaks.append((float(x), float(y), float(hm[r, c])))

        # убираем слишком близкие пики (оставляем более яркий)
        peaks.sort(key=lambda p: -p[2])
        filtered = []
        for px, py, pc in peaks:
            if all(math.hypot(px - ox, py - oy) > 0.8
                   for ox, oy, _ in filtered):
                filtered.append((px, py, pc))
        return filtered[:6]  # не больше 6 объектов

    def _associate(self, peaks: List[Tuple[float, float, float]]):
        now = time.time()
        used_peaks = set()
        used_ids   = set()

        # сортируем объекты по времени (давние треки имеют приоритет)
        sorted_ids = sorted(self._objects,
                            key=lambda i: self._objects[i].last_seen)

        for obj_id in sorted_ids:
            obj = self._objects[obj_id]
            best_i, best_d = -1, self.MAX_MATCH_DIST

            for i, (px, py, _) in enumerate(peaks):
                if i in used_peaks:
                    continue
                d = math.hypot(px - obj.x, py - obj.y)
                if d < best_d:
                    best_d, best_i = d, i

            if best_i >= 0:
                px, py, pc = peaks[best_i]
                dt = max(now - obj.last_seen, 1e-3)
                alpha = 0.35   # сглаживание позиции

                new_vx = (px - obj.x) / dt
                new_vy = (py - obj.y) / dt
                obj.vx = 0.7 * obj.vx + 0.3 * new_vx
                obj.vy = 0.7 * obj.vy + 0.3 * new_vy
                obj.x  = (1 - alpha) * obj.x + alpha * px
                obj.y  = (1 - alpha) * obj.y + alpha * py
                obj.conf = pc
                obj.last_seen = now
                obj.age += 1
                obj.trail.append((obj.x, obj.y))
                if len(obj.trail) > self.MAX_TRAIL:
                    obj.trail.pop(0)

                used_peaks.add(best_i)
                used_ids.add(obj_id)

        # новые треки для несопоставленных пиков
        for i, (px, py, pc) in enumerate(peaks):
            if i not in used_peaks:
                new_obj = TrackedObject(
                    id=self._next_id, x=px, y=py, conf=pc,
                    trail=[(px, py)], last_seen=now,
                )
                self._objects[self._next_id] = new_obj
                self._next_id += 1

    def _prune(self):
        now = time.time()
        dead = [i for i, o in self._objects.items()
                if now - o.last_seen > self.MAX_LOST_SEC]
        for i in dead:
            del self._objects[i]


# ═══════════════════════════════════════════════════════════════════════════════
#  ВИЗУАЛИЗАЦИЯ
# ═══════════════════════════════════════════════════════════════════════════════

PALETTE = ['#ff6b6b', '#ffd93d', '#6bcb77', '#4d96ff', '#ff922b',
           '#cc5de8', '#20c997', '#f783ac']


class Visualizer:
    """
    Три панели:
      - Карта комнаты с тепловой картой и треками объектов
      - График RSSI всех точек доступа в реальном времени
      - Текстовая статистика
    """

    def __init__(self, room: RoomConfig, aps: List[AccessPoint],
                 sensor_cfg: SensorConfig,
                 capture: WiFiCapture,
                 processor: SignalProcessor,
                 tracker: ObjectTracker):
        self.room = room
        self.aps  = aps
        self.sensor_cfg = sensor_cfg
        self.capture   = capture
        self.processor = processor
        self.tracker   = tracker
        self._artists: List = []  # временные художники (очищаем каждый кадр)
        self._setup_figure()

    def _setup_figure(self):
        BG = '#0d1117'
        plt.rcParams.update({
            'figure.facecolor': BG,
            'axes.facecolor':   BG,
            'axes.edgecolor':   '#444',
            'xtick.color':      '#aaa',
            'ytick.color':      '#aaa',
            'text.color':       'white',
            'grid.color':       '#333',
            'grid.linewidth':   0.5,
        })

        self.fig = plt.figure(figsize=(18, 10))
        self.fig.suptitle('WiFi Room Sensing  —  Обнаружение объектов через WiFi',
                          fontsize=14, fontweight='bold', color='white')

        gs = self.fig.add_gridspec(2, 3, left=0.04, right=0.97,
                                   top=0.93, bottom=0.06,
                                   hspace=0.35, wspace=0.3)

        # ── Карта комнаты ────────────────────────────────────────────────────
        self.ax_map = self.fig.add_subplot(gs[:, :2])
        self.ax_map.set_title('Вид сверху (план комнаты)', fontsize=11)
        self.ax_map.set_xlabel('X, метры')
        self.ax_map.set_ylabel('Y, метры')
        self.ax_map.set_xlim(0, self.room.width)
        self.ax_map.set_ylim(0, self.room.depth)
        self.ax_map.set_aspect('equal')
        self.ax_map.grid(True)

        # тепловая карта
        rows, cols = self.room.grid_shape
        self._hm_img = self.ax_map.imshow(
            np.zeros((rows, cols)),
            extent=[0, self.room.width, 0, self.room.depth],
            origin='lower', cmap='inferno', vmin=0, vmax=1,
            alpha=0.75, aspect='auto', interpolation='bilinear',
        )
        self.fig.colorbar(self._hm_img, ax=self.ax_map,
                          label='Интенсивность сигнала', fraction=0.035, pad=0.02)

        # стены
        rect = plt.Rectangle((0, 0), self.room.width, self.room.depth,
                              lw=2, edgecolor='#88ccff', facecolor='none')
        self.ax_map.add_patch(rect)

        # точки доступа
        for ap in self.aps:
            self.ax_map.plot(ap.x, ap.y, 's', color='cyan',
                             markersize=14, zorder=15, label=ap.name)
            self.ax_map.annotate(
                f'📡 {ap.name}', xy=(ap.x, ap.y),
                xytext=(6, 6), textcoords='offset points',
                color='cyan', fontsize=8, fontweight='bold', zorder=16,
            )
        self.ax_map.legend(loc='upper right', fontsize=8,
                           facecolor='#1a1a2e', labelcolor='cyan')

        # ── RSSI график ──────────────────────────────────────────────────────
        self.ax_rssi = self.fig.add_subplot(gs[0, 2])
        self.ax_rssi.set_title('RSSI точек доступа', fontsize=10)
        self.ax_rssi.set_xlabel('Последние измерения')
        self.ax_rssi.set_ylabel('RSSI, dBm')
        self.ax_rssi.set_ylim(-100, -20)
        self.ax_rssi.grid(True)
        self._rssi_lines: Dict[str, object] = {}

        for i, ap in enumerate(self.aps):
            col = PALETTE[i % len(PALETTE)]
            line, = self.ax_rssi.plot([], [], color=col, lw=1.5, label=ap.name)
            self._rssi_lines[ap.mac] = line
        self.ax_rssi.legend(fontsize=7, facecolor='#1a1a2e', labelcolor='white')

        # ── Статистика ───────────────────────────────────────────────────────
        self.ax_stat = self.fig.add_subplot(gs[1, 2])
        self.ax_stat.axis('off')
        self.ax_stat.set_title('Статус / Объекты', fontsize=10)
        self._stat_text = self.ax_stat.text(
            0.03, 0.97, '', transform=self.ax_stat.transAxes,
            va='top', ha='left', fontsize=8.5, fontfamily='monospace',
            color='white',
        )

    # ── кадр анимации ────────────────────────────────────────────────────────

    def update(self, _frame):
        # убираем временных художников предыдущего кадра
        for a in self._artists:
            try:
                a.remove()
            except Exception:
                pass
        self._artists.clear()

        snap = self.capture.snapshot()
        hm   = self.processor.update(snap)
        objs = self.tracker.update(hm)

        # тепловая карта
        self._hm_img.set_data(hm)

        # RSSI графики
        for ap in self.aps:
            meas = snap.get(ap.mac, [])
            if meas:
                vals = [m.rssi for m in meas[-80:]]
                line = self._rssi_lines[ap.mac]
                line.set_data(range(len(vals)), vals)
        self.ax_rssi.relim()
        self.ax_rssi.autoscale_view(scalex=True, scaley=False)

        # объекты на карте
        for idx, obj in enumerate(objs):
            col = PALETTE[obj.id % len(PALETTE)]

            # круг — размер пропорционален уверенности
            r = max(0.2, obj.conf * 0.6)
            circ = Circle((obj.x, obj.y), r,
                          color=col, alpha=0.45, zorder=18)
            self.ax_map.add_patch(circ)
            self._artists.append(circ)

            # точка центра
            pt, = self.ax_map.plot(obj.x, obj.y, 'o',
                                   color=col, ms=7, zorder=20)
            self._artists.append(pt)

            # метка
            spd = math.hypot(obj.vx, obj.vy)
            lbl = self.ax_map.text(
                obj.x + 0.12, obj.y + 0.12,
                f'Объект {obj.id}\n({obj.x:.1f}м, {obj.y:.1f}м)\n{spd:.2f} м/с',
                fontsize=7, color=col, fontweight='bold', zorder=22,
            )
            self._artists.append(lbl)

            # вектор скорости
            if spd > 0.03:
                arr = self.ax_map.annotate(
                    '', xy=(obj.x + obj.vx * 1.5, obj.y + obj.vy * 1.5),
                    xytext=(obj.x, obj.y),
                    arrowprops=dict(arrowstyle='->', color=col, lw=2),
                    zorder=21,
                )
                self._artists.append(arr)

            # след
            if len(obj.trail) > 2:
                tx = [p[0] for p in obj.trail]
                ty = [p[1] for p in obj.trail]
                alphas = np.linspace(0.05, 0.5, len(tx))
                for k in range(len(tx) - 1):
                    seg, = self.ax_map.plot(
                        tx[k:k+2], ty[k:k+2], '-',
                        color=col, alpha=alphas[k], lw=1.2, zorder=17,
                    )
                    self._artists.append(seg)

        # статистика
        mode = 'СИМУЛЯЦИЯ' if self.sensor_cfg.simulate else 'РЕАЛЬНЫЙ ЗАХВАТ'
        n_ap = sum(1 for ap in self.aps if snap.get(ap.mac))
        lines = [
            f'Режим: {mode}',
            f'AP активно: {n_ap}/{len(self.aps)}',
            f'Объектов:   {len(objs)}',
            '',
        ]
        for obj in objs:
            spd = math.hypot(obj.vx, obj.vy)
            lines += [
                f'┌ Объект {obj.id} (возраст: {obj.age} кадров)',
                f'│ Позиция:    X={obj.x:.2f}м  Y={obj.y:.2f}м',
                f'│ Скорость:   {spd:.2f} м/с',
                f'└ Уверенность: {obj.conf:.0%}',
                '',
            ]
        if not objs:
            lines.append('  — движение не обнаружено —')
        self._stat_text.set_text('\n'.join(lines))

        return [self._hm_img]

    def run(self):
        interval_ms = int(1000 / self.sensor_cfg.fps)
        self._anim = animation.FuncAnimation(
            self.fig, self.update,
            interval=interval_ms,
            blit=False,
            cache_frame_data=False,
        )
        plt.show()


# ═══════════════════════════════════════════════════════════════════════════════
#  УТИЛИТЫ
# ═══════════════════════════════════════════════════════════════════════════════

def enable_monitor_mode(iface: str) -> str:
    """Переводит WiFi адаптер в monitor mode (требует root + iw)."""
    import subprocess

    cmds = [
        ['ip',  'link', 'set', iface, 'down'],
        ['iw',  'dev',  iface, 'set', 'type', 'monitor'],
        ['ip',  'link', 'set', iface, 'up'],
    ]
    for cmd in cmds:
        try:
            subprocess.run(['sudo'] + cmd, check=True,
                           capture_output=True, timeout=5)
        except Exception as e:
            log.warning(f"Команда {' '.join(cmd)}: {e}")

    log.info(f"Интерфейс {iface} переведён в monitor mode.")
    return iface


def check_dependencies():
    missing = []
    if not SCAPY_OK:
        missing.append('scapy')
    if not SCIPY_OK:
        missing.append('scipy')
    if missing:
        log.warning(f"Не найдены пакеты: {', '.join(missing)}. "
                    f"Установите: pip install {' '.join(missing)}")


# ═══════════════════════════════════════════════════════════════════════════════
#  ТОЧКА ВХОДА
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description='WiFi Room Object Detection',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument('--simulate', action='store_true',
                        help='Режим симуляции (без реального WiFi адаптера)')
    parser.add_argument('--interface', default='wlan0',
                        help='WiFi интерфейс (default: wlan0)')
    parser.add_argument('--channel',  type=int, default=6,
                        help='Канал для мониторинга (default: 6)')
    parser.add_argument('--room-w',   type=float, default=6.0,
                        help='Ширина комнаты, м (default: 6)')
    parser.add_argument('--room-d',   type=float, default=5.0,
                        help='Глубина комнаты, м (default: 5)')
    parser.add_argument('--fps',      type=float, default=10.0,
                        help='Кадров в секунду (default: 10)')
    args = parser.parse_args()

    check_dependencies()

    # ── Определяем режим работы ──────────────────────────────────────────────
    simulate = args.simulate
    if not simulate:
        if os.geteuid() != 0:
            log.warning("Нет прав root — переключаюсь на симуляцию.")
            log.warning("Для реального захвата: sudo python wifi_room_sensor.py")
            simulate = True
        elif not SCAPY_OK:
            log.warning("scapy не установлен — переключаюсь на симуляцию.")
            simulate = True

    room = RoomConfig(width=args.room_w, depth=args.room_d)

    # ── Точки доступа ────────────────────────────────────────────────────────
    # В реальном использовании укажите MAC-адреса ваших роутеров и их координаты.
    # MAC можно узнать: ip neigh show  или  arp -a
    aps = [
        AccessPoint('AP-Угол-1', x=0.0,         y=0.0,       mac='ff:ff:ff:ff:ff:01', tx_power=20),
        AccessPoint('AP-Угол-2', x=room.width,  y=0.0,       mac='ff:ff:ff:ff:ff:02', tx_power=20),
        AccessPoint('AP-Центр',  x=room.width/2, y=room.depth, mac='ff:ff:ff:ff:ff:03', tx_power=20),
    ]

    iface = args.interface
    if not simulate:
        iface = enable_monitor_mode(args.interface)

    sensor_cfg = SensorConfig(
        interface=iface,
        channel=args.channel,
        fps=args.fps,
        simulate=simulate,
    )

    # ── Запуск ──────────────────────────────────────────────────────────────
    log.info("=" * 55)
    log.info(f"  WiFi Room Sensor  |  {'СИМУЛЯЦИЯ' if simulate else 'РЕАЛЬНЫЙ РЕЖИМ'}")
    log.info(f"  Комната: {room.width}×{room.depth} м  |  "
             f"Сетка: {room.grid_shape[1]}×{room.grid_shape[0]}")
    log.info(f"  Точек доступа: {len(aps)}")
    log.info("=" * 55)

    capture   = WiFiCapture(sensor_cfg, room, aps)
    processor = SignalProcessor(room, aps)
    tracker   = ObjectTracker(room)

    capture.start()

    viz = Visualizer(room, aps, sensor_cfg, capture, processor, tracker)
    try:
        viz.run()
    except KeyboardInterrupt:
        log.info("Остановка по Ctrl+C")
    finally:
        capture.stop()
        log.info("Завершено.")


if __name__ == '__main__':
    main()
