# -*- coding: utf-8 -*-
"""Процедурный рендерер VOID SLING: свечение, скошенные панели, 4-слойный космос, чёрная дыра и космосамолёты."""

from collections import OrderedDict
import math
import random

import pygame

from config import (
    AIM_DURATION,
    AIM_LOCK,
    BG,
    BLUE,
    CYAN,
    DEFAULT_BIOME_KEY,
    ELITE_MODS,
    GOLD,
    GREEN,
    H,
    MAGENTA,
    ORANGE,
    PURPLE,
    RED,
    SECTOR_BIOMES,
    SHIELD_ARC,
    SUPPRESS_RADIUS,
    TAU,
    V,
    VIOLET,
    W,
    WELL_RADIUS,
    WELL_TIME,
    WHITE,
    WORLD_H,
    WORLD_W,
    YELLOW,
)
from entities import Boss
from storage import ACTIVE_SETTINGS
from utils import (
    clamp,
    from_angle,
    mix_color,
    safe_norm,
    scale_color,
)


# ---------------------------------------------------------------- графика и освещение (LRU-кэши под 165 Гц)
_glow_cache = OrderedDict()
_GLOW_CACHE_MAX = 512

_panel_cache = OrderedDict()
_PANEL_CACHE_MAX = 256


_asteroid_base_cache = OrderedDict()
_ASTEROID_BASE_CACHE_MAX = 48

_asteroid_rot_cache = OrderedDict()
_ASTEROID_ROT_CACHE_MAX = 512


def clear_glow_cache():
    """Сбрасывает кэш спрайтов свечения при смене качества графики или сбросе настроек."""
    _glow_cache.clear()


def clear_map_render_caches():
    """Сбрасывает кэши астероидов и свечений при старте новой карты или смене биома."""
    _asteroid_base_cache.clear()
    _asteroid_rot_cache.clear()
    _glow_cache.clear()


def _clamp_u8(val):
    try:
        v = int(val)
    except (TypeError, ValueError, OverflowError):
        return 0
    if v < 0:
        return 0
    if v > 255:
        return 255
    return v


def normalize_color(color, default_alpha=None):
    """Строгая нормализация RGB/RGBA-цвета: приводит каждый канал к int в диапазоне [0, 255]."""
    if isinstance(color, pygame.Color):
        if default_alpha is not None:
            return (color.r, color.g, color.b, _clamp_u8(color.a))
        return (color.r, color.g, color.b)
    n = len(color)
    r = _clamp_u8(color[0]) if n >= 1 else 0
    g = _clamp_u8(color[1]) if n >= 2 else 0
    b = _clamp_u8(color[2]) if n >= 3 else 0
    if n >= 4:
        return (r, g, b, _clamp_u8(color[3]))
    if default_alpha is not None:
        return (r, g, b, _clamp_u8(default_alpha))
    return (r, g, b)


def glow_sprite(color, radius):
    radius = max(4, (int(radius) + 2) // 4 * 4)
    r, g, b = normalize_color(color)[:3]
    qcol = ((r >> 3) << 3, (g >> 3) << 3, (b >> 3) << 3)
    key = (qcol, radius)
    sprite = _glow_cache.get(key)
    if sprite is None:
        sprite = pygame.Surface((radius * 2, radius * 2))
        sprite.fill((0, 0, 0))
        steps = min(12, max(4, radius // 2))
        for i in range(steps):
            k = (i + 1) / steps
            r = max(1, int(radius * (1 - i / steps)))
            pygame.draw.circle(sprite, scale_color(qcol, k * k * 0.72), (radius, radius), r)
        _glow_cache[key] = sprite
        if len(_glow_cache) > _GLOW_CACHE_MAX:
            _glow_cache.popitem(last=False)
    else:
        _glow_cache.move_to_end(key)
    return sprite


def glow(surface, pos, color, radius, intensity=1.0):
    if intensity <= 0.02 or radius < 3:
        return
    gq = ACTIVE_SETTINGS.get("glow_quality")
    if gq == "ВЫКЛ":
        return
    if gq == "НИЗКОЕ":
        intensity *= 0.62
        radius *= 0.78
        if radius < 3:
            return
    level = int(clamp(intensity, 0, 1) * (4 if gq == "НИЗКОЕ" else 8))
    if level <= 0:
        return
    step = 8 if gq == "НИЗКОЕ" else 4
    radius = max(4, (int(radius) + step // 2) // step * step)
    px, py = int(pos[0]), int(pos[1])
    sw, sh = surface.get_size()
    if px + radius < 0 or py + radius < 0 or px - radius > sw or py - radius > sh:
        return
    denom = 4.0 if gq == "НИЗКОЕ" else 8.0
    sprite = glow_sprite(scale_color(normalize_color(color)[:3], level / denom), radius)
    surface.blit(sprite, (px - radius, py - radius), special_flags=pygame.BLEND_ADD)


def neon_poly(surface, color, points, width=2):
    color = normalize_color(color)[:3]
    pygame.draw.polygon(surface, scale_color(color, 0.28), points, width + 5)
    pygame.draw.polygon(surface, color, points, width + 1)
    pygame.draw.polygon(surface, scale_color(color, 1.7), points, 1)


def neon_line(surface, color, a, b, width=2):
    color = normalize_color(color)[:3]
    pygame.draw.line(surface, scale_color(color, 0.30), a, b, width + 5)
    pygame.draw.line(surface, color, a, b, width)


def chamfer_points(x, y, w, h, chamfer=14, corners="tl_br"):
    """Возвращает вершины фирменной тактической панели со скосами 45°."""
    c = max(0, min(int(chamfer), int(w // 3), int(h // 3)))
    x2, y2 = x + w - 1, y + h - 1
    if corners == "all":
        return [
            (x + c, y), (x2 - c, y), (x2, y + c), (x2, y2 - c),
            (x2 - c, y2), (x + c, y2), (x, y2 - c), (x, y + c),
        ]
    if corners == "tr_bl":
        return [
            (x, y), (x2 - c, y), (x2, y + c), (x2, y2),
            (x + c, y2), (x, y2 - c),
        ]
    # По умолчанию: асимметричный срез верх-лево и низ-право (Tactical Singularity)
    return [
        (x + c, y), (x2, y), (x2, y2 - c),
        (x2 - c, y2), (x, y2), (x, y + c),
    ]


def draw_chamfered_panel(
    surface, rect, fill_rgba, border_color, border_w=2, chamfer=14,
    corners="tl_br", inner_border=True, ticks=True
):
    """Фирменная скошенная панель под 45° с кэшированной заливкой, двойным контуром и угловыми засечками."""
    fill_rgba = normalize_color(fill_rgba, default_alpha=255)
    border_color = normalize_color(border_color)[:3]
    w, h = max(4, rect.width), max(4, rect.height)
    c = max(0, min(int(chamfer), w // 3, h // 3))
    key = ("ch", w, h, fill_rgba, c, corners)
    panel = _panel_cache.get(key)
    if panel is None:
        panel = pygame.Surface((w, h), pygame.SRCALPHA)
        pts_local = chamfer_points(0, 0, w, h, c, corners)
        pygame.draw.polygon(panel, fill_rgba, pts_local)
        _panel_cache[key] = panel
        if len(_panel_cache) > _PANEL_CACHE_MAX:
            _panel_cache.popitem(last=False)
    else:
        _panel_cache.move_to_end(key)
    surface.blit(panel, rect.topleft)

    pts = chamfer_points(rect.x, rect.y, w, h, c, corners)
    pygame.draw.polygon(surface, border_color, pts, max(1, border_w))

    if inner_border and w >= 24 and h >= 20:
        in_pts = chamfer_points(rect.x + 4, rect.y + 4, w - 8, h - 8, max(2, c - 3), corners)
        pygame.draw.polygon(surface, scale_color(border_color, 0.34), in_pts, 1)

    if ticks and w >= 36 and h >= 26:
        tlen = max(5, min(11, c))
        tcol = scale_color(border_color, 1.0)
        if corners == "tl_br":
            # Правый верхний и левый нижний угловые маркеры
            pygame.draw.line(surface, tcol, (rect.right - tlen, rect.y + 3), (rect.right - 3, rect.y + 3), 2)
            pygame.draw.line(surface, tcol, (rect.right - 3, rect.y + 3), (rect.right - 3, rect.y + tlen), 2)
            pygame.draw.line(surface, tcol, (rect.x + 3, rect.bottom - tlen), (rect.x + 3, rect.bottom - 3), 2)
            pygame.draw.line(surface, tcol, (rect.x + 3, rect.bottom - 3), (rect.x + tlen, rect.bottom - 3), 2)
        elif corners == "tr_bl":
            pygame.draw.line(surface, tcol, (rect.x + 3, rect.y + 3), (rect.x + tlen, rect.y + 3), 2)
            pygame.draw.line(surface, tcol, (rect.x + 3, rect.y + 3), (rect.x + 3, rect.y + tlen), 2)
            pygame.draw.line(surface, tcol, (rect.right - tlen, rect.bottom - 3), (rect.right - 3, rect.bottom - 3), 2)
            pygame.draw.line(surface, tcol, (rect.right - 3, rect.bottom - tlen), (rect.right - 3, rect.bottom - 3), 2)


def draw_rounded_panel(surface, rect, fill_rgba, border_color, border_w=2, radius=14):
    """Перенаправление на фирменную chamfered-геометрию для 100% единства стиля."""
    draw_chamfered_panel(surface, rect, fill_rgba, border_color, border_w, chamfer=max(6, radius - 2), corners="tl_br", inner_border=(rect.h >= 34), ticks=(rect.w >= 90 and rect.h >= 36))


def draw_tactical_corners(surface, rect, color, length=24, width=2):
    """Тактические угловые скобки-видоискатели вокруг прямоугольной области."""
    color = normalize_color(color)[:3]
    x1, y1, x2, y2 = rect.left, rect.top, rect.right - 1, rect.bottom - 1
    L = min(length, rect.w // 3, rect.h // 3)
    for (cx, cy, dx, dy) in ((x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1), (x2, y2, -1, -1)):
        pygame.draw.line(surface, color, (cx, cy), (cx + dx * L, cy), width)
        pygame.draw.line(surface, color, (cx, cy), (cx, cy + dy * L), width)


def draw_diegetic_arc(surface, center, radius, start_ang, end_ang, ratio, color, bg_color, width=3, segments=18, reverse=False):
    """Тонкая диегетическая дуга-индикатор вокруг корабля (без аллокаций Surface)."""
    color = normalize_color(color)[:3]
    bg_color = normalize_color(bg_color)[:3]
    cx, cy = center.x, center.y
    # Фоновая подложка дуги
    bg_pts = []
    for i in range(segments + 1):
        a = start_ang + (end_ang - start_ang) * (i / segments)
        bg_pts.append((cx + math.cos(a) * radius, cy + math.sin(a) * radius))
    if len(bg_pts) >= 2:
        pygame.draw.lines(surface, bg_color, False, bg_pts, max(1, width - 1))

    r = clamp(ratio, 0.0, 1.0)
    if r <= 0.005:
        return
    fill_segs = max(2, int(round(segments * r)))
    pts = []
    for i in range(fill_segs + 1):
        t = (i / fill_segs) * r
        a = (end_ang - (end_ang - start_ang) * t) if reverse else (start_ang + (end_ang - start_ang) * t)
        pts.append((cx + math.cos(a) * radius, cy + math.sin(a) * radius))
    if len(pts) >= 2:
        pygame.draw.lines(surface, color, False, pts, width)


# ---------- процедурный рендерер космосамолётов (без примитивов, 3D-крен banking)
def ship_xform(cx, cy, ca, sa, pts, scale=1.0, bank=0.0):
    """Переводит локальные координаты (x вперёд, y вправо) в экранные с учётом 3D-крена."""
    y_scale = scale * (1.0 - 0.36 * abs(bank))
    out = []
    for lx, ly in pts:
        sx = lx * scale
        sy = ly * y_scale
        out.append((cx + sx * ca - sy * sa, cy + sx * sa + sy * ca))
    return out


def ship_pt(cx, cy, ca, sa, lx, ly, scale=1.0, bank=0.0):
    y_scale = scale * (1.0 - 0.36 * abs(bank))
    sx = lx * scale
    sy = ly * y_scale
    return (cx + sx * ca - sy * sa, cy + sx * sa + sy * ca)


def draw_thruster_plume(surface, cx, cy, ca, sa, lx, ly, scale, bank, length, width, outer_col, inner_col=WHITE):
    if length <= 1.5:
        return
    outer_col = normalize_color(outer_col)[:3]
    inner_col = normalize_color(inner_col)[:3]
    outer = ship_xform(
        cx, cy, ca, sa,
        [(lx, ly - width), (lx - length, ly), (lx, ly + width)],
        scale, bank,
    )
    inner = ship_xform(
        cx, cy, ca, sa,
        [(lx, ly - width * 0.48), (lx - length * 0.58, ly), (lx, ly + width * 0.48)],
        scale, bank,
    )
    pygame.draw.polygon(surface, outer_col, outer)
    pygame.draw.polygon(surface, inner_col, inner)


def draw_armor_icon(surface, x, y, color=(190, 210, 235)):
    color = normalize_color(color)[:3]
    pts = [
        (x, y - 5), (x + 5, y - 3), (x + 4, y + 2),
        (x, y + 6), (x - 4, y + 2), (x - 5, y - 3),
    ]
    pygame.draw.polygon(surface, (36, 48, 72), pts)
    pygame.draw.polygon(surface, color, pts, 1)




def draw_player_ship_body(surf, cx, cy, angle, bank, heat_k, tens, overheated, thrust_mag, dash_time, rcs_side, t):
    """Процедурная отрисовка многослойного грави-перехватчика игрока (используется в бою и диораме меню)."""
    ca, sa = math.cos(angle), math.sin(angle)
    if overheated:
        emit_col = RED
    elif heat_k > 0.5:
        emit_col = mix_color(ORANGE, RED, (heat_k - 0.5) * 2.0)
    else:
        emit_col = mix_color(CYAN, ORANGE, heat_k * 2.0)
    if tens >= 0.80 and not overheated:
        emit_col = GOLD

    # 1. Два раздельных сопла маршевых двигателей + динамическое пламя
    flicker = 0.86 + 0.24 * math.sin(t * 42.0)
    plume_len = (10.0 + 18.0 * thrust_mag + (10.0 if dash_time > 0 else 0.0)) * flicker
    for ny in (-6.5, 6.5):
        draw_thruster_plume(surf, cx, cy, ca, sa, -14.5, ny, 1.0, bank, plume_len, 3.4, BLUE, CYAN)
        draw_thruster_plume(surf, cx, cy, ca, sa, -14.5, ny, 1.0, bank, plume_len * 0.52, 1.8, CYAN, WHITE)

    # 2. Маневровые микро-движки (RCS)
    if abs(rcs_side) > 0.22:
        rcs_sign = -1.0 if rcs_side > 0 else 1.0
        rcs_len = (7.0 + 7.0 * abs(rcs_side)) * flicker
        for rx, ry in ((11.0, 5.5 * rcs_sign), (-8.0, 14.5 * rcs_sign)):
            p0 = ship_pt(cx, cy, ca, sa, rx, ry, 1.0, bank)
            p1 = ship_pt(cx, cy, ca, sa, rx - 1.5, ry + rcs_sign * rcs_len, 1.0, bank)
            pygame.draw.line(surf, CYAN, p0, p1, 3)
            pygame.draw.line(surf, WHITE, p0, p1, 1)

    # 3. Задние стреловидные двойные крылья и законцовки
    wings_dark = ship_xform(
        cx, cy, ca, sa,
        [(8, 0), (3, 13), (-10, 23), (-16, 20), (-12, 11), (-16, 8), (-13, 0),
         (-16, -8), (-12, -11), (-16, -20), (-10, -23), (3, -13)],
        1.0, bank,
    )
    pygame.draw.polygon(surf, (10, 26, 44), wings_dark)
    pygame.draw.polygon(surf, scale_color(CYAN, 0.72), wings_dark, 2)

    for sgn in (-1, 1):
        sub_wing = ship_xform(cx, cy, ca, sa, [(4, 8 * sgn), (-8, 19 * sgn), (-12, 15 * sgn), (-3, 7 * sgn)], 1.0, bank)
        pygame.draw.polygon(surf, (18, 52, 82), sub_wing)
        pygame.draw.polygon(surf, scale_color(CYAN, 0.9), sub_wing, 1)
        pygame.draw.line(
            surf, emit_col,
            ship_pt(cx, cy, ca, sa, -10, 22.5 * sgn, 1.0, bank),
            ship_pt(cx, cy, ca, sa, -15, 19.5 * sgn, 1.0, bank),
            2,
        )

    # 4. Центральный бронированный фюзеляж
    fuselage = ship_xform(
        cx, cy, ca, sa,
        [(23, 0), (13, 7.5), (-11, 9.5), (-15, 6), (-15, -6), (-11, -9.5), (13, -7.5)],
        1.0, bank,
    )
    pygame.draw.polygon(surf, (18, 44, 68), fuselage)
    pygame.draw.polygon(surf, CYAN, fuselage, 2)

    # 5. Носовые грави-излучатели («клешни»), раскрывающиеся при натяжении луча
    claw_open = 1.0 + 3.6 * tens
    for sgn in (-1, 1):
        claw = ship_xform(
            cx, cy, ca, sa,
            [(14, (4.0 + claw_open * 0.3) * sgn), (27, (4.5 + claw_open) * sgn),
             (24, (7.5 + claw_open) * sgn), (11, (7.2 + claw_open * 0.3) * sgn)],
            1.0, bank,
        )
        pygame.draw.polygon(surf, (22, 56, 86), claw)
        pygame.draw.polygon(surf, emit_col, claw, 2)
        tip = ship_pt(cx, cy, ca, sa, 26.5, (5.2 + claw_open) * sgn, 1.0, bank)
        glow(surf, tip, emit_col, 10 + 10 * tens, 0.45 + 0.45 * tens)

    # 6. Остекление кокпита и энерголиния реактора
    cockpit = ship_xform(cx, cy, ca, sa, [(14, 0), (5, 4.2), (-4, 3.2), (-4, -3.2), (5, -4.2)], 1.0, bank)
    pygame.draw.polygon(surf, (125, 245, 255), cockpit)
    pygame.draw.polygon(surf, WHITE, cockpit, 1)
    core_p = ship_pt(cx, cy, ca, sa, -7.5, 0, 1.0, bank)
    pygame.draw.circle(surf, emit_col, (int(core_p[0]), int(core_p[1])), 3)
    pygame.draw.circle(surf, WHITE, (int(core_p[0]), int(core_p[1])), 1)




def _build_asteroid_base_sprite(ast, biome):
    """Процедурно рендерит объёмный астероид в 2x суперсэмплинге и сглаживает до 1x (smoothscale)."""
    max_r = max((r for _, r in ast.shape), default=float(ast.radius))
    pad = 8
    size = max(24, int(math.ceil((max_r + pad) * 2)))
    if size % 2 == 1:
        size += 1
    scale = 2
    hi_size = size * scale
    hi = pygame.Surface((hi_size, hi_size), pygame.SRCALPHA)
    cx = cy = hi_size * 0.5

    lx, ly = biome.get("light_dir", (-0.68, -0.73))
    l_len = max(1e-5, math.hypot(lx, ly))
    lx, ly = lx / l_len, ly / l_len

    accent = normalize_color(biome.get("accent", CYAN))[:3]
    planet_tint = normalize_color(biome.get("planet_color", (54, 72, 108)))[:3]
    bg_tint = normalize_color(biome.get("bg", BG))[:3]

    if ast.kind == "volatile":
        base_rock = mix_color((46, 26, 28), bg_tint, 0.22)
        lit_rock = mix_color((118, 62, 46), ORANGE, 0.25)
        rim_col = mix_color(ORANGE, GOLD, 0.45)
    elif ast.kind == "medium":
        base_rock = mix_color((48, 58, 76), planet_tint, 0.22)
        lit_rock = mix_color((108, 126, 154), accent, 0.16)
        rim_col = mix_color((175, 198, 224), accent, 0.28)
    else:
        base_rock = mix_color((42, 62, 80), accent, 0.18)
        lit_rock = mix_color((98, 146, 174), accent, 0.26)
        rim_col = mix_color((178, 224, 242), accent, 0.35)

    shadow_rock = mix_color(base_rock, (8, 10, 18), 0.62)

    pts = [(cx + math.cos(a) * r * scale, cy + math.sin(a) * r * scale) for a, r in ast.shape]
    # 1. Тёмная подложка силуэта
    pygame.draw.polygon(hi, normalize_color(shadow_rock, 255), pts)

    # 2. Направленное гранёное освещение (каждая грань от центра к ребру ловит свет от light_dir)
    n = len(pts)
    for i in range(n):
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        mx = (p1[0] + p2[0]) * 0.5 - cx
        my = (p1[1] + p2[1]) * 0.5 - cy
        ml = max(1e-5, math.hypot(mx, my))
        ndotl = (mx / ml) * lx + (my / ml) * ly
        shade = clamp(0.45 + 0.55 * ndotl, 0.0, 1.0)
        fcol = mix_color(shadow_rock, lit_rock, shade)
        pygame.draw.polygon(hi, normalize_color(fcol, 255), [(cx, cy), p1, p2])

    # 3. Внутреннее рельефное плато, слегка смещённое к источнику света
    shift_x = lx * ast.radius * 0.10 * scale
    shift_y = ly * ast.radius * 0.10 * scale
    inner_pts = [
        (cx + shift_x + math.cos(a) * r * 0.58 * scale, cy + shift_y + math.sin(a) * r * 0.58 * scale)
        for a, r in ast.shape
    ]
    plateau_col = mix_color(base_rock, lit_rock, 0.58)
    pygame.draw.polygon(hi, normalize_color(plateau_col, 255), inner_pts)
    pygame.draw.polygon(hi, normalize_color(mix_color(lit_rock, WHITE, 0.18), 160), inner_pts, 2)

    # 4. Объёмные кратеры (тёмная впадина + подсвеченный край со стороны, противоположной свету)
    for ca_ang, ca_dist, ca_rad in ast.craters:
        crx = cx + math.cos(ca_ang) * ca_dist * scale
        cry = cy + math.sin(ca_ang) * ca_dist * scale
        c_r = max(4, int(ca_rad * scale))
        rim_x = int(crx - lx * max(1.5, c_r * 0.18))
        rim_y = int(cry - ly * max(1.5, c_r * 0.18))
        pygame.draw.circle(hi, normalize_color(mix_color(lit_rock, rim_col, 0.40), 190), (rim_x, rim_y), c_r)
        pygame.draw.circle(hi, normalize_color(mix_color(shadow_rock, (4, 6, 12), 0.45), 235), (int(crx), int(cry)), max(2, c_r - 2))

    # 5. Для взрывного астероида: раскалённые магматические прожилки внутри камня
    if ast.kind == "volatile":
        for crack in ast.cracks[:3]:
            c_pts = [(cx + math.cos(ca) * cr * scale, cy + math.sin(ca) * cr * scale) for ca, cr in crack]
            if len(c_pts) >= 2:
                pygame.draw.lines(hi, normalize_color(ORANGE, 220), False, c_pts, 6)
                pygame.draw.lines(hi, normalize_color(YELLOW, 255), False, c_pts, 2)
        pygame.draw.circle(hi, normalize_color(ORANGE, 235), (int(cx), int(cy)), max(6, int(ast.radius * 0.28 * scale)))
        pygame.draw.circle(hi, normalize_color(YELLOW, 255), (int(cx), int(cy)), max(3, int(ast.radius * 0.14 * scale)))

    # 6. Направленный контур: светлая освещённая кромка (rim light) и глубокая теневая кромка
    for i in range(n):
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        mx = (p1[0] + p2[0]) * 0.5 - cx
        my = (p1[1] + p2[1]) * 0.5 - cy
        ml = max(1e-5, math.hypot(mx, my))
        ndotl = (mx / ml) * lx + (my / ml) * ly
        if ndotl > 0.12:
            ec = mix_color(lit_rock, rim_col, clamp(ndotl, 0.0, 1.0))
            pygame.draw.line(hi, normalize_color(ec, 255), p1, p2, 4)
        else:
            ec = mix_color(shadow_rock, (10, 14, 24), 0.5)
            pygame.draw.line(hi, normalize_color(ec, 255), p1, p2, 3)

    return pygame.transform.smoothscale(hi, (size, size))


def _get_asteroid_sprite(ast, biome, biome_key):
    """Возвращает кэшированный объёмный спрайт астероида, повёрнутый с шагом 5°."""
    base_key = (biome_key, ast.kind, ast.variant_id)
    base = _asteroid_base_cache.get(base_key)
    if base is None:
        base = _build_asteroid_base_sprite(ast, biome)
        _asteroid_base_cache[base_key] = base
        if len(_asteroid_base_cache) > _ASTEROID_BASE_CACHE_MAX:
            _asteroid_base_cache.popitem(last=False)
    else:
        _asteroid_base_cache.move_to_end(base_key)

    deg = (int(round(-math.degrees(ast.angle) / 5.0)) * 5) % 360
    if deg == 0:
        return base
    rot_key = (biome_key, ast.kind, ast.variant_id, deg)
    rot = _asteroid_rot_cache.get(rot_key)
    if rot is None:
        rot = pygame.transform.rotozoom(base, deg, 1.0)
        _asteroid_rot_cache[rot_key] = rot
        if len(_asteroid_rot_cache) > _ASTEROID_ROT_CACHE_MAX:
            _asteroid_rot_cache.popitem(last=False)
    else:
        _asteroid_rot_cache.move_to_end(rot_key)
    return rot


class WorldRendererMixin:
    """Миксин отрисовки космоса, арены, чёрной дыры, космосамолётов, врагов, боссов и эффектов."""

    def _current_biome_pair(self):
        if self.world is not None and hasattr(self.world, "biome_key"):
            return self.world.biome_key, self.world.biome
        bkey = getattr(self, "active_biome_key", DEFAULT_BIOME_KEY)
        if bkey not in SECTOR_BIOMES:
            bkey = DEFAULT_BIOME_KEY
        return bkey, SECTOR_BIOMES[bkey]

    def _ensure_vignette(self):
        """Кэширует мягкую кинематографическую виньетку по краям экрана (один раз за сессию)."""
        if getattr(self, "_vignette_surf", None) is not None:
            return self._vignette_surf
        vig = pygame.Surface((W, H), pygame.SRCALPHA)
        steps = 16
        max_border = 116
        for i in range(steps):
            k = 1.0 - (i / float(steps))
            alpha = int(clamp((k ** 2.1) * 78.0, 0, 255))
            if alpha <= 0:
                continue
            inset = int((1.0 - k) * max_border)
            thick = max(2, int(max_border / steps) + 2)
            rect = pygame.Rect(inset, inset, max(2, W - inset * 2), max(2, H - inset * 2))
            pygame.draw.rect(vig, (2, 4, 10, alpha), rect, thick)
        self._vignette_surf = vig
        return vig

    def _build_nebula_layer(self, biome, rng, detail):
        """Пре-рендерит глубокий градиентный слой космоса и мягких туманностей (1 блит в кадр)."""
        layer = pygame.Surface((W, H))
        bg_col = normalize_color(biome["bg"])[:3]
        layer.fill(bg_col)

        if detail == "МИНИМУМ":
            clouds = 5
        elif detail == "МАКСИМУМ":
            clouds = 14
        else:
            clouds = 9

        neb_cols = biome["nebula_colors"]
        for i in range(clouds):
            col = normalize_color(neb_cols[i % len(neb_cols)])[:3]
            rad = rng.randint(240, 520)
            cx = rng.uniform(-rad * 0.25, W + rad * 0.25)
            cy = rng.uniform(-rad * 0.25, H + rad * 0.25)
            blob = pygame.Surface((rad * 2, rad * 2))
            blob.fill((0, 0, 0))
            rings = 14
            for step in range(rings):
                frac = (step + 1) / float(rings)
                rr = max(2, int(rad * (1.0 - step / float(rings))))
                # Мягкий затухающий градиент без ступенек
                strength = (frac ** 2.2) * 0.42
                pygame.draw.circle(blob, normalize_color(scale_color(col, strength))[:3], (rad, rad), rr)
            layer.blit(blob, (int(cx - rad), int(cy - rad)), special_flags=pygame.BLEND_ADD)

        try:
            return layer.convert()
        except pygame.error:
            return layer

    def _build_celestial_prop(self, biome, rng, prop_kind):
        """Пре-рендерит фоновый параллакс-объект сектора в 2x суперсэмплинге."""
        size = 440
        hi_size = size * 2
        hi = pygame.Surface((hi_size, hi_size), pygame.SRCALPHA)
        cx = cy = hi_size * 0.5
        lx, ly = biome.get("light_dir", (-0.68, -0.73))
        ll = max(1e-5, math.hypot(lx, ly))
        lx, ly = lx / ll, ly / ll

        p_col = normalize_color(biome["planet_color"])[:3]
        atmo = normalize_color(biome["planet_atmo"])[:3]
        ring_col = normalize_color(biome["planet_ring"])[:3]
        accent = normalize_color(biome["accent"])[:3]
        bg_col = normalize_color(biome["bg"])[:3]

        if prop_kind == "ringed_giant":
            pr = 165
            tilt = rng.uniform(-0.36, 0.36)
            ct, st = math.cos(tilt), math.sin(tilt)
            # Задняя половина колец
            for ri in range(6):
                rx = pr * (1.58 + ri * 0.11)
                ry = pr * (0.34 + ri * 0.028)
                rc = mix_color(ring_col, atmo, ri / 6.0)
                alpha = int(clamp(125 - ri * 14, 24, 150))
                pts = []
                for j in range(37):
                    a = math.pi + (j / 36.0) * math.pi
                    px = cx + math.cos(a) * rx * ct - math.sin(a) * ry * st
                    py = cy + math.cos(a) * rx * st + math.sin(a) * ry * ct
                    pts.append((px, py))
                pygame.draw.lines(hi, normalize_color(rc, alpha), False, pts, 6)
            # Мягкое атмосферное свечение вокруг планеты
            for g in range(8, 0, -1):
                gr = int(pr + g * 10)
                ga = int(clamp((1.0 - g / 9.0) * 34, 4, 48))
                pygame.draw.circle(hi, normalize_color(atmo, ga), (int(cx), int(cy)), gr)
            # Тело газового гиганта (затенённое + освещённое полушарие)
            pygame.draw.circle(hi, normalize_color(mix_color(p_col, bg_col, 0.68), 255), (int(cx), int(cy)), pr)
            for s_i in range(10):
                k = (s_i + 1) / 10.0
                ox = cx + lx * pr * (0.28 * k)
                oy = cy + ly * pr * (0.28 * k)
                sr = max(8, int(pr * (1.0 - 0.16 * k)))
                sc = mix_color(mix_color(p_col, bg_col, 0.55), mix_color(p_col, atmo, 0.45), k)
                pygame.draw.circle(hi, normalize_color(sc, int(clamp(40 + 18 * k, 20, 120))), (int(ox), int(oy)), sr)
            # Тонкий светящийся серп атмосферы со стороны света
            crescent = []
            light_ang = math.atan2(ly, lx)
            for j in range(29):
                a = light_ang - 1.15 + (j / 28.0) * 2.30
                crescent.append((cx + math.cos(a) * (pr - 2), cy + math.sin(a) * (pr - 2)))
            pygame.draw.lines(hi, normalize_color(mix_color(atmo, WHITE, 0.35), 185), False, crescent, 6)
            # Передняя половина колец
            for ri in range(6):
                rx = pr * (1.58 + ri * 0.11)
                ry = pr * (0.34 + ri * 0.028)
                rc = mix_color(ring_col, WHITE, 0.15 * (1.0 - ri / 6.0))
                alpha = int(clamp(165 - ri * 18, 30, 195))
                pts = []
                for j in range(37):
                    a = (j / 36.0) * math.pi
                    px = cx + math.cos(a) * rx * ct - math.sin(a) * ry * st
                    py = cy + math.cos(a) * rx * st + math.sin(a) * ry * ct
                    pts.append((px, py))
                pygame.draw.lines(hi, normalize_color(rc, alpha), False, pts, 6)

        elif prop_kind == "shattered_moon":
            mr = 148
            # Свечение разлома
            pygame.draw.circle(hi, normalize_color(atmo, 36), (int(cx), int(cy)), int(mr * 1.26))
            # Основной силуэт расколотой луны
            pygame.draw.circle(hi, normalize_color(mix_color(p_col, bg_col, 0.62), 255), (int(cx), int(cy)), mr)
            lit_x = int(cx + lx * mr * 0.22)
            lit_y = int(cy + ly * mr * 0.22)
            pygame.draw.circle(hi, normalize_color(mix_color(p_col, atmo, 0.25), 145), (lit_x, lit_y), int(mr * 0.86))
            # Кратеры на луне
            for _ in range(7):
                ca = rng.uniform(0, TAU)
                cd = rng.uniform(22, mr * 0.66)
                cr = rng.randint(14, 34)
                px, py = int(cx + math.cos(ca) * cd), int(cy + math.sin(ca) * cd)
                pygame.draw.circle(hi, normalize_color(mix_color(p_col, (6, 8, 16), 0.72), 185), (px, py), cr)
                pygame.draw.circle(hi, normalize_color(atmo, 90), (px, py), cr, 2)
            # Светящаяся линия раскола
            crack_pts = [
                (cx - mr * 0.82, cy - mr * 0.22),
                (cx - mr * 0.24, cy + mr * 0.04),
                (cx + mr * 0.18, cy - mr * 0.14),
                (cx + mr * 0.78, cy + mr * 0.26),
            ]
            pygame.draw.lines(hi, normalize_color(accent, 140), False, crack_pts, 14)
            pygame.draw.lines(hi, normalize_color(mix_color(accent, WHITE, 0.55), 225), False, crack_pts, 4)
            # Отколовшиеся обломки рядом
            for i in range(6):
                da = -0.35 + i * 0.26 + rng.uniform(-0.1, 0.1)
                dd = mr + rng.uniform(42, 130)
                dr = rng.randint(12, 26)
                dx, dy = cx + math.cos(da) * dd, cy + math.sin(da) * dd
                shard = [(dx + math.cos(k * TAU / 5 + i) * dr, dy + math.sin(k * TAU / 5 + i) * dr * 0.75) for k in range(5)]
                pygame.draw.polygon(hi, normalize_color(mix_color(p_col, atmo, 0.22), 235), shard)
                pygame.draw.polygon(hi, normalize_color(atmo, 140), shard, 2)

        elif prop_kind == "distant_star":
            core_col = normalize_color(biome.get("well_core", (255, 240, 220)))[:3]
            for g in range(16, 0, -1):
                gr = int(28 + g * 18)
                ga = int(clamp(((1.0 - g / 17.0) ** 2.0) * 90, 4, 120))
                gc = mix_color(atmo, accent, g / 16.0)
                pygame.draw.circle(hi, normalize_color(gc, ga), (int(cx), int(cy)), gr)
            # Мягкие дифракционные лучи
            for ang in (0.0, math.pi * 0.5, math.pi * 0.25, math.pi * 0.75):
                span = 310 if ang in (0.0, math.pi * 0.5) else 190
                p1 = (cx - math.cos(ang) * span, cy - math.sin(ang) * span)
                p2 = (cx + math.cos(ang) * span, cy + math.sin(ang) * span)
                pygame.draw.line(hi, normalize_color(accent, 75), p1, p2, 6)
                pygame.draw.line(hi, normalize_color(core_col, 150), p1, p2, 2)
            pygame.draw.circle(hi, normalize_color(core_col, 240), (int(cx), int(cy)), 42)
            pygame.draw.circle(hi, (255, 255, 255, 255), (int(cx), int(cy)), 20)

        else:  # ancient_wreck
            hull_dark = mix_color(p_col, bg_col, 0.58)
            hull_edge = mix_color(atmo, ring_col, 0.45)
            # Разбитое мега-кольцо древней станции
            rr = 220
            for seg_start, seg_end in ((0.2, 1.55), (1.95, 3.6), (4.15, 5.7)):
                pts_out = []
                pts_in = []
                for j in range(18):
                    a = seg_start + (seg_end - seg_start) * (j / 17.0)
                    pts_out.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
                    pts_in.append((cx + math.cos(a) * (rr - 46), cy + math.sin(a) * (rr - 46)))
                poly = pts_out + list(reversed(pts_in))
                pygame.draw.polygon(hi, normalize_color(hull_dark, 215), poly)
                pygame.draw.polygon(hi, normalize_color(hull_edge, 115), poly, 3)
            # Центральный остов и тусклые маячки
            core_poly = [
                (cx - 110, cy - 28), (cx + 120, cy - 42), (cx + 150, cy + 8),
                (cx + 85, cy + 44), (cx - 135, cy + 26),
            ]
            pygame.draw.polygon(hi, normalize_color(hull_dark, 225), core_poly)
            pygame.draw.polygon(hi, normalize_color(hull_edge, 130), core_poly, 3)
            for bx, by in ((cx - 62, cy - 6), (cx + 44, cy - 12), (cx + 92, cy + 16)):
                pygame.draw.circle(hi, normalize_color(accent, 95), (int(bx), int(by)), 16)
                pygame.draw.circle(hi, normalize_color(accent, 230), (int(bx), int(by)), 5)

        prop_surf = pygame.transform.smoothscale(hi, (size, size))
        # Позиционируем крупный ориентир в дальней трети кадра
        px = rng.choice((W * 0.22, W * 0.76)) + rng.uniform(-90, 90)
        py = rng.choice((H * 0.26, H * 0.70)) + rng.uniform(-70, 70)
        return prop_surf, V(px, py)

    def rebuild_space_background(self, biome_key=None, map_seed=None, prop_kind=None):
        if biome_key is None:
            biome_key, _ = self._current_biome_pair()
        if biome_key not in SECTOR_BIOMES:
            biome_key = DEFAULT_BIOME_KEY
        self.active_biome_key = biome_key
        biome = SECTOR_BIOMES[biome_key]

        if map_seed is not None:
            self._bg_seed = int(map_seed)
        seed = getattr(self, "_bg_seed", 11)
        if prop_kind is not None:
            self._bg_prop_kind = prop_kind
        p_kind = getattr(self, "_bg_prop_kind", "ringed_giant")

        detail = self.settings.get("space_detail")
        if detail == "МИНИМУМ":
            layers = ((0.09, 75, 1, 0.48), (0.24, 42, 2, 0.78), (0.46, 18, 2, 1.0))
            dust_count = 16
        elif detail == "МАКСИМУМ":
            layers = ((0.09, 340, 1, 0.50), (0.24, 195, 2, 0.80), (0.46, 95, 2, 1.0))
            dust_count = 56
        else:
            layers = ((0.09, 200, 1, 0.50), (0.24, 115, 2, 0.80), (0.46, 55, 2, 1.0))
            dust_count = 34

        rng = random.Random(seed)
        self._nebula_layer = self._build_nebula_layer(biome, rng, detail)
        if detail != "МИНИМУМ":
            self._prop_surface, self._prop_pos = self._build_celestial_prop(biome, rng, p_kind)
        else:
            self._prop_surface = None
            self._prop_pos = V(W * 0.74, H * 0.28)
        self._ensure_vignette()

        star_tints = biome["star_tints"]
        self.stars = []
        for factor, count, size, bright in layers:
            for _ in range(count):
                tint = star_tints[rng.randrange(len(star_tints))]
                phase = rng.uniform(0, TAU)
                glint = (size >= 2 and detail == "МАКСИМУМ" and rng.random() < 0.08)
                self.stars.append((
                    rng.uniform(0, W),
                    rng.uniform(0, H),
                    factor,
                    size,
                    normalize_color(scale_color(tint, bright * rng.uniform(0.52, 1.0)))[:3],
                    phase,
                    glint,
                ))

        self.nebulae = []
        dust_cols = biome["dust_colors"]
        self.dust = [
            (
                rng.uniform(0, W),
                rng.uniform(0, H),
                rng.uniform(0.70, 0.94),
                normalize_color(dust_cols[rng.randrange(len(dust_cols))])[:3],
                rng.choice((1, 2)),
            )
            for _ in range(dust_count)
        ]

    def draw_background(self, cam, vel=None):
        surf = self.canvas
        _, biome = self._current_biome_pair()
        # Слой 1: Пре-рендеренный глубокий космос и градиентные туманности (1 блит)
        if getattr(self, "_nebula_layer", None) is not None:
            surf.blit(self._nebula_layer, (0, 0))
        else:
            surf.fill(normalize_color(biome["bg"])[:3])

        # Слой 2: Далёкий параллакс-ориентир сектора (планета с кольцами / расколотая луна / звезда / остов)
        prop_surf = getattr(self, "_prop_surface", None)
        if prop_surf is not None:
            pw, ph = prop_surf.get_size()
            ppos = getattr(self, "_prop_pos", V(W * 0.74, H * 0.28))
            px = int(ppos.x - (cam.x - (WORLD_W * 0.5 - W * 0.5)) * 0.045 - pw * 0.5)
            py = int(ppos.y - (cam.y - (WORLD_H * 0.5 - H * 0.5)) * 0.045 - ph * 0.5)
            surf.blit(prop_surf, (px, py))

        # Слой 3: Многослойное мерцающее звёздное поле с цветовой температурой биома
        t = self.menu_time
        for x, y, factor, size, color, phase, glint in self.stars:
            px = int((x - cam.x * factor) % W)
            py = int((y - cam.y * factor) % H)
            twinkle = 0.70 + 0.30 * math.sin(t * 2.2 + phase)
            col = scale_color(color, twinkle)
            surf.fill(col, (px, py, size, size))
            if glint and twinkle > 0.86:
                gcol = scale_color(color, 0.42)
                pygame.draw.line(surf, gcol, (px - 3, py), (px + 4, py), 1)
                pygame.draw.line(surf, gcol, (px, py - 3), (px, py + 4), 1)

        # Слой 4: Редкая передняя космическая пыль (ощущение скорости полёта)
        streak = (vel * -0.022) if (vel is not None and vel.length_squared() > 900) else None
        for x, y, factor, color, size in self.dust:
            px = int((x - cam.x * factor) % W)
            py = int((y - cam.y * factor) % H)
            if streak is not None:
                pygame.draw.line(surf, scale_color(color, 0.40), (px, py), (int(px + streak.x), int(py + streak.y)), size)
            else:
                surf.fill(scale_color(color, 0.45), (px, py, size, size))

    def draw_arena(self, cam):
        surf = self.canvas
        _, biome = self._current_biome_pair()
        left_x = int(-cam.x)
        top_y = int(-cam.y)
        right_x = int(WORLD_W - cam.x)
        bot_y = int(WORLD_H - cam.y)

        # Деликатная тактическая координатная сетка секторов в палитре биома
        if self.settings.get("arena_grid"):
            cell = 240
            grid_col = normalize_color(biome["grid_color"])[:3]
            cross_col = normalize_color(biome["cross_color"])[:3]
            lbl_col = normalize_color(mix_color(cross_col, biome["accent"], 0.25))[:3]
            vis_x1, vis_x2 = max(0, left_x), min(W, right_x)
            vis_y1, vis_y2 = max(0, top_y), min(H, bot_y)
            c0 = max(0, int(cam.x // cell))
            c1 = min(int(WORLD_W // cell), int((cam.x + W) // cell) + 1)
            r0 = max(0, int(cam.y // cell))
            r1 = min(int(WORLD_H // cell), int((cam.y + H) // cell) + 1)
            for ci in range(c0, c1 + 1):
                sx = int(ci * cell - cam.x)
                if 0 <= sx <= W:
                    pygame.draw.line(surf, grid_col, (sx, vis_y1), (sx, vis_y2), 1)
            for ri in range(r0, r1 + 1):
                sy = int(ri * cell - cam.y)
                if 0 <= sy <= H:
                    pygame.draw.line(surf, grid_col, (vis_x1, sy), (vis_x2, sy), 1)
            for ci in range(c0, c1 + 1):
                sx = int(ci * cell - cam.x)
                if not (0 <= sx <= W):
                    continue
                col_letter = chr(ord("A") + (ci % 26))
                for ri in range(r0, r1 + 1):
                    sy = int(ri * cell - cam.y)
                    if not (0 <= sy <= H):
                        continue
                    pygame.draw.line(surf, cross_col, (sx - 4, sy), (sx + 4, sy), 1)
                    pygame.draw.line(surf, cross_col, (sx, sy - 4), (sx, sy + 4), 1)
                    if ci < int(WORLD_W // cell) and ri < int(WORLD_H // cell) and (ci + ri) % 2 == 0:
                        self.text("%s-%02d" % (col_letter, ri + 1), 11, lbl_col, (sx + 8, sy + 6), anchor="topleft")

        # Диагональная предупредительная штриховка за границей арены (видимые края)
        hatch_col = normalize_color(mix_color((54, 18, 36), biome["border_color"], 0.35))[:3]
        out_bg = normalize_color(mix_color(biome["bg"], (12, 4, 12), 0.55))[:3]
        step = 26
        if left_x > 0:
            surf.fill(out_bg, (0, 0, left_x, H))
            for y in range(-left_x, H + left_x, step):
                pygame.draw.line(surf, hatch_col, (0, y), (left_x, y - left_x), 2)
        if right_x < W:
            bw = W - right_x
            surf.fill(out_bg, (right_x, 0, bw, H))
            for y in range(-bw, H + bw, step):
                pygame.draw.line(surf, hatch_col, (right_x, y), (W, y - bw), 2)
        if top_y > 0:
            surf.fill(out_bg, (max(0, left_x), 0, min(W, right_x) - max(0, left_x), top_y))
            for x in range(max(0, left_x) - top_y, min(W, right_x) + top_y, step):
                pygame.draw.line(surf, hatch_col, (x, top_y), (x + top_y, 0), 2)
        if bot_y < H:
            bh = H - bot_y
            surf.fill(out_bg, (max(0, left_x), bot_y, min(W, right_x) - max(0, left_x), bh))
            for x in range(max(0, left_x) - bh, min(W, right_x) + bh, step):
                pygame.draw.line(surf, hatch_col, (x, H), (x + bh, bot_y), 2)

        # Основной силовой контур периметра в цветах сектора
        rect = pygame.Rect(left_x, top_y, WORLD_W, WORLD_H)
        pygame.draw.rect(surf, normalize_color(biome["border_color"])[:3], rect, 10)
        pygame.draw.rect(surf, normalize_color(scale_color(biome["accent"], 0.62))[:3], rect, 2)

        # Локальное красное свечение участка стены при подлёте игрока
        if self.world is not None:
            p = self.world.player.pos
            warn_d = 360.0
            pulse = 0.65 + 0.35 * math.sin(self.menu_time * 10.0)
            if p.x < warn_d and left_x >= -20:
                k = clamp(1.0 - p.x / warn_d, 0.0, 1.0) * pulse
                py_s = p.y - cam.y
                glow(surf, (left_x + 4, py_s), RED, int(110 + 70 * k), 0.55 * k)
                pygame.draw.line(surf, scale_color(RED, 0.5 + 0.5 * k), (left_x, py_s - 150), (left_x, py_s + 150), 4)
            if WORLD_W - p.x < warn_d and right_x <= W + 20:
                k = clamp(1.0 - (WORLD_W - p.x) / warn_d, 0.0, 1.0) * pulse
                py_s = p.y - cam.y
                glow(surf, (right_x - 4, py_s), RED, int(110 + 70 * k), 0.55 * k)
                pygame.draw.line(surf, scale_color(RED, 0.5 + 0.5 * k), (right_x, py_s - 150), (right_x, py_s + 150), 4)
            if p.y < warn_d and top_y >= -20:
                k = clamp(1.0 - p.y / warn_d, 0.0, 1.0) * pulse
                px_s = p.x - cam.x
                glow(surf, (px_s, top_y + 4), RED, int(110 + 70 * k), 0.55 * k)
                pygame.draw.line(surf, scale_color(RED, 0.5 + 0.5 * k), (px_s - 150, top_y), (px_s + 150, top_y), 4)
            if WORLD_H - p.y < warn_d and bot_y <= H + 20:
                k = clamp(1.0 - (WORLD_H - p.y) / warn_d, 0.0, 1.0) * pulse
                px_s = p.x - cam.x
                glow(surf, (px_s, bot_y - 4), RED, int(110 + 70 * k), 0.55 * k)
                pygame.draw.line(surf, scale_color(RED, 0.5 + 0.5 * k), (px_s - 150, bot_y), (px_s + 150, bot_y), 4)

        self.draw_well(cam)

    def draw_well(self, cam):
        surf = self.canvas
        world = self.world
        center = world.well_pos - cam
        if not (-520 < center.x < W + 520 and -520 < center.y < H + 520):
            return
        r = world.well_radius
        wp = world.well_pulse
        _, biome = self._current_biome_pair()
        w_outer = normalize_color(biome["well_outer"])[:3]
        w_inner = normalize_color(biome["well_inner"])[:3]
        w_core = normalize_color(biome["well_core"])[:3]

        # Тонкое тактическое пунктирное кольцо зоны грави-разгона (Gravity Assist)
        assist_r = WELL_RADIUS
        for i in range(28):
            a1 = wp * 0.12 + i * TAU / 28
            a2 = a1 + TAU / 52
            p1 = center + from_angle(a1, assist_r)
            p2 = center + from_angle(a2, assist_r)
            pygame.draw.line(surf, scale_color(w_outer, 0.36), p1, p2, 1)
        self.text("GRAV-ASSIST ZONE", 12, scale_color(w_outer, 0.72), (center.x, center.y - assist_r - 12), bold=True)

        # Многослойный вращающийся аккреционный диск в палитре биома
        if self.settings.get("grav_waves"):
            for i in range(5):
                phase = wp * (0.72 - 0.09 * i) + i * TAU / 5
                col = mix_color(w_core, w_outer, i / 4.0)
                rad_i = r * 0.82 + 20 + i * 26
                arc = [center + from_angle(phase + j * TAU / 44, rad_i) for j in range(45)]
                pygame.draw.lines(surf, scale_color(col, 0.14 + 0.06 * (4 - i)), False, arc, 1 if i >= 2 else 2)
            # Затягиваемые частицы аккреции
            for i in range(22):
                ph = (wp * 0.34 + i / 22.0) % 1.0
                pr = r * (2.65 - 2.02 * ph)
                pa = i * 2.13 + ph * 5.2 + wp * 0.85
                pp = center + from_angle(pa, pr)
                pcol = mix_color(w_outer, w_core, ph * ph)
                surf.fill(scale_color(pcol, 0.82), (int(pp.x), int(pp.y), 2, 2))

        pulse = 0.5 + 0.5 * math.sin(wp * 2.5)
        glow(surf, center, w_outer, r * 2.05, 0.42 + 0.22 * pulse)
        glow(surf, center, w_inner, r * 1.15, 0.56)
        glow(surf, center, w_core, r * 0.76, 0.46)
        pygame.draw.circle(surf, scale_color(w_outer, 0.46), center, int(r * 1.12), 2)
        pygame.draw.circle(surf, scale_color(w_inner, 0.78), center, int(r * 0.82), 2)
        # Глубокий горизонт событий + тонкое яркое фотонное кольцо
        pygame.draw.circle(surf, (3, 3, 7), center, int(r * 0.58))
        pygame.draw.circle(surf, w_core, center, int(r * 0.58), 2)
        pygame.draw.circle(surf, WHITE, center, int(r * 0.59), 1)

    def draw_world(self):
        world = self.world
        surf = self.canvas
        shake_mult = self.settings.get("screen_shake") / 100.0
        if self.state in ("play", "gameover") and world.shake > 0.001 and shake_mult > 0.0:
            amp = (world.shake ** 2) * 26 * shake_mult
            cam = self.camera + V(
                math.sin(world.time * 68) * amp + random.uniform(-amp * 0.4, amp * 0.4),
                math.cos(world.time * 74) * amp + random.uniform(-amp * 0.4, amp * 0.4),
            )
        else:
            cam = V(self.camera)

        self.draw_background(cam, world.player.vel)
        self.draw_arena(cam)

        def on_screen(pos, margin=80):
            return -margin < pos.x - cam.x < W + margin and -margin < pos.y - cam.y < H + margin

        show_trails = self.settings.get("trails")
        for ast in world.asteroids:
            if show_trails:
                count = len(ast.trail)
                for i, point in enumerate(ast.trail):
                    if on_screen(point):
                        k = (i + 1) / count
                        glow(surf, point - cam, ast.color, ast.radius * k, k * 0.48)
            if len(ast.web) > 1:
                points = [p - cam for p, _life in ast.web]
                pygame.draw.lines(surf, scale_color(ORANGE, 0.28), False, points, 7)
                pygame.draw.lines(surf, ORANGE, False, points, 2)
            if ast.well > 0 and not ast.held and on_screen(ast.pos, WELL_RADIUS + 20):
                k = clamp(ast.well / WELL_TIME, 0, 1)
                center = ast.pos - cam
                radius = int(WELL_RADIUS * (0.35 + 0.65 * (1 - k)))
                pygame.draw.circle(surf, scale_color(PURPLE, 0.18 + 0.35 * k), center, radius, 2)
                for i in range(6):
                    a = world.time * 3.2 + i * TAU / 6
                    pygame.draw.line(
                        surf,
                        scale_color(PURPLE, 0.25 + 0.45 * k),
                        center + from_angle(a, radius * 0.55),
                        center + from_angle(a, radius),
                        1,
                    )

        p_screen = world.player.pos - cam
        for s in world.shards:
            if not on_screen(s.pos):
                continue
            if s.life < 2.5 and int(s.life * 14) % 2 == 0:
                continue
            sc = s.pos - cam
            if s.magnetized and not world.game_over:
                pygame.draw.line(surf, scale_color(s.color, 0.28), sc, p_screen, 1)
            glow(surf, sc, s.color, 18, 0.55)
            pts = [sc + from_angle(s.angle + i * TAU / 4, 8 if i % 2 == 0 else 5) for i in range(4)]
            pygame.draw.polygon(surf, s.color, pts)
            pygame.draw.polygon(surf, WHITE, pts, 1)

        player = world.player
        if not world.game_over and show_trails:
            # Инверсионные следы с законцовок крыльев
            for wt in player.wing_trails:
                wn = len(wt)
                for i in range(1, wn):
                    k = i / wn
                    pygame.draw.line(
                        surf,
                        scale_color(CYAN, k * 0.42),
                        wt[i - 1] - cam,
                        wt[i] - cam,
                        1 if k < 0.65 else 2,
                    )
            count = len(player.trail)
            for i in range(0, count, 2):
                k = (i + 1) / count
                glow(surf, player.trail[i] - cam, CYAN, 4 + 10 * k, k * 0.45)
        for g in world.ghosts:
            if not on_screen(g.pos):
                continue
            k = g.life / g.max_life
            gc = g.pos - cam
            ca, sa = math.cos(g.angle), math.sin(g.angle)
            gpts = ship_xform(
                gc.x, gc.y, ca, sa,
                [(26, 0), (10, 6), (4, 14), (-11, 22), (-16, 15), (-10, 6), (-15, 0), (-10, -6), (-16, -15), (-11, -22), (4, -14), (10, -6)],
                1.0, 0.0,
            )
            pygame.draw.polygon(surf, scale_color(g.color, k * 0.62), gpts, 2)

        for mine in world.mines:
            if not on_screen(mine.pos):
                continue
            center = mine.pos - cam
            glow(surf, center, ORANGE, 26, 0.5 + 0.3 * math.sin(world.time * 6 + mine.spin))
            points = [center + from_angle(mine.angle + i * TAU / 4, mine.radius) for i in range(4)]
            pygame.draw.polygon(surf, (42, 18, 8), points)
            neon_poly(surf, ORANGE, points)
            pygame.draw.circle(surf, YELLOW, center, 4)
            if mine.cooldown < 0.5:
                pygame.draw.circle(
                    surf, scale_color(RED, 0.5 + 0.5 * math.sin(world.time * 18)), center, int(mine.radius + 7), 2
                )

        for part in world.particles:
            if not on_screen(part.pos):
                continue
            k = part.life / part.max_life
            pos = part.pos - cam
            if part.spark and part.vel.length_squared() > 400:
                tail = pos - part.vel * 0.028
                pygame.draw.line(surf, scale_color(part.color, k), pos, tail, max(1, int(part.size * 0.35)))
                glow(surf, pos, part.color, part.size * (0.4 + 0.6 * k), k * 0.7)
            else:
                glow(surf, pos, part.color, part.size * (0.5 + k), k)

        # Металлические обломки брони (Debris)
        for d in world.debris:
            if not on_screen(d.pos):
                continue
            k = clamp(d.life / d.max_life, 0.0, 1.0)
            dc = d.pos - cam
            ca, sa = math.cos(d.angle), math.sin(d.angle)
            dpts = [(dc.x + px * ca - py * sa, dc.y + px * sa + py * ca) for px, py in d.pts]
            pygame.draw.polygon(surf, scale_color((42, 52, 68), 0.4 + 0.6 * k), dpts)
            pygame.draw.polygon(surf, scale_color(d.color, 0.35 + 0.65 * k), dpts, 1)

        # Отрисовка Стазис-куполов (Chrono Field)
        for cf in world.chrono_fields:
            if not on_screen(cf[0], int(cf[3]) + 24):
                continue
            cc = cf[0] - cam
            k = clamp(cf[1] / max(1e-4, cf[2]), 0.0, 1.0)
            pygame.draw.circle(surf, scale_color(PURPLE, 0.22 + 0.35 * k), cc, int(cf[3]), 3)
            pygame.draw.circle(surf, scale_color(CYAN, 0.35 * k), cc, int(cf[3] * (0.5 + 0.5 * math.sin(world.time * 4))), 1)

        # Отрисовка Грави-якорей (Singularity Tether)
        for t in world.tethers:
            if not on_screen(t[0], int(t[3]) + 24):
                continue
            tc = t[0] - cam
            k = clamp(t[1] / max(1e-4, t[2]), 0.0, 1.0)
            glow(surf, tc, MAGENTA, 64, 0.75 * k)
            pygame.draw.circle(surf, scale_color(MAGENTA, 0.45), tc, int(t[3]), 1)
            pygame.draw.circle(surf, MAGENTA, tc, int(14 + 6 * math.sin(world.time * 12)), 2)

        # Отрисовка Приманок-голограмм (Decoy Drone)
        for dec in world.decoys:
            if not on_screen(dec[0], 70):
                continue
            dc = dec[0] - cam
            dca, dsa = math.cos(dec[2]), math.sin(dec[2])
            dpts = ship_xform(dc.x, dc.y, dca, dsa, [(24, 0), (8, 12), (-14, 20), (-11, 0), (-14, -20), (8, -12)], 1.0, 0.0)
            glow(surf, dc, YELLOW, 36, 0.55)
            pygame.draw.polygon(surf, scale_color(YELLOW, 0.25), dpts)
            pygame.draw.polygon(surf, YELLOW, dpts, 2)

        # Лазеры Дрона ПРО
        for l in world.pd_lasers:
            pygame.draw.line(surf, l[3], l[0] - cam, l[1] - cam, 2)

        self.draw_beam(cam)

        biome_key, biome = self._current_biome_pair()
        for ast in world.asteroids:
            if not on_screen(ast.pos):
                continue
            center = ast.pos - cam
            highlight_col = None
            if ast.grav_boosted and ast.thrown > 0:
                highlight_col = VIOLET
                glow(surf, center, VIOLET, ast.radius * 2.6, 0.88)
            elif ast.perfect_sling and ast.thrown > 0:
                highlight_col = GOLD
                glow(surf, center, GOLD, ast.radius * 2.4, 0.85)
            elif ast.held:
                highlight_col = GOLD if world.sling_tension >= 0.80 else WHITE
                glow(surf, center, highlight_col, ast.radius * (1.8 + world.sling_tension), 0.55 + 0.35 * world.sling_tension)
            elif ast.kind == "volatile":
                pulse = 0.55 + 0.45 * math.sin(world.time * 8 + ast.radius)
                glow(surf, center, ORANGE, ast.radius * 2.0, 0.34 + 0.38 * pulse)
            elif ast.thrown > 0:
                glow(surf, center, ast.color, ast.radius * 1.65, 0.55)

            # Кэшированный объёмный 2x-суперсэмплинг спрайт астероида
            spr = _get_asteroid_sprite(ast, biome, biome_key)
            surf.blit(spr, (int(center.x - spr.get_width() * 0.5), int(center.y - spr.get_height() * 0.5)))

            # Динамические трещины по мере потери HP
            hp_ratio = clamp(ast.hp / max(1.0, ast.max_hp), 0.0, 1.0)
            crack_count = 0 if hp_ratio > 0.85 else (1 if hp_ratio > 0.60 else (2 if hp_ratio > 0.35 else 4))
            if crack_count > 0:
                crack_col = YELLOW if ast.kind == "volatile" else mix_color(ORANGE, WHITE, 1.0 - hp_ratio)
                for c_idx in range(min(crack_count, len(ast.cracks))):
                    c_pts = [center + from_angle(ast.angle + ca_a, ca_r) for ca_a, ca_r in ast.cracks[c_idx]]
                    pygame.draw.lines(surf, crack_col, False, c_pts, 2 if hp_ratio < 0.4 else 1)

            if ast.kind == "volatile":
                pulse = 0.55 + 0.45 * math.sin(world.time * 8 + ast.radius)
                pygame.draw.circle(surf, scale_color(YELLOW, 0.55 + 0.45 * pulse), center, 5)

            # Контур захвата / сверхброска / грави-разгона поверх объёмного спрайта
            if highlight_col is not None:
                points = [center + from_angle(ast.angle + a, r) for a, r in ast.shape]
                neon_poly(surf, highlight_col, points, 2)

        for enemy in world.enemies:
            if enemy.kind not in ("sniper", "miniboss") and not on_screen(enemy.pos, int(enemy.radius) + 140):
                continue
            self.draw_enemy(enemy, cam)

        for b in world.bullets:
            if not on_screen(b.pos):
                continue
            bp = b.pos - cam
            if b.friendly:
                glow(surf, bp, b.color, 12, 0.85)
                neon_line(surf, b.color, bp, bp - b.vel * 0.015, 2)
            else:
                glow(surf, bp, b.color, b.radius * 2.5, 0.85)
                pygame.draw.circle(surf, b.color, bp, b.radius)
                pygame.draw.circle(surf, WHITE, bp, max(2, b.radius // 2))
                if b.catchable:
                    pulse = 0.55 + 0.45 * math.sin(world.time * 14)
                    pygame.draw.circle(surf, scale_color(CYAN, pulse), bp, b.radius + 6, 2)
                elif b.homing > 0:
                    pygame.draw.circle(surf, scale_color(VIOLET, 0.6), bp, b.radius + 4, 1)

        if not world.game_over:
            self.draw_player(cam)

        for points, _life in world.arcs:
            moved = [p - cam for p in points]
            color = MAGENTA if len(moved) == 2 else (150, 210, 255)
            pygame.draw.lines(surf, scale_color(color, 0.38), False, moved, 10)
            pygame.draw.lines(surf, color, False, moved, 4)
            pygame.draw.lines(surf, WHITE, False, moved, 1)

        if self.settings.get("grav_waves"):
            for ring in world.rings:
                k = ring.life / ring.max_life
                radius = max(3, int(ring.radius * (1 - k * k)))
                if not on_screen(ring.pos, radius + 24):
                    continue
                center = ring.pos - cam
                pygame.draw.circle(surf, scale_color(ring.color, k * 0.35), center, radius, ring.width + 7)
                pygame.draw.circle(surf, scale_color(ring.color, k), center, radius, ring.width)

        if self.settings.get("floating_text"):
            for pos, string, color, life, scale in world.texts:
                if not on_screen(pos, 120):
                    continue
                sz = int(24 * scale * (0.9 + 0.2 * min(1.0, life * 2)))
                self.text(string, sz, color, pos - cam, bold=True, alpha=int(255 * clamp(life * 1.5, 0, 1)))

        if world.slow_active:
            pygame.draw.rect(surf, scale_color(PURPLE, 0.75), (0, 0, W, H), 8)
        flash_mult = self.settings.get("damage_flash") / 100.0
        if world.damage_vignette > 0.01 and flash_mult > 0.0:
            pygame.draw.rect(surf, scale_color(RED, world.damage_vignette * 0.9 * flash_mult), (0, 0, W, H), 10)
        if getattr(self, "_vignette_surf", None) is not None:
            surf.blit(self._vignette_surf, (0, 0))
        return cam

    def draw_beam(self, cam):
        world = self.world
        if not world.beam_on or self.state != "play":
            return
        surf = self.canvas
        player = world.player
        ang_vis = player.angle + player.lean * 0.55
        ca, sa = math.cos(ang_vis), math.sin(ang_vis)
        p_screen = player.pos - cam
        start = V(ship_pt(p_screen.x, p_screen.y, ca, sa, 26.0, 0.0, 1.0, player.bank))
        direction = safe_norm(world.aim - player.pos)
        if world.held is not None:
            end = world.held.pos - cam
            length = max(1.0, start.distance_to(end))
            direction = safe_norm(end - start)
        else:
            length = world.beam_limit(player.pos, direction, world.beam_range)
            end = start + direction * length
        tens = world.sling_tension if world.held is not None else 0.0
        if world.held is not None and tens >= 0.80:
            beam_col = GOLD if tens > 0.95 else (120, 255, 220)
            strand2_col = WHITE if tens > 0.95 else GOLD
        elif world.beam_heat > 78:
            beam_col = ORANGE
            strand2_col = RED
        else:
            beam_col = VIOLET if player.suppressed > 0 else CYAN
            strand2_col = BLUE if player.suppressed <= 0 else MAGENTA

        pygame.draw.circle(surf, (22, 48, 78), p_screen, int(length), 1)
        # Центральный стержень луча
        pygame.draw.line(surf, scale_color(beam_col, 0.35), start, end, 4 if tens >= 0.80 else 2)
        # Двойная спираль (Double Helix), зависящая от натяжения пращи
        normal = V(-direction.y, direction.x)
        segs = max(12, min(42, int(length / 18)))
        amp = 6.0 + 13.0 * tens
        freq = 0.045 + 0.045 * tens
        phase = world.time * (11.0 + 14.0 * tens)
        helix_a = []
        helix_b = []
        for i in range(segs + 1):
            t = i / segs
            env = math.sin(t * math.pi)
            wave = math.sin(t * length * freq - phase) * amp * env
            base_pt = start.lerp(end, t)
            helix_a.append(base_pt + normal * wave)
            helix_b.append(base_pt - normal * wave)
        w_b = 3 if tens >= 0.80 else 2
        pygame.draw.lines(surf, beam_col, False, helix_a, w_b)
        pygame.draw.lines(surf, strand2_col, False, helix_b, max(1, w_b - 1))
        glow(surf, end, beam_col, 28 if w_b == 3 else 22, 0.88)

        # Дуговой индикатор натяжения прямо вокруг захваченного объекта с метками 80-95% (Активный сброс)
        if world.held is not None:
            hr = int(getattr(world.held, "radius", 22) + 14)
            arc_pts = []
            bg_pts = []
            start_a = -math.pi * 0.78
            span_a = math.pi * 1.56
            for i in range(17):
                aa = start_a + span_a * (i / 16.0)
                bg_pts.append((end.x + math.cos(aa) * hr, end.y + math.sin(aa) * hr))
            pygame.draw.lines(surf, (35, 55, 85), False, bg_pts, 3)
            # Зелёная зона активного сброса 80%–95%
            vent_pts = []
            for i in range(6):
                frac = 0.80 + 0.15 * (i / 5.0)
                aa = start_a + span_a * frac
                vent_pts.append((end.x + math.cos(aa) * hr, end.y + math.sin(aa) * hr))
            pygame.draw.lines(surf, GREEN, False, vent_pts, 5)
            # Текущий прогресс натяжения
            steps_t = max(2, int(16 * clamp(tens, 0.0, 1.0)))
            if tens > 0.02:
                for i in range(steps_t + 1):
                    aa = start_a + span_a * (tens * i / steps_t)
                    arc_pts.append((end.x + math.cos(aa) * hr, end.y + math.sin(aa) * hr))
                t_col = GOLD if tens >= 0.80 else CYAN
                pygame.draw.lines(surf, t_col, False, arc_pts, 3)

    def draw_player(self, cam):
        world = self.world
        surf = self.canvas
        p = world.player
        center = p.pos - cam
        cx, cy = center.x, center.y
        glow(surf, center, CYAN, 44, 0.48)
        blink = p.invuln > 0 and p.dash_time <= 0 and p.aegis_time <= 0 and int(p.invuln * 14) % 2 == 0
        if not blink:
            angle = p.angle + p.lean * 0.55
            ca, sa = math.cos(angle), math.sin(angle)
            bank = p.bank
            heat_k = clamp(world.beam_heat / 100.0, 0.0, 1.0)
            tens = world.sling_tension if world.held is not None else 0.0
            # Цвет носовых излучателей: голубой -> оранжевый -> красный при нагреве
            if world.beam_overheat > 0:
                emit_col = RED
            elif heat_k > 0.5:
                emit_col = mix_color(ORANGE, RED, (heat_k - 0.5) * 2.0)
            else:
                emit_col = mix_color(CYAN, ORANGE, heat_k * 2.0)
            if tens >= 0.80 and world.beam_overheat <= 0:
                emit_col = GOLD

            # 1. Два раздельных сопла маршевых двигателей + динамическое пламя
            thrust_mag = p.thrust.length()
            flicker = 0.86 + 0.24 * math.sin(world.time * 42.0)
            plume_len = (10.0 + 18.0 * thrust_mag + (10.0 if p.dash_time > 0 else 0.0)) * flicker
            for ny in (-6.5, 6.5):
                draw_thruster_plume(surf, cx, cy, ca, sa, -14.5, ny, 1.0, bank, plume_len, 3.4, BLUE, CYAN)
                draw_thruster_plume(surf, cx, cy, ca, sa, -14.5, ny, 1.0, bank, plume_len * 0.52, 1.8, CYAN, WHITE)

            # 2. Маневровые микро-движки (RCS) с противоположной стороны при стрейфе
            if abs(p.rcs_side) > 0.22:
                rcs_sign = -1.0 if p.rcs_side > 0 else 1.0
                rcs_len = (7.0 + 7.0 * abs(p.rcs_side)) * flicker
                for rx, ry in ((11.0, 5.5 * rcs_sign), (-8.0, 14.5 * rcs_sign)):
                    p0 = ship_pt(cx, cy, ca, sa, rx, ry, 1.0, bank)
                    p1 = ship_pt(cx, cy, ca, sa, rx - 1.5, ry + rcs_sign * rcs_len, 1.0, bank)
                    pygame.draw.line(surf, CYAN, p0, p1, 3)
                    pygame.draw.line(surf, WHITE, p0, p1, 1)

            # 3. Задние стреловидные двойные крылья и законцовки (winglets)
            wings_dark = ship_xform(
                cx, cy, ca, sa,
                [(8, 0), (3, 13), (-10, 23), (-16, 20), (-12, 11), (-16, 8), (-13, 0),
                 (-16, -8), (-12, -11), (-16, -20), (-10, -23), (3, -13)],
                1.0, bank,
            )
            pygame.draw.polygon(surf, (10, 26, 44), wings_dark)
            pygame.draw.polygon(surf, scale_color(CYAN, 0.72), wings_dark, 2)

            # Законцовки крыльев (акцентные полосы)
            for sgn in (-1.0, 1.0):
                winglet = ship_xform(
                    cx, cy, ca, sa,
                    [(-7, 19 * sgn), (-13, 24 * sgn), (-16, 20 * sgn), (-11, 16 * sgn)],
                    1.0, bank,
                )
                pygame.draw.polygon(surf, (20, 62, 92), winglet)
                pygame.draw.polygon(surf, CYAN, winglet, 1)

            # 4. Боковые воздухозаборники / бронепластины
            for sgn in (-1.0, 1.0):
                intake = ship_xform(
                    cx, cy, ca, sa,
                    [(12, 4.5 * sgn), (5, 11 * sgn), (-9, 10.5 * sgn), (-13, 5.5 * sgn)],
                    1.0, bank,
                )
                pygame.draw.polygon(surf, (18, 46, 72), intake)
                pygame.draw.polygon(surf, BLUE, intake, 1)

            # 5. Основной вытянутый фюзеляж и обтекатель
            fuselage = ship_xform(
                cx, cy, ca, sa,
                [(24, 0), (14, 5.5), (-11, 6.5), (-15, 3.5), (-15, -3.5), (-11, -6.5), (14, -5.5)],
                1.0, bank,
            )
            pygame.draw.polygon(surf, (16, 48, 70), fuselage)
            neon_poly(surf, CYAN, fuselage, 1)

            # 6. Носовые грави-излучатели («клешни/вилка»), раскрывающиеся при натяжении луча
            spread = 4.2 + 4.8 * tens + (1.8 if world.beam_on else 0.0)
            for sgn in (-1.0, 1.0):
                claw = ship_xform(
                    cx, cy, ca, sa,
                    [(16, 3.2 * sgn), (28, (spread + 1.4) * sgn), (25, (spread - 1.5) * sgn), (14, 1.8 * sgn)],
                    1.0, bank,
                )
                pygame.draw.polygon(surf, scale_color(emit_col, 0.35), claw)
                pygame.draw.polygon(surf, emit_col, claw, 2)
            if world.beam_on or heat_k > 0.25:
                nose_pt = ship_pt(cx, cy, ca, sa, 26.0, 0.0, 1.0, bank)
                glow(surf, nose_pt, emit_col, 14 + int(12 * max(tens, heat_k)), 0.55 + 0.4 * max(tens, heat_k))

            # 7. Тонированное стекло кокпита + блик
            canopy = ship_xform(
                cx, cy, ca, sa,
                [(14, 0), (6, 3.4), (-3, 2.8), (-6, 0), (-3, -2.8), (6, -3.4)],
                1.0, bank,
            )
            pygame.draw.polygon(surf, (8, 18, 36), canopy)
            pygame.draw.polygon(surf, (140, 235, 255), canopy, 1)
            glint_a = ship_pt(cx, cy, ca, sa, 10.5, -1.1, 1.0, bank)
            glint_b = ship_pt(cx, cy, ca, sa, 2.5, -1.6, 1.0, bank)
            pygame.draw.line(surf, WHITE, glint_a, glint_b, 2)

        # Гексагональный энергоконтур пассивного щита
        if p.shield > 1:
            strength = 0.28 + 0.55 * (p.shield / max(1.0, p.max_shield))
            hex_sh = [center + from_angle(world.time * 0.6 + i * TAU / 6, 32) for i in range(6)]
            pygame.draw.polygon(surf, scale_color(BLUE, strength), hex_sh, 2)

        if p.aegis_time > 0 and p.aegis_hp > 0:
            hp_k = clamp(p.aegis_hp / max(1.0, p.aegis_max_hp), 0.2, 1.0)
            col = mix_color(ORANGE, CYAN, hp_k)
            glow(surf, center, col, 56, 0.42 * hp_k)
            hex_pts = [center + from_angle(world.time * 2.5 + i * TAU / 6, 40) for i in range(6)]
            neon_poly(surf, col, hex_pts, 2)

        if p.suppressed > 0:
            pygame.draw.circle(surf, scale_color(VIOLET, 0.65), center, 35, 2)
        if p.hit_flash > 0:
            pygame.draw.circle(surf, scale_color(RED, p.hit_flash * 3), center, 38, 3)
        if p.dash_time > 0:
            pygame.draw.circle(surf, WHITE, center, 34, 2)
        if world.graze_flash > 0:
            pygame.draw.circle(surf, scale_color(GOLD, world.graze_flash * 3.5), center, p.RADIUS + 36, 2)
        if world.beam_overheat > 0:
            pygame.draw.circle(surf, scale_color(RED, 0.65), center, 36, 2)

        if "twin_orbit" in world.relics:
            for i in range(2):
                op = center + from_angle(world.orbit_angle + i * math.pi, 68)
                glow(surf, op, ORANGE, 20, 0.85)
                pygame.draw.circle(surf, ORANGE, op, 8)
                pygame.draw.circle(surf, WHITE, op, 3)

        if world.parry_window > 0:
            hex_p = [center + from_angle(world.time * 6.0 + i * TAU / 6, 44) for i in range(6)]
            neon_poly(surf, GOLD, hex_p, 2)

        if world.pd_drone_timer > 0:
            dpos = center + from_angle(world.pd_drone_angle, 64)
            glow(surf, dpos, GREEN, 20, 0.85)
            dca, dsa = math.cos(world.pd_drone_angle * 2), math.sin(world.pd_drone_angle * 2)
            dpts = ship_xform(dpos.x, dpos.y, dca, dsa, [(11, 0), (2, 8), (-8, 5), (-5, 0), (-8, -5), (2, -8)], 1.0, 0.0)
            pygame.draw.polygon(surf, (14, 48, 34), dpts)
            pygame.draw.polygon(surf, GREEN, dpts, 2)

        # ДИЕГЕТИЧЕСКИЕ ДУГИ ВОКРУГ КОСМОСАМОЛЁТА (радиус 52–56 px, тонкие, читаемые в бою)
        arc_r = 52.0
        # 1) Левая дуга (135°..225°): нагрев грави-луча (голубой -> оранжевый -> мигающий красный)
        heat_ratio = 1.0 if world.beam_overheat > 0 else clamp(world.beam_heat / 100.0, 0.0, 1.0)
        if world.beam_overheat > 0:
            h_col = RED if int(world.time * 14) % 2 == 0 else (140, 24, 34)
        elif heat_ratio > 0.78:
            h_col = RED
        elif heat_ratio > 0.50:
            h_col = ORANGE
        else:
            h_col = CYAN
        draw_diegetic_arc(
            surf, center, arc_r, math.radians(136), math.radians(224),
            heat_ratio, h_col, (22, 32, 54), width=3, segments=16, reverse=False,
        )

        # 2) Правая дуга (-45°..+45°): натяжение пращи (золотой/белый в зоне Сверхброска 80–100%)
        tens_ratio = clamp(world.sling_tension, 0.0, 1.0)
        if tens_ratio >= 0.80:
            t_col = WHITE if int(world.time * 16) % 2 == 0 else GOLD
        elif tens_ratio >= 0.40:
            t_col = CYAN
        else:
            t_col = (115, 165, 205)
        draw_diegetic_arc(
            surf, center, arc_r, math.radians(-44), math.radians(44),
            tens_ratio, t_col, (22, 32, 54), width=3, segments=16, reverse=True,
        )
        # Риски зоны Сверхброска (80%) и Активного сброса (95%) на правой дуге
        for mark in (0.80, 0.95):
            ma = math.radians(44) - math.radians(88) * mark
            p_in = center + from_angle(ma, arc_r - 4)
            p_out = center + from_angle(ma, arc_r + 4)
            pygame.draw.line(surf, WHITE if tens_ratio >= 0.80 else (120, 150, 190), p_in, p_out, 1)

        # 3) Нижняя короткая дуга (64°..116°, R=56): готовность Рывка [SPACE] (левая) и Парирования [E/SHIFT] (правая)
        sp_ready = 1.0 - clamp(world.skill_cd["space"] / max(0.01, world.skill_max_cd["space"]), 0.0, 1.0)
        df_ready = 1.0 - clamp(world.skill_cd["defense"] / max(0.01, world.skill_max_cd["defense"]), 0.0, 1.0)
        draw_diegetic_arc(
            surf, center, 56.0, math.radians(94), math.radians(118),
            sp_ready, CYAN if sp_ready >= 0.99 else (65, 105, 145), (20, 28, 48), width=3, segments=8, reverse=True,
        )
        draw_diegetic_arc(
            surf, center, 56.0, math.radians(62), math.radians(86),
            df_ready, GOLD if df_ready >= 0.99 else (85, 95, 130), (20, 28, 48), width=3, segments=8, reverse=False,
        )

    def draw_boss(self, boss, cam):
        surf = self.canvas
        center = boss.pos - cam
        cx, cy = center.x, center.y
        if boss.attack and boss.attack.startswith("warn_"):
            k = 1 - clamp(boss.attack_timer / boss.warning_duration, 0, 1)
            color = scale_color(RED, 0.4 + 0.6 * k)
            attack = boss.attack[5:]
            if attack == "laser":
                for angle in self.world.boss_laser_angles(boss):
                    start = boss.pos + from_angle(angle, boss.radius + 8)
                    end, _ = self.world.beam_end(start, angle, Boss.LASER_LENGTH)
                    neon_line(surf, color, start - cam, end - cam, 2)
            elif attack == "charge":
                start, end = boss.attack_origin - cam, boss.attack_target - cam
                normal = from_angle(boss.attack_angle + math.pi / 2, boss.radius)
                points = [start + normal, end + normal, end - normal, start - normal]
                pygame.draw.polygon(surf, scale_color(ORANGE, 0.12), points)
                pygame.draw.polygon(surf, color, points, 2)
                neon_line(surf, color, start, end, 2)
            elif attack == "pulse":
                pygame.draw.circle(surf, color, boss.attack_origin - cam, Boss.PULSE_RADIUS, 2)
                pygame.draw.circle(
                    surf, scale_color(color, 0.5), center, int(boss.radius + (Boss.PULSE_RADIUS - boss.radius) * k), 2
                )
            elif attack == "vortex":
                pygame.draw.circle(surf, PURPLE, center, 270, 2)
                pygame.draw.circle(surf, color, center, int(270 * (1 - k) + boss.radius * k), 2)
            else:
                pygame.draw.circle(surf, color, center, boss.radius + 48, 2)
            if -200 < cx < W + 200 and -200 < cy < H + 200:
                labels = {
                    "laser": "ЛАЗЕРНЫЙ ЗАЛП", "charge": "ТАРАН", "pulse": "УДАРНАЯ ВОЛНА",
                    "mines": "МИННОЕ ПОЛЕ", "summon": "ПОДКРЕПЛЕНИЕ",
                    "barrage": "ПЛАЗМЕННЫЙ ВЕЕР", "vortex": "ГРАВИ-ВОРОНКА",
                }
                self.text(labels.get(attack, "АТАКА"), 22, RED, center + V(0, -boss.radius - 42), bold=True)
        elif boss.attack == "pulse":
            pygame.draw.circle(
                surf, scale_color(boss.color, 0.3), boss.attack_origin - cam, max(1, int(boss.pulse_radius)), 16
            )
            pygame.draw.circle(surf, boss.color, boss.attack_origin - cam, max(1, int(boss.pulse_radius)), 4)
        elif boss.attack == "vortex":
            pygame.draw.circle(surf, scale_color(PURPLE, 0.5), center, 260, 3)

        if not (-240 < cx < W + 240 and -240 < cy < H + 240):
            return
        if boss.warp > 0:
            k = clamp(boss.warp / 2.1, 0, 1)
            pygame.draw.circle(surf, boss.color, center, int(boss.radius + 100 * k), 3)
            glow(surf, center, boss.color, 120, 1 - k)
            self.text(boss.name, 26, boss.color, center + V(0, -130), bold=True)
            return

        color = WHITE if boss.flash > 0 else boss.color
        dark_hull = scale_color(boss.color, 0.14)
        armor_hull = scale_color(boss.color, 0.28)
        ca, sa = math.cos(boss.angle), math.sin(boss.angle)
        s = boss.radius / 60.0
        now_t = self.world.time if self.world is not None else self.menu_time
        flicker = 0.85 + 0.2 * math.sin(now_t * 28.0)

        glow(surf, center, boss.color, 124, 0.56)

        # Маршевые двигатели флагмана
        for ey in (-28, -12, 12, 28):
            draw_thruster_plume(surf, cx, cy, ca, sa, -54, ey, s, 0.0, 26 * flicker, 6.0, boss.color, WHITE)

        if boss.variant == "sentinel":
            # Дредноут «СТРАЖ ПУСТОТЫ»: широкие крылья-щиты + двойные носовые батареи
            wings = ship_xform(
                cx, cy, ca, sa,
                [(26, 20), (14, 62), (-24, 68), (-46, 46), (-54, 18), (-54, -18), (-46, -46), (-24, -68), (14, -62), (26, -20)],
                s, 0.0,
            )
            pygame.draw.polygon(surf, dark_hull, wings)
            neon_poly(surf, color, wings, 2)
            for sgn in (-1.0, 1.0):
                pod = ship_xform(
                    cx, cy, ca, sa,
                    [(62, 14 * sgn), (52, 28 * sgn), (-18, 34 * sgn), (-32, 18 * sgn), (18, 12 * sgn)],
                    s, 0.0,
                )
                pygame.draw.polygon(surf, armor_hull, pod)
                pygame.draw.polygon(surf, color, pod, 2)
                # Орудийные батареи на крыльях
                turret_p = ship_pt(cx, cy, ca, sa, 12, 46 * sgn, s, 0.0)
                pygame.draw.circle(surf, (24, 30, 48), turret_p, int(8 * s))
                pygame.draw.circle(surf, color, turret_p, int(8 * s), 2)
            spine = ship_xform(cx, cy, ca, sa, [(46, 0), (22, 16), (-42, 18), (-56, 0), (-42, -18), (22, -16)], s, 0.0)
            pygame.draw.polygon(surf, (22, 16, 36), spine)
            pygame.draw.polygon(surf, color, spine, 2)

        elif boss.variant == "ravager":
            # Осадный крейсер «РАЗЛОМЩИК»: агрессивные клинки-тараны и боковые форсажные гондолы
            hull = ship_xform(
                cx, cy, ca, sa,
                [(40, 0), (28, 22), (10, 56), (-36, 52), (-54, 24), (-48, 0), (-54, -24), (-36, -52), (10, -56), (28, -22)],
                s, 0.0,
            )
            pygame.draw.polygon(surf, dark_hull, hull)
            neon_poly(surf, color, hull, 2)
            for sgn in (-1.0, 1.0):
                blade = ship_xform(
                    cx, cy, ca, sa,
                    [(70, 16 * sgn), (42, 34 * sgn), (4, 28 * sgn), (22, 14 * sgn)],
                    s, 0.0,
                )
                pygame.draw.polygon(surf, armor_hull, blade)
                pygame.draw.polygon(surf, GOLD if boss.phase >= 2 else color, blade, 2)
                nacelle = ship_xform(
                    cx, cy, ca, sa,
                    [(-4, 38 * sgn), (-38, 48 * sgn), (-50, 34 * sgn), (-20, 28 * sgn)],
                    s, 0.0,
                )
                pygame.draw.polygon(surf, (42, 22, 12), nacelle)
                pygame.draw.polygon(surf, color, nacelle, 2)

        else:
            # Титан «СИНГУЛЯРНОСТЬ»: многосегментный грави-корабль с вращающимся гравитационным кольцом
            ring_r = int(boss.radius * 1.12)
            for i in range(6):
                a0 = now_t * 0.9 + i * TAU / 6
                p0 = center + from_angle(a0, ring_r)
                p1 = center + from_angle(a0 + 0.52, ring_r)
                pygame.draw.line(surf, color, p0, p1, 4)
            body = ship_xform(
                cx, cy, ca, sa,
                [(56, 0), (36, 26), (12, 48), (-28, 52), (-52, 26), (-44, 0), (-52, -26), (-28, -52), (12, -48), (36, -26)],
                s, 0.0,
            )
            pygame.draw.polygon(surf, dark_hull, body)
            neon_poly(surf, color, body, 2)
            for sgn in (-1.0, 1.0):
                fin = ship_xform(cx, cy, ca, sa, [(44, 18 * sgn), (64, 34 * sgn), (18, 38 * sgn)], s, 0.0)
                pygame.draw.polygon(surf, armor_hull, fin)
                pygame.draw.polygon(surf, VIOLET, fin, 2)

        # Реакторный отсек и физически раздвигающиеся бронестворки (door_open 0..1)
        core_col = GREEN if boss.recovery > 0 else color
        core_r = int(20 * s)
        pygame.draw.circle(surf, scale_color(core_col, 0.42), center, core_r)
        pygame.draw.circle(surf, core_col, center, core_r, 3)
        glow(surf, center, core_col, 32 if boss.recovery > 0 else 24, 0.9 if boss.recovery > 0 else 0.65)
        if boss.recovery > 0:
            pygame.draw.circle(surf, WHITE, center, int(9 * s))

        # Раздвигающиеся створки брони поверх реактора
        door_shift = 15.5 * boss.door_open
        for sgn in (-1.0, 1.0):
            door = ship_xform(
                cx, cy, ca, sa,
                [
                    (19, (2.0 + door_shift) * sgn),
                    (19, (21.0 + door_shift) * sgn),
                    (-19, (21.0 + door_shift) * sgn),
                    (-19, (2.0 + door_shift) * sgn),
                ],
                s, 0.0,
            )
            pygame.draw.polygon(surf, (26, 32, 48), door)
            pygame.draw.polygon(surf, scale_color(color, 0.85), door, 2)

        if boss.shield > 1:
            sh_k = clamp(boss.shield / max(1.0, boss.max_shield), 0.25, 1.0)
            hex_b = [center + from_angle(now_t * 0.4 + i * TAU / 8, boss.radius + 16) for i in range(8)]
            pygame.draw.polygon(surf, scale_color(CYAN, sh_k), hex_b, 3)

        if boss.phase_flash > 0:
            pygame.draw.circle(surf, WHITE, center, boss.radius + 32, 3)
        if boss.recovery > 0:
            self.text("ЯДРО ОТКРЫТО  +30%", 21, GREEN, center + V(0, -boss.radius - 38), bold=True)

    def draw_enemy(self, enemy, cam):
        if enemy.dead:
            return
        if isinstance(enemy, Boss):
            self.draw_boss(enemy, cam)
            return
        surf = self.canvas
        center = enemy.pos - cam
        cx, cy = center.x, center.y

        # Телеграф луча снайпера и мини-босса
        if enemy.kind in ("sniper", "miniboss") and enemy.aim_time > 0:
            start = enemy.pos + from_angle(enemy.aim_angle, enemy.radius)
            end, _ = self.world.beam_end(start, enemy.aim_angle)
            locked = enemy.aim_time <= AIM_LOCK
            if locked:
                flicker = 1.0 if int(enemy.aim_time * 30) % 2 else 0.55
                neon_line(surf, scale_color(RED, flicker), start - cam, end - cam, 3)
            else:
                k = 1 - enemy.aim_time / (AIM_DURATION * self.world.diff["warning"])
                pygame.draw.line(surf, scale_color(MAGENTA, 0.3 + 0.55 * k), start - cam, end - cam, 2)

        if not (-130 < cx < W + 130 and -130 < cy < H + 130):
            return
        if enemy.warp > 0:
            k = max(0.0, enemy.warp / 1.05)
            radius = int(enemy.radius + 60 * k)
            pygame.draw.circle(surf, scale_color(enemy.color, 1 - k * 0.7), center, radius, 2)
            glow(surf, center, enemy.color, enemy.radius * 2.2, 1 - k)
            return

        color = WHITE if enemy.flash > 0 else enemy.color
        dark = (18, 22, 34) if enemy.flash <= 0 else scale_color(WHITE, 0.65)
        plate = scale_color(enemy.color, 0.28) if enemy.flash <= 0 else WHITE
        a, r = enemy.angle, enemy.radius
        ca, sa = math.cos(a), math.sin(a)
        s = r / 20.0
        now_t = self.world.time if self.world is not None else self.menu_time
        flicker = 0.85 + 0.22 * math.sin(now_t * 34.0 + id(enemy) % 7)

        # Аура подавления у Suppressor
        if enemy.kind == "suppressor":
            pygame.draw.circle(surf, scale_color(VIOLET, 0.16), center, SUPPRESS_RADIUS, 1)

        # Золотая/цветная аура элитного врага
        if enemy.elite:
            mod_col = ELITE_MODS[enemy.elite_mod][1]
            pulse = 0.6 + 0.4 * math.sin(now_t * 7)
            pygame.draw.circle(surf, scale_color(GOLD, pulse), center, r + 10, 2)
            glow(surf, center, mod_col, r * 2.4, 0.42)

        glow(surf, center, enemy.color, r * 2.0, 0.36)

        if enemy.kind == "interceptor":
            # Хищный узкий истребитель с обратной стреловидностью крыльев и двойным хвостом
            for ny in (-5.5, 5.5):
                draw_thruster_plume(surf, cx, cy, ca, sa, -16, ny, s, 0.0, 12 * flicker, 2.8, ORANGE, YELLOW)
            wings = ship_xform(
                cx, cy, ca, sa,
                [(6, 0), (14, 19), (6, 21), (-9, 10), (-19, 12), (-14, 4), (-14, -4), (-19, -12), (-9, -10), (6, -21), (14, -19)],
                s, 0.0,
            )
            pygame.draw.polygon(surf, dark, wings)
            pygame.draw.polygon(surf, color, wings, 2)
            hull = ship_xform(cx, cy, ca, sa, [(26, 0), (8, 5.5), (-14, 6), (-18, 0), (-14, -6), (8, -5.5)], s, 0.0)
            pygame.draw.polygon(surf, plate, hull)
            neon_poly(surf, color, hull, 1)
            cockpit = ship_xform(cx, cy, ca, sa, [(13, 0), (4, 2.8), (-4, 0), (4, -2.8)], s, 0.0)
            pygame.draw.polygon(surf, WHITE if enemy.flash > 0 else YELLOW, cockpit)

        elif enemy.kind == "sniper":
            # Рельсотронщик «Камертон»: две длинные передние рельсы + сужающаяся плазменная дуга при прицеливании
            draw_thruster_plume(surf, cx, cy, ca, sa, -18, 0, s, 0.0, 14 * flicker, 4.0, MAGENTA, WHITE)
            body = ship_xform(
                cx, cy, ca, sa,
                [(8, 8), (-4, 16), (-18, 13), (-16, 5), (-20, 0), (-16, -5), (-18, -13), (-4, -16), (8, -8)],
                s, 0.0,
            )
            pygame.draw.polygon(surf, dark, body)
            pygame.draw.polygon(surf, color, body, 2)
            for sgn in (-1.0, 1.0):
                rail = ship_xform(
                    cx, cy, ca, sa,
                    [(32, 4.2 * sgn), (32, 8.2 * sgn), (-4, 9.5 * sgn), (-2, 4.2 * sgn)],
                    s, 0.0,
                )
                pygame.draw.polygon(surf, plate, rail)
                pygame.draw.polygon(surf, color, rail, 2)
            core_pt = ship_pt(cx, cy, ca, sa, 4, 0, s, 0.0)
            pygame.draw.circle(surf, color, core_pt, max(3, int(4 * s)))
            if enemy.aim_time > 0:
                aim_k = clamp(1.0 - enemy.aim_time / max(0.1, AIM_DURATION * self.world.diff["warning"]), 0.0, 1.0)
                gap = max(1.0, (4.2 * (1.0 - aim_k * 0.72)))
                p_top = ship_pt(cx, cy, ca, sa, 26, -gap, s, 0.0)
                p_bot = ship_pt(cx, cy, ca, sa, 26, gap, s, 0.0)
                p_tip = ship_pt(cx, cy, ca, sa, 34, 0, s, 0.0)
                arc_col = RED if enemy.aim_time <= AIM_LOCK else MAGENTA
                pygame.draw.line(surf, arc_col, p_top, p_bot, 3)
                glow(surf, p_tip, arc_col, int(14 + 14 * aim_k), 0.6 + 0.4 * aim_k)

        elif enemy.kind == "shielder":
            # Крейсер-щитоносец: широкий бронированный катамаран с боковыми излучателями и 5-секционной дугой щита
            for ny in (-11, 11):
                draw_thruster_plume(surf, cx, cy, ca, sa, -18, ny, s, 0.0, 13 * flicker, 3.8, BLUE, CYAN)
            bridge = ship_xform(
                cx, cy, ca, sa,
                [(10, 12), (-12, 12), (-16, 6), (-16, -6), (-12, -12), (10, -12)],
                s, 0.0,
            )
            pygame.draw.polygon(surf, dark, bridge)
            pygame.draw.polygon(surf, color, bridge, 2)
            for sgn in (-1.0, 1.0):
                hull_p = ship_xform(
                    cx, cy, ca, sa,
                    [(20, 11 * sgn), (16, 20 * sgn), (-16, 19 * sgn), (-19, 9 * sgn)],
                    s, 0.0,
                )
                pygame.draw.polygon(surf, plate, hull_p)
                neon_poly(surf, color, hull_p, 1)
            # 5-секционная дуга переднего энергощита
            seg_n = 5
            arc_r = r + 13
            for i in range(seg_n):
                a0 = a - SHIELD_ARC + (SHIELD_ARC * 2.0) * (i / seg_n) + 0.04
                a1 = a - SHIELD_ARC + (SHIELD_ARC * 2.0) * ((i + 1) / seg_n) - 0.04
                am = (a0 + a1) * 0.5
                pts_seg = [center + from_angle(a0, arc_r), center + from_angle(am, arc_r + 2), center + from_angle(a1, arc_r)]
                pygame.draw.lines(surf, (24, 88, 125), False, pts_seg, 9)
                pygame.draw.lines(surf, CYAN, False, pts_seg, 3)

        elif enemy.kind == "kamikaze":
            # Дрон-перехватчик: ракета с X-стабилизаторами, хвостовой турбиной и пульсирующей боеголовкой
            draw_thruster_plume(surf, cx, cy, ca, sa, -16, 0, s, 0.0, (16 + 10 * (1 if enemy.charge > 0 else 0)) * flicker, 4.2, ORANGE, YELLOW)
            fins = ship_xform(
                cx, cy, ca, sa,
                [(2, 5), (-8, 19), (-16, 15), (-11, 5), (-11, -5), (-16, -15), (-8, -19), (2, -5)],
                s, 0.0,
            )
            pygame.draw.polygon(surf, dark, fins)
            pygame.draw.polygon(surf, color, fins, 2)
            body = ship_xform(cx, cy, ca, sa, [(26, 0), (10, 6), (-14, 5), (-17, 0), (-14, -5), (10, -6)], s, 0.0)
            pygame.draw.polygon(surf, plate, body)
            neon_poly(surf, color, body, 1)
            pulse = 0.5 + 0.5 * math.sin(now_t * (22.0 if enemy.charge > 0 else 10.0))
            wh_pt = ship_pt(cx, cy, ca, sa, 16, 0, s, 0.0)
            pygame.draw.circle(surf, mix_color(ORANGE, WHITE, pulse), wh_pt, max(3, int(4.2 * s)))
            if enemy.charge > 0:
                glow(surf, center - from_angle(a, r), ORANGE, r * 2.5, 0.65 + 0.35 * pulse)
                pygame.draw.circle(surf, scale_color(RED, 0.5 + 0.5 * pulse), center, int(r + 6), 2)

        elif enemy.kind == "gunship":
            # Тяжёлый бомбардировщик: массивный угловатый корпус, тройные сопла и две вращающиеся турели
            for ny in (-11, 0, 11):
                draw_thruster_plume(surf, cx, cy, ca, sa, -19, ny, s, 0.0, 14 * flicker, 3.6, ORANGE, YELLOW)
            wings = ship_xform(
                cx, cy, ca, sa,
                [(16, 10), (10, 22), (-14, 23), (-20, 14), (-20, -14), (-14, -23), (10, -22), (16, -10)],
                s, 0.0,
            )
            pygame.draw.polygon(surf, dark, wings)
            pygame.draw.polygon(surf, color, wings, 2)
            hull = ship_xform(
                cx, cy, ca, sa,
                [(24, 7), (16, 13), (-16, 13), (-21, 7), (-21, -7), (-16, -13), (16, -13), (24, -7)],
                s, 0.0,
            )
            pygame.draw.polygon(surf, plate, hull)
            neon_poly(surf, color, hull, 1)
            # Две вращающиеся турели, наводящиеся на игрока
            to_p = (self.world.player.pos - enemy.pos) if self.world is not None else from_angle(enemy.angle, 100)
            t_ang = math.atan2(to_p.y, to_p.x)
            t_dir = from_angle(t_ang, 11 * s)
            for sgn in (-1.0, 1.0):
                tp = V(ship_pt(cx, cy, ca, sa, 3, 14.5 * sgn, s, 0.0))
                pygame.draw.circle(surf, (24, 30, 44), tp, max(4, int(5.2 * s)))
                pygame.draw.circle(surf, color, tp, max(4, int(5.2 * s)), 2)
                pygame.draw.line(surf, WHITE if enemy.flash > 0 else YELLOW, tp, tp + t_dir, 2)

        elif enemy.kind == "suppressor":
            # Техно-фрегат с вращающимся кольцевым генератором вокруг фюзеляжа
            draw_thruster_plume(surf, cx, cy, ca, sa, -18, 0, s, 0.0, 12 * flicker, 3.5, VIOLET, CYAN)
            hull = ship_xform(
                cx, cy, ca, sa,
                [(24, 5), (12, 9), (-16, 11), (-20, 0), (-16, -11), (12, -9), (24, -5), (16, 0)],
                s, 0.0,
            )
            pygame.draw.polygon(surf, dark, hull)
            neon_poly(surf, color, hull, 1)
            # Вращающийся кольцевой генератор
            ring_r = r * 0.96
            for i in range(4):
                ra0 = now_t * 2.4 + i * TAU / 4
                p0 = center + from_angle(ra0, ring_r)
                p1 = center + from_angle(ra0 + 0.95, ring_r)
                pygame.draw.line(surf, VIOLET if enemy.flash <= 0 else WHITE, p0, p1, 3)
                pygame.draw.circle(surf, CYAN, p0, 3)
            pygame.draw.circle(surf, VIOLET, center, max(4, int(5 * s)))
            pygame.draw.circle(surf, WHITE, center, max(2, int(2.5 * s)))

        else:
            # Мини-босс: тяжёлый корвет-дредноут с наплечными бронеблоками, жвалами и 4 соплами
            for ny in (-13, -5, 5, 13):
                draw_thruster_plume(surf, cx, cy, ca, sa, -20, ny, s, 0.0, 16 * flicker, 3.8, GOLD, WHITE)
            chassis = ship_xform(
                cx, cy, ca, sa,
                [(26, 8), (18, 22), (-14, 24), (-22, 14), (-22, -14), (-14, -24), (18, -22), (26, -8)],
                s, 0.0,
            )
            pygame.draw.polygon(surf, dark, chassis)
            neon_poly(surf, color, chassis, 2)
            for sgn in (-1.0, 1.0):
                pauldron = ship_xform(
                    cx, cy, ca, sa,
                    [(22, 10 * sgn), (14, 20 * sgn), (-12, 19 * sgn), (-6, 10 * sgn)],
                    s, 0.0,
                )
                pygame.draw.polygon(surf, plate, pauldron)
                pygame.draw.polygon(surf, GOLD, pauldron, 2)
            pygame.draw.circle(surf, color, center, max(5, int(6.5 * s)))
            pygame.draw.circle(surf, WHITE, center, max(2, int(3.0 * s)))

        # Метка уязвимости от Дрона ПРО (+30% урона от пращи) и искры ЭМИ
        if getattr(enemy, "vuln_mark", 0.0) > 0:
            vr = int(r + 12)
            pygame.draw.circle(surf, GOLD, center, vr, 2)
            for mi in range(4):
                ma = now_t * 2.2 + mi * math.pi / 2
                pygame.draw.line(surf, GOLD, center + from_angle(ma, vr - 4), center + from_angle(ma, vr + 5), 2)
        if getattr(enemy, "emp_disabled", 0.0) > 0:
            pygame.draw.circle(surf, scale_color(CYAN, 0.5 + 0.5 * math.sin(now_t * 24)), center, int(r + 8), 2)

        # Кольцо собственного энергощита врага
        if enemy.shield > 1:
            sh_k = clamp(enemy.shield / max(1.0, enemy.max_shield), 0.25, 1.0)
            pygame.draw.circle(surf, scale_color(CYAN, sh_k * 0.8), center, r + 5, 2)

        # Две тонкие полоски над врагом (голубой щит + красный HP) + деления и иконка брони
        if enemy.hp < enemy.max_hp or enemy.shield < enemy.max_shield or enemy.elite or enemy.kind == "miniboss" or enemy.armor > 0:
            width = max(40, int(r * 2.2))
            bx = int(cx - width / 2)
            by = int(cy - r - 22)
            # Красная полоса корпуса
            surf.fill((42, 14, 20), (bx, by, width, 5))
            surf.fill(RED, (bx, by, max(0, int(width * clamp(enemy.hp / enemy.max_hp, 0, 1))), 5))
            # Деления брони на полосе HP + иконка щита брони слева
            if enemy.armor > 0.01:
                notches = 2 if enemy.armor < 0.25 else (3 if enemy.armor < 0.40 else 4)
                for ni in range(1, notches):
                    nx = bx + int(width * ni / notches)
                    pygame.draw.line(surf, (15, 18, 28), (nx, by), (nx, by + 5), 1)
                draw_armor_icon(surf, bx - 9, by + 1)
            # Голубая полоса щита над HP
            if enemy.max_shield > 0:
                surf.fill((14, 30, 52), (bx, by - 6, width, 4))
                surf.fill(CYAN, (bx, by - 6, max(0, int(width * clamp(enemy.shield / enemy.max_shield, 0, 1))), 4))
            if enemy.elite:
                self.text(ELITE_MODS[enemy.elite_mod][0], 13, GOLD, (cx, by - 14), bold=True)

    # ---------- HUD (Full HD 1920x1080)