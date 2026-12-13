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
W, H = 1920, 1080
WORLD_W, WORLD_H = 2200, 1400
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
SC_SHIFT = (42, 54)   # левый и правый Shift
SC_MAP = 50           # M: карта арены
SC_CHOICE = {30: 0, 31: 1, 32: 2, 89: 0, 90: 1, 91: 2}

ASTEROID_TYPES = {
    # радиус, масса, прочность, цвет, тип поверхности (трение об пол)
    "small": (16, 1.0, 20, (120, 190, 255), 0.65),
    "medium": (31, 3.2, 90, (170, 130, 255), 0.85),
    "volatile": (22, 1.6, 15, (255, 150, 40), 0.75),
}

UPGRADES = {
    "range": ("ДАЛЬНИЙ ЛУЧ", "+25% к дальности\nгравитационного луча", CYAN, 4),
    "chain": ("ЦЕПНАЯ МОЛНИЯ", "Удар брошенным камнем\nбьёт молнией соседей", BLUE, 3),
    "nova": ("РАЗРЫВНАЯ ВОЛНА", "При отпускании камня\nрасходится ударная волна", MAGENTA, 3),
    "well": ("ГРАВКОЛОДЕЦ", "Брошенный камень тянет\nврагов к себе 3.5 с", PURPLE, 3),
    "drone": ("РОЙ ДРОНОВ", "Второй дрон и быстрее\nочередь авто-турели", YELLOW, 2),
    "web": ("ПЛАЗМА-ПАУТИНА", "Камни в полёте оставляют\nнить, что жжёт врагов", ORANGE, 3),
    "shield": ("ЩИТ", "Полное восстановление\nи +25 к максимуму щита", GREEN, 99),
    "overload": ("ПЕРЕГРУЗКА", "+20% урона от ударов\nи +15% скорости рывка", RED, 3),
    "turret": ("АВТО-ТУРЕЛЬ", "Дрон стреляет по\nближайшему врагу", YELLOW, 3),
    "slowmo": ("ХРОНОЗАХВАТ", "Захват камня замедляет\nвремя вокруг", PURPLE, 3),
    "repair": ("РЕМОНТ КОРПУСА", "Полное восстановление\nпрочности корпуса", RED, 99),
}

# Физика
GRAVITY_G = 1.55e6      # сила притяжения колодца (пиксели^3 / с^2 на единицу массы)
GRAVITY_MAX_ACC = 3000  # предел ускорения у самого центра, чтобы не «выстреливало»
PLAYER_G = 2400.0       # слабое поле корабля: притягивает камни, но не врагов
RESTITUTION = 0.55      # упругость стен арены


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


def ray_circle(start, direction, center, radius):
    """Дистанция до первого касания окружности вдоль луча или None."""
    to_center = center - start
    along = to_center.dot(direction)
    perp_sq = to_center.length_squared() - along * along
    r_sq = radius * radius
    if perp_sq > r_sq:
        return None
    back = math.sqrt(max(0.0, r_sq - perp_sq))
    near, far = along - back, along + back
    if far < 0:
        return None
    return near if near >= 0 else 0.0


def gravity_accel(pos, center, strength):
    """Ускорение от сферического поля: вектор к центру, мягкий предел у центра."""
    delta = center - pos
    dist_sq = delta.length_squared()
    if dist_sq < 1e-4:
        return V(0, 0)
    dist = math.sqrt(dist_sq)
    # Мягкая сердцевина: у самой точки ускорение ограничено, но не бесконечно.
    accel = strength / (dist_sq + 900.0)
    return delta / dist * min(accel, GRAVITY_MAX_ACC)


def point_segment_dist(point, a, b):
    ab = b - a
    length_sq = ab.length_squared()
    if length_sq < 1e-6:
        return point.distance_to(a)
    t = clamp((point - a).dot(ab) / length_sq, 0, 1)
    return point.distance_to(a + ab * t)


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
        n11, s11 = noise(0.6), sweep(70, 240, 0.55)
        self.sounds["well"] = self._make(0.55, lambda t, p: (n11() * 0.9 + s11(t) * 0.6) * math.sin(math.pi * p), 0.4)
        n12, s12 = noise(0.85), sweep(1100, 90, 0.42)
        self.sounds["boom2"] = self._make(0.42, lambda t, p: (n12() * 2.0 + s12(t) * 0.5) * (1 - p) ** 2, 0.55)
        s13 = sweep(240, 660, 0.14, "square")
        self.sounds["mine"] = self._make(0.14, lambda t, p: s13(t) * (1 - p) * 0.6, 0.22)
        n14 = noise(0.7)
        self.sounds["web"] = self._make(0.18, lambda t, p: n14() * 0.5 * (1 - p) * (0.6 + 0.4 * sin(TAU * 220 * t)), 0.2)
        s15 = sweep(160, 40, 0.3)
        self.sounds["thrust"] = self._make(0.3, lambda t, p: s15(t) * (1 - p) * 0.8, 0.3)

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


def neon_poly(surface, color, points, width=2):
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
    RADIUS = 15
    MASS = 2.4              # масса корабля: в 2.4 раза тяжелее камня-«единицы»
    TURN_RATE = 11.0        # скорость доводки носа к курсору
    FUEL_MAX = 100.0
    FUEL_USE = 34.0         # расход при разгоне
    FUEL_REGEN = 21.0       # восстановление без тяги
    FUEL_DELAY = 0.25       # пауза перед началом регенерации
    SHIELD_REGEN = 7.0
    SHIELD_DELAY_MAX = 4.2

    def __init__(self):
        self.pos = V(WORLD_W / 2, WORLD_H / 2)
        self.vel = V(0, 0)
        self.accel = V(0, 0)     # фактическое ускорение за кадр: даёт визуальный наклон
        self.angle = -math.pi / 2
        self.hp = self.max_hp = 100.0
        self.shield = self.max_shield = 50.0
        self.shield_delay = 0.0
        self.invuln = 0.0
        self.dash_time = 0.0
        self.dash_cooldown = 0.0
        self.dash_max_cooldown = 1.8
        self.thrust = V(0, 0)
        self.trail = []
        self.fuel = self.FUEL_MAX
        self.fuel_delay = 0.0
        self.boost = 0.0         # накопленный «рывок» от гравитации, сгорает сам
        self.overload_time = 0.0 # перегрузка щита (апгрейд)
        self.hit_flash = 0.0


class Asteroid:
    def __init__(self, pos, kind, vel=None):
        radius, mass, hp, color, friction = ASTEROID_TYPES[kind]
        self.kind = kind
        self.pos = V(pos)
        self.prev = V(pos)          # позиция на прошлом шаге - для верлет-интеграции
        self.vel = V(vel) if vel is not None else from_angle(random.uniform(0, TAU), random.uniform(15, 60))
        self.radius = radius
        self.mass = mass
        self.hp = hp
        self.max_hp = hp
        self.color = color
        self.friction = friction
        self.angle = random.uniform(0, TAU)
        self.spin = random.uniform(-1.2, 1.2)
        count = 7 if kind == "small" else 11
        self.shape = [(i * TAU / count, radius * random.uniform(0.76, 1.15)) for i in range(count)]
        self.held = False
        self.thrown = 0.0
        self.dead = False
        self.hit_cooldown = {}
        self.trail = []
        # Гравитационный колодец / паутина: привязаны к последнему броску.
        self.well = 0.0
        self.web = []
        self.roll = 0.0             # накопленный поворот для перекатывания


class Mine:
    """Лазерная мина: держится на месте и стреляет короткими лучами."""

    def __init__(self, pos, wave):
        self.pos = V(pos)
        self.vel = V(0, 0)
        self.radius = 13
        self.life = 22.0
        self.cooldown = random.uniform(1.2, 2.2)
        self.spin = random.uniform(-2.0, 2.0)
        self.angle = 0.0
        self.flash = 0.0
        self.wave = wave
        self.dead = False


class Enemy:
    STATS = {
        # радиус, здоровье, очки, цвет
        "interceptor": (16, 30, 100, RED),
        "sniper": (18, 40, 175, MAGENTA),
        "shielder": (27, 90, 300, YELLOW),
        "kamikaze": (14, 22, 140, ORANGE),
    }

    def __init__(self, pos, kind, wave):
        radius, hp, score, color = self.STATS[kind]
        self.kind = kind
        self.pos = V(pos)
        self.vel = V(0, 0)
        self.radius = radius
        self.hp = self.max_hp = hp * (1 + 0.09 * (wave - 1))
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
        self.speed_mult = min(1.5, 1 + 0.035 * (wave - 1))
        self.charge = 0.0        # заряд камикадзе
        self.dead = False


class Bullet:
    def __init__(self, pos, vel, damage):
        self.pos = V(pos)
        self.vel = V(vel)
        self.damage = damage
        self.life = 1.2
        self.dead = False


# ---------------------------------------------------------------- игровой мир
class World:
    BASE_RANGE = 300
    AIM_DURATION = 1.35
    AIM_LOCK = 0.4
    SHIELD_ARC = math.radians(70)
    WELL_RADIUS = 260
    WELL_TIME = 3.5

    def __init__(self, sound):
        self.sound = sound
        self.player = Player()
        # Гравитационный колодец в центре арены: ломает прямые броски и даёт «орбитальный» геймплей.
        self.well_pos = V(WORLD_W / 2 + 400, WORLD_H / 2 - 170)
        self.well_radius = 92
        self.well_pulse = 0.0
        self.asteroids = []
        self.enemies = []
        self.mines = []
        self.bullets = []
        self.particles = []
        self.rings = []
        self.arcs = []      # (точки, оставшееся время)
        self.texts = []     # [позиция, строка, цвет, время]
        self.upgrades = {key: 0 for key in UPGRADES}
        self.score = 0
        self.wave = 0
        self.combo = 0
        self.combo_timer = 0.0
        self.shake = 0.0
        self.held = None
        self.beam_on = False
        self.aim = V(self.player.pos)
        self.nova_cooldown = 0.0
        self.turret_timer = 0.0
        self.turret_angle = 0.0
        self.turret_alt = 0.0
        self.turret_timer2 = 0.0
        self.slow_energy = 1.0
        self.slow_active = False
        self.spawn_queue = []
        self.spawn_timer = 0.0
        self.asteroid_timer = 0.0
        self.clear_timer = 0.0
        self.wave_banner = 0.0
        self.game_over = False
        self.wave_cleared = False
        self.time = 0.0
        self.boost_glow = 0.0
        for _ in range(26):
            self.spawn_asteroid(min_distance=200)
        self.next_wave()

    # ---------- гравитация
    def gravity(self, pos):
        """Суммарное гравитационное ускорение в точке: колодец + слабое поле корабля."""
        accel = gravity_accel(pos, self.well_pos, GRAVITY_G)
        player = self.player
        if not self.game_over:
            # Поле корабля затухает плавно и заметно только вблизи: оно помогает ловить камни,
            # но не «ломает» орбиты вокруг колодца.
            delta = player.pos - pos
            dist = delta.length()
            if dist > 1:
                fade = clamp((220.0 - dist) / 120.0, 0.0, 1.0)
                if fade > 0:
                    accel += gravity_accel(pos, player.pos, PLAYER_G) * (fade * fade)
        return accel

    # ---------- волны и спавн
    @property
    def beam_range(self):
        return self.BASE_RANGE * (1 + 0.25 * self.upgrades["range"])

    @property
    def multiplier(self):
        return min(10.0, 1 + 0.2 * self.combo)

    def next_wave(self):
        self.wave += 1
        n = self.wave
        queue = ["interceptor"] * min(12, 2 + n)
        queue += ["sniper"] * min(7, n - 1)
        queue += ["shielder"] * (min(6, (n - 1) // 2 + 1) if n >= 3 else 0)
        if n >= 4:
            queue += ["kamikaze"] * min(6, (n - 3) // 2 + 1)
        random.shuffle(queue)
        self.spawn_queue = queue
        self.spawn_timer = 0.8
        self.clear_timer = 0.0
        self.wave_cleared = False
        self.wave_banner = 2.2
        if n >= 5:
            for _ in range(min(4, (n - 4) // 2 + 1)):
                self.spawn_mine()

    def random_point(self, min_distance):
        point = V(WORLD_W / 2, WORLD_H / 2)
        for _ in range(40):
            point = V(random.uniform(60, WORLD_W - 60), random.uniform(60, WORLD_H - 60))
            if point.distance_to(self.player.pos) >= min_distance:
                break
        return point

    def spawn_mine(self):
        for _ in range(20):
            pos = self.random_point(320)
            if pos.distance_to(self.well_pos) > self.well_radius + 90:
                self.mines.append(Mine(pos, self.wave))
                self.rings.append(Ring(pos, 40, ORANGE, 0.5))
                return

    def spawn_asteroid(self, min_distance=650):
        roll = random.random()
        kind = "small" if roll < 0.5 else ("medium" if roll < 0.8 else "volatile")
        for _ in range(8):
            pos = self.random_point(min_distance)
            if pos.distance_to(self.well_pos) > self.well_radius + 80:
                self.asteroids.append(Asteroid(pos, kind))
                return
        self.asteroids.append(Asteroid(pos, kind))

    def update_spawning(self, dt):
        self.spawn_timer -= dt
        limit = min(14, 5 + self.wave)
        if self.spawn_queue and self.spawn_timer <= 0 and len(self.enemies) < limit:
            kind = self.spawn_queue.pop()
            pos = self.random_point(480)
            self.enemies.append(Enemy(pos, kind, self.wave))
            self.rings.append(Ring(pos, 60, Enemy.STATS[kind][3], 0.6))
            self.spawn_timer = max(0.35, 1.0 - 0.05 * self.wave)
        self.asteroid_timer -= dt
        if len(self.asteroids) < 22 and self.asteroid_timer <= 0:
            self.spawn_asteroid()
            self.asteroid_timer = 0.8
        if not self.spawn_queue and not self.enemies:
            self.clear_timer += dt
            if self.clear_timer > 1.4:
                self.wave_cleared = True

    def roll_upgrades(self):
        pool = [k for k in UPGRADES if k not in ("repair", "shield") and self.upgrades[k] < UPGRADES[k][3]]
        choices = random.sample(pool, min(3, len(pool)))
        if len(choices) < 3:
            choices.append("repair")
        return choices

    def apply_upgrade(self, key):
        player = self.player
        self.upgrades[key] += 1
        if key == "shield":
            player.max_shield += 25
            player.shield = player.max_shield
        elif key == "repair":
            player.hp = player.max_hp
        elif key == "overload":
            player.overload_time = 999.0     # постоянный пассивный бонус
        elif key == "drone":
            self.turret_timer2 = 0.6
        player.hp = min(player.max_hp, player.hp + 15)
        player.invuln = 1.5
        self.bullets = []
        self.sound.play("upgrade", 0)

    @property
    def damage_scale(self):
        return 1.0 + 0.2 * self.upgrades["overload"]

    # ---------- эффекты
    def burst(self, pos, color, count, speed, life=0.6, size=7):
        for _ in range(count):
            vel = from_angle(random.uniform(0, TAU), random.uniform(speed * 0.2, speed))
            self.particles.append(Particle(pos, vel, random.uniform(life * 0.4, life), color,
                                           random.uniform(size * 0.5, size)))
        if len(self.particles) > 700:
            del self.particles[:len(self.particles) - 700]

    def add_shake(self, amount):
        self.shake = min(1.0, self.shake + amount)

    def add_text(self, pos, text, color):
        self.texts.append([V(pos), text, color, 0.9])

    # ---------- урон
    def hurt_player(self, damage, source=None):
        player = self.player
        if self.game_over or player.invuln > 0 or player.dash_time > 0:
            return False
        overload = self.upgrades["overload"]
        if overload > 0 and player.shield > 1 and source is not None:
            # Перегрузка щита: часть урона отражается обратно в источник.
            reflect = damage * (0.22 + 0.12 * overload)
            for enemy in self.enemies:
                if not enemy.dead and enemy.pos.distance_to(source) < enemy.radius + 26:
                    self.damage_enemy(enemy, reflect, source=player.pos, pierce=True)
            self.rings.append(Ring(player.pos, 46, CYAN, 0.25))
        absorbed = min(player.shield, damage)
        player.shield -= absorbed
        player.hp -= damage - absorbed
        player.shield_delay = player.SHIELD_DELAY_MAX
        player.invuln = 0.7
        player.hit_flash = 0.25
        self.combo = 0
        self.add_shake(0.45)
        self.burst(player.pos, CYAN if absorbed else RED, 18, 260)
        self.sound.play("hurt")
        if source is not None:
            player.vel += safe_norm(player.pos - source) * 260
        if player.hp <= 0:
            player.hp = 0
            self.game_over = True
            self.release(throw=False)
            self.burst(player.pos, CYAN, 90, 520, 1.4, 11)
            self.rings.append(Ring(player.pos, 240, CYAN, 0.8))
            self.add_shake(1.0)
            self.sound.play("boom", 0)
        return True

    def shield_blocks(self, enemy, source):
        if enemy.kind != "shielder" or source is None:
            return False
        to_source = source - enemy.pos
        return abs(angle_diff(math.atan2(to_source.y, to_source.x), enemy.angle)) < self.SHIELD_ARC

    def damage_enemy(self, enemy, damage, source=None, pierce=False):
        """Наносит урон. Возвращает False, если удар принят щитом."""
        if enemy.dead or enemy.warp > 0:
            return False
        if not pierce and self.shield_blocks(enemy, source):
            contact = enemy.pos + safe_norm(source - enemy.pos) * (enemy.radius + 8)
            self.burst(contact, YELLOW, 8, 220, 0.35, 5)
            self.sound.play("clink", 0.08)
            return False
        enemy.hp -= damage
        enemy.flash = 0.12
        if enemy.hp <= 0:
            self.kill_enemy(enemy)
        return True

    def kill_enemy(self, enemy):
        enemy.dead = True
        points = int(enemy.score * self.multiplier)
        self.score += points
        self.add_text(enemy.pos, "+%d" % points, enemy.color)
        self.burst(enemy.pos, enemy.color, 36, 380, 0.9, 9)
        self.rings.append(Ring(enemy.pos, enemy.radius * 3.5, enemy.color))
        self.add_shake(0.25)
        self.sound.play("boom", 0.08)
        if enemy.kind == "kamikaze":
            self.kamikaze_blast(enemy.pos, 0.5)

    def kamikaze_blast(self, pos, scale=1.0):
        """Взрыв камикадзе: бьёт всех рядом, включая других врагов и корабль."""
        radius = 110 * scale
        self.rings.append(Ring(pos, radius, ORANGE, 0.4))
        self.burst(pos, ORANGE, int(26 * scale), 420, 0.6, 9)
        self.add_shake(0.3 * scale)
        self.sound.play("boom2", 0.1)
        for enemy in list(self.enemies):
            if not enemy.dead and enemy.pos.distance_to(pos) < radius + enemy.radius:
                if self.damage_enemy(enemy, 45 * scale, source=pos, pierce=True):
                    enemy.vel += safe_norm(enemy.pos - pos) * 260
        for ast in self.asteroids:
            if not ast.dead and ast.pos.distance_to(pos) < radius + ast.radius:
                ast.vel += safe_norm(ast.pos - pos) * (300 / ast.mass)
        if self.player.pos.distance_to(pos) < radius + self.player.RADIUS:
            self.hurt_player(22 * scale, pos)

    def add_combo(self, speed):
        self.combo += 1 + int(speed // 650)
        self.combo_timer = 3.5

    def chain_lightning(self, origin_enemy):
        level = self.upgrades["chain"]
        if level <= 0:
            return
        current = origin_enemy.pos
        visited = {id(origin_enemy)}
        for _ in range(1 + level):
            targets = [e for e in self.enemies if not e.dead and e.warp <= 0 and id(e) not in visited
                       and e.pos.distance_to(current) < 280]
            if not targets:
                break
            target = min(targets, key=lambda e: e.pos.distance_squared_to(current))
            visited.add(id(target))
            self.arcs.append([lightning_points(current, target.pos), 0.22])
            self.damage_enemy(target, 16 + 7 * level, pierce=True)
            current = V(target.pos)
            self.sound.play("zap")

    def explode(self, asteroid):
        if asteroid.dead:
            return
        asteroid.dead = True
        if asteroid is self.held:
            self.held = None
            asteroid.held = False
        pos, radius = V(asteroid.pos), 165
        self.burst(pos, ORANGE, 55, 520, 0.9, 11)
        self.burst(pos, YELLOW, 20, 300, 0.6, 8)
        self.rings.append(Ring(pos, radius, ORANGE, 0.45))
        self.add_shake(0.55)
        self.sound.play("boom", 0.06)
        for enemy in list(self.enemies):
            if enemy.pos.distance_to(pos) < radius + enemy.radius:
                if self.damage_enemy(enemy, 70, source=pos):
                    self.add_combo(0)
                enemy.vel += safe_norm(enemy.pos - pos) * 300
                enemy.stun = max(enemy.stun, 0.3)
        for other in list(self.asteroids):
            if other.dead or other.pos.distance_to(pos) >= radius + other.radius:
                continue
            other.vel += safe_norm(other.pos - pos) * (420 / other.mass)
            if other.kind == "volatile":
                other.hp = 0    # цепная детонация на следующем шаге
        if self.player.pos.distance_to(pos) < radius * 0.8:
            self.hurt_player(24, pos)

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
        if asteroid.kind == "medium":
            base = random.uniform(0, TAU)
            for i in range(2):
                offset = from_angle(base + math.pi * i, 18)
                self.asteroids.append(Asteroid(asteroid.pos + offset, "small",
                                               asteroid.vel * 0.35 + offset * 5))

    # ---------- гравитационный луч
    def beam_limit(self, start, direction, reach):
        """До какой дистанции луч реально дотягивается: ядро колодца его съедает."""
        hit = ray_circle(start, direction, self.well_pos, self.well_radius)
        return reach if hit is None else min(reach, hit)

    def find_grab_target(self):
        player = self.player
        direction = safe_norm(self.aim - player.pos)
        reach = self.beam_limit(player.pos, direction, self.beam_range)
        end = player.pos + direction * reach
        best, best_key = None, None
        for ast in self.asteroids:
            if ast.dead or ast.pos.distance_to(player.pos) > reach + ast.radius:
                continue
            near_cursor = ast.pos.distance_to(self.aim)
            if near_cursor <= ast.radius + 34:
                key = (0, near_cursor)
            else:
                along = segment_hit(player.pos, end, ast.pos, ast.radius + 16)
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
        ast.vel = ast.vel * 1.12 + direction * (430 / math.sqrt(ast.mass))
        if ast.vel.length() > 1600:
            ast.vel.scale_to_length(1600)
        # Угловой момент от плеча: чем дальше камень от корабля, тем сильнее закручивается.
        arm = ast.pos - player.pos
        if arm.length_squared() > 1:
            omega = arm.cross(ast.vel - player.vel) / arm.length_squared()
            ast.spin = clamp(omega * 1.5, -14, 14)
        ast.prev = V(ast.pos)
        ast.thrown = 2.4
        ast.hit_cooldown = {}
        ast.well = 0.0
        ast.web = []
        level = self.upgrades["well"]
        if level > 0:
            ast.well = self.WELL_TIME + 0.6 * level
        self.sound.play("throw")
        level = self.upgrades["nova"]
        if level > 0 and self.nova_cooldown <= 0:
            self.nova_cooldown = 1.2
            self.nova(V(ast.pos), 120 + 40 * level, 10 + 9 * level, ast)

    def nova(self, pos, radius, damage, skip):
        self.rings.append(Ring(pos, radius, MAGENTA, 0.4))
        self.burst(pos, MAGENTA, 20, 340, 0.45, 7)
        self.add_shake(0.15)
        self.sound.play("zap")
        for enemy in list(self.enemies):
            if enemy.warp <= 0 and enemy.pos.distance_to(pos) < radius + enemy.radius:
                self.damage_enemy(enemy, damage, source=pos)
                enemy.vel += safe_norm(enemy.pos - pos) * 420
                enemy.stun = max(enemy.stun, 0.35)
        for ast in self.asteroids:
            if ast is not skip and not ast.dead and ast.pos.distance_to(pos) < radius:
                ast.vel += safe_norm(ast.pos - pos) * (240 / ast.mass)
        for bullet in self.bullets:
            if bullet.pos.distance_to(pos) < radius:
                bullet.dead = True

    # ---------- рывок
    def dash(self, move):
        player = self.player
        if player.dash_cooldown > 0 or self.game_over:
            return
        if move.length_squared() > 0:
            direction = safe_norm(move)
        else:
            direction = safe_norm(self.aim - player.pos)
        power = 980 * (1 + 0.15 * self.upgrades["overload"])
        player.vel = direction * power
        player.dash_time = 0.22
        player.invuln = max(player.invuln, 0.32)
        player.dash_cooldown = player.dash_max_cooldown
        self.burst(player.pos, CYAN, 22, 240, 0.4, 8)
        self.sound.play("dash")

    # ---------- вспомогательный прыжок тягой
    def boost(self):
        """Двойной прыжок: импульс в сторону курсора, тратит топливо."""
        player = self.player
        if self.game_over or player.fuel < 30:
            return False
        direction = safe_norm(self.aim - player.pos)
        player.vel += direction * 430
        player.fuel -= 30
        player.fuel_delay = Player.FUEL_DELAY
        player.invuln = max(player.invuln, 0.12)
        self.burst(player.pos - direction * 12, BLUE, 16, 260, 0.4, 7)
        self.rings.append(Ring(player.pos, 40, BLUE, 0.25))
        self.sound.play("thrust")
        return True

    # ---------- обновление
    def update(self, dt, move, aim, beam):
        self.aim = V(aim)
        self.beam_on = beam and not self.game_over
        self.time += dt
        self.well_pulse += dt

        if self.beam_on and self.held is None:
            target = self.find_grab_target()
            if target is not None:
                self.held = target
                target.held = True
                target.thrown = 0
                target.well = 0.0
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

        wdt = dt * scale
        # Физика идёт подшагами: мелкий шаг = устойчивые орбиты и точные столкновения.
        steps = max(1, min(6, int(math.ceil(wdt * 90))))
        sdt = wdt / steps
        self.update_player(dt, move)
        if self.held is not None:
            self.update_held(dt)
        for _ in range(steps):
            self.apply_gravity(sdt)
            self.update_asteroids(sdt, dt)
        self.update_mines(wdt)
        self.update_enemies(wdt)
        self.update_bullets(dt, wdt)
        if not self.game_over:
            self.update_turret(dt)
            self.update_spawning(wdt)
        self.update_effects(dt)

        self.asteroids = [a for a in self.asteroids if not a.dead]
        self.enemies = [e for e in self.enemies if not e.dead]
        self.bullets = [b for b in self.bullets if not b.dead]
        self.mines = [m for m in self.mines if not m.dead]

    def apply_gravity(self, sdt):
        """Гравитация действует на свободные камни. Удерживаемый лучом камень - нет."""
        for ast in self.asteroids:
            if ast.dead or ast.held:
                continue
            accel = self.gravity(ast.pos)
            ast.vel += accel * sdt
            # Диссипация только в поле колодца и только вдоль радиуса: гасит лишнее «падение»,
            # но не касательную скорость, поэтому орбиты живут долго.
            delta = self.well_pos - ast.pos
            dist = delta.length()
            if 90 < dist < 640:
                radial = delta / dist
                outward = ast.vel.dot(radial)
                free_fall = math.sqrt(2 * GRAVITY_G * max(0.0, 1 / 300.0 - 1 / dist))
                # Лишнюю скорость внутрь (сильнее свободного падения) срезаем плавно.
                if outward < -free_fall:
                    ast.vel -= radial * (outward + free_fall) * (1 - math.exp(-2.5 * sdt))
            # Приливная сила: у колодца камень рвёт на части (медленно, зато красиво).
            if ast.pos.distance_to(self.well_pos) < self.well_radius + ast.radius + 12:
                ast.hp -= 26 * sdt
                if random.random() < 12 * sdt:
                    self.particles.append(Particle(ast.pos, from_angle(random.uniform(0, TAU), 90), 0.3, ORANGE, 4))
                # Горизонт событий не пропускает камни: их выталкивает наружу, гася скорость внутрь.
                to_core = ast.pos - self.well_pos
                gap = to_core.length() - (self.well_radius * 0.62 + ast.radius)
                if gap < 0:
                    normal = safe_norm(to_core)
                    ast.pos = self.well_pos + normal * (self.well_radius * 0.62 + ast.radius)
                    inward = ast.vel.dot(normal)
                    if inward < 0:
                        ast.vel -= normal * inward * 1.4

    def update_player(self, dt, move):
        p = self.player
        p.invuln = max(0.0, p.invuln - dt)
        p.dash_cooldown = max(0.0, p.dash_cooldown - dt)
        p.shield_delay = max(0.0, p.shield_delay - dt)
        p.hit_flash = max(0.0, p.hit_flash - dt)
        p.fuel_delay = max(0.0, p.fuel_delay - dt)
        p.boost = max(0.0, p.boost - dt * 2.2)
        if p.shield_delay <= 0 and not self.game_over:
            p.shield = min(p.max_shield, p.shield + Player.SHIELD_REGEN * dt)
        if self.game_over:
            p.thrust = V(0, 0)
            p.accel = V(0, 0)
            return
        old_vel = V(p.vel)
        p.thrust = safe_norm(move) if move.length_squared() > 0 else V(0, 0)
        if p.dash_time > 0:
            p.dash_time -= dt
            self.particles.append(Particle(p.pos, (0, 0), 0.25, CYAN, 15))
        else:
            thrusting = p.thrust.length_squared() > 0 and p.fuel > 0
            if thrusting:
                # Топливо ограничивает непрерывный разгон: тяга есть, но не бесконечная.
                p.vel += p.thrust * 800 * dt
                p.fuel = max(0.0, p.fuel - Player.FUEL_USE * dt)
                p.fuel_delay = Player.FUEL_DELAY
            else:
                if p.fuel_delay <= 0:
                    p.fuel = min(Player.FUEL_MAX, p.fuel + Player.FUEL_REGEN * dt)
            p.vel *= math.exp(-1.15 * dt)
            if p.vel.length() > 460:
                p.vel *= math.exp(-4.0 * dt)
        p.pos += p.vel * dt
        p.accel = (p.vel - old_vel) / max(dt, 1e-4)
        # Ограничение арены с мягким отскоком и «гравитационной подушкой» у края.
        for axis, limit in ((0, WORLD_W), (1, WORLD_H)):
            if p.pos[axis] < p.RADIUS:
                p.pos[axis] = p.RADIUS
                p.vel[axis] = abs(p.vel[axis]) * 0.5
            elif p.pos[axis] > limit - p.RADIUS:
                p.pos[axis] = limit - p.RADIUS
                p.vel[axis] = -abs(p.vel[axis]) * 0.5
        # Отталкивание от ядра колодца: внутрь нельзя, по касательной - можно.
        to_core = p.pos - self.well_pos
        gap = to_core.length() - (self.well_radius + p.RADIUS)
        if gap < 0:
            normal = safe_norm(to_core)
            p.pos = self.well_pos + normal * (self.well_radius + p.RADIUS)
            inward = p.vel.dot(normal)
            if inward < 0:
                p.vel -= normal * inward * 1.6
            if abs(p.vel.dot(normal)) > 120:
                self.burst(p.pos, PURPLE, 6, 160, 0.3, 5)
        look = self.aim - p.pos
        if look.length_squared() > 4:
            target = math.atan2(look.y, look.x)
            p.angle += clamp(angle_diff(target, p.angle), -Player.TURN_RATE * dt, Player.TURN_RATE * dt)
        if p.thrust.length_squared() > 0 and p.fuel > 0:
            vel = -p.thrust * random.uniform(180, 300) + p.vel * 0.5
            vel.rotate_ip(random.uniform(-16, 16))
            self.particles.append(Particle(p.pos - p.thrust * 15, vel, 0.28, BLUE, 7))
        p.trail.append(V(p.pos))
        if len(p.trail) > 30:
            del p.trail[0]

    def update_held(self, dt):
        p, ast = self.player, self.held
        to_aim = self.aim - p.pos
        distance = clamp(to_aim.length(), 70, self.beam_range * 0.85)
        target = p.pos + safe_norm(to_aim) * distance
        # Пружина с демпфированием: круговые движения мышью раскручивают камень как пращу.
        stiffness = 85 / math.sqrt(ast.mass)
        damping = 7.5 / ast.mass ** 0.25
        ast.vel += ((target - ast.pos) * stiffness - (ast.vel - p.vel) * damping) * dt
        if ast.vel.length() > 1400:
            ast.vel.scale_to_length(1400)
        if ast.pos.distance_to(p.pos) > self.beam_range * 1.35:
            self.release(throw=False)

    def update_asteroids(self, wdt, dt):
        for ast in self.asteroids:
            if ast.dead:
                continue
            if ast.hp <= 0:
                self.break_asteroid(ast)
                continue
            step = dt if ast.held else wdt
            ast.prev = V(ast.pos)
            ast.pos += ast.vel * step
            ast.angle += ast.spin * step
            if ast.well > 0 and not ast.held:
                ast.well = max(0.0, ast.well - step)
            # Паутина: брошенный камень тянет за собой нить, что жжёт врагов.
            if self.upgrades["web"] > 0 and ast.thrown > 0 and not ast.held:
                ast.web.append((V(ast.pos), 0.55))
                if len(ast.web) > 26:
                    del ast.web[0]
            for i in range(len(ast.web) - 1, -1, -1):
                point, life = ast.web[i]
                life -= step
                if life <= 0:
                    del ast.web[i]
                else:
                    ast.web[i] = (point, life)
            if ast.thrown > 0:
                ast.thrown -= step
            elif not ast.held:
                speed = ast.vel.length()
                # В поле колодца воздушное трение выключено: иначе орбиты быстро гаснут.
                in_field = ast.pos.distance_to(self.well_pos) < 700
                if speed > 40 and not in_field:
                    # Тяжёлые камни держат инерцию дольше - масса определяет «плавучесть».
                    ast.vel *= math.exp(-(0.55 + 0.45 * ast.friction) * step)
            # Перекатывание по стене: угловая скорость подстраивается под скорость скольжения.
            if ast.spin != 0 and ast.vel.length() > 30:
                ast.roll += abs(ast.spin) * step
            for key in list(ast.hit_cooldown):
                ast.hit_cooldown[key] -= step
                if ast.hit_cooldown[key] <= 0:
                    del ast.hit_cooldown[key]
            for axis, limit in ((0, WORLD_W), (1, WORLD_H)):
                low, high = ast.radius, limit - ast.radius
                if ast.pos[axis] < low or ast.pos[axis] > high:
                    impact = abs(ast.vel[axis])
                    ast.pos[axis] = clamp(ast.pos[axis], low, high)
                    ast.vel[axis] *= -RESTITUTION
                    # Касательная составляющая гасится трением поверхности.
                    other = 1 - axis
                    ast.vel[other] *= (1 - 0.35 * ast.friction)
                    ast.spin += ast.vel[other] * 0.004 * (1 if ast.vel[other] > 0 else -1)
                    if impact > 500:
                        self.burst(ast.pos, ast.color, 8, 200, 0.4, 6)
                        self.sound.play("hit", 0.1)
                        if ast.kind == "volatile":
                            ast.hp = 0
            if ast.held or ast.thrown > 0 or ast.vel.length() > 260:
                ast.trail.append(V(ast.pos))
                if len(ast.trail) > 14:
                    del ast.trail[0]
            elif ast.trail:
                del ast.trail[0]
            if ast.well > 0 and not ast.held:
                self.apply_well(ast, wdt)
            self.asteroid_vs_enemies(ast)
            if not ast.dead:
                self.asteroid_vs_player(ast)
        self.asteroid_collisions()

    def apply_well(self, ast, dt):
        """Гравитационный колодец апгрейда: тянет врагов к камню."""
        level = self.upgrades["well"]
        radius = self.WELL_RADIUS
        for enemy in self.enemies:
            if enemy.dead or enemy.warp > 0:
                continue
            delta = ast.pos - enemy.pos
            dist_sq = delta.length_squared()
            if dist_sq > radius * radius or dist_sq < 1:
                continue
            dist = math.sqrt(dist_sq)
            pull = (1 - dist / radius) * (620 + 200 * level)
            enemy.vel += delta / dist * pull * dt
            enemy.stun = max(enemy.stun, 0.12)
        for other in self.asteroids:
            if other is ast or other.dead or other.held:
                continue
            delta = ast.pos - other.pos
            dist_sq = delta.length_squared()
            if 1 < dist_sq < (radius * 0.8) ** 2:
                other.vel += delta / math.sqrt(dist_sq) * (260 / other.mass) * dt
        if random.random() < 18 * dt:
            self.particles.append(Particle(ast.pos + from_angle(random.uniform(0, TAU), radius),
                                           from_angle(random.uniform(0, TAU), 60), 0.4, PURPLE, 5))

    def asteroid_vs_enemies(self, ast):
        for enemy in self.enemies:
            if enemy.dead or enemy.warp > 0:
                continue
            offset = enemy.pos - ast.pos
            reach = enemy.radius + ast.radius
            if enemy.kind == "shielder" and self.shield_blocks(enemy, ast.pos):
                reach += 9
            if offset.length_squared() > reach * reach:
                continue
            normal = safe_norm(offset)
            speed = (ast.vel - enemy.vel).length()
            closing = (ast.vel - enemy.vel).dot(normal)
            attacking = (ast.thrown > 0 or ast.held) and speed > 230
            if attacking and id(enemy) not in ast.hit_cooldown:
                ast.hit_cooldown[id(enemy)] = 0.45
                if ast.kind == "volatile":
                    self.explode(ast)
                    return
                heavy = ast.kind == "medium"
                damage = (speed - 150) * 0.065 * math.sqrt(ast.mass) * self.damage_scale
                if self.damage_enemy(enemy, damage, source=ast.pos, pierce=heavy):
                    self.add_combo(speed)
                    self.score += int(damage * self.multiplier)
                    self.add_text(enemy.pos + V(0, -24), "%d" % damage, WHITE)
                    self.chain_lightning(enemy)
                    enemy.vel += normal * min(520, speed * 0.4 * ast.mass ** 0.5)
                    enemy.stun = max(enemy.stun, 0.3)
                    self.add_shake(min(0.5, speed * ast.mass / 5000))
                    self.burst(ast.pos + normal * ast.radius, ast.color, 14, 300, 0.45, 7)
                    self.sound.play("hit")
                    ast.vel *= 0.65 if heavy else 0.3
                    ast.hp -= speed * 0.04
                else:
                    ast.vel = ast.vel.reflect(normal) * 0.55 if closing > 0 else ast.vel
                    ast.hp -= speed * 0.025
                    if ast.held:
                        self.release(throw=False)
            elif closing > 0:
                ast.vel -= normal * closing * 0.8
            overlap = reach - offset.length()
            if overlap > 0:
                if ast.held:
                    enemy.pos += normal * overlap
                else:
                    ast.pos -= normal * overlap

    def asteroid_vs_player(self, ast):
        if ast.held or ast.thrown > 1.9:
            return
        p = self.player
        offset = p.pos - ast.pos
        reach = p.RADIUS + ast.radius
        if offset.length_squared() >= reach * reach:
            return
        normal = safe_norm(offset)
        closing = (ast.vel - p.vel).dot(normal)
        p.pos += normal * (reach - offset.length())
        if closing > 0:
            p.vel += normal * closing * min(1.0, 0.45 * ast.mass)
            ast.vel -= normal * closing * 0.5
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
                tangent = V(-normal.y, normal.x)
                inv_a = 0.0 if a.held else 1 / a.mass
                inv_b = 0.0 if b.held else 1 / b.mass
                if inv_a + inv_b <= 0:
                    continue
                # Разводим по массам: тяжёлый камень почти не сдвигается.
                overlap = (reach - dist) / (inv_a + inv_b)
                a.pos -= normal * overlap * inv_a
                b.pos += normal * overlap * inv_b
                relative = a.vel - b.vel
                closing = relative.dot(normal)
                if closing <= 0:
                    continue
                impulse = (1.0 + RESTITUTION) * closing / (inv_a + inv_b)
                a.vel -= normal * impulse * inv_a
                b.vel += normal * impulse * inv_b
                # Трение по касательной: камни начинают крутиться друг об друга.
                tangent_speed = relative.dot(tangent)
                friction = 0.18 * abs(impulse)
                slip = clamp(-tangent_speed / (inv_a + inv_b), -friction, friction)
                a.vel -= tangent * slip * inv_a
                b.vel += tangent * slip * inv_b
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
            if enemy.stun > 0:
                enemy.stun -= dt
                enemy.vel *= math.exp(-2.2 * dt)
                if enemy.kind == "sniper":
                    enemy.aim_time = 0.0
                if enemy.kind == "kamikaze":
                    enemy.charge = 0.0
            elif enemy.kind == "interceptor":
                lead = p.pos + p.vel * min(0.7, distance / 600)
                wanted = safe_norm(lead - enemy.pos) * 335 * enemy.speed_mult
                enemy.vel += (wanted - enemy.vel) * min(1.0, 2.1 * dt)
                if enemy.vel.length_squared() > 100:
                    enemy.angle = math.atan2(enemy.vel.y, enemy.vel.x)
            elif enemy.kind == "kamikaze":
                self.update_kamikaze(enemy, dt, direction, distance)
            elif enemy.kind == "sniper":
                self.update_sniper(enemy, dt, direction, distance, facing)
            else:
                turn = 1.35 * dt
                enemy.angle += clamp(angle_diff(facing, enemy.angle), -turn, turn)
                wanted = direction * 105 * enemy.speed_mult
                enemy.vel += (wanted - enemy.vel) * min(1.0, 1.6 * dt)

            # Гравитация колодца действует на всё, кроме тяжёлых щитоносцев.
            if enemy.kind != "shielder" and not self.game_over:
                enemy.vel += gravity_accel(enemy.pos, self.well_pos, GRAVITY_G * 0.45) * dt

            for other in self.enemies:
                if other is enemy or other.dead or other.warp > 0:
                    continue
                gap = enemy.pos - other.pos
                reach = enemy.radius + other.radius + 8
                if 0 < gap.length_squared() < reach * reach:
                    enemy.vel += safe_norm(gap) * 420 * dt

            enemy.pos += enemy.vel * dt
            enemy.pos.x = clamp(enemy.pos.x, enemy.radius, WORLD_W - enemy.radius)
            enemy.pos.y = clamp(enemy.pos.y, enemy.radius, WORLD_H - enemy.radius)
            # Внутрь ядра колодца врагов не пускает, по краю они проскальзывают.
            core = enemy.pos - self.well_pos
            if core.length() < self.well_radius + enemy.radius:
                enemy.pos = self.well_pos + safe_norm(core) * (self.well_radius + enemy.radius)

            reach = enemy.radius + p.RADIUS
            if not self.game_over and enemy.pos.distance_squared_to(p.pos) < reach * reach:
                if enemy.kind == "kamikaze":
                    if not enemy.dead:
                        enemy.dead = True
                        self.score += int(enemy.score * self.multiplier)
                        self.kamikaze_blast(enemy.pos)
                    continue
                damage = {"interceptor": 18, "sniper": 10, "shielder": 24}[enemy.kind]
                if self.hurt_player(damage, enemy.pos):
                    enemy.vel = safe_norm(enemy.pos - p.pos) * 340
                    enemy.stun = 0.7

    def update_kamikaze(self, enemy, dt, direction, distance):
        """Камикадзе: кружит, копит заряд, потом таранит на большой скорости."""
        p = self.player
        side = V(-direction.y, direction.x) * enemy.strafe
        if enemy.charge > 0:
            enemy.charge -= dt
            enemy.vel += direction * 2600 * dt
            if enemy.vel.length() > 760:
                enemy.vel.scale_to_length(760)
            enemy.angle = math.atan2(enemy.vel.y, enemy.vel.x)
            if random.random() < 40 * dt:
                self.particles.append(Particle(enemy.pos, -enemy.vel * 0.4, 0.25, ORANGE, 6))
            return
        # Кружит по дуге и ждёт окна для атаки.
        orbit = side * 220 + direction * (90 if distance > 300 else -60)
        enemy.vel += (orbit * enemy.speed_mult - enemy.vel) * min(1.0, 2.4 * dt)
        enemy.angle = math.atan2(direction.y, direction.x)
        enemy.cooldown -= dt
        if enemy.cooldown <= 0 and distance < 520:
            enemy.charge = 1.4
            enemy.cooldown = random.uniform(2.4, 3.6)
            enemy.strafe = -enemy.strafe
            self.rings.append(Ring(enemy.pos, 44, ORANGE, 0.35))
            self.sound.play("mine", 0.1)

    def update_sniper(self, enemy, dt, direction, distance, facing):
        if enemy.aim_time > 0:
            enemy.vel *= math.exp(-3.5 * dt)
            enemy.aim_time -= dt
            if enemy.aim_time > self.AIM_LOCK:
                turn = 2.4 * dt
                enemy.aim_angle += clamp(angle_diff(facing, enemy.aim_angle), -turn, turn)
            enemy.angle = enemy.aim_angle
            if enemy.aim_time <= 0:
                self.sniper_fire(enemy)
                enemy.cooldown = max(1.8, 3.4 - 0.12 * self.wave)
            return
        side = V(-direction.y, direction.x) * enemy.strafe
        if distance < 380:
            wanted = -direction * 190 + side * 60
        elif distance > 540:
            wanted = direction * 170
        else:
            wanted = side * 100
        # У стены снайпер меняет направление обхода и уходит к центру.
        margin = 120
        if not (margin < enemy.pos.x < WORLD_W - margin and margin < enemy.pos.y < WORLD_H - margin):
            wanted += safe_norm(V(WORLD_W / 2, WORLD_H / 2) - enemy.pos) * 160
        enemy.vel += (wanted * enemy.speed_mult - enemy.vel) * min(1.0, 2.0 * dt)
        enemy.angle = facing
        if enemy.cooldown <= 0 and distance < 620 and not self.game_over:
            enemy.aim_time = self.AIM_DURATION
            enemy.aim_angle = facing
            enemy.strafe = -enemy.strafe
            self.sound.play("charge", 0.2)

    def beam_end(self, start, angle, length=1100):
        """Конец луча снайпера: астероиды, мины и ядро колодца его перекрывают."""
        direction = from_angle(angle)
        end = start + direction * length
        nearest, blocker = length, None
        core = ray_circle(start, direction, self.well_pos, self.well_radius)
        if core is not None and core < nearest:
            nearest, blocker = core, None
        for ast in self.asteroids:
            if ast.dead:
                continue
            along = segment_hit(start, end, ast.pos, ast.radius)
            if along is not None and along < nearest:
                nearest, blocker = along, ast
        for mine in self.mines:
            if mine.dead:
                continue
            along = segment_hit(start, end, mine.pos, mine.radius)
            if along is not None and along < nearest:
                nearest, blocker = along, mine
        return start + direction * nearest, blocker

    def sniper_fire(self, enemy):
        start = enemy.pos + from_angle(enemy.aim_angle, enemy.radius)
        end, blocker = self.beam_end(start, enemy.aim_angle)
        self.arcs.append([[start, end], 0.18])
        self.burst(end, MAGENTA, 12, 260, 0.4, 6)
        self.sound.play("laser")
        if blocker is not None:
            if isinstance(blocker, Mine):
                blocker.dead = True
                self.burst(blocker.pos, ORANGE, 10, 200, 0.35, 5)
            else:
                blocker.hp -= 18
        if segment_hit(start, end, self.player.pos, self.player.RADIUS + 3) is not None:
            self.hurt_player(26, start)

    def update_bullets(self, dt, wdt):
        for b in self.bullets:
            b.life -= dt
            b.pos += b.vel * dt
            if b.life <= 0:
                b.dead = True
                continue
            for enemy in self.enemies:
                if enemy.dead or enemy.warp > 0:
                    continue
                if b.pos.distance_squared_to(enemy.pos) < (enemy.radius + 5) ** 2:
                    self.damage_enemy(enemy, b.damage, source=b.pos - b.vel * 0.05)
                    b.dead = True
                    break

    def update_mines(self, dt):
        p = self.player
        for mine in self.mines:
            if mine.dead:
                continue
            mine.life -= dt
            mine.angle += mine.spin * dt
            mine.flash = max(0.0, mine.flash - dt)
            if mine.life <= 0:
                mine.dead = True
                self.burst(mine.pos, ORANGE, 12, 220, 0.4, 6)
                continue
            mine.cooldown -= dt
            if mine.cooldown <= 0 and not self.game_over:
                target = p.pos if p.pos.distance_to(mine.pos) < 520 else self.nearest_enemy(mine.pos, 380)
                if target is not None:
                    mine.cooldown = max(1.3, 2.6 - 0.08 * mine.wave)
                    start = mine.pos + safe_norm(target - mine.pos) * mine.radius
                    end = start + safe_norm(target - mine.pos) * 520
                    self.arcs.append([lightning_points(start, end, 5), 0.12])
                    self.burst(start, ORANGE, 6, 180, 0.25, 5)
                    self.sound.play("mine", 0.12)
                    if segment_hit(start, end, p.pos, p.RADIUS + 2) is not None:
                        self.hurt_player(14, mine.pos)
            # Камни сбивают мины.
            for ast in self.asteroids:
                if ast.dead or ast.held:
                    continue
                if ast.pos.distance_to(mine.pos) < ast.radius + mine.radius:
                    mine.dead = True
                    self.burst(mine.pos, ORANGE, 14, 260, 0.4, 6)
                    ast.vel *= 0.85
                    break
            # Корабль может таранить мину в рывке.
            if not mine.dead and not self.game_over and p.dash_time > 0 and p.pos.distance_to(mine.pos) < p.RADIUS + mine.radius + 6:
                mine.dead = True
                self.score += 50
                self.burst(mine.pos, YELLOW, 18, 300, 0.5, 7)
                self.sound.play("boom2", 0.1)

    def nearest_enemy(self, pos, reach):
        best, best_sq = None, reach * reach
        for enemy in self.enemies:
            if enemy.dead or enemy.warp > 0:
                continue
            dist_sq = enemy.pos.distance_squared_to(pos)
            if dist_sq < best_sq:
                best, best_sq = enemy, dist_sq
        return best

    def turret_pos(self):
        return self.player.pos + from_angle(self.turret_angle, 38)

    def turret_pos2(self):
        return self.player.pos + from_angle(self.turret_alt, 38)

    def fire_turret(self, pos, level):
        targets = [e for e in self.enemies if not e.dead and e.warp <= 0 and e.pos.distance_to(pos) < 460
                   and not self.shield_blocks(e, pos)]
        if not targets:
            return False
        target = min(targets, key=lambda e: e.pos.distance_squared_to(pos))
        lead = target.pos + target.vel * (pos.distance_to(target.pos) / 900)
        self.bullets.append(Bullet(pos, safe_norm(lead - pos) * 900, 7 + 3 * level))
        self.sound.play("turret")
        return True

    def update_turret(self, dt):
        level = self.upgrades["turret"]
        self.nova_cooldown = max(0.0, self.nova_cooldown - dt)
        if level <= 0:
            return
        drones = 1 + self.upgrades["drone"]
        speed = 2.2 * (1 + 0.35 * self.upgrades["drone"])
        self.turret_angle += dt * speed
        self.turret_alt -= dt * speed
        self.turret_timer -= dt
        if self.turret_timer <= 0:
            if self.fire_turret(self.turret_pos(), level):
                self.turret_timer = 0.95 / (1 + 0.35 * (level - 1) + 0.4 * self.upgrades["drone"])
            else:
                self.turret_timer = 0.15
        if drones > 1:
            self.turret_timer2 -= dt
            if self.turret_timer2 <= 0:
                if self.fire_turret(self.turret_pos2(), level):
                    self.turret_timer2 = 1.2 / (1 + 0.35 * (level - 1) + 0.4 * self.upgrades["drone"])
                else:
                    self.turret_timer2 = 0.15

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
            text[0].y -= 38 * dt
            text[3] -= dt
        self.texts = [t for t in self.texts if t[3] > 0]
        if self.combo_timer > 0:
            self.combo_timer -= dt
            if self.combo_timer <= 0:
                self.combo = 0
        self.shake = max(0.0, self.shake - 1.6 * dt)
        self.wave_banner = max(0.0, self.wave_banner - dt)
        self.boost_glow = max(0.0, self.boost_glow - dt * 1.4)
        # Плазма-паутина: нить жжёт всех, кто её касается.
        web_level = self.upgrades["web"]
        if web_level > 0:
            for ast in self.asteroids:
                if not ast.web:
                    continue
                for enemy in self.enemies:
                    if enemy.dead or enemy.warp > 0:
                        continue
                    for point, _life in ast.web:
                        if enemy.pos.distance_to(point) < enemy.radius + 14:
                            if id(enemy) not in ast.hit_cooldown:
                                ast.hit_cooldown[id(enemy)] = 0.35
                                self.damage_enemy(enemy, (6 + 4 * web_level) * self.damage_scale,
                                                  source=point, pierce=True)
                                enemy.vel *= 0.92
                                self.burst(point, ORANGE, 4, 140, 0.25, 4)
                            break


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
        pygame.display.set_caption("VOID SLING - by DedSec801")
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
        for factor, count, size, bright in ((0.12, 150, 1, 0.45), (0.3, 90, 1, 0.75), (0.55, 45, 2, 1.0)):
            for _ in range(count):
                tint = rng.choice(((190, 210, 255), (255, 220, 240), (200, 255, 250)))
                self.stars.append((rng.uniform(0, W), rng.uniform(0, H), factor, size,
                                   scale_color(tint, bright * rng.uniform(0.5, 1.0))))
        self.nebulae = [(rng.uniform(0, W + 600), rng.uniform(0, H + 600), rng.choice(
            ((35, 10, 60), (8, 30, 55), (50, 8, 38))), rng.randint(180, 300)) for _ in range(6)]
        self.dim = pygame.Surface((W, H)).convert()
        self.dim.fill((2, 3, 10))

    def set_icon(self):
        icon = pygame.Surface((32, 32))
        icon.fill(BG)
        pygame.draw.circle(icon, PURPLE, (22, 10), 7, 2)
        pygame.draw.polygon(icon, CYAN, [(18, 18), (4, 28), (10, 20), (4, 12)], 2)
        pygame.display.set_icon(icon)

    # ---------- текст
    def font(self, size, bold=False):
        key = (size, bold)
        if key not in self.fonts:
            try:
                self.fonts[key] = pygame.font.SysFont("segoeui,arial,dejavusans", size, bold=bold)
            except (OSError, pygame.error):
                self.fonts[key] = pygame.font.Font(None, int(size * 1.25))
        return self.fonts[key]

    def text(self, string, size, color, pos, anchor="center", bold=False):
        key = (string, size, color, bold)
        image = self.text_cache.get(key)
        if image is None:
            if len(self.text_cache) > 500:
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
            items = [("play", "ИГРАТЬ", 380), ("quit", "ВЫХОД", 448)]
        elif self.state == "pause":
            items = [("resume", "ПРОДОЛЖИТЬ", 350), ("menu", "В ГЛАВНОЕ МЕНЮ", 418), ("quit", "ВЫХОД", 486)]
        elif self.state == "gameover":
            items = [("play", "ЕЩЁ РАЗ", 480), ("menu", "В ГЛАВНОЕ МЕНЮ", 548)]
        else:
            items = []
        return [(action, label, pygame.Rect(W // 2 - 170, y, 340, 54)) for action, label, y in items]

    def card_rects(self):
        return [pygame.Rect(W // 2 - 480 + i * 330, 230, 300, 300) for i in range(len(self.choices))]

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
            elif code == SC_SHIFT and self.state == "play":
                self.world.boost()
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
        self.camera.x = clamp(self.camera.x, -80, WORLD_W - W + 80)
        self.camera.y = clamp(self.camera.y, -80, WORLD_H - H + 80)

    # ---------- отрисовка мира
    def draw_background(self, cam):
        surf = self.canvas
        surf.fill(BG)
        for x, y, color, radius in self.nebulae:
            px = (x - cam.x * 0.08) % (W + 600) - 300
            py = (y - cam.y * 0.08) % (H + 600) - 300
            surf.blit(glow_sprite(color, radius), (int(px) - radius, int(py) - radius),
                      special_flags=pygame.BLEND_ADD)
        for x, y, factor, size, color in self.stars:
            px = int((x - cam.x * factor) % W)
            py = int((y - cam.y * factor) % H)
            surf.fill(color, (px, py, size, size))

    def draw_arena(self, cam):
        surf = self.canvas
        grid = (16, 20, 44)
        x = int(-cam.x % 200)
        while x < W:
            pygame.draw.line(surf, grid, (x, max(0, -cam.y)), (x, min(H, WORLD_H - cam.y)), 1)
            x += 200
        y = int(-cam.y % 200)
        while y < H:
            pygame.draw.line(surf, grid, (max(0, -cam.x), y), (min(W, WORLD_W - cam.x), y), 1)
            y += 200
        rect = pygame.Rect(int(-cam.x), int(-cam.y), WORLD_W, WORLD_H)
        pygame.draw.rect(surf, (45, 20, 80), rect, 9)
        pygame.draw.rect(surf, PURPLE, rect, 2)
        self.draw_well(cam)

    def draw_well(self, cam):
        """Ядро гравитационного колодца: концентрические кольца + искажение решётки."""
        surf = self.canvas
        world = self.world
        center = world.well_pos - cam
        if not (-400 < center.x < W + 400 and -400 < center.y < H + 400):
            return
        r = world.well_radius
        # Вихревые дуги вокруг ядра.
        for i in range(3):
            phase = world.well_pulse * (0.6 + 0.25 * i) + i * TAU / 3
            arc = [center + from_angle(phase + j * TAU / 40, r + 26 + i * 26) for j in range(41)]
            pygame.draw.lines(surf, scale_color(PURPLE, 0.10 + 0.05 * i), False, arc, 1)
        # Аккреционное сияние.
        pulse = 0.5 + 0.5 * math.sin(world.well_pulse * 2.4)
        glow(surf, center, PURPLE, r * 1.5, 0.35 + 0.25 * pulse)
        glow(surf, center, MAGENTA, r * 0.75, 0.55)
        pygame.draw.circle(surf, scale_color(PURPLE, 0.35), center, int(r), 2)
        pygame.draw.circle(surf, scale_color(PURPLE, 0.14), center, int(r + 12), 1)
        # Горизонт событий.
        pygame.draw.circle(surf, (10, 4, 20), center, int(r * 0.62))
        pygame.draw.circle(surf, scale_color(MAGENTA, 0.8), center, int(r * 0.62), 2)
        pygame.draw.circle(surf, WHITE, center, max(2, int(4 + 2 * pulse)))
        # Приливные «спицы», тянущие к центру.
        for i in range(7):
            a = world.well_pulse * 0.9 + i * TAU / 7
            start = center + from_angle(a, r * 1.45)
            end = center + from_angle(a, r * 0.7)
            pygame.draw.line(surf, scale_color(PURPLE, 0.16), start, end, 1)

    def draw_world(self):
        world = self.world
        surf = self.canvas
        shake = world.shake ** 2 * 22 if self.state in ("play", "gameover") else 0
        cam = self.camera + V(random.uniform(-shake, shake), random.uniform(-shake, shake))
        self.draw_background(cam)
        self.draw_arena(cam)

        def on_screen(pos, margin=60):
            return -margin < pos.x - cam.x < W + margin and -margin < pos.y - cam.y < H + margin

        for ast in world.asteroids:
            count = len(ast.trail)
            for i, point in enumerate(ast.trail):
                if on_screen(point):
                    k = (i + 1) / count
                    glow(surf, point - cam, ast.color, ast.radius * k, k * 0.45)
            # Плазма-паутина за брошенным камнем.
            if len(ast.web) > 1:
                points = [p - cam for p, _life in ast.web]
                pygame.draw.lines(surf, scale_color(ORANGE, 0.25), False, points, 6)
                pygame.draw.lines(surf, ORANGE, False, points, 2)
            # Кольцо гравитационного колодца апгрейда.
            if ast.well > 0 and not ast.held:
                k = clamp(ast.well / World.WELL_TIME, 0, 1)
                center = ast.pos - cam
                radius = int(World.WELL_RADIUS * (0.35 + 0.65 * (1 - k)))
                pygame.draw.circle(surf, scale_color(PURPLE, 0.15 + 0.3 * k), center, radius, 2)
                for i in range(5):
                    a = world.time * 3 + i * TAU / 5
                    pygame.draw.line(surf, scale_color(PURPLE, 0.25 + 0.4 * k),
                                     center + from_angle(a, radius * 0.55), center + from_angle(a, radius), 1)

        player = world.player
        if not world.game_over:
            count = len(player.trail)
            for i, point in enumerate(player.trail):
                k = (i + 1) / count
                glow(surf, point - cam, CYAN, 3 + 10 * k, k * 0.6)

        for mine in world.mines:
            if not on_screen(mine.pos):
                continue
            center = mine.pos - cam
            glow(surf, center, ORANGE, 22, 0.5 + 0.3 * math.sin(world.time * 6 + mine.spin))
            points = [center + from_angle(mine.angle + i * TAU / 4, mine.radius) for i in range(4)]
            pygame.draw.polygon(surf, (40, 18, 6), points)
            neon_poly(surf, ORANGE, points)
            pygame.draw.circle(surf, YELLOW, center, 4)
            if mine.cooldown < 0.5:
                pygame.draw.circle(surf, scale_color(RED, 0.5 + 0.5 * math.sin(world.time * 18)), center,
                                   int(mine.radius + 6), 1)

        for part in world.particles:
            if on_screen(part.pos):
                k = part.life / part.max_life
                glow(surf, part.pos - cam, part.color, part.size * (0.5 + k), k)

        self.draw_beam(cam)

        for ast in world.asteroids:
            if not on_screen(ast.pos):
                continue
            center = ast.pos - cam
            points = [center + from_angle(ast.angle + a, r) for a, r in ast.shape]
            color = WHITE if ast.held else ast.color
            if ast.kind == "volatile":
                pulse = 0.55 + 0.45 * math.sin(world.time * 8 + ast.radius + ast.shape[0][1])
                glow(surf, center, ORANGE, ast.radius * 2.0, 0.35 + 0.4 * pulse)
                pygame.draw.circle(surf, scale_color(YELLOW, 0.5 + 0.5 * pulse), center, 6)
            else:
                glow(surf, center, ast.color, ast.radius * 1.6, 0.6 if ast.thrown > 0 else 0.25)
            pygame.draw.polygon(surf, scale_color(ast.color, 0.13), points)
            neon_poly(surf, color, points)
            if ast.kind == "medium":
                inner = [center + from_angle(ast.angle + a, r * 0.5) for a, r in ast.shape]
                pygame.draw.polygon(surf, scale_color(color, 0.55), inner, 1)

        for enemy in world.enemies:
            self.draw_enemy(enemy, cam)

        for b in world.bullets:
            glow(surf, b.pos - cam, YELLOW, 10)
            neon_line(surf, YELLOW, b.pos - cam, b.pos - b.vel * 0.014 - cam, 2)

        if not world.game_over:
            self.draw_player(cam)

        for points, life in world.arcs:
            moved = [p - cam for p in points]
            color = MAGENTA if len(moved) == 2 else (150, 200, 255)
            pygame.draw.lines(surf, scale_color(color, 0.4), False, moved, 9)
            pygame.draw.lines(surf, color, False, moved, 4)
            pygame.draw.lines(surf, WHITE, False, moved, 1)

        for ring in world.rings:
            k = ring.life / ring.max_life
            radius = max(3, int(ring.radius * (1 - k * k)))
            center = ring.pos - cam
            pygame.draw.circle(surf, scale_color(ring.color, k * 0.4), center, radius, 10)
            pygame.draw.circle(surf, scale_color(ring.color, k), center, radius, 3)

        for pos, string, color, life in world.texts:
            self.text(string, 20, color, pos - cam, bold=True)

        if world.slow_active:
            pygame.draw.rect(surf, scale_color(PURPLE, 0.7), (0, 0, W, H), 5)
        return cam

    def draw_beam(self, cam):
        world = self.world
        if not world.beam_on or self.state != "play":
            return
        surf = self.canvas
        player = world.player
        start = player.pos - cam
        direction = safe_norm(world.aim - player.pos)
        if world.held is not None:
            end = world.held.pos - cam
            length = start.distance_to(end)
        else:
            length = world.beam_limit(player.pos, direction, world.beam_range)
            end = start + direction * length
        pygame.draw.circle(surf, (24, 50, 78), start, int(length), 1)
        for offset, color in ((16, scale_color(CYAN, 0.5)), (7, CYAN)):
            pygame.draw.lines(surf, color, False, lightning_points(start, end, offset), 2)
        glow(surf, end, CYAN, 20, 0.8)

    def draw_player(self, cam):
        world = self.world
        surf = self.canvas
        p = world.player
        center = p.pos - cam
        # Корабль кренится против ускорения - читается, когда тяга «сопротивляется» физике.
        lean = 0.0
        if p.accel.length() > 20:
            lean = clamp(p.accel.rotate(-math.degrees(p.angle)).y / 1800.0, -0.3, 0.3)
        glow(surf, center, CYAN, 38, 0.55)
        blink = p.invuln > 0 and p.dash_time <= 0 and int(p.invuln * 14) % 2 == 0
        if not blink:
            angle = p.angle + lean
            points = [center + from_angle(angle, 21), center + from_angle(angle + 2.45, 17),
                      center + from_angle(angle + math.pi, 7), center + from_angle(angle - 2.45, 17)]
            pygame.draw.polygon(surf, (10, 45, 60), points)
            neon_poly(surf, CYAN, points)
            # Сопло: цвет топлива от синего к красному, когда бак пустеет.
            if p.fuel > 0 and p.thrust.length_squared() > 0:
                fuel_k = p.fuel / Player.FUEL_MAX
                flame = center + from_angle(angle + math.pi, 12)
                color = scale_color(ORANGE, 0.4 + 0.6 * (1 - fuel_k))
                glow(surf, flame, color, 14 + 10 * (1 - fuel_k), 0.9)
        if p.shield > 1:
            strength = 0.25 + 0.55 * p.shield / p.max_shield
            color = CYAN if p.overload_time > 0 else BLUE
            pygame.draw.circle(surf, scale_color(color, strength), center, 25, 2)
        if p.hit_flash > 0:
            pygame.draw.circle(surf, scale_color(RED, p.hit_flash * 3), center, 31, 2)
        if p.dash_time > 0:
            pygame.draw.circle(surf, WHITE, center, 29, 2)
        if world.upgrades["turret"] > 0:
            drones = [world.turret_pos()]
            if world.upgrades["drone"] > 0:
                drones.append(world.turret_pos2())
            for pos, spin in zip(drones, (world.turret_angle, world.turret_alt)):
                ppos = pos - cam
                glow(surf, ppos, YELLOW, 14, 0.8)
                neon_poly(surf, YELLOW, [ppos + from_angle(spin * 2 + i * TAU / 3, 7) for i in range(3)], 1)

    def draw_enemy(self, enemy, cam):
        surf = self.canvas
        center = enemy.pos - cam
        # Луч прицеливания рисуется, даже если сам снайпер за экраном.
        if enemy.kind == "sniper" and enemy.aim_time > 0:
            start = enemy.pos + from_angle(enemy.aim_angle, enemy.radius)
            end, _ = self.world.beam_end(start, enemy.aim_angle)
            locked = enemy.aim_time <= World.AIM_LOCK
            if locked:
                flicker = 1.0 if int(enemy.aim_time * 30) % 2 else 0.55
                neon_line(surf, scale_color(RED, flicker), start - cam, end - cam, 3)
            else:
                k = 1 - enemy.aim_time / World.AIM_DURATION
                pygame.draw.line(surf, scale_color(MAGENTA, 0.3 + 0.5 * k), start - cam, end - cam, 1)
        if not (-80 < center.x < W + 80 and -80 < center.y < H + 80):
            return
        if enemy.warp > 0:
            k = max(0.0, enemy.warp / 1.1)
            radius = int(enemy.radius + 50 * k)
            pygame.draw.circle(surf, scale_color(enemy.color, 1 - k * 0.7), center, radius, 2)
            glow(surf, center, enemy.color, enemy.radius * 2, 1 - k)
            return
        color = WHITE if enemy.flash > 0 else enemy.color
        a, r = enemy.angle, enemy.radius
        glow(surf, center, enemy.color, r * 2.1, 0.4)
        if enemy.kind == "interceptor":
            points = [center + from_angle(a, r * 1.45), center + from_angle(a + 2.5, r * 1.1),
                      center + from_angle(a + math.pi, r * 0.25), center + from_angle(a - 2.5, r * 1.1)]
        elif enemy.kind == "sniper":
            points = [center + from_angle(a, r * 1.5), center + from_angle(a + math.pi / 2, r * 0.75),
                      center + from_angle(a + math.pi, r), center + from_angle(a - math.pi / 2, r * 0.75)]
        elif enemy.kind == "kamikaze":
            # Стрела с раскалённым соплом: когда заряжена - пульсирует.
            points = [center + from_angle(a, r * 1.7), center + from_angle(a + 2.3, r * 0.7),
                      center + from_angle(a + math.pi, r * 0.35), center + from_angle(a - 2.3, r * 0.7)]
            if enemy.charge > 0:
                k = 0.5 + 0.5 * math.sin(world.time * 22)
                glow(surf, center - from_angle(a, r), ORANGE, r * 2.6, 0.6 + 0.4 * k)
                pygame.draw.circle(surf, scale_color(RED, 0.5 + 0.5 * k), center, int(r + 5), 2)
        else:
            points = [center + from_angle(a + i * TAU / 6, r * 0.85) for i in range(6)]
        pygame.draw.polygon(surf, scale_color(enemy.color, 0.18), points)
        neon_poly(surf, color, points)
        pygame.draw.circle(surf, color, center, 4)
        if enemy.kind == "shielder":
            arc = [center + from_angle(a - World.SHIELD_ARC + World.SHIELD_ARC * 2 * i / 12, r + 10)
                   for i in range(13)]
            pygame.draw.lines(surf, (30, 90, 120), False, arc, 11)
            pygame.draw.lines(surf, CYAN, False, arc, 4)
        if enemy.hp < enemy.max_hp:
            width = r * 2
            surf.fill((60, 20, 30), (int(center.x - r), int(center.y - r - 18), width, 4))
            surf.fill(enemy.color, (int(center.x - r), int(center.y - r - 18),
                                    max(0, int(width * enemy.hp / enemy.max_hp)), 4))

    # ---------- интерфейс
    def bar(self, x, y, width, height, ratio, color, label=""):
        surf = self.canvas
        surf.fill((18, 22, 42), (x, y, width, height))
        fill = int(width * clamp(ratio, 0, 1))
        if fill > 0:
            surf.fill(scale_color(color, 0.75), (x, y, fill, height))
            surf.fill(color, (x, y, fill, 3))
        pygame.draw.rect(surf, scale_color(color, 0.6), (x, y, width, height), 1)
        if label:
            self.text(label, 14, WHITE, (x + width / 2, y + height / 2), bold=True)

    def draw_hud(self, cam):
        world = self.world
        p = world.player
        surf = self.canvas
        self.bar(20, 20, 260, 20, p.hp / p.max_hp, RED, "КОРПУС %d / %d" % (math.ceil(p.hp), p.max_hp))
        self.bar(20, 46, 260, 20, p.shield / p.max_shield, BLUE, "ЩИТ %d / %d" % (p.shield, p.max_shield))
        ready = p.dash_cooldown <= 0
        self.bar(20, 72, 260, 14, 1 - p.dash_cooldown / p.dash_max_cooldown, CYAN if ready else GREY,
                 "РЫВОК ГОТОВ" if ready else "")
        # Топливо: от него зависит непрерывная тяга и двойной прыжок.
        self.bar(20, 92, 260, 10, p.fuel / Player.FUEL_MAX, BLUE if p.fuel > 30 else ORANGE)
        self.text("ТОПЛИВО  SHIFT", 11, GREY, (286, 97), "midleft")
        if world.upgrades["slowmo"]:
            self.bar(20, 108, 260, 10, world.slow_energy, PURPLE)
        self.text("ВОЛНА %d" % world.wave, 30, WHITE, (W / 2, 28), bold=True)
        left = len(world.enemies) + len(world.spawn_queue)
        self.text("врагов осталось: %d" % left, 17, GREY, (W / 2, 58))
        self.text("%d" % world.score, 34, YELLOW, (W - 22, 12), "topright", True)
        self.text("рекорд %d" % max(self.record["score"], world.score), 17, GREY, (W - 22, 56), "topright")
        if world.combo > 0:
            self.text("КОМБО x%.1f" % world.multiplier, 26, ORANGE, (W - 22, 82), "topright", True)
            self.bar(W - 172, 118, 150, 5, world.combo_timer / 3.5, ORANGE)
        y = H - 28
        for key, level in world.upgrades.items():
            if level > 0 and key != "repair":
                self.text("%s %d" % (UPGRADES[key][0], level), 15, UPGRADES[key][2], (20, y), "midleft", True)
                y -= 21

        # Стрелки на врагов за пределами экрана.
        center = V(W / 2, H / 2)
        for enemy in world.enemies:
            pos = enemy.pos - cam
            if 0 <= pos.x <= W and 0 <= pos.y <= H:
                continue
            direction = safe_norm(pos - center)
            scale = min((W / 2 - 24) / max(abs(direction.x), 1e-6), (H / 2 - 24) / max(abs(direction.y), 1e-6))
            tip = center + direction * scale
            angle = math.atan2(direction.y, direction.x)
            pygame.draw.polygon(surf, enemy.color, [tip + from_angle(angle, 11), tip + from_angle(angle + 2.5, 10),
                                                    tip + from_angle(angle - 2.5, 10)])

        if world.wave_banner > 0:
            k = min(1.0, world.wave_banner)
            self.text("ВОЛНА %d" % world.wave, 64, scale_color(CYAN, 0.25 + 0.75 * k), (W / 2, 180), bold=True)
            if world.wave == 1:
                self.text("Зажми ЛКМ на астероиде, раскрути мышью и отпусти", 22, WHITE, (W / 2, 238))
            elif world.wave == 2:
                self.text("Чёрная дыра в центре: бросай по дуге, она искривит полёт", 22, PURPLE, (W / 2, 238))
            elif world.wave == 3:
                self.text("Щитоносцы: бей с фланга или тяжёлым астероидом", 22, YELLOW, (W / 2, 238))
            elif world.wave == 4:
                self.text("Камикадзе: уходи рывком, когда они загораются", 22, ORANGE, (W / 2, 238))

    def draw_minimap(self, x0=None, y0=None):
        """Мини-карта: колодец, враги, мины и игрок одним взглядом."""
        world = self.world
        w, h = 210, int(210 * WORLD_H / WORLD_W)
        if x0 is None or y0 is None:
            x0, y0 = W - w - 20, H - h - 20
        sx, sy = w / WORLD_W, h / WORLD_H
        surf = self.canvas
        backdrop = pygame.Surface((w, h), pygame.SRCALPHA)
        backdrop.fill((6, 8, 20, 170))
        surf.blit(backdrop, (x0, y0))
        pygame.draw.rect(surf, (60, 70, 120), (x0, y0, w, h), 1)

        def project(pos):
            return (int(x0 + pos.x * sx), int(y0 + pos.y * sy))

        pygame.draw.circle(surf, scale_color(PURPLE, 0.9), project(world.well_pos),
                           max(3, int(world.well_radius * sx)), 1)
        pygame.draw.circle(surf, (10, 4, 20), project(world.well_pos), max(1, int(world.well_radius * sx * 0.6)))
        for mine in world.mines:
            pygame.draw.circle(surf, ORANGE, project(mine.pos), 2)
        for enemy in world.enemies:
            if enemy.warp > 0:
                continue
            pygame.draw.circle(surf, enemy.color, project(enemy.pos), 2)
        for ast in world.asteroids:
            surf.fill(scale_color(ast.color, 0.55), (*project(ast.pos), 1, 1))
        px, py = project(world.player.pos)
        pygame.draw.circle(surf, WHITE, (px, py), 3)
        pygame.draw.circle(surf, CYAN, (px, py), 5, 1)

    def draw_crosshair(self):
        m = self.mouse
        color = CYAN if self.lmb else WHITE
        pygame.draw.circle(self.canvas, color, m, 9, 1)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            pygame.draw.line(self.canvas, color, (m.x + dx * 6, m.y + dy * 6), (m.x + dx * 15, m.y + dy * 15), 2)

    def darken(self, alpha):
        self.dim.set_alpha(alpha)
        self.canvas.blit(self.dim, (0, 0))

    def draw_buttons(self):
        for _action, label, rect in self.menu_buttons():
            hover = rect.collidepoint(self.mouse)
            self.canvas.fill((22, 45, 70) if hover else (12, 16, 34), rect)
            pygame.draw.rect(self.canvas, CYAN if hover else (70, 90, 140), rect, 2)
            self.text(label, 24, WHITE if hover else (180, 200, 230), rect.center, bold=True)

    def title(self, string, size, color, y):
        for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3)):
            self.text(string, size, scale_color(color, 0.3), (W / 2 + dx, y + dy), bold=True)
        self.text(string, size, color, (W / 2, y), bold=True)

    def draw_menu(self):
        t = self.menu_time
        cam = V(t * 40, math.sin(t * 0.2) * 120)
        self.draw_background(cam)
        # Гравитационная воронка в углу: маленькая демонстрация физики.
        well = V(W - 170, H - 210)
        for i in range(4):
            r = 30 + i * 22
            arc = [well + from_angle(t * (1.4 - 0.2 * i) + j * TAU / 44, r) for j in range(45)]
            pygame.draw.lines(self.canvas, scale_color(PURPLE, 0.34 - 0.06 * i), False, arc, 1)
        glow(self.canvas, well, PURPLE, 60, 0.5)
        pygame.draw.circle(self.canvas, (10, 4, 20), well, 16)
        pygame.draw.circle(self.canvas, MAGENTA, well, 16, 2)
        for i in range(3):
            a = t * 1.8 + i * TAU / 3
            pos = well + from_angle(a, 62 + 14 * math.sin(t * 1.5 + i))
            glow(self.canvas, pos, (CYAN, PURPLE, ORANGE)[i], 12, 0.9)
        center = V(W / 2, 165)
        for i in range(3):
            pos = center + V(math.cos(t * 1.3 + i * TAU / 3) * 390, math.sin(t * 1.3 + i * TAU / 3) * 95)
            color = (CYAN, PURPLE, ORANGE)[i]
            glow(self.canvas, pos, color, 34, 0.8)
            neon_poly(self.canvas, color, [pos + from_angle(t * 2 + k * TAU / 7, 17 + 4 * (k % 2))
                                           for k in range(7)])
        self.title("VOID SLING", 96, CYAN, 165)
        self.text("гравитационная праща против роя", 22, GREY, (W / 2, 248))
        if self.record["score"] > 0:
            self.text("РЕКОРД: %d  (волна %d)" % (self.record["score"], self.record["wave"]), 24, YELLOW,
                      (W / 2, 325), bold=True)
        self.draw_buttons()
        lines = ("WASD / стрелки: тяга     ЛКМ: гравилуч, отпустить: бросок",
                 "SHIFT: двойной прыжок     ПКМ / Пробел: рывок     ESC: пауза     F11: экран")
        for i, line in enumerate(lines):
            self.text(line, 19, (170, 190, 220), (W / 2, 586 + i * 30))
        self.text("by DedSec801", 17, scale_color(CYAN, 0.7), (W / 2, H - 22), bold=True)

    def draw_upgrade(self):
        self.darken(195)
        self.title("ВОЛНА %d ЗАЧИЩЕНА" % self.world.wave, 48, GREEN, 120)
        self.text("Выбери апгрейд: клик или клавиши 1 / 2 / 3", 21, GREY, (W / 2, 180))
        for i, (key, rect) in enumerate(zip(self.choices, self.card_rects())):
            name, desc, color, max_level = UPGRADES[key]
            hover = rect.collidepoint(self.mouse)
            self.canvas.fill((24, 30, 58) if hover else (11, 14, 32), rect)
            pygame.draw.rect(self.canvas, color if hover else scale_color(color, 0.55), rect, 4 if hover else 2)
            icon = V(rect.centerx, rect.y + 75)
            glow(self.canvas, icon, color, 55, 0.7)
            sides = 3 + list(UPGRADES).index(key)
            neon_poly(self.canvas, color, [icon + from_angle(self.menu_time + k * TAU / sides, 30)
                                           for k in range(sides)])
            self.text(name, 23, color, (rect.centerx, rect.y + 150), bold=True)
            for j, line in enumerate(desc.split("\n")):
                self.text(line, 18, WHITE, (rect.centerx, rect.y + 192 + j * 26))
            if max_level < 99:
                self.text("уровень %d из %d" % (self.world.upgrades[key] + 1, max_level), 15, GREY,
                          (rect.centerx, rect.bottom - 40))
            self.text("[%d]" % (i + 1), 15, GREY, (rect.centerx, rect.bottom - 18))

    def draw(self):
        if self.state == "menu":
            self.draw_menu()
        else:
            cam = self.draw_world()
            if self.state == "play":
                self.draw_hud(cam)
                self.draw_minimap(x0=W - 20 - 210, y0=H - 20 - int(210 * WORLD_H / WORLD_W))
            elif self.state == "pause":
                self.draw_hud(cam)
                self.darken(170)
                self.title("ПАУЗА", 64, CYAN, 240)
                self.draw_buttons()
            elif self.state == "upgrade":
                self.draw_upgrade()
            elif self.state == "gameover":
                self.darken(int(min(1.0, self.state_time) * 180))
                self.title("GAME OVER", 80, RED, 190)
                self.text("Счёт: %d" % self.world.score, 34, WHITE, (W / 2, 290), bold=True)
                self.text("Волна: %d" % self.world.wave, 24, GREY, (W / 2, 335))
                if self.new_record:
                    self.text("НОВЫЙ РЕКОРД!", 32, YELLOW, (W / 2, 400), bold=True)
                else:
                    self.text("Рекорд: %d" % self.record["score"], 24, YELLOW, (W / 2, 400))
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
