# -*- coding: utf-8 -*-
"""Процедурный аудиодвижок: адаптивный саундтрек (MusicEngine) и синтезатор SFX (Sound)."""

import math
import random
from array import array

import pygame

from config import TAU
from utils import clamp


class _DefaultAudioSettings:
    """Резервные настройки по умолчанию, если audio используется автономно без storage.Settings."""

    _DEFAULTS = {
        "master_volume": 85,
        "music_volume": 70,
        "sfx_volume": 85,
        "ui_volume": 80,
        "music_muted": False,
        "sfx_muted": False,
        "ui_muted": False,
    }

    def get(self, key):
        return self._DEFAULTS.get(key)

    def effective_volume(self, channel):
        master = self._DEFAULTS["master_volume"] / 100.0
        if channel == "music":
            return 0.0 if self._DEFAULTS["music_muted"] else master * (self._DEFAULTS["music_volume"] / 100.0)
        if channel == "ui":
            return 0.0 if self._DEFAULTS["ui_muted"] else master * (self._DEFAULTS["ui_volume"] / 100.0)
        return 0.0 if self._DEFAULTS["sfx_muted"] else master * (self._DEFAULTS["sfx_volume"] / 100.0)


# ---------------------------------------------------------------- процедурный адаптивный саундтрек (MusicEngine)
class MusicEngine:
    """Адаптивный процедурный Dark Synthwave / Sci-Fi Electro движок на выделенном канале."""

    RATE = 22050
    TBL_SIZE = 2048
    TBL_MASK = 2047
    NOISE_SIZE = 8192
    NOISE_MASK = 8191

    def __init__(self, settings=None):
        self.settings = settings if settings is not None else _DefaultAudioSettings()
        self.channel = None
        self.tracks = {}
        self.current_track = None
        self.target_track = None
        self.fade_gain = 1.0
        self.duck_mult = 1.0
        self.rate = self.RATE
        self.channels = 1
        self.enabled = False
        self.ready = False
        self._sin_tbl = None
        self._saw_tbl = None
        self._sqr_tbl = None
        self._tri_tbl = None
        self._noise_tbl = None

        try:
            init_info = pygame.mixer.get_init()
            if init_info:
                self.rate, fmt, self.channels = init_info
                if abs(fmt) == 16:
                    self.channel = pygame.mixer.Channel(1)
                    self.enabled = True
        except (pygame.error, RuntimeError, AttributeError):
            self.enabled = False
            self.channel = None

    def _build_tables(self):
        n = self.TBL_SIZE
        sin = math.sin
        sin_t = [sin(TAU * i / n) for i in range(n)]
        # Band-limited saw (10 harmonics) and square (odd harmonics) for warm analog tone without aliasing
        saw_t = []
        sqr_t = []
        tri_t = []
        for i in range(n):
            ph = TAU * i / n
            sv = 0.0
            for h in range(1, 11):
                sv += (1.0 / h) * sin(ph * h)
            saw_t.append(sv * 0.62)
            qv = 0.0
            for h in (1, 3, 5, 7, 9):
                qv += (1.0 / h) * sin(ph * h)
            sqr_t.append(qv * 0.78)
            p = i / n
            tri_t.append(4.0 * p - 1.0 if p < 0.5 else 3.0 - 4.0 * p)
        rng = random.Random(1337)
        noise_t = [rng.uniform(-1.0, 1.0) for _ in range(self.NOISE_SIZE)]
        self._sin_tbl = sin_t
        self._saw_tbl = saw_t
        self._sqr_tbl = sqr_t
        self._tri_tbl = tri_t
        self._noise_tbl = noise_t

    @staticmethod
    def _midi_hz(note):
        return 440.0 * (2.0 ** ((note - 69) / 12.0))

    def _finalize_loop(self, buf):
        """Бесшовный микро-кроссфейд стыка + мягкий лимитер math.tanh -> pygame.mixer.Sound."""
        n = len(buf)
        xf = min(256, n // 16)
        for i in range(xf):
            k = i / xf
            buf[i] = buf[i] * k + buf[n - xf + i] * (1.0 - k)
        tanh = math.tanh
        ch = self.channels
        out = array("h")
        if ch == 1:
            for s in buf:
                out.append(int(tanh(s * 0.92) * 29500))
        else:
            for s in buf:
                v = int(tanh(s * 0.92) * 29500)
                for _ in range(ch):
                    out.append(v)
        return pygame.mixer.Sound(buffer=out.tobytes())

    def _synth_menu_chunk(self, buf, step_start, step_end, step_len):
        """Трек 1 — Меню и Ангар (~90 BPM, D minor): суб-бас, детюн-пэд, хрустальное арпеджио."""
        sin_t = self._sin_tbl
        saw_t = self._saw_tbl
        tri_t = self._tri_tbl
        mask = self.TBL_MASK
        tsize = self.TBL_SIZE
        inv_r = 1.0 / self.rate
        # 4 bars = 64 16th steps; chord per bar: Dm, Bb, C, Am
        roots = (38, 34, 36, 33)
        pads = ((50, 57, 62), (46, 53, 58), (48, 55, 60), (45, 52, 57))
        arp = (62, 0, 65, 0, 69, 0, 72, 0, 74, 0, 69, 0, 65, 0, 64, 0)

        for st in range(step_start, step_end):
            bar = st // 16
            in_bar = st % 16
            base_idx = st * step_len
            sub_hz = self._midi_hz(roots[bar])
            p0, p1, p2 = (self._midi_hz(m) for m in pads[bar])
            arp_m = arp[in_bar]
            arp_hz = self._midi_hz(arp_m + (0 if bar % 2 == 0 else -2)) if arp_m else 0.0
            sub_step = sub_hz * tsize * inv_r
            p0a = p0 * 0.996 * tsize * inv_r
            p0b = p0 * 1.004 * tsize * inv_r
            p1s = p1 * tsize * inv_r
            p2s = p2 * 1.003 * tsize * inv_r
            arp_s = arp_hz * tsize * inv_r
            inv_sl = 1.0 / step_len
            for i in range(step_len):
                g = base_idx + i
                # Slow LFO breathes across full 4-bar loop seamlessly
                lfo = 0.65 + 0.35 * sin_t[int(g * tsize / (64 * step_len)) & mask]
                sub = sin_t[int(g * sub_step) & mask] * 0.42
                pad = (
                    saw_t[int(g * p0a) & mask] * 0.16
                    + saw_t[int(g * p0b) & mask] * 0.16
                    + tri_t[int(g * p1s) & mask] * 0.15
                    + tri_t[int(g * p2s) & mask] * 0.12
                ) * lfo
                bell = 0.0
                if arp_hz > 0.0:
                    p = i * inv_sl
                    env = (1.0 - p) * (1.0 - p) * (min(1.0, p * 24.0))
                    bell = (sin_t[int(g * arp_s) & mask] * 0.20 + tri_t[int(g * arp_s * 2.0) & mask] * 0.08) * env
                buf[g] = sub + pad + bell

    def _synth_combat_chunk(self, buf, step_start, step_end, step_len):
        """Трек 2 — Бой (~124 BPM, A minor): 16-й бас, ударные (kick/snare/hat), напряжённая мелодия."""
        sin_t = self._sin_tbl
        saw_t = self._saw_tbl
        sqr_t = self._sqr_tbl
        noise_t = self._noise_tbl
        mask = self.TBL_MASK
        nmask = self.NOISE_MASK
        tsize = self.TBL_SIZE
        inv_r = 1.0 / self.rate
        inv_sl = 1.0 / step_len

        bass_bars = (33, 29, 31, 28)  # A1, F1, G1, E1
        lead_pat = (
            69, 0, 72, 71, 69, 0, 64, 0, 67, 0, 69, 0, 72, 71, 67, 0,
            65, 0, 69, 67, 65, 0, 60, 0, 64, 0, 67, 0, 71, 69, 64, 0,
        )

        for st in range(step_start, step_end):
            bar = st // 16
            in_bar = st % 16
            base_idx = st * step_len
            b_note = bass_bars[bar] + (12 if in_bar % 4 == 2 else 0)
            b_hz = self._midi_hz(b_note)
            b_step = b_hz * tsize * inv_r
            lead_m = lead_pat[st % 32]
            l_hz = self._midi_hz(lead_m) if lead_m else 0.0
            l_step = l_hz * tsize * inv_r

            has_kick = in_bar in (0, 4, 8, 12, 14)
            has_snare = in_bar in (4, 12)
            has_hat = (in_bar % 2 == 1) or (in_bar == 15)
            hat_open = in_bar in (7, 15)

            k_phase = 0.0
            for i in range(step_len):
                g = base_idx + i
                p = i * inv_sl
                # 16th-note driving synthwave bass
                b_env = (1.0 - p * 0.58) * min(1.0, p * 22.0)
                bass = (saw_t[int(g * b_step) & mask] * 0.34 + sin_t[int(g * b_step * 0.5) & mask] * 0.24) * b_env
                # Tension lead
                lead = 0.0
                if l_hz > 0.0:
                    l_env = (1.0 - p * 0.65) * min(1.0, p * 18.0)
                    lead = (sqr_t[int(g * l_step) & mask] * 0.14 + saw_t[int(g * l_step * 1.003) & mask] * 0.10) * l_env
                # Drums
                drm = 0.0
                if has_kick:
                    ke = (1.0 - p) ** 2.4
                    k_hz = 44.0 + 115.0 * ((1.0 - p) ** 3.2)
                    k_phase += k_hz * tsize * inv_r
                    drm += sin_t[int(k_phase) & mask] * 0.52 * ke
                if has_snare:
                    se = (1.0 - p) ** 2.2
                    drm += (noise_t[g & nmask] * 0.30 + sin_t[int(g * 185.0 * tsize * inv_r) & mask] * 0.16) * se
                if has_hat:
                    he = (1.0 - p) ** (2.6 if hat_open else 6.0)
                    drm += (noise_t[(g * 3) & nmask] - noise_t[(g * 3 - 1) & nmask]) * 0.12 * he
                buf[g] = bass + lead + drm

    def _synth_boss_chunk(self, buf, step_start, step_end, step_len):
        """Трек 3 — Босс (~140 BPM, E Phrygian): перегруженный бас (tanh), синкопы, плотные ударные."""
        sin_t = self._sin_tbl
        saw_t = self._saw_tbl
        sqr_t = self._sqr_tbl
        noise_t = self._noise_tbl
        mask = self.TBL_MASK
        nmask = self.NOISE_MASK
        tsize = self.TBL_SIZE
        inv_r = 1.0 / self.rate
        inv_sl = 1.0 / step_len
        tanh = math.tanh

        # Phrygian tension: E1, F1, G1, F1/Eb1
        bass_seq = (28, 28, 40, 28, 29, 28, 31, 28, 28, 40, 29, 28, 31, 29, 28, 27)
        stab_steps = {0, 3, 6, 10, 12, 15}
        chords = ((52, 59, 64), (53, 60, 65), (55, 62, 67), (53, 59, 64))

        for st in range(step_start, step_end):
            bar = st // 16
            in_bar = st % 16
            base_idx = st * step_len
            b_hz = self._midi_hz(bass_seq[in_bar] + (0 if bar < 3 else (1 if in_bar >= 8 else 0)))
            b_step = b_hz * tsize * inv_r
            c0, c1, c2 = (self._midi_hz(m) * tsize * inv_r for m in chords[bar])
            has_stab = in_bar in stab_steps
            has_kick = in_bar in (0, 3, 6, 8, 11, 14)
            has_snare = in_bar in (4, 12, 15)
            k_phase = 0.0

            for i in range(step_len):
                g = base_idx + i
                p = i * inv_sl
                # Overdriven soft-clipped bass via math.tanh
                b_env = (1.0 - p * 0.45) * min(1.0, p * 26.0)
                raw_b = (saw_t[int(g * b_step) & mask] * 0.72 + sqr_t[int(g * b_step * 0.5) & mask] * 0.55) * b_env
                bass = tanh(raw_b * 2.35) * 0.42
                # Syncopated dark chord stabs
                stab = 0.0
                if has_stab:
                    st_env = (1.0 - p * 0.82) * min(1.0, p * 24.0)
                    stab = (
                        saw_t[int(g * c0) & mask]
                        + saw_t[int(g * c1) & mask]
                        + sqr_t[int(g * c2) & mask] * 0.7
                    ) * 0.11 * st_env
                # Intense percussion
                drm = 0.0
                if has_kick:
                    ke = (1.0 - p) ** 2.6
                    k_hz = 40.0 + 130.0 * ((1.0 - p) ** 3.4)
                    k_phase += k_hz * tsize * inv_r
                    drm += sin_t[int(k_phase) & mask] * 0.56 * ke
                if has_snare:
                    se = (1.0 - p) ** 2.1
                    drm += (noise_t[g & nmask] * 0.34 + sin_t[int(g * 195.0 * tsize * inv_r) & mask] * 0.18) * se
                # Continuous driving 16th hi-hat
                he = (1.0 - p) ** (4.5 if in_bar % 2 == 0 else 7.5)
                drm += (noise_t[(g * 5) & nmask] - noise_t[(g * 5 - 1) & nmask]) * 0.11 * he
                buf[g] = bass + stab + drm

    def build_generator(self):
        """Поэтапный генератор синтеза треков с прогрессом (0..100%) для экрана загрузки."""
        if not self.enabled:
            self.ready = True
            yield 100, "АУДИОЯДРО: БЕЗ ЗВУКА"
            return

        yield 6, "ТАБЛИЦЫ ОСЦИЛЛЯТОРОВ..."
        self._build_tables()
        yield 14, "СИНТЕЗ: МЕНЮ И АНГАР (90 BPM)..."

        # Track 1: Menu (90 BPM, 4 bars = 64 16th steps)
        s_menu = max(1, int(round(self.rate * 60.0 / 90.0 / 4.0)))
        buf_menu = [0.0] * (64 * s_menu)
        self._synth_menu_chunk(buf_menu, 0, 32, s_menu)
        yield 28, "СИНТЕЗ: МЕНЮ И АНГАР (90 BPM)..."
        self._synth_menu_chunk(buf_menu, 32, 64, s_menu)
        self.tracks["menu"] = self._finalize_loop(buf_menu)
        yield 44, "СИНТЕЗ: БОЕВОЙ ПУЛЬС (124 BPM)..."

        # Track 2: Combat (124 BPM, 4 bars = 64 16th steps)
        s_comb = max(1, int(round(self.rate * 60.0 / 124.0 / 4.0)))
        buf_comb = [0.0] * (64 * s_comb)
        self._synth_combat_chunk(buf_comb, 0, 32, s_comb)
        yield 60, "СИНТЕЗ: БОЕВОЙ ПУЛЬС (124 BPM)..."
        self._synth_combat_chunk(buf_comb, 32, 64, s_comb)
        self.tracks["combat"] = self._finalize_loop(buf_comb)
        yield 74, "СИНТЕЗ: ТЕМА БОССА (140 BPM)..."

        # Track 3: Boss (140 BPM, 4 bars = 64 16th steps)
        s_boss = max(1, int(round(self.rate * 60.0 / 140.0 / 4.0)))
        buf_boss = [0.0] * (64 * s_boss)
        self._synth_boss_chunk(buf_boss, 0, 32, s_boss)
        yield 88, "СИНТЕЗ: ТЕМА БОССА (140 BPM)..."
        self._synth_boss_chunk(buf_boss, 32, 64, s_boss)
        self.tracks["boss"] = self._finalize_loop(buf_boss)

        self.ready = True
        yield 100, "АУДИОЯДРО ГОТОВО"

    def build_all(self):
        for _pct, _msg in self.build_generator():
            pass

    def effective_volume(self):
        if self.settings.get("music_muted"):
            return 0.0
        master = (self.settings.get("master_volume") or 0) / 100.0
        music = (self.settings.get("music_volume") or 0) / 100.0
        return clamp(master * music * self.duck_mult * self.fade_gain * 0.65, 0.0, 1.0)

    def apply_volume(self):
        if self.channel is not None:
            self.channel.set_volume(self.effective_volume())

    def update(self, dt, desired_track, ducked=False):
        if not self.enabled or not self.ready or self.channel is None:
            return
        target_duck = 0.40 if ducked else 1.0
        self.duck_mult += (target_duck - self.duck_mult) * (1.0 - math.exp(-6.0 * dt))

        if desired_track not in self.tracks:
            desired_track = "menu" if "menu" in self.tracks else None
        if desired_track is None:
            return

        if self.current_track is None:
            self.current_track = desired_track
            self.target_track = desired_track
            self.fade_gain = 0.0
            self.channel.play(self.tracks[desired_track], loops=-1)
        elif desired_track != self.current_track:
            self.target_track = desired_track
            self.fade_gain = max(0.0, self.fade_gain - dt * 1.9)
            if self.fade_gain <= 0.01:
                self.current_track = desired_track
                self.channel.play(self.tracks[desired_track], loops=-1)
        else:
            if not self.channel.get_busy():
                self.channel.play(self.tracks[self.current_track], loops=-1)
            self.fade_gain = min(1.0, self.fade_gain + dt * 1.55)

        self.apply_volume()

    def stop(self):
        if self.channel is not None:
            self.channel.stop()
        self.current_track = None


# ---------------------------------------------------------------- звук
class Sound:
    """Процедурный синтез всех звуковых эффектов в памяти с разделением SFX и UI/Hum."""

    RATE = 22050
    UI_NAMES = {"hover", "grab", "clink", "hum"}

    def __init__(self, settings=None):
        self.settings = settings if settings is not None else _DefaultAudioSettings()
        self.sounds = {}
        self.base_volumes = {}
        self.hum_channel = None
        self.last_played = {}
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(self.RATE, -16, 1, 512)
            self.rate, fmt, self.channels = pygame.mixer.get_init()
            if abs(fmt) != 16:
                return
            pygame.mixer.set_num_channels(28)
            pygame.mixer.set_reserved(2)  # Канал 0 = луч (hum), Канал 1 = музыка (MusicEngine)
            self.hum_channel = pygame.mixer.Channel(0)
            self._build()
            self.apply_volumes()
        except pygame.error:
            self.sounds = {}
            self.hum_channel = None

    def _make(self, duration, func, volume):
        duration = max(1e-4, float(duration))
        count = max(1, int(self.rate * duration))
        data = array("h")
        for i in range(count):
            t = i / self.rate
            sample = int(clamp(func(t, t / duration), -1.0, 1.0) * 32000)
            for _ in range(self.channels):
                data.append(sample)
        snd = pygame.mixer.Sound(buffer=data.tobytes())
        snd.set_volume(volume)
        self.base_volumes[id(snd)] = volume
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
            duration = max(1e-4, float(duration))
            phase = [0.0]

            def value(t):
                freq = f0 + (f1 - f0) * (t / duration)
                phase[0] += freq / self.rate
                x = sin(TAU * phase[0])
                if wave_shape == "square":
                    return 0.6 if x > 0 else -0.6
                return x

            return value

        self.sounds["hum"] = self._make(
            1.0,
            lambda t, p: (
                0.45 * sin(TAU * 62 * t)
                + 0.25 * sin(TAU * 124 * t + 2 * sin(TAU * 5 * t))
                + 0.12 * sin(TAU * 311 * t) * (0.5 + 0.5 * sin(TAU * 9 * t))
            ),
            0.30,
        )

        n1, s1 = noise(0.35), sweep(190, 50, 0.18)
        self.sounds["hit"] = self._make(0.18, lambda t, p: (n1() * 1.1 + s1(t) * 0.8) * (1 - p) ** 2, 0.48)
        n2, s2 = noise(0.12), sweep(100, 28, 0.7)
        self.sounds["boom"] = self._make(0.7, lambda t, p: (n2() * 2.2 + s2(t) * 0.7) * (1 - p) ** 2.2, 0.65)

        notes = (523, 659, 784, 1047)
        self.sounds["upgrade"] = self._make(
            0.55,
            lambda t, p: (
                sin(TAU * notes[min(3, int(p * 5))] * t) * 0.6
                + sin(TAU * notes[min(3, int(p * 5))] * 2 * t) * 0.2
            ) * (1 - p),
            0.48,
        )
        n3, s3 = noise(0.5), sweep(280, 920, 0.22)
        self.sounds["dash"] = self._make(0.22, lambda t, p: (n3() * 0.65 + s3(t) * 0.4) * sin(math.pi * p), 0.45)
        n_gr, s_gr = noise(0.7), sweep(950, 1850, 0.14)
        self.sounds["graze"] = self._make(0.14, lambda t, p: (n_gr() * 0.45 + s_gr(t) * 0.55) * sin(math.pi * p), 0.36)
        n_oh, s_oh = noise(0.25), sweep(420, 110, 0.48, "square")
        self.sounds["overheat"] = self._make(0.48, lambda t, p: (n_oh() * 0.8 + s_oh(t) * 0.45) * (1 - p), 0.52)
        s_vt = sweep(520, 1380, 0.24)
        self.sounds["vent"] = self._make(0.24, lambda t, p: s_vt(t) * (1 - p) ** 1.3, 0.46)
        s_ps = sweep(320, 1480, 0.28)
        self.sounds["perfect_sling"] = self._make(0.28, lambda t, p: (s_ps(t) * 0.7 + sin(TAU * 880 * t) * 0.3) * (1 - p), 0.55)
        s4 = sweep(150, 540, 0.16)
        self.sounds["throw"] = self._make(0.16, lambda t, p: s4(t) * (1 - p), 0.38)
        s5 = sweep(420, 780, 0.09)
        self.sounds["grab"] = self._make(0.09, lambda t, p: s5(t) * (1 - p), 0.32)
        s6 = sweep(1500, 180, 0.22, "square")
        self.sounds["laser"] = self._make(0.22, lambda t, p: s6(t) * (1 - p), 0.28)
        s7 = sweep(300, 1400, 0.5)
        self.sounds["charge"] = self._make(0.5, lambda t, p: s7(t) * p * 0.7, 0.18)
        s8 = sweep(900, 420, 0.07, "square")
        self.sounds["turret"] = self._make(0.07, lambda t, p: s8(t) * (1 - p), 0.12)
        n9 = noise(0.9)
        self.sounds["zap"] = self._make(0.14, lambda t, p: n9() * (1 - p) * (1 if sin(TAU * 90 * t) > 0 else 0.2), 0.28)
        s10 = sweep(320, 80, 0.25, "square")
        self.sounds["hurt"] = self._make(0.25, lambda t, p: s10(t) * (1 - p), 0.48)
        self.sounds["clink"] = self._make(
            0.12, lambda t, p: (sin(TAU * 1730 * t) + sin(TAU * 2410 * t)) * 0.4 * (1 - p) ** 2, 0.32
        )
        n11, s11 = noise(0.6), sweep(70, 240, 0.55)
        self.sounds["well"] = self._make(0.55, lambda t, p: (n11() * 0.9 + s11(t) * 0.6) * sin(math.pi * p), 0.38)
        n12, s12 = noise(0.85), sweep(1100, 90, 0.42)
        self.sounds["boom2"] = self._make(0.42, lambda t, p: (n12() * 2.0 + s12(t) * 0.5) * (1 - p) ** 2, 0.52)
        s13 = sweep(240, 660, 0.14, "square")
        self.sounds["mine"] = self._make(0.14, lambda t, p: s13(t) * (1 - p) * 0.6, 0.20)
        s_shard = sweep(740, 1480, 0.08)
        self.sounds["shard"] = self._make(0.08, lambda t, p: s_shard(t) * (1 - p) * 0.55, 0.22)
        s_aegis = sweep(220, 880, 0.32)
        self.sounds["aegis"] = self._make(
            0.32, lambda t, p: (s_aegis(t) * 0.55 + sin(TAU * 520 * t) * 0.35) * sin(math.pi * p), 0.42
        )
        s_shatter = sweep(980, 140, 0.26, "square")
        self.sounds["shatter"] = self._make(0.26, lambda t, p: s_shatter(t) * (1 - p) * 0.65, 0.45)
        s_enemy_shot = sweep(640, 240, 0.10, "square")
        self.sounds["enemy_shot"] = self._make(0.10, lambda t, p: s_enemy_shot(t) * (1 - p) * 0.45, 0.20)
        s_hover = sweep(540, 720, 0.05)
        self.sounds["hover"] = self._make(0.05, lambda t, p: s_hover(t) * (1 - p) * 0.35, 0.14)

    def play(self, name, gap=0.04):
        snd = self.sounds.get(name)
        if snd is None:
            return
        now = pygame.time.get_ticks() / 1000.0
        if now - self.last_played.get(name, -9) < gap:
            return
        self.last_played[name] = now
        snd.play()

    def apply_volumes(self):
        master = (self.settings.get("master_volume") or 0) / 100.0
        sfx_m = (self.settings.get("sfx_volume") or 0) / 100.0
        ui_m = (self.settings.get("ui_volume") or 0) / 100.0
        for name, snd in self.sounds.items():
            base = self.base_volumes.get(id(snd), 0.35)
            cat_m = ui_m if name in self.UI_NAMES else sfx_m
            snd.set_volume(clamp(base * master * cat_m, 0.0, 1.0))
        if self.hum_channel is not None:
            self.hum_channel.set_volume(clamp(master * ui_m, 0.0, 1.0))

    def play_test(self, category="sfx"):
        self.apply_volumes()
        if category == "ui":
            self.play("grab", 0.0)
        else:
            self.play("hit", 0.0)

    def hum(self, active):
        if self.hum_channel is None or "hum" not in self.sounds:
            return
        if active and not self.hum_channel.get_busy():
            self.hum_channel.play(self.sounds["hum"], loops=-1, fade_ms=60)
            self.apply_volumes()
        elif not active and self.hum_channel.get_busy():
            self.hum_channel.stop()

