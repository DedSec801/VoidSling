# -*- coding: utf-8 -*-
"""Точка входа VOID SLING: класс Game, окно Pygame, цикл 165 Гц, автообновление и переключение состояний."""

from collections import OrderedDict
import math
import random
import sys
import time

import pygame

from audio import MusicEngine, Sound
from config import (
    APP_VERSION,
    BG,
    CYAN,
    DEFAULT_BIOME_KEY,
    DEFAULT_DIFFICULTY,
    H,
    PURPLE,
    SC_CHOICE,
    SC_DOWN,
    SC_E,
    SC_ENTER,
    SC_ESC,
    SC_F3,
    SC_F11,
    SC_LEFT,
    SC_MAP,
    SC_Q,
    SC_RIGHT,
    SC_SHIFT,
    SC_SPACE,
    SC_UP,
    SECTOR_BIOME_ORDER,
    V,
    W,
    WORLD_H,
    WORLD_W,
)
from renderer import WorldRendererMixin, clear_map_render_caches, normalize_color
from storage import ACTIVE_SETTINGS, load_record, save_record
from ui import MenuDiorama, UIMixin
from updater import UpdateManager
from utils import clamp
from world import World


class Game(WorldRendererMixin, UIMixin):
    def __init__(self):
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.user32.SetProcessDPIAware()
            except (AttributeError, OSError):
                pass
        pygame.mixer.pre_init(Sound.RATE, -16, 1, 512)
        pygame.init()
        pygame.display.set_caption("VOID SLING %s — Hardcore Full HD Edition" % APP_VERSION)
        info = pygame.display.Info()
        if info.current_w > 0 and info.current_h > 0:
            fit = min(1.0, info.current_w * 0.94 / W, info.current_h * 0.90 / H)
            self.window_size = (max(960, int(W * fit)), max(540, int(H * fit)))
        else:
            self.window_size = (1280, 720)
        self.settings = ACTIVE_SETTINGS
        self.fullscreen = bool(self.settings.get("fullscreen"))
        self.vsync = bool(self.settings.get("vsync"))
        self.window = self._create_display()
        self.canvas = pygame.Surface((W, H)).convert()
        self._scale_buf = None
        self._scale_buf_size = (0, 0)
        self.set_icon()
        self.clock = pygame.time.Clock()
        self.fonts = {}
        self.text_cache = OrderedDict()
        self.sound = Sound(self.settings)
        self.music = MusicEngine(self.settings)
        self.updater = UpdateManager()
        self.record = load_record()
        self.new_record = False
        self.difficulty = DEFAULT_DIFFICULTY
        self.state = "menu"
        self.settings_return_state = "menu"
        self.settings_tab = "graphics"
        self.codex_tab = "enemies"
        self.dragging_slider = None
        self.frame_ms = 6.06
        self.transition_alpha = 0.0
        self.menu_hover_anim = {}
        self.world = None
        self.camera = V(WORLD_W / 2 - W / 2, WORLD_H / 2 - H / 2)
        self.keys = set()
        self.lmb = False
        self.mouse = V(W / 2, H / 2)
        self.hovered_id = None
        self.choices = []
        self.show_big_map = False
        self.state_time = 0.0
        self.menu_time = 0.0
        self.running = True

        self.last_biome_key = None
        self.active_biome_key = DEFAULT_BIOME_KEY
        self._bg_seed = 11
        self._bg_prop_kind = "ringed_giant"
        self._nebula_layer = None
        self._prop_surface = None
        self._prop_pos = V(W * 0.74, H * 0.28)
        self._vignette_surf = None
        self.stars = []
        self.nebulae = []
        self.dust = []
        self.rebuild_space_background(biome_key=self.active_biome_key, map_seed=self._bg_seed, prop_kind=self._bg_prop_kind)
        self.diorama = MenuDiorama()
        self.codex_previews = self._build_codex_previews()
        self.dim = pygame.Surface((W, H)).convert()
        self.dim.fill((3, 5, 14))
        self.fade_surf = pygame.Surface((W, H)).convert()
        self.fade_surf.fill((3, 5, 14))

    def set_icon(self):
        icon = pygame.Surface((32, 32))
        icon.fill(BG)
        pygame.draw.circle(icon, PURPLE, (22, 10), 7, 2)
        pygame.draw.polygon(icon, CYAN, [(18, 18), (4, 28), (10, 20), (4, 12)], 2)
        pygame.display.set_icon(icon)

    # ---------- шрифты и LRU-кэш текста без фризов
    def font(self, size, bold=False):
        key = (size, bold)
        if key not in self.fonts:
            try:
                self.fonts[key] = pygame.font.SysFont("segoeui,arial,dejavusans", size, bold=bold)
            except (OSError, pygame.error):
                self.fonts[key] = pygame.font.Font(None, int(size * 1.25))
        return self.fonts[key]

    def text(self, string, size, color, pos, anchor="center", bold=False, alpha=255):
        norm_col = normalize_color(color)[:3]
        key = (string, size, norm_col, bold)
        image = self.text_cache.get(key)
        if image is None:
            image = self.font(size, bold).render(string, True, norm_col)
            self.text_cache[key] = image
            if len(self.text_cache) > 900:
                self.text_cache.popitem(last=False)
        else:
            self.text_cache.move_to_end(key)
        rect = image.get_rect()
        setattr(rect, anchor, (int(pos[0]), int(pos[1])))
        if alpha < 255:
            image.set_alpha(clamp(int(alpha), 0, 255))
            self.canvas.blit(image, rect)
            image.set_alpha(255)
        else:
            self.canvas.blit(image, rect)

    # ---------- масштабирование Full HD
    def viewport(self):
        ww, wh = self.window.get_size()
        scale = min(ww / W, wh / H)
        size = (max(1, int(W * scale)), max(1, int(H * scale)))
        return (ww - size[0]) // 2, (wh - size[1]) // 2, size

    def to_canvas(self, pos):
        ox, oy, size = self.viewport()
        return V((pos[0] - ox) * W / size[0], (pos[1] - oy) * H / size[1])

    def _create_display(self):
        flags = pygame.FULLSCREEN if self.fullscreen else pygame.RESIZABLE
        size = (0, 0) if self.fullscreen else self.window_size
        vs = 1 if self.vsync else 0
        try:
            return pygame.display.set_mode(size, flags, vsync=vs)
        except (TypeError, pygame.error):
            return pygame.display.set_mode(size, flags)

    def apply_display_settings(self):
        self.fullscreen = bool(self.settings.get("fullscreen"))
        self.vsync = bool(self.settings.get("vsync"))
        self.window = self._create_display()
        self._scale_buf = None
        self._scale_buf_size = (0, 0)

    def toggle_fullscreen(self):
        self.settings.set("fullscreen", not self.fullscreen)
        self.apply_display_settings()

    def init_audio_with_loading(self):
        if self.music.ready:
            return
        for pct, msg in self.music.build_generator():
            try:
                pygame.event.pump()
            except AttributeError:
                pass
            self.draw_loading_screen(pct, msg)

    def save_before_update(self):
        """Обязательно сохраняет настройки и рекорд перед применением обновления и перезапуском."""
        try:
            self.settings.save()
        except OSError:
            pass
        try:
            self.update_record()
            save_record(self.record)
        except OSError:
            pass

    def set_state(self, state):
        if state != self.state:
            self.transition_alpha = 235.0
            self.keys.clear()
            self.dragging_slider = None
        self.state = state
        self.state_time = 0.0
        self.lmb = False
        self.hovered_id = None
        self.sound.hum(False)

    def start_game(self):
        pool = [k for k in SECTOR_BIOME_ORDER if k != self.last_biome_key]
        biome_key = random.choice(pool) if pool else DEFAULT_BIOME_KEY
        self.last_biome_key = biome_key
        self.active_biome_key = biome_key
        map_seed = random.randint(100000, 999999999)
        self.world = World(self.sound, self.difficulty, map_seed=map_seed, biome_key=biome_key)
        clear_map_render_caches()
        self.rebuild_space_background(
            biome_key=biome_key,
            map_seed=map_seed,
            prop_kind=self.world.bg_prop_kind,
        )
        self.new_record = False
        self.show_big_map = False
        self.camera = self.world.player.pos - V(W / 2, H / 2)
        self.set_state("play")

    def update_record(self):
        if self.world and self.world.score > self.record["score"]:
            self.record = {"score": self.world.score, "wave": self.world.wave}
            self.new_record = True
            save_record(self.record)

    def pause(self):
        if self.state == "play" and self.world is not None and not self.world.game_over:
            self.world.release(throw=False)
            self.set_state("pause")

    def do_action(self, action):
        self.sound.play("grab")
        if action == "play":
            self.start_game()
        elif action == "resume":
            self.set_state("play")
        elif action == "settings":
            self.settings_return_state = self.state if self.state in ("menu", "pause") else "menu"
            self.dragging_slider = None
            self.set_state("settings")
        elif action == "codex":
            self.set_state("codex")
        elif action == "menu":
            self.update_record()
            self.world = None
            self.set_state("menu")
        elif action == "quit":
            self.running = False

    def proceed_next_wave(self):
        if self.world is None:
            self.set_state("menu")
            return
        self.world.next_wave()
        self.set_state("play")

    def choose_upgrade(self, index):
        if self.world is None or self.state_time < 0.30 or not 0 <= index < len(self.choices):
            return
        self.world.apply_upgrade(self.choices[index], free=True)
        self.proceed_next_wave()

    def move_vector(self):
        def held(codes):
            return any(c in self.keys for c in codes)

        return V(held(SC_RIGHT) - held(SC_LEFT), held(SC_DOWN) - held(SC_UP))

    # ---------- обработка событий
    def handle_event(self, event):
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.VIDEORESIZE and not self.fullscreen:
            if event.w >= 120 and event.h >= 120:
                self.window_size = (max(640, event.w), max(360, event.h))
                self.window = self._create_display()
                self._scale_buf = None
                self._scale_buf_size = (0, 0)
        elif event.type == pygame.KEYDOWN:
            code = event.scancode
            self.keys.add(code)
            if code == SC_F11:
                self.toggle_fullscreen()
            elif code == SC_F3 or event.key == pygame.K_F3:
                self.settings.set("show_fps", not self.settings.get("show_fps"))
            elif code == SC_ESC:
                if self.state == "settings":
                    self.dragging_slider = None
                    self.set_state(self.settings_return_state)
                elif self.state == "codex":
                    self.set_state("menu")
                elif self.state == "play":
                    self.pause()
                elif self.state == "pause":
                    self.set_state("play")
                elif self.state == "gameover":
                    self.do_action("menu")
            elif code == SC_SPACE and self.state == "play":
                self.world.use_skill("space", self.move_vector())
            elif (code in SC_SHIFT or code == SC_E) and self.state == "play":
                self.world.use_skill("defense", self.move_vector())
            elif code == SC_Q and self.state == "play":
                self.world.use_skill("special", self.move_vector())
            elif code == SC_MAP and self.state == "play":
                self.show_big_map = not self.show_big_map
            elif self.state in ("upgrade", "boss_reward") and code in SC_CHOICE:
                self.choose_upgrade(SC_CHOICE[code])
            elif code in SC_ENTER or code == SC_SPACE:
                if (self.state == "upgrade" or (self.state == "boss_reward" and not self.choices)) and self.state_time > 0.45:
                    self.proceed_next_wave()
                elif self.state == "menu" or (self.state == "gameover" and self.state_time > 0.7):
                    self.do_action("play")
                elif self.state == "pause":
                    self.do_action("resume")
            elif code == SC_Q and self.state == "menu":
                self.running = False
        elif event.type == pygame.KEYUP:
            self.keys.discard(event.scancode)
        elif event.type == pygame.MOUSEMOTION:
            self.mouse = self.to_canvas(event.pos)
            if self.state == "settings" and self.dragging_slider is not None:
                s_item, s_rect = self.dragging_slider
                self._update_slider_from_mouse(s_item, s_rect, self.mouse.x, play_test=False)
        elif event.type == pygame.MOUSEBUTTONDOWN:
            self.mouse = self.to_canvas(event.pos)
            if event.button == 1:
                if self.state == "settings":
                    self.handle_settings_click(self.mouse)
                    return
                if self.state == "codex":
                    _panel, tab_rects, back_rect = self.codex_layout()
                    for tid, _lbl, tr in tab_rects:
                        if tr.collidepoint(self.mouse):
                            self.codex_tab = tid
                            self.sound.play("grab")
                            return
                    if back_rect.collidepoint(self.mouse):
                        self.sound.play("grab")
                        self.set_state("menu")
                    return
                if self.state == "play":
                    self.lmb = True
                elif self.state == "menu":
                    for key, rect in self.diff_pills():
                        if rect.collidepoint(self.mouse):
                            self.difficulty = key
                            self.sound.play("grab")
                            return
                    for action, _label, rect in self.menu_buttons():
                        if rect.collidepoint(self.mouse):
                            self.do_action(action)
                            return
                elif self.state == "boss_reward":
                    for i, rect in enumerate(self.card_rects()):
                        if rect.collidepoint(self.mouse):
                            self.choose_upgrade(i)
                            return
                    if not self.choices and self.skip_wave_rect().collidepoint(self.mouse) and self.state_time > 0.4:
                        self.proceed_next_wave()
                elif self.state == "upgrade":
                    for i, rect in enumerate(self.card_rects()):
                        if rect.collidepoint(self.mouse):
                            self.choose_upgrade(i)
                            return
                    for sk_key, sk_rect in self.shop_skill_pills():
                        if sk_rect.collidepoint(self.mouse):
                            self.world.equip_skill(sk_key)
                            self.sound.play("grab")
                            return
                    skip_rect = self.skip_wave_rect()
                    if skip_rect.collidepoint(self.mouse) and self.state_time > 0.4:
                        self.proceed_next_wave()
                elif self.state != "gameover" or self.state_time > 0.7:
                    for action, _label, rect in self.menu_buttons():
                        if rect.collidepoint(self.mouse):
                            self.do_action(action)
                            return
            elif event.button == 3 and self.state == "play":
                self.world.dash(self.move_vector())
        elif event.type == pygame.MOUSEBUTTONUP:
            if event.button == 1:
                self.lmb = False
                if self.dragging_slider is not None:
                    s_item, _s_rect = self.dragging_slider
                    self.dragging_slider = None
                    if s_item.get("test"):
                        self.sound.play_test(s_item["test"])
        elif event.type == getattr(pygame, "WINDOWFOCUSLOST", -1):
            self.keys.clear()
            self.lmb = False
            self.dragging_slider = None
            self.pause()

    # ---------- обновление (100% независимость от FPS)
    def update(self, dt):
        self.state_time += dt
        self.menu_time += dt
        if self.transition_alpha > 0.0:
            self.transition_alpha = max(0.0, self.transition_alpha - (235.0 / 0.20) * dt)
        if self.state in ("menu", "codex") or (self.state == "settings" and self.settings_return_state == "menu"):
            self.diorama.update(dt)
            if self.state == "menu":
                hv_k = 1.0 - math.exp(-14.0 * dt)
                for action, _lbl, rect in self.menu_buttons():
                    hv = rect.collidepoint(self.mouse)
                    cur = self.menu_hover_anim.get(action, 0.0)
                    target = 1.0 if hv else 0.0
                    self.menu_hover_anim[action] = cur + (target - cur) * hv_k
        elif self.state == "play":
            world = self.world
            # Адаптивный substep: при 144/165 Гц (dt <= 1/120) — 1 шаг без лишних вычислений; при 60 Гц — 2 шага
            steps = 2 if dt > (1.0 / 120.0) else 1
            sub_dt = dt / steps
            for _ in range(steps):
                world.update(sub_dt, self.move_vector(), self.mouse + self.camera, self.lmb)
            self.update_camera(dt)
            self.sound.hum(world.beam_on)
            if world.game_over:
                self.update_record()
                self.set_state("gameover")
            elif world.wave_cleared:
                world.release(throw=False)
                world.apply_wave_recovery()
                if world.boss_defeated:
                    self.choices = world.roll_boss_relics()
                    self.set_state("boss_reward")
                else:
                    self.choices = world.roll_upgrades()
                    self.set_state("upgrade")
        elif self.state == "gameover" and self.world is not None:
            self.world.update(dt, V(0, 0), self.world.player.pos, False)

        # Адаптивный саундтрек: переходы Menu / Combat / Boss + приглушение до 40% на паузе/в ангаре
        in_boss = (
            self.world is not None
            and self.world.boss is not None
            and not self.world.boss.dead
            and self.state in ("play", "pause", "settings")
        )
        if self.state in ("menu", "codex") or (self.state == "settings" and self.settings_return_state == "menu"):
            desired_track = "menu"
            ducked = self.state == "settings"
        elif self.state in ("upgrade", "boss_reward"):
            desired_track = "menu"
            ducked = True
        elif in_boss:
            desired_track = "boss"
            ducked = self.state in ("pause", "settings")
        else:
            desired_track = "combat"
            ducked = self.state in ("pause", "settings", "gameover")
        self.music.update(dt, desired_track, ducked=ducked)

        # Безопасный выход для перезапуска после установки обновления
        if self.updater.restart_pending:
            self.running = False

    def update_camera(self, dt):
        if self.world is None:
            return
        p = self.world.player
        look = (self.mouse - V(W / 2, H / 2)) * 0.16 + p.vel * 0.14
        target = p.pos + look - V(W / 2, H / 2)
        self.camera += (target - self.camera) * (1.0 - math.exp(-6.5 * dt))
        self.camera.x = clamp(self.camera.x, -100, WORLD_W - W + 100)
        self.camera.y = clamp(self.camera.y, -100, WORLD_H - H + 100)

    # ---------- отрисовка
    def draw(self):
        if self.state == "menu":
            self.draw_menu()
        elif self.state == "codex":
            self.draw_codex()
        elif self.state == "settings":
            if self.settings_return_state == "pause" and self.world is not None:
                cam = self.draw_world()
                self.draw_hud(cam)
            else:
                self.draw_menu()
            self.draw_settings()
        elif self.world is None:
            self.draw_menu()
        else:
            cam = self.draw_world()
            if self.state == "play":
                self.draw_hud(cam)
                self.draw_minimap()
            elif self.state == "pause":
                self.draw_hud(cam)
                self.draw_pause()
            elif self.state in ("upgrade", "boss_reward"):
                self.draw_upgrade()
            elif self.state == "gameover":
                self.draw_gameover()

        # Плавный короткий fade-переход (0.20 с) при смене экранов
        if self.transition_alpha > 1.0:
            self.fade_surf.set_alpha(int(clamp(self.transition_alpha, 0, 255)))
            self.canvas.blit(self.fade_surf, (0, 0))

        self.draw_fps_overlay()
        self.draw_crosshair()

    def present(self):
        ww, wh = self.window.get_size()
        if ww <= 0 or wh <= 0:
            return
        ox, oy, size = self.viewport()
        if size == (W, H) and ox == 0 and oy == 0:
            self.window.blit(self.canvas, (0, 0))
        elif size == (W, H):
            self.window.fill((0, 0, 0))
            self.window.blit(self.canvas, (ox, oy))
        else:
            if ox > 0 or oy > 0:
                self.window.fill((0, 0, 0))
            if self._scale_buf is None or self._scale_buf_size != size:
                self._scale_buf = pygame.Surface(size).convert()
                self._scale_buf_size = size
            pygame.transform.scale(self.canvas, size, self._scale_buf)
            self.window.blit(self._scale_buf, (ox, oy))
        pygame.display.flip()

    def run(self):
        pygame.mouse.set_visible(False)
        self.init_audio_with_loading()
        # Фоновая автопроверка обновлений при запуске (не блокирует 165 FPS цикл)
        if self.settings.get("auto_check_updates"):
            self.updater.check_for_updates(force=False)

        last_t = time.perf_counter()
        while self.running:
            fps_cap = int(self.settings.get("fps_limit") or 0)
            if self.vsync or fps_cap <= 0:
                self.clock.tick(0)
            else:
                self.clock.tick_busy_loop(fps_cap)

            now_t = time.perf_counter()
            raw_dt = max(1e-6, now_t - last_t)
            last_t = now_t
            dt = min(raw_dt, 1.0 / 30.0)
            self.frame_ms += (raw_dt * 1000.0 - self.frame_ms) * (1.0 - math.exp(-10.0 * dt))

            for event in pygame.event.get():
                self.handle_event(event)
            self.update(dt)
            if not self.running:
                break
            self.draw()
            self.present()

        self.music.stop()
        self.settings.save()
        self.update_record()
        pygame.quit()


def main():
    Game().run()


if __name__ == "__main__":
    main()