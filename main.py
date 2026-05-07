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
from level_manager import LevelManager
from timer import LevelTimer, BestTimeManager

# ------------------------------------------------------------------ #
#  CONFIG                                                            #
# ------------------------------------------------------------------ #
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

PLAYER_MAX_HEALTH   = 400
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

# ---- Boss -------------------------------------------------------
BOSS_W, BOSS_H               = 56, 100
BOSS_SPRITE_W, BOSS_SPRITE_H = 200, 200
BOSS_SPEED                   = 2.0
BOSS_DETECT_RANGE            = 520
BOSS_ATTACK_RANGE            = 75
BOSS_MAX_HEALTH              = 500
BOSS_ATTACK_DAMAGE           = 35
BOSS_ATTACK_COOLDOWN_MS      = 2000
BOSS_KNOCKBACK_SPEED         = 1.0
TILE_BOSS_SPAWNER            = 106
BOSS_NAME                    = "Shadow Lord"
BOSS_FOLDER                  = f"{ASSETS}/Yamabushi_tengu(BOSS1)"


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


# ------------------------------------------------------------------ #
#  BOSS                                                              #
# ------------------------------------------------------------------ #
class Boss:
    IDLE    = "idle"
    WALK    = "walk"
    RUN     = "run"
    ATTACK  = "attack"
    ATTACK2 = "attack2"
    ATTACK3 = "attack3"
    HURT    = "hurt"
    DEAD    = "dead"

    def __init__(self, x, y):
        self.rect             = pygame.Rect(x, y, BOSS_W, BOSS_H)
        self.vx               = 0.0
        self.vy               = 0.0
        self.on_ground        = False
        self.facing_right     = True
        self.health           = BOSS_MAX_HEALTH
        self._hurting         = False
        self._attack_cooldown = 0
        self._flash_timer     = 0
        self._kbx             = 0.0
        self._activated       = False
        self._phase2          = False
        self._attack_dealt    = False

        size = (BOSS_SPRITE_W, BOSS_SPRITE_H)
        f    = BOSS_FOLDER
        self.anims = {
            self.IDLE:    Animation(load_strip(f"{f}/Idle.png",     128, 128, size), 140),
            self.WALK:    Animation(load_strip(f"{f}/Walk.png",     128, 128, size),  90),
            self.RUN:     Animation(load_strip(f"{f}/Run.png",      128, 128, size),  60),
            self.ATTACK:  Animation(load_strip(f"{f}/Attack_1.png", 128, 128, size),  80, loop=False),
            self.ATTACK2: Animation(load_strip(f"{f}/Attack_2.png", 128, 128, size),  75, loop=False),
            self.ATTACK3: Animation(load_strip(f"{f}/Attack_3.png", 128, 128, size),  70, loop=False),
            self.HURT:    Animation(load_strip(f"{f}/Hurt.png",     128, 128, size),  80, loop=False),
            self.DEAD:    Animation(load_strip(f"{f}/Dead.png",     128, 128, size), 110, loop=False),
        }
        self.state = self.IDLE

    def set_state(self, new):
        if self.state == new:
            return
        self.state = new
        self.anims[new].reset()

    def _pick_next_attack(self):
        if not self._phase2:
            return self.ATTACK
        return random.choice([self.ATTACK, self.ATTACK, self.ATTACK2, self.ATTACK3])

    def _pick_state(self, dist):
        if self.state == self.DEAD:
            return
        if self._hurting:
            if self.anims[self.HURT].done:
                self._hurting = False
            else:
                return
        if self.state in (self.ATTACK, self.ATTACK2, self.ATTACK3):
            if self.anims[self.state].done:
                self._attack_dealt    = False
                cooldown = int(BOSS_ATTACK_COOLDOWN_MS * (0.65 if self._phase2 else 1.0))
                self._attack_cooldown = cooldown
                self.anims[self.state].reset()
            else:
                return
        if dist <= BOSS_ATTACK_RANGE and self._attack_cooldown <= 0:
            self.set_state(self._pick_next_attack())
            self._attack_dealt = False
        elif dist <= BOSS_DETECT_RANGE:
            self.set_state(self.RUN if self._phase2 else self.WALK)
        else:
            self.set_state(self.IDLE)

    def take_hit(self, damage, knockback_dir=0):
        if self.state == self.DEAD:
            return False
        self.health       = max(0, self.health - damage)
        self._flash_timer = FLASH_DURATION_MS
        self._kbx         = knockback_dir * BOSS_KNOCKBACK_SPEED
        if not self._phase2 and self.health <= BOSS_MAX_HEALTH // 2:
            self._phase2 = True
        if self.health <= 0:
            self.set_state(self.DEAD)
        else:
            self._hurting = True
            self.set_state(self.HURT)
        return True

    @property
    def is_dead(self):
        return self.state == self.DEAD and self.anims[self.DEAD].done

    @property
    def is_attacking(self):
        return self.state in (self.ATTACK, self.ATTACK2, self.ATTACK3)

    @property
    def attack_rect(self):
        r = BOSS_ATTACK_RANGE + 24
        if self.facing_right:
            return pygame.Rect(self.rect.right, self.rect.top - 10, r, BOSS_H + 20)
        return pygame.Rect(self.rect.left - r, self.rect.top - 10, r, BOSS_H + 20)

    def update(self, dt_ms, player_rect, tilemap):
        if self.is_dead:
            self.anims[self.DEAD].update(dt_ms)
            return

        if self._attack_cooldown > 0:
            self._attack_cooldown -= dt_ms
        if self._flash_timer > 0:
            self._flash_timer -= dt_ms

        dx   = player_rect.centerx - self.rect.centerx
        dist = abs(dx)

        if dist <= BOSS_DETECT_RANGE:
            self._activated = True
        if dx > 0:
            self.facing_right = True
        elif dx < 0:
            self.facing_right = False

        if self._activated:
            self._pick_state(dist)

        speed = BOSS_SPEED * (1.7 if self._phase2 else 1.0)
        if self.state in (self.WALK, self.RUN):
            self.vx = speed if dx > 0 else -speed
        else:
            self.vx = 0.0

        if abs(self._kbx) > 0.1:
            self.vx    = self._kbx
            self._kbx *= 0.70
        else:
            self._kbx = 0.0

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
        draw_x = self.rect.centerx - BOSS_SPRITE_W // 2 - int(camera.x)
        draw_y = self.rect.bottom  - BOSS_SPRITE_H      - int(camera.y) + 4
        surf.blit(img, (draw_x, draw_y))
        if self._flash_timer > 0:
            flash = img.copy()
            flash.fill((180, 80, 80), special_flags=pygame.BLEND_ADD)
            surf.blit(flash, (draw_x, draw_y))


def draw_boss_hud(surf, boss, name_font, hp_font):
    """Cinematic boss health bar at top-center. Call only when boss is alive."""
    if boss.state == Boss.DEAD:
        return
    W      = surf.get_width()
    bar_w  = 420
    bar_h  = 22
    bx     = W // 2 - bar_w // 2
    by     = 20

    # Panel
    panel_r = pygame.Rect(bx - 22, by - 32, bar_w + 44, bar_h + 58)
    panel   = pygame.Surface((panel_r.width, panel_r.height), pygame.SRCALPHA)
    panel.fill((8, 0, 0, 200))
    surf.blit(panel, panel_r.topleft)
    pygame.draw.rect(surf, (150, 30, 30), panel_r, 2, border_radius=8)

    # Boss name
    phase_suffix = "  [ENRAGED]" if boss._phase2 else ""
    name_img = name_font.render(BOSS_NAME + phase_suffix, True,
                                (255, 80, 40) if boss._phase2 else (255, 200, 80))
    surf.blit(name_img, name_img.get_rect(center=(W // 2, by - 14)))

    # Bar background
    pygame.draw.rect(surf, (55, 10, 10), (bx, by, bar_w, bar_h), border_radius=5)

    # Bar fill
    fill_w = int(bar_w * max(0, boss.health) / BOSS_MAX_HEALTH)
    if fill_w > 0:
        bar_col = (220, 40, 10) if boss._phase2 else (190, 20, 20)
        pygame.draw.rect(surf, bar_col, (bx, by, fill_w, bar_h), border_radius=5)
        pygame.draw.rect(surf, (255, 110, 80), (bx, by, fill_w, 4), border_radius=5)

    # Bar border + HP text
    pygame.draw.rect(surf, (160, 40, 40), (bx, by, bar_w, bar_h), 2, border_radius=5)
    hp_img = hp_font.render(f"{boss.health} / {BOSS_MAX_HEALTH}", True, (220, 180, 180))
    surf.blit(hp_img, hp_img.get_rect(center=(W // 2, by + bar_h // 2)))


def extract_spawns(tilemap):
    enemies      = []
    boss         = None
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
            elif tid == TILE_BOSS_SPAWNER:
                if boss is None:
                    boss = Boss(c * TILE_SIZE, r * TILE_SIZE)
                tilemap.grid[r][c] = 0
    return enemies, boss, player_start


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
    # Benches (28–31)
    28: "assets/Objects/3 Objects/Benches/1.png",
    29: "assets/Objects/3 Objects/Benches/2.png",
    30: "assets/Objects/3 Objects/Benches/3.png",
    31: "assets/Objects/3 Objects/Benches/4.png",
    # Bushes (32–51)
    32: "assets/Objects/3 Objects/Bushes/1.png",
    33: "assets/Objects/3 Objects/Bushes/2.png",
    34: "assets/Objects/3 Objects/Bushes/3.png",
    35: "assets/Objects/3 Objects/Bushes/4.png",
    36: "assets/Objects/3 Objects/Bushes/5.png",
    37: "assets/Objects/3 Objects/Bushes/6.png",
    38: "assets/Objects/3 Objects/Bushes/7.png",
    39: "assets/Objects/3 Objects/Bushes/8.png",
    40: "assets/Objects/3 Objects/Bushes/9.png",
    41: "assets/Objects/3 Objects/Bushes/10.png",
    42: "assets/Objects/3 Objects/Bushes/11.png",
    43: "assets/Objects/3 Objects/Bushes/12.png",
    44: "assets/Objects/3 Objects/Bushes/13.png",
    45: "assets/Objects/3 Objects/Bushes/14.png",
    46: "assets/Objects/3 Objects/Bushes/15.png",
    47: "assets/Objects/3 Objects/Bushes/16.png",
    48: "assets/Objects/3 Objects/Bushes/17.png",
    49: "assets/Objects/3 Objects/Bushes/18.png",
    50: "assets/Objects/3 Objects/Bushes/19.png",
    51: "assets/Objects/3 Objects/Bushes/20.png",
    # Fence (52–60)
    52: "assets/Objects/3 Objects/Fence/1.png",
    53: "assets/Objects/3 Objects/Fence/2.png",
    54: "assets/Objects/3 Objects/Fence/2_1.png",
    55: "assets/Objects/3 Objects/Fence/3.png",
    56: "assets/Objects/3 Objects/Fence/4.png",
    57: "assets/Objects/3 Objects/Fence/4_1.png",
    58: "assets/Objects/3 Objects/Fence/5.png",
    59: "assets/Objects/3 Objects/Fence/6.png",
    60: "assets/Objects/3 Objects/Fence/7.png",
    # Fountain (61–62)
    61: "assets/Objects/3 Objects/Fountain/1.png",
    62: "assets/Objects/3 Objects/Fountain/2.png",
    # Grass (63–77)
    63: "assets/Objects/3 Objects/Grass/1.png",
    64: "assets/Objects/3 Objects/Grass/2.png",
    65: "assets/Objects/3 Objects/Grass/3.png",
    66: "assets/Objects/3 Objects/Grass/4.png",
    67: "assets/Objects/3 Objects/Grass/5.png",
    68: "assets/Objects/3 Objects/Grass/6.png",
    69: "assets/Objects/3 Objects/Grass/7.png",
    70: "assets/Objects/3 Objects/Grass/8.png",
    71: "assets/Objects/3 Objects/Grass/9.png",
    72: "assets/Objects/3 Objects/Grass/10.png",
    73: "assets/Objects/3 Objects/Grass/11.png",
    74: "assets/Objects/3 Objects/Grass/12.png",
    75: "assets/Objects/3 Objects/Grass/13.png",
    76: "assets/Objects/3 Objects/Grass/14.png",
    77: "assets/Objects/3 Objects/Grass/15.png",
    # Leaf (78–83)
    78: "assets/Objects/3 Objects/Leaf/1.png",
    79: "assets/Objects/3 Objects/Leaf/2.png",
    80: "assets/Objects/3 Objects/Leaf/3.png",
    81: "assets/Objects/3 Objects/Leaf/4.png",
    82: "assets/Objects/3 Objects/Leaf/5.png",
    83: "assets/Objects/3 Objects/Leaf/6.png",
    # Other (84–99)
    84: "assets/Objects/3 Objects/Other/Box.png",
    85: "assets/Objects/3 Objects/Other/Garbage_Can1.png",
    86: "assets/Objects/3 Objects/Other/Garbage_Can2.png",
    87: "assets/Objects/3 Objects/Other/Ladder1.png",
    88: "assets/Objects/3 Objects/Other/Ladder2.png",
    89: "assets/Objects/3 Objects/Other/Ramp1.png",
    90: "assets/Objects/3 Objects/Other/Ramp2.png",
    91: "assets/Objects/3 Objects/Other/Ramp3.png",
    92: "assets/Objects/3 Objects/Other/Skateboard1.png",
    93: "assets/Objects/3 Objects/Other/Skateboard2.png",
    94: "assets/Objects/3 Objects/Other/Skateboard3.png",
    95: "assets/Objects/3 Objects/Other/Skateboard4.png",
    96: "assets/Objects/3 Objects/Other/Tree1.png",
    97: "assets/Objects/3 Objects/Other/Tree2.png",
    98: "assets/Objects/3 Objects/Other/Tree3.png",
    99: "assets/Objects/3 Objects/Other/Tree4.png",
    # Stones (100–105)
   100: "assets/Objects/3 Objects/Stones/1.png",
   101: "assets/Objects/3 Objects/Stones/2.png",
   102: "assets/Objects/3 Objects/Stones/3.png",
   103: "assets/Objects/3 Objects/Stones/4.png",
   104: "assets/Objects/3 Objects/Stones/5.png",
   105: "assets/Objects/3 Objects/Stones/6.png",
}


class TileMap:
    def __init__(self, grid):
        self.grid    = grid
        self.rows    = len(grid)
        self.cols    = len(grid[0])
        self.pixel_w = self.cols * TILE_SIZE
        self.pixel_h = self.rows * TILE_SIZE

        # tile_id -> render size in pixels (oversize decorative tiles)
        OVERSIZED = {25: TILE_SIZE * 3}

        self.images = {}
        for tid, path in TILE_SOURCES.items():
            if not os.path.exists(path):
                print(f"[TileMap] WARNING: missing asset {path!r} for tile {tid}")
                continue
            sz = OVERSIZED.get(tid, TILE_SIZE)
            if path.endswith(".png"):
                img    = pygame.image.load(path).convert_alpha()
                scaled = pygame.transform.scale(img, (sz, sz))
                # no set_colorkey — alpha channel is preserved
            else:
                img    = pygame.image.load(path).convert()
                scaled = pygame.transform.scale(img, (sz, sz))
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
                if not tid or tid not in self.images:
                    continue
                img = self.images[tid]
                w, h = img.get_size()
                if w != TILE_SIZE:
                    # bottom-align on the tile row, center horizontally on the tile column
                    dx = c * TILE_SIZE - cx - (w - TILE_SIZE) // 2
                    dy = (r + 1) * TILE_SIZE - cy - h
                else:
                    dx = c * TILE_SIZE - cx
                    dy = r * TILE_SIZE - cy
                surf.blit(img, (dx, dy))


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
        self.snd_hurt       = pygame.mixer.Sound(f"{ASSETS}/sounds/hurt.mp3")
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

        self.level_manager    = LevelManager()
        self.scene            = GameState.MAIN_MENU
        self._shake_timer     = 0
        self._shake_intensity = 0
        self._settings_origin = GameState.MAIN_MENU  # where to return after settings
        self.timer      = LevelTimer()
        self.best_times = BestTimeManager()
        self._init_level()
        self.running = True

    def _init_level(self):
        """(Re-)initialize all game objects for the current level_manager index."""
        if hasattr(self, "snd_run") and getattr(self, "_run_playing", False):
            self.snd_run.stop()
            self._run_playing = False
        self.tilemap                 = TileMap(self.level_manager.load_level())
        self.enemies, self.boss, _start = extract_spawns(self.tilemap)
        self.player                  = Player(*(_start or (64, 64)))
        self.camera                  = Camera(self.tilemap.pixel_w, self.tilemap.pixel_h)
        self.damage_texts            = []
        self._initial_enemy_count    = len(self.enemies)
        self._shake_timer            = 0
        self._shake_intensity        = 0
        self._defeat_played          = False
        self._win_played             = False
        self._boss_intro_shown       = False
        self._boss_intro_timer       = 0
        self._boss_was_dead          = False
        self._boss_defeated_flash    = 0
        self.timer.reset_timer()
        self._level_complete_time_ms = 0
        self._level_is_new_record    = False

    def _start_level(self, index):
        """Set active level by index, re-init, and begin play."""
        self.level_manager.current_index = index
        self._init_level()
        self.timer.start_timer()
        self.scene = GameState.PLAYING
        pygame.mixer.music.pause()
        self._game_begin_channel = self.snd_game_begin.play()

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

    def _toggle_fullscreen(self):
        self.settings.fullscreen = not self.settings.fullscreen
        flags = (pygame.FULLSCREEN | pygame.SCALED) if self.settings.fullscreen else pygame.SCALED
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT), flags)
        self.menu.screen = self.screen

    def handle_events(self):
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                self.running = False
                continue

            if e.type == pygame.KEYDOWN and e.key == pygame.K_F11:
                self._toggle_fullscreen()
                continue

            # ---- MAIN MENU ----
            if self.scene == GameState.MAIN_MENU:
                action = self.menu.handle_main_menu_event(e)
                if action == "start":
                    self.level_manager.refresh()
                    self.menu._ls_items = []   # force rebuild
                    self.scene = GameState.LEVEL_SELECT
                elif action == "settings":
                    self._go_settings(GameState.MAIN_MENU)
                elif action == "quit":
                    self.running = False

            # ---- LEVEL SELECT ----
            elif self.scene == GameState.LEVEL_SELECT:
                result = self.menu.handle_level_select_event(
                    e, self.level_manager.levels)
                if result == "back":
                    self.scene = GameState.MAIN_MENU
                elif isinstance(result, tuple) and result[0] == "play":
                    self._start_level(result[1])

            # ---- SETTINGS ----
            elif self.scene == GameState.SETTINGS:
                result = self.menu.handle_settings_event(e, self.screen, self._all_sfx)
                if result == "back":
                    self.scene = self._settings_origin
                elif result == "fs_toggled":
                    self.screen = self.menu.screen

            # ---- PAUSED ----
            elif self.scene == GameState.PAUSED:
                action = self.menu.handle_pause_event(e)
                if action == "resume":
                    self.scene = GameState.PLAYING
                    self.timer.resume_timer()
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
                        self.timer.pause_timer()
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

            # ---- LEVEL COMPLETE ----
            elif self.scene == GameState.LEVEL_COMPLETE:
                _, nxt_idx = self.level_manager.get_next()
                result = self.menu.handle_level_complete_event(e, nxt_idx is not None)
                if result == "next" and nxt_idx is not None:
                    self._start_level(nxt_idx)
                elif result == "menu":
                    pygame.mixer.music.unpause()
                    self.scene = GameState.MAIN_MENU

            # ---- GAME OVER ----
            elif self.scene == GameState.GAME_OVER:
                if e.type == pygame.KEYDOWN:
                    if e.key == pygame.K_r:
                        self._start_level(self.level_manager.current_index)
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
        self.timer.update(dt_ms)
        self.player.update(dt_ms, keys, self.tilemap)
        self.camera.update(self.player.rect)
        for enemy in self.enemies:
            enemy.update(dt_ms, self.player.rect, self.tilemap)

        # Boss update + intro cinematic trigger
        if self.boss:
            self.boss.update(dt_ms, self.player.rect, self.tilemap)
            if (self.boss._activated and not self._boss_intro_shown):
                self._boss_intro_shown = True
                self._boss_intro_timer = 3200
                self._shake(6, 500)
            if self._boss_intro_timer > 0:
                self._boss_intro_timer -= dt_ms
            # Track death transition for "BOSS DEFEATED" overlay
            if self.boss.state == Boss.DEAD and not self._boss_was_dead:
                self._boss_was_dead       = True
                self._boss_defeated_flash = 2400
                self._shake(8, 600)
            if self._boss_defeated_flash > 0:
                self._boss_defeated_flash -= dt_ms

        # Attack_1 hits enemies + boss — one damage event per attack animation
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
            if self.boss and not self.boss.is_dead and ar.colliderect(self.boss.rect):
                kb_dir = 1 if self.player.facing_right else -1
                if self.boss.take_hit(PLAYER_ATTACK_DAMAGE, knockback_dir=kb_dir):
                    self.snd_enemy_hurt.play()
                    self.damage_texts.append(
                        DamageText(self.boss.rect.centerx, self.boss.rect.top - 10,
                                   f"-{PLAYER_ATTACK_DAMAGE}"))
                    self._shake(4, 150)
            self.player._attack_dealt = True

        # Attack_2 (combo hit) — separate damage gate, also hits boss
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
            if self.boss and not self.boss.is_dead and ar.colliderect(self.boss.rect):
                kb_dir = 1 if self.player.facing_right else -1
                if self.boss.take_hit(PLAYER_ATTACK_DAMAGE, knockback_dir=kb_dir):
                    self.snd_enemy_hurt.play()
                    self.damage_texts.append(
                        DamageText(self.boss.rect.centerx, self.boss.rect.top - 10,
                                   f"-{PLAYER_ATTACK_DAMAGE}", color=(255, 140, 0)))
                    self._shake(5, 160)
            self.player._attack2_dealt = True

        # Dash hits enemies + boss — one damage event per dash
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
            if self.boss and not self.boss.is_dead and self.player.rect.colliderect(self.boss.rect):
                kb_dir = 1 if self.player.facing_right else -1
                if self.boss.take_hit(DASH_DAMAGE, knockback_dir=kb_dir):
                    self.snd_enemy_hurt.play()
                    self.damage_texts.append(
                        DamageText(self.boss.rect.centerx, self.boss.rect.top - 10,
                                   f"-{DASH_DAMAGE}", color=(100, 200, 255)))
                    self._shake(3, 100)
            self.player._dash_dealt = True

        # enemies deal damage to player — gated by per-enemy cooldown
        for enemy in self.enemies:
            if (enemy.state == Enemy.ATTACK
                    and enemy._attack_cooldown <= 0
                    and enemy.rect.inflate(40, 10).colliderect(self.player.rect)):
                kb_dir = 1 if enemy.facing_right else -1
                if self.player.take_hit(ENEMY_ATTACK_DAMAGE, knockback_dir=kb_dir):
                    self.snd_hurt.play()
                    self.damage_texts.append(
                        DamageText(self.player.rect.centerx, self.player.rect.top - 10,
                                   f"-{ENEMY_ATTACK_DAMAGE}", color=(255, 200, 50)))
                    self._shake(4, 180)
                enemy._attack_cooldown = ENEMY_ATTACK_COOLDOWN_MS

        # Boss deals damage to player — one hit per attack swing via _attack_dealt flag
        if self.boss and not self.boss.is_dead and self.boss.is_attacking:
            if not self.boss._attack_dealt and self.boss.attack_rect.colliderect(self.player.rect):
                kb_dir = 1 if self.boss.facing_right else -1
                if self.player.take_hit(BOSS_ATTACK_DAMAGE, knockback_dir=kb_dir):
                    self.snd_hurt.play()
                    self.damage_texts.append(
                        DamageText(self.player.rect.centerx, self.player.rect.top - 20,
                                   f"-{BOSS_ATTACK_DAMAGE}", color=(255, 80, 20)))
                    self._shake(7, 320)
            self.boss._attack_dealt = True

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
        elif ((self._initial_enemy_count > 0 or self.boss is not None)
              and len(self.enemies) == 0
              and (self.boss is None or self.boss.is_dead)):
            if self.scene != GameState.LEVEL_COMPLETE and not self._win_played:
                self.snd_win.play()
                self._win_played = True
                self.timer.stop_timer()
                info = self.level_manager.get_level_info()
                if info:
                    self._level_complete_time_ms = self.timer.get_elapsed_ms()
                    self._level_is_new_record    = self.best_times.save_best_time(
                        info.chapter, info.part, self._level_complete_time_ms)
            self.scene = GameState.LEVEL_COMPLETE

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

        # ---- LEVEL SELECT ----
        if self.scene == GameState.LEVEL_SELECT:
            self.menu.draw_level_select(
                self.level_manager.levels,
                self.level_manager.current_index,
                dt_ms,
                best_time_str_fn=lambda ch, pt: self.best_times.get_best_time_str(ch, pt))
            pygame.display.flip()
            return

        # ---- PLAYING / PAUSED / GAMEOVER / LEVEL_COMPLETE ----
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
        if self.boss:
            self.boss.draw(self.screen, self.camera)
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
            self.timer.draw_hud(self.screen, self.med_font)

            # Boss health bar
            if self.boss and self.boss.state != Boss.DEAD:
                draw_boss_hud(self.screen, self.boss,
                              self.menu.small_font, self.menu.small_font)

            # Boss intro banner (fades out over last 800 ms)
            if self._boss_intro_timer > 0:
                alpha = min(255, int(255 * min(self._boss_intro_timer / 800, 1.0)))
                banner = self.menu.overlay_font.render(BOSS_NAME, True, (255, 200, 60))
                banner.set_alpha(alpha)
                self.screen.blit(banner, banner.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 70)))
                sub = self.menu.small_font.render(
                    "A powerful darkness descends upon you...", True, (200, 140, 200))
                sub.set_alpha(alpha)
                self.screen.blit(sub, sub.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 10)))

            # Boss defeated flash
            if self._boss_defeated_flash > 0:
                alpha = min(255, int(255 * min(self._boss_defeated_flash / 600, 1.0)))
                defeated = self.menu.overlay_font.render("BOSS DEFEATED", True, (100, 255, 140))
                defeated.set_alpha(alpha)
                self.screen.blit(defeated, defeated.get_rect(center=(WIDTH // 2, HEIGHT // 2)))

        if self.scene == GameState.PAUSED:
            self.menu.draw_pause_menu(dt_ms)
        elif self.scene == GameState.GAME_OVER:
            self.menu.draw_gameover()
        elif self.scene == GameState.LEVEL_COMPLETE:
            _, nxt_idx  = self.level_manager.get_next()
            level_info  = self.level_manager.get_level_info()
            best_str    = (self.best_times.get_best_time_str(level_info.chapter, level_info.part)
                           if level_info else None)
            self.menu.draw_level_complete(
                nxt_idx is not None,
                level_info,
                dt_ms,
                current_time_str=LevelTimer.format_time(self._level_complete_time_ms),
                best_time_str=best_str,
                is_new_record=self._level_is_new_record)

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
