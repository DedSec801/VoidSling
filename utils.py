# -*- coding: utf-8 -*-
"""Математика, векторные утилиты, цветовые операции и генератор траектории молний."""

import math
import random

from config import GRAVITY_MAX_ACC, TAU, V


def clamp(value, low, high):
    return max(low, min(high, value))


def ease_out_cubic(t):
    t = clamp(t, 0.0, 1.0)
    return 1.0 - (1.0 - t) ** 3


def lerp(a, b, t):
    return a + (b - a) * t


def scale_color(color, k):
    return (
        clamp(int(color[0] * k), 0, 255),
        clamp(int(color[1] * k), 0, 255),
        clamp(int(color[2] * k), 0, 255),
    )


def mix_color(a, b, t):
    t = clamp(t, 0.0, 1.0)
    return (
        int(a[0] + (b[0] - a[0]) * t),
        int(a[1] + (b[1] - a[1]) * t),
        int(a[2] + (b[2] - a[2]) * t),
    )


def from_angle(angle, length=1.0):
    return V(math.cos(angle) * length, math.sin(angle) * length)


def safe_norm(vec):
    length = vec.length()
    if length < 1e-6:
        return V(1, 0)
    return vec / length


def angle_diff(a, b):
    return (a - b + math.pi) % TAU - math.pi


def predict_aim(shooter_pos, target_pos, target_vel, proj_speed, max_lead=0.65):
    """Упреждающее прицеливание с учётом вектора скорости цели."""
    rel = target_pos - shooter_pos
    dist = rel.length()
    if proj_speed <= 1.0 or dist < 1.0:
        return V(target_pos)
    t = clamp(dist / proj_speed, 0.0, max_lead)
    est = target_pos + target_vel * t
    t2 = clamp((est - shooter_pos).length() / proj_speed, 0.0, max_lead)
    return target_pos + target_vel * t2


def segment_hit(a, b, center, radius):
    """Расстояние вдоль отрезка AB до окружности или None."""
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
    dir_len_sq = direction.length_squared()
    if dir_len_sq < 1e-12:
        return None
    if abs(dir_len_sq - 1.0) > 1e-3:
        direction = direction / math.sqrt(dir_len_sq)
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
    """Ускорение от сферического поля с мягким пределом в центре."""
    delta = center - pos
    dist_sq = delta.length_squared()
    if dist_sq < 1e-4:
        return V(0, 0)
    dist = math.sqrt(dist_sq)
    accel = strength / (dist_sq + 1100.0)
    return delta / dist * min(accel, GRAVITY_MAX_ACC)


def lightning_points(a, b, jitter=16):
    a, b = V(a), V(b)
    direction = safe_norm(b - a)
    normal = V(-direction.y, direction.x)
    count = max(3, int(a.distance_to(b) / 34))
    points = [a]
    for i in range(1, count):
        points.append(a.lerp(b, i / count) + normal * random.uniform(-jitter, jitter))
    points.append(b)
    return points
