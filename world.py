# -*- coding: utf-8 -*-
"""Игровой мир VOID SLING: физика, Праща 2.0, ИИ, активные скилы, волны, боссы и экономика."""

import math
import random

from config import (
    ACTIVE_SKILLS,
    BG_PROP_TYPES,
    BLUE,
    BOSS_RELICS,
    CYAN,
    DEFAULT_BIOME_KEY,
    DEFAULT_DIFFICULTY,
    MAP_LAYOUTS,
    MAP_LAYOUT_ORDER,
    SECTOR_BIOMES,
    EDGE_KITE_MARGIN,
    GHOST_SAMPLE_DT,
    LOCAL_AMMO_MIN,
    LOCAL_AMMO_RADIUS,
    MAX_ACTIVE_ASTEROIDS,
    PLAYER_GRAZE_PAD,
    PLAYER_HITBOX_R,
    TRAIL_SAMPLE_DT,
    DIFFICULTIES,
    GOLD,
    GRAVITY_G,
    GREEN,
    GREY,
    MAGENTA,
    MINIBOSS_WAVES,
    ORANGE,
    PLAYER_G,
    PURPLE,
    RED,
    RESTITUTION,
    SKILL_SLOTS,
    TAU,
    UPGRADES,
    V,
    VIOLET,
    WHITE,
    WORLD_H,
    WORLD_W,
    YELLOW,
)
from entities import (
    Asteroid,
    Boss,
    Bullet,
    Debris,
    Enemy,
    Ghost,
    Mine,
    MiniBoss,
    Particle,
    Player,
    Ring,
    Shard,
)
from storage import ACTIVE_SETTINGS
from utils import (
    angle_diff,
    clamp,
    from_angle,
    gravity_accel,
    lightning_points,
    mix_color,
    predict_aim,
    ray_circle,
    safe_norm,
    segment_hit,
)


class World:
    BASE_RANGE = 370
    AIM_DURATION = 1.25
    AIM_LOCK = 0.38
    SHIELD_ARC = math.radians(72)
    WELL_RADIUS = 310
    WELL_TIME = 3.2
    SUPPRESS_RADIUS = 350

    def __init__(self, sound, difficulty=DEFAULT_DIFFICULTY, map_seed=None, biome_key=None, layout_key=None):
        self.sound = sound
        self.diff_key = difficulty if difficulty in DIFFICULTIES else DEFAULT_DIFFICULTY
        self.diff = DIFFICULTIES[self.diff_key]
        self.map_seed = int(map_seed) if map_seed is not None else random.randint(100000, 999999999)
        map_rng = random.Random(self.map_seed)
        self.biome_key = biome_key if biome_key in SECTOR_BIOMES else DEFAULT_BIOME_KEY
        self.biome = SECTOR_BIOMES[self.biome_key]
        self.layout_key = layout_key if layout_key in MAP_LAYOUTS else map_rng.choice(MAP_LAYOUT_ORDER)
        self.layout_name = MAP_LAYOUTS[self.layout_key]
        self.bg_prop_kind = map_rng.choice(BG_PROP_TYPES)
        self.player = Player(hp_mult=self.diff["player_hp_mult"])
        self.well_radius = 108
        self.well_pos = self._pick_well_position(map_rng)
        self.well_pulse = 0.0
        self.asteroids = []
        self.enemies = []
        self.mines = []
        self.bullets = []
        self.shards = []
        self.particles = []
        self.debris = []
        self.rings = []
        self.ghosts = []
        self.arcs = []
        self.texts = []
        self.upgrades = {key: 0 for key in UPGRADES}
        self.relics = set()
        # Этап 4: 3 слота активных скилов, открытые скилы и объекты способностей
        self.unlocked_skills = {"phase_dash", "aegis_parry", "rail_sling"}
        self.equipped_skills = {
            "space": "phase_dash",
            "defense": "aegis_parry",
            "special": "rail_sling",
        }
        self.skill_cd = {"space": 0.0, "defense": 0.0, "special": 0.0}
        self.skill_max_cd = {"space": 2.6, "defense": 6.5, "special": 5.5}
        self.parry_window = 0.0
        self.siphon_cd = 0.0
        self.vent_boost_timer = 0.0
        self.decoys = []         # [pos, vel, angle, life, max_life]
        self.tethers = []        # [pos, life, max_life, radius]
        self.chrono_fields = []  # [pos, life, max_life, radius]
        self.pd_drone_timer = 0.0
        self.pd_drone_angle = 0.0
        self.pd_shot_cd = 0.0
        self.pd_lasers = []      # [start, end, life, color]
        self.no_hull_kills = 0     # серия убийств без урона по корпусу (бонус очков)
        self.last_wave_heal = 0    # сколько HP восстановлено авто-ремонтом после волны
        self.score = 0
        self.wave = 0
        self.boss = None
        self.miniboss = None
        self.boss_defeated = False
        self.boss_victory_timer = 0.0
        self.combo = 0
        self.max_combo = 0
        self.combo_timer = 0.0
        self.kills_total = 0
        self.bosses_killed = 0
        self.minibosses_killed = 0
        self.perfect_slings = 0
        self.perfect_parries = 0
        self.death_cause = "КРИТИЧЕСКОЕ РАЗРУШЕНИЕ КОРПУСА"
        self.shake = 0.0
        self.hitstop = 0.0
        self.damage_vignette = 0.0
        self.held = None
        self.beam_on = False
        self.aim = V(self.player.pos)
        # Этап 2: Праща 2.0 (натяжение, перегрев, активный сброс, grazing)
        self.sling_tension = 0.0
        self.held_prev_angle = None
        self.beam_heat = 0.0
        self.beam_overheat = 0.0
        self.vent_flash = 0.0
        self.graze_flash = 0.0
        self.graze_count = 0
        self.laser_graze_cd = 0.0
        self.nova_cooldown = 0.0
        self.turret_timer = 0.0
        self.turret_angle = 0.0
        self.turret_alt = 0.0
        self.turret_timer2 = 0.0
        self.orbit_angle = 0.0
        self.slow_energy = 1.0
        self.slow_active = False
        self.spawn_queue = []
        self.spawn_timer = 0.0
        self.asteroid_timer = 0.0
        self.local_ammo_timer = 0.0
        self._trail_accum = 0.0
        self._trail_tick = False
        self._ghost_accum = 0.0
        self.clear_timer = 0.0
        self.wave_banner = 0.0
        self.game_over = False
        self.wave_cleared = False
        self.time = 0.0
        self._spawn_initial_asteroids(map_rng)
        self.next_wave()

    def _pick_well_position(self, rng):
        """Выбирает тактическую позицию чёрной дыры с безопасным отступом от границ и точки старта игрока."""
        cx, cy = WORLD_W * 0.5, WORLD_H * 0.5
        margin = 430.0
        min_player_d = 500.0
        for _ in range(40):
            if self.layout_key == "orbital_ring":
                ang = rng.uniform(0, TAU)
                dist = rng.uniform(520.0, 680.0)
                cand = V(cx + math.cos(ang) * dist, cy + math.sin(ang) * dist)
            elif self.layout_key == "diagonal_belt":
                sx = rng.choice((-1.0, 1.0))
                sy = rng.choice((-1.0, 1.0))
                cand = V(cx + sx * rng.uniform(520.0, 740.0), cy + sy * rng.uniform(320.0, 500.0))
            elif self.layout_key == "twin_clusters":
                sx = rng.choice((-1.0, 1.0))
                cand = V(cx + sx * rng.uniform(500.0, 700.0), cy + rng.uniform(-240.0, 240.0))
            elif self.layout_key == "crater_sector":
                ang = rng.uniform(0, TAU)
                dist = rng.uniform(540.0, 740.0)
                cand = V(cx + math.cos(ang) * dist, cy + math.sin(ang) * dist)
            else:
                cand = V(rng.uniform(margin, WORLD_W - margin), rng.uniform(margin, WORLD_H - margin))
            if (
                margin <= cand.x <= WORLD_W - margin
                and margin <= cand.y <= WORLD_H - margin
                and cand.distance_to(self.player.pos) >= min_player_d
            ):
                return cand
        return V(cx + 520.0, cy - 220.0)

    def _spawn_initial_asteroids(self, rng):
        """Процедурно расставляет 30 стартовых астероидов по выбранной схеме сектора."""
        cx, cy = WORLD_W * 0.5, WORLD_H * 0.5
        margin = 120.0
        well_safe = self.well_radius + 125.0

        def pick_kind():
            roll = rng.random()
            return "small" if roll < 0.54 else ("medium" if roll < 0.89 else "volatile")

        def try_add(pos, vel=None):
            px = clamp(pos.x, margin, WORLD_W - margin)
            py = clamp(pos.y, margin, WORLD_H - margin)
            p = V(px, py)
            if p.distance_to(self.player.pos) < 250.0:
                return False
            if p.distance_to(self.well_pos) < well_safe:
                return False
            for other in self.asteroids:
                if p.distance_to(other.pos) < other.radius + 54.0:
                    return False
            ast = Asteroid(p, pick_kind(), vel=vel, variant_id=rng.randint(0, 7))
            self.asteroids.append(ast)
            return True

        target = 30
        if self.layout_key == "orbital_ring":
            for i in range(18):
                ang = (i / 18.0) * TAU + rng.uniform(-0.14, 0.14)
                rad = rng.uniform(275.0, 560.0)
                pos = self.well_pos + from_angle(ang, rad)
                tang = V(-math.sin(ang), math.cos(ang)) * rng.uniform(26.0, 52.0)
                try_add(pos, vel=tang)
        elif self.layout_key == "diagonal_belt":
            belt_ang = rng.choice((0.50, -0.50)) + rng.uniform(-0.08, 0.08)
            fwd = from_angle(belt_ang, 1.0)
            perp = V(-fwd.y, fwd.x)
            for i in range(22):
                along = ((i + 0.5) / 22.0 - 0.5) * (WORLD_W * 0.88)
                across = rng.uniform(-220.0, 220.0)
                pos = V(cx, cy) + fwd * along + perp * across
                try_add(pos)
        elif self.layout_key == "twin_clusters":
            axis = rng.uniform(0, TAU)
            c1 = V(cx, cy) + from_angle(axis, 640.0)
            c2 = V(cx, cy) - from_angle(axis, 640.0)
            for center_pt in (c1, c2):
                for _ in range(12):
                    pos = center_pt + from_angle(rng.uniform(0, TAU), rng.uniform(60.0, 390.0))
                    try_add(pos)
        elif self.layout_key == "crater_sector":
            for i in range(22):
                ang = (i / 22.0) * TAU + rng.uniform(-0.12, 0.12)
                rad = rng.uniform(610.0, 960.0)
                pos = V(cx + math.cos(ang) * rad * 1.15, cy + math.sin(ang) * rad * 0.88)
                try_add(pos)
        else:
            # scattered_field: равномерная сетка 6x5 со случайным сдвигом
            cols, rows = 6, 5
            cell_w = (WORLD_W - margin * 2) / cols
            cell_h = (WORLD_H - margin * 2) / rows
            for r_i in range(rows):
                for c_i in range(cols):
                    pos = V(
                        margin + (c_i + rng.uniform(0.18, 0.82)) * cell_w,
                        margin + (r_i + rng.uniform(0.18, 0.82)) * cell_h,
                    )
                    try_add(pos)

        # Добираем остаток до 30 в безопасных точках арены
        attempts = 0
        while len(self.asteroids) < target and attempts < 140:
            attempts += 1
            pos = V(rng.uniform(margin, WORLD_W - margin), rng.uniform(margin, WORLD_H - margin))
            try_add(pos)

    # ---------- прогрессия между волнами (бесплатный выбор 1 из 3 + авто-ремонт)
    def apply_wave_recovery(self):
        """Автоматический отхил корпуса (+25% max_hp) и подпитка щита после зачистки волны."""
        p = self.player
        prev_hp = p.hp
        heal = max(10.0, p.max_hp * 0.25)
        p.hp = min(float(p.max_hp), p.hp + heal)
        self.last_wave_heal = max(0, int(round(p.hp - prev_hp)))
        if self.upgrades["predator_reactor"] > 0:
            p.shield = min(p.max_shield, p.shield + p.max_shield * 0.30)
        else:
            p.shield = p.max_shield
        p.shield_delay = 0.0

    @property
    def greed_bonus(self):
        return min(0.50, (self.no_hull_kills // 3) * 0.10)

    @property
    def installed_modules(self):
        return [k for k, v in self.upgrades.items() if v > 0 and k != "hull_patch"]

    @property
    def beam_range(self):
        bonus = 1.0
        if "quantum_flow" in self.relics:
            bonus *= 1.15
        if self.player.suppressed > 0:
            bonus *= 0.80
        return self.BASE_RANGE * bonus

    @property
    def magnet_radius(self):
        # Опасный сбор: радиус магнита снижен с 240 до 90 px
        base = 90.0
        if "quantum_flow" in self.relics:
            base *= 1.20
        return base

    @property
    def shield_regen_rate(self):
        # Компромисс «Хищного реактора»: пассивный реген отключён полностью
        if self.upgrades["predator_reactor"] > 0:
            return 0.0
        return Player.SHIELD_REGEN * self.diff.get("shield_regen_mult", 1.0)

    @property
    def multiplier(self):
        return min(10.0, (1.0 + 0.18 * self.combo) * self.diff["score_mult"])

    @property
    def damage_scale(self):
        scale = 1.0
        if self.upgrades["glass_overload"] > 0:
            scale *= 1.35
        return scale

    @property
    def armor_pierce_bonus(self):
        return 0.06 * self.upgrades["heavy_gyro"]

    @property
    def heat_rate_mult(self):
        m = 1.0 + 0.30 * self.upgrades["unstable_cap"] + 0.15 * self.upgrades["chrono_grip"]
        if "quantum_flow" in self.relics:
            m *= 0.88
        return m

    def skill_cooldown_value(self, skill_key):
        slot, _, _, _, base_cd, _, _ = ACTIVE_SKILLS[skill_key]
        cd = base_cd
        if slot == "space" and "phantom_dash" in self.relics:
            cd *= 0.80
        floors = {"space": 1.45, "defense": 3.80, "special": 3.20}
        return max(floors.get(slot, 1.45), base_cd * 0.50, cd)

    def player_edge_pressure(self):
        """Возвращает True, если игрок прижимается к краю арены 3000x1900 (анти-кайт)."""
        p = self.player.pos
        m = EDGE_KITE_MARGIN
        return p.x < m or p.x > WORLD_W - m or p.y < m or p.y > WORLD_H - m

    def equip_skill(self, skill_key):
        if skill_key in self.unlocked_skills and skill_key in ACTIVE_SKILLS:
            slot = ACTIVE_SKILLS[skill_key][0]
            self.equipped_skills[slot] = skill_key
            self.skill_max_cd[slot] = self.skill_cooldown_value(skill_key)
            self.skill_cd[slot] = min(self.skill_cd[slot], self.skill_max_cd[slot])
            return True
        return False

    # ---------- гравитация
    def gravity(self, pos):
        accel = gravity_accel(pos, self.well_pos, GRAVITY_G)
        player = self.player
        if not self.game_over:
            delta = player.pos - pos
            dist = delta.length()
            if dist > 1:
                fade = clamp((260.0 - dist) / 140.0, 0.0, 1.0)
                if fade > 0:
                    accel += gravity_accel(pos, player.pos, PLAYER_G) * (fade * fade)
        return accel

    # ---------- режиссёр волн (Threat Budget, элиты, мини-боссы, боссы)
    def next_wave(self):
        self.wave += 1
        n = self.wave
        self.boss = None
        self.miniboss = None
        self.boss_defeated = False
        self.boss_victory_timer = 0.0

        if n % Boss.INTERVAL == 0:
            self.spawn_queue = [("boss", False)]
            self.spawn_timer = 1.0
            self.clear_timer = 0.0
            self.wave_cleared = False
            self.wave_banner = 3.6
            self.mines.clear()
            self.sound.play("charge", 0)
            return

        # Бюджет угрозы растёт нелинейно
        budget = int((15 + n * 6.5 + 0.48 * n * n) * self.diff["budget_mult"])
        queue = []

        # Мини-боссы на 3, 7, 13, 17, 23... волнах
        is_miniboss_wave = (n in MINIBOSS_WAVES) or (n > 27 and n % 5 == 3)
        if is_miniboss_wave:
            queue.append(("miniboss", False))
            budget = max(12, int(budget * 0.65))

        # Доступные классы по мере прогрессии
        available = ["interceptor", "sniper"]
        if n >= 2:
            available += ["kamikaze", "shielder"]
        if n >= 3:
            available += ["suppressor"]
        if n >= 4:
            available += ["gunship"]

        # Гарантируем базовый костяк волны
        weights = {
            "interceptor": 4.0,
            "kamikaze": 2.4,
            "sniper": 2.2,
            "shielder": 1.8 + 0.1 * n,
            "suppressor": 1.4 + 0.12 * n,
            "gunship": 1.3 + 0.14 * n,
        }
        pool_weights = [weights[k] for k in available]
        elite_chance = self.diff["elite_chance"] + min(0.20, 0.015 * max(0, n - 3)) if n >= 3 else 0.0

        while budget >= 3:
            kind = random.choices(available, weights=pool_weights, k=1)[0]
            cost = Enemy.STATS[kind][7]
            if cost > budget:
                affordable = [k for k in available if Enemy.STATS[k][7] <= budget]
                if not affordable:
                    break
                kind = random.choice(affordable)
                cost = Enemy.STATS[kind][7]
            is_elite = (n >= 3) and (random.random() < elite_chance) and (budget >= cost + 2)
            queue.append((kind, is_elite))
            budget -= cost + (2 if is_elite else 0)

        # Мини-босс выходит первым (в конце списка для pop())
        random.shuffle(queue)
        if is_miniboss_wave:
            queue = [item for item in queue if item[0] != "miniboss"]
            queue.append(("miniboss", False))

        self.spawn_queue = queue
        self.spawn_timer = 0.7 * self.diff["spawn_gap"]
        self.clear_timer = 0.0
        self.wave_cleared = False
        self.wave_banner = 2.8 if is_miniboss_wave else 2.4
        if n >= 4:
            for _ in range(min(5, (n - 3) // 2 + 1)):
                self.spawn_mine()

    def random_point(self, min_distance):
        point = V(WORLD_W / 2, WORLD_H / 2)
        for _ in range(40):
            point = V(random.uniform(90, WORLD_W - 90), random.uniform(90, WORLD_H - 90))
            if point.distance_to(self.player.pos) >= min_distance:
                break
        return point

    def spawn_mine(self):
        for _ in range(20):
            pos = self.random_point(390)
            if pos.distance_to(self.well_pos) > self.well_radius + 110:
                self.mines.append(Mine(pos, self.wave))
                self.rings.append(Ring(pos, 46, ORANGE, 0.5))
                return

    def spawn_asteroid(self, min_distance=740):
        # Нерф спавна взрывных астероидов: всего 11% (было 22%)
        roll = random.random()
        kind = "small" if roll < 0.54 else ("medium" if roll < 0.89 else "volatile")
        pos = self.random_point(min_distance)
        for _ in range(8):
            pos = self.random_point(min_distance)
            if pos.distance_to(self.well_pos) > self.well_radius + 110:
                break
        self.asteroids.append(Asteroid(pos, kind))

    def spawn_shards(self, pos, total_energy, color=GREEN):
        if total_energy <= 0:
            return
        scaled = max(2, int(round(total_energy * self.diff["shard_mult"])))
        count = clamp(scaled // 4, 1, 10)
        per = max(1, scaled // count)
        rem = scaled - per * count
        for i in range(count):
            val = per + (1 if i < rem else 0)
            self.shards.append(Shard(pos, val, color))
        if len(self.shards) > 120:
            del self.shards[:len(self.shards) - 120]

    def update_spawning(self, dt):
        self.spawn_timer -= dt
        limit = min(self.diff["alive_limit"], 6 + self.wave)
        if self.spawn_queue and self.spawn_timer <= 0 and len(self.enemies) < limit:
            kind, is_elite = self.spawn_queue.pop()
            if kind == "boss":
                pos = self.boss_spawn_point()
                enemy = Boss(pos, self.wave, self.diff)
                self.boss = enemy
                self.wave_banner = 3.2
            elif kind == "miniboss":
                pos = self.boss_spawn_point()
                enemy = MiniBoss(pos, self.wave, self.diff)
                self.miniboss = enemy
            else:
                pos = self.random_point(560)
                enemy = Enemy(pos, kind, self.wave, self.diff, elite=is_elite)
            self.enemies.append(enemy)
            self.rings.append(Ring(pos, enemy.radius + 85, GOLD if is_elite else enemy.color, 0.6))
            self.spawn_timer = max(0.32, (0.95 - 0.035 * self.wave) * self.diff["spawn_gap"])
        self.asteroid_timer -= dt
        self.local_ammo_timer = max(0.0, self.local_ammo_timer - dt)
        if len(self.asteroids) < 25 and self.asteroid_timer <= 0:
            self.spawn_asteroid()
            self.asteroid_timer = 0.85
        # Умный спавн боеприпасов: если в радиусе 900 px < 3 астероидов (особенно в бою с боссом),
        # доспавниваем свежий камень на границе видимости игрока
        near_asts = 0
        ppos = self.player.pos
        r_sq = LOCAL_AMMO_RADIUS * LOCAL_AMMO_RADIUS
        for a in self.asteroids:
            if not a.dead and (a.pos - ppos).length_squared() <= r_sq:
                near_asts += 1
        if near_asts < LOCAL_AMMO_MIN and self.local_ammo_timer <= 0 and len(self.asteroids) < MAX_ACTIVE_ASTEROIDS:
            for _ in range(16):
                ang = random.uniform(0, TAU)
                dist = random.uniform(740.0, 960.0)
                cand = V(
                    clamp(ppos.x + math.cos(ang) * dist, 130.0, WORLD_W - 130.0),
                    clamp(ppos.y + math.sin(ang) * dist, 130.0, WORLD_H - 130.0),
                )
                if cand.distance_to(ppos) >= 520.0 and cand.distance_to(self.well_pos) >= self.well_radius + 130.0:
                    kind = random.choices(("small", "medium", "volatile"), (55, 30, 15))[0]
                    ast = Asteroid(cand, kind)
                    ast.vel = safe_norm(ppos - cand) * random.uniform(25.0, 65.0)
                    self.asteroids.append(ast)
                    self.rings.append(Ring(cand, ast.radius + 46, ast.color, 0.40, 2))
                    break
            in_boss = self.boss is not None and not self.boss.dead
            self.local_ammo_timer = 0.85 if in_boss else 1.20
        if not self.spawn_queue and not any(not e.dead for e in self.enemies):
            self.clear_timer += dt
            # Авто-сбор осколков и халявный wave_bonus ПОЛНОСТЬЮ УБРАНЫ: не успел подобрать — сгорели!
            if self.clear_timer > 1.35:
                self.shards.clear()
                self.wave_cleared = True
        else:
            self.clear_timer = 0.0

    def boss_spawn_point(self):
        for _ in range(40):
            pos = V(random.uniform(220, WORLD_W - 220), random.uniform(220, WORLD_H - 220))
            if pos.distance_to(self.player.pos) >= 620 and pos.distance_to(self.well_pos) >= 340:
                return pos
        corners = [V(x, y) for x in (220, WORLD_W - 220) for y in (220, WORLD_H - 220)]
        return max(corners, key=lambda p: min(p.distance_to(self.player.pos), p.distance_to(self.well_pos)))

    def roll_upgrades(self):
        locked_skills = [k for k in ACTIVE_SKILLS if k not in self.unlocked_skills]
        pool = [k for k in UPGRADES if k != "hull_patch" and self.upgrades[k] < UPGRADES[k][3]]
        choices = []
        if locked_skills and (random.random() < 0.55 or len(pool) < 3):
            choices.append(random.choice(locked_skills))
        need = 3 - len(choices)
        if pool:
            choices.extend(random.sample(pool, min(need, len(pool))))
        if len(choices) < 3 and locked_skills:
            rem_skills = [k for k in locked_skills if k not in choices]
            choices.extend(random.sample(rem_skills, min(3 - len(choices), len(rem_skills))))
        random.shuffle(choices)
        return choices

    def roll_boss_relics(self):
        pool = [k for k in BOSS_RELICS if k not in self.relics]
        if not pool:
            return self.roll_upgrades()
        return random.sample(pool, min(3, len(pool)))

    def apply_upgrade(self, key, free=True):
        _ = free
        if key in BOSS_RELICS:
            self.relics.add(key)
            p = self.player
            p.hp = min(p.max_hp, p.hp + 15)
            p.shield = p.max_shield
            p.invuln = 1.0
            self.bullets = []
            self.sound.play("upgrade", 0)
            return True

        p = self.player

        if key in ACTIVE_SKILLS:
            self.unlocked_skills.add(key)
            self.equip_skill(key)
            p.invuln = max(p.invuln, 0.6)
            self.bullets = []
            self.sound.play("upgrade", 0)
            return True

        if key not in self.upgrades or self.upgrades[key] >= UPGRADES[key][3]:
            return False

        self.upgrades[key] += 1
        if key == "glass_overload":
            p.max_hp = max(24, int(round(p.max_hp * 0.75)))
            p.hp = min(p.hp, float(p.max_hp))
        p.invuln = max(p.invuln, 0.6)
        self.bullets = []
        self.sound.play("upgrade", 0)
        return True

    # ---------- эффекты и Game Feel (управляются Settings)
    def burst(self, pos, color, count, speed, life=0.6, size=7, sparks=True):
        dens = ACTIVE_SETTINGS.get("particle_density") / 100.0
        if dens <= 0.01 or count <= 0:
            return
        scaled_count = max(1, int(round(count * dens)))
        for i in range(scaled_count):
            vel = from_angle(random.uniform(0, TAU), random.uniform(speed * 0.22, speed))
            is_spark = sparks and (i % 2 == 0)
            self.particles.append(
                Particle(pos, vel, random.uniform(life * 0.4, life), color, random.uniform(size * 0.55, size), is_spark)
            )
        cap = max(60, int(240 * dens))
        if len(self.particles) > cap:
            del self.particles[:len(self.particles) - cap]

    def spawn_debris(self, pos, color, count=6, speed=320, size=9.0, life=1.15):
        dens = ACTIVE_SETTINGS.get("particle_density") / 100.0
        if dens <= 0.01 or count <= 0:
            return
        scaled_count = max(1, int(round(count * min(1.3, dens))))
        for _ in range(scaled_count):
            vel = from_angle(random.uniform(0, TAU), random.uniform(speed * 0.35, speed))
            col = mix_color((145, 165, 190), color, random.uniform(0.25, 0.65))
            self.debris.append(
                Debris(pos, vel, col, size * random.uniform(0.65, 1.25), life * random.uniform(0.7, 1.25))
            )
        if len(self.debris) > 80:
            del self.debris[:len(self.debris) - 80]

    def add_shake(self, amount):
        mult = ACTIVE_SETTINGS.get("screen_shake") / 100.0
        if mult <= 0.0:
            return
        self.shake = min(1.0, self.shake + amount * mult)

    def add_hitstop(self, duration):
        if not ACTIVE_SETTINGS.get("hitstops"):
            return
        self.hitstop = max(self.hitstop, duration)

    def add_text(self, pos, text, color, scale=1.0):
        self.texts.append([V(pos), text, color, 0.95, scale])
        if len(self.texts) > 24:
            del self.texts[:len(self.texts) - 24]

    # ---------- сбор осколков (БЕЗ халявного регена щита!)
    def collect_shard(self, shard, silent=False):
        if shard.dead:
            return
        shard.dead = True
        mult = 1.0 + self.greed_bonus
        if "quantum_flow" in self.relics:
            mult *= 1.18
        gain = max(1, int(round(shard.value * mult)))
        self.score += gain * 12
        if not silent:
            self.burst(self.player.pos, shard.color, 4, 140, 0.25, 5, sparks=False)
            self.sound.play("shard", 0.045)

    # ---------- урон игроку и конечный барьер Эгида
    def hurt_player(self, damage, source=None, reason="ВРАЖЕСКАЯ АТАКА"):
        p = self.player
        if self.game_over:
            return False
        # Импульс-отражатель (Aegis Parry): Идеальное парирование имеет приоритет даже после рывка!
        if self.parry_window > 0:
            self.trigger_perfect_parry(damage, source)
            return False
        if p.invuln > 0 or p.dash_time > 0:
            return False

        damage = float(damage) * self.diff.get("damage_taken", 1.0)

        # Ограниченный по прочности барьер Эгида (после окна идеального парирования)
        if p.aegis_time > 0 and p.aegis_hp > 0:
            blocked = min(p.aegis_hp, damage)
            p.aegis_hp -= blocked
            damage -= blocked
            self.rings.append(Ring(p.pos, 120, CYAN, 0.28, 3))
            self.burst(p.pos, CYAN, 16, 280, 0.38, 6)
            self.sound.play("clink", 0.05)
            self.add_shake(0.16)
            if p.aegis_hp <= 0.01:
                p.aegis_hp = 0.0
                p.aegis_time = 0.0
                self.sound.play("shatter", 0)
                self.add_text(p.pos + V(0, -34), "БАРЬЕР ПРОБИТ", ORANGE, 1.05)
                if "aegis_nova" in self.relics:
                    self.nova(V(p.pos), 210, 35 * self.damage_scale, None)
            if damage <= 0.5:
                p.invuln = 0.20
                return False

        absorbed = min(p.shield, damage)
        p.shield -= absorbed
        hull_dmg = damage - absorbed
        p.hp -= hull_dmg
        if hull_dmg > 0.1 and self.no_hull_kills > 0:
            self.no_hull_kills = 0
            self.add_text(p.pos + V(0, -52), "ЖАДНОСТЬ СБРОШЕНА!", RED, 0.95)
        p.shield_delay = Player.SHIELD_DELAY_MAX * self.diff.get("shield_delay_mult", 1.0)
        p.invuln = 0.40  # короткое окно неуязвимости — ошибки наказываются
        p.hit_flash = 0.30
        self.damage_vignette = min(1.0, self.damage_vignette + (0.60 if hull_dmg > 0 else 0.28))
        self.combo = 0
        self.add_shake(0.45)
        self.add_hitstop(0.038)
        self.burst(p.pos, CYAN if hull_dmg <= 0 else RED, 24, 320)
        self.sound.play("hurt")
        if source is not None:
            p.vel += safe_norm(p.pos - source) * 260
        if p.hp <= 0:
            p.hp = 0
            self.death_cause = reason
            self.game_over = True
            self.release(throw=False)
            self.burst(p.pos, CYAN, 110, 620, 1.5, 12)
            self.rings.append(Ring(p.pos, 320, CYAN, 0.9, 5))
            self.add_shake(1.0)
            self.sound.play("boom", 0)
        return True

    def shield_blocks(self, enemy, source):
        if enemy.kind != "shielder" or source is None:
            return False
        to_source = source - enemy.pos
        return abs(angle_diff(math.atan2(to_source.y, to_source.x), enemy.angle)) < self.SHIELD_ARC

    def damage_enemy(self, enemy, damage, source=None, pierce=False, shield_mult=1.0):
        """Учитывает метку уязвимости (+30%), фронтальный щит, энергощит и броню."""
        if enemy.dead or enemy.warp > 0:
            return 0.0
        if getattr(enemy, "vuln_mark", 0.0) > 0:
            damage *= 1.30
        if not pierce and self.shield_blocks(enemy, source):
            contact = enemy.pos + safe_norm(source - enemy.pos) * (enemy.radius + 10)
            self.burst(contact, YELLOW, 10, 250, 0.35, 5)
            self.sound.play("clink", 0.08)
            return 0.0

        total_dealt = 0.0
        remaining = float(damage)

        # 1) Энергощит врага принимает урон первым (молнии/паутина бьют по щиту сильнее)
        if enemy.shield > 0:
            sh_dmg = remaining * shield_mult
            absorbed = min(enemy.shield, sh_dmg)
            enemy.shield -= absorbed
            enemy.shield_delay = 4.5
            total_dealt += absorbed
            remaining = max(0.0, (sh_dmg - absorbed) / max(shield_mult, 0.1))
            if enemy.shield <= 0.01:
                enemy.shield = 0.0
                self.rings.append(Ring(enemy.pos, enemy.radius * 2.2, CYAN, 0.32, 3))
                self.burst(enemy.pos, CYAN, 14, 240, 0.35, 6)
                self.sound.play("shatter", 0.08)

        # 2) Броня корпуса
        if remaining > 0:
            if isinstance(enemy, Boss):
                if enemy.recovery > 0:
                    # Окно открытого ядра: +30% к урону
                    hull_dmg = remaining * 1.30
                else:
                    # Фазовая броня босса: снижение урона на 45–52% (тяжёлый камень режет часть брони)
                    eff_armor = enemy.armor * (0.72 if pierce else 1.0) - self.armor_pierce_bonus * 0.5
                    hull_dmg = remaining * (1.0 - clamp(eff_armor, 0.25, 0.55))
            else:
                # Обычные враги: тяжёлый камень/пробитие игнорируют 40% брони
                eff_armor = enemy.armor * (0.60 if pierce else 1.0) - self.armor_pierce_bonus
                hull_dmg = remaining * (1.0 - clamp(eff_armor, 0.0, 0.58))
            enemy.hp -= hull_dmg
            total_dealt += hull_dmg

        enemy.flash = 0.14
        if enemy.hp <= 0:
            self.kill_enemy(enemy)
        elif isinstance(enemy, Boss):
            self.sync_boss_phase(enemy)
        return total_dealt

    def kill_enemy(self, enemy):
        if enemy.dead:
            return
        enemy.dead = True
        if not getattr(enemy, "is_summon", False):
            self.kills_total += 1
            if isinstance(enemy, Boss):
                self.bosses_killed += 1
            elif isinstance(enemy, MiniBoss):
                self.minibosses_killed += 1
            self.no_hull_kills += 1
            points = int(enemy.score * self.multiplier)
            self.score += points
            self.add_text(enemy.pos, "+%d" % points, GOLD if enemy.elite else enemy.color, 1.2)
        self.burst(enemy.pos, enemy.color, 34, 440, 0.95, 10)
        self.spawn_debris(
            enemy.pos, enemy.color,
            count=14 if isinstance(enemy, Boss) else (9 if isinstance(enemy, MiniBoss) else 6),
            speed=420 if isinstance(enemy, Boss) else 300,
            size=13.0 if isinstance(enemy, Boss) else 8.5,
        )
        self.rings.append(Ring(enemy.pos, enemy.radius * 3.8, enemy.color, 0.42, 4))
        self.add_shake(0.28)
        self.add_hitstop(0.028)
        self.sound.play("boom", 0.07)

        # Дроп энерго-осколков на очки (призванные боссом миньоны не дают дроп)
        if not getattr(enemy, "is_summon", False):
            if isinstance(enemy, Boss):
                drop = random.randint(55, 75)
                self.spawn_shards(enemy.pos, drop, GOLD)
            elif isinstance(enemy, MiniBoss):
                drop = random.randint(28, 36)
                self.spawn_shards(enemy.pos, drop, GOLD)
            elif enemy.elite:
                self.spawn_shards(enemy.pos, random.randint(12, 18), GOLD)
            elif random.random() < 0.50:
                self.spawn_shards(enemy.pos, random.randint(1, 3), GREEN)

        if "vampiric_core" in self.relics and not self.game_over:
            if enemy.elite or isinstance(enemy, (Boss, MiniBoss)):
                p = self.player
                p.hp = min(p.max_hp, p.hp + 5)
                p.shield = min(p.max_shield, p.shield + 8)
                self.add_text(p.pos + V(0, -40), "СИФОН +5 HP / +8 ЩИТ", GREEN, 0.95)

        if enemy.kind == "kamikaze":
            self.kamikaze_blast(enemy.pos, 0.65)
        elif isinstance(enemy, MiniBoss):
            self.miniboss = None
            p = self.player
            p.hp = min(p.max_hp, p.hp + 12)
            self.add_text(enemy.pos + V(0, -45), "МИНИ-БОСС ПОВЕРЖЕН!", GOLD, 1.35)
            self.burst(enemy.pos, GOLD, 75, 560, 1.1, 12)
            self.rings.append(Ring(enemy.pos, 360, GOLD, 0.8, 5))
            self.add_shake(0.55)
            self.add_hitstop(0.05)
        elif isinstance(enemy, Boss):
            self.boss_defeated = True
            self.boss_victory_timer = 3.2
            enemy.attack = None
            enemy.vel.update(0, 0)
            self.spawn_queue.clear()
            self.mines.clear()
            self.bullets = [b for b in self.bullets if b.friendly]
            self.arcs.clear()
            for escort in self.enemies:
                if escort is not enemy and not escort.dead:
                    escort.dead = True
                    self.burst(escort.pos, GREY, 12, 220)
            p = self.player
            p.hp = min(p.max_hp, p.hp + 18)
            p.shield = p.max_shield
            p.invuln = max(p.invuln, 1.8)
            self.burst(enemy.pos, GOLD, 130, 740, 1.4, 14)
            self.rings.append(Ring(enemy.pos, 540, enemy.color, 1.1, 6))
            self.add_shake(0.85)
            self.add_hitstop(0.08)
            self.sound.play("upgrade", 0)

    def kamikaze_blast(self, pos, scale=1.0):
        radius = 140 * scale
        self.rings.append(Ring(pos, radius, ORANGE, 0.42, 4))
        self.burst(pos, ORANGE, int(30 * scale), 480, 0.65, 9)
        self.add_shake(0.35 * scale)
        self.sound.play("boom2", 0.1)
        for enemy in list(self.enemies):
            if not enemy.dead and enemy.pos.distance_to(pos) < radius + enemy.radius:
                dist = enemy.pos.distance_to(pos)
                falloff = clamp(1.0 - 0.6 * (dist / max(1.0, radius)), 0.35, 1.0)
                if self.damage_enemy(enemy, 42 * scale * falloff, source=pos, pierce=True) > 0:
                    enemy.vel += safe_norm(enemy.pos - pos) * 260
        for ast in self.asteroids:
            if not ast.dead and ast.pos.distance_to(pos) < radius + ast.radius:
                ast.vel += safe_norm(ast.pos - pos) * (340 / ast.mass)
        if self.player.pos.distance_to(pos) < radius + self.player.RADIUS:
            dist = self.player.pos.distance_to(pos)
            falloff = clamp(1.0 - 0.5 * (dist / max(1.0, radius)), 0.5, 1.0)
            self.hurt_player(36 * scale * falloff, pos, "ДЕТОНАЦИЯ ВЗРЫВНОГО АСТЕРОИДА")

    def add_combo(self, speed):
        self.combo += 1 + int(speed // 780)
        self.max_combo = max(self.max_combo, self.combo)
        self.combo_timer = 3.6

    def chain_lightning(self, origin_enemy, bonus_jumps=0):
        level = self.upgrades["arc_conduit"]
        jumps = (1 + level if level > 0 else 0) + bonus_jumps
        if jumps <= 0:
            return
        current = origin_enemy.pos
        visited = {id(origin_enemy)}
        dmg = (16 + 7 * max(1, level)) * self.damage_scale
        for _ in range(jumps):
            targets = [
                e for e in self.enemies
                if not e.dead and e.warp <= 0 and id(e) not in visited and e.pos.distance_to(current) < 340
            ]
            if not targets:
                break
            target = min(targets, key=lambda e: e.pos.distance_squared_to(current))
            visited.add(id(target))
            self.arcs.append([lightning_points(current, target.pos), 0.24])
            self.damage_enemy(target, dmg, pierce=True, shield_mult=1.8)
            current = V(target.pos)
            self.sound.play("zap")

    def explode(self, asteroid):
        """Нерфнутый взрыв volatile: высокий урон в эпицентре, сильное падение к краю."""
        if asteroid.dead:
            return
        asteroid.dead = True
        if asteroid is self.held:
            self.held = None
            asteroid.held = False
        pos, radius = V(asteroid.pos), 185
        self.burst(pos, ORANGE, 60, 560, 0.9, 11)
        self.burst(pos, YELLOW, 22, 320, 0.6, 8)
        self.rings.append(Ring(pos, radius, ORANGE, 0.45, 5))
        self.add_shake(0.52)
        self.add_hitstop(0.035)
        self.sound.play("boom", 0.06)
        for enemy in list(self.enemies):
            dist = enemy.pos.distance_to(pos)
            if dist < radius + enemy.radius:
                falloff = clamp(1.0 - 0.72 * (dist / max(1.0, radius)), 0.28, 1.0)
                dmg = 68.0 * falloff * self.damage_scale
                if self.damage_enemy(enemy, dmg, source=pos, pierce=False, shield_mult=1.25) > 0:
                    self.add_combo(0)
                if not isinstance(enemy, Boss):
                    enemy.vel += safe_norm(enemy.pos - pos) * (320 * falloff)
                    enemy.stun = max(enemy.stun, 0.28 * falloff)
        for other in list(self.asteroids):
            if other.dead or other.pos.distance_to(pos) >= radius + other.radius:
                continue
            other.vel += safe_norm(other.pos - pos) * (420 / other.mass)
            if other.kind == "volatile":
                other.hp = 0
        pdist = self.player.pos.distance_to(pos)
        if pdist < radius * 0.85:
            pfalloff = clamp(1.0 - 0.55 * (pdist / (radius * 0.85)), 0.45, 1.0)
            self.hurt_player(34 * pfalloff, pos, "ПОДРЫВ ПЛАЗМЕННОЙ МИНЫ")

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
        self.burst(asteroid.pos, asteroid.color, 18 if asteroid.kind == "small" else 34, 300, 0.65, 8)
        self.sound.play("hit")
        if asteroid.kind == "medium":
            base = random.uniform(0, TAU)
            for i in range(2):
                offset = from_angle(base + math.pi * i, 22)
                self.asteroids.append(Asteroid(asteroid.pos + offset, "small", asteroid.vel * 0.38 + offset * 5))

    # ---------- гравитационный луч
    def beam_limit(self, start, direction, reach):
        hit = ray_circle(start, direction, self.well_pos, self.well_radius)
        return reach if hit is None else min(reach, hit)

    def find_grab_target(self):
        """Интерактивный захват: тяжёлые сферы, мины, оглушённые мелкие враги и астероиды."""
        if self.beam_overheat > 0:
            return None
        p = self.player
        direction = safe_norm(self.aim - p.pos)
        reach = self.beam_limit(p.pos, direction, self.beam_range)
        end = p.pos + direction * reach
        best, best_key = None, None

        def consider(obj, priority, pad_cursor, pad_beam):
            nonlocal best, best_key
            if obj.pos.distance_to(p.pos) > reach + obj.radius + 12:
                return
            near_cursor = obj.pos.distance_to(self.aim)
            if near_cursor <= obj.radius + pad_cursor:
                key = (0, priority, near_cursor)
            else:
                along = segment_hit(p.pos, end, obj.pos, obj.radius + pad_beam)
                if along is None:
                    return
                key = (1, priority, along)
            if best_key is None or key < best_key:
                best, best_key = obj, key

        # 1. Тяжёлые энергетические сферы босса/штурмовиков/подавителей (приоритет реакции!)
        for b in self.bullets:
            if not b.dead and not b.friendly and b.catchable:
                consider(b, 0, 48, 30)
        # 2. Вражеские мины
        for m in self.mines:
            if not m.dead and not m.thrown_by_player:
                consider(m, 1, 44, 24)
        # 3. Оглушённые мелкие враги (stun > 0)
        for e in self.enemies:
            if not e.dead and e.warp <= 0 and e.stun > 0 and e.kind in ("interceptor", "kamikaze", "sniper"):
                consider(e, 2, 42, 22)
        # 4. Астероиды
        for ast in self.asteroids:
            if not ast.dead:
                consider(ast, 3, 42, 20)
        return best

    def tension_damage_mult(self, tension):
        """Ленивый тычок = 60%, средний = 60..100%, Сверхбросок (80-100%) = крит x1.65."""
        if tension >= 0.80:
            return 1.65
        if tension < 0.35:
            return 0.60
        return 0.60 + 0.40 * ((tension - 0.35) / 0.45)

    def release(self, throw=True):
        obj = self.held
        self.held = None
        tension = self.sling_tension
        self.sling_tension = 0.0
        self.held_prev_angle = None
        if obj is None:
            return
        obj.held = False
        if not throw:
            return

        p = self.player
        direction = safe_norm(self.aim - obj.pos)
        perfect = tension >= 0.80
        active_vent = 0.80 <= tension <= 0.95
        t_mult = self.tension_damage_mult(tension)

        # Активный сброс: отпускание на пике 80–95% мгновенно снимает 40% перегрева
        if active_vent:
            self.beam_heat = max(0.0, self.beam_heat - 40.0)
            self.vent_flash = 0.45
            self.rings.append(Ring(p.pos, 95, CYAN, 0.32, 3))
            self.add_text(p.pos + V(0, -44), "АКТИВНЫЙ СБРОС -40%", CYAN, 1.05)
            self.sound.play("vent", 0.05)
            # Термо-форсаж: ускорение и сжигание вражеских пуль вокруг корабля
            vs = self.upgrades["vent_surge"]
            if vs > 0:
                self.vent_boost_timer = 1.6 + 0.6 * vs
                vr = 140 + 35 * (vs - 1)
                self.rings.append(Ring(p.pos, vr, GREEN, 0.30, 3))
                for b in self.bullets:
                    if not b.friendly and b.pos.distance_to(p.pos) < vr:
                        b.dead = True
                        self.burst(b.pos, GREEN, 5, 160, 0.22, 4)

        heavy_obj = isinstance(obj, Asteroid) and obj.kind == "medium"
        gyro = self.upgrades["heavy_gyro"]
        throw_mult = (1.18 if perfect else 1.0) * (1.0 + 0.35 * gyro if heavy_obj else 1.0)
        if p.suppressed > 0:
            throw_mult *= 0.80

        mass = getattr(obj, "mass", 1.2)
        eff_mass = max(0.7, mass * (0.65 if (heavy_obj and gyro > 0) else 1.0))
        obj.vel = obj.vel * 1.16 + direction * (520 * throw_mult / math.sqrt(eff_mass))
        max_spd = 2150 if (perfect or (heavy_obj and gyro > 0)) else 1850
        if obj.vel.length() > max_spd:
            obj.vel.scale_to_length(max_spd)

        obj.perfect_sling = perfect
        obj.tension_mult = t_mult * (1.0 + 0.40 * self.upgrades["unstable_cap"] if perfect else 1.0)
        obj.grav_boosted = False

        if perfect:
            self.perfect_slings += 1
            self.add_text(obj.pos + V(0, -34), "СВЕРХБРОСОК!", GOLD, 1.22)
            self.rings.append(Ring(obj.pos, 85, GOLD, 0.28, 3))
            self.burst(obj.pos, GOLD, 16, 280, 0.35, 7)
            self.sound.play("perfect_sling", 0.04)
            # Хищный реактор: +8 щита за Сверхбросок
            if self.upgrades["predator_reactor"] > 0:
                p.shield = min(p.max_shield, p.shield + 8.0)
                self.add_text(p.pos + V(0, -64), "+8 ЩИТ", MAGENTA, 0.9)
            # Сифон Элиты (реликвия): резервный сифон на Сверхброске с откатом 14 с
            if "vampiric_core" in self.relics and self.siphon_cd <= 0:
                self.siphon_cd = 14.0
                p.hp = min(p.max_hp, p.hp + 5)
                p.shield = min(p.max_shield, p.shield + 8)
                self.add_text(p.pos + V(0, -80), "СИФОН +5 HP", GREEN, 0.9)
        else:
            self.sound.play("throw")

        if isinstance(obj, Asteroid):
            arm = obj.pos - p.pos
            if arm.length_squared() > 1:
                omega = arm.cross(obj.vel - p.vel) / arm.length_squared()
                obj.spin = clamp(omega * 1.5, -14, 14)
            obj.prev = V(obj.pos)
            obj.thrown = 2.6
            obj.hit_cooldown = {}
            obj.well = 0.0
            obj.web = []
            obj.rail_shot = False
            obj.ricochets = self.upgrades["ricochet_core"]
            obj.singularity_ready = "singularity_sling" in self.relics
            level = self.upgrades["grav_well_mod"]
            if level > 0:
                obj.well = self.WELL_TIME + 0.6 * level
        elif isinstance(obj, Mine):
            obj.thrown = 2.8
            obj.thrown_by_player = True
            obj.life = max(obj.life, 4.0)
            obj.trail = [V(obj.pos)]
            self.add_text(obj.pos + V(0, -28), "МИНА ЗАПУЩЕНА!", ORANGE, 1.05)
        elif isinstance(obj, Bullet):
            obj.friendly = True
            obj.homing = 0.0
            obj.thrown = 2.6
            obj.life = 2.6
            obj.color = GOLD if perfect else CYAN
            obj.radius = max(obj.radius, 10)
            obj.damage = max(85.0, obj.damage * 3.8) * t_mult * self.damage_scale
            if obj.vel.length() < 920:
                obj.vel = direction * (1150 if perfect else 950)
            self.add_text(obj.pos + V(0, -28), "ПЕРЕХВАТ!", CYAN, 1.15)
        elif isinstance(obj, Enemy):
            obj.launched = 2.4
            obj.stun = max(obj.stun, 2.4)
            obj.hit_cooldown = {}
            obj.trail = [V(obj.pos)]
            self.add_text(obj.pos + V(0, -32), "ЖИВОЙ СНАРЯД!", ORANGE, 1.15)

        # (Ударная волна перенесена в активный скил ЭМИ-разряд и реликвии)

    def nova(self, pos, radius, damage, skip):
        self.rings.append(Ring(pos, radius, MAGENTA, 0.42, 4))
        self.burst(pos, MAGENTA, 24, 380, 0.5, 8)
        self.add_shake(0.18)
        self.sound.play("zap")
        for enemy in list(self.enemies):
            if enemy.warp <= 0 and enemy.pos.distance_to(pos) < radius + enemy.radius:
                self.damage_enemy(enemy, damage, source=pos, shield_mult=1.4)
                if not isinstance(enemy, Boss):
                    enemy.vel += safe_norm(enemy.pos - pos) * 440
                    enemy.stun = max(enemy.stun, 0.35)
        for ast in self.asteroids:
            if ast is not skip and not ast.dead and ast.pos.distance_to(pos) < radius:
                ast.vel += safe_norm(ast.pos - pos) * (260 / ast.mass)
        for bullet in self.bullets:
            if not bullet.friendly and bullet.pos.distance_to(pos) < radius:
                bullet.dead = True

    # ---------- ЭТАП 4: СИСТЕМА АКТИВНЫХ СКИЛОВ (3 СЛОТА: SPACE, E/SHIFT, Q)
    def trigger_perfect_parry(self, damage, source=None):
        """Идеальное парирование (первые 0.25 с Импульс-отражателя): x3 возврат, -50% нагрева, стан рядом."""
        p = self.player
        self.parry_window = 0.0
        p.invuln = max(p.invuln, 0.45)
        self.beam_heat = max(0.0, self.beam_heat - 45.0)
        self.beam_overheat = max(0.0, self.beam_overheat - 0.75)
        amp = 1.0 + 0.25 * self.upgrades["parry_amp"]
        self.rings.append(Ring(p.pos, 220, GOLD, 0.40, 5))
        self.burst(p.pos, GOLD, 30, 420, 0.55, 8)
        self.add_shake(0.32)
        self.add_hitstop(0.055)
        self.perfect_parries += 1
        self.add_text(p.pos + V(0, -48), "ИДЕАЛЬНОЕ ПАРИРОВАНИЕ!", GOLD, 1.32)
        self.sound.play("perfect_sling", 0.0)
        # Отражаем все вражеские пули рядом обратно с x3 уроном
        reflected = 0
        for b in self.bullets:
            if not b.friendly and not b.dead and b.pos.distance_to(p.pos) < 190:
                b.friendly = True
                b.homing = 0.0
                b.thrown = 2.5
                b.life = 2.5
                b.color = GOLD
                b.radius = max(b.radius, 9)
                b.damage = max(60.0, b.damage * 3.0) * amp * self.damage_scale
                back_dir = safe_norm(b.pos - p.pos) if b.pos.distance_to(p.pos) > 4 else safe_norm(self.aim - p.pos)
                b.vel = back_dir * 1250
                reflected += 1
        if reflected == 0 and source is not None:
            # Если парировали лазер/таран — запускаем ответный плазменный импульс в источник
            back = safe_norm(V(source) - p.pos)
            ret = Bullet(p.pos + back * 24, back * 1280, max(75.0, damage * 3.0) * amp * self.damage_scale, friendly=True, color=GOLD, radius=10, life=2.2)
            ret.thrown = 2.2
            self.bullets.append(ret)
        # Оглушаем врагов в радиусе 220 px
        for e in self.enemies:
            if not e.dead and e.warp <= 0 and e.pos.distance_to(p.pos) < 220 + e.radius:
                if not isinstance(e, Boss):
                    e.stun = max(e.stun, 1.6)
                    e.vel += safe_norm(e.pos - p.pos) * 380
                self.damage_enemy(e, 24 * amp * self.damage_scale, source=p.pos, pierce=True, shield_mult=1.6)
        if "aegis_nova" in self.relics:
            self.nova(V(p.pos), 210, 35 * self.damage_scale, None)

    def use_skill(self, slot, move=None):
        """Активация экипированного скила в слоте 'space', 'defense' или 'special'."""
        p = self.player
        if self.game_over or slot not in self.equipped_skills:
            return False
        if self.skill_cd[slot] > 0:
            return False
        skill = self.equipped_skills[slot]
        _, _, _, _, _, heat_cost, _ = ACTIVE_SKILLS[skill]

        # Блокировка всех теплоёмких скилов (включая Рельсовый разгон) при перегреве реактора
        if heat_cost > 0 and self.beam_overheat > 0:
            self.add_text(p.pos + V(0, -40), "РЕАКТОР ПЕРЕГРЕТ!", RED, 0.95)
            self.sound.play("clink", 0.08)
            return False
        if skill == "rail_sling" and self.held is None:
            self.add_text(p.pos + V(0, -40), "НУЖЕН ЗАХВАЧЕННЫЙ ОБЪЕКТ!", ORANGE, 0.95)
            self.sound.play("clink", 0.08)
            return False

        # Применяем откат и честный расход нагрева (переход через 100% вызывает перегрев)
        cd = self.skill_cooldown_value(skill)
        self.skill_max_cd[slot] = cd
        self.skill_cd[slot] = cd
        if heat_cost > 0 and skill != "rail_sling":
            self.beam_heat = min(100.0, self.beam_heat + heat_cost)
            if self.beam_heat >= 100.0:
                self.beam_overheat = 1.45
                self.release(throw=False)

        mv = move if move is not None else V(0, 0)

        if skill == "phase_dash":
            direction = safe_norm(mv) if mv.length_squared() > 0 else safe_norm(self.aim - p.pos)
            p.dash_dir = direction
            p.vel = direction * 1140
            p.dash_time = 0.20
            p.invuln = max(p.invuln, 0.24)
            self.burst(p.pos, CYAN, 24, 300, 0.42, 8)
            self.rings.append(Ring(p.pos, 72, CYAN, 0.26, 3))
            self.sound.play("dash")
            if "phantom_dash" in self.relics:
                for b in self.bullets:
                    if not b.friendly and b.pos.distance_to(p.pos) < 170:
                        b.dead = True
                self.rings.append(Ring(p.pos, 170, BLUE, 0.30, 3))

        elif skill == "decoy_drone":
            back = -safe_norm(self.aim - p.pos)
            self.decoys.append([V(p.pos), safe_norm(self.aim - p.pos) * 140, p.angle, 4.0, 4.0])
            p.vel = back * 680
            p.dash_time = 0.14
            p.invuln = max(p.invuln, 0.24)
            self.rings.append(Ring(p.pos, 85, YELLOW, 0.32, 3))
            self.add_text(p.pos + V(0, -38), "ПРИМАНКА АКТИВНА!", YELLOW, 1.0)
            self.sound.play("dash")

        elif skill == "aegis_parry":
            p.aegis_max_time = 0.60
            p.aegis_time = 0.60
            p.aegis_max_hp = 45.0
            p.aegis_hp = 45.0
            self.parry_window = min(0.35, 0.25 + 0.05 * self.upgrades["parry_amp"])
            self.rings.append(Ring(p.pos, 120, GOLD, 0.28, 4))
            self.burst(p.pos, CYAN, 18, 240, 0.35, 6)
            self.sound.play("aegis", 0)

        elif skill == "emp_nova":
            rad = 340.0
            self.rings.append(Ring(p.pos, rad, CYAN, 0.55, 6))
            self.burst(p.pos, CYAN, 34, 440, 0.55, 8)
            self.add_shake(0.28)
            self.sound.play("zap", 0)
            self.add_text(p.pos + V(0, -44), "ЭМИ-РАЗРЯД!", CYAN, 1.15)
            for b in self.bullets:
                if not b.friendly and not b.catchable and b.pos.distance_to(p.pos) < rad:
                    b.dead = True
                    self.burst(b.pos, CYAN, 4, 140, 0.20, 4)
            for e in self.enemies:
                if not e.dead and e.warp <= 0 and e.pos.distance_to(p.pos) < rad + e.radius:
                    if e.shield > 0:
                        e.shield = max(0.0, e.shield - 160.0)
                        e.shield_delay = 5.0
                    if not isinstance(e, Boss):
                        e.emp_disabled = max(e.emp_disabled, 3.0)
                        e.aim_time = 0.0
                        e.burst_left = 0
                    self.arcs.append([lightning_points(p.pos, e.pos, 14), 0.28])

        elif skill == "chrono_field":
            tgt = V(clamp(self.aim.x, 120, WORLD_W - 120), clamp(self.aim.y, 120, WORLD_H - 120))
            # Не более 1 активного стазис-купола одновременно (исключает бесконечный стазис-лок)
            self.chrono_fields = [[tgt, 4.0, 4.0, 230.0]]
            self.rings.append(Ring(tgt, 230, PURPLE, 0.45, 4))
            self.add_text(tgt + V(0, -32), "СТАЗИС-КУПОЛ 4с", PURPLE, 1.05)
            self.sound.play("well", 0)

        elif skill == "rail_sling":
            obj = self.held
            self.held = None
            obj.held = False
            self.sling_tension = 0.0
            self.held_prev_angle = None
            direction = safe_norm(self.aim - obj.pos)
            obj.vel = direction * 2350.0
            obj.perfect_sling = True
            obj.tension_mult = 1.85 * (1.0 + 0.40 * self.upgrades["unstable_cap"])
            obj.grav_boosted = False
            if isinstance(obj, Asteroid):
                obj.thrown = 3.0
                obj.rail_shot = True
                obj.hit_cooldown = {}
                obj.ricochets = self.upgrades["ricochet_core"]
                obj.singularity_ready = "singularity_sling" in self.relics
            elif isinstance(obj, Mine):
                obj.thrown = 3.0
                obj.thrown_by_player = True
            elif isinstance(obj, Bullet):
                obj.friendly = True
                obj.thrown = 3.0
                obj.damage = max(120.0, obj.damage * 4.5) * self.damage_scale
            elif isinstance(obj, Enemy):
                obj.launched = 2.8
                obj.stun = max(obj.stun, 2.8)
            # Компромисс: +70% нагрева и мощная отдача назад
            self.beam_heat = min(100.0, self.beam_heat + 70.0)
            if self.beam_heat >= 100.0:
                self.beam_overheat = 1.8
            p.vel -= direction * 420.0
            self.rings.append(Ring(obj.pos, 130, ORANGE, 0.35, 5))
            self.burst(obj.pos, ORANGE, 28, 480, 0.48, 8)
            self.add_shake(0.42)
            self.add_hitstop(0.045)
            self.add_text(obj.pos + V(0, -38), "РЕЛЬСОВЫЙ РАЗГОН!", ORANGE, 1.28)
            self.sound.play("perfect_sling", 0)

        elif skill == "singularity_tether":
            tgt = V(clamp(self.aim.x, 120, WORLD_W - 120), clamp(self.aim.y, 120, WORLD_H - 120))
            self.tethers.append([tgt, 3.5, 3.5, 340.0])
            self.rings.append(Ring(tgt, 340, MAGENTA, 0.42, 4))
            self.add_text(tgt + V(0, -32), "ГРАВИ-ЯКОРЬ!", MAGENTA, 1.1)
            self.sound.play("well", 0)

        elif skill == "pd_interceptor":
            self.pd_drone_timer = 6.0
            self.pd_shot_cd = 0.0
            self.rings.append(Ring(p.pos, 120, GREEN, 0.35, 3))
            self.add_text(p.pos + V(0, -40), "ДРОН ПРО АКТИВЕН (6с)", GREEN, 1.05)
            self.sound.play("aegis", 0)

        return True

    def dash(self, move):
        return self.use_skill("space", move)

    def activate_aegis(self):
        return self.use_skill("defense")

    # ---------- главный тик обновления
    def trigger_graze(self, pos):
        """Механика Grazing: рискованный уворот ускоряет откаты всех 3 скилов и охлаждает луч."""
        p = self.player
        g_mult = 2.0 if self.upgrades["graze_overclock"] > 0 else 1.0
        self.skill_cd["space"] = max(0.0, self.skill_cd["space"] - 0.45 * g_mult)
        self.skill_cd["defense"] = max(0.0, self.skill_cd["defense"] - 0.85 * g_mult)
        self.skill_cd["special"] = max(0.0, self.skill_cd["special"] - 0.85 * g_mult)
        self.beam_heat = max(0.0, self.beam_heat - 14.0)
        if self.upgrades["predator_reactor"] > 0:
            p.shield = min(p.max_shield, p.shield + 8.0)
        self.score += int(45 * self.multiplier)
        self.graze_flash = 0.28
        self.graze_count += 1
        mid = (p.pos + pos) * 0.5
        self.burst(mid, CYAN, 7, 220, 0.24, 5)
        self.rings.append(Ring(p.pos, 46, GOLD, 0.20, 2))
        self.add_text(p.pos + V(0, -34), "УВОРОТ! +8 ЩИТ" if self.upgrades["predator_reactor"] > 0 else "УВОРОТ!", GOLD, 0.88)
        self.sound.play("graze", 0.08)

    def update(self, dt, move, aim, beam):
        self.aim = V(aim)
        self.time += dt
        self._trail_accum += dt
        if self._trail_accum >= TRAIL_SAMPLE_DT:
            self._trail_accum %= TRAIL_SAMPLE_DT
            self._trail_tick = True
        else:
            self._trail_tick = False
        self.well_pulse += dt
        self.damage_vignette = max(0.0, self.damage_vignette - dt * 1.6)
        self.vent_flash = max(0.0, self.vent_flash - dt)
        self.graze_flash = max(0.0, self.graze_flash - dt)
        self.laser_graze_cd = max(0.0, self.laser_graze_cd - dt)

        if self.beam_overheat > 0:
            self.beam_overheat = max(0.0, self.beam_overheat - dt)
            self.beam_heat = max(0.0, self.beam_heat - 55.6 * dt)
            self.beam_on = False
        else:
            self.beam_on = beam and not self.game_over

        if self.hitstop > 0:
            self.hitstop = max(0.0, self.hitstop - dt)
            self.shake = max(0.0, self.shake - 1.2 * dt)
            return

        if self.beam_on and self.held is None:
            target = self.find_grab_target()
            if target is not None:
                self.held = target
                target.held = True
                if isinstance(target, Asteroid):
                    target.thrown = 0.0
                    target.well = 0.0
                elif isinstance(target, Mine):
                    target.thrown = 0.0
                elif isinstance(target, Bullet):
                    target.thrown = 0.0
                    target.life = max(target.life, 2.5)
                elif isinstance(target, Enemy):
                    target.launched = 0.0
                    target.stun = max(target.stun, 1.6)
                arm = target.pos - self.player.pos
                self.held_prev_angle = math.atan2(arm.y, arm.x)
                self.sling_tension = 0.12 if isinstance(target, Bullet) else 0.0
                self.sound.play("grab")
        elif not self.beam_on and self.held is not None:
            self.release(throw=not self.game_over)

        # Таймеры активных скилов и парирования
        for sl in SKILL_SLOTS:
            self.skill_cd[sl] = max(0.0, self.skill_cd[sl] - dt)
        self.parry_window = max(0.0, self.parry_window - dt)
        self.siphon_cd = max(0.0, self.siphon_cd - dt)
        self.vent_boost_timer = max(0.0, self.vent_boost_timer - dt)

        # Нагрев и охлаждение генератора гравилуча (с учётом компромиссов модулей)
        if self.beam_overheat <= 0:
            if self.held is not None:
                heat_rate = (32.0 if self.sling_tension > 0.95 else 26.0) * self.heat_rate_mult
                self.beam_heat = min(100.0, self.beam_heat + heat_rate * dt)
                if self.beam_heat >= 100.0:
                    self.beam_overheat = 1.8
                    self.release(throw=False)
                    self.burst(self.player.pos, ORANGE, 20, 260, 0.45, 7)
                    self.rings.append(Ring(self.player.pos, 95, RED, 0.38, 3))
                    self.add_text(self.player.pos + V(0, -48), "ПЕРЕГРЕВ ЛУЧА!", RED, 1.2)
                    self.sound.play("overheat", 0.05)
            elif self.beam_on:
                self.beam_heat = min(100.0, self.beam_heat + 10.0 * self.heat_rate_mult * dt)
            else:
                self.beam_heat = max(0.0, self.beam_heat - 34.0 * dt)

        level = self.upgrades["chrono_grip"]
        scale = 1.0
        self.slow_active = False
        if level > 0:
            if self.held is not None and self.sling_tension >= 0.50 and self.slow_energy > 0:
                self.slow_active = True
                scale = 0.65 if level == 1 else 0.50
                self.slow_energy = max(0.0, self.slow_energy - dt / (2.0 + 0.6 * level))
            elif self.held is None:
                self.slow_energy = min(1.0, self.slow_energy + dt / 4.0)

        wdt = dt * scale
        steps = max(1, min(6, int(math.ceil(wdt * 90))))
        sdt = wdt / steps
        self.update_player(dt, move)
        if self.held is not None:
            self.update_held(dt)
        for _ in range(steps):
            self.apply_gravity(sdt)
            self.update_asteroids(sdt, dt / steps)
        self.update_shards(dt)
        self.update_mines(wdt)
        self.update_enemies(wdt)
        self.update_bullets(wdt)
        if not self.game_over:
            self.update_turret(dt)
            self.update_orbit_spheres(dt)
            self.update_spawning(wdt)
        self.update_effects(dt)

        self.asteroids = [a for a in self.asteroids if not a.dead]
        self.enemies = [e for e in self.enemies if not e.dead]
        self.bullets = [b for b in self.bullets if not b.dead]
        self.mines = [m for m in self.mines if not m.dead]
        self.shards = [s for s in self.shards if not s.dead]

    def check_gravity_assist(self, obj):
        """Гравитационный рикошет/рогатка об чёрную дыру: +38% скорости и +45% урона."""
        if getattr(obj, "grav_boosted", False) or getattr(obj, "held", False):
            return
        spd = obj.vel.length()
        if spd < 260:
            return
        to_obj = obj.pos - self.well_pos
        dist = to_obj.length()
        if not (self.well_radius + obj.radius + 14 <= dist <= self.well_radius + 190):
            return
        radial = to_obj / max(dist, 1.0)
        v_rad = abs(obj.vel.dot(radial))
        v_tan = math.sqrt(max(0.0, spd * spd - v_rad * v_rad))
        if v_tan > 220 and v_tan >= v_rad * 0.72:
            obj.grav_boosted = True
            new_spd = min(2150.0, spd * 1.38)
            obj.vel.scale_to_length(new_spd)
            self.rings.append(Ring(obj.pos, 110, VIOLET, 0.36, 4))
            self.burst(obj.pos, VIOLET, 22, 340, 0.45, 7)
            bh_pct = 75 if self.upgrades["bh_slingshot"] > 0 else 45
            self.add_text(obj.pos + V(0, -34), "ГРАВИ-РАЗГОН! +%d%%" % bh_pct, VIOLET, 1.18)
            self.sound.play("well", 0.08)

    def apply_gravity(self, sdt):
        for ast in self.asteroids:
            if ast.dead or ast.held:
                continue
            ast.vel += self.gravity(ast.pos) * sdt
            if ast.thrown > 0:
                self.check_gravity_assist(ast)
            delta = self.well_pos - ast.pos
            dist = delta.length()
            if 105 < dist < 760:
                radial = delta / dist
                outward = ast.vel.dot(radial)
                free_fall = math.sqrt(2 * GRAVITY_G * max(0.0, 1 / 340.0 - 1 / dist))
                if outward < -free_fall:
                    ast.vel -= radial * (outward + free_fall) * (1 - math.exp(-2.5 * sdt))
            if ast.pos.distance_to(self.well_pos) < self.well_radius + ast.radius + 14:
                ast.hp -= 24 * sdt
                if random.random() < 12 * sdt:
                    self.particles.append(Particle(ast.pos, from_angle(random.uniform(0, TAU), 100), 0.32, ORANGE, 5))
                to_core = ast.pos - self.well_pos
                gap = to_core.length() - (self.well_radius * 0.62 + ast.radius)
                if gap < 0:
                    normal = safe_norm(to_core)
                    ast.pos = self.well_pos + normal * (self.well_radius * 0.62 + ast.radius)
                    inward = ast.vel.dot(normal)
                    if inward < 0:
                        ast.vel -= normal * inward * 1.4

    def update_player(self, dt, move):
        """Плавное безлимитное движение, инерция и строгий реген щита."""
        p = self.player
        p.invuln = max(0.0, p.invuln - dt)
        p.dash_cooldown = max(0.0, p.dash_cooldown - dt)
        p.aegis_cooldown = max(0.0, p.aegis_cooldown - dt)
        p.aegis_time = max(0.0, p.aegis_time - dt)
        if p.aegis_time <= 0:
            p.aegis_hp = 0.0
        p.shield_delay = max(0.0, p.shield_delay - dt)
        p.hit_flash = max(0.0, p.hit_flash - dt)
        p.suppressed = max(0.0, p.suppressed - dt)
        if p.shield_delay <= 0 and not self.game_over:
            p.shield = min(p.max_shield, p.shield + self.shield_regen_rate * dt)
        if self.game_over:
            p.thrust = V(0, 0)
            return

        speed_bonus = 1.0
        if self.upgrades["heavy_gyro"] > 0:
            speed_bonus *= 0.85  # компромисс Тяжёлого гироскопа: -15% скорости полёта
        if self.vent_boost_timer > 0:
            speed_bonus *= 1.28
        max_speed = Player.BASE_MAX_SPEED * speed_bonus
        accel_rate = Player.BASE_ACCEL * speed_bonus

        raw_dir = safe_norm(move) if move.length_squared() > 0 else V(0, 0)
        p.input_smooth += (raw_dir - p.input_smooth) * (1.0 - math.exp(-15.0 * dt))
        if p.input_smooth.length_squared() < 0.002 and raw_dir.length_squared() == 0:
            p.input_smooth.update(0, 0)
        p.thrust = V(p.input_smooth)

        if p.dash_time > 0:
            p.dash_time -= dt
            p.vel *= math.exp(-3.4 * dt)
            self._ghost_accum += dt
            if self._ghost_accum >= GHOST_SAMPLE_DT:
                self._ghost_accum %= GHOST_SAMPLE_DT
                self.ghosts.append(Ghost(p.pos, p.angle, CYAN, 0.24))
                self.particles.append(Particle(p.pos, -p.vel * 0.2, 0.28, CYAN, 10, spark=True))
        else:
            self._ghost_accum = GHOST_SAMPLE_DT
            if p.thrust.length_squared() > 0.001:
                align = p.vel.dot(p.thrust) / max(p.vel.length(), 1.0) if p.vel.length_squared() > 100 else 1.0
                turn_boost = 1.35 if align < 0 else 1.0
                p.vel += p.thrust * (accel_rate * turn_boost) * dt
                p.vel *= math.exp(-Player.BASE_DRAG * dt)
            else:
                p.vel *= math.exp(-1.55 * dt)
            spd = p.vel.length()
            if spd > max_speed:
                excess = spd - max_speed
                p.vel.scale_to_length(max_speed + excess * math.exp(-6.5 * dt))

        p.pos += p.vel * dt

        side_vec = from_angle(p.angle + math.pi / 2)
        side_thrust = clamp(p.thrust.dot(side_vec), -1.0, 1.0)
        target_lean = side_thrust * 0.24
        p.lean += (target_lean - p.lean) * (1.0 - math.exp(-10.0 * dt))
        p.bank += (side_thrust - p.bank) * (1.0 - math.exp(-11.0 * dt))
        p.rcs_side = side_thrust

        for axis, limit in ((0, WORLD_W), (1, WORLD_H)):
            if p.pos[axis] < p.RADIUS:
                p.pos[axis] = p.RADIUS
                p.vel[axis] = abs(p.vel[axis]) * 0.45
            elif p.pos[axis] > limit - p.RADIUS:
                p.pos[axis] = limit - p.RADIUS
                p.vel[axis] = -abs(p.vel[axis]) * 0.45

        to_core = p.pos - self.well_pos
        gap = to_core.length() - (self.well_radius + p.RADIUS)
        if gap < 0:
            normal = safe_norm(to_core)
            p.pos = self.well_pos + normal * (self.well_radius + p.RADIUS)
            inward = p.vel.dot(normal)
            if inward < 0:
                p.vel -= normal * inward * 1.5
            if abs(inward) > 120:
                self.burst(p.pos, PURPLE, 8, 180, 0.3, 5)

        look = self.aim - p.pos
        if look.length_squared() > 4:
            target = math.atan2(look.y, look.x)
            p.angle += clamp(angle_diff(target, p.angle), -Player.TURN_RATE * dt, Player.TURN_RATE * dt)

        if p.thrust.length() > 0.12 and random.random() < 55 * dt:
            vel = -safe_norm(p.thrust) * random.uniform(210, 340) + p.vel * 0.45
            vel.rotate_ip(random.uniform(-14, 14))
            col = CYAN if random.random() < 0.5 else BLUE
            self.particles.append(Particle(p.pos - safe_norm(p.thrust) * 16, vel, 0.30, col, 7, spark=True))

        # Дым и искры при повреждении корпуса (HP < 45%)
        if p.hp < p.max_hp * 0.45 and not self.game_over:
            p.smoke_timer -= dt
            if p.smoke_timer <= 0:
                p.smoke_timer = random.uniform(0.06, 0.14)
                off = from_angle(random.uniform(0, TAU), random.uniform(3, 12))
                smoke_vel = p.vel * 0.25 + from_angle(random.uniform(0, TAU), random.uniform(25, 65))
                self.particles.append(Particle(p.pos + off, smoke_vel, random.uniform(0.35, 0.65), (95, 105, 120), random.uniform(6, 10), spark=False))
                if random.random() < 0.45:
                    spark_vel = p.vel * 0.3 + from_angle(random.uniform(0, TAU), random.uniform(110, 220))
                    self.particles.append(Particle(p.pos + off, spark_vel, random.uniform(0.18, 0.34), ORANGE, 5, spark=True))

        # Инверсионные следы с законцовок крыльев
        ang_vis = p.angle + p.lean * 0.55
        ca, sa = math.cos(ang_vis), math.sin(ang_vis)
        wing_y = 22.0 * (1.0 - 0.36 * abs(p.bank))
        left_tip = V(p.pos.x + (-13.0) * ca - (-wing_y) * sa, p.pos.y + (-13.0) * sa + (-wing_y) * ca)
        right_tip = V(p.pos.x + (-13.0) * ca - (wing_y) * sa, p.pos.y + (-13.0) * sa + (wing_y) * ca)
        if self._trail_tick:
            p.wing_trails[0].append(left_tip)
            p.wing_trails[1].append(right_tip)
            if len(p.wing_trails[0]) > 18:
                del p.wing_trails[0][0]
                del p.wing_trails[1][0]
            p.trail.append(V(p.pos))
            if len(p.trail) > 22:
                del p.trail[0]

    def update_shards(self, dt):
        p = self.player
        mag_r = self.magnet_radius
        for s in self.shards:
            if s.dead:
                continue
            s.life -= dt
            s.angle += s.spin * dt
            if s.life <= 0:
                s.dead = True
                continue
            if not self.game_over:
                delta = p.pos - s.pos
                dist = delta.length()
                if dist < p.RADIUS + 18:
                    self.collect_shard(s)
                    continue
                if dist < mag_r:
                    s.magnetized = True
                if s.magnetized:
                    pull = safe_norm(delta) * (760 + 520 * (1.0 - clamp(dist / mag_r, 0.0, 1.0)))
                    s.vel += (pull - s.vel) * (1.0 - math.exp(-10.0 * dt))
                else:
                    s.vel *= math.exp(-2.6 * dt)
            else:
                s.vel *= math.exp(-2.6 * dt)
            s.pos += s.vel * dt
            s.pos.x = clamp(s.pos.x, 30, WORLD_W - 30)
            s.pos.y = clamp(s.pos.y, 30, WORLD_H - 30)

    def update_orbit_spheres(self, dt):
        if "twin_orbit" not in self.relics:
            return
        self.orbit_angle += dt * 3.4
        p = self.player
        for i in range(2):
            pos = p.pos + from_angle(self.orbit_angle + i * math.pi, 68)
            for b in self.bullets:
                if not b.friendly and b.pos.distance_to(pos) < 22:
                    b.dead = True
                    self.burst(b.pos, ORANGE, 6, 160, 0.25, 5)
            # Реликвия «Кольцо ПРО» только перехватывает пули и не убивает врагов за игрока

    def update_held(self, dt):
        p, obj = self.player, self.held
        if obj is None or obj.dead:
            self.release(throw=False)
            return
        to_aim = self.aim - p.pos
        distance = clamp(to_aim.length(), 86, self.beam_range * 0.86)
        target = p.pos + safe_norm(to_aim) * distance
        suppress_mult = 0.60 if p.suppressed > 0 else 1.0
        mass = getattr(obj, "mass", 1.2)
        if self.upgrades["heavy_gyro"] > 0 and isinstance(obj, Asteroid) and obj.kind == "medium":
            mass = 1.0  # Тяжёлый гироскоп убирает потерю скорости раскрутки
        stiffness = 96 * suppress_mult / math.sqrt(max(0.5, mass))
        damping = 7.4 / (max(0.5, mass) ** 0.25)
        obj.vel += ((target - obj.pos) * stiffness - (obj.vel - p.vel) * damping) * dt
        if obj.vel.length() > 1680:
            obj.vel.scale_to_length(1680)

        # Перемещаем не-астероиды (мины, сферы, оглушённые враги) прямо в удержании
        if not isinstance(obj, Asteroid):
            obj.pos += obj.vel * dt
            if isinstance(obj, Enemy):
                obj.stun = max(obj.stun, 0.35)
                obj.angle += 8.0 * dt

        # Расчёт натяжения пращи (Sling Tension 0..100%) по угловой и тангенциальной скорости
        arm = obj.pos - p.pos
        arm_len = max(40.0, arm.length())
        cur_ang = math.atan2(arm.y, arm.x)
        omega = 0.0
        if self.held_prev_angle is not None and dt > 1e-5:
            omega = abs(angle_diff(cur_ang, self.held_prev_angle)) / dt
        self.held_prev_angle = cur_ang
        tan_vec = V(-arm.y / arm_len, arm.x / arm_len)
        v_tan = abs((obj.vel - p.vel).dot(tan_vec))
        drive = clamp((omega / 5.2) * 0.65 + (v_tan / 720.0) * 0.55, 0.0, 1.55)
        if drive > 0.22:
            self.sling_tension = min(1.0, self.sling_tension + (0.28 + 0.68 * drive) * dt)
        else:
            self.sling_tension = max(0.0, self.sling_tension - 0.32 * dt)

        if self.sling_tension >= 0.80 and random.random() < 32 * dt:
            col = CYAN if self.sling_tension <= 0.95 else GOLD
            self.particles.append(Particle(obj.pos, -obj.vel * 0.18, 0.22, col, 6, spark=True))

        if obj.pos.distance_to(p.pos) > self.beam_range * 1.45:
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
            if self.upgrades["plasma_wake"] > 0 and ast.thrown > 0 and not ast.held:
                ast.web.append((V(ast.pos), 0.58))
                if len(ast.web) > 28:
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
                in_field = ast.pos.distance_to(self.well_pos) < 820
                if speed > 40 and not in_field:
                    ast.vel *= math.exp(-(0.55 + 0.45 * ast.friction) * step)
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
                    other = 1 - axis
                    ast.vel[other] *= (1 - 0.35 * ast.friction)
                    ast.spin += ast.vel[other] * 0.004 * (1 if ast.vel[other] > 0 else -1)
                    if impact > 520:
                        self.burst(ast.pos, ast.color, 10, 220, 0.4, 6)
                        self.sound.play("hit", 0.1)
                        if ast.kind == "volatile":
                            ast.hp = 0
            if self._trail_tick:
                if ast.held or ast.thrown > 0 or ast.vel.length_squared() > 280 * 280:
                    ast.trail.append(V(ast.pos))
                    if len(ast.trail) > 15:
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
        level = self.upgrades["grav_well_mod"]
        radius = self.WELL_RADIUS
        for enemy in self.enemies:
            if enemy.dead or enemy.warp > 0:
                continue
            delta = ast.pos - enemy.pos
            dist_sq = delta.length_squared()
            if dist_sq > radius * radius or dist_sq < 1:
                continue
            dist = math.sqrt(dist_sq)
            pull = (1 - dist / radius) * (620 + 190 * level)
            resistance = 0.14 if isinstance(enemy, Boss) else (0.35 if isinstance(enemy, MiniBoss) else 1.0)
            enemy.vel += delta / dist * pull * dt * resistance
            if not isinstance(enemy, (Boss, MiniBoss)):
                enemy.stun = max(enemy.stun, 0.12)
        for other in self.asteroids:
            if other is ast or other.dead or other.held:
                continue
            delta = ast.pos - other.pos
            dist_sq = delta.length_squared()
            if 1 < dist_sq < (radius * 0.8) ** 2:
                other.vel += delta / math.sqrt(dist_sq) * (280 / other.mass) * dt
        if random.random() < 18 * dt:
            self.particles.append(
                Particle(ast.pos + from_angle(random.uniform(0, TAU), radius),
                         from_angle(random.uniform(0, TAU), 60), 0.4, PURPLE, 5)
            )

    def asteroid_vs_enemies(self, ast):
        """Перебалансированная формула броска: мелкие камни не ваншотят, важна раскрутка и масса."""
        for enemy in self.enemies:
            if enemy.dead or enemy.warp > 0:
                continue
            offset = enemy.pos - ast.pos
            reach = enemy.radius + ast.radius
            if enemy.kind == "shielder" and self.shield_blocks(enemy, ast.pos):
                reach += 11
            if offset.length_squared() > reach * reach:
                continue
            normal = safe_norm(offset)
            speed = (ast.vel - enemy.vel).length()
            closing = (ast.vel - enemy.vel).dot(normal)
            attacking = (ast.thrown > 0 or ast.held) and speed > 240
            if attacking and id(enemy) not in ast.hit_cooldown:
                ast.hit_cooldown[id(enemy)] = 0.44
                if ast.kind == "volatile":
                    self.explode(ast)
                    return
                heavy = ast.kind == "medium"
                t_mult = ast.tension_mult if ast.thrown > 0 else 0.60
                bh_bonus = 1.75 if self.upgrades["bh_slingshot"] > 0 else 1.45
                grav_mult = bh_bonus if ast.grav_boosted else 1.0
                pierce_hit = heavy or ast.perfect_sling or ast.grav_boosted or ast.rail_shot
                raw_damage = max(0.0, speed - 180.0) * 0.042 * (ast.mass ** 0.58) * self.damage_scale * t_mult * grav_mult
                dealt = self.damage_enemy(enemy, raw_damage, source=ast.pos, pierce=pierce_hit)
                if dealt > 0:
                    self.add_combo(speed)
                    self.score += int(dealt * self.multiplier)
                    is_crit = ast.perfect_sling or ast.grav_boosted or ast.rail_shot
                    dmg_col = ORANGE if ast.rail_shot else (VIOLET if ast.grav_boosted else (GOLD if (ast.perfect_sling or heavy) else (CYAN if enemy.shield > 0 else WHITE)))
                    label = "%d!" % max(1, int(dealt)) if is_crit else "%d" % max(1, int(dealt))
                    self.add_text(enemy.pos + V(0, -28), label, dmg_col, 1.38 if is_crit else (1.22 if heavy else 1.0))
                    if ast.perfect_sling:
                        self.add_hitstop(0.045)
                        self.rings.append(Ring(enemy.pos, 82, GOLD, 0.28, 3))
                    # Нестабильный конденсатор добавляет цепную молнию на Сверхброске
                    cap_jumps = (1 + self.upgrades["unstable_cap"]) if (ast.perfect_sling and self.upgrades["unstable_cap"] > 0) else 0
                    self.chain_lightning(enemy, bonus_jumps=cap_jumps)
                    if ast.grav_boosted and self.upgrades["bh_slingshot"] > 0:
                        self.nova(V(enemy.pos), 170, raw_damage * 0.32, ast)
                    if ast.singularity_ready:
                        ast.singularity_ready = False
                        self.rings.append(Ring(enemy.pos, 200, MAGENTA, 0.45, 5))
                        self.burst(enemy.pos, MAGENTA, 30, 400, 0.52, 9)
                        for near in list(self.enemies):
                            if near is not enemy and not near.dead and near.pos.distance_to(enemy.pos) < 200:
                                self.damage_enemy(near, raw_damage * 0.35, source=enemy.pos, pierce=True)
                    resistance = 0.14 if isinstance(enemy, Boss) else (0.32 if isinstance(enemy, MiniBoss) else 1.0)
                    enemy.vel += normal * min(520, speed * 0.38 * ast.mass ** 0.5) * resistance
                    if not isinstance(enemy, (Boss, MiniBoss)):
                        enemy.stun = max(enemy.stun, 0.28)
                    self.add_shake(min(0.55, speed * ast.mass / 4800))
                    if speed > 660 or heavy:
                        self.add_hitstop(0.03)
                    self.burst(ast.pos + normal * ast.radius, ast.color, 18, 340, 0.48, 8)
                    self.sound.play("hit")
                    # Рикошетный вектор: отскок камня в ближайшего врага с 80% скорости
                    if ast.ricochets > 0 and ast.thrown > 0:
                        others = [e for e in self.enemies if e is not enemy and not e.dead and e.warp <= 0 and e.pos.distance_to(ast.pos) < 520]
                        if others:
                            nxt = min(others, key=lambda e: e.pos.distance_squared_to(ast.pos))
                            ast.vel = safe_norm(nxt.pos - ast.pos) * max(560.0, speed * 0.80)
                            ast.ricochets -= 1
                            ast.thrown = max(ast.thrown, 1.6)
                            self.rings.append(Ring(ast.pos, 52, CYAN, 0.22, 2))
                        else:
                            ast.vel *= 0.65 if heavy else 0.34
                    else:
                        ast.vel *= 0.65 if heavy else 0.34
                    ast.hp -= speed * 0.034
                    # Осколочный резонанс: разрушенный об врага камень разлетается на бронебойные осколки
                    sh_lvl = self.upgrades["shatter_res"]
                    if ast.hp <= 0 and sh_lvl > 0:
                        shard_n = 4 + 2 * (sh_lvl - 1)
                        for si in range(shard_n):
                            ang = si * TAU / shard_n + random.uniform(-0.2, 0.2)
                            sb = Bullet(ast.pos, from_angle(ang, 920), 26.0 * self.damage_scale, friendly=True, color=ORANGE, radius=6, life=0.85)
                            sb.thrown = 0.85
                            self.bullets.append(sb)
                        self.rings.append(Ring(ast.pos, 95, ORANGE, 0.28, 3))
                else:
                    ast.vel = ast.vel.reflect(normal) * 0.55 if closing > 0 else ast.vel
                    ast.hp -= speed * 0.024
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
        if closing > 290 and p.dash_time <= 0:
            if ast.kind == "volatile":
                self.explode(ast)
            else:
                self.hurt_player(min(28, closing * 0.032 * math.sqrt(ast.mass)), ast.pos, "СТОЛКНОВЕНИЕ С АСТЕРОИДОМ")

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
                if abs(b.pos.x - a.pos.x) > reach:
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
                tangent_speed = relative.dot(tangent)
                friction = 0.18 * abs(impulse)
                slip = clamp(-tangent_speed / (inv_a + inv_b), -friction, friction)
                a.vel -= tangent * slip * inv_a
                b.vel += tangent * slip * inv_b
                if closing > 220:
                    point = a.pos + normal * a.radius
                    self.burst(point, WHITE, 8, 220, 0.35, 5)
                    self.sound.play("hit", 0.12)
                    a.hp -= closing * 0.025
                    b.hp -= closing * 0.025
                    if closing > 440:
                        for rock in (a, b):
                            if rock.kind == "volatile":
                                rock.hp = 0

    # ---------- обновление всех классов врагов
    def fire_enemy_bolt(self, pos, angle, speed, damage, color=RED, radius=6, homing=0.0, catchable=False):
        spd = speed * self.diff["proj_speed"]
        self.bullets.append(
            Bullet(pos, from_angle(angle, spd), damage, friendly=False, color=color, radius=radius, homing=homing, catchable=catchable)
        )

    def incoming_rock_threat(self, pos, radius, lookahead=320.0):
        """Возвращает ближайший летящий прямо на цель астероид/мину/снаряд."""
        best, best_t = None, 1e9
        for obj in list(self.asteroids) + [m for m in self.mines if m.thrown_by_player]:
            if obj.dead or obj.held:
                continue
            spd = obj.vel.length()
            if spd < 300:
                continue
            to_me = pos - obj.pos
            dist = to_me.length()
            if dist > lookahead or dist < 1:
                continue
            v_dir = obj.vel / spd
            proj = to_me.dot(v_dir)
            if proj <= 0:
                continue
            perp_sq = to_me.length_squared() - proj * proj
            danger_r = radius + obj.radius + 44
            if perp_sq < danger_r * danger_r:
                t_hit = proj / spd
                if t_hit < best_t:
                    best, best_t = obj, t_hit
        return best

    def handle_launched_enemy(self, enemy, dt):
        """Живой снаряд: запущенный пращой оглушённый враг бьёт союзников (x2 урон + пробитие щита)."""
        enemy.launched = max(0.0, enemy.launched - dt)
        enemy.angle += 10.0 * dt
        self.check_gravity_assist(enemy)
        if self._trail_tick:
            enemy.trail.append(V(enemy.pos))
            if len(enemy.trail) > 14:
                del enemy.trail[0]
        for k in list(enemy.hit_cooldown):
            enemy.hit_cooldown[k] -= dt
            if enemy.hit_cooldown[k] <= 0:
                del enemy.hit_cooldown[k]
        spd = enemy.vel.length()
        if spd < 200:
            return
        for other in list(self.enemies):
            if other is enemy or other.dead or other.warp > 0 or id(other) in enemy.hit_cooldown:
                continue
            if enemy.pos.distance_to(other.pos) < enemy.radius + other.radius + 4:
                enemy.hit_cooldown[id(other)] = 0.45
                grav_mult = 1.45 if enemy.grav_boosted else 1.0
                raw = max(35.0, (spd - 150.0) * 0.055) * self.damage_scale * enemy.tension_mult * grav_mult
                dealt = self.damage_enemy(other, raw * 2.0, source=enemy.pos, pierce=True, shield_mult=2.2)
                self.damage_enemy(enemy, raw * 0.65, source=other.pos, pierce=True)
                self.add_combo(spd)
                self.score += int(dealt * self.multiplier)
                self.add_text(other.pos + V(0, -34), "ЖИВОЙ СНАРЯД %d!" % max(1, int(dealt)), ORANGE, 1.32)
                self.rings.append(Ring(other.pos, 95, ORANGE, 0.32, 4))
                self.burst(other.pos, ORANGE, 24, 380, 0.48, 8)
                self.add_hitstop(0.045)
                self.add_shake(0.32)
                self.sound.play("hit")
                enemy.vel *= 0.35
                enemy.launched = 0.0
                break

    def update_enemies(self, dt):
        """Тактический ИИ эскадрильи: FSM (approach -> flank/orbit -> telegraph -> attack -> reposition) + separation."""
        p = self.player
        for enemy in self.enemies:
            if enemy.dead:
                continue
            # Стазис-купол: замедление врагов на 75% внутри сферы
            in_stasis = any(enemy.pos.distance_squared_to(cf[0]) < cf[3] * cf[3] for cf in self.chrono_fields)
            edt = dt * (0.25 if in_stasis else 1.0)

            enemy.flash = max(0.0, enemy.flash - dt)
            enemy.telegraph = max(0.0, enemy.telegraph - edt)
            enemy.evade_cd = max(0.0, enemy.evade_cd - edt)
            enemy.emp_disabled = max(0.0, enemy.emp_disabled - dt)
            enemy.vuln_mark = max(0.0, enemy.vuln_mark - dt)
            if enemy.warp > 0:
                enemy.warp -= dt
                continue
            if enemy.held:
                continue

            enemy.shield_delay = max(0.0, enemy.shield_delay - edt)
            if enemy.elite_mod == "shield_regen" and enemy.shield_delay <= 0 and enemy.shield < enemy.max_shield:
                enemy.shield = min(enemy.max_shield, enemy.shield + 7.5 * edt)

            # Приманка-голограмма переагривает снайперов и камикадзе
            tgt_pos = p.pos
            if self.decoys and enemy.kind in ("sniper", "kamikaze"):
                tgt_pos = self.decoys[0][0]
            to_player = tgt_pos - enemy.pos
            if enemy.emp_disabled > 0:
                enemy.cooldown = max(enemy.cooldown, 0.35)
                enemy.secondary_cd = max(enemy.secondary_cd, 0.35)
                enemy.aim_time = 0.0
                enemy.burst_left = 0
            distance = to_player.length()
            direction = safe_norm(to_player)
            facing = math.atan2(direction.y, direction.x)
            enemy.cooldown -= dt
            enemy.secondary_cd -= dt
            enemy.ai_timer -= dt

            if enemy.launched > 0:
                self.handle_launched_enemy(enemy, dt)
                enemy.stun = max(0.0, enemy.stun - dt)
                enemy.vel *= math.exp(-0.9 * dt)
            elif isinstance(enemy, Boss):
                self.update_boss(enemy, dt)
            elif isinstance(enemy, MiniBoss):
                self.update_miniboss(enemy, dt, direction, distance, facing)
            elif enemy.stun > 0:
                enemy.stun -= dt
                enemy.vel *= math.exp(-2.2 * dt)
                if enemy.kind == "sniper":
                    enemy.aim_time = 0.0
                if enemy.kind == "kamikaze":
                    enemy.charge = 0.0
            elif enemy.kind == "interceptor":
                self.update_interceptor(enemy, edt, direction, distance)
            elif enemy.kind == "kamikaze":
                self.update_kamikaze(enemy, edt, direction, distance)
            elif enemy.kind == "sniper":
                self.update_sniper(enemy, edt, direction, distance, facing)
            elif enemy.kind == "shielder":
                self.update_shielder(enemy, edt, direction, distance, facing)
            elif enemy.kind == "gunship":
                self.update_gunship(enemy, edt, direction, distance, facing)
            elif enemy.kind == "suppressor":
                self.update_suppressor(enemy, edt, direction, distance, facing)

            if enemy.kind not in ("shielder", "gunship", "miniboss", "boss") and enemy.launched <= 0 and not self.game_over:
                enemy.vel += gravity_accel(enemy.pos, self.well_pos, GRAVITY_G * 0.40) * dt

            # Плавное разделение (separation), чтобы эскадрилья окружала игрока, а не слипалась
            if enemy.launched <= 0:
                sep = V(0, 0)
                for other in self.enemies:
                    if other is enemy or other.dead or other.warp > 0 or other.held:
                        continue
                    gap = enemy.pos - other.pos
                    sep_r = enemy.radius * 2.6 + other.radius + 26
                    d_sq = gap.length_squared()
                    if 0.1 < d_sq < sep_r * sep_r:
                        d = math.sqrt(d_sq)
                        weight = (1.0 - d / sep_r) ** 1.5
                        sep += (gap / d) * weight
                if sep.length_squared() > 0:
                    enemy.vel += sep * (340 if isinstance(enemy, (Boss, MiniBoss)) else 560) * dt

            enemy.pos += enemy.vel * dt
            enemy.pos.x = clamp(enemy.pos.x, enemy.radius, WORLD_W - enemy.radius)
            enemy.pos.y = clamp(enemy.pos.y, enemy.radius, WORLD_H - enemy.radius)
            core = enemy.pos - self.well_pos
            if core.length() < self.well_radius + enemy.radius:
                enemy.pos = self.well_pos + safe_norm(core) * (self.well_radius + enemy.radius)

            reach = enemy.radius + p.RADIUS
            if not self.game_over and enemy.launched <= 0 and enemy.pos.distance_squared_to(p.pos) < reach * reach:
                if enemy.kind == "kamikaze":
                    if not enemy.dead:
                        enemy.dead = True
                        self.score += int(enemy.score * self.multiplier)
                        self.kamikaze_blast(enemy.pos)
                    continue
                damage = {
                    "interceptor": 24, "sniper": 18, "shielder": 28,
                    "gunship": 30, "suppressor": 22, "miniboss": 32, "boss": 36,
                }.get(enemy.kind, 24)
                if self.hurt_player(damage, enemy.pos, "ТАРАН ПРОТИВНИКА (" + enemy.kind.upper() + ")"):
                    if not isinstance(enemy, (Boss, MiniBoss)):
                        enemy.vel = safe_norm(enemy.pos - p.pos) * 360
                        enemy.stun = 0.55
                if isinstance(enemy, (Boss, MiniBoss)):
                    normal = safe_norm(p.pos - enemy.pos)
                    p.pos = enemy.pos + normal * reach

    def update_interceptor(self, enemy, dt, direction, distance):
        """FSM Перехватчика: approach -> flank (клещи) -> telegraph -> attack -> reposition + уклон от камней!"""
        p = self.player
        side = V(-direction.y, direction.x) * enemy.flank_sign

        if enemy.ai_state != "evade" and enemy.evade_cd <= 0:
            threat = self.incoming_rock_threat(enemy.pos, enemy.radius, lookahead=310.0)
            if threat is not None:
                v_dir = safe_norm(threat.vel)
                perp = V(-v_dir.y, v_dir.x)
                sign = 1.0 if (enemy.pos - threat.pos).dot(perp) >= 0 else -1.0
                enemy.evade_dir = perp * sign
                enemy.ai_state = "evade"
                enemy.ai_timer = 0.26
                enemy.evade_cd = 2.4
                enemy.vel = enemy.evade_dir * 660 * enemy.speed_mult
                self.ghosts.append(Ghost(enemy.pos, enemy.angle, RED, 0.24))
                self.burst(enemy.pos, RED, 8, 220, 0.25, 5)
                return

        if enemy.ai_state == "evade":
            enemy.vel *= math.exp(-3.2 * dt)
            if enemy.ai_timer <= 0:
                enemy.ai_state = "flank"
                enemy.ai_timer = 1.4
                enemy.flank_sign = -enemy.flank_sign
            return

        edge_kite = self.player_edge_pressure()
        if enemy.ai_state == "approach":
            inward = safe_norm(V(WORLD_W / 2, WORLD_H / 2) - p.pos) * (170 if edge_kite else 0)
            flank_pt = p.pos + side * (190 if edge_kite else 240) - direction * 50 + inward
            wanted = safe_norm(flank_pt - enemy.pos) * (465 if edge_kite else 380) * enemy.speed_mult
            if distance < 390:
                enemy.ai_state = "flank"
                enemy.ai_timer = random.uniform(1.1, 1.8)
        elif enemy.ai_state == "flank":
            radial_push = 140 if distance > 340 else (-130 if distance < 210 else 0)
            wanted = (side * 335 + direction * radial_push) * enemy.speed_mult
            if enemy.cooldown <= 0 and 160 < distance < 620 and not self.game_over:
                enemy.ai_state = "telegraph"
                enemy.ai_timer = 0.26
                enemy.telegraph = 0.26
            elif enemy.ai_timer <= 0:
                enemy.ai_state = "reposition"
                enemy.ai_timer = 0.9
                enemy.flank_sign = -enemy.flank_sign
        elif enemy.ai_state == "telegraph":
            wanted = side * 140 * enemy.speed_mult
            if enemy.ai_timer <= 0:
                enemy.ai_state = "attack"
                enemy.burst_left = 3 if enemy.elite_mod == "double_salvo" else 2
                enemy.burst_timer = 0.0
                enemy.cooldown = random.uniform(2.1, 3.0) * self.diff["attack_gap"]
        elif enemy.ai_state == "attack":
            wanted = side * 190 * enemy.speed_mult
            if enemy.burst_left > 0:
                enemy.burst_timer -= dt
                if enemy.burst_timer <= 0 and not self.game_over:
                    enemy.burst_left -= 1
                    enemy.burst_timer = 0.15
                    proj_spd = 540 * self.diff["proj_speed"]
                    aim_pt = predict_aim(enemy.pos, p.pos, p.vel, proj_spd, 0.58)
                    ang = math.atan2(aim_pt.y - enemy.pos.y, aim_pt.x - enemy.pos.x)
                    self.fire_enemy_bolt(enemy.pos + from_angle(ang, enemy.radius + 4), ang, 540, 18, RED, 6)
                    self.sound.play("enemy_shot", 0.09)
            else:
                enemy.ai_state = "reposition"
                enemy.ai_timer = random.uniform(0.85, 1.35)
                enemy.flank_sign = -enemy.flank_sign
        else:
            wanted = (-direction * 150 + side * 310) * enemy.speed_mult
            if enemy.ai_timer <= 0:
                enemy.ai_state = "approach" if distance > 420 else "flank"
                enemy.ai_timer = 1.4

        enemy.vel += (wanted - enemy.vel) * (1.0 - math.exp(-2.8 * dt))
        if enemy.ai_state in ("telegraph", "attack"):
            enemy.angle = math.atan2(direction.y, direction.x)
        elif enemy.vel.length_squared() > 100:
            enemy.angle = math.atan2(enemy.vel.y, enemy.vel.x)

    def update_shielder(self, enemy, dt, direction, distance, facing):
        """FSM Щитоносца: прикрывает хрупких союзников и разворачивает щит навстречу летящим камням!"""
        threat = self.incoming_rock_threat(enemy.pos, enemy.radius + 40, lookahead=440.0)
        if threat is not None:
            to_rock = threat.pos - enemy.pos
            target_ang = math.atan2(to_rock.y, to_rock.x)
            turn = 3.8 * dt
        else:
            target_ang = facing
            turn = 1.85 * dt
        enemy.angle += clamp(angle_diff(target_ang, enemy.angle), -turn, turn)

        ally_to_guard = None
        best_d = 420.0
        for other in self.enemies:
            if other is enemy or other.dead or other.warp > 0:
                continue
            if other.kind in ("sniper", "suppressor", "gunship"):
                d = other.pos.distance_to(enemy.pos)
                if d < best_d:
                    best_d = d
                    ally_to_guard = other

        if ally_to_guard is not None and distance > 240:
            guard_pt = ally_to_guard.pos + safe_norm(self.player.pos - ally_to_guard.pos) * 115
            wanted = safe_norm(guard_pt - enemy.pos) * 155 * enemy.speed_mult
            enemy.ai_state = "flank"
        else:
            wanted = direction * 135 * enemy.speed_mult
            enemy.ai_state = "approach"

        enemy.vel += (wanted - enemy.vel) * (1.0 - math.exp(-2.0 * dt))

        if enemy.cooldown <= 0 and distance < 275 and not self.game_over:
            enemy.ai_state = "attack"
            enemy.cooldown = 3.0 * self.diff["attack_gap"]
            self.rings.append(Ring(enemy.pos, 185, YELLOW, 0.38, 4))
            self.burst(enemy.pos, YELLOW, 16, 260, 0.4, 6)
            self.sound.play("well", 0.12)
            count = 8 if enemy.elite_mod == "double_salvo" else 5
            for i in range(count):
                ang = enemy.angle + (i - (count - 1) / 2) * 0.34
                self.fire_enemy_bolt(enemy.pos + from_angle(ang, enemy.radius + 6), ang, 400, 22, YELLOW, 7)

    def update_gunship(self, enemy, dt, direction, distance, facing):
        """FSM Тяжёлого штурмовика: approach -> orbit -> telegraph -> подавляющий веер -> reposition."""
        p = self.player
        side = V(-direction.y, direction.x) * enemy.flank_sign

        if enemy.ai_state == "telegraph":
            wanted = side * 50 * enemy.speed_mult
            if enemy.ai_timer <= 0:
                enemy.ai_state = "attack"
                enemy.burst_left = 2
                enemy.burst_timer = 0.0
                enemy.cooldown = random.uniform(2.5, 3.4) * self.diff["attack_gap"]
        elif enemy.ai_state == "attack":
            wanted = side * 65 * enemy.speed_mult
            if enemy.burst_left > 0:
                enemy.burst_timer -= dt
                if enemy.burst_timer <= 0 and not self.game_over:
                    enemy.burst_left -= 1
                    enemy.burst_timer = 0.24
                    proj_spd = 490 * self.diff["proj_speed"]
                    aim_pt = predict_aim(enemy.pos, p.pos, p.vel, proj_spd, 0.55)
                    base_ang = math.atan2(aim_pt.y - enemy.pos.y, aim_pt.x - enemy.pos.x)
                    spread = (-0.22, 0.0, 0.22) if enemy.elite_mod != "double_salvo" else (-0.28, -0.09, 0.09, 0.28)
                    for idx, off in enumerate(spread):
                        ang = base_ang + off
                        is_heavy_orb = (off == 0.0) or (idx == 1 and len(spread) == 4)
                        self.fire_enemy_bolt(
                            enemy.pos + from_angle(ang, enemy.radius + 6), ang,
                            430 if is_heavy_orb else 500,
                            23 if is_heavy_orb else 19,
                            GOLD if is_heavy_orb else ORANGE,
                            10 if is_heavy_orb else 7,
                            catchable=is_heavy_orb,
                        )
                    self.sound.play("enemy_shot", 0.08)
            else:
                enemy.ai_state = "reposition"
                enemy.ai_timer = random.uniform(1.0, 1.6)
                enemy.flank_sign = -enemy.flank_sign
        elif enemy.ai_state == "reposition":
            wanted = (side * 155 + direction * (80 if distance > 480 else -70)) * enemy.speed_mult
            if enemy.ai_timer <= 0:
                enemy.ai_state = "orbit"
                enemy.ai_timer = 1.6
        else:
            if distance < 320:
                wanted = (-direction * 115 + side * 105) * enemy.speed_mult
                enemy.ai_state = "orbit"
            elif distance > 540:
                wanted = (direction * 165 + side * 45) * enemy.speed_mult
                enemy.ai_state = "approach"
            else:
                wanted = side * 125 * enemy.speed_mult
                enemy.ai_state = "orbit"
            gun_range = 960 if self.player_edge_pressure() else 740
            if enemy.cooldown <= 0 and distance < gun_range and not self.game_over:
                enemy.ai_state = "telegraph"
                enemy.ai_timer = 0.34
                enemy.telegraph = 0.34

        enemy.vel += (wanted - enemy.vel) * (1.0 - math.exp(-1.8 * dt))
        enemy.angle += clamp(angle_diff(facing, enemy.angle), -2.4 * dt, 2.4 * dt)

    def update_suppressor(self, enemy, dt, direction, distance, facing):
        """FSM Грави-подавителя: держит ауру подавления и запускает перехватываемые самонаводящиеся сферы."""
        side = V(-direction.y, direction.x) * enemy.flank_sign
        if distance < 250:
            wanted = -direction * 145 + side * 140
            enemy.ai_state = "reposition"
        elif distance > 440:
            wanted = direction * 195 + side * 40
            enemy.ai_state = "approach"
        else:
            wanted = side * 155
            enemy.ai_state = "orbit"
        enemy.vel += (wanted * enemy.speed_mult - enemy.vel) * (1.0 - math.exp(-2.1 * dt))
        enemy.angle = facing

        if distance < self.SUPPRESS_RADIUS and not self.game_over:
            self.player.suppressed = max(self.player.suppressed, 0.25)

        if enemy.cooldown <= 0 and distance < 760 and not self.game_over:
            enemy.ai_state = "attack"
            enemy.cooldown = random.uniform(2.8, 3.8) * self.diff["attack_gap"]
            orbs = 2 if enemy.elite_mod == "double_salvo" else 1
            for i in range(orbs):
                ang = facing + (i - (orbs - 1) / 2) * 0.45
                self.fire_enemy_bolt(
                    enemy.pos + from_angle(ang, enemy.radius + 8), ang, 310, 22, VIOLET, 10, homing=2.3, catchable=True
                )
            self.rings.append(Ring(enemy.pos, 75, VIOLET, 0.35, 2))
            self.sound.play("well", 0.12)

    def update_miniboss(self, mb, dt, direction, distance, facing):
        """Мини-босс: чередует веер плазмы, самонаводящиеся сферы и прицельный лазер."""
        p = self.player
        side = V(-direction.y, direction.x) * mb.strafe
        forward = 135 if distance > 480 else (-95 if distance < 270 else 0)
        wanted = direction * forward + side * 105
        mb.vel += (wanted * mb.speed_mult - mb.vel) * (1.0 - math.exp(-1.8 * dt))

        if mb.aim_time > 0:
            mb.vel *= math.exp(-3.5 * dt)
            mb.aim_time -= dt
            if mb.aim_time > 0.35:
                mb.aim_angle += clamp(angle_diff(facing, mb.aim_angle), -2.2 * dt, 2.2 * dt)
            mb.angle = mb.aim_angle
            if mb.aim_time <= 0:
                start = mb.pos + from_angle(mb.aim_angle, mb.radius + 6)
                end, blocker = self.beam_end(start, mb.aim_angle, 1300)
                self.arcs.append([[V(start), V(end)], 0.24])
                if isinstance(blocker, Asteroid):
                    blocker.hp -= 28
                if segment_hit(start, end, p.pos, PLAYER_HITBOX_R + 3) is not None:
                    self.hurt_player(32, mb.pos, "ЛУЧ МИНИ-БОССА")
                self.burst(end, mb.color, 12, 260)
                self.sound.play("laser", 0)
                mb.cooldown = 2.0 * self.diff["attack_gap"]
            return

        mb.angle = facing
        if mb.cooldown <= 0 and not self.game_over:
            mb.attack_cycle = (mb.attack_cycle + 1) % 3
            if mb.attack_cycle == 0:
                # Веер из 7 плазменных зарядов
                for i in range(7):
                    ang = facing + (i - 3) * 0.16
                    self.fire_enemy_bolt(mb.pos + from_angle(ang, mb.radius + 8), ang, 480, 22, mb.color, 8)
                self.sound.play("enemy_shot", 0)
                mb.cooldown = 2.1 * self.diff["attack_gap"]
            elif mb.attack_cycle == 1:
                # 2 самонаводящиеся сферы
                for off in (-0.5, 0.5):
                    self.fire_enemy_bolt(mb.pos + from_angle(facing + off, mb.radius + 8), facing + off, 320, 24, VIOLET, 11, homing=2.4, catchable=True)
                self.sound.play("well", 0)
                mb.cooldown = 2.2 * self.diff["attack_gap"]
            else:
                # Телеграфированный лазер
                mb.aim_time = 1.15 * self.diff["warning"]
                mb.aim_angle = facing
                mb.strafe = -mb.strafe
                self.sound.play("charge", 0)

    # ---------- полноценные боссы (3 фазы, фазовый щит, броня 45%+ вне окна ядра)
    def sync_boss_phase(self, boss):
        ratio = boss.hp / boss.max_hp
        phase = 3 if ratio <= 0.34 else (2 if ratio <= 0.68 else 1)
        if phase <= boss.phase:
            return
        boss.phase = phase
        boss.phase_flash = 1.4
        boss.attack = None
        boss.recovery = 0.0
        boss.cooldown = 1.15 * self.diff["attack_gap"]
        boss.vel.update(0, 0)
        # Фазовый щит восстанавливается на переходе фазы!
        boss.shield = boss.max_shield * (0.85 if phase == 2 else 1.0)
        self.spawn_debris(boss.pos, boss.color, count=14, speed=460, size=14.0, life=1.45)
        self.burst(boss.pos, GOLD, 28, 420, 0.85, 9)
        self.rings.append(Ring(boss.pos, 260, boss.color, 0.8, 6))
        self.add_text(boss.pos + V(0, -110), "ФАЗА %d — ЩИТ АКТИВИРОВАН" % phase, boss.color, 1.35)
        self.add_hitstop(0.06)
        self.add_shake(0.50)
        self.sound.play("charge", 0.2)

    def boss_laser_angles(self, boss):
        if boss.variant == "singularity":
            count = 4 if boss.phase < 3 else 6
            return [boss.attack_angle + i * TAU / count for i in range(count)]
        offsets = (-0.22, 0.0, 0.22) if boss.phase == 3 else ((-0.12, 0.12) if boss.phase == 2 else (0.0,))
        return [boss.attack_angle + offset for offset in offsets]

    def begin_boss_attack(self, boss):
        if boss.variant == "sentinel":
            sequence = ("laser", "barrage", "pulse", "mines", "summon")
        elif boss.variant == "ravager":
            sequence = ("charge", "barrage", "pulse", "summon")
        else:
            sequence = ("vortex", "laser", "barrage", "summon")
        attack = sequence[boss.attack_index % len(sequence)]
        boss.attack_index += 1
        if attack == "summon" and boss.phase == 1:
            attack = sequence[0]
        boss.attack = "warn_" + attack
        boss.warning_duration = max(0.72, (1.22 - 0.14 * (boss.phase - 1)) * self.diff["warning"])
        boss.attack_timer = boss.warning_duration
        boss.attack_origin = V(boss.pos)
        boss.attack_target = self.player.pos + self.player.vel * 0.32
        direction = safe_norm(boss.attack_target - boss.pos)
        boss.attack_angle = math.atan2(direction.y, direction.x)
        if attack == "charge":
            distance = min(880, max(300, boss.pos.distance_to(boss.attack_target) + 140))
            target = boss.pos + direction * distance
            target.x = clamp(target.x, boss.radius, WORLD_W - boss.radius)
            target.y = clamp(target.y, boss.radius, WORLD_H - boss.radius)
            boss.attack_target = target
            delta = target - boss.pos
            boss.attack_angle = math.atan2(delta.y, delta.x)
        boss.vel.update(0, 0)
        self.sound.play("charge", 0.1)

    def finish_boss_attack(self, boss):
        boss.attack = None
        boss.vel *= 0.2
        boss.recovery = max(0.95, (1.85 - 0.24 * (boss.phase - 1)) * self.diff["boss_recovery_mult"])
        boss.cooldown = (boss.recovery + 0.55) * self.diff["attack_gap"]
        self.add_text(boss.pos + V(0, -90), "ЯДРО ОТКРЫТО", GREEN, 1.2)

    def update_boss(self, boss, dt):
        self.sync_boss_phase(boss)
        boss.phase_flash = max(0.0, boss.phase_flash - dt)
        boss.recovery = max(0.0, boss.recovery - dt)
        target_door = 1.0 if boss.recovery > 0 else 0.0
        boss.door_open += (target_door - boss.door_open) * (1.0 - math.exp(-7.5 * dt))
        boss.stun = 0.0
        if self.game_over:
            boss.attack = None
            boss.vel *= math.exp(-4 * dt)
            return
        if boss.attack is None:
            to_player = self.player.pos - boss.pos
            direction = safe_norm(to_player)
            side = V(-direction.y, direction.x) * boss.strafe
            distance = to_player.length()
            forward = 130 if distance > 520 else (-100 if distance < 300 else 0)
            wanted = direction * forward + side * (62 + 16 * boss.phase)
            wanted += safe_norm(V(WORLD_W / 2, WORLD_H / 2) - boss.pos) * 16
            boss.vel += (wanted - boss.vel) * (1.0 - math.exp(-1.8 * dt))
            boss.angle = math.atan2(direction.y, direction.x)
            if boss.cooldown <= 0 and boss.recovery <= 0:
                self.begin_boss_attack(boss)
            return
        boss.attack_timer -= dt
        if boss.attack.startswith("warn_"):
            boss.vel.update(0, 0)
            boss.angle = boss.attack_angle
            if boss.attack_timer <= 0:
                self.execute_boss_attack(boss)
        elif boss.attack == "charge":
            boss.vel = from_angle(boss.attack_angle, 810 + 75 * boss.phase)
            travelled = (boss.pos - boss.attack_origin).dot(from_angle(boss.attack_angle))
            distance = boss.attack_origin.distance_to(boss.attack_target)
            if boss.attack_timer <= 0 or travelled >= distance:
                self.finish_boss_attack(boss)
            elif random.random() < 36 * dt:
                self.particles.append(Particle(boss.pos, -boss.vel * 0.25, 0.35, ORANGE, 14, spark=True))
        elif boss.attack == "pulse":
            boss.vel.update(0, 0)
            self.update_boss_pulse(boss, dt)
            if boss.pulse_radius >= Boss.PULSE_RADIUS:
                self.finish_boss_attack(boss)
        elif boss.attack == "vortex":
            boss.vel.update(0, 0)
            p = self.player
            delta = boss.pos - p.pos
            dist = delta.length()
            if 80 < dist < 720:
                p.vel += safe_norm(delta) * (470 + 95 * boss.phase) * dt
            if random.random() < 40 * dt:
                ang = random.uniform(0, TAU)
                sp = boss.pos + from_angle(ang, random.uniform(220, 480))
                self.particles.append(Particle(sp, safe_norm(boss.pos - sp) * 320, 0.45, PURPLE, 7))
            if boss.attack_timer <= 0:
                self.rings.append(Ring(boss.pos, 270, PURPLE, 0.45, 5))
                if p.pos.distance_to(boss.pos) < 260:
                    self.hurt_player(28 + 4 * boss.phase, boss.pos, "ГРАВИ-ВИХРЬ БОССА")
                self.finish_boss_attack(boss)

    def execute_boss_attack(self, boss):
        attack = boss.attack[5:]
        if attack == "laser":
            for angle in self.boss_laser_angles(boss):
                start = boss.pos + from_angle(angle, boss.radius + 8)
                end, blocker = self.beam_end(start, angle, Boss.LASER_LENGTH)
                self.arcs.append([[V(start), V(end)], 0.26])
                if isinstance(blocker, Asteroid):
                    blocker.hp -= 32
                elif isinstance(blocker, Mine):
                    blocker.dead = True
                if segment_hit(start, end, self.player.pos, PLAYER_HITBOX_R + 4) is not None:
                    self.hurt_player(30 + 3 * boss.phase, boss.pos, "ЛАЗЕР БОССА")
                elif self.laser_graze_cd <= 0 and segment_hit(start, end, self.player.pos, PLAYER_HITBOX_R + PLAYER_GRAZE_PAD + 8) is not None:
                    self.laser_graze_cd = 0.45
                    self.trigger_graze(self.player.pos + from_angle(angle + math.pi / 2, 18))
                self.burst(end, boss.color, 10, 240)
            self.add_shake(0.30)
            self.sound.play("laser", 0)
            self.finish_boss_attack(boss)
        elif attack == "charge":
            boss.attack = "charge"
            distance = boss.attack_origin.distance_to(boss.attack_target)
            boss.attack_timer = min(1.2, distance / (810 + 75 * boss.phase) + 0.08)
            boss.vel = from_angle(boss.attack_angle, 810 + 75 * boss.phase)
            self.sound.play("dash", 0)
        elif attack == "pulse":
            boss.attack = "pulse"
            boss.pulse_radius = boss.pulse_prev = boss.radius
            boss.pulse_hit = False
            boss.contacts.clear()
            boss.attack_timer = 2.0
            self.sound.play("well", 0)
        elif attack == "vortex":
            boss.attack = "vortex"
            boss.attack_timer = 1.6
            self.sound.play("well", 0)
        elif attack == "barrage":
            count = 10 + boss.phase * 3
            for i in range(count):
                ang = boss.attack_angle + i * TAU / count
                self.fire_enemy_bolt(
                    boss.pos + from_angle(ang, boss.radius + 10), ang, 430 + 45 * boss.phase,
                    22 + 3 * boss.phase, boss.color, 10, catchable=(i % 3 == 0)
                )
            self.rings.append(Ring(boss.pos, 150, boss.color, 0.35, 3))
            self.sound.play("laser", 0)
            self.finish_boss_attack(boss)
        elif attack == "mines":
            for i in range(2 + boss.phase):
                if len([m for m in self.mines if not m.dead]) >= 9:
                    break
                angle = boss.attack_angle + math.pi + (i - (1 + boss.phase) / 2) * 0.5
                pos = boss.pos + from_angle(angle, 190)
                pos.x = clamp(pos.x, 50, WORLD_W - 50)
                pos.y = clamp(pos.y, 50, WORLD_H - 50)
                if pos.distance_to(self.player.pos) < 170 or pos.distance_to(self.well_pos) < 140:
                    continue
                mine = Mine(pos, self.wave)
                mine.cooldown = 1.8
                self.mines.append(mine)
                self.rings.append(Ring(pos, 40, ORANGE, 0.5))
            self.finish_boss_attack(boss)
        elif attack == "summon":
            alive = len([e for e in self.enemies if not e.dead and e is not boss])
            for i in range(min(2, max(0, 4 - alive))):
                pos = boss.pos + from_angle(boss.angle + math.pi + (i * 2 - 1) * 0.55, 175)
                pos.x = clamp(pos.x, 50, WORLD_W - 50)
                pos.y = clamp(pos.y, 50, WORLD_H - 50)
                if pos.distance_to(self.player.pos) < 160:
                    continue
                kind = "suppressor" if (boss.phase == 3 and i == 0) else ("kamikaze" if boss.phase == 3 else "interceptor")
                escort = Enemy(pos, kind, self.wave, self.diff, elite=(self.diff_key == "nightmare" and i == 0))
                escort.is_summon = True  # защита от абьюза: миньоны босса не дропают валюту и очки
                self.enemies.append(escort)
                self.rings.append(Ring(pos, 65, escort.color, 0.6))
            self.finish_boss_attack(boss)

    def update_boss_pulse(self, boss, dt):
        boss.pulse_prev = boss.pulse_radius
        boss.pulse_radius = min(Boss.PULSE_RADIUS, boss.pulse_radius + Boss.PULSE_SPEED * dt)
        p = self.player
        distance = p.pos.distance_to(boss.attack_origin)
        low, high = boss.pulse_prev - 14 - p.RADIUS, boss.pulse_radius + 14 + p.RADIUS
        if not boss.pulse_hit and low <= distance <= high:
            if self.hurt_player(26 + 3 * boss.phase, boss.attack_origin, "ИМПУЛЬСНАЯ ВОЛНА БОССА"):
                boss.pulse_hit = True
        for ast in self.asteroids:
            if ast.dead or ast.held or ast in boss.contacts:
                continue
            distance = ast.pos.distance_to(boss.attack_origin)
            if boss.pulse_prev - ast.radius - 14 <= distance <= boss.pulse_radius + ast.radius + 14:
                ast.vel += safe_norm(ast.pos - boss.attack_origin) * (210 / math.sqrt(ast.mass))
                boss.contacts.add(ast)

    def update_kamikaze(self, enemy, dt, direction, distance):
        side = V(-direction.y, direction.x) * enemy.strafe
        if enemy.charge > 0:
            enemy.charge -= dt
            enemy.vel += direction * 2750 * dt
            if enemy.vel.length() > 850:
                enemy.vel.scale_to_length(850)
            enemy.angle = math.atan2(enemy.vel.y, enemy.vel.x)
            if random.random() < 45 * dt:
                self.particles.append(Particle(enemy.pos, -enemy.vel * 0.4, 0.25, ORANGE, 7, spark=True))
            return
        orbit = side * 250 + direction * (105 if distance > 340 else -70)
        enemy.vel += (orbit * enemy.speed_mult - enemy.vel) * (1.0 - math.exp(-2.4 * dt))
        enemy.angle = math.atan2(direction.y, direction.x)
        enemy.cooldown -= dt
        if enemy.cooldown <= 0 and distance < 620:
            enemy.charge = 1.45
            enemy.cooldown = random.uniform(2.2, 3.2) * self.diff["attack_gap"]
            enemy.strafe = -enemy.strafe
            self.rings.append(Ring(enemy.pos, 52, ORANGE, 0.35))
            self.sound.play("mine", 0.1)

    def update_sniper(self, enemy, dt, direction, distance, facing):
        """FSM Снайпера: прячется за астероидами/тяжёлыми союзниками, затем телеграф -> фиксация -> выстрел."""
        p = self.player
        if enemy.aim_time > 0:
            enemy.ai_state = "telegraph"
            enemy.vel *= math.exp(-3.8 * dt)
            enemy.aim_time -= dt
            if enemy.aim_time > self.AIM_LOCK:
                aim_pt = predict_aim(enemy.pos, p.pos, p.vel, 2200.0, 0.25)
                lead_ang = math.atan2(aim_pt.y - enemy.pos.y, aim_pt.x - enemy.pos.x)
                turn = 2.6 * dt
                enemy.aim_angle += clamp(angle_diff(lead_ang, enemy.aim_angle), -turn, turn)
            enemy.angle = enemy.aim_angle
            if enemy.aim_time <= 0:
                enemy.ai_state = "attack"
                self.sniper_fire(enemy)
                enemy.cooldown = max(1.6, (3.1 - 0.10 * self.wave) * self.diff["attack_gap"])
                enemy.ai_state = "reposition"
            return

        cover_spot = None
        best_score = 1e9
        candidates = [a for a in self.asteroids if not a.dead and not a.held and a.radius >= 24]
        candidates += [e for e in self.enemies if not e.dead and e is not enemy and e.kind in ("shielder", "gunship")]
        for c in candidates:
            d_cp = c.pos.distance_to(p.pos)
            if not (240 < d_cp < 640):
                continue
            behind = c.pos + safe_norm(c.pos - p.pos) * (c.radius + enemy.radius + 58)
            d_me = behind.distance_to(enemy.pos)
            if d_me < 320 and d_me < best_score:
                best_score = d_me
                cover_spot = behind

        side = V(-direction.y, direction.x) * enemy.strafe
        if cover_spot is not None and distance > 340:
            enemy.ai_state = "reposition"
            wanted = safe_norm(cover_spot - enemy.pos) * 210
        elif distance < 460:
            enemy.ai_state = "reposition"
            wanted = -direction * 235 + side * 85
        elif distance > 680:
            enemy.ai_state = "approach"
            wanted = direction * 205
        else:
            enemy.ai_state = "orbit"
            wanted = side * 125
        margin = 140
        if not (margin < enemy.pos.x < WORLD_W - margin and margin < enemy.pos.y < WORLD_H - margin):
            wanted += safe_norm(V(WORLD_W / 2, WORLD_H / 2) - enemy.pos) * 185
        enemy.vel += (wanted * enemy.speed_mult - enemy.vel) * (1.0 - math.exp(-2.1 * dt))
        enemy.angle = facing
        if enemy.cooldown <= 0 and distance < 790 and not self.game_over:
            enemy.aim_time = self.AIM_DURATION * self.diff["warning"]
            enemy.aim_angle = facing
            enemy.strafe = -enemy.strafe
            self.sound.play("charge", 0.2)

    def beam_end(self, start, angle, length=1400):
        direction = from_angle(angle)
        nearest, blocker = length, None
        core = ray_circle(start, direction, self.well_pos, self.well_radius)
        if core is not None and core < nearest:
            nearest, blocker = core, None
        for ast in self.asteroids:
            if ast.dead:
                continue
            along = ray_circle(start, direction, ast.pos, ast.radius)
            if along is not None and along < nearest:
                nearest, blocker = along, ast
        for mine in self.mines:
            if mine.dead:
                continue
            along = ray_circle(start, direction, mine.pos, mine.radius)
            if along is not None and along < nearest:
                nearest, blocker = along, mine
        return start + direction * nearest, blocker

    def sniper_fire(self, enemy):
        angles = (enemy.aim_angle - 0.08, enemy.aim_angle + 0.08) if enemy.elite_mod == "double_salvo" else (enemy.aim_angle,)
        for ang in angles:
            start = enemy.pos + from_angle(ang, enemy.radius)
            end, blocker = self.beam_end(start, ang)
            self.arcs.append([[start, end], 0.22])
            self.burst(end, MAGENTA, 14, 280, 0.42, 7)
            if blocker is not None:
                if isinstance(blocker, Mine):
                    blocker.dead = True
                    self.burst(blocker.pos, ORANGE, 12, 220, 0.35, 6)
                else:
                    blocker.hp -= 20
            if segment_hit(start, end, self.player.pos, PLAYER_HITBOX_R + 2) is not None:
                self.hurt_player(34, start, "СНАЙПЕРСКИЙ ЛУЧ")
            elif self.laser_graze_cd <= 0 and segment_hit(start, end, self.player.pos, PLAYER_HITBOX_R + PLAYER_GRAZE_PAD + 6) is not None:
                self.laser_graze_cd = 0.40
                self.trigger_graze(self.player.pos + from_angle(ang + math.pi / 2, 16))
        self.sound.play("laser")

    def update_bullets(self, dt):
        p = self.player
        for b in self.bullets:
            if b.held:
                continue
            b.life -= dt
            if b.thrown > 0:
                b.thrown -= dt
                self.check_gravity_assist(b)
                if self._trail_tick:
                    b.trail.append(V(b.pos))
                    if len(b.trail) > 12:
                        del b.trail[0]
            if not b.friendly and b.homing > 0 and not self.game_over:
                cur_spd = b.vel.length()
                cur_ang = math.atan2(b.vel.y, b.vel.x)
                to_p = p.pos - b.pos
                tgt_ang = math.atan2(to_p.y, to_p.x)
                new_ang = cur_ang + clamp(angle_diff(tgt_ang, cur_ang), -b.homing * dt, b.homing * dt)
                b.vel = from_angle(new_ang, cur_spd)
            b_slow = 0.25 if (not b.friendly and any(b.pos.distance_squared_to(cf[0]) < cf[3] * cf[3] for cf in self.chrono_fields)) else 1.0
            b.pos += b.vel * (dt * b_slow)
            if b.life <= 0 or not (0 <= b.pos.x <= WORLD_W and 0 <= b.pos.y <= WORLD_H):
                b.dead = True
                continue
            if b.friendly:
                for enemy in self.enemies:
                    if enemy.dead or enemy.warp > 0:
                        continue
                    if b.pos.distance_squared_to(enemy.pos) < (enemy.radius + b.radius) ** 2:
                        grav_mult = 1.45 if b.grav_boosted else 1.0
                        pierce = b.thrown > 0 or b.perfect_sling or b.grav_boosted
                        sh_mult = 1.85 if b.thrown > 0 else 1.35
                        dealt = self.damage_enemy(enemy, b.damage * grav_mult, source=b.pos - b.vel * 0.05, pierce=pierce, shield_mult=sh_mult)
                        if b.thrown > 0 and dealt > 0:
                            self.add_text(enemy.pos + V(0, -30), "%d!" % max(1, int(dealt)), CYAN, 1.25)
                            self.rings.append(Ring(b.pos, 72, CYAN, 0.28, 3))
                            self.burst(b.pos, CYAN, 18, 320, 0.38, 7)
                            self.add_hitstop(0.035)
                            self.sound.play("hit")
                        b.dead = True
                        break
            else:
                d_sq = b.pos.distance_squared_to(p.pos)
                hit_r = PLAYER_HITBOX_R + b.radius
                if not self.game_over and d_sq < hit_r * hit_r:
                    self.hurt_player(b.damage, b.pos, "ВРАЖЕСКИЙ СНАРЯД")
                    b.dead = True
                    continue
                graze_r = hit_r + PLAYER_GRAZE_PAD + 14 * self.upgrades["graze_overclock"]
                if not self.game_over and not b.grazed and d_sq < graze_r * graze_r:
                    b.grazed = True
                    self.trigger_graze(b.pos)
                for ast in self.asteroids:
                    if not ast.dead and b.pos.distance_squared_to(ast.pos) < (ast.radius + b.radius) ** 2:
                        ast.hp -= 6
                        b.dead = True
                        self.burst(b.pos, b.color, 5, 140, 0.25, 4)
                        break

    def detonate_thrown_mine(self, mine):
        """Детонация вражеской мины, швырнутой игроком обратно во врагов."""
        if mine.dead:
            return
        mine.dead = True
        radius = 215.0
        grav_mult = 1.45 if mine.grav_boosted else 1.0
        peak_dmg = 145.0 * mine.tension_mult * grav_mult * self.damage_scale
        self.rings.append(Ring(mine.pos, radius, ORANGE, 0.50, 6))
        self.rings.append(Ring(mine.pos, radius * 0.65, GOLD, 0.35, 4))
        self.burst(mine.pos, ORANGE, 38, 480, 0.65, 10)
        self.add_shake(0.55)
        self.add_hitstop(0.05)
        self.sound.play("boom", 0)
        self.add_text(mine.pos + V(0, -38), "МИНА В ЦЕЛЬ!", GOLD, 1.32)
        for enemy in list(self.enemies):
            if enemy.dead or enemy.warp > 0:
                continue
            dist = enemy.pos.distance_to(mine.pos)
            if dist < radius + enemy.radius:
                falloff = clamp(1.0 - 0.55 * (dist / (radius + enemy.radius)), 0.45, 1.0)
                dealt = self.damage_enemy(enemy, peak_dmg * falloff, source=mine.pos, pierce=True, shield_mult=1.5)
                if dealt > 0:
                    self.score += int(dealt * self.multiplier)
                    if not isinstance(enemy, Boss):
                        enemy.vel += safe_norm(enemy.pos - mine.pos) * 520
                        enemy.stun = max(enemy.stun, 0.65)

    def update_mines(self, dt):
        p = self.player
        for mine in self.mines:
            if mine.dead or mine.held:
                continue
            mine.life -= dt
            mine.angle += mine.spin * dt
            mine.flash = max(0.0, mine.flash - dt)
            if mine.thrown_by_player:
                mine.thrown = max(0.0, mine.thrown - dt)
                mine.pos += mine.vel * dt
                self.check_gravity_assist(mine)
                if self._trail_tick:
                    mine.trail.append(V(mine.pos))
                    if len(mine.trail) > 14:
                        del mine.trail[0]
                if not (mine.radius < mine.pos.x < WORLD_W - mine.radius and mine.radius < mine.pos.y < WORLD_H - mine.radius):
                    self.detonate_thrown_mine(mine)
                    continue
                hit_enemy = False
                for enemy in self.enemies:
                    if not enemy.dead and enemy.warp <= 0 and mine.pos.distance_to(enemy.pos) < enemy.radius + mine.radius + 8:
                        self.detonate_thrown_mine(mine)
                        hit_enemy = True
                        break
                if hit_enemy or mine.life <= 0:
                    if not mine.dead:
                        self.detonate_thrown_mine(mine)
                continue
            if mine.life <= 0:
                mine.dead = True
                self.burst(mine.pos, ORANGE, 14, 240, 0.4, 6)
                continue
            mine.cooldown -= dt
            if mine.cooldown <= 0 and not self.game_over:
                nearest = self.nearest_enemy(mine.pos, 420)
                target = p.pos if p.pos.distance_to(mine.pos) < 580 else (nearest.pos if nearest else None)
                if target is not None:
                    mine.cooldown = max(1.2, 2.4 - 0.08 * mine.wave) * self.diff["attack_gap"]
                    direction = safe_norm(target - mine.pos)
                    start = mine.pos + direction * (mine.radius + 1)
                    angle = math.atan2(direction.y, direction.x)
                    end, blocker = self.beam_end(start, angle, 580)
                    self.arcs.append([lightning_points(start, end, 6), 0.13])
                    self.burst(start, ORANGE, 7, 190, 0.25, 5)
                    self.sound.play("mine", 0.12)
                    if isinstance(blocker, Asteroid):
                        blocker.hp -= 10
                    elif isinstance(blocker, Mine):
                        blocker.dead = True
                    if segment_hit(start, end, p.pos, PLAYER_HITBOX_R + 2) is not None:
                        self.hurt_player(20, mine.pos, "ЛУЧ ПЛАЗМЕННОЙ МИНЫ")
                    if nearest is not None and target is nearest.pos:
                        if segment_hit(start, end, nearest.pos, nearest.radius) is not None:
                            self.damage_enemy(nearest, 10, source=mine.pos)
            for ast in self.asteroids:
                if ast.dead or ast.held:
                    continue
                if ast.pos.distance_to(mine.pos) < ast.radius + mine.radius:
                    mine.dead = True
                    self.burst(mine.pos, ORANGE, 16, 280, 0.4, 7)
                    ast.vel *= 0.85
                    break
            if not mine.dead and not self.game_over and p.dash_time > 0 and p.pos.distance_to(mine.pos) < p.RADIUS + mine.radius + 8:
                mine.dead = True
                self.score += 60
                self.burst(mine.pos, YELLOW, 20, 320, 0.5, 8)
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
        return self.player.pos + from_angle(self.turret_angle, 44)

    def turret_pos2(self):
        return self.player.pos + from_angle(self.turret_alt, 44)

    def fire_turret(self, pos, level):
        targets = [
            e for e in self.enemies
            if not e.dead and e.warp <= 0 and e.pos.distance_to(pos) < 540 and not self.shield_blocks(e, pos)
        ]
        if not targets:
            return False
        target = min(targets, key=lambda e: e.pos.distance_squared_to(pos))
        lead = target.pos + target.vel * (pos.distance_to(target.pos) / 980)
        self.bullets.append(Bullet(pos, safe_norm(lead - pos) * 980, (7 + 3 * level) * self.damage_scale))
        self.sound.play("turret")
        return True

    def update_turret(self, dt):
        """Этап 4: Обновление объектов активных скилов (Приманка, Грави-якорь, Стазис-купол, Дрон ПРО)."""
        p = self.player
        self.nova_cooldown = max(0.0, self.nova_cooldown - dt)

        # 1. Приманка-голограмма (Decoy Drone)
        for dec in self.decoys:
            dec[0] += dec[1] * dt
            dec[1] *= math.exp(-2.8 * dt)
            dec[3] -= dt
            if dec[3] <= 0:
                self.rings.append(Ring(dec[0], 185, YELLOW, 0.42, 5))
                self.burst(dec[0], ORANGE, 32, 380, 0.55, 8)
                self.sound.play("boom", 0.05)
                for e in list(self.enemies):
                    if not e.dead and e.warp <= 0 and e.pos.distance_to(dec[0]) < 185 + e.radius:
                        self.damage_enemy(e, 65.0 * self.damage_scale, source=dec[0], pierce=True, shield_mult=1.5)
                        if not isinstance(e, Boss):
                            e.stun = max(e.stun, 1.1)
        self.decoys = [d for d in self.decoys if d[3] > 0]

        # 2. Грави-якорь (Singularity Tether)
        for t in self.tethers:
            t[1] -= dt
            pos, rad = t[0], t[3]
            for e in self.enemies:
                if not e.dead and e.warp <= 0 and not isinstance(e, Boss):
                    d = pos - e.pos
                    dist = d.length()
                    if 16 < dist < rad:
                        pull = 620.0 * (1.0 - dist / rad) + 180.0
                        e.vel += safe_norm(d) * pull * dt
            for ast in self.asteroids:
                if not ast.dead and not ast.held:
                    d = pos - ast.pos
                    dist = d.length()
                    if 18 < dist < rad:
                        ast.vel += safe_norm(d) * (460.0 / math.sqrt(max(0.5, ast.mass))) * dt
        self.tethers = [t for t in self.tethers if t[1] > 0]

        # 3. Стазис-купол (Chrono Field)
        for cf in self.chrono_fields:
            cf[1] -= dt
        self.chrono_fields = [c for c in self.chrono_fields if c[1] > 0]

        # 4. Дрон ПРО (Point-Defense Interceptor): перехват пуль + метка уязвимости (+30% урона от пращи)
        for l in self.pd_lasers:
            l[2] -= dt
        self.pd_lasers = [l for l in self.pd_lasers if l[2] > 0]
        if self.pd_drone_timer > 0:
            self.pd_drone_timer = max(0.0, self.pd_drone_timer - dt)
            self.pd_drone_angle += dt * 3.2
            self.pd_shot_cd = max(0.0, self.pd_shot_cd - dt)
            dpos = p.pos + from_angle(self.pd_drone_angle, 64)
            # Перехват ближайшей вражеской пули
            if self.pd_shot_cd <= 0:
                eb = [b for b in self.bullets if not b.friendly and not b.dead and b.pos.distance_to(dpos) < 210]
                if eb:
                    tgt_b = min(eb, key=lambda b: b.pos.distance_squared_to(dpos))
                    tgt_b.dead = True
                    self.pd_shot_cd = 0.22
                    self.pd_lasers.append([V(dpos), V(tgt_b.pos), 0.16, GREEN])
                    self.burst(tgt_b.pos, GREEN, 6, 150, 0.22, 4)
                    self.sound.play("turret", 0.05)
                else:
                    # Вешает метку уязвимости (+30% урона от пращи) на ближайшего врага
                    en = [e for e in self.enemies if not e.dead and e.warp <= 0 and e.vuln_mark < 1.0 and e.pos.distance_to(dpos) < 420]
                    if en:
                        tgt_e = min(en, key=lambda e: e.pos.distance_squared_to(dpos))
                        tgt_e.vuln_mark = 4.0
                        self.pd_shot_cd = 0.75
                        self.pd_lasers.append([V(dpos), V(tgt_e.pos), 0.22, GOLD])
                        self.add_text(tgt_e.pos + V(0, -36), "УЯЗВИМОСТЬ +30%", GOLD, 0.88)

    def update_effects(self, dt):
        for part in self.particles:
            part.life -= dt
            part.pos += part.vel * dt
            part.vel *= math.exp(-2.5 * dt)
        self.particles = [q for q in self.particles if q.life > 0]
        for d in self.debris:
            d.life -= dt
            d.pos += d.vel * dt
            d.vel *= math.exp(-1.9 * dt)
            d.angle += d.spin * dt
        self.debris = [d for d in self.debris if d.life > 0]
        for ring in self.rings:
            ring.life -= dt
        self.rings = [r for r in self.rings if r.life > 0]
        for g in self.ghosts:
            g.life -= dt
        self.ghosts = [g for g in self.ghosts if g.life > 0]
        for arc in self.arcs:
            arc[1] -= dt
        self.arcs = [a for a in self.arcs if a[1] > 0]
        for text in self.texts:
            text[0].y -= 48 * dt
            text[3] -= dt
        self.texts = [t for t in self.texts if t[3] > 0]
        # Жёсткие лимиты эффектов для стабильных 165 FPS в поздних волнах с боссами
        dens = ACTIVE_SETTINGS.get("particle_density") / 100.0
        p_cap = max(40, int(280 * max(0.25, dens)))
        if len(self.particles) > p_cap:
            del self.particles[:len(self.particles) - p_cap]
        if len(self.rings) > 48:
            del self.rings[:len(self.rings) - 48]
        if len(self.ghosts) > 28:
            del self.ghosts[:len(self.ghosts) - 28]
        if len(self.arcs) > 24:
            del self.arcs[:len(self.arcs) - 24]
        if len(self.texts) > 24:
            del self.texts[:len(self.texts) - 24]
        if self.combo_timer > 0:
            self.combo_timer -= dt
            if self.combo_timer <= 0:
                self.combo = 0
        self.shake = max(0.0, self.shake - 1.7 * dt)
        self.wave_banner = max(0.0, self.wave_banner - dt)
        self.boss_victory_timer = max(0.0, self.boss_victory_timer - dt)

        web_level = self.upgrades["plasma_wake"]
        if web_level > 0:
            for ast in self.asteroids:
                if not ast.web:
                    continue
                for enemy in self.enemies:
                    if enemy.dead or enemy.warp > 0:
                        continue
                    for point, _life in ast.web:
                        if enemy.pos.distance_to(point) < enemy.radius + 16:
                            if id(enemy) not in ast.hit_cooldown:
                                ast.hit_cooldown[id(enemy)] = 0.35
                                self.damage_enemy(
                                    enemy, (7 + 4 * web_level) * self.damage_scale,
                                    source=point, pierce=True, shield_mult=1.5
                                )
                                enemy.vel *= 0.92
                                self.burst(point, ORANGE, 4, 150, 0.25, 4)
                            break


# ---------------------------------------------------------------- приложение и Full HD рендер
