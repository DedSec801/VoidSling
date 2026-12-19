# -*- coding: utf-8 -*-
"""Интерфейс VOID SLING (Tactical Singularity): асимметричное меню, живая диорама, Кодекс, HUD, Док, Настройки, Game Over."""

import math
import sys
import random

import pygame

from config import (
    ACTIVE_SKILLS,
    APP_VERSION,
    BG,
    BLUE,
    BOSS_RELICS,
    CATEGORY_COLORS,
    CYAN,
    DEFAULT_DIFFICULTY,
    DIFFICULTIES,
    FPS_OPTIONS,
    GLOW_OPTIONS,
    GOLD,
    GREEN,
    GREY,
    H,
    MAGENTA,
    MINIBOSS_WAVES,
    ORANGE,
    PURPLE,
    QUALITY_ORDER,
    RED,
    SETTINGS_TABS,
    SKILL_SLOTS,
    SLOT_LABELS,
    SPACE_OPTIONS,
    TAU,
    UPGRADES,
    V,
    VIOLET,
    W,
    WHITE,
    WORLD_H,
    WORLD_W,
    YELLOW,
)
from entities import Asteroid, Boss, Enemy, MiniBoss
from renderer import (
    chamfer_points,
    clear_glow_cache,
    draw_chamfered_panel,
    draw_diegetic_arc,
    draw_player_ship_body,
    draw_rounded_panel,
    draw_tactical_corners,
    glow,
    neon_poly,
    ship_pt,
)
from utils import (
    angle_diff,
    clamp,
    ease_out_cubic,
    from_angle,
    mix_color,
    safe_norm,
    scale_color,
)


class MenuDiorama:
    """Живая мини-симуляция физики в правой части Главного Меню (62% экрана)."""

    def __init__(self):
        self.well = V(1340.0, 540.0)
        self.well_radius = 96.0
        self.time = 0.0
        self.ship_pos = V(1060.0, 340.0)
        self.ship_vel = V(140.0, 60.0)
        self.ship_angle = 0.2
        self.ship_bank = 0.0
        self.ship_orbit_a = 2.4
        self.ship_trails = [[], []]
        self.held = None
        self.hold_timer = 0.0
        self.sling_tension = 0.0
        self.beam_cooldown = 1.1
        self.sparks = []
        self.rings = []
        self.asteroids = []
        rng = random.Random(77)
        for i in range(12):
            ang = i * TAU / 12 + rng.uniform(-0.2, 0.2)
            dist = rng.uniform(195.0, 445.0)
            kind = rng.choice(("small", "small", "medium", "volatile"))
            ast = Asteroid(self.well + from_angle(ang, dist), kind)
            # Орбитальная касательная скорость
            orb_spd = math.sqrt(52000.0 / max(140.0, dist)) * rng.uniform(0.9, 1.15)
            tang = V(-math.sin(ang), math.cos(ang)) * orb_spd
            ast.vel = tang
            self.asteroids.append(ast)

    def update(self, dt):
        self.time += dt
        w = self.well

        # Автопилот перехватчика: патрулирует орбиту вокруг чёрной дыры
        self.ship_orbit_a += 0.44 * dt
        patrol_r = 325.0 + 55.0 * math.sin(self.time * 0.65)
        target = w + V(math.cos(self.ship_orbit_a) * patrol_r * 1.18, math.sin(self.ship_orbit_a) * patrol_r * 0.84)
        to_t = target - self.ship_pos
        desired_vel = safe_norm(to_t) * min(290.0, to_t.length() * 1.65)
        accel = (desired_vel - self.ship_vel) * 3.4
        self.ship_vel += accel * dt
        self.ship_pos += self.ship_vel * dt

        look_target = self.held.pos if self.held is not None else (self.ship_pos + self.ship_vel)
        want_ang = math.atan2(look_target.y - self.ship_pos.y, look_target.x - self.ship_pos.x)
        diff = angle_diff(want_ang, self.ship_angle)
        self.ship_angle += diff * (1.0 - math.exp(-7.5 * dt))
        lat = clamp(diff * 1.8, -1.0, 1.0)
        self.ship_bank += (lat - self.ship_bank) * (1.0 - math.exp(-8.0 * dt))

        # Крыльевые инверсионные следы
        ca, sa = math.cos(self.ship_angle), math.sin(self.ship_angle)
        for idx, sgn in enumerate((-1, 1)):
            tip = V(ship_pt(self.ship_pos.x, self.ship_pos.y, ca, sa, -12, 21 * sgn, 1.0, self.ship_bank))
            self.ship_trails[idx].append(tip)
            if len(self.ship_trails[idx]) > 18:
                self.ship_trails[idx].pop(0)

        # Гравитационная праща на автопилоте
        if self.held is None:
            self.sling_tension = max(0.0, self.sling_tension - 2.4 * dt)
            self.beam_cooldown -= dt
            if self.beam_cooldown <= 0:
                best = None
                best_d = 320.0
                for ast in self.asteroids:
                    d = ast.pos.distance_to(self.ship_pos)
                    if 70.0 < d < best_d:
                        best_d = d
                        best = ast
                if best is not None:
                    self.held = best
                    self.hold_timer = 0.0
                    self.sling_tension = 0.15
        else:
            self.hold_timer += dt
            self.sling_tension = min(1.0, self.sling_tension + 0.58 * dt)
            # Раскручиваем астероид по орбите вокруг корабля
            spin_a = self.ship_angle + self.hold_timer * 5.2
            anchor = self.ship_pos + from_angle(spin_a, 92.0)
            self.held.vel += (anchor - self.held.pos) * 18.0 * dt
            self.held.vel *= max(0.0, 1.0 - 2.6 * dt)
            if self.hold_timer >= 1.55:
                # Бросок по касательной вокруг чёрной дыры
                throw_dir = safe_norm(V(-(self.held.pos.y - w.y), self.held.pos.x - w.x))
                self.held.vel = throw_dir * 480.0
                self.held.thrown = 1.2
                self.held.perfect_sling = True
                self.rings.append([V(self.held.pos), 14.0, 95.0, GOLD, 0.38, 0.38])
                for _ in range(14):
                    a = random.uniform(0, TAU)
                    spd = random.uniform(70, 240)
                    self.sparks.append([V(self.held.pos), from_angle(a, spd), GOLD, 0.45, 0.45, 3.0])
                self.held = None
                self.beam_cooldown = 1.65

        # Обновление астероидов под гравитацией чёрной дыры
        for ast in self.asteroids:
            delta = w - ast.pos
            d = delta.length()
            if d > 1.0:
                pull = 52000.0 / max(150.0, d * d)
                ast.vel += (delta / d) * pull * dt
            # Удержание в пределах орбитальной зоны диорамы
            if d < 128.0:
                out = safe_norm(ast.pos - w)
                ast.pos = w + out * 128.0
                ast.vel = V(-out.y, out.x) * 260.0 + out * 70.0
            elif d > 510.0:
                ast.vel += safe_norm(delta) * 140.0 * dt
            spd = ast.vel.length()
            if spd > 520.0:
                ast.vel.scale_to_length(520.0)
            ast.pos += ast.vel * dt
            ast.angle += ast.spin * dt
            ast.thrown = max(0.0, ast.thrown - dt)
            if ast.thrown > 0.05:
                ast.trail.append(V(ast.pos))
                if len(ast.trail) > 12:
                    ast.trail.pop(0)
            elif ast.trail:
                ast.trail.pop(0)

        # Обновление искр и колец
        for sp in self.sparks[:]:
            sp[0] += sp[1] * dt
            sp[1] *= max(0.0, 1.0 - 2.4 * dt)
            sp[3] -= dt
            if sp[3] <= 0:
                self.sparks.remove(sp)
        for rg in self.rings[:]:
            rg[4] -= dt
            if rg[4] <= 0:
                self.rings.remove(rg)

    def draw(self, surf, parallax, settings):
        off = parallax
        well = self.well + off * 0.55
        r = self.well_radius
        t = self.time

        # 1. Многослойная чёрная дыра (аккреционный диск + затягиваемые частицы + кольцо Gravity Assist)
        if settings.get("grav_waves"):
            # Внешнее тактическое кольцо зоны грави-разгона
            assist_r = r * 2.45
            for i in range(24):
                a1 = t * 0.14 + i * TAU / 24
                a2 = a1 + TAU / 42
                p1 = well + from_angle(a1, assist_r)
                p2 = well + from_angle(a2, assist_r)
                pygame.draw.line(surf, scale_color(PURPLE, 0.32), p1, p2, 1)
            # Спиральные потоки аккреционного диска
            for i in range(5):
                phase = t * (0.65 + 0.18 * i) + i * TAU / 5
                col = mix_color(MAGENTA, PURPLE, i / 4.0)
                arc = [well + from_angle(phase + j * TAU / 42, r + 16 + i * 24) for j in range(43)]
                pygame.draw.lines(surf, scale_color(col, 0.14 + 0.05 * (4 - i)), False, arc, 1)
            # Затягиваемые частицы
            for i in range(18):
                ph = (t * 0.42 + i / 18.0) % 1.0
                pr = r * (2.35 - 1.75 * ph)
                pa = i * 1.73 + ph * 4.8 + t * 0.9
                pp = well + from_angle(pa, pr)
                pcol = mix_color(PURPLE, WHITE, ph * ph)
                surf.fill(scale_color(pcol, 0.75 * (1.0 - 0.3 * ph)), (int(pp.x), int(pp.y), 2, 2))

        pulse = 0.5 + 0.5 * math.sin(t * 2.4)
        glow(surf, well, PURPLE, r * 1.95, 0.42 + 0.22 * pulse)
        glow(surf, well, MAGENTA, r * 1.15, 0.55)
        glow(surf, well, (255, 225, 200), r * 0.74, 0.42)
        pygame.draw.circle(surf, scale_color(PURPLE, 0.48), well, int(r * 1.05), 2)
        pygame.draw.circle(surf, scale_color(MAGENTA, 0.75), well, int(r * 0.78), 2)
        pygame.draw.circle(surf, (4, 2, 10), well, int(r * 0.58))
        pygame.draw.circle(surf, (255, 235, 215), well, int(r * 0.58), 2)

        # 2. Астероиды на орбитах
        for ast in self.asteroids:
            apos = ast.pos + off * 0.85
            if len(ast.trail) >= 2 and settings.get("trails"):
                pts = [pt + off * 0.85 for pt in ast.trail]
                pygame.draw.lines(surf, scale_color(GOLD if ast.perfect_sling else ast.color, 0.45), False, pts, 2)
            verts = [apos + from_angle(ast.angle + a, d) for a, d in ast.shape]
            pygame.draw.polygon(surf, scale_color(ast.color, 0.22), verts)
            pygame.draw.polygon(surf, ast.color, verts, 2)
            for ca_off, cr_off, crad in ast.craters:
                cpos = apos + from_angle(ast.angle + ca_off, cr_off)
                pygame.draw.circle(surf, scale_color(ast.color, 0.50), (int(cpos.x), int(cpos.y)), max(2, int(crad)), 1)

        # 3. Гравитационный луч (двойная спираль) если корабль держит астероид
        spos = self.ship_pos + off
        if self.held is not None:
            hpos = self.held.pos + off * 0.85
            bcol = GOLD if self.sling_tension >= 0.80 else CYAN
            delta = hpos - spos
            dist = max(1.0, delta.length())
            fwd = delta / dist
            perp = V(-fwd.y, fwd.x)
            for strand in (-1, 1):
                pts = []
                for i in range(15):
                    u = i / 14.0
                    amp = math.sin(u * math.pi) * (8.0 + 10.0 * self.sling_tension)
                    wave = math.sin(u * 11.0 - t * 14.0 + (0 if strand > 0 else math.pi)) * amp
                    pts.append(spos + fwd * (dist * u) + perp * wave)
                pygame.draw.lines(surf, bcol, False, pts, 2)
            glow(surf, hpos, bcol, self.held.radius * 1.8, 0.55)

        # 4. Крыльевые следы и сам космосамолёт игрока
        if settings.get("trails"):
            for tr in self.ship_trails:
                if len(tr) >= 2:
                    pts = [pt + off for pt in tr]
                    pygame.draw.lines(surf, scale_color(CYAN, 0.35), False, pts, 2)
        glow(surf, spos, CYAN, 44, 0.45)
        draw_player_ship_body(
            surf, spos.x, spos.y, self.ship_angle, self.ship_bank,
            0.25 + 0.45 * self.sling_tension, self.sling_tension, False,
            0.75, 0.0, self.ship_bank * 0.6, t,
        )

        # 5. Искры и кольца
        for rg in self.rings:
            k = 1.0 - rg[4] / rg[5]
            rad = int(rg[1] + (rg[2] - rg[1]) * k)
            pygame.draw.circle(surf, scale_color(rg[3], 1.0 - k), rg[0] + off * 0.85, max(2, rad), 2)
        for sp in self.sparks:
            k = clamp(sp[3] / sp[4], 0.0, 1.0)
            p = sp[0] + off * 0.85
            pygame.draw.circle(surf, scale_color(sp[2], k), (int(p.x), int(p.y)), max(1, int(sp[5] * k)))




class UIMixin:
    """Миксин всех экранов интерфейса, диегетического HUD, Кодекса, Настроек и Орбитального Дока."""

    def _build_codex_previews(self):
        """Создаёт эталонные модели врагов, боссов и астероидов для живого рендера в Кодексе."""
        diff = DIFFICULTIES[DEFAULT_DIFFICULTY]
        enemies = {}
        for kind in ("interceptor", "kamikaze", "sniper", "shielder", "suppressor", "gunship"):
            e = Enemy(V(0, 0), kind, 1, diff, elite=False)
            e.warp = 0.0
            e.aim_time = 0.0
            enemies[kind] = e
        mb = MiniBoss(V(0, 0), 3, diff)
        mb.warp = 0.0
        mb.aim_time = 0.0
        bosses = []
        for tier in (1, 2, 3):
            b = Boss(V(0, 0), tier * Boss.INTERVAL, diff)
            b.warp = 0.0
            b.attack = None
            bosses.append(b)
        asteroids = {}
        for ak in ("small", "medium", "volatile"):
            asteroids[ak] = Asteroid(V(0, 0), ak)
        return {"enemies": enemies, "miniboss": mb, "bosses": bosses, "asteroids": asteroids}


    def draw_loading_screen(self, pct, status_text):
        surf = self.canvas
        surf.fill(BG)
        glow(surf, (W / 2, H / 2 - 40), PURPLE, 260, 0.42)
        glow(surf, (W / 2, H / 2 - 40), CYAN, 150, 0.35)
        self.title("VOID SLING", 96, CYAN, H // 2 - 140)
        self.text("СИНТЕЗ АУДИОЯДРА...  %d%%" % int(pct), 28, WHITE, (W / 2, H / 2 + 12), bold=True)
        self.text(status_text, 19, GREY, (W / 2, H / 2 + 52))
        bw, bh = 540, 18
        bx, by = W // 2 - bw // 2, H // 2 + 88
        pygame.draw.rect(surf, (14, 18, 36), (bx, by, bw, bh), border_radius=9)
        fw = int(bw * clamp(pct / 100.0, 0.0, 1.0))
        if fw > 0:
            pygame.draw.rect(surf, CYAN, (bx, by, fw, bh), border_radius=9)
        pygame.draw.rect(surf, scale_color(CYAN, 0.6), (bx, by, bw, bh), 2, border_radius=9)
        self.present()


    # ---------- геометрия UI (Этап 7: Tactical Singularity)
    def diff_pills(self):
        keys = ("standard", "veteran", "nightmare")
        pw, ph, gap = 196, 48, 14
        x0 = 64
        y = 788
        return [(k, pygame.Rect(x0 + i * (pw + gap), y, pw, ph)) for i, k in enumerate(keys)]

    def menu_buttons(self):
        if self.state == "menu":
            items = [
                ("play", "НАЧАТЬ ВЫЛЕТ", 388),
                ("settings", "НАСТРОЙКИ", 476),
                ("codex", "КОДЕКС", 564),
                ("quit", "ВЫХОД", 652),
            ]
            return [(action, label, pygame.Rect(64, y, 560, 72)) for action, label, y in items]
        elif self.state == "pause":
            items = [
                ("resume", "ПРОДОЛЖИТЬ", 470),
                ("settings", "НАСТРОЙКИ", 554),
                ("menu", "В ГЛАВНОЕ МЕНЮ", 638),
                ("quit", "ВЫХОД", 722),
            ]
            return [(action, label, pygame.Rect(W // 2 - 220, y, 440, 68)) for action, label, y in items]
        elif self.state == "gameover":
            return [
                ("play", "ПОВТОРИТЬ ВЫЛЕТ", pygame.Rect(W // 2 - 430, 868, 405, 68)),
                ("menu", "В ГЛАВНОЕ МЕНЮ", pygame.Rect(W // 2 + 25, 868, 405, 68)),
            ]
        return []

    def codex_layout(self):
        panel = pygame.Rect(140, 78, W - 280, H - 156)
        tabs = [
            ("enemies", "ВРАГИ (6)"),
            ("bosses", "БОССЫ И МИНИ-БОССЫ"),
            ("mechanics", "АСТЕРОИДЫ И МЕХАНИКИ"),
            ("controls", "УПРАВЛЕНИЕ"),
        ]
        tw = (panel.w - 96 - 3 * 16) // 4
        tab_rects = [(tid, lbl, pygame.Rect(panel.x + 48 + i * (tw + 16), panel.y + 84, tw, 46)) for i, (tid, lbl) in enumerate(tabs)]
        back_rect = pygame.Rect(panel.right - 290, panel.bottom - 72, 242, 48)
        return panel, tab_rects, back_rect

    def card_rects(self):
        count = len(self.choices)
        cw, ch, gap = 420, 440, 48
        total = count * cw + max(0, count - 1) * gap
        x0 = W // 2 - total // 2
        return [pygame.Rect(x0 + i * (cw + gap), 305, cw, ch) for i in range(count)]

    def skip_wave_rect(self):
        return pygame.Rect(W // 2 - 210, 908, 420, 56)

    def shop_skill_pills(self):
        if not self.world:
            return []
        pills = []
        unlocked = [k for k in ACTIVE_SKILLS if k in self.world.unlocked_skills]
        pw, ph, gap = 215, 42, 14
        total = len(unlocked) * pw + max(0, len(unlocked) - 1) * gap
        x0 = W // 2 - total // 2
        y = 786
        for i, k in enumerate(unlocked):
            pills.append((k, pygame.Rect(x0 + i * (pw + gap), y, pw, ph)))
        return pills

    # ---------- состояния

    def settings_items_for_tab(self, tab_id):
        if tab_id == "graphics":
            return [
                {"kind": "cycle", "key": "quality_preset", "label": "Пресет качества", "options": QUALITY_ORDER},
                {"kind": "cycle", "key": "fps_limit", "label": "Лимит FPS", "options": FPS_OPTIONS, "fmt": lambda v: "БЕЗ ЛИМИТА" if v == 0 else str(v)},
                {"kind": "toggle", "key": "vsync", "label": "VSync (вертикальная синхр.)"},
                {"kind": "toggle", "key": "fullscreen", "label": "Режим экрана", "on_txt": "ПОЛНЫЙ ЭКРАН", "off_txt": "ОКОННЫЙ"},
                {"kind": "cycle", "key": "glow_quality", "label": "Качество свечения (Bloom)", "options": GLOW_OPTIONS},
                {"kind": "cycle", "key": "space_detail", "label": "Детализация космоса", "options": SPACE_OPTIONS},
                {"kind": "toggle", "key": "arena_grid", "label": "Сетка арены и телеметрия"},
                {"kind": "toggle", "key": "show_fps", "label": "Показывать FPS и мс [F3]"},
            ]
        if tab_id == "effects":
            return [
                {"kind": "slider", "key": "particle_density", "label": "Плотность частиц", "min": 25, "max": 150, "suffix": "%"},
                {"kind": "slider", "key": "screen_shake", "label": "Тряска камеры (Shake)", "min": 0, "max": 100, "suffix": "%"},
                {"kind": "toggle", "key": "hitstops", "label": "Хитстопы (микро-паузы ударов)"},
                {"kind": "slider", "key": "damage_flash", "label": "Вспышки урона и виньетка", "min": 0, "max": 100, "suffix": "%"},
                {"kind": "toggle", "key": "trails", "label": "Шлейфы корабля и астероидов"},
                {"kind": "toggle", "key": "floating_text", "label": "Цифры урона и текст"},
                {"kind": "toggle", "key": "grav_waves", "label": "Грави-искажения и кольца волн"},
            ]
        if tab_id == "audio":
            return [
                {"kind": "slider", "key": "master_volume", "label": "Общая громкость (Master)", "min": 0, "max": 100, "suffix": "%", "test": "ui"},
                {"kind": "slider_mute", "key": "music_volume", "mute_key": "music_muted", "label": "Громкость музыки (Music)", "min": 0, "max": 100, "suffix": "%"},
                {"kind": "slider", "key": "sfx_volume", "label": "Боевые эффекты (SFX)", "min": 0, "max": 100, "suffix": "%", "test": "sfx"},
                {"kind": "slider", "key": "ui_volume", "label": "Интерфейс и луч (UI / Hum)", "min": 0, "max": 100, "suffix": "%", "test": "ui"},
            ]
        return []

    def settings_layout(self):
        panel = pygame.Rect(W // 2 - 560, 110, 1120, 860)
        tab_rects = []
        tw = 240 if len(SETTINGS_TABS) >= 4 else 320
        gap = 16 if len(SETTINGS_TABS) >= 4 else 20
        total_tw = len(SETTINGS_TABS) * tw + (len(SETTINGS_TABS) - 1) * gap
        tx0 = panel.centerx - total_tw // 2
        for i, (tid, tlabel) in enumerate(SETTINGS_TABS):
            tab_rects.append((tid, tlabel, pygame.Rect(tx0 + i * (tw + gap), panel.y + 88, tw, 52)))

        rows = []
        items = self.settings_items_for_tab(self.settings_tab)
        y0 = panel.y + 174
        row_h = 68 if len(items) <= 8 else 60
        for idx, item in enumerate(items):
            ry = y0 + idx * row_h
            row_rect = pygame.Rect(panel.x + 56, ry, panel.w - 112, row_h - 10)
            ctrl_rect = pygame.Rect(row_rect.right - 380, row_rect.y + 8, 360, row_rect.h - 16)
            mute_rect = None
            if item["kind"] == "slider_mute":
                mute_rect = pygame.Rect(row_rect.right - 108, row_rect.y + 8, 92, row_rect.h - 16)
                ctrl_rect = pygame.Rect(row_rect.right - 392, row_rect.y + 8, 272, row_rect.h - 16)
            rows.append((item, row_rect, ctrl_rect, mute_rect))

        reset_rect = pygame.Rect(panel.x + 56, panel.bottom - 86, 360, 56)
        back_rect = pygame.Rect(panel.right - 320, panel.bottom - 86, 264, 56)
        return panel, tab_rects, rows, reset_rect, back_rect

    def on_setting_changed(self, key, play_test=None):
        if key == "quality_preset":
            self.settings.apply_preset(self.settings.get("quality_preset"))
            self.rebuild_space_background(
                biome_key=getattr(self, "active_biome_key", None),
                map_seed=getattr(self, "_bg_seed", None),
                prop_kind=getattr(self, "_bg_prop_kind", None),
            )
            clear_glow_cache()
        elif key in ("vsync", "fullscreen"):
            self.apply_display_settings()
        elif key == "space_detail":
            self.rebuild_space_background(
                biome_key=getattr(self, "active_biome_key", None),
                map_seed=getattr(self, "_bg_seed", None),
                prop_kind=getattr(self, "_bg_prop_kind", None),
            )
        elif key == "glow_quality":
            clear_glow_cache()
        elif key in ("master_volume", "music_volume", "music_muted", "sfx_volume", "ui_volume"):
            self.sound.apply_volumes()
            self.music.apply_volume()
            if play_test:
                self.sound.play_test(play_test)

    def _update_slider_from_mouse(self, item, ctrl_rect, mx, play_test=False):
        t = clamp((mx - ctrl_rect.x) / max(1, ctrl_rect.w), 0.0, 1.0)
        lo, hi = item["min"], item["max"]
        val = int(round(lo + t * (hi - lo)))
        if val != self.settings.get(item["key"]):
            self.settings.set(item["key"], val)
            self.on_setting_changed(item["key"], play_test=item.get("test") if play_test else None)

    def version_tab_layout(self, panel):
        top_card = pygame.Rect(panel.x + 56, panel.y + 168, panel.w - 112, 224)
        auto_rect = pygame.Rect(top_card.x + 28, top_card.bottom - 72, 430, 50)
        check_rect = pygame.Rect(top_card.right - 388, top_card.bottom - 72, 360, 50)
        result_card = pygame.Rect(panel.x + 56, top_card.bottom + 24, panel.w - 112, 336)
        action_rect = pygame.Rect(result_card.centerx - 220, result_card.bottom - 74, 440, 54)
        return top_card, auto_rect, check_rect, result_card, action_rect

    @staticmethod
    def _fmt_size_mb(num_bytes):
        n = max(0, int(num_bytes or 0))
        if n <= 0:
            return ""
        if n < 1024 * 1024:
            return "%d КБ" % max(1, n // 1024)
        return "%.1f МБ" % (n / (1024.0 * 1024.0))

    @staticmethod
    def _wrap_text_lines(text_str, max_chars=74, max_lines=3):
        words = str(text_str or "").split()
        if not words:
            return []
        lines = []
        cur = ""
        for w in words:
            cand = (cur + " " + w).strip() if cur else w
            if len(cand) <= max_chars:
                cur = cand
            else:
                if cur:
                    lines.append(cur)
                cur = w
                if len(lines) >= max_lines:
                    break
        if cur and len(lines) < max_lines:
            lines.append(cur)
        return lines[:max_lines]

    def _draw_spinner(self, center, radius, color, width=3):
        surf = self.canvas
        cx, cy = int(center[0]), int(center[1])
        base_ang = self.menu_time * 5.2
        segs = 14
        arc_span = math.pi * 1.35
        pts = []
        for i in range(segs + 1):
            a = base_ang + (i / segs) * arc_span
            pts.append((cx + math.cos(a) * radius, cy + math.sin(a) * radius))
        pygame.draw.circle(surf, scale_color(color, 0.22), (cx, cy), radius, 1)
        if len(pts) >= 2:
            pygame.draw.lines(surf, color, False, pts, width)
        hx, hy = pts[-1]
        pygame.draw.circle(surf, WHITE, (int(hx), int(hy)), max(2, width))

    def _draw_update_dot(self, center, radius=6):
        pulse = 0.5 + 0.5 * math.sin(self.menu_time * 6.0)
        cx, cy = int(center[0]), int(center[1])
        glow(self.canvas, (cx, cy), GOLD, int(radius * (2.6 + 1.1 * pulse)), 0.48 + 0.25 * pulse)
        pygame.draw.circle(self.canvas, GOLD, (cx, cy), radius)
        pygame.draw.circle(self.canvas, WHITE, (cx, cy), max(2, radius // 2))

    def handle_version_tab_click(self, pos, panel):
        _top_card, auto_rect, check_rect, _result_card, action_rect = self.version_tab_layout(panel)
        snap = self.updater.snapshot()
        state = snap["state"]

        if auto_rect.collidepoint(pos):
            self.settings.set("auto_check_updates", not self.settings.get("auto_check_updates"))
            self.sound.play("grab", 0.02)
            return True

        if check_rect.collidepoint(pos):
            if not snap["is_busy"]:
                self.updater.check_for_updates(force=True)
                self.sound.play("grab", 0.02)
            else:
                self.sound.play("clink", 0.08)
            return True

        if action_rect.collidepoint(pos):
            if state == "available":
                started = self.updater.start_download_and_install(on_before_restart=self.save_before_update)
                self.sound.play("grab" if started else "clink", 0.02)
                return True
            if state == "downloading":
                self.updater.cancel_download()
                self.sound.play("grab", 0.02)
                return True
            if state == "error":
                self.updater.check_for_updates(force=True)
                self.sound.play("grab", 0.02)
                return True
        return False

    def draw_version_tab(self, panel):
        surf = self.canvas
        top_card, auto_rect, check_rect, result_card, action_rect = self.version_tab_layout(panel)
        snap = self.updater.snapshot()
        state = snap["state"]

        # ---------- ВЕРХНЯЯ КАРТОЧКА: ТЕКУЩАЯ ВЕРСИЯ + СТАТУС + АВТОПРОВЕРКА + КНОПКА ПРОВЕРКИ
        draw_chamfered_panel(surf, top_card, (10, 16, 34, 225), scale_color(CYAN, 0.72), 2, chamfer=16, corners="tl_br")
        self.text("SYS.VERSION // TELEMETRY & OTA MODULE", 12, scale_color(CYAN, 0.78), (top_card.x + 28, top_card.y + 22), "midleft", True)

        self.text(
            "ТЕКУЩАЯ ВЕРСИЯ:  %s" % snap["current_version"],
            30,
            WHITE,
            (top_card.x + 28, top_card.y + 66),
            "midleft",
            True,
        )

        # Статус-бейдж справа вверху карточки
        badge_map = {
            "idle": ("ОЖИДАНИЕ", GREY, (22, 28, 46, 220)),
            "checking": ("ПРОВЕРКА...", CYAN, (14, 38, 60, 230)),
            "up_to_date": ("АКТУАЛЬНО", GREEN, (14, 46, 38, 230)),
            "available": ("ЕСТЬ ОБНОВЛЕНИЕ", GOLD, (52, 38, 12, 235)),
            "downloading": ("ЗАГРУЗКА", GOLD, (52, 38, 12, 235)),
            "installing": ("УСТАНОВКА", GOLD, (52, 38, 12, 235)),
            "error": ("ОШИБКА", RED, (56, 18, 26, 235)),
        }
        b_label, b_col, b_fill = badge_map.get(state, ("СТАТУС", GREY, (20, 26, 44, 220)))
        badge_rect = pygame.Rect(top_card.right - 252, top_card.y + 38, 224, 42)
        draw_chamfered_panel(surf, badge_rect, b_fill, b_col, 2, chamfer=9, inner_border=False, ticks=False)
        self.text(b_label, 16, WHITE if state != "idle" else GREY, badge_rect.center, bold=True)

        mode_str = "Windows (.exe)" if getattr(sys, "frozen", False) else "Python (модульный)"
        self.text(
            "Последняя проверка: %s   •   Сборка: %s" % (snap["last_check_label"], mode_str),
            16,
            (175, 192, 220),
            (top_card.x + 28, top_card.y + 108),
            "midleft",
        )
        pygame.draw.line(surf, (30, 48, 82), (top_card.x + 24, top_card.y + 132), (top_card.right - 24, top_card.y + 132), 1)

        # Переключатель: Автопроверка при запуске
        auto_on = bool(self.settings.get("auto_check_updates"))
        ahv = auto_rect.collidepoint(self.mouse)
        acol = GREEN if auto_on else GREY
        draw_chamfered_panel(
            surf,
            auto_rect,
            (16, 46, 42, 228) if auto_on else (18, 24, 42, 215),
            acol if (auto_on or ahv) else (58, 72, 102),
            2 if ahv else 1,
            chamfer=10,
            inner_border=False,
            ticks=False,
        )
        self.text(
            "Автопроверка при запуске:  %s" % ("ВКЛ" if auto_on else "ВЫКЛ"),
            18,
            WHITE if auto_on else (185, 196, 218),
            auto_rect.center,
            bold=True,
        )

        # Кнопка: ПРОВЕРИТЬ ОБНОВЛЕНИЕ (блокируется при проверке/скачивании/установке)
        busy = snap["is_busy"]
        chv = check_rect.collidepoint(self.mouse) and not busy
        c_fill = (16, 22, 38, 185) if busy else ((22, 58, 88, 240) if chv else (14, 34, 58, 225))
        c_border = (52, 66, 94) if busy else (CYAN if chv else scale_color(CYAN, 0.72))
        draw_chamfered_panel(surf, check_rect, c_fill, c_border, 2 if chv else 1, chamfer=10, inner_border=False, ticks=False)
        if state == "checking":
            self._draw_spinner((check_rect.x + 34, check_rect.centery), 11, CYAN, 2)
            self.text("ПРОВЕРКА ОБНОВЛЕНИЙ...", 17, CYAN, (check_rect.centerx + 14, check_rect.centery), bold=True)
        else:
            self.text(
                "ПРОВЕРИТЬ ОБНОВЛЕНИЕ",
                18,
                GREY if busy else WHITE,
                check_rect.center,
                bold=True,
            )

        # ---------- НИЖНЯЯ КАРТОЧКА: РЕЗУЛЬТАТ ПРОВЕРКИ / CHANGELOG / ПРОГРЕСС / ОШИБКА
        if state == "idle":
            draw_chamfered_panel(surf, result_card, (10, 15, 30, 210), (58, 76, 112), 1, chamfer=16, corners="tr_bl")
            self.text("СТАТУС ОБНОВЛЕНИЙ", 22, WHITE, (result_card.centerx, result_card.y + 92), bold=True)
            self.text(
                "Проверка обновлений ещё не выполнялась.",
                19,
                (185, 200, 226),
                (result_card.centerx, result_card.y + 142),
            )
            self.text(
                "Нажмите «ПРОВЕРИТЬ ОБНОВЛЕНИЕ», чтобы сверить версию с сервером.",
                16,
                GREY,
                (result_card.centerx, result_card.y + 178),
            )
            self.text(
                "Рекорды (voidsling_record.json) и настройки (voidsling_settings.json) всегда сохраняются.",
                15,
                scale_color(CYAN, 0.78),
                (result_card.centerx, result_card.bottom - 52),
            )

        elif state == "checking":
            draw_chamfered_panel(surf, result_card, (10, 22, 42, 225), CYAN, 2, chamfer=16, corners="tr_bl")
            self._draw_spinner((result_card.centerx, result_card.y + 118), 30, CYAN, 4)
            self.text("ПРОВЕРКА ОБНОВЛЕНИЙ...", 24, WHITE, (result_card.centerx, result_card.y + 186), bold=True)
            self.text(
                "Запрос к серверу релизов выполняется в фоне без влияния на FPS.",
                16,
                (170, 202, 230),
                (result_card.centerx, result_card.y + 226),
            )

        elif state == "up_to_date":
            draw_chamfered_panel(surf, result_card, (10, 32, 30, 225), GREEN, 2, chamfer=16, corners="tr_bl")
            self.text(
                "ОБНОВЛЕНИЙ НЕТ — У ВАС ПОСЛЕДНЯЯ ВЕРСИЯ",
                24,
                GREEN,
                (result_card.centerx, result_card.y + 96),
                bold=True,
            )
            self.text(
                "Установлена актуальная сборка VOID SLING %s." % snap["current_version"],
                19,
                WHITE,
                (result_card.centerx, result_card.y + 150),
            )
            self.text(
                "Вы можете повторно проверить наличие релизов в любой момент кнопкой выше.",
                16,
                (175, 215, 200),
                (result_card.centerx, result_card.y + 194),
            )

        elif state == "available":
            ver = snap["latest_version"]
            draw_chamfered_panel(surf, result_card, (30, 24, 12, 232), GOLD, 2, chamfer=16, corners="tr_bl")
            size_txt = self._fmt_size_mb(snap["file_size"])
            hdr = "ДОСТУПНО ОБНОВЛЕНИЕ:  %s" % ver
            if size_txt:
                hdr += "   (%s)" % size_txt
            self.text(hdr, 24, GOLD, (result_card.x + 28, result_card.y + 34), "midleft", True)
            self.text("СПИСОК ИЗМЕНЕНИЙ (CHANGELOG):", 14, scale_color(CYAN, 0.85), (result_card.x + 28, result_card.y + 68), "midleft", True)

            log_box = pygame.Rect(result_card.x + 26, result_card.y + 84, result_card.w - 52, 158)
            draw_chamfered_panel(surf, log_box, (10, 14, 28, 215), scale_color(GOLD, 0.45), 1, chamfer=10, inner_border=False, ticks=False)
            lines = snap["changelog_lines"] or ["Улучшения стабильности, баланса и производительности."]
            for i, line in enumerate(lines[:6]):
                self.text(line, 16, (226, 234, 248), (log_box.x + 18, log_box.y + 22 + i * 24), "midleft")

            ahv = action_rect.collidepoint(self.mouse)
            draw_chamfered_panel(
                surf,
                action_rect,
                (76, 56, 14, 245) if ahv else (48, 36, 12, 235),
                GOLD,
                3 if ahv else 2,
                chamfer=12,
                inner_border=False,
                ticks=False,
            )
            if ahv:
                glow(surf, action_rect.center, GOLD, 44, 0.25)
            self.text("ОБНОВИТЬ ДО %s" % ver, 21, WHITE, action_rect.center, bold=True)

        elif state == "downloading":
            ver = snap["latest_version"]
            prog = clamp(snap["progress"], 0.0, 1.0)
            draw_chamfered_panel(surf, result_card, (16, 24, 42, 232), CYAN, 2, chamfer=16, corners="tr_bl")
            self.text("ЗАГРУЗКА ОБНОВЛЕНИЯ %s" % ver, 24, WHITE, (result_card.centerx, result_card.y + 62), bold=True)

            bar_rect = pygame.Rect(result_card.x + 64, result_card.y + 114, result_card.w - 128, 34)
            pct = int(round(prog * 100))
            if snap["total_bytes"] > 0:
                prog_lbl = "Скачивание %s... %d%%  •  %s / %s" % (
                    ver,
                    pct,
                    self._fmt_size_mb(snap["downloaded_bytes"]),
                    self._fmt_size_mb(snap["total_bytes"]),
                )
            else:
                prog_lbl = "Скачивание %s...  •  %s" % (ver, self._fmt_size_mb(snap["downloaded_bytes"]))
            self.bar(bar_rect.x, bar_rect.y, bar_rect.w, bar_rect.h, prog, CYAN, "%d%%" % pct)
            self.text(prog_lbl, 18, (210, 232, 250), (result_card.centerx, bar_rect.bottom + 34), bold=True)

            chv = action_rect.collidepoint(self.mouse)
            draw_chamfered_panel(
                surf,
                action_rect,
                (64, 22, 30, 240) if chv else (38, 16, 24, 225),
                RED if chv else scale_color(RED, 0.75),
                2,
                chamfer=12,
                inner_border=False,
                ticks=False,
            )
            self.text("ОТМЕНА", 20, WHITE, action_rect.center, bold=True)

        elif state == "installing":
            draw_chamfered_panel(surf, result_card, (26, 22, 14, 235), GOLD, 2, chamfer=16, corners="tr_bl")
            self._draw_spinner((result_card.centerx, result_card.y + 114), 30, GOLD, 4)
            self.text(
                "УСТАНОВКА %s И БЕЗОПАСНЫЙ ПЕРЕЗАПУСК..." % (snap["latest_version"] or ""),
                23,
                GOLD,
                (result_card.centerx, result_card.y + 184),
                bold=True,
            )
            self.text(
                "Проверка целостности файлов. Настройки и рекорды сохраняются автоматически.",
                16,
                (225, 220, 200),
                (result_card.centerx, result_card.y + 224),
            )

        else:  # error
            draw_chamfered_panel(surf, result_card, (38, 14, 20, 232), RED, 2, chamfer=16, corners="tr_bl")
            self.text("НЕ УДАЛОСЬ ПРОВЕРИТЬ ИЛИ УСТАНОВИТЬ ОБНОВЛЕНИЕ", 22, RED, (result_card.centerx, result_card.y + 62), bold=True)
            err_lines = self._wrap_text_lines(snap["error_message"] or snap["status_text"], max_chars=74, max_lines=3)
            for idx, ln in enumerate(err_lines):
                self.text(ln, 18, (245, 215, 220), (result_card.centerx, result_card.y + 118 + idx * 28))

            rhv = action_rect.collidepoint(self.mouse)
            draw_chamfered_panel(
                surf,
                action_rect,
                (64, 26, 34, 240) if rhv else (36, 18, 26, 225),
                RED if rhv else scale_color(RED, 0.78),
                2,
                chamfer=12,
                inner_border=False,
                ticks=False,
            )
            self.text("ПОВТОРИТЬ ПРОВЕРКУ", 20, WHITE, action_rect.center, bold=True)

    def handle_settings_click(self, pos):
        panel, tab_rects, rows, reset_rect, back_rect = self.settings_layout()
        for tid, _tl, tr in tab_rects:
            if tr.collidepoint(pos):
                self.settings_tab = tid
                self.dragging_slider = None
                self.sound.play("grab", 0.02)
                return
        if reset_rect.collidepoint(pos):
            self.settings.reset_defaults()
            self.apply_display_settings()
            self.rebuild_space_background(
                biome_key=getattr(self, "active_biome_key", None),
                map_seed=getattr(self, "_bg_seed", None),
                prop_kind=getattr(self, "_bg_prop_kind", None),
            )
            clear_glow_cache()
            self.sound.apply_volumes()
            self.music.apply_volume()
            self.sound.play("grab", 0.02)
            return
        if back_rect.collidepoint(pos):
            self.dragging_slider = None
            self.sound.play("grab", 0.02)
            self.set_state(self.settings_return_state)
            return
        if self.settings_tab == "version":
            self.handle_version_tab_click(pos, panel)
            return
        for item, _rr, cr, mr in rows:
            if mr is not None and mr.collidepoint(pos):
                mk = item["mute_key"]
                self.settings.set(mk, not self.settings.get(mk))
                self.on_setting_changed(mk)
                self.sound.play("grab", 0.02)
                return
            if cr.collidepoint(pos):
                kind = item["kind"]
                key = item["key"]
                if kind in ("slider", "slider_mute"):
                    self.dragging_slider = (item, cr)
                    self._update_slider_from_mouse(item, cr, pos[0], play_test=True)
                elif kind == "toggle":
                    self.settings.set(key, not self.settings.get(key))
                    self.on_setting_changed(key)
                    self.sound.play("grab", 0.02)
                elif kind == "cycle":
                    opts = item["options"]
                    cur = self.settings.get(key)
                    idx = opts.index(cur) if cur in opts else 0
                    nxt = opts[(idx + 1) % len(opts)]
                    self.settings.set(key, nxt)
                    self.on_setting_changed(key)
                    self.sound.play("grab", 0.02)
                return

    def draw_settings(self):
        panel, tab_rects, rows, reset_rect, back_rect = self.settings_layout()
        self.darken(195)
        draw_chamfered_panel(self.canvas, panel, (8, 12, 26, 244), CYAN, 2, chamfer=22, corners="tl_br")
        self.text("НАСТРОЙКИ СИСТЕМЫ", 36, WHITE, (panel.centerx, panel.y + 44), bold=True)

        # Вкладки (включая 4-ю вкладку ВЕРСИЯ с пульсирующей точкой новизны)
        has_upd = hasattr(self, "updater") and self.updater.has_update
        for tid, tlabel, tr in tab_rects:
            active = tid == self.settings_tab
            hv = tr.collidepoint(self.mouse)
            fill = (24, 52, 86, 240) if active else ((18, 30, 56, 225) if hv else (12, 16, 34, 210))
            bcol = GOLD if (tid == "version" and has_upd and not active) else (CYAN if active else (scale_color(CYAN, 0.55) if hv else (45, 58, 92)))
            draw_chamfered_panel(self.canvas, tr, fill, bcol, 3 if active else 2, chamfer=11, inner_border=False, ticks=False)
            self.text(tlabel, 19, WHITE if (active or hv) else GREY, tr.center, bold=active)
            if tid == "version" and has_upd:
                self._draw_update_dot((tr.right - 20, tr.y + 16), radius=5)

        if self.settings_tab == "version":
            self.draw_version_tab(panel)

        # Строки контролов
        for item, rr, cr, mr in rows:
            hv_row = rr.collidepoint(self.mouse)
            draw_rounded_panel(
                self.canvas,
                rr,
                (18, 25, 48, 205) if hv_row else (13, 18, 36, 175),
                (52, 74, 118) if hv_row else (28, 38, 66),
                1,
                10,
            )
            self.text(item["label"], 21, WHITE if hv_row else (210, 222, 242), (rr.x + 22, rr.centery), anchor="midleft", bold=False)

            kind = item["kind"]
            val = self.settings.get(item["key"])
            if kind in ("slider", "slider_mute"):
                lo, hi = item["min"], item["max"]
                frac = clamp((val - lo) / max(1, hi - lo), 0.0, 1.0)
                track_y = cr.centery
                track_rect = pygame.Rect(cr.x + 8, track_y - 5, cr.w - 86, 10)
                pygame.draw.rect(self.canvas, (22, 30, 56), track_rect, border_radius=5)
                fill_w = int(track_rect.w * frac)
                is_muted = kind == "slider_mute" and self.settings.get(item["mute_key"])
                scol = GREY if is_muted else CYAN
                if fill_w > 0:
                    pygame.draw.rect(self.canvas, scol, (track_rect.x, track_rect.y, fill_w, track_rect.h), border_radius=5)
                knob_x = track_rect.x + fill_w
                pygame.draw.circle(self.canvas, WHITE if not is_muted else GREY, (knob_x, track_y), 10)
                pygame.draw.circle(self.canvas, scol, (knob_x, track_y), 10, 2)
                self.text("%d%s" % (val, item.get("suffix", "")), 19, scol, (cr.right - 34, cr.centery), bold=True)
                if mr is not None:
                    mhv = mr.collidepoint(self.mouse)
                    mcol = RED if is_muted else GREEN
                    draw_rounded_panel(
                        self.canvas, mr,
                        (52, 20, 28, 230) if is_muted else (18, 42, 38, 220),
                        mcol if (mhv or is_muted) else scale_color(mcol, 0.7),
                        2, 9,
                    )
                    self.text("MUTE" if is_muted else "ВКЛ", 16, WHITE, mr.center, bold=True)
            elif kind == "toggle":
                on_txt = item.get("on_txt", "ВКЛ")
                off_txt = item.get("off_txt", "ВЫКЛ")
                tcol = GREEN if val else GREY
                hv_c = cr.collidepoint(self.mouse)
                draw_rounded_panel(
                    self.canvas, cr,
                    (18, 52, 46, 230) if val else (24, 28, 46, 220),
                    tcol if (val or hv_c) else (62, 74, 102),
                    2, 10,
                )
                self.text(on_txt if val else off_txt, 19, WHITE if val else GREY, cr.center, bold=True)
            elif kind == "cycle":
                fmt = item.get("fmt", str)
                hv_c = cr.collidepoint(self.mouse)
                draw_rounded_panel(
                    self.canvas, cr,
                    (24, 42, 74, 235) if hv_c else (16, 24, 48, 220),
                    CYAN if hv_c else scale_color(CYAN, 0.55),
                    2, 10,
                )
                self.text("<  %s  >" % fmt(val), 19, WHITE, cr.center, bold=True)

        # Нижние кнопки: СБРОСИТЬ ПО УМОЛЧАНИЮ | НАЗАД [ESC]
        rhv = reset_rect.collidepoint(self.mouse)
        draw_rounded_panel(
            self.canvas, reset_rect,
            (54, 26, 28, 235) if rhv else (26, 16, 24, 210),
            RED if rhv else scale_color(RED, 0.65),
            2, 12,
        )
        self.text("СБРОСИТЬ ПО УМОЛЧАНИЮ", 19, WHITE if rhv else (235, 190, 195), reset_rect.center, bold=True)

        bhv = back_rect.collidepoint(self.mouse)
        draw_rounded_panel(
            self.canvas, back_rect,
            (22, 54, 78, 235) if bhv else (14, 28, 48, 215),
            CYAN if bhv else scale_color(CYAN, 0.7),
            2, 12,
        )
        self.text("НАЗАД [ESC]", 20, WHITE, back_rect.center, bold=True)

    def draw_fps_overlay(self):
        if not self.settings.get("show_fps"):
            return
        fps_val = self.clock.get_fps()
        if self.world is not None and self.state in ("play", "pause", "upgrade", "boss_reward"):
            lbl = "FPS %3d • %.1f ms • P:%d • E:%d" % (
                int(round(fps_val)),
                self.frame_ms,
                len(self.world.particles),
                len(self.world.enemies),
            )
            bw = 336
        else:
            lbl = "FPS %3d • %.1f ms" % (int(round(fps_val)), self.frame_ms)
            bw = 216
        box = pygame.Rect(W - bw - 16, 16, bw, 36)
        draw_chamfered_panel(self.canvas, box, (8, 12, 24, 215), scale_color(CYAN, 0.68), 1, chamfer=8, inner_border=False, ticks=False)
        self.text(lbl, 15, CYAN, box.center, bold=True)


    def bar(self, x, y, width, height, ratio, color, label=""):
        surf = self.canvas
        c = max(3, min(7, height // 3))
        bg_pts = chamfer_points(x, y, width, height, c, "tl_br")
        pygame.draw.polygon(surf, (13, 19, 36), bg_pts)
        fill = int(width * clamp(ratio, 0, 1))
        if fill > 3:
            f_pts = chamfer_points(x, y, fill, height, min(c, fill // 3), "tl_br")
            pygame.draw.polygon(surf, scale_color(color, 0.72), f_pts)
            pygame.draw.rect(surf, color, (x + min(c, fill // 3), y + 1, max(1, fill - min(c, fill // 3) - 2), max(2, height // 5)))
        pygame.draw.polygon(surf, scale_color(color, 0.65), bg_pts, 1)
        if label:
            self.text(label, max(12, int(height * 0.58)), WHITE, (x + width / 2, y + height / 2), bold=True)

    def draw_level_segments(self, x, y, width, height, current_level, max_level, color, next_preview=False):
        """Рисует сегментированную шкалу уровня навыка/модуля (заполненные + мягкая подсветка следующего)."""
        surf = self.canvas
        total = max(1, int(max_level))
        cur = clamp(int(current_level), 0, total)
        gap = 6 if total <= 4 else 4
        seg_w = max(8, (int(width) - gap * (total - 1)) // total)
        actual_w = seg_w * total + gap * (total - 1)
        sx0 = int(x) + (int(width) - actual_w) // 2
        cham = max(2, min(5, int(height) // 3, seg_w // 4))
        pulse = 0.5 + 0.5 * math.sin(self.menu_time * 6.5)

        for idx in range(total):
            sx = sx0 + idx * (seg_w + gap)
            pts = chamfer_points(sx, int(y), seg_w, int(height), cham, "tl_br")
            if idx < cur:
                pygame.draw.polygon(surf, scale_color(color, 0.85), pts)
                pygame.draw.polygon(surf, color, pts, 2)
                if height >= 8 and seg_w > cham + 4:
                    pygame.draw.line(surf, WHITE, (sx + cham + 1, int(y) + 2), (sx + seg_w - 3, int(y) + 2), 1)
            elif next_preview and idx == cur:
                prev_col = mix_color(scale_color(color, 0.35), color, 0.40 + 0.45 * pulse)
                pygame.draw.polygon(surf, prev_col, pts)
                pygame.draw.polygon(surf, mix_color(color, WHITE, 0.25 + 0.35 * pulse), pts, 2)
            else:
                pygame.draw.polygon(surf, (14, 20, 38), pts)
                pygame.draw.polygon(surf, (46, 62, 92), pts, 1)

    def draw_hud(self, cam):
        world = self.world
        if world is None:
            return
        p = world.player
        surf = self.canvas

        # 1. Левая тактическая панель телеметрии корабля
        hp_ratio = clamp(p.hp / max(1.0, p.max_hp), 0.0, 1.0)
        hull_crit = hp_ratio < 0.30
        panel_h = 212 if world.upgrades["chrono_grip"] else 188
        panel = pygame.Rect(24, 20, 398, panel_h)
        p_border = RED if (hull_crit and int(self.menu_time * 8) % 2 == 0) else (60, 125, 165)
        draw_chamfered_panel(surf, panel, (7, 11, 22, 212), p_border, 2 if hull_crit else 1, chamfer=16, corners="tl_br")
        self.text("TELEMETRY // HULL & GRAV-CORE", 12, scale_color(CYAN, 0.75), (panel.x + 22, panel.y + 13), "midleft", True)

        self.bar(42, 42, 362, 26, hp_ratio, RED, "КОРПУС  %d / %d" % (math.ceil(p.hp), int(p.max_hp)))
        sh_lbl = "ЩИТ  %d / %d" % (int(p.shield), int(p.max_shield))
        if world.upgrades["predator_reactor"] > 0:
            sh_lbl += "  [ХИЩНИК]"
        elif p.shield_delay > 0 and p.shield < p.max_shield:
            sh_lbl += "  (%.1fс)" % p.shield_delay
        self.bar(42, 75, 362, 24, p.shield / max(1.0, p.max_shield), BLUE, sh_lbl)

        if world.beam_overheat > 0:
            heat_col = RED
            heat_lbl = "ПЕРЕГРЕВ ЛУЧА  %.1fс" % world.beam_overheat
        else:
            heat_col = RED if world.beam_heat > 80 else (ORANGE if world.beam_heat > 55 else CYAN)
            heat_lbl = "НАГРЕВ ЛУЧА  %d%%" % int(world.beam_heat)
        self.bar(42, 108, 362, 21, world.beam_heat / 100.0, heat_col, heat_lbl)

        t_col = GOLD if world.sling_tension >= 0.80 else (CYAN if world.sling_tension >= 0.35 else GREY)
        t_lbl = "СВЕРХБРОСОК %d%% [СБРОС]" % int(world.sling_tension * 100) if 0.80 <= world.sling_tension <= 0.95 else (
            "СВЕРХБРОСОК %d%%" % int(world.sling_tension * 100) if world.sling_tension >= 0.80 else "НАТЯЖЕНИЕ  %d%%" % int(world.sling_tension * 100)
        )
        self.bar(42, 136, 362, 21, world.sling_tension, t_col, t_lbl)
        zx1 = 42 + int(362 * 0.80)
        zx2 = 42 + int(362 * 0.95)
        pygame.draw.line(surf, WHITE, (zx1, 136), (zx1, 157), 2)
        pygame.draw.line(surf, WHITE, (zx2, 136), (zx2, 157), 2)

        if world.upgrades["chrono_grip"]:
            self.bar(42, 165, 362, 18, world.slow_energy, PURPLE, "ХРОНО-ФОКУС")

        # Серия убийств без урона по корпусу (бонус к очкам) и предупреждение подавления
        extra_y = panel.bottom + 10
        if world.greed_bonus > 0:
            greed_rect = pygame.Rect(24, extra_y, 268, 34)
            draw_chamfered_panel(surf, greed_rect, (28, 20, 8, 205), GOLD, 1, chamfer=8)
            self.text("СЕРИЯ +%d%% ОЧК. (%d уб.)" % (int(world.greed_bonus * 100), world.no_hull_kills), 15, GOLD, greed_rect.center, bold=True)
            extra_y += 44

        if p.suppressed > 0:
            self.text("ГРАВИЛУЧ ПОДАВЛЕН!", 21, VIOLET, (220, extra_y + 14), bold=True)

        # 2. Нижняя панель 3 активных скилов: [SPACE]  [E / SHIFT]  [Q]
        sw, sh, sgap = 220, 74, 18
        sx0 = W // 2 - (3 * sw + 2 * sgap) // 2
        sy0 = H - sh - 20
        for idx, slot in enumerate(SKILL_SLOTS):
            sk_key = world.equipped_skills[slot]
            _, sk_name, _, sk_col, _, sk_heat, _ = ACTIVE_SKILLS[sk_key]
            cd = world.skill_cd[slot]
            mcd = max(0.01, world.skill_max_cd[slot])
            ready = cd <= 0.01
            rect = pygame.Rect(sx0 + idx * (sw + sgap), sy0, sw, sh)
            fill = (*scale_color(sk_col, 0.20), 218) if ready else (10, 14, 26, 205)
            border = sk_col if ready else (50, 62, 88)
            draw_chamfered_panel(surf, rect, fill, border, 2 if ready else 1, chamfer=12, corners="tl_br")
            if not ready:
                frac = clamp(cd / mcd, 0.0, 1.0)
                ch = int((sh - 6) * frac)
                surf.fill((7, 10, 18), (rect.x + 5, rect.bottom - 3 - ch, sw - 10, ch))
            ic = V(rect.x + 30, rect.centery)
            sides = 3 + (idx * 2)
            pygame.draw.polygon(surf, sk_col if ready else GREY, [ic + from_angle(i * TAU / sides, 14) for i in range(sides)], 2)
            self.text("[%s]" % SLOT_LABELS[slot], 13, GOLD if ready else GREY, (rect.x + 56, rect.y + 18), "midleft", True)
            if sk_heat > 0:
                self.text("+%d%% ЖАР" % int(sk_heat), 12, ORANGE, (rect.right - 12, rect.y + 18), "midright", True)
            self.text(sk_name[:16], 15, WHITE if ready else GREY, (rect.x + 56, rect.y + 42), "midleft", True)
            if not ready:
                self.text("%.1fс" % cd, 17, WHITE, (rect.right - 12, rect.y + 52), "midright", True)
            else:
                self.text("ГОТОВ", 13, GREEN, (rect.right - 12, rect.y + 54), "midright", True)

        # 3. Центр сверху: тактическая плашка волны, сектора и полоса босса/мини-босса
        sec_accent = world.biome["accent"]
        wave_box = pygame.Rect(W // 2 - 196, 16, 392, 92)
        draw_chamfered_panel(surf, wave_box, (7, 11, 22, 208), scale_color(sec_accent, 0.62), 1, chamfer=14, corners="all")
        self.text("СЕКТОР: %s" % world.biome["name"], 13, sec_accent, (W / 2, 32), bold=True)
        self.text("ВОЛНА %02d" % world.wave, 32, WHITE, (W / 2, 60), bold=True)
        left = len([e for e in world.enemies if not e.dead]) + len(world.spawn_queue)
        self.text("УГРОЗ В СЕКТОРЕ: %d" % left, 14, scale_color(CYAN, 0.85), (W / 2, 92), bold=True)

        boss = world.boss
        if boss is not None and not boss.dead:
            color = GREEN if boss.recovery > 0 else boss.color
            label = "%s  //  ФАЗА %d/3  //  БРОНЯ %d%%" % (
                boss.name, boss.phase, 0 if boss.recovery > 0 else int(boss.armor * 100)
            )
            self.bar(W // 2 - 340, 118, 680, 28, boss.hp / boss.max_hp, color, label)
            if boss.max_shield > 0:
                self.bar(
                    W // 2 - 340, 150, 680, 16, boss.shield / boss.max_shield, CYAN,
                    "ФАЗОВЫЙ ЩИТ %d / %d" % (math.ceil(boss.shield), int(boss.max_shield))
                )
        elif world.miniboss is not None and not world.miniboss.dead:
            mb = world.miniboss
            self.bar(W // 2 - 260, 118, 520, 26, mb.hp / mb.max_hp, mb.color, "МИНИ-БОСС // %s" % mb.name)
            if mb.shield > 0:
                self.bar(W // 2 - 260, 148, 520, 14, mb.shield / mb.max_shield, CYAN)

        if world.boss_victory_timer > 0:
            self.text("БОСС ПОВЕРЖЕН", 54, GOLD, (W / 2, 220), bold=True)
            self.text("+18 корпус  •  полный щит  •  открывается уникальная реликвия", 22, WHITE, (W / 2, 270))

        # 4. Правый верхний блок счёта и комбо
        score_box = pygame.Rect(W - 284, 58 if self.settings.get("show_fps") else 20, 260, 92)
        draw_chamfered_panel(surf, score_box, (7, 11, 22, 205), scale_color(GOLD, 0.60), 1, chamfer=12, corners="tr_bl")
        self.text("%d" % world.score, 38, YELLOW, (score_box.right - 18, score_box.y + 34), "midright", True)
        self.text("РЕКОРД  %d" % max(self.record["score"], world.score), 15, GREY, (score_box.right - 18, score_box.y + 72), "midright", True)
        if world.combo > 0:
            self.text("КОМБО x%.1f" % world.multiplier, 30, ORANGE, (W - 28, score_box.bottom + 24), "midright", True)
            self.bar(W - 228, score_box.bottom + 44, 200, 8, world.combo_timer / 3.6, ORANGE)

        # 5. Левый нижний список установленных реликвий и модулей (с уровнем X/MAX и мини-сегментами)
        y = H - 30
        for relic in world.relics:
            self.text("★ %s" % BOSS_RELICS[relic][0], 17, BOSS_RELICS[relic][2], (28, y), "midleft", True)
            y -= 24
        for key, level in world.upgrades.items():
            if level > 0 and key != "hull_patch":
                m_name, _m_desc, m_col, m_max, _, _, _ = UPGRADES[key]
                short_name = m_name[:19]
                self.text("▪ %s" % short_name, 15, m_col, (28, y), "midleft", True)
                self.draw_level_segments(258, y - 5, 62, 10, level, m_max, m_col, next_preview=False)
                self.text("%d/%d" % (level, m_max), 14, WHITE, (330, y), "midleft", True)
                y -= 23

        # 6. Индикаторы врагов за экраном
        center = V(W / 2, H / 2)
        for enemy in world.enemies:
            pos = enemy.pos - cam
            if 0 <= pos.x <= W and 0 <= pos.y <= H:
                continue
            direction = safe_norm(pos - center)
            scale = min((W / 2 - 34) / max(abs(direction.x), 1e-6), (H / 2 - 34) / max(abs(direction.y), 1e-6))
            tip = center + direction * scale
            angle = math.atan2(direction.y, direction.x)
            sz = 17 if isinstance(enemy, (Boss, MiniBoss)) else 12
            pygame.draw.polygon(
                surf,
                GOLD if enemy.elite else enemy.color,
                [tip + from_angle(angle, sz), tip + from_angle(angle + 2.5, sz * 0.9), tip + from_angle(angle - 2.5, sz * 0.9)],
            )

        # 7. Критическая индикация корпуса при HP < 30%
        if hull_crit and not world.game_over:
            pulse = clamp(0.55 + 0.45 * math.sin(self.menu_time * 9.0), 0.0, 1.0)
            ccol = scale_color(RED, pulse)
            draw_tactical_corners(surf, pygame.Rect(14, 14, W - 28, H - 28), ccol, length=58, width=3)
            warn_r = pygame.Rect(W // 2 - 190, H - 126, 380, 28)
            warn_alpha = int(clamp(190 * pulse, 0, 255))
            draw_chamfered_panel(surf, warn_r, (48, 8, 14, warn_alpha), ccol, 1, chamfer=8, inner_border=False, ticks=False)
            self.text("WARNING // HULL CRITICAL", 16, WHITE if pulse > 0.7 else RED, warn_r.center, bold=True)

        # 8. Баннер новой волны
        if world.wave_banner > 0 and world.boss_victory_timer <= 0:
            k = min(1.0, world.wave_banner)
            boss_wave = world.wave % Boss.INTERVAL == 0
            mb_wave = (world.wave in MINIBOSS_WAVES) or (world.wave > 27 and world.wave % 5 == 3)
            if boss_wave:
                title, color = "БОСС // ВОЛНА %d" % world.wave, MAGENTA
            elif mb_wave:
                title, color = "МИНИ-БОСС // ВОЛНА %d" % world.wave, GOLD
            else:
                title, color = "ВОЛНА %02d" % world.wave, CYAN
            if world.wave == 1:
                self.text(
                    "СЕКТОР: %s  //  %s" % (world.biome["name"], world.layout_name),
                    22,
                    scale_color(world.biome["accent"], 0.35 + 0.65 * k),
                    (W / 2, 182),
                    bold=True,
                )
            self.text(title, 68 if (boss_wave or mb_wave) else 78, scale_color(color, 0.25 + 0.75 * k), (W / 2, 232), bold=True)
            tips = {
                1: "Раскручивай астероиды до 80–100% (Сверхбросок) • Тяжёлые камни пробивают броню",
                2: "Береги корпус: щит перезаряжается 6.5 с • Отпускай на 80–95% для Активного сброса нагрева",
                3: "Появились элиты, Грави-подавитель и Мини-босс • Сбивай щиты и бей Сверхброском",
                4: "Тяжёлые штурмовики ведут подавляющий огонь • Используй астероиды как щит",
            }
            if boss_wave:
                self.text("Сбей фазовый щит и бей в открытое зелёное ядро — вне окна броня режет 45% урона!", 23, WHITE, (W / 2, 296))
            elif world.wave in tips:
                self.text(tips[world.wave], 22, WHITE, (W / 2, 296))

    def draw_minimap(self):
        world = self.world
        if world is None:
            return
        w = 460 if self.show_big_map else 284
        h = int(w * WORLD_H / WORLD_W)
        x0 = (W - w) // 2 if self.show_big_map else W - w - 24
        y0 = (H - h) // 2 if self.show_big_map else H - h - 20
        sx, sy = w / WORLD_W, h / WORLD_H
        surf = self.canvas
        mrect = pygame.Rect(x0, y0, w, h)
        draw_chamfered_panel(surf, mrect, (6, 10, 22, 210), scale_color(CYAN, 0.58), 1, chamfer=12, corners="tl_br")
        # Внутренняя координатная сетка радара
        for frac in (0.25, 0.5, 0.75):
            pygame.draw.line(surf, (16, 28, 48), (int(x0 + w * frac), y0 + 6), (int(x0 + w * frac), y0 + h - 6), 1)
            pygame.draw.line(surf, (16, 28, 48), (x0 + 6, int(y0 + h * frac)), (x0 + w - 6, int(y0 + h * frac)), 1)

        def project(pos):
            return (int(x0 + pos.x * sx), int(y0 + pos.y * sy))

        pygame.draw.circle(surf, scale_color(world.biome["well_outer"], 0.92), project(world.well_pos), max(4, int(world.well_radius * sx)), 1)
        pygame.draw.circle(surf, (10, 4, 20), project(world.well_pos), max(2, int(world.well_radius * sx * 0.6)))
        for s in world.shards:
            surf.fill(scale_color(s.color, 0.7), (*project(s.pos), 2, 2))
        for mine in world.mines:
            pygame.draw.circle(surf, ORANGE, project(mine.pos), 3)
        for enemy in world.enemies:
            if enemy.warp > 0:
                continue
            rad = 7 if isinstance(enemy, Boss) else (5 if isinstance(enemy, MiniBoss) else (4 if enemy.elite else 3))
            pygame.draw.circle(surf, GOLD if enemy.elite else enemy.color, project(enemy.pos), rad)
        for ast in world.asteroids:
            surf.fill(scale_color(ast.color, 0.55), (*project(ast.pos), 2, 2))
        px, py = project(world.player.pos)
        pygame.draw.circle(surf, WHITE, (px, py), 4)
        pygame.draw.circle(surf, CYAN, (px, py), 7, 1)
        self.text("RADAR // M", 11, scale_color(CYAN, 0.75), (x0 + w - 10, y0 + 12), "midright", True)

    def _has_grabbable_under_cursor(self):
        if self.world is None or self.world.held is not None:
            return False
        w = self.world
        aim_w = self.mouse + self.camera
        max_r = w.beam_range + 45.0
        for ast in w.asteroids:
            if ast.pos.distance_to(aim_w) <= ast.radius + 36 and ast.pos.distance_to(w.player.pos) <= max_r:
                return True
        for m in w.mines:
            if m.pos.distance_to(aim_w) <= m.radius + 32 and m.pos.distance_to(w.player.pos) <= max_r:
                return True
        for e in w.enemies:
            if not e.dead and e.stun > 0 and e.mass <= 2.0 and e.pos.distance_to(aim_w) <= e.radius + 34 and e.pos.distance_to(w.player.pos) <= max_r:
                return True
        for b in w.bullets:
            if b.heavy and b.pos.distance_to(aim_w) <= b.radius + 30 and b.pos.distance_to(w.player.pos) <= max_r:
                return True
        return False

    def draw_crosshair(self):
        surf = self.canvas
        m = self.mouse
        mx, my = int(m.x), int(m.y)

        # В меню/интерфейсах — чёткий sci-fi указатель-шеврон
        if self.state != "play" or self.world is None:
            pts = [(mx, my), (mx + 14, my + 8), (mx + 7, my + 10), (mx + 9, my + 18)]
            pygame.draw.polygon(surf, (12, 24, 42), pts)
            pygame.draw.polygon(surf, CYAN, pts, 2)
            pygame.draw.circle(surf, WHITE, (mx, my), 2)
            return

        w = self.world
        # 1) Перегрев луча: красный перечёркнутый ромб
        if w.beam_overheat > 0:
            pulse = 1.0 if int(self.menu_time * 12) % 2 == 0 else 0.45
            col = scale_color(RED, pulse)
            r = 16
            pts = [(mx, my - r), (mx + r, my), (mx, my + r), (mx - r, my)]
            pygame.draw.polygon(surf, col, pts, 2)
            pygame.draw.line(surf, col, (mx - 10, my - 10), (mx + 10, my + 10), 2)
            pygame.draw.line(surf, col, (mx + 10, my - 10), (mx - 10, my + 10), 2)
            return

        # 2) Удержание камня/объекта: заполняемое кольцо натяжения вокруг курсора
        if w.held is not None:
            tens = clamp(w.sling_tension, 0.0, 1.0)
            col = GOLD if tens >= 0.80 else CYAN
            draw_diegetic_arc(surf, m, 22.0, -math.pi / 2, -math.pi / 2 + TAU, tens, col, (28, 42, 68), width=3, segments=24)
            pygame.draw.circle(surf, WHITE if tens >= 0.80 else col, (mx, my), 3)
            for i in range(4):
                a = self.menu_time * 2.5 + i * math.pi / 2
                p1 = m + from_angle(a, 10)
                p2 = m + from_angle(a, 16)
                pygame.draw.line(surf, col, p1, p2, 2)
            return

        # 3) Наведение на захватываемый объект: схлопывающиеся скобки захвата
        if self._has_grabbable_under_cursor():
            snap = int(3.0 * math.sin(self.menu_time * 14.0))
            box = pygame.Rect(mx - 17 + snap, my - 17 + snap, 34 - snap * 2, 34 - snap * 2)
            draw_tactical_corners(surf, box, GOLD, length=9, width=2)
            pygame.draw.circle(surf, CYAN, (mx, my), 3)
            return

        # 4) Свободный полёт: тонкое тактическое перекрестие
        col = CYAN if self.lmb else WHITE
        pygame.draw.circle(surf, scale_color(col, 0.55), (mx, my), 10, 1)
        pygame.draw.circle(surf, col, (mx, my), 2)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            pygame.draw.line(surf, col, (mx + dx * 7, my + dy * 7), (mx + dx * 18, my + dy * 18), 2)

    def darken(self, alpha):
        self.dim.set_alpha(alpha)
        self.canvas.blit(self.dim, (0, 0))

    def draw_vector_logo(self, cx, cy, t, alpha=255):
        """Кастомный векторный логотип VOID SLING с наклонным гравитационным кольцом и неоновым ореолом."""
        surf = self.canvas
        glow(surf, (cx, cy), CYAN, 155, 0.24 * (alpha / 255.0))
        glow(surf, (cx + 120, cy - 8), PURPLE, 120, 0.22 * (alpha / 255.0))
        # Задняя половина наклонного орбитального грави-кольца
        back_pts = []
        front_pts = []
        tilt = -0.24
        ct, st = math.cos(tilt), math.sin(tilt)
        for i in range(49):
            a = i * TAU / 48
            lx = math.cos(a) * 265
            ly = math.sin(a) * 44
            px = cx + lx * ct - ly * st
            py = cy + 4 + lx * st + ly * ct
            if math.sin(a) < 0:
                back_pts.append((px, py))
            else:
                front_pts.append((px, py))
        if len(back_pts) >= 2:
            pygame.draw.lines(surf, scale_color(PURPLE, 0.58), False, back_pts, 2)

        # Векторный текст логотипа с лёгким неоновым дублированием
        for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3)):
            self.text("VOID SLING", 74, scale_color(CYAN, 0.28), (cx + dx, cy + dy), bold=True, alpha=alpha)
        self.text("VOID SLING", 74, WHITE, (cx, cy), bold=True, alpha=alpha)
        # Передняя дуга грави-кольца и орбитальный маркер
        if len(front_pts) >= 2:
            pygame.draw.lines(surf, scale_color(CYAN, 0.85), False, front_pts, 2)
        oa = t * 1.35
        olx, oly = math.cos(oa) * 265, math.sin(oa) * 44
        op = (cx + olx * ct - oly * st, cy + 4 + olx * st + oly * ct)
        glow(surf, op, GOLD, 16, 0.85)
        pygame.draw.circle(surf, GOLD, (int(op[0]), int(op[1])), 4)

    def draw_buttons(self, anim_time=10.0):
        for idx, (action, label, rect) in enumerate(self.menu_buttons()):
            prog = ease_out_cubic((anim_time - 0.14 - idx * 0.08) / 0.36)
            offset_y = int((1.0 - prog) * 26)
            r = rect.move(0, offset_y)
            hover = r.collidepoint(self.mouse) and prog > 0.6
            if hover and self.hovered_id != action:
                self.hovered_id = action
                self.sound.play("hover", 0.08)
            if hover:
                r = r.inflate(10, 4)
                glow(self.canvas, r.center, CYAN, 100, 0.22)
            fill = (22, 46, 78, int(235 * prog)) if hover else (11, 16, 32, int(218 * prog))
            border = CYAN if hover else (62, 92, 142)
            draw_chamfered_panel(self.canvas, r, fill, border, 2 if hover else 1, chamfer=14)
            self.text(label, 24, WHITE if hover else (195, 214, 240), r.center, bold=True, alpha=int(255 * prog))

    def title(self, string, size, color, y, alpha=255):
        for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3)):
            self.text(string, size, scale_color(color, 0.28), (W / 2 + dx, y + dy), bold=True, alpha=alpha)
        self.text(string, size, color, (W / 2, y), bold=True, alpha=alpha)

    # ---------- 1. АСИММЕТРИЧНОЕ ГЛАВНОЕ МЕНЮ + ЖИВАЯ ДИОРАМА (38% / 62%)
    def draw_menu(self):
        t = self.menu_time
        surf = self.canvas
        # Мягкий 3D-параллакс камеры и пыли от движения мыши
        px = (self.mouse.x - W / 2) * 0.065
        py = (self.mouse.y - H / 2) * 0.065
        cam = V(t * 28 + px * 2.2, math.sin(t * 0.22) * 65 + py * 2.2)
        self.draw_background(cam)

        # Тонкая тактическая координатная сетка на фоне
        if self.settings.get("arena_grid"):
            grid_col = (13, 20, 38)
            gx = int(-cam.x * 0.30 % 180)
            while gx < W:
                pygame.draw.line(surf, grid_col, (gx, 0), (gx, H), 1)
                gx += 180
            gy = int(-cam.y * 0.30 % 180)
            while gy < H:
                pygame.draw.line(surf, grid_col, (0, gy), (W, gy), 1)
                gy += 180

        # ПРАВАЯ ЗОНА (62%): ЖИВАЯ ФИЗИЧЕСКАЯ ДИОРАМА
        self.diorama.draw(surf, V(-px * 0.85, -py * 0.85), self.settings)

        # Декоративная телеметрия в правом нижнем углу диорамы
        tele_r = pygame.Rect(W - 410, H - 84, 382, 58)
        draw_chamfered_panel(surf, tele_r, (7, 11, 22, 185), scale_color(PURPLE, 0.55), 1, chamfer=10, corners="tr_bl")
        self.text("ORBITAL DIORAMA // AUTOPILOT SIM", 13, scale_color(CYAN, 0.85), (tele_r.x + 18, tele_r.y + 18), "midleft", True)
        self.text("SINGULARITY WELL: SEC-07  •  BUILD %s" % APP_VERSION, 12, GREY, (tele_r.x + 18, tele_r.y + 40), "midleft")

        # ЛЕВАЯ ТАКТИЧЕСКАЯ ПАНЕЛЬ (38% ширины = 730 px)
        left_panel = pygame.Rect(28, 24, 696, H - 48)
        draw_chamfered_panel(surf, left_panel, (7, 11, 22, 232), scale_color(CYAN, 0.72), 2, chamfer=24, corners="tl_br")

        # Верхние тех-метки телеметрии
        self.text("SYS.ONLINE // GRAV-CORE %s" % APP_VERSION, 13, scale_color(GREEN, 0.90), (64, 52), "midleft", True)
        self.text("SEC.07-ALPHA  •  1920x1080", 13, scale_color(CYAN, 0.70), (left_panel.right - 28, 52), "midright", True)
        pygame.draw.line(surf, (26, 46, 78), (58, 72), (left_panel.right - 28, 72), 1)

        # Кастомный векторный логотип VOID SLING
        title_prog = ease_out_cubic(self.state_time / 0.45)
        self.draw_vector_logo(left_panel.centerx, 168, t, alpha=int(255 * title_prog))
        self.text(
            "TACTICAL SINGULARITY  //  HARDCORE EDITION",
            15,
            scale_color(CYAN, 0.85),
            (left_panel.centerx, 234),
            bold=True,
            alpha=int(255 * title_prog),
        )

        # Компактная плашка рекорда
        rec_r = pygame.Rect(64, 272, 616, 48)
        draw_chamfered_panel(surf, rec_r, (16, 18, 34, 200), scale_color(GOLD, 0.65), 1, chamfer=10, corners="tr_bl")
        if self.record["score"] > 0:
            self.text(
                "ЛУЧШИЙ ВЫЛЕТ:  %d ОЧК.   //   ВОЛНА %02d" % (self.record["score"], self.record["wave"]),
                18, GOLD, rec_r.center, bold=True,
            )
        else:
            self.text("НЕТ ЗАПИСЕЙ ЧЁРНОГО ЯЩИКА  //  ГОТОВ К ВЫЛЕТУ", 16, GREY, rec_r.center, bold=True)

        # Вертикальное меню с плавным ease-out выездом вправо, шевроном и подписью
        subtitles = {
            "play": "ЗАПУСК ОРБИТАЛЬНОГО ПАТРУЛЯ  //  РЕЖИМ: " + DIFFICULTIES[self.difficulty]["name"],
            "settings": "ГРАФИКА, ЭФФЕКТЫ, АУДИОЯДРО И ПРЕСЕТЫ",
            "codex": "СПРАВОЧНИК ВРАГОВ, БОССОВ, АСТЕРОИДОВ И УПРАВЛЕНИЯ",
            "quit": "ЗАВЕРШИТЬ СЕССИЮ И СОХРАНИТЬ ПРОФИЛЬ",
        }
        for idx, (action, label, rect) in enumerate(self.menu_buttons()):
            hv_val = self.menu_hover_anim.get(action, 0.0)
            slide_x = int(24 * ease_out_cubic(hv_val))
            r = rect.move(slide_x, 0)
            hover = rect.collidepoint(self.mouse)
            if hover and self.hovered_id != action:
                self.hovered_id = action
                self.sound.play("hover", 0.08)
            col = CYAN if action != "quit" else RED
            fill = (*scale_color(col, 0.22), 235) if hover else (11, 16, 30, 210)
            border = col if hover else (46, 68, 106)
            draw_chamfered_panel(surf, r, fill, border, 2 if hover else 1, chamfer=14, corners="tl_br")
            if hv_val > 0.05:
                glow(surf, (r.x + 14, r.centery), col, 38, 0.35 * hv_val)
                self.text(">>", 24, col, (r.x + 24, r.centery - 6), "midleft", True, alpha=int(255 * hv_val))
            tx = r.x + 28 + int(28 * hv_val)
            self.text(label, 24, WHITE if hover else (196, 214, 238), (tx, r.y + 26), "midleft", True)
            self.text(subtitles[action], 12, scale_color(col, 0.90) if hover else (110, 128, 160), (tx, r.y + 52), "midleft")
            if action == "settings" and hasattr(self, "updater") and self.updater.has_update:
                self._draw_update_dot((r.right - 26, r.y + 22), radius=6)
                snap = self.updater.snapshot()
                self.text(snap["latest_version"], 13, GOLD, (r.right - 44, r.y + 22), "midright", True)

        # Компактный блок выбора сложности с шевронами угрозы, полосой опасности и модификаторами
        pygame.draw.line(surf, (26, 46, 78), (58, 748), (left_panel.right - 28, 748), 1)
        self.text("УРОВЕНЬ УГРОЗЫ СЕКТОРА", 14, scale_color(CYAN, 0.80), (64, 768), "midleft", True)
        threat_chevrons = {"standard": ">", "veteran": ">>", "nightmare": ">>>"}
        for key, rect in self.diff_pills():
            info = DIFFICULTIES[key]
            sel = key == self.difficulty
            hv = rect.collidepoint(self.mouse)
            col = info["color"]
            fill = (*scale_color(col, 0.26), 235) if sel else (12, 16, 30, 200)
            border = col if (sel or hv) else (48, 62, 92)
            draw_chamfered_panel(surf, rect, fill, border, 2 if sel else 1, chamfer=10, inner_border=False, ticks=False)
            self.text("%s %s" % (threat_chevrons[key], info["name"]), 17, WHITE if sel else GREY, rect.center, bold=True)

        # Цветная полоса опасности + краткие модификаторы выбранной сложности
        dinfo = DIFFICULTIES[self.difficulty]
        dcol = dinfo["color"]
        danger_frac = {"standard": 0.32, "veteran": 0.72, "nightmare": 1.0}[self.difficulty]
        self.bar(64, 848, 616, 10, danger_frac, dcol)
        mod_box = pygame.Rect(64, 868, 616, 128)
        draw_chamfered_panel(surf, mod_box, (10, 14, 28, 195), scale_color(dcol, 0.55), 1, chamfer=10, inner_border=False, ticks=False)
        mods = [
            "HP ВРАГОВ: x%.2f  •  ПУЛИ: x%.2f" % (dinfo["hp"], dinfo["proj_speed"]),
            "ВХОДЯЩИЙ УРОН: x%.2f" % dinfo.get("damage_taken", 1.0),
            "КОРПУС ИГРОКА: x%.2f" % dinfo["player_hp_mult"],
            "ШАНС ЭЛИТЫ: %d%%" % int(dinfo["elite_chance"] * 100),
            "МНОЖИТЕЛЬ ОЧКОВ: x%.2f" % dinfo["score_mult"],
            "ЛИМИТ РОЯ: %d" % dinfo["alive_limit"],
        ]
        for idx, mtxt in enumerate(mods):
            mx = mod_box.x + 18 + (idx % 2) * 304
            my = mod_box.y + 22 + (idx // 2) * 28
            self.text("▪ " + mtxt, 14, WHITE if idx % 2 == 0 else (205, 220, 240), (mx, my), "midleft", True)
        self.text(dinfo["description"], 13, scale_color(dcol, 0.95), (mod_box.x + 18, mod_box.bottom - 18), "midleft")

        self.text("F11 — ПОЛНЫЙ ЭКРАН  •  F3 — FPS  •  ESC — ПАУЗА", 13, GREY, (left_panel.centerx, left_panel.bottom - 24))

    # ---------- ВСТРОЕННЫЙ «КОДЕКС» (живой справочник врагов, боссов, астероидов и управления)
    def draw_codex(self):
        self.draw_menu()
        self.darken(210)
        surf = self.canvas
        panel, tab_rects, back_rect = self.codex_layout()
        draw_chamfered_panel(surf, panel, (7, 11, 22, 244), CYAN, 2, chamfer=22, corners="tl_br")
        self.text("ТАКТИЧЕСКИЙ КОДЕКС // БАЗА ДАННЫХ СЕКТОРА", 32, WHITE, (panel.x + 48, panel.y + 42), "midleft", True)
        self.text("LIVE RENDER TELEMETRY", 13, scale_color(CYAN, 0.75), (panel.right - 48, panel.y + 42), "midright", True)

        for tid, tlbl, tr in tab_rects:
            active = tid == self.codex_tab
            hv = tr.collidepoint(self.mouse)
            fill = (20, 48, 78, 240) if active else ((16, 28, 52, 225) if hv else (10, 15, 28, 210))
            bcol = CYAN if active else (scale_color(CYAN, 0.55) if hv else (44, 58, 88))
            draw_chamfered_panel(surf, tr, fill, bcol, 2 if active else 1, chamfer=10, inner_border=False, ticks=False)
            self.text(tlbl, 16, WHITE if (active or hv) else GREY, tr.center, bold=active)

        content_y = panel.y + 150
        if self.codex_tab == "enemies":
            specs = [
                ("interceptor", "ПЕРЕХВАТЧИК", "Быстрый фланговый истребитель. Давит очередями и уклоняется."),
                ("kamikaze", "КАМИКАДЗЕ", "Заряжается и таранит. Взрывается рядом — сбивай заранее или парируй."),
                ("sniper", "СНАЙПЕР", "Наводит красный луч (1.25 с), затем бьёт мгновенно. Рывок в момент лока."),
                ("shielder", "ЩИТОНОСЕЦ", "Фронтальный щит отражает лёгкие камни. Обходи с фланга или Сверхбросок."),
                ("suppressor", "ПОДАВИТЕЛЬ", "Глушит грави-луч в радиусе 350 px. Приоритетная цель дальним броском."),
                ("gunship", "ШТУРМОВИК", "Тяжёлый крейсер с 35% брони. Пробивается тяжёлыми камнями и Сверхброском."),
            ]
            cw, ch, gx, gy = 480, 290, 26, 22
            x0 = panel.centerx - (3 * cw + 2 * gx) // 2
            for idx, (kind, name, note) in enumerate(specs):
                col_i, row_i = idx % 3, idx // 3
                cr = pygame.Rect(x0 + col_i * (cw + gx), content_y + row_i * (ch + gy), cw, ch)
                e = self.codex_previews["enemies"][kind]
                draw_chamfered_panel(surf, cr, (10, 15, 30, 220), scale_color(e.color, 0.72), 1, chamfer=14)
                # Живой рендер реального космосамолёта врага
                e.pos = V(cr.x + 92, cr.y + 110)
                e.angle = self.menu_time * 0.8 + idx * 0.9
                self.draw_enemy(e, V(0, 0))
                self.text(name, 20, e.color, (cr.x + 178, cr.y + 38), "midleft", True)
                _rad, hp, sh, arm, _sc, _col, _en, thr = Enemy.STATS[kind]
                self.text("HP: %d   •   ЩИТ: %d" % (hp, sh), 15, WHITE, (cr.x + 178, cr.y + 72), "midleft", True)
                self.text("БРОНЯ: %d%%   •   УГРОЗА: %d" % (int(arm * 100), thr), 15, GOLD, (cr.x + 178, cr.y + 100), "midleft", True)
                # Перенос описания
                words, line, lines_out = note.split(), "", []
                for w_tok in words:
                    if len(line) + len(w_tok) + 1 <= 44:
                        line = (line + " " + w_tok).strip()
                    else:
                        lines_out.append(line)
                        line = w_tok
                if line:
                    lines_out.append(line)
                for li, ln in enumerate(lines_out[:3]):
                    self.text(ln, 15, (195, 212, 236), (cr.x + 24, cr.y + 190 + li * 26), "midleft")

        elif self.codex_tab == "bosses":
            cards = [
                (self.codex_previews["miniboss"], "МИНИ-БОСС (ВОЛНЫ 3, 7, 13...)", "Восстанавливает +12 HP и даёт бонус очков. Луч + залпы + 32% брони."),
                (self.codex_previews["bosses"][0], "БОСС I // СТРАЖ ПУСТОТЫ", "Волны 5, 20... Двойной лазер, импульсная волна и рой дронов."),
                (self.codex_previews["bosses"][1], "БОСС II // РАЗЛОМЩИК", "Волны 10, 25... Таранные рывки, веерные залпы, тяжёлая броня."),
                (self.codex_previews["bosses"][2], "БОСС III // СИНГУЛЯРНОСТЬ", "Волны 15, 30... Грави-вихрь, тройные лучи и фазовый щит."),
            ]
            cw, ch, gx, gy = 735, 290, 28, 22
            x0 = panel.centerx - (2 * cw + gx) // 2
            for idx, (ent, title, note) in enumerate(cards):
                col_i, row_i = idx % 2, idx // 2
                cr = pygame.Rect(x0 + col_i * (cw + gx), content_y + row_i * (ch + gy), cw, ch)
                draw_chamfered_panel(surf, cr, (10, 14, 28, 225), scale_color(ent.color, 0.78), 1, chamfer=16)
                ent.pos = V(cr.x + 125, cr.centery)
                ent.angle = self.menu_time * 0.55 + idx
                if isinstance(ent, Boss):
                    ent.door_open = 0.5 + 0.5 * math.sin(self.menu_time * 1.4 + idx)
                self.draw_enemy(ent, V(0, 0))
                self.text(title, 22, ent.color, (cr.x + 245, cr.y + 52), "midleft", True)
                self.text("HP: %d  •  ЩИТ: %d  •  БРОНЯ: %d%%" % (int(ent.max_hp), int(ent.max_shield), int(ent.armor * 100)), 16, WHITE, (cr.x + 245, cr.y + 92), "midleft", True)
                self.text("Окно открытого ядра: +30% урона, 0% брони", 15, GREEN, (cr.x + 245, cr.y + 126), "midleft", True)
                self.text(note, 15, (200, 216, 240), (cr.x + 245, cr.y + 168), "midleft")

        elif self.codex_tab == "mechanics":
            # Верхний ряд: 3 типа астероидов с реальным рендером
            aspecs = [
                ("small", "ЛЁГКИЙ КАМЕНЬ", "Масса 1.0 • Быстрая раскрутка, идеален для Сверхброска и комбо."),
                ("medium", "ТЯЖЁЛЫЙ МОНОЛИТ", "Масса 3.2 • Пробивает 40% брони и фронтальные щиты врагов."),
                ("volatile", "ВЗРЫВНОЙ КРИСТАЛЛ", "Масса 1.6 • Детонирует по площади, но опасен при ударе о свой корпус."),
            ]
            cw, ch, gx = 480, 210, 26
            x0 = panel.centerx - (3 * cw + 2 * gx) // 2
            for idx, (ak, aname, adesc) in enumerate(aspecs):
                cr = pygame.Rect(x0 + idx * (cw + gx), content_y, cw, ch)
                ast = self.codex_previews["asteroids"][ak]
                ast.pos = V(cr.x + 78, cr.centery)
                ast.angle = self.menu_time * 0.7 + idx
                draw_chamfered_panel(surf, cr, (10, 15, 30, 220), scale_color(ast.color, 0.75), 1, chamfer=14)
                verts = [ast.pos + from_angle(ast.angle + a, d) for a, d in ast.shape]
                pygame.draw.polygon(surf, scale_color(ast.color, 0.24), verts)
                pygame.draw.polygon(surf, ast.color, verts, 2)
                self.text(aname, 19, ast.color, (cr.x + 148, cr.y + 44), "midleft", True)
                self.text(adesc[:42], 14, WHITE, (cr.x + 148, cr.y + 84), "midleft")
                if len(adesc) > 42:
                    self.text(adesc[42:].strip(), 14, (195, 212, 236), (cr.x + 148, cr.y + 108), "midleft")

            # Нижний блок: боевые механики
            mbox = pygame.Rect(x0, content_y + 236, 3 * cw + 2 * gx, 360)
            draw_chamfered_panel(surf, mbox, (10, 14, 28, 220), scale_color(CYAN, 0.60), 1, chamfer=16)
            self.text("БОЕВЫЕ СИСТЕМЫ ГРАВИТАЦИОННОЙ ПРАЩИ 2.0", 20, CYAN, (mbox.x + 28, mbox.y + 34), "midleft", True)
            mech_lines = [
                ("СВЕРХБРОСОК (80–100% НАТЯЖЕНИЯ)", "Раскручивай камень вокруг корабля: крит x1.65, пробитие брони и hitstop.", GOLD),
                ("АКТИВНЫЙ СБРОС НАГРЕВА (80–95%)", "Отпусти камень в белой зоне шкалы: мгновенно сбрасывает 40% нагрева луча.", GREEN),
                ("GRAVITY ASSIST (ЧЁРНАЯ ДЫРА)", "Запусти камень через фиолетовую зону грави-разгона: +55% скорости и урона.", PURPLE),
                ("ГРЕЙЗИНГ (ОПАСНОЕ СБЛИЖЕНИЕ)", "Пролёт вплотную к вражеским пулям и лазерам даёт очки и охлаждает луч.", CYAN),
                ("НАГРАДЫ И СЕРИЯ", "После каждой волны — бесплатный выбор 1 из 3 навыков + авто-ремонт +25% HP.", ORANGE),
            ]
            for i, (mh, md, mc) in enumerate(mech_lines):
                my = mbox.y + 78 + i * 54
                self.text("▸ " + mh, 16, mc, (mbox.x + 32, my), "midleft", True)
                self.text(md, 15, (205, 220, 240), (mbox.x + 410, my), "midleft")

        else:  # controls
            cbox = pygame.Rect(panel.x + 48, content_y, panel.w - 96, 580)
            draw_chamfered_panel(surf, cbox, (10, 14, 28, 220), scale_color(CYAN, 0.62), 1, chamfer=16)
            binds = [
                ("W / A / S / D  или  СТРЕЛКИ", "Инерционное маневрирование перехватчика (3D-крен и RCS)"),
                ("ЛКМ (УДЕРЖАНИЕ)", "Захват астероидов, мин, тяжёлых сфер и оглушённых врагов; раскрутка и бросок"),
                ("SPACE  или  ПКМ", "Активный скил слота мобильности (Фазовый рывок / Приманка-голограмма)"),
                ("SHIFT  или  E", "Активный скил защиты и контроля (Импульс-отражатель / ЭМИ / Стазис-купол)"),
                ("Q", "Спецмодуль (Рельсовый разгон / Грави-якорь / Дрон ПРО)"),
                ("M", "Переключить большую тактическую карту сектора"),
                ("1 / 2 / 3   •   ENTER", "После волны: выбор 1 из 3 бесплатных навыков (авто-переход в следующую волну)"),
                ("F3   •   F11   •   ESC", "Оверлей FPS и мс  •  Полный экран  •  Пауза / Назад"),
            ]
            for i, (kstr, desc) in enumerate(binds):
                ry = cbox.y + 42 + i * 64
                kr = pygame.Rect(cbox.x + 32, ry - 18, 360, 42)
                draw_chamfered_panel(surf, kr, (16, 28, 52, 220), scale_color(CYAN, 0.65), 1, chamfer=8, inner_border=False, ticks=False)
                self.text(kstr, 16, GOLD, kr.center, bold=True)
                self.text(desc, 17, WHITE, (kr.right + 28, ry + 3), "midleft")

        bhv = back_rect.collidepoint(self.mouse)
        draw_chamfered_panel(surf, back_rect, (22, 54, 78, 235) if bhv else (12, 24, 44, 215), CYAN if bhv else scale_color(CYAN, 0.7), 2, chamfer=12)
        self.text("НАЗАД [ESC]", 19, WHITE, back_rect.center, bold=True)

    # ---------- ВЫБОР НАВЫКА МЕЖДУ ВОЛНАМИ (1 из 3 БЕСПЛАТНО + сегментированные полоски уровней)
    def draw_upgrade(self):
        is_boss = self.state == "boss_reward"
        w = self.world
        if w is None:
            return
        surf = self.canvas
        self.darken(214)

        # Верхняя тактическая шапка
        hdr = pygame.Rect(160, 26, W - 320, 148)
        draw_chamfered_panel(surf, hdr, (7, 11, 22, 234), GOLD if is_boss else CYAN, 2, chamfer=18, corners="tl_br")
        if is_boss:
            self.text("НАГРАДА ЗА БОССА // РЕЛИКВИЯ СЕКТОРА", 40, GOLD, (W / 2, 70), bold=True)
            self.text("Выбери 1 из 3 уникальных реликвий (БЕСПЛАТНО)  •  клик или клавиши 1 / 2 / 3", 20, WHITE, (W / 2, 122))
        else:
            self.text("ВОЛНА %02d ПРОЙДЕНА // ВЫБОР НАВЫКА (1 ИЗ 3)" % w.wave, 36, CYAN, (W / 2, 64), bold=True)
            p = w.player
            if w.last_wave_heal > 0:
                heal_txt = "АВТО-РЕМОНТ КОРПУСА: +%d HP (+25%%)   •   КОРПУС: %d / %d   •   ЩИТ ВОССТАНОВЛЕН" % (
                    w.last_wave_heal, math.ceil(p.hp), int(p.max_hp)
                )
            else:
                heal_txt = "КОРПУС В ПОЛНОЙ ПРОЧНОСТИ: %d / %d   •   ЩИТ ВОССТАНОВЛЕН" % (math.ceil(p.hp), int(p.max_hp))
            self.text(heal_txt, 19, GREEN, (W / 2, 110), bold=True)
            self.text("Выбери 1 из 3 карточек БЕСПЛАТНО (клик или клавиши 1 / 2 / 3) — сразу начнётся следующая волна", 16, GREY, (W / 2, 146))

        if not self.choices:
            empty_box = pygame.Rect(W // 2 - 360, 380, 720, 160)
            draw_chamfered_panel(surf, empty_box, (10, 18, 34, 230), GOLD, 2, chamfer=16)
            self.text("ВСЕ ДОСТУПНЫЕ НАВЫКИ ПРОКАЧАНЫ ДО МАКСИМУМА!", 22, GOLD, (W / 2, 435), bold=True)
            self.text("Нажми ENTER или кнопку ниже, чтобы продолжить вылет.", 18, WHITE, (W / 2, 485))
        else:
            for i, (key, rect) in enumerate(zip(self.choices, self.card_rects())):
                prog = ease_out_cubic((self.state_time - i * 0.08) / 0.35)
                r = rect.move(0, int((1.0 - prog) * 32) - 42)
                badge = ""
                badge_col = GREY

                if key in BOSS_RELICS:
                    name, desc, color = BOSS_RELICS[key]
                    cur_lvl, next_lvl, max_level = 0, 1, 1
                    badge, badge_col = "РЕЛИКВИЯ БОССА", GOLD
                elif key in ACTIVE_SKILLS:
                    sl, name, desc, color, sk_cd, _sk_heat, _ = ACTIVE_SKILLS[key]
                    cur_lvl, next_lvl, max_level = 0, 1, 1
                    badge, badge_col = "АКТИВНЫЙ СКИЛ [%s] • %.1fс" % (SLOT_LABELS[sl], sk_cd), color
                else:
                    name, desc, color, max_level, _, _, cat = UPGRADES[key]
                    cur_lvl = w.upgrades[key]
                    next_lvl = min(max_level, cur_lvl + 1)
                    badge, badge_col = "МОДУЛЬ // %s" % cat, CATEGORY_COLORS.get(cat, color)

                hover = r.collidepoint(self.mouse) and prog > 0.6
                if hover:
                    r = r.inflate(10, 10)
                fill = (20, 34, 62, int(242 * prog)) if hover else (9, 14, 28, int(232 * prog))
                border = (GOLD if is_boss else color) if hover else scale_color(color, 0.72)
                draw_chamfered_panel(surf, r, fill, border, 3 if hover else 2, chamfer=18, corners="tl_br")

                self.text(badge, 14, badge_col, (r.centerx, r.y + 26), bold=True)
                icon = V(r.centerx, r.y + 92)
                glow(surf, icon, color, 64, 0.65)
                sides = 6 if key in BOSS_RELICS else (5 if key in ACTIVE_SKILLS else (3 + list(UPGRADES).index(key) % 5))
                neon_poly(surf, color, [icon + from_angle(self.menu_time * 1.1 + k * TAU / sides, 32) for k in range(sides)], 2)

                self.text(name, 21, color, (r.centerx, r.y + 162), bold=True)

                # Плюсы (зелёный) и компромиссы (красный)
                for j, line in enumerate(desc.split("\n")):
                    is_con = any(tok in line for tok in ("НО ", "НЕ ", "-25%", "-15%", "+30% к скорости", "+70%"))
                    prefix = "− " if is_con else "+ "
                    lcol = (255, 110, 115) if is_con else (130, 255, 170)
                    self.text(prefix + line, 16, lcol, (r.centerx, r.y + 204 + j * 26))

                # Сегментированный прогресс-бар уровня прямо в нижней части карточки
                lvl_label = "УР. %d → %d / %d" % (cur_lvl, next_lvl, max_level) if max_level > 1 else "НОВЫЙ  •  1 / 1"
                self.text(lvl_label, 15, WHITE if hover else (200, 216, 240), (r.centerx, r.bottom - 104), bold=True)
                self.draw_level_segments(r.x + 42, r.bottom - 86, r.w - 84, 16, cur_lvl, max_level, color, next_preview=True)

                # Подпись бесплатного выбора и клавиши [1]/[2]/[3]
                cta_col = GOLD if is_boss else (GREEN if hover else scale_color(GREEN, 0.88))
                self.text("ВЫБРАТЬ БЕСПЛАТНО  [%d]" % (i + 1), 17, cta_col, (r.centerx, r.bottom - 38), bold=True)

        if not is_boss:
            # Панель смены активных скилов (удобно переключить слот перед боем)
            self.text("АКТИВНЫЕ СКИЛЫ (клик для смены слота перед волной):", 14, scale_color(CYAN, 0.85), (W // 2, 760), bold=True)
            for sk_key, sk_rect in self.shop_skill_pills():
                sl, sk_name, _, sk_col, _, _, _ = ACTIVE_SKILLS[sk_key]
                eq = w.equipped_skills[sl] == sk_key
                hv = sk_rect.collidepoint(self.mouse)
                draw_chamfered_panel(
                    surf, sk_rect,
                    (*scale_color(sk_col, 0.26), 225) if eq else (12, 16, 32, 205),
                    sk_col if (eq or hv) else (48, 60, 88),
                    2 if eq else 1, chamfer=8, inner_border=False, ticks=False,
                )
                self.text("[%s] %s" % (SLOT_LABELS[sl].split()[0], sk_name[:12]), 14, WHITE if eq else GREY, sk_rect.center, bold=eq)

        if (not is_boss) or (not self.choices):
            # Кнопка пропуска / старта волны (всегда доступна на обычном экране и при пустом пуле наград босса)
            skip_rect = self.skip_wave_rect()
            shv = skip_rect.collidepoint(self.mouse)
            draw_chamfered_panel(
                surf, skip_rect,
                (18, 52, 46, 232) if shv else (12, 22, 34, 205),
                GREEN if shv else scale_color(CYAN, 0.55),
                2 if shv else 1, chamfer=12, inner_border=False, ticks=False,
            )
            skip_lbl = "СЛЕДУЮЩАЯ ВОЛНА [ENTER]" if not self.choices else "ПРОПУСТИТЬ ВЫБОР [ENTER]"
            self.text(skip_lbl, 18, WHITE if shv else (185, 206, 226), skip_rect.center, bold=True)

    # ---------- ЭКРАН ПАУЗЫ (Tactical Singularity)
    def draw_pause(self):
        self.darken(182)
        panel = pygame.Rect(W // 2 - 330, 190, 660, 640)
        draw_chamfered_panel(self.canvas, panel, (7, 11, 22, 238), CYAN, 2, chamfer=22, corners="tl_br")
        self.text("ТАКТИЧЕСКАЯ ПАУЗА", 46, CYAN, (W / 2, 258), bold=True)
        self.text("СИСТЕМА ПРИОСТАНОВЛЕНА // GRAV-CORE STANDBY", 14, GREY, (W / 2, 298), bold=True)
        if self.world is not None:
            w = self.world
            mins, secs = divmod(int(w.time), 60)
            stat_r = pygame.Rect(panel.x + 56, 336, panel.w - 112, 92)
            draw_chamfered_panel(self.canvas, stat_r, (12, 18, 34, 210), (50, 74, 114), 1, chamfer=10, inner_border=False, ticks=False)
            self.text("ВОЛНА %02d   •   ВРЕМЯ %02d:%02d   •   СЧЁТ %d" % (w.wave, mins, secs, w.score), 18, WHITE, (W / 2, stat_r.y + 30), bold=True)
            self.text("КОРПУС: %d/%d   •   ЩИТ: %d/%d   •   %s" % (math.ceil(w.player.hp), int(w.player.max_hp), int(w.player.shield), int(w.player.max_shield), w.diff["name"]), 16, GOLD, (W / 2, stat_r.y + 64), bold=True)
        self.draw_buttons(10.0)

    # ---------- ЭКРАН GAME OVER («ПОТЕРЯ СИГНАЛА // ЧЁРНЫЙ ЯЩИК»)
    def draw_gameover(self):
        w = self.world
        if w is None:
            return
        surf = self.canvas
        self.darken(int(min(1.0, self.state_time * 1.4) * 208))
        panel = pygame.Rect(W // 2 - 510, 96, 1020, 864)
        draw_chamfered_panel(surf, panel, (9, 10, 20, 240), RED, 2, chamfer=24, corners="tl_br")

        self.text("SIGNAL LOST // BLACK BOX TELEMETRY", 15, scale_color(RED, 0.90), (W / 2, 134), bold=True)
        self.text("ПОТЕРЯ СИГНАЛА // ЧЁРНЫЙ ЯЩИК", 48, RED, (W / 2, 184), bold=True)
        if self.new_record:
            self.text("★ НОВЫЙ РЕКОРД СЕКТОРА ★", 26, GOLD, (W / 2, 236), bold=True)
        else:
            self.text(
                "СЕКТОР: %s   •   СЛОЖНОСТЬ: %s   •   РЕКОРД: %d" % (w.biome["name"], w.diff["name"], self.record["score"]),
                19,
                GREY,
                (W / 2, 236),
                bold=True,
            )

        # Полная таблица телеметрии забега
        mins, secs = divmod(int(w.time), 60)
        max_mult = 1.0 + min(3.5, w.max_combo * 0.25)
        rows = [
            ("ВРЕМЯ ВЫЛЕТА", "%02d:%02d" % (mins, secs), CYAN),
            ("ДОСТИГНУТАЯ ВОЛНА", "%02d  (%s)" % (w.wave, w.diff["name"]), WHITE),
            ("ИТОГОВЫЙ СЧЁТ", "%d ОЧК." % w.score, YELLOW),
            ("УНИЧТОЖЕНО ВРАГОВ", "%d" % w.kills_total, WHITE),
            ("БОССЫ / МИНИ-БОССЫ", "%d / %d" % (w.bosses_killed, w.minibosses_killed), MAGENTA),
            ("СВЕРХБРОСКОВ (PERFECT SLING)", "%d" % w.perfect_slings, GOLD),
            ("ИДЕАЛЬНЫХ ПАРИРОВАНИЙ", "%d" % w.perfect_parries, GREEN),
            ("МАКС. КОМБО", "x%.1f  (%d)" % (max_mult, w.max_combo), ORANGE),
            ("ПРИЧИНА ГИБЕЛИ", w.death_cause, RED),
        ]
        table_r = pygame.Rect(panel.x + 56, 272, panel.w - 112, 548)
        draw_chamfered_panel(surf, table_r, (12, 16, 30, 210), (54, 70, 104), 1, chamfer=14, inner_border=False, ticks=False)
        for i, (k_lbl, v_lbl, v_col) in enumerate(rows):
            ry = table_r.y + 34 + i * 56
            if i > 0:
                pygame.draw.line(surf, (24, 34, 58), (table_r.x + 24, ry - 26), (table_r.right - 24, ry - 26), 1)
            self.text(k_lbl, 18, (185, 202, 230), (table_r.x + 34, ry), "midleft", True)
            self.text(v_lbl, 21, v_col, (table_r.right - 34, ry), "midright", True)

        self.draw_buttons(self.state_time)

