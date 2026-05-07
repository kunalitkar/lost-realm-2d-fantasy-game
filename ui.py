"""
ui.py  –  Lost Realm Menu & Settings System
============================================
Provides:
    GameState      – named constants for every scene
    Settings       – runtime-mutable volume / fullscreen prefs
    Button         – hover + click with optional sounds
    MenuRenderer   – draws Main Menu, Pause, Settings, Game-Over, Win screens

Import in main.py:
    from ui import GameState, Settings, Button, MenuRenderer
"""

import pygame
import os

# ------------------------------------------------------------------ #
#  GAME STATES                                                        #
# ------------------------------------------------------------------ #
class GameState:
    MAIN_MENU      = "main_menu"
    SETTINGS       = "settings"
    LEVEL_SELECT   = "level_select"
    PLAYING        = "playing"
    PAUSED         = "paused"
    GAME_OVER      = "gameover"
    WIN            = "win"           # kept for backward compat
    LEVEL_COMPLETE = "level_complete"


# ------------------------------------------------------------------ #
#  SETTINGS (runtime, no file I/O needed)                            #
# ------------------------------------------------------------------ #
class Settings:
    def __init__(self):
        self.music_volume  = 0.5   # 0.0 – 1.0
        self.sfx_volume    = 0.5
        self.fullscreen    = False


# ------------------------------------------------------------------ #
#  BUTTON                                                            #
# ------------------------------------------------------------------ #
class Button:
    """
    A single menu button with:
      • hover colour + scale animation
      • keyboard-selection highlight
      • optional hover / click sounds
    """
    NORMAL_COLOR  = (30,  20,  50,  200)
    HOVER_COLOR   = (80,  50, 120,  220)
    BORDER_COLOR  = (160, 120, 220)
    TEXT_COLOR    = (230, 210, 255)
    SELECT_COLOR  = (200, 160, 255)

    def __init__(self, label: str, rect: pygame.Rect,
                 font: pygame.font.Font,
                 snd_hover=None, snd_click=None):
        self.label     = label
        self.base_rect = rect.copy()
        self.rect      = rect.copy()
        self.font      = font
        self.snd_hover = snd_hover
        self.snd_click = snd_click
        self.hovered   = False
        self.selected  = False   # keyboard focus
        self._scale    = 1.0     # for smooth grow/shrink
        self._prev_hovered = False

    # ---- state query -------------------------------------------- #
    def _is_active(self):
        return self.hovered or self.selected

    # ---- per-frame update --------------------------------------- #
    def update(self, mouse_pos, dt_ms):
        self.hovered = self.rect.collidepoint(mouse_pos)

        # play hover sound once on enter
        if self.hovered and not self._prev_hovered:
            if self.snd_hover:
                self.snd_hover.play()
        self._prev_hovered = self.hovered

        # smooth scale animation
        target = 1.06 if self._is_active() else 1.0
        self._scale += (target - self._scale) * min(1.0, dt_ms * 0.015)

        # recompute rect from base centred on original centre
        w = int(self.base_rect.width  * self._scale)
        h = int(self.base_rect.height * self._scale)
        self.rect = pygame.Rect(0, 0, w, h)
        self.rect.center = self.base_rect.center

    def is_clicked(self, event):
        """Pass a MOUSEBUTTONDOWN event; returns True if this button was clicked."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                if self.snd_click:
                    self.snd_click.play()
                return True
        return False

    def activate(self):
        """Call when ENTER/RETURN is pressed on the keyboard-selected button."""
        if self.snd_click:
            self.snd_click.play()

    # ---- draw --------------------------------------------------- #
    def draw(self, surf):
        # panel
        panel = pygame.Surface((self.rect.width, self.rect.height), pygame.SRCALPHA)
        color = self.HOVER_COLOR if self._is_active() else self.NORMAL_COLOR
        panel.fill(color)
        surf.blit(panel, self.rect.topleft)
        pygame.draw.rect(surf, self.BORDER_COLOR, self.rect, 2, border_radius=6)

        # text
        tc = self.SELECT_COLOR if self._is_active() else self.TEXT_COLOR
        txt = self.font.render(self.label, True, tc)
        surf.blit(txt, txt.get_rect(center=self.rect.center))


# ------------------------------------------------------------------ #
#  SLIDER (for Settings)                                             #
# ------------------------------------------------------------------ #
class Slider:
    BAR_COLOR    = (60,  40,  90)
    FILL_COLOR   = (160, 100, 220)
    HANDLE_COLOR = (230, 180, 255)

    def __init__(self, label, rect, value=0.5, font=None):
        self.label   = label
        self.rect    = rect      # pygame.Rect – the track area
        self.value   = value     # 0.0 – 1.0
        self.font    = font
        self._drag   = False

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self._drag = True
                self._set_from_mouse(event.pos[0])
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self._drag = False
        elif event.type == pygame.MOUSEMOTION and self._drag:
            self._set_from_mouse(event.pos[0])

    def _set_from_mouse(self, mx):
        ratio = (mx - self.rect.left) / self.rect.width
        self.value = max(0.0, min(1.0, ratio))

    def draw(self, surf):
        # label
        if self.font:
            lbl = self.font.render(f"{self.label}: {int(self.value * 100)}%", True, (230, 210, 255))
            surf.blit(lbl, (self.rect.left, self.rect.top - 28))
        # track
        pygame.draw.rect(surf, self.BAR_COLOR, self.rect, border_radius=4)
        # fill
        fill_w = int(self.rect.width * self.value)
        if fill_w:
            fill_r = pygame.Rect(self.rect.left, self.rect.top, fill_w, self.rect.height)
            pygame.draw.rect(surf, self.FILL_COLOR, fill_r, border_radius=4)
        # handle
        hx = self.rect.left + int(self.rect.width * self.value)
        hy = self.rect.centery
        pygame.draw.circle(surf, self.HANDLE_COLOR, (hx, hy), 10)
        pygame.draw.circle(surf, (255, 255, 255), (hx, hy), 10, 2)


# ------------------------------------------------------------------ #
#  HELPERS                                                           #
# ------------------------------------------------------------------ #
def _dark_panel(surf, rect, alpha=180):
    """Draw a semi-transparent dark rounded panel."""
    panel = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
    panel.fill((10, 5, 25, alpha))
    surf.blit(panel, rect.topleft)
    pygame.draw.rect(surf, (120, 80, 180), rect, 2, border_radius=12)


def _center_text(surf, font, text, color, cy):
    img = font.render(text, True, color)
    surf.blit(img, img.get_rect(center=(surf.get_width() // 2, cy)))


# ------------------------------------------------------------------ #
#  MENU RENDERER                                                     #
# ------------------------------------------------------------------ #
class MenuRenderer:
    """
    Owns all menu state (button lists, sliders, keyboard cursor).
    Construct once inside Game.__init__; call the right draw/handle
    method each frame depending on GameState.
    """

    TITLE_COLOR    = (255, 215, 80)
    SUBTITLE_COLOR = (200, 180, 255)
    WIDTH  = 960
    HEIGHT = 640

    def __init__(self, screen: pygame.Surface, settings: Settings,
                 snd_hover=None, snd_click=None, background=None):
        self.screen     = screen
        self.settings   = settings
        self.background = background
        self.W = screen.get_width()
        self.H = screen.get_height()

        # Fonts
        self.title_font    = pygame.font.SysFont("Georgia", 72, bold=True)
        self.btn_font      = pygame.font.SysFont("Georgia", 32)
        self.small_font    = pygame.font.SysFont("Georgia", 22)
        self.overlay_font  = pygame.font.SysFont("Georgia", 80, bold=True)
        self.med_font      = pygame.font.SysFont("Georgia", 38)

        self.snd_hover = snd_hover
        self.snd_click = snd_click

        # Particle system for main menu background animation
        self._particles = [self._new_particle() for _ in range(60)]

        # Build button groups
        self._build_main_menu()
        self._build_pause_menu()
        self._build_settings_sliders()

        # Keyboard cursor for main menu and pause
        self._mm_cursor  = 0   # main menu
        self._pm_cursor  = 0   # pause menu

        # Level select state
        self._ls_cursor = 0    # index into selectable part rows
        self._ls_scroll = 0    # pixel scroll offset
        self._ls_items  = []   # cached flattened item list

        # Level complete buttons
        self._lc_next = self._make_btn("Next Level", self.W // 2, self.H // 2 + 20, w=220)
        self._lc_menu = self._make_btn("Main Menu",  self.W // 2, self.H // 2 + 82, w=220)
        self._lc_back = self._make_btn("Back to Menu", self.W // 2, self.H // 2 + 20, w=240)

        # Animated title glow
        self._title_glow = 0.0
        self._glow_dir   = 1.0

    # ---- particle helpers --------------------------------------- #
    def _new_particle(self):
        import random
        return {
            "x": random.uniform(0, self.W),
            "y": random.uniform(0, self.H),
            "vy": random.uniform(-0.3, -0.8),
            "r": random.uniform(1, 3),
            "alpha": random.randint(60, 160),
        }

    def _update_particles(self):
        import random
        for p in self._particles:
            p["y"] += p["vy"]
            if p["y"] < -5:
                p["x"] = random.uniform(0, self.W)
                p["y"] = self.H + 5

    # ---- button builders ---------------------------------------- #
    def _make_btn(self, label, cx, cy, w=260, h=52):
        r = pygame.Rect(0, 0, w, h)
        r.center = (cx, cy)
        return Button(label, r, self.btn_font, self.snd_hover, self.snd_click)

    def _build_main_menu(self):
        cx = self.W // 2
        self.mm_buttons = [
            self._make_btn("Start Game", cx, 360),
            self._make_btn("Settings",   cx, 430),
            self._make_btn("Quit",       cx, 500),
        ]

    def _build_pause_menu(self):
        cx = self.W // 2
        self.pm_buttons = [
            self._make_btn("Resume",    cx, 300),
            self._make_btn("Settings",  cx, 370),
            self._make_btn("Main Menu", cx, 440),
        ]

    def _build_settings_sliders(self):
        cx = self.W // 2
        sw = 340
        self.sl_music = Slider("Music Volume",
                               pygame.Rect(cx - sw // 2, 270, sw, 16),
                               self.settings.music_volume, self.small_font)
        self.sl_sfx   = Slider("SFX Volume",
                               pygame.Rect(cx - sw // 2, 360, sw, 16),
                               self.settings.sfx_volume,   self.small_font)
        # Back button for settings
        self.settings_back = self._make_btn("Back", cx, 490, w=200)
        # Fullscreen toggle button
        self.fs_btn = self._make_btn("Fullscreen: OFF", cx, 430, w=280)

    # ---- keyboard navigation helpers ---------------------------- #
    def _nav(self, cursor, buttons, key):
        """Move cursor up/down, return new index."""
        n = len(buttons)
        if key in (pygame.K_s, pygame.K_DOWN):
            cursor = (cursor + 1) % n
            if self.snd_hover:
                self.snd_hover.play()
        elif key in (pygame.K_w, pygame.K_UP):
            cursor = (cursor - 1) % n
            if self.snd_hover:
                self.snd_hover.play()
        for i, b in enumerate(buttons):
            b.selected = (i == cursor)
        return cursor

    # ==============================================================
    #  MAIN MENU
    # ==============================================================
    def draw_main_menu(self, dt_ms):
        """Draw + handle animation. Returns action string or None."""
        # Background
        if self.background:
            self.screen.blit(self.background, (0, 0))
        else:
            self.screen.fill((8, 5, 20))

        # Dark gradient overlay
        grad = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        grad.fill((0, 0, 0, 120))
        self.screen.blit(grad, (0, 0))

        # Particles
        self._update_particles()
        for p in self._particles:
            s = pygame.Surface((int(p["r"] * 2), int(p["r"] * 2)), pygame.SRCALPHA)
            pygame.draw.circle(s, (180, 140, 255, int(p["alpha"])),
                               (int(p["r"]), int(p["r"])), int(p["r"]))
            self.screen.blit(s, (int(p["x"]) - int(p["r"]), int(p["y"]) - int(p["r"])))

        # Title glow pulse
        self._title_glow += self._glow_dir * dt_ms * 0.002
        if self._title_glow >= 1.0:
            self._title_glow = 1.0; self._glow_dir = -1.0
        elif self._title_glow <= 0.0:
            self._title_glow = 0.0; self._glow_dir = 1.0

        glow_v = int(self._title_glow * 40)
        title_col = (255, 215 + glow_v // 3, 80)

        # Title panel
        panel_r = pygame.Rect(self.W // 2 - 220, 120, 440, 90)
        _dark_panel(self.screen, panel_r, alpha=160)

        title = self.title_font.render("Lost Realm", True, title_col)
        self.screen.blit(title, title.get_rect(center=(self.W // 2, 165)))

        subtitle = self.small_font.render("A Fantasy Adventure", True, (200, 170, 255))
        self.screen.blit(subtitle, subtitle.get_rect(center=(self.W // 2, 218)))

        # Buttons panel
        btn_panel = pygame.Rect(self.W // 2 - 160, 328, 320, 210)
        _dark_panel(self.screen, btn_panel, alpha=160)

        mouse = pygame.mouse.get_pos()
        for btn in self.mm_buttons:
            btn.update(mouse, dt_ms)
            btn.draw(self.screen)

        # Keyboard hint
        hint = self.small_font.render("W/S or ↑↓ to navigate  •  Enter to select", True, (140, 120, 160))
        self.screen.blit(hint, hint.get_rect(center=(self.W // 2, self.H - 24)))

    def handle_main_menu_event(self, event):
        """
        Returns one of: "start", "settings", "quit", or None.
        """
        # Mouse click
        actions = ["start", "settings", "quit"]
        for i, btn in enumerate(self.mm_buttons):
            if btn.is_clicked(event):
                return actions[i]

        # Keyboard
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_w, pygame.K_UP, pygame.K_s, pygame.K_DOWN):
                self._mm_cursor = self._nav(self._mm_cursor, self.mm_buttons, event.key)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.mm_buttons[self._mm_cursor].activate()
                return actions[self._mm_cursor]
        return None

    # ==============================================================
    #  PAUSE MENU
    # ==============================================================
    def draw_pause_menu(self, dt_ms):
        # Semi-transparent overlay
        ov = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 160))
        self.screen.blit(ov, (0, 0))

        panel_r = pygame.Rect(self.W // 2 - 180, 200, 360, 320)
        _dark_panel(self.screen, panel_r)

        _center_text(self.screen, self.med_font, "PAUSED",
                     (255, 215, 80), 240)

        mouse = pygame.mouse.get_pos()
        for btn in self.pm_buttons:
            btn.update(mouse, dt_ms)
            btn.draw(self.screen)

    def handle_pause_event(self, event):
        """Returns: "resume", "settings", "main_menu", or None."""
        actions = ["resume", "settings", "main_menu"]
        for i, btn in enumerate(self.pm_buttons):
            if btn.is_clicked(event):
                return actions[i]

        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_w, pygame.K_UP, pygame.K_s, pygame.K_DOWN):
                self._pm_cursor = self._nav(self._pm_cursor, self.pm_buttons, event.key)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.pm_buttons[self._pm_cursor].activate()
                return actions[self._pm_cursor]
            elif event.key == pygame.K_ESCAPE:
                return "resume"
        return None

    # ==============================================================
    #  SETTINGS MENU
    # ==============================================================
    def draw_settings_menu(self, dt_ms, all_sounds):
        """
        all_sounds: list of pygame.mixer.Sound objects whose volume
                    should track sfx_volume.
        Returns: "back" or None.
        """
        if self.background:
            self.screen.blit(self.background, (0, 0))
        else:
            self.screen.fill((8, 5, 20))

        dark = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        dark.fill((0, 0, 0, 140))
        self.screen.blit(dark, (0, 0))

        panel_r = pygame.Rect(self.W // 2 - 230, 160, 460, 400)
        _dark_panel(self.screen, panel_r)

        _center_text(self.screen, self.med_font, "SETTINGS",
                     (255, 215, 80), 210)

        # Sliders
        self.sl_music.value = self.settings.music_volume
        self.sl_sfx.value   = self.settings.sfx_volume
        self.sl_music.draw(self.screen)
        self.sl_sfx.draw(self.screen)

        # Fullscreen toggle label
        fs_label = "Fullscreen: ON" if self.settings.fullscreen else "Fullscreen: OFF"
        self.fs_btn.label = fs_label
        mouse = pygame.mouse.get_pos()
        self.fs_btn.update(mouse, dt_ms)
        self.fs_btn.draw(self.screen)

        self.settings_back.update(mouse, dt_ms)
        self.settings_back.draw(self.screen)

        # Apply sfx volume live
        for snd in all_sounds:
            snd.set_volume(self.settings.sfx_volume)

        # Apply music volume live
        pygame.mixer.music.set_volume(self.settings.music_volume)

        return None   # result comes from handle_settings_event

    def handle_settings_event(self, event, screen_ref, all_sounds):
        """
        screen_ref: the Game's self.screen reference (may be replaced
                    on fullscreen toggle).
        Returns: "back" or None.
        """
        # Sliders
        prev_music = self.settings.music_volume
        prev_sfx   = self.settings.sfx_volume
        self.sl_music.handle_event(event)
        self.sl_sfx.handle_event(event)
        self.settings.music_volume = self.sl_music.value
        self.settings.sfx_volume   = self.sl_sfx.value

        # Fullscreen toggle
        if self.fs_btn.is_clicked(event):
            self.settings.fullscreen = not self.settings.fullscreen
            flags = (pygame.FULLSCREEN | pygame.SCALED) if self.settings.fullscreen else pygame.SCALED
            new_screen = pygame.display.set_mode((self.W, self.H), flags)
            self.screen = new_screen
            return "fs_toggled"

        if self.settings_back.is_clicked(event):
            return "back"
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            return "back"
        return None

    # ==============================================================
    #  GAME OVER / WIN overlays
    # ==============================================================
    def draw_gameover(self):
        ov = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 170))
        self.screen.blit(ov, (0, 0))
        panel_r = pygame.Rect(self.W // 2 - 220, self.H // 2 - 100, 440, 200)
        _dark_panel(self.screen, panel_r)
        _center_text(self.screen, self.overlay_font, "GAME OVER",
                     (220, 50, 50), self.H // 2 - 30)
        _center_text(self.screen, self.small_font,
                     "Press R to Restart  •  M for Main Menu",
                     (200, 200, 200), self.H // 2 + 55)

    def draw_win(self):
        ov = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 170))
        self.screen.blit(ov, (0, 0))
        panel_r = pygame.Rect(self.W // 2 - 220, self.H // 2 - 100, 440, 200)
        _dark_panel(self.screen, panel_r)
        _center_text(self.screen, self.overlay_font, "YOU WIN!",
                     (100, 230, 120), self.H // 2 - 30)
        _center_text(self.screen, self.small_font,
                     "Press R to Play Again  •  M for Main Menu",
                     (200, 200, 200), self.H // 2 + 55)

    # ==============================================================
    #  LEVEL SELECT
    # ==============================================================
    def _build_ls_items(self, levels):
        """Flatten levels into a list of chapter-header + part-row dicts."""
        items = []
        last_ch = None
        for i, info in enumerate(levels):
            if info.chapter != last_ch:
                items.append({"type": "chapter", "ch": info.chapter})
                last_ch = info.chapter
            items.append({"type": "part", "idx": i, "info": info})
        return items

    def draw_level_select(self, levels, current_index, dt_ms, best_time_str_fn=None):
        if self.background:
            self.screen.blit(self.background, (0, 0))
        else:
            self.screen.fill((8, 5, 20))
        ov = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 140))
        self.screen.blit(ov, (0, 0))

        # Title
        panel_r = pygame.Rect(self.W // 2 - 240, 30, 480, 70)
        _dark_panel(self.screen, panel_r)
        _center_text(self.screen, self.med_font, "SELECT LEVEL", (255, 215, 80), 68)

        # Refresh item list when levels change
        if len(self._ls_items) != len(levels) + sum(
                1 for i, l in enumerate(levels)
                if i == 0 or l.chapter != levels[i-1].chapter):
            self._ls_items = self._build_ls_items(levels)
            self._ls_cursor = 0
            self._ls_scroll = 0

        items      = self._ls_items
        ROW_H      = 46
        HEADER_H   = 30
        AREA_TOP   = 118
        AREA_BOT   = self.H - 80
        AREA_H     = AREA_BOT - AREA_TOP
        LIST_W     = 520
        LIST_X     = self.W // 2 - LIST_W // 2

        # Build positions
        positions = []
        y = 0
        for item in items:
            h = HEADER_H if item["type"] == "chapter" else ROW_H
            positions.append(y)
            y += h + 4
        total_h = y

        # Auto-scroll to keep cursor visible
        selectable = [i for i, it in enumerate(items) if it["type"] == "part"]
        if selectable:
            cur_item_idx = selectable[min(self._ls_cursor, len(selectable)-1)]
            item_y  = positions[cur_item_idx]
            item_h  = ROW_H
            if item_y - self._ls_scroll < 0:
                self._ls_scroll = item_y
            elif item_y + item_h - self._ls_scroll > AREA_H:
                self._ls_scroll = item_y + item_h - AREA_H

        self._ls_scroll = max(0, min(self._ls_scroll, max(0, total_h - AREA_H)))

        # Draw list area
        list_panel = pygame.Rect(LIST_X - 10, AREA_TOP - 6, LIST_W + 20, AREA_H + 12)
        _dark_panel(self.screen, list_panel, alpha=140)

        clip_surf = pygame.Surface((LIST_W, AREA_H), pygame.SRCALPHA)
        sel_part_idx = 0
        for i, item in enumerate(items):
            iy = positions[i] - self._ls_scroll
            if iy + ROW_H < 0 or iy > AREA_H:
                if item["type"] == "part":
                    sel_part_idx += 1
                continue

            if item["type"] == "chapter":
                ch_label = self.small_font.render(
                    f"-- CHAPTER {item['ch']} --", True, (255, 215, 80))
                clip_surf.blit(ch_label, (LIST_W // 2 - ch_label.get_width() // 2, iy + 6))
            else:
                is_cur    = (item["idx"] == current_index)
                is_sel    = (sel_part_idx == self._ls_cursor)
                bg_col    = (80, 50, 120, 200) if is_sel else (
                             (40, 70, 40, 180) if is_cur else (20, 15, 40, 160))
                row_rect  = pygame.Rect(0, iy, LIST_W, ROW_H - 2)
                row_surf  = pygame.Surface((LIST_W, ROW_H - 2), pygame.SRCALPHA)
                row_surf.fill(bg_col)
                clip_surf.blit(row_surf, (0, iy))
                pygame.draw.rect(clip_surf,
                                 (160, 120, 220) if is_sel else (80, 60, 110),
                                 row_rect, 1, border_radius=4)

                info = item["info"]
                txt  = f"Part {info.part}   {info.display_name}"
                if is_cur:
                    txt += "  [current]"
                col  = (255, 255, 180) if is_sel else (220, 200, 255)
                lbl  = self.btn_font.render(txt, True, col)
                clip_surf.blit(lbl, (12, iy + (ROW_H - 2 - lbl.get_height()) // 2))

                if best_time_str_fn is not None:
                    bt_str = best_time_str_fn(info.chapter, info.part)
                    if bt_str is not None:
                        bt_col = (180, 255, 180) if is_sel else (80, 200, 80)
                        bt_lbl = self.small_font.render(bt_str, True, bt_col)
                        clip_surf.blit(bt_lbl, (
                            LIST_W - bt_lbl.get_width() - 12,
                            iy + (ROW_H - 2 - bt_lbl.get_height()) // 2))
                sel_part_idx += 1

        self.screen.blit(clip_surf, (LIST_X, AREA_TOP))

        # Back button
        mouse = pygame.mouse.get_pos()
        back_btn = self._make_btn("Back", self.W // 2, self.H - 38, w=160, h=44)
        back_btn.update(mouse, dt_ms)
        back_btn.draw(self.screen)
        self._ls_back_rect = back_btn.rect

        # Keyboard hint
        hint = self.small_font.render(
            "W/S  or  Arrow keys  to navigate     Enter / Click to start     Esc to go back",
            True, (140, 120, 160))
        self.screen.blit(hint, hint.get_rect(center=(self.W // 2, self.H - 14)))

    def handle_level_select_event(self, event, levels):
        """
        Returns:
            ("play", level_index)  – user chose a level
            "back"                 – go back to main menu
            None                   – no action
        """
        if not self._ls_items:
            self._ls_items = self._build_ls_items(levels)

        selectable = [it for it in self._ls_items if it["type"] == "part"]
        n = len(selectable)
        if n == 0:
            return None

        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_s, pygame.K_DOWN):
                self._ls_cursor = (self._ls_cursor + 1) % n
                if self.snd_hover:
                    self.snd_hover.play()
            elif event.key in (pygame.K_w, pygame.K_UP):
                self._ls_cursor = (self._ls_cursor - 1) % n
                if self.snd_hover:
                    self.snd_hover.play()
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if self.snd_click:
                    self.snd_click.play()
                return ("play", selectable[self._ls_cursor]["idx"])
            elif event.key == pygame.K_ESCAPE:
                return "back"

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            # Check Back button
            if hasattr(self, "_ls_back_rect") and self._ls_back_rect.collidepoint(event.pos):
                if self.snd_click:
                    self.snd_click.play()
                return "back"
            # Check list rows — rebuild item positions
            LIST_W   = 520
            LIST_X   = self.W // 2 - LIST_W // 2
            ROW_H    = 46
            HEADER_H = 30
            AREA_TOP = 118
            items    = self._ls_items
            y        = 0
            sel_idx  = 0
            for item in items:
                h  = HEADER_H if item["type"] == "chapter" else ROW_H
                ry = AREA_TOP + y - self._ls_scroll
                if item["type"] == "part":
                    row_rect = pygame.Rect(LIST_X, ry, LIST_W, h - 2)
                    if row_rect.collidepoint(event.pos):
                        self._ls_cursor = sel_idx
                        if self.snd_click:
                            self.snd_click.play()
                        return ("play", item["idx"])
                    sel_idx += 1
                y += h + 4

        if event.type == pygame.MOUSEBUTTONDOWN and event.button in (4, 5):
            self._ls_scroll += -40 if event.button == 4 else 40

        return None

    # ==============================================================
    #  LEVEL COMPLETE
    # ==============================================================
    def draw_level_complete(self, has_next, level_info, dt_ms,
                            current_time_str=None, best_time_str=None, is_new_record=False):
        """Overlay drawn on top of the finished level scene."""
        ov = pygame.Surface((self.W, self.H), pygame.SRCALPHA)
        ov.fill((0, 0, 0, 170))
        self.screen.blit(ov, (0, 0))

        has_time = current_time_str is not None
        if has_time and has_next:   panel_h = 360
        elif has_time:              panel_h = 300
        elif has_next:              panel_h = 260
        else:                       panel_h = 210

        panel_r = pygame.Rect(self.W // 2 - 260, self.H // 2 - panel_h // 2, 520, panel_h)
        _dark_panel(self.screen, panel_r)

        top = panel_r.top
        cx  = self.W // 2

        _center_text(self.screen, self.overlay_font, "LEVEL COMPLETE!",
                     (100, 230, 120), top + 58)

        if level_info:
            sub = self.small_font.render(
                f"Chapter {level_info.chapter}  -  {level_info.display_name}",
                True, (200, 200, 160))
            self.screen.blit(sub, sub.get_rect(center=(cx, top + 104)))

        cy = top + 140

        if has_time:
            # semi-transparent strip behind the time rows
            strip_r = pygame.Rect(cx - 185, cy - 6, 370, 84)
            strip   = pygame.Surface((strip_r.width, strip_r.height), pygame.SRCALPHA)
            strip.fill((0, 0, 0, 60))
            self.screen.blit(strip, strip_r.topleft)
            pygame.draw.rect(self.screen, (80, 60, 110), strip_r, 1, border_radius=6)

            # current time row
            t_lbl = self.small_font.render("Time", True, (170, 150, 200))
            t_val = self.btn_font.render(current_time_str, True, (255, 215, 80))
            self.screen.blit(t_lbl, (cx - 175, cy + 4))
            self.screen.blit(t_val, t_val.get_rect(right=cx + 175, top=cy))

            # best time row
            by    = cy + 44
            b_lbl = self.small_font.render("Best", True, (170, 150, 200))
            self.screen.blit(b_lbl, (cx - 175, by + 4))

            if best_time_str:
                b_col = (100, 255, 160) if is_new_record else (200, 200, 255)
                b_str = f"{best_time_str}  ★" if is_new_record else best_time_str
                b_val = self.small_font.render(b_str, True, b_col)
                self.screen.blit(b_val, b_val.get_rect(right=cx + 175, top=by))
            else:
                no_rec = self.small_font.render("--", True, (130, 130, 130))
                self.screen.blit(no_rec, no_rec.get_rect(right=cx + 175, top=by))

            cy += 96

        mouse = pygame.mouse.get_pos()
        if has_next:
            self._lc_next.base_rect.center = (cx, cy)
            self._lc_next.rect.center      = (cx, cy)
            self._lc_next.update(mouse, dt_ms)
            self._lc_next.draw(self.screen)
            cy += 62

        self._lc_menu.base_rect.center = (cx, cy)
        self._lc_menu.rect.center      = (cx, cy)
        self._lc_menu.update(mouse, dt_ms)
        self._lc_menu.draw(self.screen)

        hint = self.small_font.render(
            ("N - Next Level   " if has_next else "") + "M - Main Menu",
            True, (140, 120, 160))
        self.screen.blit(hint, hint.get_rect(center=(cx, panel_r.bottom - 14)))

    def handle_level_complete_event(self, event, has_next):
        """Returns: 'next', 'menu', or None."""
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_n and has_next:
                return "next"
            if event.key == pygame.K_m:
                return "menu"

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if has_next and self._lc_next.rect.collidepoint(event.pos):
                if self.snd_click:
                    self.snd_click.play()
                return "next"
            if self._lc_menu.rect.collidepoint(event.pos):
                if self.snd_click:
                    self.snd_click.play()
                return "menu"
        return None
