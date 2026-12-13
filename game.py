# -*- coding: utf-8 -*-
"""VOID SLING - аркада с гравитационной пращой. Вся графика и звук создаются кодом.

Автор: DedSec801
"""

import json
import math
import os
import random
import sys
from array import array

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

V = pygame.math.Vector2

# ---------------------------------------------------------------- константы
VERSION = "v0.0.11"
W, H = 1920, 1080
K = W / 1280.0          # масштаб Full HD относительно прежней базы 1280x720
WORLD_W, WORLD_H = int(2200 * K), int(1400 * K)
FPS = 60
TAU = math.pi * 2

BG = (5, 6, 16)
CYAN = (60, 230, 255)
MAGENTA = (255, 60, 200)
YELLOW = (255, 220, 70)
ORANGE = (255, 140, 40)
RED = (255, 70, 80)
GREEN = (80, 255, 150)
BLUE = (80, 130, 255)
PURPLE = (180, 100, 255)
WHITE = (235, 245, 255)
GREY = (130, 140, 170)
TEAL = (70, 255, 210)
LIME = (190, 255, 80)
ICE = (210, 220, 255)
PINK = (255, 130, 190)
AMBER = (255, 190, 60)

# Физические коды клавиш (scancode): не зависят от раскладки, WASD работает и на русской.
SC_UP = (26, 82)      # W, стрелка вверх
SC_DOWN = (22, 81)    # S, стрелка вниз
SC_LEFT = (4, 80)     # A, стрелка влево
SC_RIGHT = (7, 79)    # D, стрелка вправо
SC_SPACE = 44
SC_ESC = 41
SC_ENTER = (40, 88)
SC_F11 = 68
SC_Q = 20
SC_CHOICE = {30: 0, 31: 1, 32: 2, 89: 0, 90: 1, 91: 2}

ASTEROID_TYPES = {
    # радиус, масса, прочность, цвет
    "small": (int(16 * K), 1.0, 20, (120, 190, 255)),
    "medium": (int(31 * K), 3.2, 90, (170, 130, 255)),
    "volatile": (int(22 * K), 1.6, 15, (255, 150, 40)),
}

UPGRADES = {
    "range": ("ДАЛЬНИЙ ЛУЧ", "+25% к дальности\nгравитационного луча", CYAN, 4),
    "chain": ("ЦЕПНАЯ МОЛНИЯ", "Удар брошенным камнем\nбьёт молнией соседей", BLUE, 3),
    "nova": ("РАЗРЫВНАЯ ВОЛНА", "При отпускании камня\nрасходится ударная волна", MAGENTA, 3),
    "shield": ("ЩИТ", "Полное восстановление\nи +25 к максимуму щита", GREEN, 99),
    "turret": ("АВТО-ТУРЕЛЬ", "Дрон стреляет по\nближайшему врагу", YELLOW, 3),
    "slowmo": ("ХРОНОЗАХВАТ", "Захват камня замедляет\nвремя вокруг", PURPLE, 3),
    "repair": ("РЕМОНТ КОРПУСА", "Полное восстановление\nпрочности корпуса", RED, 99),
    "ricochet": ("РИКОШЕТ", "Брошенный камень после\nудара ищет новую цель", TEAL, 3),
    "frag": ("ОСКОЛКИ", "Удар камня разбрасывает\nострые осколки", ORANGE, 3),
    "reflect": ("ОТРАЖАТЕЛЬ", "Камень на луче возвращает\nпули врагов обратно", PINK, 3),
    "cooler": ("ТЕРМОСТАБ", "Взрывчатка перегревается\nзаметно медленнее", ICE, 3),
    "overdrive": ("ФОРСАЖ", "Рывок чаще и таранит\nврагов на пути", AMBER, 3),
    "siphon": ("СИФОН", "Убийства пополняют\nщит корабля", LIME, 3),
}

# Синергии: включаются, когда есть оба апгрейда пары.
SYNERGIES = [
    ("storm", "ШТОРМОВОЙ ФРОНТ", "chain", "nova", "Волна бьёт молниями по 3 врагам", BLUE),
    ("chrono", "ХРОНО-ДРОН", "turret", "slowmo", "Турель вдвое быстрее при захвате", YELLOW),
    ("barrier", "ЖИВОЙ БАРЬЕР", "shield", "siphon", "Убийства ещё и чинят корпус", GREEN),
    ("sniper", "ПРИЦЕЛЬНАЯ ПРАЩА", "range", "ricochet", "Рикошет ищет цели вдвое дальше", CYAN),
    ("thermo", "ТЕРМОЯД", "frag", "cooler", "Взрывы шире и сыплют осколками", ORANGE),
    ("parry", "ПАРИРОВАНИЕ", "reflect", "overdrive", "Рывок отбивает пули вокруг", PINK),
]
SYN_BY_ID = {s[0]: s for s in SYNERGIES}

MODS = {
    "normal": ("", "", WHITE),
    "storm": ("ГРОЗА ВЗРЫВЧАТКИ", "Арена полна нестабильных камней: следи за перегревом", ORANGE),
    "ambush": ("СНАЙПЕРСКАЯ ЗАСАДА", "Много снайперов: срывай прицел камнем и прячься за колоннами", MAGENTA),
    "swarm": ("РОЙ ПЕРЕХВАТЧИКОВ", "Быстрые хрупкие стаи: бей по площади, нужна волна", RED),
    "gravity": ("АНОМАЛЬНАЯ ГРАВИТАЦИЯ", "Колодцы и потоки искажают полёт камней", PURPLE),
    "flank": ("ФЛАНГОВЫЙ УДАР", "Фланкеры заходят сбоку и бросаются на рывке", TEAL),
    "convoy": ("КОНВОЙ", "Штурмовик под прикрытием ремонтников и адаптивных", LIME),
}


def clamp(value, low, high):
    return max(low, min(high, value))


def scale_color(color, k):
    return (clamp(int(color[0] * k), 0, 255), clamp(int(color[1] * k), 0, 255), clamp(int(color[2] * k), 0, 255))


def from_angle(angle, length=1.0):
    return V(math.cos(angle) * length, math.sin(angle) * length)


def safe_norm(vec):
    length = vec.length()
    if length < 1e-6:
        return V(1, 0)
    return vec / length


def angle_diff(a, b):
    return (a - b + math.pi) % TAU - math.pi


def segment_hit(a, b, center, radius):
    """Расстояние вдоль отрезка AB до окружности или None, если пересечения нет."""
    ab = b - a
    length = ab.length()
    if length < 1e-6:
        return None
    direction = ab / length
    t = clamp((center - a).dot(direction), 0, length)
    if (a + direction * t).distance_to(center) <= radius:
        return t
    return None


# ---------------------------------------------------------------- рекорд
def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def record_paths():
    fallback = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "VoidSling")
    return [os.path.join(app_dir(), "voidsling_record.json"),
            os.path.join(fallback, "voidsling_record.json")]


def load_record():
    best = {"score": 0, "wave": 0}
    for path in record_paths():
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            score, wave = int(data.get("score", 0)), int(data.get("wave", 0))
            if score > best["score"]:
                best = {"score": score, "wave": wave}
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    return best


def save_record(record):
    # Основное место - рядом с .exe; запасное - на случай папки без права записи.
    for path in record_paths():
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(record, fh)
            return True
        except OSError:
            continue
    return False


# ---------------------------------------------------------------- звук
class Sound:
    """Синтез всех эффектов в памяти (array + math)."""

    RATE = 22050

    def __init__(self):
        self.sounds = {}
        self.hum_channel = None
        self.last_played = {}
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(self.RATE, -16, 1, 512)
            self.rate, fmt, self.channels = pygame.mixer.get_init()
            if abs(fmt) != 16:
                return
            pygame.mixer.set_num_channels(24)
            pygame.mixer.set_reserved(1)
            self.hum_channel = pygame.mixer.Channel(0)
            self._build()
        except pygame.error:
            self.sounds = {}
            self.hum_channel = None

    def _make(self, duration, func, volume):
        count = int(self.rate * duration)
        data = array("h")
        for i in range(count):
            t = i / self.rate
            sample = int(clamp(func(t, t / duration), -1.0, 1.0) * 32000)
            for _ in range(self.channels):
                data.append(sample)
        snd = pygame.mixer.Sound(buffer=data.tobytes())
        snd.set_volume(volume)
        return snd

    def _build(self):
        rng = random.Random(7)
        sin = math.sin

        def noise(smooth):
            state = [0.0]

            def next_value():
                state[0] += (rng.uniform(-1, 1) - state[0]) * smooth
                return state[0]
            return next_value

        def sweep(f0, f1, duration, wave_shape="sine"):
            phase = [0.0]

            def value(t):
                freq = f0 + (f1 - f0) * (t / duration)
                phase[0] += freq / self.rate
                x = sin(TAU * phase[0])
                if wave_shape == "square":
                    return 0.6 if x > 0 else -0.6
                return x
            return value

        # Гул луча: целое число периодов за 1 с, поэтому петля без щелчков.
        self.sounds["hum"] = self._make(1.0, lambda t, p: (
            0.45 * sin(TAU * 62 * t) + 0.25 * sin(TAU * 124 * t + 2 * sin(TAU * 5 * t))
            + 0.12 * sin(TAU * 311 * t) * (0.5 + 0.5 * sin(TAU * 9 * t))), 0.35)

        n1, s1 = noise(0.35), sweep(190, 50, 0.18)
        self.sounds["hit"] = self._make(0.18, lambda t, p: (n1() * 1.1 + s1(t) * 0.8) * (1 - p) ** 2, 0.5)
        n2, s2 = noise(0.12), sweep(100, 28, 0.7)
        self.sounds["boom"] = self._make(0.7, lambda t, p: (n2() * 2.2 + s2(t) * 0.7) * (1 - p) ** 2.2, 0.7)
        notes = (523, 659, 784, 1047)
        self.sounds["upgrade"] = self._make(0.55, lambda t, p: (
            sin(TAU * notes[min(3, int(p * 5))] * t) * 0.6
            + sin(TAU * notes[min(3, int(p * 5))] * 2 * t) * 0.2) * (1 - p), 0.5)
        n3 = noise(0.5)
        s3 = sweep(280, 900, 0.22)
        self.sounds["dash"] = self._make(0.22, lambda t, p: (n3() * 0.7 + s3(t) * 0.35) * math.sin(math.pi * p), 0.45)
        s4 = sweep(150, 520, 0.16)
        self.sounds["throw"] = self._make(0.16, lambda t, p: s4(t) * (1 - p), 0.4)
        s5 = sweep(420, 780, 0.09)
        self.sounds["grab"] = self._make(0.09, lambda t, p: s5(t) * (1 - p), 0.35)
        s6 = sweep(1500, 180, 0.22, "square")
        self.sounds["laser"] = self._make(0.22, lambda t, p: s6(t) * (1 - p), 0.3)
        s7 = sweep(300, 1400, 0.5)
        self.sounds["charge"] = self._make(0.5, lambda t, p: s7(t) * p * 0.7, 0.18)
        s8 = sweep(900, 420, 0.07, "square")
        self.sounds["turret"] = self._make(0.07, lambda t, p: s8(t) * (1 - p), 0.12)
        n9 = noise(0.9)
        self.sounds["zap"] = self._make(0.14, lambda t, p: n9() * (1 - p) * (1 if sin(TAU * 90 * t) > 0 else 0.2), 0.3)
        s10 = sweep(320, 80, 0.25, "square")
        self.sounds["hurt"] = self._make(0.25, lambda t, p: s10(t) * (1 - p), 0.5)
        self.sounds["clink"] = self._make(0.12, lambda t, p: (
            sin(TAU * 1730 * t) + sin(TAU * 2410 * t)) * 0.4 * (1 - p) ** 2, 0.35)
        # --- звуки новых механик
        self.sounds["overheat"] = self._make(0.3, lambda t, p: (
            0.55 if sin(TAU * 14 * t) > 0 else 0.0) * sin(TAU * 880 * t) * (1 - p * 0.3), 0.22)
        self.sounds["warn"] = self._make(1.0, lambda t, p: (
            1 if sin(TAU * (520 if int(t * 5) % 2 == 0 else 390) * t) > 0 else -1)
            * 0.35 * min(1.0, p * 8) * (1 - p) ** 0.5, 0.28)
        bn = (784, 988, 1319)
        self.sounds["bonus"] = self._make(0.34, lambda t, p: (
            sin(TAU * bn[min(2, int(p * 3))] * t) * 0.55) * (1 - p) ** 1.5, 0.4)
        n12, s12 = noise(0.3), sweep(60, 260, 0.9)
        self.sounds["zone"] = self._make(0.9, lambda t, p: (s12(t) * 0.7 + n12() * 0.25) * math.sin(math.pi * p), 0.4)
        self.sounds["heal"] = self._make(0.2, lambda t, p: sin(TAU * (660 + 300 * p) * t) * 0.4 * (1 - p), 0.25)
        n13 = noise(0.6)
        self.sounds["parry"] = self._make(0.2, lambda t, p: (
            sin(TAU * 980 * t) + sin(TAU * 1470 * t) * 0.7 + n13() * 0.5) * 0.45 * (1 - p) ** 2, 0.4)
        n14 = noise(0.8)
        self.sounds["shard"] = self._make(0.09, lambda t, p: n14() * (1 - p) * 0.8, 0.25)
        mn = (523, 659, 784, 1047, 1319)
        self.sounds["multi"] = self._make(0.6, lambda t, p: (
            sin(TAU * mn[min(4, int(p * 5))] * t) * 0.5
            + sin(TAU * mn[min(4, int(p * 5))] * 2 * t) * 0.2) * (1 - p), 0.45)

    def play(self, name, gap=0.04):
        snd = self.sounds.get(name)
        if snd is None:
            return
        now = pygame.time.get_ticks() / 1000.0
        if now - self.last_played.get(name, -9) < gap:
            return
        self.last_played[name] = now
        snd.play()

    def hum(self, active):
        if self.hum_channel is None or "hum" not in self.sounds:
            return
        if active and not self.hum_channel.get_busy():
            self.hum_channel.play(self.sounds["hum"], loops=-1, fade_ms=60)
        elif not active and self.hum_channel.get_busy():
            self.hum_channel.stop()


# ---------------------------------------------------------------- графика
_glow_cache = {}


def glow_sprite(color, radius):
    radius = max(2, int(radius))
    key = (color, radius)
    sprite = _glow_cache.get(key)
    if sprite is None:
        sprite = pygame.Surface((radius * 2, radius * 2))
        sprite.fill((0, 0, 0))
        steps = min(14, radius)
        for i in range(steps):
            k = (i + 1) / steps
            r = max(1, int(radius * (1 - i / steps)))
            pygame.draw.circle(sprite, scale_color(color, k * k * 0.75), (radius, radius), r)
        if len(_glow_cache) > 600:
            _glow_cache.clear()
        _glow_cache[key] = sprite
    return sprite


def glow(surface, pos, color, radius, intensity=1.0):
    level = int(clamp(intensity, 0, 1) * 10)
    if level <= 0 or radius < 2:
        return
    radius = max(2, int(radius / 2) * 2)
    sprite = glow_sprite(scale_color(color, level / 10), radius)
    surface.blit(sprite, (int(pos[0]) - radius, int(pos[1]) - radius), special_flags=pygame.BLEND_ADD)


def neon_poly(surface, color, points, width=3):
    pygame.draw.polygon(surface, scale_color(color, 0.28), points, width + 5)
    pygame.draw.polygon(surface, color, points, width + 1)
    pygame.draw.polygon(surface, scale_color(color, 1.7), points, 1)


def neon_line(surface, color, a, b, width=2):
    pygame.draw.line(surface, scale_color(color, 0.3), a, b, width + 4)
    pygame.draw.line(surface, color, a, b, width)


def lightning_points(a, b, jitter=14):
    a, b = V(a), V(b)
    direction = safe_norm(b - a)
    normal = V(-direction.y, direction.x)
    count = max(3, int(a.distance_to(b) / 28))
    points = [a]
    for i in range(1, count):
        points.append(a.lerp(b, i / count) + normal * random.uniform(-jitter, jitter))
    points.append(b)
    return points


class Particle:
    __slots__ = ("pos", "vel", "life", "max_life", "color", "size")

    def __init__(self, pos, vel, life, color, size):
        self.pos = V(pos)
        self.vel = V(vel)
        self.life = self.max_life = life
        self.color = color
        self.size = size


class Ring:
    __slots__ = ("pos", "radius", "life", "max_life", "color")

    def __init__(self, pos, radius, color, life=0.35):
        self.pos = V(pos)
        self.radius = radius
        self.color = color
        self.life = self.max_life = life




# ---------------------------------------------------------------- объекты
class Player:
    RADIUS = int(15 * K)

    def __init__(self):
        self.pos = V(WORLD_W / 2, WORLD_H / 2)
        self.vel = V(0, 0)
        self.angle = -math.pi / 2
        self.hp = self.max_hp = 100.0
        self.shield = self.max_shield = 50.0
        self.shield_delay = 0.0
        self.invuln = 0.0
        self.dash_time = 0.0
        self.dash_cooldown = 0.0
        self.dash_max_cooldown = 1.8
        self.dash_hit = set()
        self.thrust = V(0, 0)
        self.trail = []


class Asteroid:
    def __init__(self, pos, kind, vel=None):
        radius, mass, hp, color = ASTEROID_TYPES[kind]
        self.kind = kind
        self.pos = V(pos)
        self.vel = V(vel) if vel is not None else from_angle(random.uniform(0, TAU), random.uniform(15, 60) * K)
        self.radius = radius
        self.mass = mass
        self.hp = hp
        self.color = color
        self.angle = random.uniform(0, TAU)
        self.spin = random.uniform(-1.2, 1.2)
        count = 7 if kind == "small" else 11
        self.shape = [(i * TAU / count, radius * random.uniform(0.76, 1.15)) for i in range(count)]
        self.held = False
        self.thrown = 0.0
        self.dead = False
        self.hit_cooldown = {}
        self.trail = []
        self.heat = 0.0          # перегрев взрывного камня в руке
        self.bounces = 0         # отскоки от стен/колонн за бросок
        self.ric_left = 0        # сколько перенаправлений рикошетом осталось
        self.zone_time = -9.0    # когда камень последний раз был в аномалии
        self.zone_bonus = False


class Enemy:
    STATS = {
        # радиус, здоровье, очки, цвет
        "interceptor": (int(16 * K), 30, 100, RED),
        "sniper": (int(18 * K), 40, 175, MAGENTA),
        "shielder": (int(27 * K), 90, 300, YELLOW),
        "flanker": (int(14 * K), 26, 140, TEAL),
        "medic": (int(16 * K), 34, 220, GREEN),
        "heavy": (int(30 * K), 150, 350, LIME),
        "adaptive": (int(18 * K), 70, 320, ICE),
    }
    NAMES = {"interceptor": "ПЕРЕХВАТЧИК", "sniper": "СНАЙПЕР", "shielder": "ЩИТОНОСЕЦ", "flanker": "ФЛАНКЕР",
             "medic": "РЕМОНТНИК", "heavy": "ШТУРМОВИК", "adaptive": "АДАПТИВНЫЙ"}
    CONTACT = {"interceptor": 18, "sniper": 10, "shielder": 24, "flanker": 16, "medic": 8, "heavy": 26,
               "adaptive": 16}

    def __init__(self, pos, kind, wave, mod="normal"):
        radius, hp, score, color = self.STATS[kind]
        self.kind = kind
        self.pos = V(pos)
        self.vel = V(0, 0)
        self.radius = radius
        self.hp = self.max_hp = hp * (1 + 0.09 * (wave - 1)) * (0.7 if mod == "swarm" and kind == "interceptor" else 1.0)
        self.score = score
        self.color = color
        self.angle = random.uniform(0, TAU)
        self.warp = 1.1
        self.stun = 0.0
        self.flash = 0.0
        self.cooldown = random.uniform(1.5, 3.0)
        self.aim_time = 0.0
        self.aim_angle = 0.0
        self.strafe = random.choice((-1, 1))
        self.speed_mult = min(1.5, 1 + 0.035 * (wave - 1)) * (1.12 if mod == "swarm" else 1.0)
        self.dead = False
        self.charge = 0.0            # замах: рывок фланкера / залп штурмовика / выстрел адаптивного
        self.charge_dir = V(1, 0)
        self.dash = 0.0              # длительность рывка фланкера
        self.evade_cd = 0.0
        self.heal_target = None
        self.heal_sound = 0.0
        self.adapt = {}              # сколько раз получал урон каждого типа


class Bullet:
    def __init__(self, pos, vel, damage, friendly=True, life=1.2, color=None):
        self.pos = V(pos)
        self.vel = V(vel)
        self.damage = damage
        self.life = life
        self.friendly = friendly
        self.color = color or (YELLOW if friendly else ORANGE)
        self.dead = False


class Pillar:
    """Статичный ориентир: укрытие от снайперов, ловушка для рикошетов."""

    def __init__(self, pos, radius):
        self.pos = V(pos)
        self.radius = radius
        self.flash = 0.0
        self.angle = random.uniform(0, TAU)


class Zone:
    KINDS = {
        "well": ("ГРАВИТАЦИОННЫЙ КОЛОДЕЦ", PURPLE),
        "repulsor": ("ОТТАЛКИВАТЕЛЬ", ORANGE),
        "vortex": ("ТУРБУЛЕНТНОСТЬ", BLUE),
        "stream": ("СКОРОСТНОЙ ПОТОК", YELLOW),
        "stabilizer": ("СТАБИЛИЗАТОР", GREEN),
    }

    def __init__(self, kind, pos, radius, life, angle=0.0):
        self.kind = kind
        self.pos = V(pos)
        self.radius = radius
        self.life = life
        self.age = 0.0
        self.angle = angle
        self.spin = random.choice((-1, 1))
        self.name, self.color = self.KINDS[kind]

    def strength(self):
        return clamp(min(self.age / 1.0, (self.life - self.age) / 2.0), 0.0, 1.0)


# ---------------------------------------------------------------- игровой мир
class World:
    BASE_RANGE = 300 * K
    AIM_DURATION = 1.35
    AIM_LOCK = 0.4
    SHIELD_ARC = math.radians(70)
    HEAT_TIME = 3.6

    def __init__(self, sound):
        self.sound = sound
        self.player = Player()
        self.asteroids = []
        self.enemies = []
        self.bullets = []
        self.pillars = []
        self.zones = []
        self.particles = []
        self.rings = []
        self.arcs = []      # (точки, оставшееся время)
        self.texts = []     # [позиция, строка, цвет, время]
        self.feed = []      # лента бонусов [строка, цвет, время]
        self.upgrades = {key: 0 for key in UPGRADES}
        self.score = 0
        self.wave = 0
        self.mod = "normal"
        self.last_mod = "normal"
        self.combo = 0
        self.combo_timer = 0.0
        self.combo_pulse = 0.0
        self.best_combo = 0
        self.shake = 0.0
        self.held = None
        self.beam_on = False
        self.aim = V(self.player.pos)
        self.nova_cooldown = 0.0
        self.turret_timer = 0.0
        self.turret_angle = 0.0
        self.slow_energy = 1.0
        self.slow_active = False
        self.spawn_queue = []
        self.spawn_timer = 0.0
        self.asteroid_timer = 0.0
        self.zone_timer = 14.0
        self.clear_timer = 0.0
        self.wave_banner = 0.0
        self.wave_banner_max = 3.2
        self.wave_time = 0.0
        self.wave_par = 60.0
        self.wave_total = 0
        self.clear_bonus = 0
        self.game_over = False
        self.wave_cleared = False
        self.time = 0.0
        self.player_stabilized = False
        self.cause_kills = {}
        self.blast_chain = 0
        self.last_blast = -9.0
        self.heat_beep = 0.0
        for _ in range(26):
            self.spawn_asteroid(min_distance=200 * K)
        self.next_wave()

    # ---------- свойства и синергии
    @property
    def beam_range(self):
        return self.BASE_RANGE * (1 + 0.25 * self.upgrades["range"])

    @property
    def multiplier(self):
        return min(10.0, 1 + 0.2 * self.combo)

    def has_syn(self, sid):
        _id, _name, a, b = SYN_BY_ID[sid][:4]
        return self.upgrades[a] > 0 and self.upgrades[b] > 0

    def active_synergies(self):
        return [s for s in SYNERGIES if self.upgrades[s[2]] > 0 and self.upgrades[s[3]] > 0]

    def rank(self):
        m = self.multiplier
        if m >= 9:
            return "СИНГУЛЯРНОСТЬ", MAGENTA
        if m >= 6:
            return "ШТОРМ", ORANGE
        if m >= 4:
            return "ОГОНЬ", YELLOW
        if m >= 2:
            return "РАЗГОН", CYAN
        return "", GREY

    # ---------- волны и спавн
    def pick_mod(self):
        n = self.wave
        if n <= 2:
            return "normal"
        pool = ["storm", "ambush", "swarm", "gravity", "flank", "normal"]
        if n >= 5:
            pool.append("convoy")
        pool = [m for m in pool if m != self.last_mod] or pool
        return random.choice(pool)

    def build_queue(self):
        n, mod = self.wave, self.mod
        ic, sn = min(12, 2 + n), min(7, n - 1)
        sh = min(6, (n - 1) // 2 + 1) if n >= 3 else 0
        fl = min(4, (n - 1) // 2) if n >= 3 else 0
        md = min(2, (n - 2) // 3) if n >= 4 else 0
        hv = min(3, (n - 3) // 3) if n >= 5 else 0
        ad = min(3, (n - 4) // 3) if n >= 6 else 0
        if mod == "storm":
            ic, sn, sh, fl = min(9, 3 + n // 2), min(3, sn), min(3, sh), min(2, fl)
        elif mod == "ambush":
            ic, sn, sh, fl = 3, min(10, 3 + n // 2), min(2, sh), 0
        elif mod == "swarm":
            ic, sn, sh, fl = min(20, 6 + n), min(2, sn), 0, min(3, max(fl, 2))
        elif mod == "gravity":
            ic, sn, sh, fl = int(ic * 0.8), int(sn * 0.8), int(sh * 0.8), int(fl * 0.8)
        elif mod == "flank":
            ic, sn, sh, fl = 3, 1, 0, min(9, 3 + n // 2)
        elif mod == "convoy":
            ic, sn, sh, fl = 3, min(2, sn), 2, 0
            hv, md, ad = min(4, 1 + n // 4), 2, min(3, 1 + n // 5)
        queue = (["interceptor"] * ic + ["sniper"] * max(0, sn) + ["shielder"] * sh + ["flanker"] * fl
                 + ["medic"] * md + ["heavy"] * hv + ["adaptive"] * ad)
        random.shuffle(queue)
        self.spawn_queue = queue
        self.wave_total = len(queue)
        self.wave_par = 18 + 2.6 * len(queue)

    def new_pillars(self):
        self.pillars = []
        count = 4 + min(4, self.wave // 2) + (3 if self.mod == "ambush" else 0)
        for _ in range(count):
            for _try in range(40):
                pos = V(random.uniform(220 * K, WORLD_W - 220 * K), random.uniform(220 * K, WORLD_H - 220 * K))
                if pos.distance_to(self.player.pos) < 330 * K:
                    continue
                if any(pos.distance_to(o.pos) < 330 * K for o in self.pillars):
                    continue
                self.pillars.append(Pillar(pos, int(K * random.uniform(34, 54))))
                break

    def next_wave(self):
        self.wave += 1
        self.last_mod = self.mod
        self.mod = self.pick_mod()
        self.build_queue()
        self.new_pillars()
        want = 0 if self.wave < 2 else min(5, 1 + self.wave // 2)
        if self.mod == "gravity":
            want = 5
            for kind in ("well", "repulsor", "well", "stream", "vortex"):
                if len(self.zones) >= want:
                    break
                self.spawn_zone(kind)
        while len(self.zones) < want:
            self.spawn_zone()
        self.spawn_timer = self.wave_banner_max
        self.clear_timer = 0.0
        self.wave_time = 0.0
        self.clear_bonus = 0
        self.wave_cleared = False
        self.wave_banner = self.wave_banner_max
        self.zone_timer = random.uniform(10, 16)
        if self.mod != "normal":
            self.sound.play("warn", 0)

    def random_point(self, min_distance):
        point = V(WORLD_W / 2, WORLD_H / 2)
        for _ in range(40):
            point = V(random.uniform(60 * K, WORLD_W - 60 * K), random.uniform(60 * K, WORLD_H - 60 * K))
            if point.distance_to(self.player.pos) >= min_distance:
                break
        return point

    def spawn_asteroid(self, min_distance=650 * K):
        roll = random.random()
        if self.mod == "storm":
            kind = "small" if roll < 0.25 else ("medium" if roll < 0.45 else "volatile")
        elif self.mod == "ambush":
            kind = "small" if roll < 0.35 else ("medium" if roll < 0.75 else "volatile")
        else:
            kind = "small" if roll < 0.5 else ("medium" if roll < 0.8 else "volatile")
        self.asteroids.append(Asteroid(self.random_point(min_distance), kind))

    def spawn_zone(self, kind=None):
        if kind is None:
            kind = random.choice(("well", "repulsor", "vortex", "stream", "stabilizer", "well", "stabilizer"))
        radius = K * random.uniform(170, 250)
        pos = self.random_point(radius + 150 * K)
        for _ in range(30):
            pos = V(random.uniform(radius * 0.6, WORLD_W - radius * 0.6),
                    random.uniform(radius * 0.6, WORLD_H - radius * 0.6))
            if pos.distance_to(self.player.pos) > radius + 160 * K and all(
                    pos.distance_to(z.pos) > z.radius + radius for z in self.zones):
                break
        zone = Zone(kind, pos, radius, random.uniform(32, 46), random.uniform(0, TAU))
        self.zones.append(zone)
        self.rings.append(Ring(pos, radius, zone.color, 0.8))
        self.add_text(pos, zone.name, zone.color)
        self.sound.play("zone", 0.3)

    def update_zones(self, dt):
        for zone in self.zones:
            zone.age += dt
        self.zones = [z for z in self.zones if z.age < z.life]
        self.zone_timer -= dt
        if self.zone_timer <= 0:
            self.zone_timer = random.uniform(12, 18)
            if self.wave >= 2 and len(self.zones) < min(6, 2 + self.wave // 2):
                self.spawn_zone()

    def zone_accel(self, zone, pos):
        off = pos - zone.pos
        dist = off.length()
        if dist >= zone.radius or zone.kind == "stabilizer":
            return None
        s = zone.strength()
        fall = 1 - dist / zone.radius
        if zone.kind == "well":
            return -safe_norm(off) * (1500 * K * fall * min(1.0, dist / (0.25 * zone.radius)) * s)
        if zone.kind == "repulsor":
            return safe_norm(off) * (1500 * K * fall * s)
        if zone.kind == "vortex":
            n = safe_norm(off)
            tangent = V(-n.y, n.x) * zone.spin
            jitter = V(math.sin(self.time * 7 + pos.x * 0.013), math.cos(self.time * 6 + pos.y * 0.011))
            return tangent * (1300 * K * fall * s) + jitter * (320 * K * fall * s)
        return from_angle(zone.angle, 1700 * K * min(1.0, fall * 1.8) * s)

    def in_anomaly(self, pos):
        for z in self.zones:
            if z.kind != "stabilizer" and z.strength() > 0.2 and pos.distance_to(z.pos) < z.radius:
                return True
        return False

    def in_zone_kind(self, pos, kind):
        return any(z.kind == kind and z.strength() > 0.2 and pos.distance_to(z.pos) < z.radius for z in self.zones)

    def apply_zone_forces(self, dt):
        p = self.player
        self.player_stabilized = self.in_zone_kind(p.pos, "stabilizer")
        if not self.zones:
            return
        for z in self.zones:
            if z.strength() <= 0:
                continue
            for ast in self.asteroids:
                if ast.dead:
                    continue
                if z.kind == "stabilizer":
                    if not ast.held and ast.pos.distance_to(z.pos) < z.radius:
                        ast.vel *= math.exp(-0.8 * dt)
                    continue
                acc = self.zone_accel(z, ast.pos)
                if acc is None:
                    continue
                ast.zone_time = self.time
                ast.vel += acc * (dt * (0.4 if ast.held else 1.0) / math.sqrt(ast.mass))
            for enemy in self.enemies:
                if enemy.dead or enemy.warp > 0 or enemy.pos.distance_to(z.pos) >= z.radius:
                    continue
                if z.kind == "stabilizer":
                    enemy.vel *= math.exp(-1.6 * dt)
                    continue
                acc = self.zone_accel(z, enemy.pos)
                if acc is not None:
                    enemy.vel += acc * dt * (0.35 if enemy.kind in ("shielder", "heavy") else 0.7)
            if z.kind != "stabilizer" and p.dash_time <= 0 and not self.game_over:
                acc = self.zone_accel(z, p.pos)
                if acc is not None:
                    p.vel += acc * dt * 0.4
            for b in self.bullets:
                acc = self.zone_accel(z, b.pos) if z.kind != "stabilizer" else None
                if acc is not None:
                    b.vel += acc * dt * 0.6

    def roll_upgrades(self):
        pool = [k for k in UPGRADES if k != "repair" and self.upgrades[k] < UPGRADES[k][3]]
        completing = [k for k in pool if self.synergy_for(k)]
        choices = []
        if completing and random.random() < 0.65:
            choices.append(random.choice(completing))
        rest = [k for k in pool if k not in choices]
        choices += random.sample(rest, min(3 - len(choices), len(rest)))
        random.shuffle(choices)
        if len(choices) < 3:
            choices.append("repair")
        return choices

    def synergy_for(self, key):
        """Синергия, которую замкнёт выбор этого апгрейда (если она ещё не активна)."""
        for syn in SYNERGIES:
            if key in (syn[2], syn[3]):
                other = syn[3] if key == syn[2] else syn[2]
                if self.upgrades[other] > 0 and self.upgrades[key] == 0:
                    return syn
        return None

    def apply_upgrade(self, key):
        player = self.player
        self.upgrades[key] += 1
        if key == "shield":
            player.max_shield += 25
            player.shield = player.max_shield
        elif key == "repair":
            player.hp = player.max_hp
        elif key == "overdrive":
            player.dash_max_cooldown = 1.8 * (1 - 0.17 * self.upgrades["overdrive"])
        player.hp = min(player.max_hp, player.hp + 15)
        player.invuln = 1.5
        self.bullets = []
        self.sound.play("upgrade", 0)

    # ---------- эффекты
    def burst(self, pos, color, count, speed, life=0.6, size=7):
        for _ in range(count):
            vel = from_angle(random.uniform(0, TAU), random.uniform(speed * 0.2, speed) * K)
            self.particles.append(Particle(pos, vel, random.uniform(life * 0.4, life), color,
                                           random.uniform(size * 0.5, size) * 1.3))
        if len(self.particles) > 800:
            del self.particles[:len(self.particles) - 800]

    def add_shake(self, amount):
        self.shake = min(1.0, self.shake + amount)

    def add_text(self, pos, text, color):
        self.texts.append([V(pos), text, color, 1.1])

    def add_combo(self, speed=0, amount=None):
        self.combo += (1 + int(speed // 650)) if amount is None else amount
        self.combo_timer = 3.5
        self.combo_pulse = 1.0
        self.best_combo = max(self.best_combo, self.combo)

    def bonus(self, label, points, combo, color, pos=None):
        gained = int(points * self.multiplier)
        self.score += gained
        self.add_combo(amount=combo)
        self.feed.insert(0, ["%s +%d" % (label, gained), color, 3.2])
        del self.feed[5:]
        if pos is not None:
            self.add_text(pos + V(0, -34 * K), label, color)
        self.sound.play("bonus", 0.08)

    # ---------- урон
    def hurt_player(self, damage, source=None):
        player = self.player
        if self.game_over or player.invuln > 0 or player.dash_time > 0:
            return False
        absorbed = min(player.shield, damage)
        player.shield -= absorbed
        player.hp -= damage - absorbed
        player.shield_delay = 5.0
        player.invuln = 0.7
        self.combo //= 2          # удар по кораблю режет комбо вдвое
        self.add_shake(0.45)
        self.burst(player.pos, CYAN if absorbed else RED, 18, 260)
        self.sound.play("hurt")
        if source is not None:
            player.vel += safe_norm(player.pos - source) * 260 * K
        if player.hp <= 0:
            player.hp = 0
            self.game_over = True
            self.release(throw=False)
            self.burst(player.pos, CYAN, 90, 520, 1.4, 11)
            self.rings.append(Ring(player.pos, 240 * K, CYAN, 0.8))
            self.add_shake(1.0)
            self.sound.play("boom", 0)
        return True

    def shield_blocks(self, enemy, source):
        if enemy.kind != "shielder" or source is None:
            return False
        to_source = source - enemy.pos
        return abs(angle_diff(math.atan2(to_source.y, to_source.x), enemy.angle)) < self.SHIELD_ARC

    def damage_enemy(self, enemy, damage, source=None, pierce=False, cause=None, dtype="rock"):
        """Наносит урон. Возвращает False, если удар принят щитом."""
        if enemy.dead or enemy.warp > 0:
            return False
        if not pierce and self.shield_blocks(enemy, source):
            contact = enemy.pos + safe_norm(source - enemy.pos) * (enemy.radius + 8 * K)
            self.burst(contact, YELLOW, 8, 220, 0.35, 5)
            self.sound.play("clink", 0.08)
            return False
        if enemy.kind == "adaptive":
            hits = enemy.adapt.get(dtype, 0)
            mult = max(0.35, 1 - 0.2 * hits)
            enemy.adapt[dtype] = hits + 1
            damage *= mult
            if mult < 0.85:
                self.add_text(enemy.pos + V(0, -30 * K), "АДАПТАЦИЯ", ICE)
        if enemy.aim_time > 0 or enemy.charge > 0:
            enemy.aim_time = 0.0
            enemy.charge = 0.0
            enemy.cooldown = max(enemy.cooldown, 1.3)
            self.bonus("ПРЕРВАНО", 150, 2, ORANGE, enemy.pos)
        enemy.hp -= damage
        enemy.flash = 0.12
        if enemy.hp <= 0:
            self.kill_enemy(enemy, cause)
        return True

    def kill_enemy(self, enemy, cause=None):
        enemy.dead = True
        points = int(enemy.score * self.multiplier)
        self.score += points
        self.add_text(enemy.pos, "+%d" % points, enemy.color)
        self.burst(enemy.pos, enemy.color, 36, 380, 0.9, 9)
        self.rings.append(Ring(enemy.pos, enemy.radius * 3.5, enemy.color))
        self.add_shake(0.25)
        self.sound.play("boom", 0.08)
        lvl = self.upgrades["siphon"]
        if lvl:
            self.player.shield = min(self.player.max_shield, self.player.shield + 8 * lvl)
            if self.has_syn("barrier"):
                self.player.hp = min(self.player.max_hp, self.player.hp + 4)
        if cause is not None:
            key = id(cause)
            if len(self.cause_kills) > 60:
                self.cause_kills.clear()
            count = self.cause_kills.get(key, 0) + 1
            self.cause_kills[key] = count
            if count >= 2:
                self.bonus("МУЛЬТИ-УБИЙСТВО x%d" % count, 200 * (count - 1), count, YELLOW, enemy.pos)
                self.sound.play("multi", 0.1)

    def chain_lightning(self, origin_enemy, cause=None):
        level = self.upgrades["chain"]
        if level <= 0:
            return
        current = origin_enemy.pos
        visited = {id(origin_enemy)}
        for _ in range(1 + level):
            targets = [e for e in self.enemies if not e.dead and e.warp <= 0 and id(e) not in visited
                       and e.pos.distance_to(current) < 280 * K]
            if not targets:
                break
            target = min(targets, key=lambda e: e.pos.distance_squared_to(current))
            visited.add(id(target))
            self.arcs.append([lightning_points(current, target.pos, 14 * K), 0.22])
            self.damage_enemy(target, 16 + 7 * level, pierce=True, cause=cause, dtype="chain")
            current = V(target.pos)
            self.sound.play("zap")

    def spawn_shards(self, pos, count, damage, base_angle=None, spread=TAU):
        for i in range(count):
            if base_angle is None:
                ang = random.uniform(0, TAU)
            else:
                ang = base_angle + random.uniform(-spread / 2, spread / 2)
            self.bullets.append(Bullet(pos, from_angle(ang, random.uniform(560, 760) * K), damage,
                                       True, 0.5, ORANGE))
        self.sound.play("shard", 0.05)

    def explode(self, asteroid):
        if asteroid.dead:
            return
        asteroid.dead = True
        if asteroid is self.held:
            self.held = None
            asteroid.held = False
        heat = asteroid.heat
        thermo = self.has_syn("thermo")
        pos = V(asteroid.pos)
        radius = 165 * K * (1 + 0.35 * heat) * (1.15 if thermo else 1.0)
        damage = 70 * (1 + 0.6 * heat)
        self.burst(pos, ORANGE, 55, 520, 0.9, 11)
        self.burst(pos, YELLOW, 20, 300, 0.6, 8)
        self.rings.append(Ring(pos, radius, ORANGE, 0.45))
        self.add_shake(0.55)
        self.sound.play("boom", 0.06)
        if self.time - self.last_blast < 1.3:
            self.blast_chain += 1
        else:
            self.blast_chain = 1
        self.last_blast = self.time
        if self.blast_chain >= 2:
            self.bonus("ЦЕПНАЯ ДЕТОНАЦИЯ x%d" % self.blast_chain, 120 * self.blast_chain, self.blast_chain,
                       ORANGE, pos)
        for enemy in list(self.enemies):
            if enemy.pos.distance_to(pos) < radius + enemy.radius:
                if self.damage_enemy(enemy, damage, source=pos, cause=asteroid, dtype="blast"):
                    self.add_combo(0)
                enemy.vel += safe_norm(enemy.pos - pos) * 300 * K
                enemy.stun = max(enemy.stun, 0.3)
        for other in list(self.asteroids):
            if other.dead or other.pos.distance_to(pos) >= radius + other.radius:
                continue
            other.vel += safe_norm(other.pos - pos) * (420 * K / other.mass)
            if other.kind == "volatile":
                other.hp = 0    # цепная детонация на следующем шаге
        if self.player.pos.distance_to(pos) < radius * 0.8:
            self.hurt_player(24, pos)
        if thermo:
            self.spawn_shards(pos, 8, 12)

    def break_asteroid(self, asteroid):
        if asteroid.dead:
            return
        if asteroid.kind == "volatile":
            self.explode(asteroid)
            return
        asteroid.dead = True
        if asteroid is self.held:
            self.held = None
            asteroid.held = False
        self.burst(asteroid.pos, asteroid.color, 14 if asteroid.kind == "small" else 28, 260, 0.6, 7)
        self.sound.play("hit")
        if asteroid.kind == "medium" and len(self.asteroids) < 44:
            speed = asteroid.vel.length()
            moving = speed > 150 * K
            base = math.atan2(asteroid.vel.y, asteroid.vel.x) if moving else random.uniform(0, TAU)
            for i in range(3):
                ang = base + (i - 1) * 0.75 + random.uniform(-0.15, 0.15)
                frag = Asteroid(asteroid.pos + from_angle(ang, 24 * K), "small",
                                from_angle(ang, max(300 * K, speed * 0.6) if moving else 120 * K))
                if moving and (asteroid.thrown > 0 or speed > 260 * K):
                    frag.thrown = 0.9     # обломки тоже могут бить: серия ударов одним броском
                self.asteroids.append(frag)

    # ---------- гравитационный луч
    def find_grab_target(self):
        player = self.player
        reach = self.beam_range
        direction = safe_norm(self.aim - player.pos)
        end = player.pos + direction * reach
        best, best_key = None, None
        for ast in self.asteroids:
            if ast.dead or ast.pos.distance_to(player.pos) > reach + ast.radius:
                continue
            near_cursor = ast.pos.distance_to(self.aim)
            if near_cursor <= ast.radius + 34 * K:
                key = (0, near_cursor)
            else:
                along = segment_hit(player.pos, end, ast.pos, ast.radius + 16 * K)
                if along is None:
                    continue
                key = (1, along)
            if best_key is None or key < best_key:
                best, best_key = ast, key
        return best

    def release(self, throw=True):
        ast = self.held
        self.held = None
        if ast is None:
            return
        ast.held = False
        if not throw:
            return
        player = self.player
        # Накопленная при раскрутке скорость сохраняется целиком, плюс лёгкий толчок к курсору.
        direction = safe_norm(self.aim - ast.pos)
        ast.vel = ast.vel * 1.12 + direction * (430 * K / math.sqrt(ast.mass))
        if ast.vel.length() > 1600 * K:
            ast.vel.scale_to_length(1600 * K)
        arm = ast.pos - player.pos
        if arm.length_squared() > 1:
            omega = arm.cross(ast.vel - player.vel) / arm.length_squared()
            ast.spin = clamp(omega * 1.5, -14, 14)
        ast.thrown = 2.4
        ast.hit_cooldown = {}
        ast.bounces = 0
        ast.zone_bonus = False
        ast.ric_left = self.upgrades["ricochet"]
        self.sound.play("throw")
        level = self.upgrades["nova"]
        if level > 0 and self.nova_cooldown <= 0:
            self.nova_cooldown = 1.2
            self.nova(V(ast.pos), (120 + 40 * level) * K, 10 + 9 * level, ast)

    def nova(self, pos, radius, damage, skip):
        self.rings.append(Ring(pos, radius, MAGENTA, 0.4))
        self.burst(pos, MAGENTA, 20, 340, 0.45, 7)
        self.add_shake(0.15)
        self.sound.play("zap")
        for enemy in list(self.enemies):
            if enemy.warp <= 0 and enemy.pos.distance_to(pos) < radius + enemy.radius:
                self.damage_enemy(enemy, damage, source=pos, cause=skip, dtype="nova")
                enemy.vel += safe_norm(enemy.pos - pos) * 420 * K
                enemy.stun = max(enemy.stun, 0.35)
        for ast in self.asteroids:
            if ast is not skip and not ast.dead and ast.pos.distance_to(pos) < radius:
                ast.vel += safe_norm(ast.pos - pos) * (240 * K / ast.mass)
        for bullet in self.bullets:
            if not bullet.friendly and bullet.pos.distance_to(pos) < radius:
                bullet.dead = True
        if self.has_syn("storm"):
            level = self.upgrades["chain"]
            near = sorted((e for e in self.enemies if not e.dead and e.warp <= 0),
                          key=lambda e: e.pos.distance_squared_to(pos))[:3]
            for target in near:
                if target.pos.distance_to(pos) < 450 * K:
                    self.arcs.append([lightning_points(pos, target.pos, 14 * K), 0.22])
                    self.damage_enemy(target, 14 + 6 * level, pierce=True, cause=skip, dtype="chain")

    # ---------- рывок
    def dash(self, move):
        player = self.player
        if player.dash_cooldown > 0 or self.game_over:
            return
        if move.length_squared() > 0:
            direction = safe_norm(move)
        else:
            direction = safe_norm(self.aim - player.pos)
        player.vel = direction * 980 * K
        player.dash_time = 0.22
        player.dash_hit = set()
        player.invuln = max(player.invuln, 0.32)
        player.dash_cooldown = player.dash_max_cooldown
        self.burst(player.pos, CYAN, 22, 240, 0.4, 8)
        self.sound.play("dash")

    # ---------- обновление
    def update(self, dt, move, aim, beam):
        self.aim = V(aim)
        self.beam_on = beam and not self.game_over
        self.time += dt

        if self.beam_on and self.held is None:
            target = self.find_grab_target()
            if target is not None:
                self.held = target
                target.held = True
                target.thrown = 0
                self.sound.play("grab")
        elif not self.beam_on and self.held is not None:
            self.release(throw=not self.game_over)

        # Замедление времени тратит заряд, пока камень удерживается.
        level = self.upgrades["slowmo"]
        scale = 1.0
        self.slow_active = False
        if level > 0:
            if self.held is not None and self.slow_energy > 0:
                self.slow_active = True
                scale = (0.7, 0.55, 0.42)[level - 1]
                self.slow_energy = max(0.0, self.slow_energy - dt / (2.0 + 0.7 * level))
            elif self.held is None:
                self.slow_energy = min(1.0, self.slow_energy + dt / 4.0)
            if self.player_stabilized:
                self.slow_energy = min(1.0, self.slow_energy + dt / 2.5)

        wdt = dt * scale
        self.update_zones(dt)
        self.apply_zone_forces(wdt)
        self.update_player(dt, move)
        if self.held is not None:
            self.update_held(dt)
        self.update_asteroids(wdt, dt)
        self.update_enemies(wdt)
        self.update_bullets(dt, wdt)
        if not self.game_over:
            self.update_turret(dt)
            self.update_spawning(wdt)
            if self.wave_banner <= 0 and not self.wave_cleared:
                self.wave_time += dt
        self.update_effects(dt)

        self.asteroids = [a for a in self.asteroids if not a.dead]
        self.enemies = [e for e in self.enemies if not e.dead]
        self.bullets = [b for b in self.bullets if not b.dead]

    def update_player(self, dt, move):
        p = self.player
        p.invuln = max(0.0, p.invuln - dt)
        p.dash_cooldown = max(0.0, p.dash_cooldown - dt * (3.0 if self.player_stabilized else 1.0))
        p.shield_delay = max(0.0, p.shield_delay - dt)
        if not self.game_over:
            if p.shield_delay <= 0:
                p.shield = min(p.max_shield, p.shield + 6 * dt * (2.0 if self.has_syn("barrier") else 1.0))
            if self.player_stabilized:
                p.shield = min(p.max_shield, p.shield + 28 * dt)
        if self.game_over:
            p.thrust = V(0, 0)
            return
        p.thrust = safe_norm(move) if move.length_squared() > 0 else V(0, 0)
        if p.dash_time > 0:
            p.dash_time -= dt
            self.particles.append(Particle(p.pos, (0, 0), 0.25, CYAN, 22))
            self.dash_ram()
        else:
            p.vel += p.thrust * 760 * K * dt
            p.vel *= math.exp(-1.15 * dt)
            if p.vel.length() > 460 * K:
                p.vel *= math.exp(-4.0 * dt)
        p.pos += p.vel * dt
        for axis, limit in ((0, WORLD_W), (1, WORLD_H)):
            if p.pos[axis] < p.RADIUS:
                p.pos[axis] = p.RADIUS
                p.vel[axis] = abs(p.vel[axis]) * 0.5
            elif p.pos[axis] > limit - p.RADIUS:
                p.pos[axis] = limit - p.RADIUS
                p.vel[axis] = -abs(p.vel[axis]) * 0.5
        for pl in self.pillars:
            off = p.pos - pl.pos
            reach = p.RADIUS + pl.radius
            if off.length_squared() < reach * reach:
                normal = safe_norm(off)
                p.pos = pl.pos + normal * reach
                vn = p.vel.dot(normal)
                if vn < 0:
                    p.vel -= normal * vn * 1.5
        look = self.aim - p.pos
        if look.length_squared() > 4:
            p.angle = math.atan2(look.y, look.x)
        if p.thrust.length_squared() > 0:
            vel = -p.thrust * random.uniform(180, 300) * K + p.vel * 0.5
            vel.rotate_ip(random.uniform(-16, 16))
            self.particles.append(Particle(p.pos - p.thrust * 15 * K, vel, 0.28, BLUE, 10))
        p.trail.append(V(p.pos))
        if len(p.trail) > 30:
            del p.trail[0]

    def dash_ram(self):
        """Форсаж: рывок таранит врагов на пути."""
        level = self.upgrades["overdrive"]
        if level <= 0:
            return
        p = self.player
        for enemy in self.enemies:
            if enemy.dead or enemy.warp > 0 or id(enemy) in p.dash_hit:
                continue
            if enemy.pos.distance_to(p.pos) < enemy.radius + p.RADIUS + 10 * K:
                p.dash_hit.add(id(enemy))
                if self.damage_enemy(enemy, 22 + 10 * level, source=p.pos, cause=p, dtype="ram"):
                    self.add_combo(0)
                    enemy.vel += safe_norm(enemy.pos - p.pos) * 420 * K
                    enemy.stun = max(enemy.stun, 0.4)
                    self.burst(enemy.pos, AMBER, 14, 300, 0.4, 7)
                    self.add_shake(0.25)
                    self.sound.play("hit")

    def update_held(self, dt):
        p, ast = self.player, self.held
        to_aim = self.aim - p.pos
        distance = clamp(to_aim.length(), 70 * K, self.beam_range * 0.85)
        target = p.pos + safe_norm(to_aim) * distance
        # Пружина с демпфированием: круговые движения мышью раскручивают камень как пращу.
        stiffness = 85 / math.sqrt(ast.mass)
        damping = 7.5 / ast.mass ** 0.25
        ast.vel += ((target - ast.pos) * stiffness - (ast.vel - p.vel) * damping) * dt
        if ast.vel.length() > 1400 * K:
            ast.vel.scale_to_length(1400 * K)
        if ast.pos.distance_to(p.pos) > self.beam_range * 1.35:
            self.release(throw=False)
            return
        if ast.kind == "volatile":
            if self.in_zone_kind(ast.pos, "stabilizer"):
                ast.heat = max(0.0, ast.heat - 0.6 * dt)
            else:
                ast.heat += dt / (self.HEAT_TIME * (1 + 0.5 * self.upgrades["cooler"]))
            if ast.heat >= 1.0:
                self.add_text(ast.pos, "ПЕРЕГРЕВ!", RED)
                self.explode(ast)
            elif ast.heat > 0.5:
                self.sound.play("overheat", 0.5 - 0.38 * ast.heat)

    def update_asteroids(self, wdt, dt):
        for ast in self.asteroids:
            if ast.dead:
                continue
            if ast.hp <= 0:
                self.break_asteroid(ast)
                continue
            step = dt if ast.held else wdt
            ast.pos += ast.vel * step
            ast.angle += ast.spin * step
            if ast.heat > 0 and not ast.held:
                ast.heat = max(0.0, ast.heat - 0.25 * step)
            if ast.thrown > 0:
                ast.thrown -= step
            elif not ast.held:
                speed = ast.vel.length()
                if speed > 70 * K:
                    ast.vel *= math.exp(-1.1 * step)
            if ast.vel.length() > 2600 * K:
                ast.vel.scale_to_length(2600 * K)
            for key in list(ast.hit_cooldown):
                ast.hit_cooldown[key] -= step
                if ast.hit_cooldown[key] <= 0:
                    del ast.hit_cooldown[key]
            for axis, limit in ((0, WORLD_W), (1, WORLD_H)):
                low, high = ast.radius, limit - ast.radius
                if ast.pos[axis] < low or ast.pos[axis] > high:
                    impact = abs(ast.vel[axis]) / K
                    ast.pos[axis] = clamp(ast.pos[axis], low, high)
                    ast.vel[axis] *= -0.7
                    if ast.thrown > 0 and not ast.held:
                        ast.bounces += 1
                        if self.upgrades["ricochet"]:
                            ast.thrown = max(ast.thrown, 0.6)
                    if impact > 500:
                        self.burst(ast.pos, ast.color, 8, 200, 0.4, 6)
                        self.sound.play("hit", 0.1)
                        if ast.kind == "volatile":
                            ast.hp = 0
            self.asteroid_vs_pillars(ast)
            if ast.held or ast.thrown > 0 or ast.vel.length() > 260 * K:
                ast.trail.append(V(ast.pos))
                if len(ast.trail) > 14:
                    del ast.trail[0]
            elif ast.trail:
                del ast.trail[0]
            self.asteroid_vs_enemies(ast)
            if not ast.dead:
                self.asteroid_vs_player(ast)
        self.asteroid_collisions()

    def asteroid_vs_pillars(self, ast):
        for pl in self.pillars:
            off = ast.pos - pl.pos
            reach = ast.radius + pl.radius
            if off.length_squared() >= reach * reach:
                continue
            normal = safe_norm(off)
            ast.pos = pl.pos + normal * reach
            if ast.held:
                continue
            vn = ast.vel.dot(normal)
            if vn < 0:
                impact = -vn / K
                ast.vel -= normal * vn * 1.85
                if ast.thrown > 0:
                    ast.bounces += 1
                    if self.upgrades["ricochet"]:
                        ast.thrown = max(ast.thrown, 0.6)
                if impact > 180:
                    pl.flash = 0.25
                    self.burst(ast.pos - normal * ast.radius, WHITE, 6, 240, 0.3, 5)
                    self.sound.play("clink", 0.1)
                    if ast.kind == "volatile" and impact > 520:
                        ast.hp = 0

    def asteroid_vs_enemies(self, ast):
        for enemy in self.enemies:
            if enemy.dead or enemy.warp > 0:
                continue
            offset = enemy.pos - ast.pos
            reach = enemy.radius + ast.radius
            if enemy.kind == "shielder" and self.shield_blocks(enemy, ast.pos):
                reach += 9 * K
            if offset.length_squared() > reach * reach:
                continue
            normal = safe_norm(offset)
            rel = ast.vel - enemy.vel
            speed = rel.length() / K
            closing = rel.dot(normal) / K
            attacking = (ast.thrown > 0 or ast.held) and speed > 230
            if attacking and id(enemy) not in ast.hit_cooldown:
                ast.hit_cooldown[id(enemy)] = 0.45
                if ast.kind == "volatile":
                    self.explode(ast)
                    return
                heavy = ast.kind == "medium"
                damage = (speed - 150) * 0.065 * math.sqrt(ast.mass)
                if enemy.kind == "heavy" and not heavy:
                    damage *= 0.5
                    self.add_text(enemy.pos + V(0, -30 * K), "БРОНЯ", LIME)
                if self.damage_enemy(enemy, damage, source=ast.pos, pierce=heavy, cause=ast, dtype="rock"):
                    self.add_combo(speed)
                    self.score += int(damage * self.multiplier)
                    self.add_text(enemy.pos + V(0, -24 * K), "%d" % damage, WHITE)
                    self.chain_lightning(enemy, ast)
                    enemy.vel += normal * min(520, speed * 0.4 * ast.mass ** 0.5) * K
                    enemy.stun = max(enemy.stun, 0.3)
                    self.add_shake(min(0.5, speed * ast.mass / 5000))
                    self.burst(ast.pos + normal * ast.radius, ast.color, 14, 300, 0.45, 7)
                    self.sound.play("hit")
                    self.hit_bonuses(ast, enemy)
                    frags = self.upgrades["frag"]
                    if frags:
                        self.spawn_shards(ast.pos, min(6, 2 * frags), 5 + 3 * frags,
                                          math.atan2(normal.y, normal.x), math.pi * 1.2)
                    ast.vel *= 0.65 if heavy else 0.3
                    ast.hp -= speed * 0.04
                    self.ricochet(ast, enemy)
                else:
                    ast.vel = ast.vel.reflect(normal) * 0.55 if closing > 0 else ast.vel
                    ast.hp -= speed * 0.025
                    if ast.held:
                        self.release(throw=False)
            elif closing > 0:
                ast.vel -= normal * closing * K * 0.8
            overlap = reach - offset.length()
            if overlap > 0:
                if ast.held:
                    enemy.pos += normal * overlap
                else:
                    ast.pos -= normal * overlap

    def hit_bonuses(self, ast, enemy):
        if ast.bounces > 0 and not ast.held:
            self.bonus("РИКОШЕТ", 100, 1, TEAL, enemy.pos)
            ast.bounces = 0
        if not ast.zone_bonus and (self.in_anomaly(ast.pos) or self.time - ast.zone_time < 0.8):
            ast.zone_bonus = True
            self.bonus("АНОМАЛИЯ", 120, 2, PURPLE, enemy.pos)

    def ricochet(self, ast, hit_enemy):
        """Рикошет: после попадания камень сам ищет следующую цель."""
        if ast.ric_left <= 0 or ast.held:
            return
        reach = 520 * K * (2 if self.has_syn("sniper") else 1)
        targets = [e for e in self.enemies if not e.dead and e.warp <= 0 and e is not hit_enemy
                   and e.pos.distance_to(ast.pos) < reach]
        if not targets:
            return
        target = min(targets, key=lambda e: e.pos.distance_squared_to(ast.pos))
        speed = max(ast.vel.length() * 1.6, 800 * K)
        ast.vel = safe_norm(target.pos - ast.pos) * speed
        ast.thrown = max(ast.thrown, 1.2)
        ast.ric_left -= 1
        ast.bounces += 1
        self.arcs.append([[V(ast.pos), V(target.pos)], 0.12])

    def asteroid_vs_player(self, ast):
        if ast.held or ast.thrown > 1.9:
            return
        p = self.player
        offset = p.pos - ast.pos
        reach = p.RADIUS + ast.radius
        if offset.length_squared() >= reach * reach:
            return
        normal = safe_norm(offset)
        closing = (ast.vel - p.vel).dot(normal) / K
        p.pos += normal * (reach - offset.length())
        if closing > 0:
            p.vel += normal * closing * K * min(1.0, 0.45 * ast.mass)
            ast.vel -= normal * closing * K * 0.5
        if closing > 270 and p.dash_time <= 0:
            if ast.kind == "volatile":
                self.explode(ast)
            else:
                self.hurt_player(min(30, closing * 0.03 * math.sqrt(ast.mass)), ast.pos)

    def asteroid_collisions(self):
        items = self.asteroids
        count = len(items)
        for i in range(count):
            a = items[i]
            if a.dead:
                continue
            for j in range(i + 1, count):
                b = items[j]
                if b.dead:
                    continue
                reach = a.radius + b.radius
                dx = b.pos.x - a.pos.x
                if dx > reach or dx < -reach:
                    continue
                offset = b.pos - a.pos
                dist_sq = offset.length_squared()
                if dist_sq >= reach * reach:
                    continue
                dist = math.sqrt(dist_sq)
                normal = safe_norm(offset)
                inv_a, inv_b = 1 / a.mass, 1 / b.mass
                overlap = (reach - dist) / (inv_a + inv_b)
                a.pos -= normal * overlap * inv_a
                b.pos += normal * overlap * inv_b
                closing_raw = (a.vel - b.vel).dot(normal)
                if closing_raw <= 0:
                    continue
                impulse = 1.75 * closing_raw / (inv_a + inv_b)
                a.vel -= normal * impulse * inv_a
                b.vel += normal * impulse * inv_b
                closing = closing_raw / K
                if closing > 200:
                    point = a.pos + normal * a.radius
                    self.burst(point, WHITE, 6, 200, 0.35, 5)
                    self.sound.play("hit", 0.12)
                    a.hp -= closing * 0.03
                    b.hp -= closing * 0.03
                    if closing > 430:
                        for rock in (a, b):
                            if rock.kind == "volatile":
                                rock.hp = 0

    # ---------- враги
    def update_enemies(self, dt):
        p = self.player
        for enemy in self.enemies:
            if enemy.dead:
                continue
            enemy.flash = max(0.0, enemy.flash - dt)
            if enemy.warp > 0:
                enemy.warp -= dt
                continue
            to_player = p.pos - enemy.pos
            distance = to_player.length()
            direction = safe_norm(to_player)
            facing = math.atan2(direction.y, direction.x)
            enemy.cooldown -= dt
            enemy.evade_cd = max(0.0, enemy.evade_cd - dt)
            kind = enemy.kind
            if enemy.stun > 0:
                enemy.stun -= dt
                enemy.vel *= math.exp(-2.2 * dt)
                enemy.aim_time = 0.0
                enemy.charge = 0.0
                enemy.dash = 0.0
            elif kind == "interceptor":
                lead = p.pos + p.vel * min(0.7, distance / (600 * K))
                wanted = safe_norm(lead - enemy.pos) * 335 * K * enemy.speed_mult
                enemy.vel += (wanted - enemy.vel) * min(1.0, 2.1 * dt)
                if enemy.vel.length_squared() > 100:
                    enemy.angle = math.atan2(enemy.vel.y, enemy.vel.x)
            elif kind == "sniper":
                self.update_sniper(enemy, dt, direction, distance, facing)
            elif kind == "flanker":
                self.update_flanker(enemy, dt, direction, distance, facing)
            elif kind == "medic":
                self.update_medic(enemy, dt, direction, distance, facing)
            elif kind == "heavy":
                self.update_heavy(enemy, dt, direction, distance, facing)
            elif kind == "adaptive":
                self.update_adaptive(enemy, dt, direction, distance, facing)
            else:
                turn = 1.35 * dt
                enemy.angle += clamp(angle_diff(facing, enemy.angle), -turn, turn)
                wanted = direction * 105 * K * enemy.speed_mult
                enemy.vel += (wanted - enemy.vel) * min(1.0, 1.6 * dt)

            for other in self.enemies:
                if other is enemy or other.dead or other.warp > 0:
                    continue
                gap = enemy.pos - other.pos
                reach = enemy.radius + other.radius + 8 * K
                if 0 < gap.length_squared() < reach * reach:
                    enemy.vel += safe_norm(gap) * 420 * K * dt

            enemy.pos += enemy.vel * dt
            enemy.pos.x = clamp(enemy.pos.x, enemy.radius, WORLD_W - enemy.radius)
            enemy.pos.y = clamp(enemy.pos.y, enemy.radius, WORLD_H - enemy.radius)
            for pl in self.pillars:
                off = enemy.pos - pl.pos
                reach = enemy.radius + pl.radius
                if off.length_squared() < reach * reach:
                    normal = safe_norm(off)
                    enemy.pos = pl.pos + normal * reach
                    vn = enemy.vel.dot(normal)
                    if vn < 0:
                        enemy.vel -= normal * vn

            reach = enemy.radius + p.RADIUS
            if not self.game_over and enemy.pos.distance_squared_to(p.pos) < reach * reach:
                damage = Enemy.CONTACT[kind] + (8 if enemy.dash > 0 else 0)
                if self.hurt_player(damage, enemy.pos):
                    enemy.vel = safe_norm(enemy.pos - p.pos) * 340 * K
                    enemy.stun = 0.7

    def update_flanker(self, enemy, dt, direction, distance, facing):
        p = self.player
        side = V(-direction.y, direction.x) * enemy.strafe
        if enemy.charge > 0:
            enemy.charge -= dt
            enemy.vel *= math.exp(-6 * dt)
            enemy.angle = math.atan2(enemy.charge_dir.y, enemy.charge_dir.x)
            if enemy.charge <= 0:
                enemy.vel = enemy.charge_dir * 860 * K * enemy.speed_mult
                enemy.dash = 0.5
                self.sound.play("dash", 0.1)
            return
        if enemy.dash > 0:
            enemy.dash -= dt
            enemy.angle = math.atan2(enemy.vel.y, enemy.vel.x)
            return
        ring = 360 * K
        wanted = side * 270 * K + direction * clamp((distance - ring) * 1.4, -240 * K, 300 * K)
        enemy.vel += (wanted * enemy.speed_mult - enemy.vel) * min(1.0, 3.0 * dt)
        enemy.angle = facing
        if enemy.cooldown <= 0 and distance < 560 * K and not self.game_over:
            enemy.charge = 0.55
            lead = p.pos + p.vel * 0.35
            enemy.charge_dir = safe_norm(lead - enemy.pos)
            enemy.cooldown = random.uniform(2.2, 3.4)
            enemy.strafe = -enemy.strafe
            self.sound.play("charge", 0.2)

    def update_medic(self, enemy, dt, direction, distance, facing):
        allies = [e for e in self.enemies if e is not enemy and not e.dead and e.warp <= 0 and e.kind != "medic"]
        wounded = [e for e in allies if e.hp < e.max_hp * 0.98]
        pool = wounded or allies
        target = min(pool, key=lambda e: e.pos.distance_squared_to(enemy.pos)) if pool else None
        enemy.heal_target = target
        wanted = V(0, 0)
        if target is not None:
            to_target = target.pos - enemy.pos
            if to_target.length() > 150 * K:
                wanted += safe_norm(to_target) * 190 * K
        if distance < 420 * K:
            wanted += -direction * (250 * K * (1 - distance / (420 * K)) + 110 * K)
        enemy.vel += (wanted * enemy.speed_mult - enemy.vel) * min(1.0, 2.0 * dt)
        enemy.angle = facing
        enemy.heal_sound -= dt
        if target is not None and target.hp < target.max_hp and enemy.pos.distance_to(target.pos) < 200 * K:
            target.hp = min(target.max_hp, target.hp + 15 * dt)
            if enemy.heal_sound <= 0:
                enemy.heal_sound = 0.6
                self.sound.play("heal", 0.3)
        else:
            enemy.heal_target = None if target is None or enemy.pos.distance_to(target.pos) >= 200 * K else target

    def update_heavy(self, enemy, dt, direction, distance, facing):
        turn = 1.0 * dt
        enemy.angle += clamp(angle_diff(facing, enemy.angle), -turn, turn)
        if enemy.charge > 0:
            enemy.charge -= dt
            enemy.vel *= math.exp(-4 * dt)
            if enemy.charge <= 0:
                for off in (-0.24, 0.0, 0.24):
                    self.bullets.append(Bullet(enemy.pos + from_angle(enemy.angle, enemy.radius),
                                               from_angle(enemy.angle + off, 380 * K), 12, False, 3.2, ORANGE))
                self.sound.play("laser", 0.1)
            return
        if distance > 400 * K:
            wanted = direction * 110 * K
        elif distance < 270 * K:
            wanted = -direction * 70 * K
        else:
            wanted = V(0, 0)
        enemy.vel += (wanted * enemy.speed_mult - enemy.vel) * min(1.0, 1.6 * dt)
        if enemy.cooldown <= 0 and distance < 800 * K and not self.game_over:
            enemy.charge = 0.8
            enemy.cooldown = max(2.2, 3.4 - 0.08 * self.wave)
            self.sound.play("charge", 0.2)

    def update_adaptive(self, enemy, dt, direction, distance, facing):
        p = self.player
        if enemy.evade_cd <= 0:
            for ast in self.asteroids:
                if ast.dead or not (ast.held or ast.thrown > 0):
                    continue
                speed = ast.vel.length()
                if speed < 260 * K:
                    continue
                rel = enemy.pos - ast.pos
                t = rel.dot(ast.vel) / (speed * speed)
                if 0 < t < 0.7 and (ast.pos + ast.vel * t).distance_to(enemy.pos) < enemy.radius + ast.radius + 45 * K:
                    perp = safe_norm(V(-ast.vel.y, ast.vel.x))
                    if rel.dot(perp) < 0:
                        perp = -perp
                    enemy.vel = perp * 700 * K
                    enemy.evade_cd = 1.8
                    self.burst(enemy.pos, ICE, 10, 260, 0.3, 6)
                    self.add_text(enemy.pos + V(0, -30 * K), "УВОРОТ", ICE)
                    break
        if enemy.charge > 0:
            enemy.charge -= dt
            enemy.vel *= math.exp(-3 * dt)
            enemy.angle = facing
            if enemy.charge <= 0:
                lead = p.pos + p.vel * 0.45
                self.bullets.append(Bullet(enemy.pos, safe_norm(lead - enemy.pos) * 520 * K, 11, False, 2.6, ICE))
                self.sound.play("laser", 0.1)
            return
        side = V(-direction.y, direction.x) * enemy.strafe
        wanted = side * 150 * K + direction * clamp((distance - 430 * K) * 0.9, -200 * K, 260 * K)
        enemy.vel += (wanted * enemy.speed_mult - enemy.vel) * min(1.0, 2.2 * dt)
        enemy.angle = facing
        if enemy.cooldown <= 0 and distance < 700 * K and not self.game_over:
            enemy.charge = 0.45
            enemy.cooldown = random.uniform(2.2, 3.0)
            enemy.strafe = -enemy.strafe
            self.sound.play("charge", 0.2)

    def update_sniper(self, enemy, dt, direction, distance, facing):
        if enemy.aim_time > 0:
            enemy.vel *= math.exp(-3.5 * dt)
            enemy.aim_time -= dt
            if enemy.aim_time > self.AIM_LOCK:
                turn = 2.4 * dt
                enemy.aim_angle += clamp(angle_diff(facing, enemy.aim_angle), -turn, turn)
            enemy.angle = enemy.aim_angle
            start = enemy.pos + from_angle(enemy.aim_angle, enemy.radius)
            _end, blocker = self.beam_end(start, enemy.aim_angle)
            if isinstance(blocker, Asteroid) and (blocker.held or blocker.thrown > 0) \
                    and blocker.vel.length() > 180 * K:
                # Раскрученный камень перерезал луч прицеливания: срыв выстрела.
                enemy.aim_time = 0.0
                enemy.cooldown = 1.6
                enemy.stun = 0.45
                self.burst(enemy.pos, MAGENTA, 16, 260, 0.4, 6)
                self.sound.play("parry", 0.05)
                self.bonus("СРЫВ ПРИЦЕЛА", 150, 2, MAGENTA, enemy.pos)
                return
            if enemy.aim_time <= 0:
                self.sniper_fire(enemy)
                enemy.cooldown = max(1.8, 3.4 - 0.12 * self.wave)
            return
        side = V(-direction.y, direction.x) * enemy.strafe
        if distance < 380 * K:
            wanted = -direction * 190 * K + side * 60 * K
        elif distance > 540 * K:
            wanted = direction * 170 * K
        else:
            wanted = side * 100 * K
        # У стены снайпер меняет направление обхода и уходит к центру.
        margin = 120 * K
        if not (margin < enemy.pos.x < WORLD_W - margin and margin < enemy.pos.y < WORLD_H - margin):
            wanted += safe_norm(V(WORLD_W / 2, WORLD_H / 2) - enemy.pos) * 160 * K
        enemy.vel += (wanted * enemy.speed_mult - enemy.vel) * min(1.0, 2.0 * dt)
        enemy.angle = facing
        if enemy.cooldown <= 0 and distance < 620 * K and not self.game_over:
            enemy.aim_time = self.AIM_DURATION
            enemy.aim_angle = facing
            enemy.strafe = -enemy.strafe
            self.sound.play("charge", 0.2)

    def beam_end(self, start, angle, length=1100 * K):
        """Конец луча снайпера: астероиды и колонны его перекрывают."""
        end = start + from_angle(angle, length)
        nearest, blocker = length, None
        for ast in self.asteroids:
            if ast.dead:
                continue
            along = segment_hit(start, end, ast.pos, ast.radius)
            if along is not None and along < nearest:
                nearest, blocker = along, ast
        for pl in self.pillars:
            along = segment_hit(start, end, pl.pos, pl.radius)
            if along is not None and along < nearest:
                nearest, blocker = along, pl
        return start + from_angle(angle, nearest), blocker

    def sniper_fire(self, enemy):
        start = enemy.pos + from_angle(enemy.aim_angle, enemy.radius)
        end, blocker = self.beam_end(start, enemy.aim_angle)
        self.arcs.append([[start, end], 0.18])
        self.burst(end, MAGENTA, 12, 260, 0.4, 6)
        self.sound.play("laser")
        if isinstance(blocker, Asteroid):
            blocker.hp -= 18
        if segment_hit(start, end, self.player.pos, self.player.RADIUS + 3 * K) is not None:
            self.hurt_player(26, start)

    # ---------- пули
    def update_bullets(self, dt, wdt):
        p = self.player
        for b in self.bullets:
            b.life -= dt
            b.pos += b.vel * dt
            if b.life <= 0 or not (0 < b.pos.x < WORLD_W and 0 < b.pos.y < WORLD_H):
                b.dead = True
                continue
            for pl in self.pillars:
                if b.pos.distance_squared_to(pl.pos) < (pl.radius + 4 * K) ** 2:
                    b.dead = True
                    pl.flash = 0.15
                    self.burst(b.pos, WHITE, 4, 200, 0.25, 4)
                    break
            if b.dead:
                continue
            if b.friendly:
                for enemy in self.enemies:
                    if enemy.dead or enemy.warp > 0:
                        continue
                    if b.pos.distance_squared_to(enemy.pos) < (enemy.radius + 5 * K) ** 2:
                        self.damage_enemy(enemy, b.damage, source=b.pos - b.vel * 0.05, cause=b, dtype="bullet")
                        b.dead = True
                        break
                continue
            for ast in self.asteroids:
                if ast.dead or not (ast.held or ast.thrown > 0 or ast.vel.length() > 300 * K):
                    continue
                if b.pos.distance_squared_to(ast.pos) < (ast.radius + 7 * K) ** 2:
                    self.intercept(b, ast.pos)
                    break
            if b.dead:
                continue
            if p.dash_time > 0 and self.has_syn("parry") and b.pos.distance_to(p.pos) < p.RADIUS + 45 * K:
                self.deflect(b, p.pos)
                self.sound.play("parry", 0.05)
                continue
            if not self.game_over and b.pos.distance_squared_to(p.pos) < (p.RADIUS + 6 * K) ** 2:
                if self.hurt_player(b.damage, b.pos - b.vel * 0.05):
                    b.dead = True

    def intercept(self, bullet, origin):
        self.burst(bullet.pos, LIME, 10, 260, 0.35, 5)
        self.sound.play("parry", 0.05)
        if self.upgrades["reflect"] > 0:
            self.deflect(bullet, origin)
        else:
            bullet.dead = True
        self.bonus("ПЕРЕХВАТ", 80, 1, LIME, bullet.pos)

    def deflect(self, bullet, origin):
        targets = [e for e in self.enemies if not e.dead and e.warp <= 0]
        if targets:
            target = min(targets, key=lambda e: e.pos.distance_squared_to(bullet.pos))
            direction = safe_norm(target.pos + target.vel * 0.2 - bullet.pos)
        else:
            direction = safe_norm(bullet.pos - origin)
        bullet.vel = direction * max(bullet.vel.length() * 1.3, 800 * K)
        bullet.friendly = True
        bullet.damage = 14 + 9 * max(1, self.upgrades["reflect"])
        bullet.life = 1.6
        bullet.color = LIME

    def turret_pos(self):
        return self.player.pos + from_angle(self.turret_angle, 38 * K)

    def update_turret(self, dt):
        level = self.upgrades["turret"]
        self.nova_cooldown = max(0.0, self.nova_cooldown - dt)
        if level <= 0:
            return
        self.turret_angle += dt * 2.2
        self.turret_timer -= dt
        if self.turret_timer > 0:
            return
        pos = self.turret_pos()
        targets = [e for e in self.enemies if not e.dead and e.warp <= 0 and e.pos.distance_to(pos) < 460 * K
                   and not self.shield_blocks(e, pos)]
        if not targets:
            return
        target = min(targets, key=lambda e: e.pos.distance_squared_to(pos))
        lead = target.pos + target.vel * (pos.distance_to(target.pos) / (900 * K))
        boost = self.has_syn("chrono") and (self.held is not None or self.slow_active)
        self.bullets.append(Bullet(pos, safe_norm(lead - pos) * 900 * K, (7 + 3 * level) * (1.4 if boost else 1.0)))
        self.turret_timer = 0.95 / (1 + 0.35 * (level - 1)) * (0.5 if boost else 1.0)
        self.sound.play("turret")

    def update_effects(self, dt):
        for part in self.particles:
            part.life -= dt
            part.pos += part.vel * dt
            part.vel *= math.exp(-2.4 * dt)
        self.particles = [q for q in self.particles if q.life > 0]
        for ring in self.rings:
            ring.life -= dt
        self.rings = [r for r in self.rings if r.life > 0]
        for arc in self.arcs:
            arc[1] -= dt
        self.arcs = [a for a in self.arcs if a[1] > 0]
        for text in self.texts:
            text[0].y -= 38 * K * dt
            text[3] -= dt
        self.texts = [t for t in self.texts if t[3] > 0]
        for item in self.feed:
            item[2] -= dt
        self.feed = [f for f in self.feed if f[2] > 0]
        for pl in self.pillars:
            pl.flash = max(0.0, pl.flash - dt)
        if self.combo_timer > 0:
            self.combo_timer -= dt
            if self.combo_timer <= 0:
                self.combo = 0
        self.combo_pulse = max(0.0, self.combo_pulse - 3.0 * dt)
        self.shake = max(0.0, self.shake - 1.6 * dt)
        self.wave_banner = max(0.0, self.wave_banner - dt)

    # ---------- спавн врагов и конец волны
    def update_spawning(self, dt):
        self.spawn_timer -= dt
        limit = min(14, 5 + self.wave) + (5 if self.mod == "swarm" else 0)
        if self.spawn_queue and self.spawn_timer <= 0 and len(self.enemies) < limit:
            kind = self.spawn_queue.pop()
            pos = self.random_point(480 * K)
            self.enemies.append(Enemy(pos, kind, self.wave, self.mod))
            self.rings.append(Ring(pos, 60 * K, Enemy.STATS[kind][3], 0.6))
            self.spawn_timer = max(0.3 if self.mod == "swarm" else 0.35, 1.0 - 0.05 * self.wave)
        self.asteroid_timer -= dt
        cap = 30 if self.mod == "storm" else 22
        if len(self.asteroids) < cap and self.asteroid_timer <= 0:
            self.spawn_asteroid()
            self.asteroid_timer = 0.6 if self.mod == "storm" else 0.8
        if not self.spawn_queue and not self.enemies:
            self.clear_timer += dt
            if self.clear_timer > 1.4 and not self.wave_cleared:
                self.wave_cleared = True
                if self.wave_time < self.wave_par:
                    k = 1 - self.wave_time / self.wave_par
                    points = int(300 + 700 * k)
                    self.clear_bonus = points
                    self.bonus("БЫСТРАЯ ЗАЧИСТКА", points, 4, GREEN, self.player.pos)


# ---------------------------------------------------------------- приложение
class Game:
    def __init__(self):
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.user32.SetProcessDPIAware()
            except (AttributeError, OSError):
                pass
        pygame.mixer.pre_init(Sound.RATE, -16, 1, 512)
        pygame.init()
        pygame.display.set_caption("VOID SLING %s - by DedSec801" % VERSION)
        info = pygame.display.Info()
        fit = min(1.0, info.current_w * 0.92 / W, info.current_h * 0.86 / H) if info.current_w > 0 else 1.0
        self.window_size = (max(640, int(W * fit)), max(360, int(H * fit)))
        self.fullscreen = False
        self.window = pygame.display.set_mode(self.window_size, pygame.RESIZABLE)
        self.canvas = pygame.Surface((W, H)).convert()
        self.set_icon()
        self.clock = pygame.time.Clock()
        self.fonts = {}
        self.text_cache = {}
        self.sound = Sound()
        self.record = load_record()
        self.new_record = False
        self.state = "menu"
        self.world = None
        self.camera = V(WORLD_W / 2 - W / 2, WORLD_H / 2 - H / 2)
        self.keys = set()
        self.lmb = False
        self.mouse = V(W / 2, H / 2)
        self.choices = []
        self.state_time = 0.0
        self.menu_time = 0.0
        self.running = True
        rng = random.Random(3)
        self.stars = []
        for factor, count, size, bright in ((0.12, 340, 2, 0.45), (0.3, 200, 2, 0.75), (0.55, 100, 3, 1.0)):
            for _ in range(count):
                tint = rng.choice(((190, 210, 255), (255, 220, 240), (200, 255, 250)))
                self.stars.append((rng.uniform(0, W), rng.uniform(0, H), factor, size,
                                   scale_color(tint, bright * rng.uniform(0.5, 1.0))))
        self.nebulae = [(rng.uniform(0, W + 900), rng.uniform(0, H + 900), rng.choice(
            ((35, 10, 60), (8, 30, 55), (50, 8, 38))), rng.randint(int(180 * K), int(300 * K))) for _ in range(6)]
        self.dim = pygame.Surface((W, H)).convert()
        self.dim.fill((2, 3, 10))

    def set_icon(self):
        icon = pygame.Surface((32, 32))
        icon.fill(BG)
        pygame.draw.circle(icon, PURPLE, (22, 10), 7, 2)
        pygame.draw.polygon(icon, CYAN, [(18, 18), (4, 28), (10, 20), (4, 12)], 2)
        pygame.display.set_icon(icon)

    # ---------- текст (размеры шрифтов заданы для базы 1280x720 и масштабируются под Full HD)
    def font(self, size, bold=False):
        key = (size, bold)
        if key not in self.fonts:
            px = int(size * K)
            try:
                self.fonts[key] = pygame.font.SysFont("segoeui,arial,dejavusans", px, bold=bold)
            except (OSError, pygame.error):
                self.fonts[key] = pygame.font.Font(None, int(px * 1.25))
        return self.fonts[key]

    def text(self, string, size, color, pos, anchor="center", bold=False):
        key = (string, size, color, bold)
        image = self.text_cache.get(key)
        if image is None:
            if len(self.text_cache) > 600:
                self.text_cache.clear()
            image = self.font(size, bold).render(string, True, color)
            self.text_cache[key] = image
        rect = image.get_rect()
        setattr(rect, anchor, (int(pos[0]), int(pos[1])))
        self.canvas.blit(image, rect)

    # ---------- окно и ввод
    def viewport(self):
        ww, wh = self.window.get_size()
        scale = min(ww / W, wh / H)
        size = (max(1, int(W * scale)), max(1, int(H * scale)))
        return (ww - size[0]) // 2, (wh - size[1]) // 2, size

    def to_canvas(self, pos):
        ox, oy, size = self.viewport()
        return V((pos[0] - ox) * W / size[0], (pos[1] - oy) * H / size[1])

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        if self.fullscreen:
            self.window = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        else:
            self.window = pygame.display.set_mode(self.window_size, pygame.RESIZABLE)

    def menu_buttons(self):
        if self.state == "menu":
            items = [("play", "ИГРАТЬ", 570), ("quit", "ВЫХОД", 672)]
        elif self.state == "pause":
            items = [("resume", "ПРОДОЛЖИТЬ", 525), ("menu", "В ГЛАВНОЕ МЕНЮ", 627), ("quit", "ВЫХОД", 729)]
        elif self.state == "gameover":
            items = [("play", "ЕЩЁ РАЗ", 735), ("menu", "В ГЛАВНОЕ МЕНЮ", 837)]
        else:
            items = []
        bw, bh = int(340 * K), int(54 * K)
        return [(action, label, pygame.Rect(W // 2 - bw // 2, y, bw, bh)) for action, label, y in items]

    def card_rects(self):
        cw, ch, gap = int(300 * K), int(360 * K), int(40 * K)
        n = len(self.choices)
        start = W // 2 - (n * cw + (n - 1) * gap) // 2
        return [pygame.Rect(start + i * (cw + gap), 290, cw, ch) for i in range(n)]

    def set_state(self, state):
        self.state = state
        self.state_time = 0.0
        self.lmb = False
        self.sound.hum(False)

    def start_game(self):
        self.world = World(self.sound)
        self.new_record = False
        self.camera = self.world.player.pos - V(W / 2, H / 2)
        self.set_state("play")

    def update_record(self):
        if self.world and self.world.score > self.record["score"]:
            self.record = {"score": self.world.score, "wave": self.world.wave}
            self.new_record = True
            save_record(self.record)

    def pause(self):
        if self.state == "play" and not self.world.game_over:
            self.world.release(throw=False)
            self.set_state("pause")

    def do_action(self, action):
        self.sound.play("grab")
        if action == "play":
            self.start_game()
        elif action == "resume":
            self.set_state("play")
        elif action == "menu":
            self.update_record()
            self.world = None
            self.set_state("menu")
        elif action == "quit":
            self.running = False

    def choose_upgrade(self, index):
        if self.state_time < 0.45 or not 0 <= index < len(self.choices):
            return
        self.world.apply_upgrade(self.choices[index])
        self.world.next_wave()
        self.set_state("play")

    def move_vector(self):
        def held(codes):
            return any(c in self.keys for c in codes)
        return V(held(SC_RIGHT) - held(SC_LEFT), held(SC_DOWN) - held(SC_UP))

    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.KEYDOWN:
            code = event.scancode
            self.keys.add(code)
            if code == SC_F11:
                self.toggle_fullscreen()
            elif code == SC_ESC:
                if self.state == "play":
                    self.pause()
                elif self.state == "pause":
                    self.set_state("play")
                elif self.state == "gameover":
                    self.do_action("menu")
            elif code == SC_SPACE and self.state == "play":
                self.world.dash(self.move_vector())
            elif self.state == "upgrade" and code in SC_CHOICE:
                self.choose_upgrade(SC_CHOICE[code])
            elif code in SC_ENTER or code == SC_SPACE:
                if self.state == "menu" or (self.state == "gameover" and self.state_time > 0.8):
                    self.do_action("play")
                elif self.state == "pause":
                    self.do_action("resume")
            elif code == SC_Q and self.state == "menu":
                self.running = False
        elif event.type == pygame.KEYUP:
            self.keys.discard(event.scancode)
        elif event.type == pygame.MOUSEMOTION:
            self.mouse = self.to_canvas(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN:
            self.mouse = self.to_canvas(event.pos)
            if event.button == 1:
                if self.state == "play":
                    self.lmb = True
                elif self.state == "upgrade":
                    for i, rect in enumerate(self.card_rects()):
                        if rect.collidepoint(self.mouse):
                            self.choose_upgrade(i)
                            break
                elif self.state != "gameover" or self.state_time > 0.8:
                    for action, _label, rect in self.menu_buttons():
                        if rect.collidepoint(self.mouse):
                            self.do_action(action)
                            break
            elif event.button == 3 and self.state == "play":
                self.world.dash(self.move_vector())
        elif event.type == pygame.MOUSEBUTTONUP:
            if event.button == 1:
                self.lmb = False
        elif event.type == getattr(pygame, "WINDOWFOCUSLOST", -1):
            self.keys.clear()
            self.pause()

    # ---------- обновление
    def update(self, dt):
        self.state_time += dt
        self.menu_time += dt
        if self.state == "play":
            world = self.world
            steps = max(1, int(math.ceil(dt * 100)))
            for _ in range(steps):
                world.update(dt / steps, self.move_vector(), self.mouse + self.camera, self.lmb)
            self.update_camera(dt)
            self.sound.hum(world.beam_on)
            if world.game_over:
                self.update_record()
                self.set_state("gameover")
            elif world.wave_cleared:
                world.release(throw=False)
                self.choices = world.roll_upgrades()
                self.set_state("upgrade")
        elif self.state == "gameover":
            # Мир за экраном поражения продолжает догорать.
            self.world.update(dt, V(0, 0), self.world.player.pos, False)

    def update_camera(self, dt):
        p = self.world.player
        look = (self.mouse - V(W / 2, H / 2)) * 0.18
        target = p.pos + look - V(W / 2, H / 2)
        self.camera += (target - self.camera) * min(1.0, 6 * dt)
        self.camera.x = clamp(self.camera.x, -120, WORLD_W - W + 120)
        self.camera.y = clamp(self.camera.y, -120, WORLD_H - H + 120)

    # ---------- отрисовка мира
    def draw_background(self, cam):
        surf = self.canvas
        surf.fill(BG)
        for x, y, color, radius in self.nebulae:
            px = (x - cam.x * 0.08) % (W + 900) - 450
            py = (y - cam.y * 0.08) % (H + 900) - 450
            surf.blit(glow_sprite(color, radius), (int(px) - radius, int(py) - radius),
                      special_flags=pygame.BLEND_ADD)
        for x, y, factor, size, color in self.stars:
            px = int((x - cam.x * factor) % W)
            py = int((y - cam.y * factor) % H)
            surf.fill(color, (px, py, size, size))

    def draw_arena(self, cam):
        surf = self.canvas
        grid = (16, 20, 44)
        step = int(200 * K)
        x = int(-cam.x % step)
        while x < W:
            pygame.draw.line(surf, grid, (x, max(0, -cam.y)), (x, min(H, WORLD_H - cam.y)), 1)
            x += step
        y = int(-cam.y % step)
        while y < H:
            pygame.draw.line(surf, grid, (max(0, -cam.x), y), (min(W, WORLD_W - cam.x), y), 1)
            y += step
        rect = pygame.Rect(int(-cam.x), int(-cam.y), WORLD_W, WORLD_H)
        pygame.draw.rect(surf, (45, 20, 80), rect, 12)
        pygame.draw.rect(surf, PURPLE, rect, 3)

    def draw_zone(self, zone, cam):
        surf = self.canvas
        center = zone.pos - cam
        r = zone.radius
        if not (-r < center.x < W + r and -r < center.y < H + r):
            return
        s = zone.strength()
        col = zone.color
        t = self.world.time
        pygame.draw.circle(surf, scale_color(col, 0.12 + 0.22 * s), center, int(r), 3)
        if zone.kind in ("well", "repulsor"):
            for i in range(3):
                phase = (t * 0.45 + i / 3) % 1
                k = 1 - phase if zone.kind == "well" else phase
                pygame.draw.circle(surf, scale_color(col, 0.7 * s * (1 - abs(k - 0.5) * 0.6)), center,
                                   max(4, int(r * k)), 2)
            glow(surf, center, col, 34 * K, 0.5 * s)
        elif zone.kind == "vortex":
            for arm in range(3):
                pts = [center + from_angle(t * 1.6 * zone.spin + arm * TAU / 3 + j * 0.3 * zone.spin, r * j / 11)
                       for j in range(1, 12)]
                pygame.draw.lines(surf, scale_color(col, 0.75 * s), False, pts, 3)
        elif zone.kind == "stream":
            direction = from_angle(zone.angle)
            normal = V(-direction.y, direction.x)
            for i in range(4):
                along = ((t * 0.5 + i / 4) % 1) * 2 - 1
                tip = center + direction * (along * r * 0.8)
                chevron = [tip - direction * 22 * K + normal * 22 * K, tip, tip - direction * 22 * K - normal * 22 * K]
                pygame.draw.lines(surf, scale_color(col, 0.9 * s * (1 - abs(along) * 0.5)), False, chevron, 4)
        else:
            for i in range(8):
                a = t * 0.6 + i * TAU / 8
                pygame.draw.line(surf, scale_color(col, 0.7 * s), center + from_angle(a, r * 0.92),
                                 center + from_angle(a, r * 1.0), 4)
            pygame.draw.line(surf, scale_color(col, 0.8 * s), center - V(16 * K, 0), center + V(16 * K, 0), 4)
            pygame.draw.line(surf, scale_color(col, 0.8 * s), center - V(0, 16 * K), center + V(0, 16 * K), 4)
            pygame.draw.circle(surf, scale_color(col, 0.45 * s), center, int(r * 0.6), 1)

    def draw_pillar(self, pl, cam):
        center = pl.pos - cam
        r = pl.radius
        if not (-r - 40 < center.x < W + r + 40 and -r - 40 < center.y < H + r + 40):
            return
        color = WHITE if pl.flash > 0 else (110, 130, 190)
        points = [center + from_angle(pl.angle + i * TAU / 6, r) for i in range(6)]
        glow(self.canvas, center, (80, 100, 170), r * 1.8, 0.28 + pl.flash * 2)
        pygame.draw.polygon(self.canvas, (14, 18, 40), points)
        neon_poly(self.canvas, color, points)
        pygame.draw.circle(self.canvas, scale_color(color, 0.6), center, int(r * 0.35), 2)

    def draw_world(self):
        world = self.world
        surf = self.canvas
        shake = world.shake ** 2 * 33 if self.state in ("play", "gameover") else 0
        cam = self.camera + V(random.uniform(-shake, shake), random.uniform(-shake, shake))
        self.draw_background(cam)
        self.draw_arena(cam)
        for zone in world.zones:
            self.draw_zone(zone, cam)
        for pl in world.pillars:
            self.draw_pillar(pl, cam)

        def on_screen(pos, margin=90):
            return -margin < pos.x - cam.x < W + margin and -margin < pos.y - cam.y < H + margin

        for ast in world.asteroids:
            count = len(ast.trail)
            for i, point in enumerate(ast.trail):
                if on_screen(point):
                    k = (i + 1) / count
                    glow(surf, point - cam, ast.color, ast.radius * k, k * 0.45)

        player = world.player
        if not world.game_over:
            count = len(player.trail)
            for i, point in enumerate(player.trail):
                k = (i + 1) / count
                glow(surf, point - cam, CYAN, (3 + 10 * k) * K, k * 0.6)

        for part in world.particles:
            if on_screen(part.pos):
                k = part.life / part.max_life
                glow(surf, part.pos - cam, part.color, part.size * (0.5 + k), k)

        self.draw_beam(cam)

        for ast in world.asteroids:
            if not on_screen(ast.pos):
                continue
            center = ast.pos - cam
            if ast.heat > 0.5 and ast.held:
                center = center + V(random.uniform(-1, 1), random.uniform(-1, 1)) * (ast.heat - 0.4) * 8 * K
            points = [center + from_angle(ast.angle + a, r) for a, r in ast.shape]
            color = WHITE if ast.held else ast.color
            if ast.kind == "volatile":
                pulse = 0.55 + 0.45 * math.sin(world.time * (8 + 14 * ast.heat) + ast.radius + ast.shape[0][1])
                glow(surf, center, RED if ast.heat > 0.6 else ORANGE, ast.radius * (2.0 + ast.heat),
                     0.35 + 0.4 * pulse)
                pygame.draw.circle(surf, scale_color(YELLOW, 0.5 + 0.5 * pulse), center, int(6 * K))
                if ast.heat > 0.05:
                    color = (255, int(255 * (1 - ast.heat) + 60 * ast.heat), int(220 * (1 - ast.heat) + 40 * ast.heat))
            else:
                glow(surf, center, ast.color, ast.radius * 1.6, 0.6 if ast.thrown > 0 else 0.25)
            pygame.draw.polygon(surf, scale_color(ast.color, 0.13), points)
            neon_poly(surf, color, points)
            if ast.kind == "medium":
                inner = [center + from_angle(ast.angle + a, r * 0.5) for a, r in ast.shape]
                pygame.draw.polygon(surf, scale_color(color, 0.55), inner, 1)
            if ast.kind == "volatile" and ast.heat > 0.02:
                width = int(ast.radius * 2.4)
                bx, by = int(center.x - width / 2), int(center.y - ast.radius - 22 * K)
                surf.fill((60, 20, 20), (bx, by, width, int(6 * K)))
                surf.fill(scale_color(RED, 0.6 + 0.4 * ast.heat), (bx, by, int(width * min(1.0, ast.heat)), int(6 * K)))

        for enemy in world.enemies:
            self.draw_enemy(enemy, cam)

        for b in world.bullets:
            if not on_screen(b.pos):
                continue
            size = (10 if b.friendly else 15) * K
            glow(surf, b.pos - cam, b.color, size)
            neon_line(surf, b.color, b.pos - cam, b.pos - b.vel * 0.014 - cam, 3 if b.friendly else 5)

        if not world.game_over:
            self.draw_player(cam)

        for points, life in world.arcs:
            moved = [p - cam for p in points]
            color = MAGENTA if len(moved) == 2 else (150, 200, 255)
            pygame.draw.lines(surf, scale_color(color, 0.4), False, moved, 13)
            pygame.draw.lines(surf, color, False, moved, 6)
            pygame.draw.lines(surf, WHITE, False, moved, 2)

        for ring in world.rings:
            k = ring.life / ring.max_life
            radius = max(3, int(ring.radius * (1 - k * k)))
            center = ring.pos - cam
            pygame.draw.circle(surf, scale_color(ring.color, k * 0.4), center, radius, 14)
            pygame.draw.circle(surf, scale_color(ring.color, k), center, radius, 4)

        for pos, string, color, life in world.texts:
            self.text(string, 20, color, pos - cam, bold=True)

        if world.slow_active:
            pygame.draw.rect(surf, scale_color(PURPLE, 0.7), (0, 0, W, H), 8)
        return cam

    def draw_beam(self, cam):
        world = self.world
        if not world.beam_on or self.state != "play":
            return
        surf = self.canvas
        player = world.player
        start = player.pos - cam
        if world.held is not None:
            end = world.held.pos - cam
        else:
            end = start + safe_norm(world.aim - player.pos) * world.beam_range
        pygame.draw.circle(surf, (24, 50, 78), start, int(world.beam_range), 1)
        for offset, color in ((16 * K, scale_color(CYAN, 0.5)), (7 * K, CYAN)):
            pygame.draw.lines(surf, color, False, lightning_points(start, end, offset), 3)
        glow(surf, end, CYAN, 30 * K, 0.8)

    def draw_player(self, cam):
        world = self.world
        surf = self.canvas
        p = world.player
        center = p.pos - cam
        glow(surf, center, CYAN, 38 * K, 0.55)
        if world.player_stabilized:
            pygame.draw.circle(surf, scale_color(GREEN, 0.6), center, int(34 * K), 2)
        blink = p.invuln > 0 and p.dash_time <= 0 and int(p.invuln * 14) % 2 == 0
        if not blink:
            points = [center + from_angle(p.angle, 21 * K), center + from_angle(p.angle + 2.45, 17 * K),
                      center + from_angle(p.angle + math.pi, 7 * K), center + from_angle(p.angle - 2.45, 17 * K)]
            pygame.draw.polygon(surf, (10, 45, 60), points)
            neon_poly(surf, CYAN, points)
        if p.shield > 1:
            strength = 0.25 + 0.55 * p.shield / p.max_shield
            pygame.draw.circle(surf, scale_color(BLUE, strength), center, int(25 * K), 3)
        if p.dash_time > 0:
            pygame.draw.circle(surf, WHITE, center, int(29 * K), 3)
        if world.upgrades["turret"] > 0:
            pos = world.turret_pos() - cam
            glow(surf, pos, YELLOW, 14 * K, 0.8)
            neon_poly(surf, YELLOW, [pos + from_angle(world.turret_angle * 2 + i * TAU / 3, 7 * K)
                                     for i in range(3)], 1)

    def draw_enemy(self, enemy, cam):
        surf = self.canvas
        world = self.world
        center = enemy.pos - cam
        # Луч прицеливания рисуется, даже если сам снайпер за экраном.
        if enemy.kind == "sniper" and enemy.aim_time > 0:
            start = enemy.pos + from_angle(enemy.aim_angle, enemy.radius)
            end, _ = world.beam_end(start, enemy.aim_angle)
            locked = enemy.aim_time <= World.AIM_LOCK
            if locked:
                flicker = 1.0 if int(enemy.aim_time * 30) % 2 else 0.55
                neon_line(surf, scale_color(RED, flicker), start - cam, end - cam, 4)
            else:
                k = 1 - enemy.aim_time / World.AIM_DURATION
                pygame.draw.line(surf, scale_color(MAGENTA, 0.3 + 0.5 * k), start - cam, end - cam, 2)
        if enemy.warp <= 0 and enemy.charge > 0 and enemy.kind in ("flanker", "adaptive"):
            if enemy.kind == "flanker":
                direction = enemy.charge_dir
            else:
                direction = safe_norm(world.player.pos - enemy.pos)
            tip = center + direction * 560 * K
            flick = 1.0 if int(enemy.charge * 24) % 2 else 0.5
            pygame.draw.line(surf, scale_color(enemy.color if enemy.kind == "adaptive" else RED, flick),
                             center, tip, 3)
        if not (-120 < center.x < W + 120 and -120 < center.y < H + 120):
            return
        if enemy.warp > 0:
            k = max(0.0, enemy.warp / 1.1)
            radius = int(enemy.radius + 50 * K * k)
            pygame.draw.circle(surf, scale_color(enemy.color, 1 - k * 0.7), center, radius, 3)
            glow(surf, center, enemy.color, enemy.radius * 2, 1 - k)
            return
        color = WHITE if enemy.flash > 0 else enemy.color
        a, r = enemy.angle, enemy.radius
        glow(surf, center, enemy.color, r * 2.1, 0.4)
        kind = enemy.kind
        if kind == "interceptor":
            points = [center + from_angle(a, r * 1.45), center + from_angle(a + 2.5, r * 1.1),
                      center + from_angle(a + math.pi, r * 0.25), center + from_angle(a - 2.5, r * 1.1)]
        elif kind == "sniper":
            points = [center + from_angle(a, r * 1.5), center + from_angle(a + math.pi / 2, r * 0.75),
                      center + from_angle(a + math.pi, r), center + from_angle(a - math.pi / 2, r * 0.75)]
        elif kind == "flanker":
            points = [center + from_angle(a, r * 1.9), center + from_angle(a + 2.7, r * 1.0),
                      center + from_angle(a + math.pi, r * 0.5), center + from_angle(a - 2.7, r * 1.0)]
        elif kind == "medic":
            points = []
            for i in range(4):
                base = a + i * math.pi / 2
                points += [center + from_angle(base - 0.35, r * 1.3), center + from_angle(base + 0.35, r * 1.3),
                           center + from_angle(base + math.pi / 4, r * 0.55)]
        elif kind == "heavy":
            points = [center + from_angle(a + i * TAU / 8, r) for i in range(8)]
        elif kind == "adaptive":
            points = [center + from_angle(a + i * math.pi / 2, r * (1.2 if i % 2 == 0 else 0.8)) for i in range(4)]
        else:
            points = [center + from_angle(a + i * TAU / 6, r * 0.85) for i in range(6)]
        pygame.draw.polygon(surf, scale_color(enemy.color, 0.18), points)
        neon_poly(surf, color, points)
        pygame.draw.circle(surf, color, center, int(4 * K))
        if kind == "shielder":
            arc = [center + from_angle(a - World.SHIELD_ARC + World.SHIELD_ARC * 2 * i / 12, r + 14 * K)
                   for i in range(13)]
            pygame.draw.lines(surf, (30, 90, 120), False, arc, 16)
            pygame.draw.lines(surf, CYAN, False, arc, 6)
        elif kind == "heavy":
            pygame.draw.circle(surf, scale_color(LIME, 0.6), center, int(r * 0.55), 2)
            if enemy.charge > 0:
                grow = int(r + (0.8 - enemy.charge) * 40 * K)
                pygame.draw.circle(surf, scale_color(ORANGE, 0.9), center, grow, 3)
        elif kind == "adaptive":
            pygame.draw.circle(surf, scale_color(ICE, 0.5), center, int(r * 1.5), 1)
            for i, (_k, hits) in enumerate(sorted(enemy.adapt.items())):
                pygame.draw.circle(surf, scale_color(ICE, min(1.0, 0.4 + 0.15 * hits)),
                                   center + from_angle(world.time * 2 + i * 1.3, r * 1.5), int(3 * K))
        elif kind == "medic":
            target = enemy.heal_target
            if target is not None and not target.dead:
                t_pos = target.pos - cam
                pygame.draw.line(surf, scale_color(GREEN, 0.4), center, t_pos, 7)
                pygame.draw.line(surf, GREEN, center, t_pos, 2)
                glow(surf, t_pos, GREEN, target.radius * 2, 0.5)
        if enemy.hp < enemy.max_hp:
            width = r * 2
            surf.fill((60, 20, 30), (int(center.x - r), int(center.y - r - 27 * K), width, int(5 * K)))
            surf.fill(enemy.color, (int(center.x - r), int(center.y - r - 27 * K),
                                    max(0, int(width * enemy.hp / enemy.max_hp)), int(5 * K)))

    # ---------- интерфейс
    def bar(self, x, y, width, height, ratio, color, label=""):
        surf = self.canvas
        surf.fill((18, 22, 42), (x, y, width, height))
        fill = int(width * clamp(ratio, 0, 1))
        if fill > 0:
            surf.fill(scale_color(color, 0.75), (x, y, fill, height))
            surf.fill(color, (x, y, fill, 4))
        pygame.draw.rect(surf, scale_color(color, 0.6), (x, y, width, height), 2)
        if label:
            self.text(label, 14, WHITE, (x + width / 2, y + height / 2), bold=True)

    def draw_hud(self, cam):
        world = self.world
        p = world.player
        surf = self.canvas
        self.bar(30, 30, 390, 30, p.hp / p.max_hp, RED, "КОРПУС %d / %d" % (math.ceil(p.hp), p.max_hp))
        self.bar(30, 69, 390, 30, p.shield / p.max_shield, BLUE, "ЩИТ %d / %d" % (p.shield, p.max_shield))
        ready = p.dash_cooldown <= 0
        self.bar(30, 108, 390, 21, 1 - p.dash_cooldown / p.dash_max_cooldown, CYAN if ready else GREY,
                 "РЫВОК ГОТОВ" if ready else "")
        y = 138
        if world.upgrades["slowmo"]:
            self.bar(30, y, 390, 15, world.slow_energy, PURPLE)
            y += 22
        held = world.held
        if held is not None and held.kind == "volatile":
            blink = held.heat > 0.7 and int(world.time * 10) % 2 == 0
            self.bar(30, y, 390, 24, held.heat, WHITE if blink else RED,
                     "ПЕРЕГРЕВ — ОТПУСТИ!" if held.heat > 0.7 else "ПЕРЕГРЕВ")
        if world.player_stabilized:
            self.text("СТАБИЛИЗАТОР: щит и рывок восстанавливаются быстрее", 15, GREEN, (30, y + 44), "midleft")

        self.text("ВОЛНА %d" % world.wave, 30, WHITE, (W / 2, 42), bold=True)
        left = len(world.enemies) + len(world.spawn_queue)
        self.text("врагов осталось: %d" % left, 17, GREY, (W / 2, 87))
        title, _sub, mcolor = MODS[world.mod]
        if title:
            self.text(title, 17, mcolor, (W / 2, 117), bold=True)
        if world.wave_banner <= 0 and not world.wave_cleared and left > 0:
            par_left = world.wave_par - world.wave_time
            if par_left > 0:
                self.text("быстрая зачистка: %d с" % par_left, 14, scale_color(GREEN, 0.8), (W / 2, 146 if title else 117))

        self.text("%d" % world.score, 34, YELLOW, (W - 33, 18), "topright", True)
        self.text("рекорд %d" % max(self.record["score"], world.score), 17, GREY, (W - 33, 84), "topright")
        if world.combo > 0:
            rank, rcolor = world.rank()
            pulse = world.combo_pulse
            self.text("КОМБО x%.1f" % world.multiplier, int(26 + 6 * pulse), ORANGE if not rank else rcolor,
                      (W - 33, 118), "topright", True)
            if rank:
                self.text(rank, 17, rcolor, (W - 33, 168), "topright", True)
            ratio = world.combo_timer / 3.5
            bar_color = rcolor if rank else ORANGE
            self.bar(W - 288, 198, 255, int(10 + 5 * pulse), ratio, bar_color)
            # Шкала множителя: 10 делений по 0.2 за каждое очко комбо.
            filled = min(10, int(world.multiplier - 1 + 0.001) + 1) if world.multiplier < 10 else 10
            for i in range(10):
                col = bar_color if i < filled else (30, 36, 62)
                surf.fill(col, (W - 288 + i * 26, 220, 22, 7))
        for i, (label, color, life) in enumerate(world.feed):
            self.text(label, 16, scale_color(color, min(1.0, life)), (W - 33, 246 + i * 30), "topright", True)

        y = H - 42
        for syn in world.active_synergies():
            self.text("* %s: %s" % (syn[1], syn[4]), 15, syn[5], (30, y), "midleft", True)
            y -= 30
        for key, level in world.upgrades.items():
            if level > 0 and key != "repair":
                self.text("%s %d" % (UPGRADES[key][0], level), 15, UPGRADES[key][2], (30, y), "midleft", True)
                y -= 31

        # Стрелки на врагов за пределами экрана.
        center = V(W / 2, H / 2)
        for enemy in world.enemies:
            pos = enemy.pos - cam
            if 0 <= pos.x <= W and 0 <= pos.y <= H:
                continue
            direction = safe_norm(pos - center)
            scale = min((W / 2 - 36) / max(abs(direction.x), 1e-6), (H / 2 - 36) / max(abs(direction.y), 1e-6))
            tip = center + direction * scale
            angle = math.atan2(direction.y, direction.x)
            pygame.draw.polygon(surf, enemy.color, [tip + from_angle(angle, 17), tip + from_angle(angle + 2.5, 15),
                                                    tip + from_angle(angle - 2.5, 15)])

        if world.wave_banner > 0:
            k = min(1.0, world.wave_banner)
            title, sub, mcolor = MODS[world.mod]
            self.text("ВОЛНА %d" % world.wave, 64, scale_color(CYAN, 0.25 + 0.75 * k), (W / 2, 270), bold=True)
            if title:
                flick = 1.0 if int(world.time * 4) % 2 == 0 else 0.7
                self.text("ВНИМАНИЕ: " + title, 38, scale_color(mcolor, flick), (W / 2, 360), bold=True)
                self.text(sub, 22, WHITE, (W / 2, 410))
                self.text("враги появятся через %d" % math.ceil(world.wave_banner), 18, GREY, (W / 2, 450))
            else:
                tip = {1: ("Зажми ЛКМ на астероиде, раскрути мышью и отпусти", WHITE),
                       2: ("На арене появляются аномалии: колодцы, потоки, стабилизаторы", PURPLE),
                       3: ("Щитоносцы: бей с фланга или тяжёлым астероидом", YELLOW)}.get(world.wave)
                if tip:
                    self.text(tip[0], 22, tip[1], (W / 2, 357))

    def draw_crosshair(self):
        m = self.mouse
        color = CYAN if self.lmb else WHITE
        pygame.draw.circle(self.canvas, color, m, int(9 * K), 2)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            pygame.draw.line(self.canvas, color, (m.x + dx * 9 * K, m.y + dy * 9 * K),
                             (m.x + dx * 22 * K, m.y + dy * 22 * K), 3)

    def darken(self, alpha):
        self.dim.set_alpha(alpha)
        self.canvas.blit(self.dim, (0, 0))

    def draw_buttons(self):
        for _action, label, rect in self.menu_buttons():
            hover = rect.collidepoint(self.mouse)
            self.canvas.fill((22, 45, 70) if hover else (12, 16, 34), rect)
            pygame.draw.rect(self.canvas, CYAN if hover else (70, 90, 140), rect, 3)
            self.text(label, 24, WHITE if hover else (180, 200, 230), rect.center, bold=True)

    def title(self, string, size, color, y):
        for dx, dy in ((-4, 0), (4, 0), (0, -4), (0, 4)):
            self.text(string, size, scale_color(color, 0.3), (W / 2 + dx, y + dy), bold=True)
        self.text(string, size, color, (W / 2, y), bold=True)

    def draw_menu(self):
        t = self.menu_time
        cam = V(t * 60, math.sin(t * 0.2) * 180)
        self.draw_background(cam)
        center = V(W / 2, 248)
        for i in range(3):
            pos = center + V(math.cos(t * 1.3 + i * TAU / 3) * 585, math.sin(t * 1.3 + i * TAU / 3) * 142)
            color = (CYAN, PURPLE, ORANGE)[i]
            glow(self.canvas, pos, color, 51, 0.8)
            neon_poly(self.canvas, color, [pos + from_angle(t * 2 + k * TAU / 7, (17 + 4 * (k % 2)) * K)
                                           for k in range(7)])
        self.title("VOID SLING", 96, CYAN, 248)
        self.text("гравитационная праща против роя", 22, GREY, (W / 2, 372))
        if self.record["score"] > 0:
            self.text("РЕКОРД: %d  (волна %d)" % (self.record["score"], self.record["wave"]), 24, YELLOW,
                      (W / 2, 488), bold=True)
        self.draw_buttons()
        lines = ("WASD / стрелки: тяга     ЛКМ: гравилуч, отпустить: бросок",
                 "ПКМ / Пробел: рывок     ESC: пауза     F11: полный экран")
        for i, line in enumerate(lines):
            self.text(line, 19, (170, 190, 220), (W / 2, 885 + i * 45))
        self.text("by DedSec801  |  %s" % VERSION, 17, scale_color(CYAN, 0.7), (W / 2, H - 33), bold=True)

    def draw_upgrade(self):
        world = self.world
        self.darken(195)
        self.title("ВОЛНА %d ЗАЧИЩЕНА" % world.wave, 48, GREEN, 120)
        self.text("Выбери апгрейд: клик или клавиши 1 / 2 / 3", 21, GREY, (W / 2, 190))
        if world.clear_bonus:
            self.text("БЫСТРАЯ ЗАЧИСТКА +%d" % world.clear_bonus, 20, GREEN, (W / 2, 232), bold=True)
        for i, (key, rect) in enumerate(zip(self.choices, self.card_rects())):
            name, desc, color, max_level = UPGRADES[key]
            hover = rect.collidepoint(self.mouse)
            self.canvas.fill((24, 30, 58) if hover else (11, 14, 32), rect)
            pygame.draw.rect(self.canvas, color if hover else scale_color(color, 0.55), rect, 6 if hover else 3)
            icon = V(rect.centerx, rect.y + 112)
            glow(self.canvas, icon, color, 82, 0.7)
            sides = 3 + list(UPGRADES).index(key) % 9
            neon_poly(self.canvas, color, [icon + from_angle(self.menu_time + k * TAU / sides, 45)
                                           for k in range(sides)])
            self.text(name, 23, color, (rect.centerx, rect.y + 225), bold=True)
            for j, line in enumerate(desc.split("\n")):
                self.text(line, 18, WHITE, (rect.centerx, rect.y + 288 + j * 39))
            syn = world.synergy_for(key)
            if syn is not None:
                self.text("СИНЕРГИЯ", 16, syn[5], (rect.centerx, rect.y + 372), bold=True)
                self.text(syn[1], 17, syn[5], (rect.centerx, rect.y + 402), bold=True)
                self.text(syn[4], 13, GREY, (rect.centerx, rect.y + 432))
            if max_level < 99:
                self.text("уровень %d из %d" % (world.upgrades[key] + 1, max_level), 15, GREY,
                          (rect.centerx, rect.bottom - 62))
            self.text("[%d]" % (i + 1), 15, GREY, (rect.centerx, rect.bottom - 28))
        active = world.active_synergies()
        if active:
            self.text("АКТИВНЫЕ СИНЕРГИИ: " + ", ".join(s[1] for s in active), 16, GREEN, (W / 2, 880))

    def draw(self):
        if self.state == "menu":
            self.draw_menu()
        else:
            cam = self.draw_world()
            if self.state == "play":
                self.draw_hud(cam)
            elif self.state == "pause":
                self.draw_hud(cam)
                self.darken(170)
                self.title("ПАУЗА", 64, CYAN, 360)
                self.draw_buttons()
            elif self.state == "upgrade":
                self.draw_upgrade()
            elif self.state == "gameover":
                self.darken(int(min(1.0, self.state_time) * 180))
                self.title("GAME OVER", 80, RED, 285)
                self.text("Счёт: %d" % self.world.score, 34, WHITE, (W / 2, 435), bold=True)
                self.text("Волна: %d     лучшее комбо: %d" % (self.world.wave, self.world.best_combo), 24, GREY,
                          (W / 2, 502))
                if self.new_record:
                    self.text("НОВЫЙ РЕКОРД!", 32, YELLOW, (W / 2, 600), bold=True)
                else:
                    self.text("Рекорд: %d" % self.record["score"], 24, YELLOW, (W / 2, 600))
                self.draw_buttons()
        self.draw_crosshair()

    def present(self):
        ox, oy, size = self.viewport()
        self.window.fill((0, 0, 0))
        if size == (W, H):
            self.window.blit(self.canvas, (ox, oy))
        else:
            self.window.blit(pygame.transform.smoothscale(self.canvas, size), (ox, oy))
        pygame.display.flip()

    def run(self):
        pygame.mouse.set_visible(False)
        while self.running:
            dt = min(self.clock.tick(FPS) / 1000.0, 1 / 30)
            for event in pygame.event.get():
                self.handle_event(event)
            self.update(dt)
            self.draw()
            self.present()
        self.update_record()
        pygame.quit()


def main():
    Game().run()


if __name__ == "__main__":
    main()
