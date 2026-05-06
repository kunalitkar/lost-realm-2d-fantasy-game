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
    MAIN_MENU = "main_menu"
    SETTINGS  = "settings"
    PLAYING   = "playing"
    PAUSED    = "paused"
    GAME_OVER = "gameover"
    WIN       = "win"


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
            flags = pygame.FULLSCREEN | pygame.SCALED if self.settings.fullscreen else pygame.SCALED
            new_screen = pygame.display.set_mode(
                (self.W, self.H), flags, vsync=1
            )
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
