import pygame
import sys

pygame.init()

# Screen
WIDTH, HEIGHT = 800, 600
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Lost Realm")

clock = pygame.time.Clock()

# Player physics
player_x = 100
player_y = 300
player_vel_x = 0
player_vel_y = 0

speed = 5
gravity = 0.5
jump_strength = -10

on_ground = False
ground_y = 500
PLAYER_HITBOX_HEIGHT = 65

# -------- LOAD ANIMATION FUNCTION --------
def load_animation_auto(path, frame_count):
    sheet = pygame.image.load(path).convert_alpha()
    sheet_width = sheet.get_width()
    sheet_height = sheet.get_height()

    frame_width = sheet_width // frame_count
    frame_height = sheet_height

    frames = []
    for i in range(frame_count):
        frame = sheet.subsurface(pygame.Rect(i * frame_width, 0, frame_width, frame_height))
        frame = pygame.transform.scale(frame, (60, 80))
        frames.append(frame)

    return frames

# -------- LOAD ANIMATIONS --------
idle_frames   = load_animation_auto("assets/Idle.png", 6)
run_frames    = load_animation_auto("assets/Run.png", 8)
jump_frames   = load_animation_auto("assets/Jump.png", 12)
attack_frames = load_animation_auto("assets/Attack_1.png", 6)

# Animation control
current_animation = "idle"
frame_index = 0
animation_speed = 0.15
facing_right = True

# Combat
attacking = False
attack_timer = 0
attack_duration = 10
attack_cooldown = 0
attack_damage = 10
hit_registered = False

player_health = 100

# Enemy
enemy_x = 500
enemy_y = ground_y - PLAYER_HITBOX_HEIGHT
enemy_width = 50
enemy_height = PLAYER_HITBOX_HEIGHT
enemy_speed = 2
enemy_health = 100

running = True
while running:
    screen.fill((135, 206, 235))

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

    keys = pygame.key.get_pressed()

    # Movement
    player_vel_x = 0
    if keys[pygame.K_a]:
        player_vel_x = -speed
    if keys[pygame.K_d]:
        player_vel_x = speed

    if keys[pygame.K_w] and on_ground:
        player_vel_y = jump_strength

    player_vel_y += gravity

    player_x += player_vel_x
    player_y += player_vel_y

    # Ground collision
    if player_y + PLAYER_HITBOX_HEIGHT >= ground_y:
        player_y = ground_y - PLAYER_HITBOX_HEIGHT
        player_vel_y = 0
        on_ground = True
    else:
        on_ground = False

    # Direction
    if player_vel_x > 0:
        facing_right = True
    elif player_vel_x < 0:
        facing_right = False

    # Attack (X key)
    if keys[pygame.K_x] and attack_cooldown == 0 and not attacking:
        attacking = True
        attack_timer = attack_duration
        attack_cooldown = 20

    if attack_cooldown > 0:
        attack_cooldown -= 1

    if attacking:
        attack_timer -= 1
        if attack_timer <= 0:
            attacking = False
            hit_registered = False

    # Enemy AI
    if player_x > enemy_x:
        enemy_x += enemy_speed
    elif player_x < enemy_x:
        enemy_x -= enemy_speed

    # Hitboxes
    player_rect = pygame.Rect(player_x, player_y, 50, PLAYER_HITBOX_HEIGHT)
    enemy_rect = pygame.Rect(enemy_x, enemy_y, enemy_width, enemy_height)

    # Attack hitbox
    if attacking:
        if facing_right:
            attack_rect = pygame.Rect(player_x + 50, player_y + 10, 40, 60)
        else:
            attack_rect = pygame.Rect(player_x - 40, player_y + 10, 40, 60)

        if attack_rect.colliderect(enemy_rect) and not hit_registered:
            enemy_health -= attack_damage
            hit_registered = True

        pygame.draw.rect(screen, (255, 255, 0), attack_rect, 2)

    # Enemy damage
    if player_rect.colliderect(enemy_rect):
        player_health -= 0.2

    # Animation selection (FIXED)
    if attacking:
        current_animation = "attack"
    elif not on_ground:
        current_animation = "jump"
    elif player_vel_x != 0:
        current_animation = "run"
    else:
        current_animation = "idle"

    # Frame selection
    if current_animation == "idle":
        frames = idle_frames
    elif current_animation == "run":
        frames = run_frames
    elif current_animation == "jump":
        frames = jump_frames
    elif current_animation == "attack":
        frames = attack_frames

    # Animate
    frame_index += animation_speed
    if frame_index >= len(frames):
        frame_index = 0

    current_image = frames[int(frame_index)]

    # Flip
    if not facing_right:
        current_image = pygame.transform.flip(current_image, True, False)

    # Draw ground
    pygame.draw.rect(screen, (100, 50, 20), (0, ground_y, WIDTH, HEIGHT - ground_y))

    # Draw enemy (simple)
    pygame.draw.rect(screen, (255, 0, 0), (enemy_x, enemy_y, enemy_width, enemy_height))

    # Draw player
    screen.blit(current_image, (player_x, player_y - 10))

    # Health bars
    pygame.draw.rect(screen, (255, 0, 0), (20, 20, player_health * 2, 20))
    pygame.draw.rect(screen, (255, 0, 0), (enemy_x, enemy_y - 10, enemy_health, 5))

    pygame.display.update()
    clock.tick(60)

pygame.quit()
sys.exit()