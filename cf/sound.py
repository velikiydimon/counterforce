"""Процедурные звуки без внешних файлов. Если numpy нет — тихий режим."""

import math
import random

try:
    import pygame
    _HAS_PG = True
except Exception:
    _HAS_PG = False


class SoundManager:
    def __init__(self, settings):
        self.settings = settings
        self.enabled = _HAS_PG
        self.sounds = {}
        if self.enabled:
            try:
                if not pygame.mixer.get_init():
                    pygame.mixer.init(44100, -16, 1, 512)
                self._build()
            except Exception:
                self.enabled = False

    def _tone(self, freq, dur, vol=0.4, noise=0.0, slide=0.0):
        rate = 44100
        n = int(rate * dur)
        buf = bytearray()
        phase = 0.0
        for i in range(n):
            t = i / rate
            f = freq + slide * t
            phase += 2 * math.pi * f / rate
            env = max(0.0, 1.0 - i / n)
            val = math.sin(phase) * (1.0 - noise) + (random.random() * 2 - 1) * noise
            val *= env * vol
            s = int(max(-1.0, min(1.0, val)) * 32767)
            buf += int(s).to_bytes(2, "little", signed=True)
        try:
            return pygame.mixer.Sound(buffer=bytes(buf))
        except Exception:
            return None

    def _build(self):
        self.sounds["shot"] = self._tone(180, 0.12, 0.5, noise=0.7, slide=-120)
        self.sounds["shot_heavy"] = self._tone(120, 0.2, 0.6, noise=0.8, slide=-80)
        self.sounds["shot_awp"] = self._tone(90, 0.35, 0.7, noise=0.8, slide=-60)
        self.sounds["reload"] = self._tone(500, 0.08, 0.25, noise=0.3, slide=200)
        self.sounds["hit"] = self._tone(300, 0.08, 0.3, noise=0.5, slide=-200)
        self.sounds["kill"] = self._tone(700, 0.15, 0.35, noise=0.1, slide=300)
        self.sounds["death"] = self._tone(220, 0.4, 0.35, noise=0.4, slide=-180)
        self.sounds["plant"] = self._tone(440, 0.15, 0.35, noise=0.1, slide=220)
        self.sounds["defuse"] = self._tone(880, 0.3, 0.35, noise=0.1, slide=440)
        self.sounds["explode"] = self._tone(70, 0.9, 0.8, noise=0.9, slide=-40)
        self.sounds["beep"] = self._tone(1000, 0.07, 0.25, noise=0.0)
        self.sounds["buy"] = self._tone(600, 0.1, 0.3, noise=0.1, slide=300)
        self.sounds["click"] = self._tone(400, 0.05, 0.2, noise=0.1)
        self.sounds["empty"] = self._tone(200, 0.05, 0.2, noise=0.2)
        self.sounds["hurt"] = self._tone(160, 0.15, 0.35, noise=0.5, slide=-100)
        self.sounds["win"] = self._tone(520, 0.5, 0.4, noise=0.0, slide=520)

    def play(self, name, volume=1.0):
        if not self.enabled or not self.settings.get("sound"):
            return
        s = self.sounds.get(name)
        if s is None:
            return
        try:
            s.set_volume(max(0.0, min(1.0, self.settings.get("volume") * volume)))
            s.play()
        except Exception:
            pass