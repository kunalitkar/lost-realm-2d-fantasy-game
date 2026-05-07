"""
timer.py — Level Timer and Best Time Manager for Lost Realm.
"""

import pygame
import json
import os

SAVE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "best_times.json")

_GOLD   = (255, 215,  80)
_PURPLE = (120,  80, 180)


class LevelTimer:
    """Tracks elapsed play-time for a level. Supports pause/resume."""

    def __init__(self):
        self._elapsed_ms = 0
        self._running    = False
        self._paused     = False

    # ------------------------------------------------------------------ #
    #  Controls                                                           #
    # ------------------------------------------------------------------ #
    def start_timer(self):
        self._elapsed_ms = 0
        self._running    = True
        self._paused     = False

    def stop_timer(self):
        self._running = False

    def reset_timer(self):
        self._elapsed_ms = 0
        self._running    = False
        self._paused     = False

    def pause_timer(self):
        if self._running and not self._paused:
            self._paused = True

    def resume_timer(self):
        if self._running and self._paused:
            self._paused = False

    def update(self, dt_ms):
        if self._running and not self._paused:
            self._elapsed_ms += dt_ms

    def get_elapsed_ms(self):
        return self._elapsed_ms

    # ------------------------------------------------------------------ #
    #  Formatting                                                         #
    # ------------------------------------------------------------------ #
    @staticmethod
    def format_time(ms):
        """Return MM:SS:cs (centiseconds, 2 digits) from milliseconds."""
        cs      = (ms // 10) % 100
        total_s = ms // 1000
        s       = total_s % 60
        m       = total_s // 60
        return f"{m:02d}:{s:02d}:{cs:02d}"

    # ------------------------------------------------------------------ #
    #  HUD rendering                                                      #
    # ------------------------------------------------------------------ #
    def draw_hud(self, surf, font):
        """Draw the running timer top-right corner, fantasy style."""
        txt   = self.format_time(self._elapsed_ms)
        label = font.render(txt, True, _GOLD)
        pad   = 8
        W     = surf.get_width()
        pw    = label.get_width() + pad * 2
        ph    = label.get_height() + pad
        px    = W - pw - 10
        py    = 8

        panel = pygame.Surface((pw, ph), pygame.SRCALPHA)
        panel.fill((10, 5, 25, 170))
        surf.blit(panel, (px, py))
        pygame.draw.rect(surf, _PURPLE,
                         pygame.Rect(px, py, pw, ph), 1, border_radius=5)
        surf.blit(label, (px + pad, py + pad // 2))


class BestTimeManager:
    """Persists best completion times per level in best_times.json."""

    def __init__(self):
        self._times: dict = {}
        self.load_best_times()

    @staticmethod
    def _key(chapter, part):
        return f"{chapter}_{part}"

    # ------------------------------------------------------------------ #
    #  I/O                                                               #
    # ------------------------------------------------------------------ #
    def load_best_times(self):
        if os.path.exists(SAVE_FILE):
            try:
                with open(SAVE_FILE, encoding="utf-8") as f:
                    self._times = json.load(f)
            except Exception as e:
                print(f"[BestTimeManager] load failed: {e}")
                self._times = {}

    def _write(self):
        try:
            with open(SAVE_FILE, "w", encoding="utf-8") as f:
                json.dump(self._times, f, indent=2)
        except Exception as e:
            print(f"[BestTimeManager] save failed: {e}")

    # ------------------------------------------------------------------ #
    #  Public API                                                        #
    # ------------------------------------------------------------------ #
    def save_best_time(self, chapter, part, time_ms):
        """Save time_ms if it beats the current record. Returns True on new record."""
        key     = self._key(chapter, part)
        current = self._times.get(key)
        if current is None or time_ms < current:
            self._times[key] = time_ms
            self._write()
            return True
        return False

    def get_best_time(self, chapter, part):
        """Return best time in ms, or None if no record exists."""
        return self._times.get(self._key(chapter, part))

    def get_best_time_str(self, chapter, part):
        """Return formatted best time string, or None if no record."""
        ms = self.get_best_time(chapter, part)
        return LevelTimer.format_time(ms) if ms is not None else None
