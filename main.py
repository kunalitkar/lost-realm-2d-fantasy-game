"""
Lost Realm - clean core rebuild.

Architecture:
    Animation  - holds frames + plays them on a fixed timer
    Player     - movement, gravity, AABB collision, animation state machine
    TileMap    - grid-based level with culled rendering
    Camera     - smooth follow, clamped to level bounds
    Game       - main loop, wires everything together

Design rules followed:
    - Collision uses separated-axis AABB (move X, resolve X; move Y, resolve Y).
      This is what eliminates the jitter / shaking on tiles.
    - Animation only resets frame index when the *state* changes,
      so flicker between idle <-> run is impossible.
    - Update and draw are kept separate.
    - Camera offset is applied once per frame in draw().
"""

import pygame
import sys
import os
import random
import importlib.util
from ui import GameState, Settings, Button, MenuRenderer

# ------------------------------------------------------------------ #
#  CONFIG                                                            #
# ------------------------------------A------------------------------ #
WIDTH, HEIGHT = 960, 640
FPS           = 60

TILE_SIZE     = 32
GRAVITY       = 0.6
JUMP_STRENGTH = -12
MOVE_SPEED    = 2
RUN_SPEED     = 4
MAX_FALL      = 14

PLAYER_W, PLAYER_H = 28, 56
SPRITE_W, SPRITE_H = 96, 96

ASSETS = "assets"

ENEMY_W, ENEMY_H               = 36, 68
ENEMY_SPRITE_W, ENEMY_SPRITE_H = 110, 130
ENEMY_SPEED                    = 1.5
ENEMY_DETECT_RANGE             = 300
ENEMY_ATTACK_RANGE             = 40
ENEMY_MAX_HEALTH               = 100
ENEMY_ATTACK_DAMAGE            = 20
ENEMY_ATTACK_COOLDOWN_MS       = 1200
TILE_ENEMY_SPAWNER             = 26
TILE_PLAYER_SPAWNER            = 27

SOLID_TILES = frozenset(range(1, 19))

PLAYER_MAX_HEALTH   = 100
PLAYER_ATTACK_RANGE = 64
PLAYER_ATTACK_DAMAGE= 25
PLAYER_INVINCIBLE_MS= 600

FLASH_DURATION_MS      = 150
KNOCKBACK_SPEED        = 6
PLAYER_KNOCKBACK       = 5
SCREEN_SHAKE_INTENSITY = 4
SCREEN_SHAKE_DURATION  = 180

DASH_SPEED        = 14
DASH_DURATION_MS  = 380
DASH_COOLDOWN_MS  = 1000
DASH_DAMAGE       = 15


# ------------------------------------------------------------------ #
#  ANIMATION                                                         #
# ------------------------------------------------------------------ #
class Animation:
    def __init__(self, frames, frame_duration_ms=100, loop=True):
        self.frames   = frames
        self.duration = frame_duration_ms
        self.loop     = loop
        self.index    = 0
        self.timer    = 0
        self.done     = False

    def reset(self):
        self.index = 0
        self.timer = 0
        self.done  = False

    def update(self, dt_ms):
        if self.done:
            return
        self.timer += dt_ms
        while self.timer >= self.duration:
            self.timer -= self.duration
            self.index += 1
            if self.index >= len(self.frames):
                if self.loop:
                    self.index = 0
                else:
                    self.index = len(self.frames) - 1
                    self.done  = True
                    break

    def image(self):
        return self.frames[self.index]


def load_strip(path, frame_w, frame_h, scale_to):
    sheet = pygame.image.load(path).convert_alpha()
    n     = sheet.get_width() // frame_w
    out   = []
    for i in range(n):
        sub = sheet.subsurface(pygame.Rect(i * frame_w, 0, frame_w, frame_h))
        out.append(pygame.transform.scale(sub, scale_to))
    return out


def draw_health_bar(surf, x, y, w, h, current, maximum,
                    fg=(220, 50, 50), bg=(60, 20, 20)):
    pygame.draw.rect(surf, bg, (x, y, w, h))
    fill = int(w * max(0, current) / maximum)
    if fill:
        pygame.draw.rect(surf, fg, (x, y, fill, h))
    pygame.draw.rect(surf, (180, 180, 180), (x, y, w, h), 1)


# ------------------------------------------------------------------ #
#  DAMAGE TEXT                                                       #
# ------------------------------------------------------------------ #
class DamageText:
    """Floating damage number that rises and fades out. World-space coords."""

    def __init__(self, wx, wy, text, color=(255, 80, 80)):
        self.wx    = float(wx)
        self.wy    = float(wy)
        self.text  = text
        self.color = color
        self.life  = 900
        self.timer = self.life

    def update(self, dt_ms):
        self.timer -= dt_ms
        self.wy    -= 1.2

    @property
    def alive(self):
        return self.timer > 0

    def draw(self, surf, camera, font):
        alpha = max(0, int(255 * self.timer / self.life))
        img   = font.render(self.text, True, self.color)
        img.set_alpha(alpha)
        surf.blit(img, (int(self.wx) - int(camera.x), int(self.wy) - int(camera.y)))


# ------------------------------------------------------------------ #
#  PLAYER                                                            #
# ------------------------------------------------------------------ #
class Player:
    IDLE, WALK, RUN, JUMP, ATTACK, ATTACK2, DASH = "idle", "walk", "run", "jump", "attack", "attack2", "dash"

    def __init__(self, x, y):
        self.rect         = pygame.Rect(x, y, PLAYER_W, PLAYER_H)
        self.vx           = 0.0
        self.vy           = 0.0
        self.on_ground    = False
        self.facing_right = True
        self.health         = PLAYER_MAX_HEALTH
        self._invincible_ms = 0
        self._attack_dealt  = False
        self._attack2_dealt = False
        self._flash_timer   = 0
        self._kbx           = 0.0

        # Combo: queue next attack while current is playing
        self._combo_queued  = False

        # Dash state
        self._dashing        = False
        self._dash_timer     = 0      # ms remaining in dash
        self._dash_cooldown  = 0      # ms until next dash allowed
        self._dash_vx        = 0.0
        self._dash_dealt     = False  # one damage event per dash

        size = (SPRITE_W, SPRITE_H)
        self.anims = {
            self.IDLE:    Animation(load_strip(f"{ASSETS}/Player/Idle.png",     128, 128, size), 100),
            self.WALK:    Animation(load_strip(f"{ASSETS}/Player/Walk.png",     128, 128, size),  80),
            self.RUN:     Animation(load_strip(f"{ASSETS}/Player/Run.png",      128, 128, size),  65),
            self.JUMP:    Animation(load_strip(f"{ASSETS}/Player/Jump.png",     128, 128, size),  80, loop=False),
            self.ATTACK:  Animation(load_strip(f"{ASSETS}/Player/Attack_1.png", 128, 128, size),  70, loop=False),
            self.ATTACK2: Animation(load_strip(f"{ASSETS}/Player/Attack_2.png", 128, 128, size),  70, loop=False),
            self.DASH:    Animation(load_strip(f"{ASSETS}/Player/Dash.png",     128, 128, size),  55, loop=False),
        }
        self.state     = self.IDLE
        self.attacking = False

    def set_state(self, new_state):
        if self.state == new_state:
            return
        self.state = new_state
        self.anims[new_state].reset()

    def pick_state(self, keys=None):
        # Dash takes priority until it finishes
        if self._dashing:
            if self.anims[self.DASH].done:
                self._dashing = False
            else:
                return
        if self.attacking:
            # Combo: Attack_1 done → chain to Attack_2 if queued
            if self.state == self.ATTACK and self.anims[self.ATTACK].done:
                if self._combo_queued:
                    self._combo_queued  = False
                    self._attack2_dealt = False
                    self.set_state(self.ATTACK2)
                    return
                else:
                    self.attacking = False
            elif self.state == self.ATTACK2 and self.anims[self.ATTACK2].done:
                self.attacking      = False
                self._combo_queued  = False
            else:
                return
        if not self.on_ground:
            self.set_state(self.JUMP)
        elif abs(self.vx) > 0.1:
            running = keys and (keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT])
            self.set_state(self.RUN if running else self.WALK)
        else:
            self.set_state(self.IDLE)

    def start_attack(self):
        """Start Attack_1, or queue Attack_2 if Attack_1 is already playing."""
        if self._dashing:
            return
        if not self.attacking:
            self.attacking      = True
            self._attack_dealt  = False
            self._combo_queued  = False
            self.set_state(self.ATTACK)
        elif self.state == self.ATTACK and not self.anims[self.ATTACK].done:
            # Queue the second hit
            self._combo_queued = True

    def start_dash(self):
        """Trigger a dash in the facing direction (with cooldown)."""
        if self._dash_cooldown > 0 or self._dashing:
            return False
        self._dashing       = True
        self._dash_timer    = DASH_DURATION_MS
        self._dash_cooldown = DASH_COOLDOWN_MS
        self._dash_vx       = DASH_SPEED if self.facing_right else -DASH_SPEED
        self._dash_dealt    = False
        self.attacking      = False
        self._combo_queued  = False
        self.set_state(self.DASH)
        return True

    def take_hit(self, damage, knockback_dir=0):
        """Returns True if damage landed (False during invincibility window)."""
        if self._invincible_ms > 0:
            return False
        self.health         = max(0, self.health - damage)
        self._invincible_ms = PLAYER_INVINCIBLE_MS
        self._flash_timer   = FLASH_DURATION_MS
        self._kbx           = knockback_dir * PLAYER_KNOCKBACK
        self.vy             = -3
        return True

    @property
    def attack_rect(self):
        if self.facing_right:
            return pygame.Rect(self.rect.right, self.rect.top, PLAYER_ATTACK_RANGE, PLAYER_H)
        return pygame.Rect(self.rect.left - PLAYER_ATTACK_RANGE, self.rect.top, PLAYER_ATTACK_RANGE, PLAYER_H)

    def jump(self):
        if self.on_ground:
            self.vy        = JUMP_STRENGTH
            self.on_ground = False

    def update(self, dt_ms, keys, tilemap):
        if self._invincible_ms > 0:
            self._invincible_ms -= dt_ms
        if self._flash_timer > 0:
            self._flash_timer -= dt_ms
        if self._dash_cooldown > 0:
            self._dash_cooldown -= dt_ms

        if self._dashing:
            # During dash: override vx with dash velocity, ignore player input
            self._dash_timer -= dt_ms
            self.vx = self._dash_vx
            if self._dash_timer <= 0:
                self._dash_timer = 0
                self._dashing    = False
        else:
            self.vx = 0
            running = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]
            speed = RUN_SPEED if running else MOVE_SPEED
            if keys[pygame.K_a] or keys[pygame.K_LEFT]:
                self.vx = -speed
                self.facing_right = False
            if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
                self.vx = speed
                self.facing_right = True

        # knockback decays and is added on top of input velocity
        self.vx   += self._kbx
        self._kbx *= 0.65
        if abs(self._kbx) < 0.2:
            self._kbx = 0.0

        self.vy += GRAVITY
        if self.vy > MAX_FALL:
            self.vy = MAX_FALL

        self.rect.x += int(self.vx)
        self._resolve_axis(tilemap, axis_x=True)

        self.rect.y += int(self.vy) if self.vy <= 0 else max(1, int(self.vy))
        self.on_ground = False
        self._resolve_axis(tilemap, axis_x=False)

        self.pick_state(keys)
        self.anims[self.state].update(dt_ms)

    def _resolve_axis(self, tilemap, axis_x):
        for tile_rect in tilemap.solid_rects_around(self.rect):
            if not self.rect.colliderect(tile_rect):
                continue
            if axis_x:
                if self.vx > 0:
                    self.rect.right = tile_rect.left
                elif self.vx < 0:
                    self.rect.left = tile_rect.right
                self.vx = 0
            else:
                if self.vy > 0:
                    self.rect.bottom = tile_rect.top
                    self.on_ground   = True
                elif self.vy < 0:
                    self.rect.top = tile_rect.bottom
                self.vy = 0

    def draw(self, surf, camera):
        img = self.anims[self.state].image()
        if not self.facing_right:
            img = pygame.transform.flip(img, True, False)
        draw_x = self.rect.centerx - SPRITE_W // 2 - int(camera.x)
        draw_y = self.rect.bottom  - SPRITE_H      - int(camera.y) + 4
        surf.blit(img, (draw_x, draw_y))
        if self._flash_timer > 0:
            flash = img.copy()
            flash.fill((180, 80, 80), special_flags=pygame.BLEND_ADD)
            surf.blit(flash, (draw_x, draw_y))


# ------------------------------------------------------------------ #
#  ENEMY                                                             #
# ------------------------------------------------------------------ #
class Enemy:
    IDLE, WALK, ATTACK, HURT, DEAD = "idle", "walk", "attack", "hurt", "dead"

    def __init__(self, x, y):
        self.rect             = pygame.Rect(x, y, ENEMY_W, ENEMY_H)
        self.vx               = 0.0
        self.vy               = 0.0
        self.on_ground        = False
        self.facing_right     = True
        self.health           = ENEMY_MAX_HEALTH
        self._hurting         = False
        self._attack_cooldown = 0
        self._flash_timer     = 0
        self._kbx             = 0.0

        size   = (ENEMY_SPRITE_W, ENEMY_SPRITE_H)
        folder = f"{ASSETS}/Knight_1"
        self.anims = {
            self.IDLE:   Animation(load_strip(f"{folder}/Idle.png",      128, 128, size), 120),
            self.WALK:   Animation(load_strip(f"{folder}/Walk.png",      128, 128, size),  90),
            self.ATTACK: Animation(load_strip(f"{folder}/Attack 1.png",  128, 128, size),  80, loop=False),
            self.HURT:   Animation(load_strip(f"{folder}/Hurt.png",      128, 128, size),  80, loop=False),
            self.DEAD:   Animation(load_strip(f"{folder}/Dead.png",      128, 128, size), 100, loop=False),
        }
        self.state = self.IDLE

    def set_state(self, new):
        if self.state == new:
            return
        self.state = new
        self.anims[new].reset()

    def _pick_state(self, dist):
        if self.state == self.DEAD:
            return
        if self._hurting:
            if self.anims[self.HURT].done:
                self._hurting = False
            else:
                return
        if self.state == self.ATTACK:
            if self.anims[self.ATTACK].done:
                self.anims[self.ATTACK].reset()
            else:
                return
        if dist <= ENEMY_ATTACK_RANGE:
            self.set_state(self.ATTACK)
        elif dist <= ENEMY_DETECT_RANGE:
            self.set_state(self.WALK)
        else:
            self.set_state(self.IDLE)

    def take_hit(self, damage=PLAYER_ATTACK_DAMAGE, knockback_dir=0):
        """Returns True if damage landed."""
        if self.state == self.DEAD:
            return False
        self.health       = max(0, self.health - damage)
        self._flash_timer = FLASH_DURATION_MS
        self._kbx         = knockback_dir * KNOCKBACK_SPEED
        if self.health <= 0:
            self.set_state(self.DEAD)
        else:
            self._hurting = True
            self.set_state(self.HURT)
        return True

    @property
    def is_dead(self):
        return self.state == self.DEAD and self.anims[self.DEAD].done

    def update(self, dt_ms, player_rect, tilemap):
        if self.is_dead:
            return

        if self._attack_cooldown > 0:
            self._attack_cooldown -= dt_ms
        if self._flash_timer > 0:
            self._flash_timer -= dt_ms

        dx   = player_rect.centerx - self.rect.centerx
        dist = abs(dx)

        if dx > 0:
            self.facing_right = True
        elif dx < 0:
            self.facing_right = False

        self._pick_state(dist)

        if self.state == self.WALK:
            self.vx = ENEMY_SPEED if dx > 0 else -ENEMY_SPEED
        else:
            self.vx = 0.0

        # knockback overrides walk velocity while active
        if abs(self._kbx) > 0.2:
            self.vx   = self._kbx
            self._kbx *= 0.65
        else:
            self._kbx = 0.0

        # edge detection: stop before walking off a platform
        if self.state == self.WALK and self.on_ground and self._kbx == 0.0:
            look_x   = (self.rect.right + 1) if self.vx > 0 else (self.rect.left - 2)
            look_col = look_x // TILE_SIZE
            look_row = (self.rect.bottom + 1) // TILE_SIZE
            if not tilemap.is_solid(look_col, look_row):
                self.vx = 0.0
                self.set_state(self.IDLE)

        self.vy += GRAVITY
        if self.vy > MAX_FALL:
            self.vy = MAX_FALL

        self.rect.x += int(self.vx)
        self._resolve_axis(tilemap, axis_x=True)

        self.rect.y += int(self.vy) if self.vy <= 0 else max(1, int(self.vy))
        self.on_ground = False
        self._resolve_axis(tilemap, axis_x=False)

        self.anims[self.state].update(dt_ms)

    def _resolve_axis(self, tilemap, axis_x):
        for tile_rect in tilemap.solid_rects_around(self.rect):
            if not self.rect.colliderect(tile_rect):
                continue
            if axis_x:
                if self.vx > 0:
                    self.rect.right = tile_rect.left
                elif self.vx < 0:
                    self.rect.left = tile_rect.right
                self.vx = 0
            else:
                if self.vy > 0:
                    self.rect.bottom = tile_rect.top
                    self.on_ground   = True
                elif self.vy < 0:
                    self.rect.top = tile_rect.bottom
                self.vy = 0

    def draw(self, surf, camera):
        img = self.anims[self.state].image()
        if not self.facing_right:
            img = pygame.transform.flip(img, True, False)
        draw_x = self.rect.centerx - ENEMY_SPRITE_W // 2 - int(camera.x)
        draw_y = self.rect.bottom  - ENEMY_SPRITE_H      - int(camera.y) + 4
        surf.blit(img, (draw_x, draw_y))
        if self._flash_timer > 0:
            flash = img.copy()
            flash.fill((180, 80, 80), special_flags=pygame.BLEND_ADD)
            surf.blit(flash, (draw_x, draw_y))
        if self.state != self.DEAD:
            bar_w = 48
            bar_x = self.rect.centerx - bar_w // 2 - int(camera.x) - 10
            bar_y = self.rect.top - int(camera.y) - 10
            draw_health_bar(surf, bar_x, bar_y, bar_w, 6,
                            self.health, ENEMY_MAX_HEALTH)


def extract_spawns(tilemap):
    enemies      = []
    player_start = None
    for r in range(tilemap.rows):
        for c in range(tilemap.cols):
            tid = tilemap.grid[r][c]
            if tid == TILE_ENEMY_SPAWNER:
                enemies.append(Enemy(c * TILE_SIZE, r * TILE_SIZE))
                tilemap.grid[r][c] = 0
            elif tid == TILE_PLAYER_SPAWNER:
                if player_start is None:
                    player_start = (c * TILE_SIZE, r * TILE_SIZE)
                tilemap.grid[r][c] = 0
    return enemies, player_start


# ------------------------------------------------------------------ #
#  TILEMAP                                                           #
# ------------------------------------------------------------------ #
TILE_SOURCES = {
     1: f"{ASSETS}/tiles/grass/0.jpg",
     2: f"{ASSETS}/tiles/grass/1.jpg",
     3: f"{ASSETS}/tiles/grass/2.jpg",
     4: f"{ASSETS}/tiles/grass/3.jpg",
     5: f"{ASSETS}/tiles/grass/4.jpg",
     6: f"{ASSETS}/tiles/grass/5.jpg",
     7: f"{ASSETS}/tiles/grass/6.jpg",
     8: f"{ASSETS}/tiles/grass/7.jpg",
     9: f"{ASSETS}/tiles/grass/8.jpg",
    10: f"{ASSETS}/tiles/stone/0.jpg",
    11: f"{ASSETS}/tiles/stone/1.jpg",
    12: f"{ASSETS}/tiles/stone/2.jpg",
    13: f"{ASSETS}/tiles/stone/3.jpg",
    14: f"{ASSETS}/tiles/stone/4.jpg",
    15: f"{ASSETS}/tiles/stone/5.jpg",
    16: f"{ASSETS}/tiles/stone/6.jpg",
    17: f"{ASSETS}/tiles/stone/7.jpg",
    18: f"{ASSETS}/tiles/stone/8.jpg",
    19: f"{ASSETS}/tiles/decor/0.jpg",
    20: f"{ASSETS}/tiles/decor/1.jpg",
    21: f"{ASSETS}/tiles/decor/2.jpg",
    22: f"{ASSETS}/tiles/decor/3.jpg",
    23: f"{ASSETS}/tiles/large_decor/0.jpg",
    24: f"{ASSETS}/tiles/large_decor/1.jpg",
    25: f"{ASSETS}/tiles/large_decor/2.jpg",
}


class TileMap:
    def __init__(self, grid):
        self.grid    = grid
        self.rows    = len(grid)
        self.cols    = len(grid[0])
        self.pixel_w = self.cols * TILE_SIZE
        self.pixel_h = self.rows * TILE_SIZE

        self.images = {}
        for tid, path in TILE_SOURCES.items():
            img = pygame.image.load(path).convert()
            scaled = pygame.transform.scale(img, (TILE_SIZE, TILE_SIZE))
            scaled.set_colorkey((0, 0, 0))
            self.images[tid] = scaled

    def is_solid(self, col, row):
        if 0 <= col < self.cols and 0 <= row < self.rows:
            return self.grid[row][col] in SOLID_TILES
        return False

    def solid_rects_around(self, rect):
        c1 = rect.left   // TILE_SIZE - 1
        c2 = rect.right  // TILE_SIZE + 1
        r1 = rect.top    // TILE_SIZE - 1
        r2 = rect.bottom // TILE_SIZE + 1
        for r in range(r1, r2 + 1):
            for c in range(c1, c2 + 1):
                if self.is_solid(c, r):
                    yield pygame.Rect(c * TILE_SIZE, r * TILE_SIZE, TILE_SIZE, TILE_SIZE)

    def draw(self, surf, camera):
        cx, cy = int(camera.x), int(camera.y)
        c1 = max(0, cx // TILE_SIZE)
        c2 = min(self.cols, (cx + WIDTH)  // TILE_SIZE + 1)
        r1 = max(0, cy // TILE_SIZE)
        r2 = min(self.rows, (cy + HEIGHT) // TILE_SIZE + 1)
        for r in range(r1, r2):
            for c in range(c1, c2):
                tid = self.grid[r][c]
                if tid and tid in self.images:
                    surf.blit(self.images[tid], (c * TILE_SIZE - cx, r * TILE_SIZE - cy))


# ------------------------------------------------------------------ #
#  CAMERA                                                            #
# ------------------------------------------------------------------ #
class Camera:
    def __init__(self, level_w, level_h, smoothing=0.12):
        self.x         = 0
        self.y         = 0
        self.level_w   = level_w
        self.level_h   = level_h
        self.smoothing = smoothing

    def update(self, target_rect):
        target_x = target_rect.centerx - WIDTH  // 2
        target_y = target_rect.centery - HEIGHT // 2
        self.x += (target_x - self.x) * self.smoothing
        self.y += (target_y - self.y) * self.smoothing
        self.x = max(0, min(self.x, self.level_w - WIDTH))
        self.y = max(0, min(self.y, self.level_h - HEIGHT))


# ------------------------------------------------------------------ #
#  LEVEL LOADING                                                     #
# ------------------------------------------------------------------ #
_LEVEL_DATA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "level_data.py")


def load_level():
    if os.path.exists(_LEVEL_DATA_PATH):
        try:
            spec = importlib.util.spec_from_file_location("level_data", _LEVEL_DATA_PATH)
            mod  = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return [list(row) for row in mod.LEVEL]
        except Exception as e:
            print(f"[load_level] Could not read level_data.py: {e}")
    return _fallback_level()


def _fallback_level():
    cols, rows = 50, 19
    g = [[0] * cols for _ in range(rows)]
    for c in range(cols):
        g[16][c] = 2
        g[17][c] = 5
        g[18][c] = 5
    g[15][17] = TILE_ENEMY_SPAWNER
    g[15][10] = TILE_PLAYER_SPAWNER
    return g


# ------------------------------------------------------------------ #
#  GAME                                                              #
# ------------------------------------------------------------------ #
class Game:
    def __init__(self):
        pygame.init()
        pygame.mixer.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.SCALED, vsync=1)
        pygame.display.set_caption("Lost Realm")
        self.clock    = pygame.time.Clock()
        self.font     = pygame.font.SysFont(None, 24)
        self.big_font = pygame.font.SysFont(None, 72)
        self.med_font = pygame.font.SysFont(None, 40)

        # --- gameplay sounds ---
        self.snd_run        = pygame.mixer.Sound(f"{ASSETS}/sounds/run.wav")
        self.snd_sword      = pygame.mixer.Sound(f"{ASSETS}/sounds/sword.wav")
        self.snd_enemy_hurt = pygame.mixer.Sound(f"{ASSETS}/sounds/enemy_hurt.wav")
        self.snd_jump       = pygame.mixer.Sound(f"{ASSETS}/sounds/jump.wav")
        self.snd_dash       = pygame.mixer.Sound(f"{ASSETS}/sounds/dash.mp3")
        self.snd_game_begin = pygame.mixer.Sound(f"{ASSETS}/sounds/game_begin.mp3")
        self.snd_defeat     = pygame.mixer.Sound(f"{ASSETS}/sounds/defeat.mp3")
        self.snd_win        = pygame.mixer.Sound(f"{ASSETS}/sounds/win.mp3")
        self.snd_run.set_volume(0.3)
        self.snd_jump.set_volume(2)
        self.snd_dash.set_volume(0.8)
        self.snd_game_begin.set_volume(0.9)
        self.snd_defeat.set_volume(0.9)
        self.snd_win.set_volume(2)
        self._run_playing = False
        self._game_begin_channel = None  # tracks the intro sting so bg music can resume

        # --- UI sounds ---
        self.snd_btn_hover = pygame.mixer.Sound(f"{ASSETS}/sounds/button_hover.mp3")
        self.snd_btn_click = pygame.mixer.Sound(f"{ASSETS}/sounds/button_click.mp3")
        self.snd_btn_hover.set_volume(0.4)
        self.snd_btn_click.set_volume(0.7)

        # all sfx sounds for volume control
        self._all_sfx = [
            self.snd_run, self.snd_sword, self.snd_enemy_hurt,
            self.snd_jump, self.snd_dash, self.snd_game_begin, self.snd_defeat,
            self.snd_win, self.snd_btn_hover, self.snd_btn_click,
        ]

        bg_path = f"{ASSETS}/Objects/2 Background/Day/Background.png"
        if os.path.exists(bg_path):
            bg = pygame.image.load(bg_path).convert()
            self.background = pygame.transform.scale(bg, (WIDTH, HEIGHT))
        else:
            self.background = None

        # --- settings & UI ---
        self.settings = Settings()

        # --- background music (streams, loops forever) ---
        pygame.mixer.music.load(f"{ASSETS}/sounds/bg_sound.mp3")
        pygame.mixer.music.set_volume(self.settings.music_volume)
        pygame.mixer.music.play(-1)

        self.menu     = MenuRenderer(
            self.screen, self.settings,
            snd_hover=self.snd_btn_hover,
            snd_click=self.snd_btn_click,
            background=self.background,
        )

        self.scene            = GameState.MAIN_MENU
        self._shake_timer     = 0
        self._shake_intensity = 0
        self._settings_origin = GameState.MAIN_MENU  # where to return after settings
        self._init_level()
        self.running = True

    def _init_level(self):
        """(Re-)initialize all game objects. Call on start and restart."""
        if hasattr(self, "snd_run") and getattr(self, "_run_playing", False):
            self.snd_run.stop()
            self._run_playing = False
        self.tilemap              = TileMap(load_level())
        self.enemies, _start      = extract_spawns(self.tilemap)
        self.player               = Player(*(_start or (64, 64)))
        self.camera               = Camera(self.tilemap.pixel_w, self.tilemap.pixel_h)
        self.damage_texts         = []
        self._initial_enemy_count = len(self.enemies)
        self._shake_timer         = 0
        self._shake_intensity     = 0
        self._defeat_played       = False
        self._win_played          = False

    def _shake(self, intensity=SCREEN_SHAKE_INTENSITY, duration=SCREEN_SHAKE_DURATION):
        self._shake_intensity = intensity
        self._shake_timer     = duration

    def _draw_overlay(self, title, subtitle, title_color, sub_color):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 160))
        self.screen.blit(overlay, (0, 0))
        t = self.big_font.render(title, True, title_color)
        s = self.med_font.render(subtitle, True, sub_color)
        self.screen.blit(t, t.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 40)))
        self.screen.blit(s, s.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 40)))

    def _go_settings(self, origin):
        """Switch to settings and remember where to come back."""
        self._settings_origin = origin
        self.scene = GameState.SETTINGS

    def handle_events(self):
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                self.running = False

            # ---- MAIN MENU ----
            elif self.scene == GameState.MAIN_MENU:
                action = self.menu.handle_main_menu_event(e)
                if action == "start":
                    self._init_level()
                    self.scene = GameState.PLAYING
                    pygame.mixer.music.pause()
                    self._game_begin_channel = self.snd_game_begin.play()
                elif action == "settings":
                    self._go_settings(GameState.MAIN_MENU)
                elif action == "quit":
                    self.running = False

            # ---- SETTINGS ----
            elif self.scene == GameState.SETTINGS:
                result = self.menu.handle_settings_event(e, self.screen, self._all_sfx)
                if result in ("back", None) and result == "back":
                    self.scene = self._settings_origin
                elif result == "fs_toggled":
                    self.screen = self.menu.screen  # surface may be recreated

            # ---- PAUSED ----
            elif self.scene == GameState.PAUSED:
                action = self.menu.handle_pause_event(e)
                if action == "resume":
                    self.scene = GameState.PLAYING
                elif action == "settings":
                    self._go_settings(GameState.PAUSED)
                elif action == "main_menu":
                    if self._run_playing:
                        self.snd_run.stop()
                        self._run_playing = False
                    self.scene = GameState.MAIN_MENU

            # ---- PLAYING ----
            elif self.scene == GameState.PLAYING:
                if e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_ESCAPE:
                        self.scene = GameState.PAUSED
                    elif e.key in (pygame.K_SPACE, pygame.K_UP):
                        if self.player.on_ground:
                            self.snd_jump.play()
                        self.player.jump()
                    elif e.key in (pygame.K_j, pygame.K_x):
                        self.player.start_attack()
                        self.snd_sword.play()
                    elif e.key == pygame.K_c:
                        if self.player.start_dash():
                            self.snd_dash.play()

            # ---- GAME OVER / WIN ----
            elif self.scene in (GameState.GAME_OVER, GameState.WIN):
                if e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_r:
                        self._init_level()
                        self.scene = GameState.PLAYING
                        pygame.mixer.music.pause()
                        self._game_begin_channel = self.snd_game_begin.play()
                    elif e.key == pygame.K_m:
                        pygame.mixer.music.unpause()
                        self.scene = GameState.MAIN_MENU

    def update(self, dt_ms):
        # Resume bg music once the game-begin sting finishes
        if self._game_begin_channel and not self._game_begin_channel.get_busy():
            self._game_begin_channel = None
            pygame.mixer.music.unpause()

        if self.scene != GameState.PLAYING:
            return

        if self._shake_timer > 0:
            self._shake_timer -= dt_ms

        keys = pygame.key.get_pressed()
        self.player.update(dt_ms, keys, self.tilemap)
        self.camera.update(self.player.rect)
        for enemy in self.enemies:
            enemy.update(dt_ms, self.player.rect, self.tilemap)

        # Attack_1 hits enemies — one damage event per attack animation
        if self.player.attacking and self.player.state == Player.ATTACK and not self.player._attack_dealt:
            ar = self.player.attack_rect
            for enemy in self.enemies:
                if ar.colliderect(enemy.rect):
                    kb_dir = 1 if self.player.facing_right else -1
                    if enemy.take_hit(PLAYER_ATTACK_DAMAGE, knockback_dir=kb_dir):
                        self.snd_enemy_hurt.play()
                        self.damage_texts.append(
                            DamageText(enemy.rect.centerx, enemy.rect.top - 10,
                                       f"-{PLAYER_ATTACK_DAMAGE}"))
                        self._shake(3, 120)
            self.player._attack_dealt = True

        # Attack_2 (combo hit) — separate damage gate
        if self.player.attacking and self.player.state == Player.ATTACK2 and not self.player._attack2_dealt:
            ar = self.player.attack_rect
            for enemy in self.enemies:
                if ar.colliderect(enemy.rect):
                    kb_dir = 1 if self.player.facing_right else -1
                    if enemy.take_hit(PLAYER_ATTACK_DAMAGE, knockback_dir=kb_dir):
                        self.snd_enemy_hurt.play()
                        self.damage_texts.append(
                            DamageText(enemy.rect.centerx, enemy.rect.top - 10,
                                       f"-{PLAYER_ATTACK_DAMAGE}", color=(255, 140, 0)))
                        self._shake(4, 140)
            self.player._attack2_dealt = True

        # Dash hits enemies — one damage event per dash (mid-dash collision)
        if self.player._dashing and not self.player._dash_dealt:
            for enemy in self.enemies:
                if self.player.rect.colliderect(enemy.rect):
                    kb_dir = 1 if self.player.facing_right else -1
                    if enemy.take_hit(DASH_DAMAGE, knockback_dir=kb_dir):
                        self.snd_enemy_hurt.play()
                        self.damage_texts.append(
                            DamageText(enemy.rect.centerx, enemy.rect.top - 10,
                                       f"-{DASH_DAMAGE}", color=(100, 200, 255)))
                        self._shake(2, 90)
            self.player._dash_dealt = True

        # enemies deal damage to player — gated by per-enemy cooldown
        for enemy in self.enemies:
            if (enemy.state == Enemy.ATTACK
                    and enemy._attack_cooldown <= 0
                    and enemy.rect.inflate(40, 10).colliderect(self.player.rect)):
                kb_dir = 1 if enemy.facing_right else -1
                if self.player.take_hit(ENEMY_ATTACK_DAMAGE, knockback_dir=kb_dir):
                    self.damage_texts.append(
                        DamageText(self.player.rect.centerx, self.player.rect.top - 10,
                                   f"-{ENEMY_ATTACK_DAMAGE}", color=(255, 200, 50)))
                    self._shake(4, 180)
                enemy._attack_cooldown = ENEMY_ATTACK_COOLDOWN_MS

        for txt in self.damage_texts:
            txt.update(dt_ms)
        self.damage_texts = [t for t in self.damage_texts if t.alive]

        self.enemies = [e for e in self.enemies if not e.is_dead]

        # run sound: loop only while sprinting (RUN state) on the ground
        moving = self.player.on_ground and self.player.state == Player.RUN
        if moving and not self._run_playing:
            self.snd_run.play(-1)
            self._run_playing = True
        elif not moving and self._run_playing:
            self.snd_run.stop()
            self._run_playing = False

        if self.player.health <= 0:
            if self.scene != GameState.GAME_OVER and not self._defeat_played:
                self.snd_defeat.play()
                self._defeat_played = True
            self.scene = GameState.GAME_OVER
        elif self._initial_enemy_count > 0 and len(self.enemies) == 0:
            if self.scene != GameState.WIN and not self._win_played:
                self.snd_win.play()
                self._win_played = True
            self.scene = GameState.WIN

    def draw(self):
        dt_ms = self.clock.get_time()

        # ---- MAIN MENU ----
        if self.scene == GameState.MAIN_MENU:
            self.menu.draw_main_menu(dt_ms)
            pygame.display.flip()
            return

        # ---- SETTINGS ----
        if self.scene == GameState.SETTINGS:
            self.menu.draw_settings_menu(dt_ms, self._all_sfx)
            pygame.display.flip()
            return

        # ---- PLAYING / PAUSED / GAMEOVER / WIN ----
        # shake
        shake_x = shake_y = 0
        if self._shake_timer > 0:
            shake_x = random.randint(-self._shake_intensity, self._shake_intensity)
            shake_y = random.randint(-self._shake_intensity, self._shake_intensity)

        old_cx, old_cy  = self.camera.x, self.camera.y
        self.camera.x  += shake_x
        self.camera.y  += shake_y

        if self.background:
            self.screen.blit(self.background, (0, 0))
        else:
            self.screen.fill((30, 30, 50))

        self.tilemap.draw(self.screen, self.camera)
        for enemy in self.enemies:
            enemy.draw(self.screen, self.camera)
        self.player.draw(self.screen, self.camera)

        for txt in self.damage_texts:
            txt.draw(self.screen, self.camera, self.font)

        # restore camera before HUD
        self.camera.x, self.camera.y = old_cx, old_cy

        fps = self.font.render(f"FPS: {int(self.clock.get_fps())}", True, (255, 255, 255))
        self.screen.blit(fps, (8, 8))

        if self.scene in (GameState.PLAYING, GameState.PAUSED):
            draw_health_bar(self.screen, 20, HEIGHT - 36, 200, 18,
                            self.player.health, PLAYER_MAX_HEALTH)
            hp_label = self.font.render(f"HP  {self.player.health}", True, (255, 255, 255))
            self.screen.blit(hp_label, (228, HEIGHT - 33))

        if self.scene == GameState.PAUSED:
            self.menu.draw_pause_menu(dt_ms)
        elif self.scene == GameState.GAME_OVER:
            self.menu.draw_gameover()
        elif self.scene == GameState.WIN:
            self.menu.draw_win()

        pygame.display.flip()

    def run(self):
        while self.running:
            dt_ms = self.clock.tick(FPS)
            self.handle_events()
            self.update(dt_ms)
            self.draw()
        pygame.quit()
        sys.exit()


if __name__ == "__main__":
    Game().run()
