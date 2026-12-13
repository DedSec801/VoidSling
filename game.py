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
W, H = 1280, 720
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
SC_CHOICE = {30: 0, 31: 1, 32: 2, 89: 0, 90: 1, 91: 2}

ASTEROID_TYPES = {
    # радиус, масса, прочность, цвет
    "small": (16, 1.0, 20, (120, 190, 255)),
    "medium": (31, 3.2, 90, (170, 130, 255)),
    "volatile": (22, 1.6, 15, (255, 150, 40)),
}

UPGRADES = {
    "range": ("ДАЛЬНИЙ ЛУЧ", "+25% к дальности\nгравитационного луча", CYAN, 4),
    "chain": ("ЦЕПНАЯ МОЛНИЯ", "Удар брошенным камнем\nбьёт молнией соседей", BLUE, 3),
    "nova": ("РАЗРЫВНАЯ ВОЛНА", "При отпускании камня\nрасходится ударная волна", MAGENTA, 3),
    "shield": ("ЩИТ", "Полное восстановление\nи +25 к максимуму щита", GREEN, 99),
    "turret": ("АВТО-ТУРЕЛЬ", "Дрон стреляет по\nближайшему врагу", YELLOW, 3),
    "slowmo": ("ХРОНОЗАХВАТ", "Захват камня замедляет\nвремя вокруг", PURPLE, 3),
    "repair": ("РЕМОНТ КОРПУСА", "Полное восстановление\nпрочности корпуса", RED, 99),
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
        self.thrust = V(0, 0)
        self.trail = []


class Asteroid:
    def __init__(self, pos, kind, vel=None):
        radius, mass, hp, color = ASTEROID_TYPES[kind]
        self.kind = kind
        self.pos = V(pos)
        self.vel = V(vel) if vel is not None else from_angle(random.uniform(0, TAU), random.uniform(15, 60))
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


class Enemy:
    STATS = {
        # радиус, здоровье, очки, цвет
        "interceptor": (16, 30, 100, RED),
        "sniper": (18, 40, 175, MAGENTA),
        "shielder": (27, 90, 300, YELLOW),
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

    def __init__(self, sound):
        self.sound = sound
        self.player = Player()
        self.asteroids = []
        self.enemies = []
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
        for _ in range(26):
            self.spawn_asteroid(min_distance=200)
        self.next_wave()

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
        random.shuffle(queue)
        self.spawn_queue = queue
        self.spawn_timer = 0.8
        self.clear_timer = 0.0
        self.wave_cleared = False
        self.wave_banner = 2.2

    def random_point(self, min_distance):
        point = V(WORLD_W / 2, WORLD_H / 2)
        for _ in range(40):
            point = V(random.uniform(60, WORLD_W - 60), random.uniform(60, WORLD_H - 60))
            if point.distance_to(self.player.pos) >= min_distance:
                break
        return point

    def spawn_asteroid(self, min_distance=650):
        roll = random.random()
        kind = "small" if roll < 0.5 else ("medium" if roll < 0.8 else "volatile")
        self.asteroids.append(Asteroid(self.random_point(min_distance), kind))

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
        pool = [k for k in UPGRADES if k != "repair" and self.upgrades[k] < UPGRADES[k][3]]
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
        player.hp = min(player.max_hp, player.hp + 15)
        player.invuln = 1.5
        self.bullets = []
        self.sound.play("upgrade", 0)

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
        absorbed = min(player.shield, damage)
        player.shield -= absorbed
        player.hp -= damage - absorbed
        player.shield_delay = 5.0
        player.invuln = 0.7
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
        arm = ast.pos - player.pos
        if arm.length_squared() > 1:
            omega = arm.cross(ast.vel - player.vel) / arm.length_squared()
            ast.spin = clamp(omega * 1.5, -14, 14)
        ast.thrown = 2.4
        ast.hit_cooldown = {}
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
        player.vel = direction * 980
        player.dash_time = 0.22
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

        wdt = dt * scale
        self.update_player(dt, move)
        if self.held is not None:
            self.update_held(dt)
        self.update_asteroids(wdt, dt)
        self.update_enemies(wdt)
        self.update_bullets(dt, wdt)
        if not self.game_over:
            self.update_turret(dt)
            self.update_spawning(wdt)
        self.update_effects(dt)

        self.asteroids = [a for a in self.asteroids if not a.dead]
        self.enemies = [e for e in self.enemies if not e.dead]
        self.bullets = [b for b in self.bullets if not b.dead]

    def update_player(self, dt, move):
        p = self.player
        p.invuln = max(0.0, p.invuln - dt)
        p.dash_cooldown = max(0.0, p.dash_cooldown - dt)
        p.shield_delay = max(0.0, p.shield_delay - dt)
        if p.shield_delay <= 0 and not self.game_over:
            p.shield = min(p.max_shield, p.shield + 6 * dt)
        if self.game_over:
            p.thrust = V(0, 0)
            return
        p.thrust = safe_norm(move) if move.length_squared() > 0 else V(0, 0)
        if p.dash_time > 0:
            p.dash_time -= dt
            self.particles.append(Particle(p.pos, (0, 0), 0.25, CYAN, 15))
        else:
            p.vel += p.thrust * 760 * dt
            p.vel *= math.exp(-1.15 * dt)
            if p.vel.length() > 460:
                p.vel *= math.exp(-4.0 * dt)
        p.pos += p.vel * dt
        for axis, limit in ((0, WORLD_W), (1, WORLD_H)):
            if p.pos[axis] < p.RADIUS:
                p.pos[axis] = p.RADIUS
                p.vel[axis] = abs(p.vel[axis]) * 0.5
            elif p.pos[axis] > limit - p.RADIUS:
                p.pos[axis] = limit - p.RADIUS
                p.vel[axis] = -abs(p.vel[axis]) * 0.5
        look = self.aim - p.pos
        if look.length_squared() > 4:
            p.angle = math.atan2(look.y, look.x)
        if p.thrust.length_squared() > 0:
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
            ast.pos += ast.vel * step
            ast.angle += ast.spin * step
            if ast.thrown > 0:
                ast.thrown -= step
            elif not ast.held:
                speed = ast.vel.length()
                if speed > 70:
                    ast.vel *= math.exp(-1.1 * step)
            for key in list(ast.hit_cooldown):
                ast.hit_cooldown[key] -= step
                if ast.hit_cooldown[key] <= 0:
                    del ast.hit_cooldown[key]
            for axis, limit in ((0, WORLD_W), (1, WORLD_H)):
                low, high = ast.radius, limit - ast.radius
                if ast.pos[axis] < low or ast.pos[axis] > high:
                    impact = abs(ast.vel[axis])
                    ast.pos[axis] = clamp(ast.pos[axis], low, high)
                    ast.vel[axis] *= -0.7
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
            self.asteroid_vs_enemies(ast)
            if not ast.dead:
                self.asteroid_vs_player(ast)
        self.asteroid_collisions()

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
                damage = (speed - 150) * 0.065 * math.sqrt(ast.mass)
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
                inv_a, inv_b = 1 / a.mass, 1 / b.mass
                overlap = (reach - dist) / (inv_a + inv_b)
                a.pos -= normal * overlap * inv_a
                b.pos += normal * overlap * inv_b
                closing = (a.vel - b.vel).dot(normal)
                if closing <= 0:
                    continue
                impulse = 1.75 * closing / (inv_a + inv_b)
                a.vel -= normal * impulse * inv_a
                b.vel += normal * impulse * inv_b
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
            elif enemy.kind == "interceptor":
                lead = p.pos + p.vel * min(0.7, distance / 600)
                wanted = safe_norm(lead - enemy.pos) * 335 * enemy.speed_mult
                enemy.vel += (wanted - enemy.vel) * min(1.0, 2.1 * dt)
                if enemy.vel.length_squared() > 100:
                    enemy.angle = math.atan2(enemy.vel.y, enemy.vel.x)
            elif enemy.kind == "sniper":
                self.update_sniper(enemy, dt, direction, distance, facing)
            else:
                turn = 1.35 * dt
                enemy.angle += clamp(angle_diff(facing, enemy.angle), -turn, turn)
                wanted = direction * 105 * enemy.speed_mult
                enemy.vel += (wanted - enemy.vel) * min(1.0, 1.6 * dt)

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

            reach = enemy.radius + p.RADIUS
            if not self.game_over and enemy.pos.distance_squared_to(p.pos) < reach * reach:
                damage = {"interceptor": 18, "sniper": 10, "shielder": 24}[enemy.kind]
                if self.hurt_player(damage, enemy.pos):
                    enemy.vel = safe_norm(enemy.pos - p.pos) * 340
                    enemy.stun = 0.7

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
        """Конец луча снайпера: астероиды его перекрывают."""
        end = start + from_angle(angle, length)
        nearest, blocker = length, None
        for ast in self.asteroids:
            if ast.dead:
                continue
            along = segment_hit(start, end, ast.pos, ast.radius)
            if along is not None and along < nearest:
                nearest, blocker = along, ast
        return start + from_angle(angle, nearest), blocker

    def sniper_fire(self, enemy):
        start = enemy.pos + from_angle(enemy.aim_angle, enemy.radius)
        end, blocker = self.beam_end(start, enemy.aim_angle)
        self.arcs.append([[start, end], 0.18])
        self.burst(end, MAGENTA, 12, 260, 0.4, 6)
        self.sound.play("laser")
        if blocker is not None:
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

    def turret_pos(self):
        return self.player.pos + from_angle(self.turret_angle, 38)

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
        targets = [e for e in self.enemies if not e.dead and e.warp <= 0 and e.pos.distance_to(pos) < 460
                   and not self.shield_blocks(e, pos)]
        if not targets:
            return
        target = min(targets, key=lambda e: e.pos.distance_squared_to(pos))
        lead = target.pos + target.vel * (pos.distance_to(target.pos) / 900)
        self.bullets.append(Bullet(pos, safe_norm(lead - pos) * 900, 7 + 3 * level))
        self.turret_timer = 0.95 / (1 + 0.35 * (level - 1))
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
            text[0].y -= 38 * dt
            text[3] -= dt
        self.texts = [t for t in self.texts if t[3] > 0]
        if self.combo_timer > 0:
            self.combo_timer -= dt
            if self.combo_timer <= 0:
                self.combo = 0
        self.shake = max(0.0, self.shake - 1.6 * dt)
        self.wave_banner = max(0.0, self.wave_banner - dt)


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

        player = world.player
        if not world.game_over:
            count = len(player.trail)
            for i, point in enumerate(player.trail):
                k = (i + 1) / count
                glow(surf, point - cam, CYAN, 3 + 10 * k, k * 0.6)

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
        if world.held is not None:
            end = world.held.pos - cam
        else:
            end = start + safe_norm(world.aim - player.pos) * world.beam_range
        pygame.draw.circle(surf, (24, 50, 78), start, int(world.beam_range), 1)
        for offset, color in ((16, scale_color(CYAN, 0.5)), (7, CYAN)):
            pygame.draw.lines(surf, color, False, lightning_points(start, end, offset), 2)
        glow(surf, end, CYAN, 20, 0.8)

    def draw_player(self, cam):
        world = self.world
        surf = self.canvas
        p = world.player
        center = p.pos - cam
        glow(surf, center, CYAN, 38, 0.55)
        blink = p.invuln > 0 and p.dash_time <= 0 and int(p.invuln * 14) % 2 == 0
        if not blink:
            points = [center + from_angle(p.angle, 21), center + from_angle(p.angle + 2.45, 17),
                      center + from_angle(p.angle + math.pi, 7), center + from_angle(p.angle - 2.45, 17)]
            pygame.draw.polygon(surf, (10, 45, 60), points)
            neon_poly(surf, CYAN, points)
        if p.shield > 1:
            strength = 0.25 + 0.55 * p.shield / p.max_shield
            pygame.draw.circle(surf, scale_color(BLUE, strength), center, 25, 2)
        if p.dash_time > 0:
            pygame.draw.circle(surf, WHITE, center, 29, 2)
        if world.upgrades["turret"] > 0:
            pos = world.turret_pos() - cam
            glow(surf, pos, YELLOW, 14, 0.8)
            neon_poly(surf, YELLOW, [pos + from_angle(world.turret_angle * 2 + i * TAU / 3, 7)
                                     for i in range(3)], 1)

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
        if world.upgrades["slowmo"]:
            self.bar(20, 92, 260, 10, world.slow_energy, PURPLE)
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
            elif world.wave == 3:
                self.text("Щитоносцы: бей с фланга или тяжёлым астероидом", 22, YELLOW, (W / 2, 238))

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
                 "ПКМ / Пробел: рывок     ESC: пауза     F11: полный экран")
        for i, line in enumerate(lines):
            self.text(line, 19, (170, 190, 220), (W / 2, 590 + i * 30))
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
