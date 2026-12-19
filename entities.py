# -*- coding: utf-8 -*-
"""Игровые сущности VOID SLING: Player, Asteroid, Mine, Enemy, MiniBoss, Boss, Bullet, Shard, Particle, Ring, Ghost, Debris."""

import math
import random

from config import (
    ASTEROID_TYPES,
    CRIMSON,
    CYAN,
    ELITE_MODS,
    GOLD,
    GREEN,
    MAGENTA,
    ORANGE,
    PURPLE,
    RED,
    STEEL,
    TAU,
    V,
    VIOLET,
    WORLD_H,
    WORLD_W,
    YELLOW,
)
from utils import clamp, from_angle


class Debris:
    """Отлетающие металлические обломки брони при взрывах и смене фаз босса."""
    __slots__ = ("pos", "vel", "angle", "spin", "life", "max_life", "color", "pts")

    def __init__(self, pos, vel, color, size=9.0, life=1.1):
        self.pos = V(pos)
        self.vel = V(vel)
        self.angle = random.uniform(0, TAU)
        self.spin = random.uniform(-9.0, 9.0)
        self.life = float(life)
        self.max_life = max(1e-4, float(life))
        self.color = color
        n = random.randint(4, 5)
        self.pts = [
            (
                math.cos(i * TAU / n + random.uniform(-0.3, 0.3)) * size * random.uniform(0.55, 1.15),
                math.sin(i * TAU / n + random.uniform(-0.3, 0.3)) * size * random.uniform(0.45, 0.95),
            )
            for i in range(n)
        ]


class Particle:
    __slots__ = ("pos", "vel", "life", "max_life", "color", "size", "spark")

    def __init__(self, pos, vel, life, color, size, spark=False):
        self.pos = V(pos)
        self.vel = V(vel)
        self.life = float(life)
        self.max_life = max(1e-4, float(life))
        self.color = color
        self.size = size
        self.spark = spark


class Ring:
    __slots__ = ("pos", "radius", "life", "max_life", "color", "width")

    def __init__(self, pos, radius, color, life=0.35, width=3):
        self.pos = V(pos)
        self.radius = radius
        self.color = color
        self.life = float(life)
        self.max_life = max(1e-4, float(life))
        self.width = width


class Ghost:
    """Силуэт корабля, остающийся во время рывка."""
    __slots__ = ("pos", "angle", "life", "max_life", "color")

    def __init__(self, pos, angle, color=CYAN, life=0.26):
        self.pos = V(pos)
        self.angle = angle
        self.color = color
        self.life = float(life)
        self.max_life = max(1e-4, float(life))


class Shard:
    """Энерго-осколок: выпадает из врагов, притягивается авто-магнитом."""
    __slots__ = ("pos", "vel", "value", "color", "life", "angle", "spin", "magnetized", "dead")

    def __init__(self, pos, value=5, color=GREEN):
        self.pos = V(pos)
        self.vel = from_angle(random.uniform(0, TAU), random.uniform(70, 210))
        self.value = value
        self.color = color
        self.life = random.uniform(6.5, 8.0)
        self.angle = random.uniform(0, TAU)
        self.spin = random.uniform(-4.5, 4.5)
        self.magnetized = False
        self.dead = False


# ---------------------------------------------------------------- игровые сущности
class Player:
    """Хрупкий перехватчик: мало HP/щита, долгий реген, строгий откат рывка и конечная Эгида."""
    RADIUS = 17
    MASS = 2.4
    TURN_RATE = 13.5
    SHIELD_REGEN = 3.5
    SHIELD_DELAY_MAX = 6.5
    BASE_ACCEL = 1520.0
    BASE_MAX_SPEED = 550.0
    BASE_DRAG = 2.35
    BASE_HP = 58.0
    BASE_SHIELD = 28.0
    BASE_DASH_CD = 2.60
    BASE_AEGIS_CD = 13.0
    BASE_AEGIS_TIME = 1.30
    BASE_AEGIS_HP = 45.0

    def __init__(self, hp_mult=1.0):
        self.pos = V(WORLD_W / 2, WORLD_H / 2)
        self.vel = V(0, 0)
        self.input_smooth = V(0, 0)
        self.lean = 0.0
        self.angle = -math.pi / 2
        self.max_hp = max(1, round(self.BASE_HP * hp_mult))
        self.hp = float(self.max_hp)
        self.max_shield = float(self.BASE_SHIELD)
        self.shield = float(self.BASE_SHIELD)
        self.shield_delay = 0.0
        self.invuln = 0.0
        # Рывок (Dash) на Пробел / ПКМ
        self.dash_time = 0.0
        self.dash_cooldown = 0.0
        self.dash_max_cooldown = self.BASE_DASH_CD
        self.dash_dir = V(1, 0)
        # Ограниченный по прочности барьер (Эгида) на Shift / E
        self.aegis_time = 0.0
        self.aegis_max_time = self.BASE_AEGIS_TIME
        self.aegis_hp = 0.0
        self.aegis_max_hp = self.BASE_AEGIS_HP
        self.aegis_cooldown = 0.0
        self.aegis_max_cooldown = self.BASE_AEGIS_CD
        self.thrust = V(0, 0)
        self.trail = []
        self.wing_trails = [[], []]  # инверсионные следы с законцовок крыльев
        self.bank = 0.0              # 3D-крен крыльев при стрейфе (-1..1)
        self.rcs_side = 0.0          # срабатывание маневровых RCS-движков (-1..1)
        self.smoke_timer = 0.0       # дым и искры корпуса при HP < 45%
        self.hit_flash = 0.0
        self.suppressed = 0.0        # подавление гравилуча от Suppressor


class Asteroid:
    def __init__(self, pos, kind, vel=None, variant_id=None):
        if kind not in ASTEROID_TYPES:
            kind = "small"
        radius, mass, hp, color, friction = ASTEROID_TYPES[kind]
        self.kind = kind
        self.heavy = kind == "medium"
        self.variant_id = int(variant_id) % 8 if variant_id is not None else random.randint(0, 7)
        self.pos = V(pos)
        self.prev = V(pos)
        self.vel = V(vel) if vel is not None else from_angle(random.uniform(0, TAU), random.uniform(18, 65))
        self.radius = radius
        self.mass = mass
        self.hp = float(hp)
        self.max_hp = max(1.0, float(hp))
        self.color = color
        self.friction = friction
        self.angle = random.uniform(0, TAU)
        self.spin = random.uniform(-1.2, 1.2)
        # Детерминированная геометрия по (kind, variant_id), чтобы 2x-кэш спрайтов совпадал с хитбоксом
        kind_salt = {"small": 101, "medium": 211, "volatile": 307}.get(kind, 101)
        shape_rng = random.Random(kind_salt * 31 + self.variant_id * 17)
        count = 8 if kind == "small" else 11
        self.shape = [(i * TAU / count, radius * shape_rng.uniform(0.78, 1.14)) for i in range(count)]
        # Предсгенерированные кратеры и трещины на астероидах
        crater_n = 2 if kind == "small" else (4 if self.heavy else 3)
        self.craters = [
            (
                shape_rng.uniform(0, TAU),
                shape_rng.uniform(0.18, 0.54) * radius,
                shape_rng.uniform(0.14, 0.27) * radius,
            )
            for _ in range(crater_n)
        ]
        self.cracks = []
        for _ in range(4):
            a0 = shape_rng.uniform(0, TAU)
            a1 = a0 + shape_rng.uniform(-0.35, 0.35)
            a2 = a1 + shape_rng.uniform(-0.45, 0.45)
            self.cracks.append((
                (a0, radius * 0.84),
                (a1, radius * shape_rng.uniform(0.42, 0.58)),
                (a2, radius * shape_rng.uniform(0.10, 0.28)),
            ))
        self.held = False
        self.thrown = 0.0
        self.thrown_by_player = False
        self.launched = 0.0
        self.dead = False
        self.flash = 0.0
        self.stun = 0.0
        self.warp = 0.0
        self.charge = 0.0
        self.hit_cooldown = {}
        self.trail = []
        self.well = 0.0
        self.web = []
        self.singularity_ready = False
        self.perfect_sling = False
        self.tension_mult = 1.0
        self.grav_boosted = False
        self.ricochets = 0
        self.rail_shot = False


class Mine:
    def __init__(self, pos, wave):
        self.pos = V(pos)
        self.prev = V(pos)
        self.vel = V(0, 0)
        self.radius = 15
        self.mass = 1.6
        self.heavy = False
        self.life = 22.0
        self.cooldown = random.uniform(1.3, 2.2)
        self.spin = random.uniform(-2.2, 2.2)
        self.angle = 0.0
        self.flash = 0.0
        self.stun = 0.0
        self.warp = 0.0
        self.charge = 0.0
        self.wave = wave
        self.held = False
        self.thrown = 0.0
        self.thrown_by_player = False
        self.launched = 0.0
        self.perfect_sling = False
        self.tension_mult = 1.0
        self.grav_boosted = False
        self.hit_cooldown = {}
        self.ricochets = 0
        self.rail_shot = False
        self.well = 0.0
        self.web = []
        self.singularity_ready = False
        self.trail = []
        self.dead = False


class Enemy:
    """6 базовых классов врагов с бронёй, энергощитами и опасным поведением."""
    STATS = {
        # радиус, HP, щит, броня (0..0.55), очки, цвет, энергия, стоимость угрозы
        "interceptor": (18, 78, 22, 0.10, 140, RED, 8, 3),
        "kamikaze":    (16, 62, 18, 0.05, 165, ORANGE, 9, 3),
        "sniper":      (20, 95, 45, 0.15, 220, MAGENTA, 12, 5),
        "shielder":    (30, 175, 65, 0.30, 340, YELLOW, 16, 6),
        "suppressor":  (24, 135, 80, 0.20, 380, VIOLET, 18, 7),
        "gunship":     (33, 210, 75, 0.35, 420, STEEL, 20, 8),
    }

    def __init__(self, pos, kind, wave, diff, elite=False):
        if kind not in self.STATS:
            kind = "interceptor"
        radius, hp, shield, armor, score, color, energy, _threat = self.STATS[kind]
        self.kind = kind
        self.heavy = kind in ("shielder", "suppressor", "gunship")
        self.pos = V(pos)
        self.prev = V(pos)
        self.vel = V(0, 0)
        self.radius = radius
        # Нелинейное скалирование: игрок не может «перерасти» поздние волны.
        w = max(0, wave - 1)
        wave_scale = 1.0 + 0.12 * w + 0.011 * (w * w)
        self.elite = elite
        self.elite_mod = None
        elite_hp_mult = 1.45 if elite else 1.0
        elite_sh_mult = 1.50 if elite else 1.0
        elite_armor = 0.08 if elite else 0.0
        if elite:
            self.elite_mod = random.choice(tuple(ELITE_MODS.keys()))
            self.radius = int(self.radius * 1.16)

        self.max_hp = max(1.0, hp * wave_scale * diff["hp"] * elite_hp_mult)
        self.hp = self.max_hp
        self.max_shield = max(0.0, shield * (1.0 + 0.10 * w + 0.008 * w * w) * diff["shield"] * elite_sh_mult)
        self.shield = self.max_shield
        self.shield_delay = 0.0
        self.armor = clamp(armor + diff["armor_add"] + elite_armor + min(0.12, 0.008 * w), 0.0, 0.58)

        self.score = int(score * (1.75 if elite else 1.0))
        self.energy_drop = int(energy * (1.6 if elite else 1.0))
        self.color = color
        self.angle = random.uniform(0, TAU)
        self.warp = 1.05
        self.stun = 0.0
        self.flash = 0.0
        self.cooldown = random.uniform(1.1, 2.3) * diff["attack_gap"]
        self.secondary_cd = random.uniform(1.6, 2.8) * diff["attack_gap"]
        self.burst_left = 0
        self.burst_timer = 0.0
        self.aim_time = 0.0
        self.aim_angle = 0.0
        self.strafe = random.choice((-1, 1))
        od = 1.24 if self.elite_mod == "overdrive" else 1.0
        self.speed_mult = min(1.65, (1.0 + 0.032 * w) * diff["speed"] * od)
        self.charge = 0.0
        # FSM-состояния ИИ + захват оглушённого врага как живого снаряда
        self.ai_state = "approach"
        self.ai_timer = random.uniform(0.5, 1.3)
        self.flank_sign = random.choice((-1, 1))
        self.evade_cd = 0.0
        self.evade_dir = V(0, 0)
        self.telegraph = 0.0
        self.mass = 1.45 if kind in ("interceptor", "kamikaze", "sniper") else 3.8
        self.held = False
        self.thrown = 0.0
        self.thrown_by_player = False
        self.launched = 0.0
        self.emp_disabled = 0.0  # отключение оружия/турелей от ЭМИ-разряда
        self.vuln_mark = 0.0     # метка уязвимости от Дрона ПРО (+30% урона от пращи)
        self.is_summon = False   # призванный боссом миньон (0 кредитов и 0 очков)
        self.perfect_sling = False
        self.tension_mult = 1.0
        self.grav_boosted = False
        self.hit_cooldown = {}
        self.ricochets = 0
        self.rail_shot = False
        self.well = 0.0
        self.web = []
        self.singularity_ready = False
        # Совместимость с Boss-полями по умолчанию (безопасное чтение без AttributeError)
        self.recovery = 0.0
        self.attack = None
        self.tier = 0
        self.trail = []
        self.dead = False


class MiniBoss(Enemy):
    """Промежуточный мини-босс на 3, 7, 13, 17... волнах."""
    def __init__(self, pos, wave, diff):
        super().__init__(pos, "gunship", wave, diff, elite=False)
        self.kind = "miniboss"
        self.heavy = True
        self.name = "ВАРДЕН-ПЕРЕХВАТЧИК" if wave % 2 else "КРЕЙСЕР ОСАДЫ"
        self.color = CRIMSON if wave % 2 else GOLD
        self.radius = 44
        w = max(0, wave - 1)
        scale = 1.0 + 0.16 * w + 0.012 * w * w
        self.max_hp = max(1.0, 520.0 * scale * diff["hp"])
        self.hp = self.max_hp
        self.max_shield = max(0.0, 210.0 * scale * diff["shield"])
        self.shield = self.max_shield
        self.armor = clamp(0.32 + diff["armor_add"], 0.0, 0.55)
        self.score = int(900 + 180 * wave)
        self.energy_drop = 38 + 4 * wave
        self.warp = 1.6
        self.attack_cycle = 0
        self.cooldown = 1.5 * diff["attack_gap"]


class Boss(Enemy):
    """Полноценный босс каждые 5 волн (HP x2.7+, фазовые щиты, броня 45% вне окна ядра)."""
    INTERVAL = 5
    LASER_LENGTH = 1450
    PULSE_RADIUS = 450
    PULSE_SPEED = 420

    VARIANTS = (
        ("sentinel", "СТРАЖ ПУСТОТЫ", MAGENTA, 64),
        ("ravager", "РАЗЛОМЩИК", ORANGE, 58),
        ("singularity", "СИНГУЛЯРНОСТЬ", PURPLE, 68),
    )

    def __init__(self, pos, wave, diff):
        super().__init__(pos, "shielder", wave, diff, elite=False)
        self.kind = "boss"
        self.heavy = True
        self.tier = max(1, wave // self.INTERVAL)
        variant, name, color, radius = self.VARIANTS[(self.tier - 1) % len(self.VARIANTS)]
        self.variant = variant
        self.name = name
        self.color = color
        self.radius = radius
        # Увеличенное в ~2.7 раза HP + собственный фазовый щит + броня вне окна уязвимости
        base_hp = 2050.0 * (1.0 + 0.62 * (self.tier - 1) + 0.14 * (self.tier - 1) ** 2)
        base_shield = 460.0 * (1.0 + 0.45 * (self.tier - 1))
        self.max_hp = max(1.0, base_hp * diff["hp"])
        self.hp = self.max_hp
        self.max_shield = max(0.0, base_shield * diff["shield"])
        self.shield = self.max_shield
        self.armor = clamp(0.45 + diff["armor_add"] * 0.5, 0.45, 0.58)
        self.score = 2600 + 1100 * (self.tier - 1)
        self.energy_drop = 75 + 25 * (self.tier - 1)
        self.warp = 2.1
        self.phase = 1
        self.attack = None
        self.attack_index = 0
        self.attack_timer = 0.0
        self.warning_duration = 1.15 * diff["warning"]
        self.cooldown = 1.45 * diff["attack_gap"]
        self.recovery = 0.0
        self.door_open = 0.0  # плавное открытие бронестворок реактора (0..1)
        self.attack_origin = V(pos)
        self.attack_target = V(pos)
        self.attack_angle = 0.0
        self.pulse_radius = 0.0
        self.pulse_prev = 0.0
        self.pulse_hit = False
        self.phase_flash = 0.0
        self.contacts = set()


class Bullet:
    def __init__(self, pos, vel, damage, friendly=True, color=YELLOW, radius=6, homing=0.0, catchable=False, life=None):
        self.pos = V(pos)
        self.prev = V(pos)
        self.vel = V(vel)
        self.damage = damage
        self.friendly = friendly
        self.color = color
        self.radius = radius
        self.homing = homing
        self.catchable = catchable
        self.mass = 0.85
        self.heavy = False
        self.angle = 0.0
        self.spin = 0.0
        self.flash = 0.0
        self.stun = 0.0
        self.warp = 0.0
        self.charge = 0.0
        self.held = False
        self.thrown = 0.0
        self.thrown_by_player = False
        self.launched = 0.0
        self.perfect_sling = False
        self.tension_mult = 1.0
        self.grav_boosted = False
        self.hit_cooldown = {}
        self.ricochets = 0
        self.rail_shot = False
        self.well = 0.0
        self.web = []
        self.singularity_ready = False
        self.grazed = False
        self.trail = []
        if life is None:
            self.life = (3.6 if homing > 0 else (2.8 if catchable else 2.2)) if not friendly else 1.5
        else:
            self.life = max(0.05, float(life))
        self.dead = False
