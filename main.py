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

# ------------------------------------------------------------------ #
#  CONFIG                                                            #
# ------------------------------------------------------------------ #
WIDTH, HEIGHT = 960, 640
FPS           = 60

TILE_SIZE     = 32          # display size of one tile
GRAVITY       = 0.6
JUMP_STRENGTH = -12
MOVE_SPEED    = 4
MAX_FALL      = 14          # must stay < TILE_SIZE to prevent tunnelling

PLAYER_W, PLAYER_H = 28, 56     # hitbox - independent of sprite size
SPRITE_W, SPRITE_H = 96, 96     # what we draw (bigger than hitbox, centered on it)

ASSETS = "assets"

ENEMY_W, ENEMY_H               = 36, 68       # hitbox — larger than player
ENEMY_SPRITE_W, ENEMY_SPRITE_H = 110, 130    # sprite — larger than player
ENEMY_SPEED                    = 1.5
ENEMY_DETECT_RANGE             = 300          # px — start walking
ENEMY_ATTACK_RANGE             = 70           # px — start attacking
ENEMY_MAX_HEALTH               = 100
ENEMY_ATTACK_DAMAGE            = 20           # hp removed from player per swing
ENEMY_ATTACK_COOLDOWN_MS       = 1200         # minimum ms between damage events
TILE_ENEMY_SPAWNER             = 26           # tile ID = enemy spawn point

PLAYER_MAX_HEALTH              = 100
PLAYER_ATTACK_RANGE            = 64           # px in front of player hitbox
PLAYER_ATTACK_DAMAGE           = 25           # hp removed from enemy per swing
PLAYER_INVINCIBLE_MS           = 600          # grace window after taking a hit


# ------------------------------------------------------------------ #
#  ANIMATION                                                         #
# ------------------------------------------------------------------ #
class Animation:
    """Holds a list of frames and advances them on a fixed timer."""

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
    """Slice a horizontal sprite sheet into a list of scaled frames."""
    sheet = pygame.image.load(path).convert_alpha()
    n     = sheet.get_width() // frame_w
    out   = []
    for i in range(n):
        sub = sheet.subsurface(pygame.Rect(i * frame_w, 0, frame_w, frame_h))
        out.append(pygame.transform.scale(sub, scale_to))
    return out


def draw_health_bar(surf, x, y, w, h, current, maximum,
                    fg=(220, 50, 50), bg=(60, 20, 20)):
    """Draw a filled health bar at screen-space (x, y)."""
    pygame.draw.rect(surf, bg, (x, y, w, h))
    fill = int(w * max(0, current) / maximum)
    if fill:
        pygame.draw.rect(surf, fg, (x, y, fill, h))
    pygame.draw.rect(surf, (180, 180, 180), (x, y, w, h), 1)


# ------------------------------------------------------------------ #
#  PLAYER                                                            #
# ------------------------------------------------------------------ #
class Player:
    # animation states
    IDLE, WALK, JUMP, ATTACK = "idle", "walk", "jump", "attack"

    def __init__(self, x, y):
        # hitbox - the only rect physics uses
        self.rect = pygame.Rect(x, y, PLAYER_W, PLAYER_H)

        self.vx = 0.0
        self.vy = 0.0
        self.on_ground = False
        self.facing_right = True
        self.health         = PLAYER_MAX_HEALTH
        self._invincible_ms = 0
        self._attack_dealt  = False

        size = (SPRITE_W, SPRITE_H)
        self.anims = {
            self.IDLE:   Animation(load_strip(f"{ASSETS}/Player/Idle.png",     128, 128, size), 100),
            self.WALK:   Animation(load_strip(f"{ASSETS}/Player/Walk.png",     128, 128, size),  80),
            self.JUMP:   Animation(load_strip(f"{ASSETS}/Player/Jump.png",     128, 128, size),  80, loop=False),
            self.ATTACK: Animation(load_strip(f"{ASSETS}/Player/Attack_1.png", 128, 128, size),  70, loop=False),
        }
        self.state = self.IDLE
        self.attacking = False

    # ---------- state machine ----------
    def set_state(self, new_state):
        """Change anim state ONLY if it's actually different. Prevents flicker."""
        if self.state == new_state:
            return
        self.state = new_state
        self.anims[new_state].reset()

    def pick_state(self):
        # attack is non-interruptible until its animation finishes
        if self.attacking:
            if self.anims[self.ATTACK].done:
                self.attacking = False
            else:
                return  # keep ATTACK
        if not self.on_ground:
            self.set_state(self.JUMP)
        elif abs(self.vx) > 0.1:
            self.set_state(self.WALK)
        else:
            self.set_state(self.IDLE)

    def start_attack(self):
        if not self.attacking:
            self.attacking     = True
            self._attack_dealt = False
            self.set_state(self.ATTACK)

    def take_hit(self, damage):
        if self._invincible_ms > 0:
            return
        self.health         = max(0, self.health - damage)
        self._invincible_ms = PLAYER_INVINCIBLE_MS

    @property
    def attack_rect(self):
        """Hitbox extended in front of the player during an attack."""
        if self.facing_right:
            return pygame.Rect(self.rect.right, self.rect.top,
                               PLAYER_ATTACK_RANGE, PLAYER_H)
        return pygame.Rect(self.rect.left - PLAYER_ATTACK_RANGE, self.rect.top,
                           PLAYER_ATTACK_RANGE, PLAYER_H)

    def jump(self):
        if self.on_ground:
            self.vy = JUMP_STRENGTH
            self.on_ground = False

    # ---------- physics ----------
    def update(self, dt_ms, keys, tilemap):
        if self._invincible_ms > 0:
            self._invincible_ms -= dt_ms

        # horizontal input
        self.vx = 0
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            self.vx = -MOVE_SPEED
            self.facing_right = False
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            self.vx = MOVE_SPEED
            self.facing_right = True

        # gravity
        self.vy += GRAVITY
        if self.vy > MAX_FALL:
            self.vy = MAX_FALL

        # --- separated-axis collision: X then Y ---
        self.rect.x += int(self.vx)
        self._resolve_axis(tilemap, axis_x=True)

        self.rect.y += int(self.vy) if self.vy <= 0 else max(1, int(self.vy))
        self.on_ground = False
        self._resolve_axis(tilemap, axis_x=False)

        self.pick_state()
        self.anims[self.state].update(dt_ms)

    def _resolve_axis(self, tilemap, axis_x):
        """Push the player out of any solid tile it overlaps along one axis."""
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
                    self.on_ground = True
                elif self.vy < 0:
                    self.rect.top = tile_rect.bottom
                self.vy = 0

    # ---------- draw ----------
    def draw(self, surf, camera):
        img = self.anims[self.state].image()
        if not self.facing_right:
            img = pygame.transform.flip(img, True, False)
        # center sprite on hitbox (sprite is bigger than hitbox)
        # int() the camera so player rounds the same way the tiles do — no shimmer.
        draw_x = self.rect.centerx - SPRITE_W // 2 - int(camera.x)
        draw_y = self.rect.bottom  - SPRITE_H      - int(camera.y) + 4
        surf.blit(img, (draw_x, draw_y))


# ------------------------------------------------------------------ #
#  ENEMY                                                             #
# ------------------------------------------------------------------ #
class Enemy:
    IDLE, WALK, ATTACK, HURT, DEAD = "idle", "walk", "attack", "hurt", "dead"

    def __init__(self, x, y):
        self.rect            = pygame.Rect(x, y, ENEMY_W, ENEMY_H)
        self.vx              = 0.0
        self.vy              = 0.0
        self.on_ground       = False
        self.facing_right    = True
        self.health          = ENEMY_MAX_HEALTH
        self._hurting        = False
        self._attack_cooldown = 0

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

    # ---------- state machine ----------
    def set_state(self, new):
        if self.state == new:
            return
        self.state = new
        self.anims[new].reset()

    def _pick_state(self, dist):
        if self.state == self.DEAD:
            return
        # HURT is non-interruptible until done
        if self._hurting:
            if self.anims[self.HURT].done:
                self._hurting = False
            else:
                return
        # ATTACK is non-interruptible until done, then reset for next swing
        if self.state == self.ATTACK:
            if self.anims[self.ATTACK].done:
                self.anims[self.ATTACK].reset()   # ready for next swing
            else:
                return                             # don't interrupt mid-swing
        if dist <= ENEMY_ATTACK_RANGE:
            self.set_state(self.ATTACK)
        elif dist <= ENEMY_DETECT_RANGE:
            self.set_state(self.WALK)
        else:
            self.set_state(self.IDLE)

    def take_hit(self, damage=PLAYER_ATTACK_DAMAGE):
        """Call this when the player's attack connects."""
        if self.state == self.DEAD:
            return
        self.health = max(0, self.health - damage)
        if self.health <= 0:
            self.set_state(self.DEAD)
        else:
            self._hurting = True
            self.set_state(self.HURT)

    @property
    def is_dead(self):
        return self.state == self.DEAD and self.anims[self.DEAD].done

    # ---------- physics ----------
    def update(self, dt_ms, player_rect, tilemap):
        if self.is_dead:
            return

        if self._attack_cooldown > 0:
            self._attack_cooldown -= dt_ms

        dx   = player_rect.centerx - self.rect.centerx
        dist = abs(dx)

        # face the player
        if dx > 0:
            self.facing_right = True
        elif dx < 0:
            self.facing_right = False

        self._pick_state(dist)

        # only move horizontally while walking
        if self.state == self.WALK:
            self.vx = ENEMY_SPEED if dx > 0 else -ENEMY_SPEED
        else:
            self.vx = 0.0

        # gravity — identical to Player
        self.vy += GRAVITY
        if self.vy > MAX_FALL:
            self.vy = MAX_FALL

        # separated-axis AABB — identical pattern to Player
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

    # ---------- draw ----------
    def draw(self, surf, camera):
        img = self.anims[self.state].image()
        if not self.facing_right:
            img = pygame.transform.flip(img, True, False)
        draw_x = self.rect.centerx - ENEMY_SPRITE_W // 2 - int(camera.x)
        draw_y = self.rect.bottom  - ENEMY_SPRITE_H      - int(camera.y) + 4
        surf.blit(img, (draw_x, draw_y))
        # health bar above the sprite — only while alive
        if self.state != self.DEAD:
            bar_w = 48
            bar_x = self.rect.centerx - bar_w // 2 - int(camera.x)
            bar_y = draw_y - 10
            draw_health_bar(surf, bar_x, bar_y, bar_w, 6,
                            self.health, ENEMY_MAX_HEALTH)


def spawn_enemies(tilemap):
    """Read the grid, create an Enemy at every tile-26 cell, then clear those tiles."""
    enemies = []
    for r in range(tilemap.rows):
        for c in range(tilemap.cols):
            if tilemap.grid[r][c] == TILE_ENEMY_SPAWNER:
                enemies.append(Enemy(c * TILE_SIZE, r * TILE_SIZE))
                tilemap.grid[r][c] = 0   # remove spawner so it isn't treated as solid
    return enemies


# ------------------------------------------------------------------ #
#  TILEMAP                                                           #
# ------------------------------------------------------------------ #
# Tile IDs:
#   0  = empty
#   1  = grass
#   2  = stone
TILE_SOURCES = {
    1: f"{ASSETS}/tiles/grass/0.png",
    2: f"{ASSETS}/tiles/stone/0.png",
}


class TileMap:
    def __init__(self, grid):
        """grid is a 2D list of ints. grid[row][col]."""
        self.grid = grid
        self.rows = len(grid)
        self.cols = len(grid[0])
        self.pixel_w = self.cols * TILE_SIZE
        self.pixel_h = self.rows * TILE_SIZE

        # load and scale tile images once
        self.images = {}
        for tid, path in TILE_SOURCES.items():
            img = pygame.image.load(path).convert_alpha()
            self.images[tid] = pygame.transform.scale(img, (TILE_SIZE, TILE_SIZE))

    def is_solid(self, col, row):
        if 0 <= col < self.cols and 0 <= row < self.rows:
            return self.grid[row][col] != 0
        return False

    def solid_rects_around(self, rect):
        """Yield rects of solid tiles in the small region near `rect`.
        This keeps collision O(1) regardless of map size."""
        c1 = rect.left   // TILE_SIZE - 1
        c2 = rect.right  // TILE_SIZE + 1
        r1 = rect.top    // TILE_SIZE - 1
        r2 = rect.bottom // TILE_SIZE + 1
        for r in range(r1, r2 + 1):
            for c in range(c1, c2 + 1):
                if self.is_solid(c, r):
                    yield pygame.Rect(c * TILE_SIZE, r * TILE_SIZE, TILE_SIZE, TILE_SIZE)

    def draw(self, surf, camera):
        # camera culling: only iterate visible tiles
        cx, cy = int(camera.x), int(camera.y)
        c1 = max(0, cx // TILE_SIZE)
        c2 = min(self.cols, (cx + WIDTH)  // TILE_SIZE + 1)
        r1 = max(0, cy // TILE_SIZE)
        r2 = min(self.rows, (cy + HEIGHT) // TILE_SIZE + 1)
        for r in range(r1, r2):
            for c in range(c1, c2):
                tid = self.grid[r][c]
                if tid and tid in self.images:
                    surf.blit(self.images[tid], (c * TILE_SIZE - cx,
                                                 r * TILE_SIZE - cy))


# ------------------------------------------------------------------ #
#  CAMERA                                                            #
# ------------------------------------------------------------------ #
class Camera:
    """Smooth follow camera. .x and .y are the world-coords of the top-left of the screen."""

    def __init__(self, level_w, level_h, smoothing=0.12):
        self.x = 0
        self.y = 0
        self.level_w = level_w
        self.level_h = level_h
        self.smoothing = smoothing

    def update(self, target_rect):
        # desired top-left so target is centered
        target_x = target_rect.centerx - WIDTH  // 2
        target_y = target_rect.centery - HEIGHT // 2

        # smooth lerp
        self.x += (target_x - self.x) * self.smoothing
        self.y += (target_y - self.y) * self.smoothing

        # clamp to level bounds
        self.x = max(0, min(self.x, self.level_w - WIDTH))
        self.y = max(0, min(self.y, self.level_h - HEIGHT))


# ------------------------------------------------------------------ #
#  LEVEL DATA (small starter level - replace later)                  #
# ------------------------------------------------------------------ #
def make_level():
    """Returns a 2D grid. 0=empty, 1=grass, 2=stone."""
    cols, rows = 60, 20
    g = [[0] * cols for _ in range(rows)]
    # ground
    for c in range(cols):
        g[rows - 1][c] = 1
        g[rows - 2][c] = 2 if c % 7 == 0 else 0  # decorative stone bumps
    # platforms
    for c in range(8, 14):  g[14][c] = 1
    for c in range(18, 22): g[11][c] = 1
    for c in range(26, 32): g[9][c]  = 1
    for c in range(36, 42): g[12][c] = 1
    for c in range(46, 52): g[10][c] = 1
    # enemy spawners (tile 26) — placed one row above the ground floor
    g[17][15] = TILE_ENEMY_SPAWNER
    g[17][35] = TILE_ENEMY_SPAWNER
    g[17][50] = TILE_ENEMY_SPAWNER
    return g


# ------------------------------------------------------------------ #
#  GAME                                                              #
# ------------------------------------------------------------------ #
class Game:
    def __init__(self):
        pygame.init()
        # SCALED + vsync=1 syncs the buffer flip to the monitor refresh,
        # which is what eliminates Windows-side stutter on movement.
        self.screen = pygame.display.set_mode(
            (WIDTH, HEIGHT), pygame.SCALED, vsync=1
        )
        pygame.display.set_caption("Lost Realm")
        self.clock = pygame.time.Clock()
        self.font  = pygame.font.SysFont(None, 24)

        # background
        bg_path = f"{ASSETS}/Objects/2 Background/Day/Background.png"
        if os.path.exists(bg_path):
            bg = pygame.image.load(bg_path).convert()
            self.background = pygame.transform.scale(bg, (WIDTH, HEIGHT))
        else:
            self.background = None

        self.tilemap  = TileMap(make_level())
        self.player   = Player(100, 100)
        self.camera   = Camera(self.tilemap.pixel_w, self.tilemap.pixel_h)
        self.enemies  = spawn_enemies(self.tilemap)

        self.running = True

    def handle_events(self):
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                self.running = False
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    self.running = False
                elif e.key in (pygame.K_SPACE, pygame.K_w, pygame.K_UP):
                    self.player.jump()
                elif e.key in (pygame.K_j, pygame.K_x):
                    self.player.start_attack()

    def update(self, dt_ms):
        keys = pygame.key.get_pressed()
        self.player.update(dt_ms, keys, self.tilemap)
        self.camera.update(self.player.rect)
        for enemy in self.enemies:
            enemy.update(dt_ms, self.player.rect, self.tilemap)

        # --- combat resolution (done once per frame, after all updates) ---

        # player's swing hits enemies — one damage event per attack animation
        if self.player.attacking and not self.player._attack_dealt:
            ar = self.player.attack_rect
            for enemy in self.enemies:
                if ar.colliderect(enemy.rect):
                    enemy.take_hit(PLAYER_ATTACK_DAMAGE)
            self.player._attack_dealt = True

        # enemies deal damage to player — gated by per-enemy cooldown
        for enemy in self.enemies:
            if (enemy.state == Enemy.ATTACK
                    and enemy._attack_cooldown <= 0
                    and enemy.rect.inflate(40, 10).colliderect(self.player.rect)):
                self.player.take_hit(ENEMY_ATTACK_DAMAGE)
                enemy._attack_cooldown = ENEMY_ATTACK_COOLDOWN_MS

        self.enemies = [e for e in self.enemies if not e.is_dead]

    def draw(self):
        if self.background:
            self.screen.blit(self.background, (0, 0))
        else:
            self.screen.fill((30, 30, 50))

        self.tilemap.draw(self.screen, self.camera)
        for enemy in self.enemies:
            enemy.draw(self.screen, self.camera)
        self.player.draw(self.screen, self.camera)

        fps = self.font.render(f"FPS: {int(self.clock.get_fps())}", True, (255, 255, 255))
        self.screen.blit(fps, (8, 8))

        # player health bar — fixed HUD, bottom-left
        draw_health_bar(self.screen, 20, HEIGHT - 36, 200, 18,
                        self.player.health, PLAYER_MAX_HEALTH)
        hp_label = self.font.render(f"HP  {self.player.health}", True, (255, 255, 255))
        self.screen.blit(hp_label, (228, HEIGHT - 33))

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
