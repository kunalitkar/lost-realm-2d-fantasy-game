import pygame
import sys

pygame.init()
WIDTH, HEIGHT = 800, 600
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Lost Realm")
clock = pygame.time.Clock()

GROUND_Y = 500
PLAYER_HITBOX_HEIGHT = 65
GRAVITY = 0.5
JUMP_STRENGTH = -10
SPEED = 5

font_large = pygame.font.SysFont(None, 72)
font_small = pygame.font.SysFont(None, 36)


def load_animation_auto(path, frame_count, size=(60, 80)):
    sheet = pygame.image.load(path).convert_alpha()
    frame_width = sheet.get_width() // frame_count
    frames = []
    for i in range(frame_count):
        frame = sheet.subsurface(pygame.Rect(i * frame_width, 0, frame_width, sheet.get_height()))
        frames.append(pygame.transform.scale(frame, size))
    return frames


# Player animations  (frame counts derived from sprite sheet widths / 128)
player_idle_frames   = load_animation_auto("assets/Player/Idle.png", 6)
player_run_frames    = load_animation_auto("assets/Player/Run.png", 8)
player_jump_frames   = load_animation_auto("assets/Player/Jump.png", 12)
player_attack_frames = load_animation_auto("assets/Player/Attack_1.png", 6)

# Knight_1 enemy animations
ENEMY_SIZE = (80, 105)
enemy_idle_frames   = load_animation_auto("assets/Knight_1/Idle.png", 4, ENEMY_SIZE)
enemy_walk_frames   = load_animation_auto("assets/Knight_1/Walk.png", 8, ENEMY_SIZE)
enemy_attack_frames = load_animation_auto("assets/Knight_1/Attack 1.png", 5, ENEMY_SIZE)
enemy_hurt_frames   = load_animation_auto("assets/Knight_1/Hurt.png", 2, ENEMY_SIZE)
enemy_dead_frames   = load_animation_auto("assets/Knight_1/Dead.png", 6, ENEMY_SIZE)

# --- Game states ---
STATE_PLAYING   = "playing"
STATE_GAME_OVER = "game_over"
STATE_WIN       = "win"

state = STATE_PLAYING


def reset_game():
    return dict(
        # Player
        px=100, py=GROUND_Y - PLAYER_HITBOX_HEIGHT,
        pvel_x=0, pvel_y=0,
        pon_ground=False, pfacing_right=True,
        phealth=100,
        panim="idle", pframe=0.0,
        pattacking=False, pattack_timer=0,
        pattack_cooldown=0, phit_registered=False,

        # Enemy
        ex=500, ey=GROUND_Y - (ENEMY_SIZE[1] - 10),
        ehealth=100,
        efacing_right=False,
        eanim="idle", eframe=0.0,
        eattacking=False, eattack_timer=0,
        eattack_cooldown=0,
        ehurt_timer=0,
        edead=False, edead_done=False,
        ehit_dealt=False,
    )


g = reset_game()

running = True
while running:
    screen.fill((135, 206, 235))

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_r and state != STATE_PLAYING:
                state = STATE_PLAYING
                g = reset_game()

    keys = pygame.key.get_pressed()

    # ------------------------------------------------------------------ #
    #  GAMEPLAY                                                            #
    # ------------------------------------------------------------------ #
    if state == STATE_PLAYING:

        # -- Player input --
        g["pvel_x"] = 0
        if keys[pygame.K_a]:
            g["pvel_x"] = -SPEED
            g["pfacing_right"] = False
        if keys[pygame.K_d]:
            g["pvel_x"] = SPEED
            g["pfacing_right"] = True
        if keys[pygame.K_w] and g["pon_ground"]:
            g["pvel_y"] = JUMP_STRENGTH
        if keys[pygame.K_x] and g["pattack_cooldown"] == 0 and not g["pattacking"]:
            g["pattacking"] = True
            g["pattack_timer"] = 10
            g["pattack_cooldown"] = 20
            g["pframe"] = 0.0

        # -- Player physics --
        g["pvel_y"] += GRAVITY
        g["px"] += g["pvel_x"]
        g["py"] += g["pvel_y"]
        g["px"] = max(0, min(g["px"], WIDTH - 50))

        if g["py"] + PLAYER_HITBOX_HEIGHT >= GROUND_Y:
            g["py"] = GROUND_Y - PLAYER_HITBOX_HEIGHT
            g["pvel_y"] = 0
            g["pon_ground"] = True
        else:
            g["pon_ground"] = False

        if g["pattack_cooldown"] > 0:
            g["pattack_cooldown"] -= 1
        if g["pattacking"]:
            g["pattack_timer"] -= 1
            if g["pattack_timer"] <= 0:
                g["pattacking"] = False
                g["phit_registered"] = False

        # -- Player animation state --
        if g["pattacking"]:
            g["panim"] = "attack"
        elif not g["pon_ground"]:
            g["panim"] = "jump"
        elif g["pvel_x"] != 0:
            g["panim"] = "run"
        else:
            g["panim"] = "idle"

        # -- Enemy AI --
        if not g["edead"]:
            dx = g["px"] - g["ex"]
            g["efacing_right"] = dx > 0

            attack_range = 30
            if g["eattack_cooldown"] > 0:
                g["eattack_cooldown"] -= 1
            if g["ehurt_timer"] > 0:
                g["ehurt_timer"] -= 1

            if g["eattacking"]:
                g["eattack_timer"] -= 1
                if g["eattack_timer"] <= 0:
                    g["eattacking"] = False
                    g["ehit_dealt"] = False
            elif g["ehurt_timer"] == 0:
                if abs(dx) < attack_range and g["eattack_cooldown"] == 0:
                    # Start attack
                    g["eattacking"] = True
                    g["eattack_timer"] = 25
                    g["eattack_cooldown"] = 70
                    g["eframe"] = 0.0
                    g["ehit_dealt"] = False
                elif abs(dx) >= attack_range:
                    # Chase
                    g["ex"] += 2 if dx > 0 else -2

        # -- Enemy animation state --
        if g["edead"]:
            g["eanim"] = "dead"
        elif g["ehurt_timer"] > 0:
            g["eanim"] = "hurt"
        elif g["eattacking"]:
            g["eanim"] = "attack"
        elif abs(g["px"] - g["ex"]) >= 30:
            g["eanim"] = "walk"
        else:
            g["eanim"] = "idle"

        # -- Hitboxes --
        player_rect = pygame.Rect(g["px"], g["py"], 50, PLAYER_HITBOX_HEIGHT)
        enemy_rect  = pygame.Rect(g["ex"], g["ey"] + 20, 70, PLAYER_HITBOX_HEIGHT)

        # Player attack hits enemy
        if g["pattacking"]:
            if g["pfacing_right"]:
                attack_rect = pygame.Rect(g["px"] + 50, g["py"] + 10, 40, 60)
            else:
                attack_rect = pygame.Rect(g["px"] - 40, g["py"] + 10, 40, 60)

            if attack_rect.colliderect(enemy_rect) and not g["phit_registered"] and not g["edead"]:
                g["ehealth"] -= 10
                g["phit_registered"] = True
                g["ehurt_timer"] = 12
                if g["ehealth"] <= 0:
                    g["edead"] = True
                    g["eframe"] = 0.0

            pygame.draw.rect(screen, (255, 255, 0), attack_rect, 2)

        # Enemy attack hits player (damage lands at midpoint of attack animation)
        if g["eattacking"] and not g["ehit_dealt"] and g["eattack_timer"] <= 12:
            if enemy_rect.colliderect(player_rect):
                g["phealth"] -= 15
                g["ehit_dealt"] = True

        # -- State transitions --
        if g["phealth"] <= 0:
            state = STATE_GAME_OVER
        elif g["edead"] and g["edead_done"]:
            state = STATE_WIN

    # ------------------------------------------------------------------ #
    #  DRAW                                                                #
    # ------------------------------------------------------------------ #

    # Ground
    pygame.draw.rect(screen, (100, 50, 20), (0, GROUND_Y, WIDTH, HEIGHT - GROUND_Y))

    # -- Animate & draw enemy --
    enemy_anim_map = {
        "idle":   (enemy_idle_frames,   0.10),
        "walk":   (enemy_walk_frames,   0.15),
        "attack": (enemy_attack_frames, 0.22),
        "hurt":   (enemy_hurt_frames,   0.20),
        "dead":   (enemy_dead_frames,   0.10),
    }
    eframes, espd = enemy_anim_map[g["eanim"]]
    g["eframe"] += espd
    if g["eanim"] == "dead":
        if g["eframe"] >= len(eframes):
            g["eframe"] = float(len(eframes) - 1)
            g["edead_done"] = True
    else:
        if g["eframe"] >= len(eframes):
            g["eframe"] = 0.0

    eimg = eframes[int(g["eframe"])]
    if not g["efacing_right"]:
        eimg = pygame.transform.flip(eimg, True, False)
    screen.blit(eimg, (g["ex"], g["ey"] - 10))

    # Enemy health bar (hidden once dead) — centered above sprite, clear gap
    if not g["edead"]:
        bar_w = 70
        bx = g["ex"] + ENEMY_SIZE[0] // 2 - bar_w // 2 + 18
        by = g["ey"] - 10 + 8
        pygame.draw.rect(screen, (60, 0, 0),     (bx, by, bar_w, 8))
        pygame.draw.rect(screen, (200, 50, 50),  (bx, by, max(0, int(g["ehealth"] * bar_w / 100)), 8))
        pygame.draw.rect(screen, (255, 255, 255),(bx, by, bar_w, 8), 1)

    # -- Animate & draw player --
    player_anim_map = {
        "idle":   (player_idle_frames,   0.15),
        "run":    (player_run_frames,    0.15),
        "jump":   (player_jump_frames,   0.15),
        "attack": (player_attack_frames, 0.22),
    }
    pframes, pspd = player_anim_map[g["panim"]]
    g["pframe"] += pspd
    if g["pframe"] >= len(pframes):
        g["pframe"] = 0.0

    pimg = pframes[int(g["pframe"])]
    if not g["pfacing_right"]:
        pimg = pygame.transform.flip(pimg, True, False)
    screen.blit(pimg, (g["px"], g["py"] - 10))

    # Player health bar
    pygame.draw.rect(screen, (60, 0, 0),      (20, 20, 200, 20))
    pygame.draw.rect(screen, (0, 200, 0),     (20, 20, max(0, int(g["phealth"] * 2)), 20))
    pygame.draw.rect(screen, (255, 255, 255), (20, 20, 200, 20), 2)
    screen.blit(font_small.render("HP", True, (255, 255, 255)), (20, 44))

    # ------------------------------------------------------------------ #
    #  OVERLAYS                                                            #
    # ------------------------------------------------------------------ #
    if state in (STATE_GAME_OVER, STATE_WIN):
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 160))
        screen.blit(overlay, (0, 0))

        if state == STATE_GAME_OVER:
            title = font_large.render("GAME OVER", True, (255, 80, 80))
        else:
            title = font_large.render("YOU WIN!", True, (80, 255, 80))
        sub = font_small.render("Press R to play again", True, (200, 200, 200))
        screen.blit(title, (WIDTH // 2 - title.get_width() // 2, HEIGHT // 2 - 60))
        screen.blit(sub,   (WIDTH // 2 - sub.get_width()   // 2, HEIGHT // 2 + 10))

    pygame.display.update()
    clock.tick(60)

pygame.quit()
sys.exit()