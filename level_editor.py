import pygame
import sys
from level_manager import LevelManager

pygame.init()

EDITOR_W, EDITOR_H = 1050, 650
PANEL_W  = 220
CANVAS_W = EDITOR_W - PANEL_W   # 830
CANVAS_H = EDITOR_H             # 650

_sz_probe  = pygame.image.load("assets/tiles/grass/0.jpg")
TILE_SIZE  = _sz_probe.get_width() * 2   # 16 px native → 32 px display
del _sz_probe
ROWS       = 25
COLS       = 150
LEVEL_PX_W = COLS * TILE_SIZE   # 1600

screen = pygame.display.set_mode((EDITOR_W, EDITOR_H))
pygame.display.set_caption("Lost Realm — Level Editor")
clock = pygame.time.Clock()

font       = pygame.font.SysFont(None, 24)
font_sm    = pygame.font.SysFont(None, 19)
font_title = pygame.font.SysFont(None, 28)

# ------------------------------------------------------------------ #
#  TILE SYSTEM — mirrors main.py's TILE_MAP exactly                   #
# ------------------------------------------------------------------ #
# tile_id → (folder, variant)  →  assets/tiles/<folder>/<variant>.png
# Keep this in sync with main.py so level files work in both tools.
TILE_MAP = {
    # grass variants 0-8
     1: ("grass",       0),  2: ("grass",       1),  3: ("grass",       2),
     4: ("grass",       3),  5: ("grass",       4),  6: ("grass",       5),
     7: ("grass",       6),  8: ("grass",       7),  9: ("grass",       8),
    # stone variants 0-8
    10: ("stone",       0), 11: ("stone",       1), 12: ("stone",       2),
    13: ("stone",       3), 14: ("stone",       4), 15: ("stone",       5),
    16: ("stone",       6), 17: ("stone",       7), 18: ("stone",       8),
    # small decor 0-3
    19: ("decor",       0), 20: ("decor",       1), 21: ("decor",       2), 22: ("decor",       3),
    # large decor 0-2
    23: ("large_decor", 0), 24: ("large_decor", 1), 25: ("large_decor", 2),
    # spawner markers 0-1
    26: ("spawners",    0), 27: ("spawners",    1),
    # boss spawner
    106: ("boss",      "spawner"),
}

PALETTE_TILE_SZ = 36
PALETTE_COLS    = 5
PALETTE_PAD     = 3
PALETTE_LEFT    = (PANEL_W - PALETTE_COLS * (PALETTE_TILE_SZ + PALETTE_PAD) + PALETTE_PAD) // 2


def load_tiles():
    """Load every tile in TILE_MAP and return (tile_id, label, pal_surf, map_surf) tuples."""
    tiles = []
    for tid, (folder, variant) in sorted(TILE_MAP.items()):
        if tid == 106:
            continue  # loaded separately from assets/Objects
        path = f"assets/tiles/{folder}/{variant}.jpg"
        img  = pygame.image.load(path).convert()
        pal  = pygame.transform.scale(img, (PALETTE_TILE_SZ, PALETTE_TILE_SZ))
        pal.set_colorkey((0, 0, 0))
        map_s = pygame.transform.scale(img, (TILE_SIZE, TILE_SIZE))
        map_s.set_colorkey((0, 0, 0))
        tiles.append((tid, f"{folder}/{variant}", pal, map_s))
    return tiles


# (tile_id, label, palette_surf, canvas_surf)
_all_tiles  = load_tiles()

# Canvas tile cache: tile_id → 32×32 surface (normal tiles)
_tile_cache = {tid: map_s for tid, _, _, map_s in _all_tiles}

# Boss spawner tile from objects sheet
_boss_img  = pygame.image.load("assets/Objects/1 Tiles/Tile_02.png").convert_alpha()
_boss_pal  = pygame.transform.scale(_boss_img, (PALETTE_TILE_SZ, PALETTE_TILE_SZ))
_boss_map  = pygame.transform.scale(_boss_img, (TILE_SIZE, TILE_SIZE))
_all_tiles.append((106, "boss/spawner", _boss_pal, _boss_map))
_tile_cache[106] = _boss_map

# Oversized decorative tiles: tile_id → (surface, pixel_size)
_OVERSIZED = {25: TILE_SIZE * 3}
_oversized_cache = {}
for _tid, _sz in _OVERSIZED.items():
    if _tid in TILE_MAP:
        _folder, _variant = TILE_MAP[_tid]
        _img = pygame.image.load(f"assets/tiles/{_folder}/{_variant}.jpg").convert()
        _s   = pygame.transform.scale(_img, (_sz, _sz))
        _s.set_colorkey((0, 0, 0))
        _oversized_cache[_tid] = _s


def get_tile_surf(tile_id):
    """Return the canvas-size surface for tile_id, or None if unknown."""
    return _tile_cache.get(tile_id)

background_img = pygame.image.load("assets/Objects/2 Background/Day/Background.png").convert()
background_img = pygame.transform.scale(background_img, (CANVAS_W, CANVAS_H))

# ------------------------------------------------------------------ #
#  LEVEL MANAGER + I/O                                                #
# ------------------------------------------------------------------ #
_lm = LevelManager()

# Chapter/part for new-level creation (not yet saved)
_ed_chapter, _ed_part = (_lm.levels[-1].chapter, _lm.levels[-1].part) if _lm.levels else (1, 1)


def _pad_grid(grid):
    while len(grid) < ROWS:
        grid.append([0] * COLS)
    for row in grid:
        while len(row) < COLS:
            row.append(0)
    return [row[:COLS] for row in grid[:ROWS]]


def load_level():
    return _pad_grid(_lm.load_level())


def save_level(grid):
    info = _lm.get_level_info()
    if info:
        _lm.save_level(grid, info.chapter, info.part, info.display_name)
        print(f"Saved: Ch.{info.chapter} Pt.{info.part} - {info.display_name}")
    else:
        _lm.save_level(grid, _ed_chapter, _ed_part, "New Level")
        print(f"Saved: Ch.{_ed_chapter} Pt.{_ed_part}")


def nav_level(delta):
    """Move to adjacent level; returns new grid or None if already at boundary."""
    if not _lm.levels:
        return None
    new_idx = _lm.current_index + delta
    if not (0 <= new_idx < len(_lm.levels)):
        return None
    return _pad_grid(_lm.load_level(new_idx))


def new_level():
    """Blank grid saved to the next available chapter/part slot."""
    global _ed_chapter, _ed_part
    _ed_chapter, _ed_part = _lm.next_available_slot()
    blank = [[0] * COLS for _ in range(ROWS)]
    for c in range(COLS):
        blank[22][c] = 2
        blank[23][c] = 5
        blank[24][c] = 5
    _lm.save_level(blank, _ed_chapter, _ed_part, "New Level")
    _lm.current_index = len(_lm.levels) - 1
    return _pad_grid(blank)


# ------------------------------------------------------------------ #
#  EDITOR STATE                                                       #
# ------------------------------------------------------------------ #
level_grid     = load_level()
cam_x          = 0
cam_y = 0   

dragging = False
drag_start_x = 0
drag_start_y = 0
cam_start_x = 0
cam_start_y = 0
show_grid      = True
undo_stack     = []
status_msg     = ""
status_timer   = 0
painting       = False
erasing        = False
selected_tile  = 2           # tile ID to paint (grass surface by default)
palette_scroll = 0           # pixel offset into palette
palette_total_rows = (len(_all_tiles) + PALETTE_COLS - 1) // PALETTE_COLS

# Panel layout constants
PANEL_X         = CANVAS_W
PALETTE_LABEL_Y = 175        # shifted down to make room for level-nav section
PALETTE_AREA_Y  = PALETTE_LABEL_Y + 22   # y where tile grid starts
PALETTE_AREA_H  = EDITOR_H - PALETTE_AREA_Y - 28   # height of the scrollable area
PALETTE_MAX_SCR = max(0, palette_total_rows * (PALETTE_TILE_SZ + PALETTE_PAD) - PALETTE_AREA_H)

grid_surf = pygame.Surface((CANVAS_W, CANVAS_H), pygame.SRCALPHA)


def push_undo():
    undo_stack.append([row[:] for row in level_grid])
    if len(undo_stack) > 50:
        undo_stack.pop(0)


# ------------------------------------------------------------------ #
#  DRAW ROUTINES                                                      #
# ------------------------------------------------------------------ #
PANEL_BG  = (20, 22, 35)
DIVIDER   = (55, 58, 90)
KEY_COL   = (230, 210, 100)
DESC_COL  = (140, 148, 170)
INFO_COL  = (130, 148, 180)


def draw_canvas(hover_col, hover_row, in_canvas):
    screen.blit(background_img, (0, 0))

    for ri, row in enumerate(level_grid):
        for ci, cell in enumerate(row):
            if cell == 0:
                continue
            sx = ci * TILE_SIZE - cam_x
            sy = ri * TILE_SIZE - cam_y
            if cell in _oversized_cache:
                os_surf = _oversized_cache[cell]
                w = os_surf.get_width()
                dx = sx - (w - TILE_SIZE) // 2
                dy = sy + TILE_SIZE - w   # bottom-align
                if dx + w >= 0 and dx <= CANVAS_W:
                    screen.blit(os_surf, (dx, dy))
            elif -TILE_SIZE <= sx <= CANVAS_W:
                surf = get_tile_surf(cell)
                if surf:
                    screen.blit(surf, (sx, sy))

    if show_grid:
        grid_surf.fill((0, 0, 0, 0))
        start_col = int(cam_x // TILE_SIZE)
        for ci in range(start_col, start_col + CANVAS_W // TILE_SIZE + 2):
            sx = int(ci * TILE_SIZE - cam_x)
            pygame.draw.line(grid_surf, (100, 120, 160, 40), (sx, 0), (sx, CANVAS_H))
        for ri in range(ROWS + 1):
            pygame.draw.line(grid_surf, (100,120,160,40),(0, ri * TILE_SIZE - cam_y),(CANVAS_W, ri * TILE_SIZE - cam_y))
        screen.blit(grid_surf, (0, 0))

    if in_canvas and 0 <= hover_col < COLS and 0 <= hover_row < ROWS:
        hx = hover_col * TILE_SIZE - cam_x
        hy = hover_row * TILE_SIZE - cam_y
        hs = pygame.Surface((TILE_SIZE, TILE_SIZE), pygame.SRCALPHA)
        hs.fill((100, 230, 100, 110) if not erasing else (230, 80, 80, 110))
        screen.blit(hs, (hx, hy))
        if not erasing:
            hover_surf = get_tile_surf(selected_tile)
            if hover_surf:
                screen.blit(hover_surf, (hx, hy))


def draw_scrollbar():
    bar_rect = pygame.Rect(0, CANVAS_H - 10, CANVAS_W, 10)
    pygame.draw.rect(screen, (32, 34, 52), bar_rect)
    max_cam  = max(1, LEVEL_PX_W - CANVAS_W)
    handle_w = max(24, int((CANVAS_W / LEVEL_PX_W) * CANVAS_W))
    handle_x = int((cam_x / max_cam) * (CANVAS_W - handle_w))
    pygame.draw.rect(screen, (85, 90, 145), (handle_x, CANVAS_H - 8, handle_w, 6), border_radius=3)


def draw_panel(hover_col, hover_row):
    pygame.draw.rect(screen, PANEL_BG, (PANEL_X, 0, PANEL_W, EDITOR_H))
    pygame.draw.line(screen, (65, 68, 108), (PANEL_X, 0), (PANEL_X, EDITOR_H), 2)

    x0 = PANEL_X + 8
    xc = PANEL_X + PANEL_W // 2
    y  = 10

    # Title
    t = font_title.render("LEVEL EDITOR", True, (170, 190, 255))
    screen.blit(t, (xc - t.get_width() // 2, y));  y += 28
    pygame.draw.line(screen, DIVIDER, (x0, y), (PANEL_X + PANEL_W - 8, y));  y += 6

    # ---- Level navigation ----
    info     = _lm.get_level_info()
    total    = len(_lm.levels)
    cur_idx  = _lm.current_index + 1  # 1-based display

    if info:
        ch_pt = font_sm.render(f"Ch.{info.chapter}  Pt.{info.part}  ({cur_idx}/{total})", True, KEY_COL)
        screen.blit(ch_pt, (x0, y));  y += 16
        name_surf = font_sm.render(info.display_name[:22], True, (200, 190, 255))
        screen.blit(name_surf, (x0, y));  y += 16
    else:
        screen.blit(font_sm.render("No levels", True, (180, 80, 80)), (x0, y));  y += 32

    # Prev / Next / New buttons (rendered as small clickable labels)
    btn_y   = y
    btn_col = (80, 160, 255)
    for label, rx in [("< Prev", PANEL_X + 4), ("Next >", PANEL_X + 74), ("+ New", PANEL_X + 148)]:
        pygame.draw.rect(screen, (30, 32, 52), (rx, btn_y, 66, 18), border_radius=3)
        pygame.draw.rect(screen, (60, 65, 110), (rx, btn_y, 66, 18), 1, border_radius=3)
        lbl = font_sm.render(label, True, btn_col)
        screen.blit(lbl, (rx + 33 - lbl.get_width() // 2, btn_y + 2))
    y += 24
    pygame.draw.line(screen, DIVIDER, (x0, y), (PANEL_X + PANEL_W - 8, y));  y += 6

    # Cursor info
    for text, col in [
        (f"Col {hover_col}  Row {hover_row}", INFO_COL),
        (f"X {hover_col * TILE_SIZE}  Y {hover_row * TILE_SIZE}", (105, 120, 148)),
    ]:
        screen.blit(font_sm.render(text, True, col), (x0, y));  y += 17
    y += 4
    pygame.draw.line(screen, DIVIDER, (x0, y), (PANEL_X + PANEL_W - 8, y));  y += 8

    # Selected tile preview
    screen.blit(font_sm.render("Selected tile:", True, INFO_COL), (x0, y));  y += 17
    preview_sz = 48
    _fallback    = next(iter(_tile_cache.values()))
    preview_surf = _tile_cache.get(selected_tile, _fallback)
    preview_img  = pygame.transform.scale(preview_surf, (preview_sz, preview_sz))
    pygame.draw.rect(screen, (35, 38, 58), (x0, y, preview_sz, preview_sz))
    screen.blit(preview_img, (x0, y))
    pygame.draw.rect(screen, (140, 145, 200), (x0, y, preview_sz, preview_sz), 1)
    folder, variant = TILE_MAP.get(selected_tile, ("?", "?"))
    tid_txt = font_sm.render(f"#{selected_tile} {folder}/{variant}", True, KEY_COL)
    screen.blit(tid_txt, (x0 + preview_sz + 6, y + preview_sz // 2 - tid_txt.get_height() // 2))
    y += preview_sz + 6
    pygame.draw.line(screen, DIVIDER, (x0, y), (PANEL_X + PANEL_W - 8, y));  y += 8

    # Palette label + scroll hint
    screen.blit(font.render("TILES", True, (210, 205, 150)), (x0, y))
    hint = font_sm.render("scroll here ↕", True, (90, 95, 130))
    screen.blit(hint, (PANEL_X + PANEL_W - 8 - hint.get_width(), y + 3))
    y += 22   # = PALETTE_AREA_Y

    # ---- Scrollable palette ----
    pal_area = pygame.Rect(PANEL_X, PALETTE_AREA_Y, PANEL_W, PALETTE_AREA_H)
    pal_surf = pygame.Surface((PANEL_W, PALETTE_AREA_H), pygame.SRCALPHA)

    for idx, (tid, _, pal_img, _) in enumerate(_all_tiles):
        row_i  = idx // PALETTE_COLS
        col_i  = idx % PALETTE_COLS
        tx = PALETTE_LEFT + col_i * (PALETTE_TILE_SZ + PALETTE_PAD)
        ty = row_i * (PALETTE_TILE_SZ + PALETTE_PAD) - palette_scroll
        if ty + PALETTE_TILE_SZ < 0 or ty > PALETTE_AREA_H:
            continue
        # Highlight selected
        if tid == selected_tile:
            pygame.draw.rect(pal_surf, (80, 160, 255), (tx - 2, ty - 2, PALETTE_TILE_SZ + 4, PALETTE_TILE_SZ + 4), border_radius=3)
        pal_surf.blit(pal_img, (tx, ty))

    # Scroll indicator bar on right edge of palette
    if PALETTE_MAX_SCR > 0:
        bar_h    = max(20, int((PALETTE_AREA_H / (PALETTE_MAX_SCR + PALETTE_AREA_H)) * PALETTE_AREA_H))
        bar_y    = int((palette_scroll / PALETTE_MAX_SCR) * (PALETTE_AREA_H - bar_h))
        pygame.draw.rect(pal_surf, (55, 58, 90),  (PANEL_W - 6, 0, 5, PALETTE_AREA_H))
        pygame.draw.rect(pal_surf, (100, 105, 160), (PANEL_W - 6, bar_y, 5, bar_h), border_radius=2)

    screen.blit(pal_surf, pal_area.topleft)

    # Bottom: compact key reference
    by = EDITOR_H - 26
    for i, (key, desc) in enumerate([("G", "grid"), ("S", "save"), ("Z", "undo"), ("C", "clear"), ("N", "new")]):
        kx = PANEL_X + 4 + i * 42
        pygame.draw.rect(screen, (38, 40, 62), (kx, by, 40, 18), border_radius=2)
        k = font_sm.render(key, True, KEY_COL)
        d = font_sm.render(desc, True, DESC_COL)
        screen.blit(k, (kx + 3, by + 1))
        screen.blit(d, (kx + 3 + k.get_width() + 2, by + 1))

    # Status flash
    if status_timer > 0:
        st = font.render(status_msg, True, (80, 240, 140))
        screen.blit(st, (xc - st.get_width() // 2, EDITOR_H - 46))


def palette_tile_at(mx, my):
    """Return tile_id if click lands on a palette tile, else None."""
    if not (PANEL_X <= mx < PANEL_X + PANEL_W and PALETTE_AREA_Y <= my < PALETTE_AREA_Y + PALETTE_AREA_H):
        return None
    lx = mx - PANEL_X - PALETTE_LEFT
    ly = my - PALETTE_AREA_Y + palette_scroll
    col_i = lx // (PALETTE_TILE_SZ + PALETTE_PAD)
    row_i = ly // (PALETTE_TILE_SZ + PALETTE_PAD)
    if not (0 <= col_i < PALETTE_COLS):
        return None
    idx = row_i * PALETTE_COLS + col_i
    if 0 <= idx < len(_all_tiles):
        return _all_tiles[idx][0]
    return None


# ------------------------------------------------------------------ #
#  MAIN LOOP                                                          #
# ------------------------------------------------------------------ #
running = True
while running:
    dt = clock.tick(60)
    if status_timer > 0:
        status_timer -= dt

    mx, my    = pygame.mouse.get_pos()
    in_canvas = 0 <= mx < CANVAS_W and 0 <= my < CANVAS_H - 10
    in_panel  = mx >= PANEL_X

    hover_col = max(0, min((mx + cam_x) // TILE_SIZE, COLS - 1))
    hover_row = max(0, min((my + cam_y) // TILE_SIZE, ROWS - 1))

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False

        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_g:
                show_grid = not show_grid
            elif event.key == pygame.K_s:
                save_level(level_grid)
                status_msg   = "Saved!"
                status_timer = 2000
            elif event.key == pygame.K_z:
                if undo_stack:
                    level_grid   = undo_stack.pop()
                    status_msg   = "Undo"
                    status_timer = 800
            elif event.key == pygame.K_c:
                push_undo()
                level_grid   = [[0] * COLS for _ in range(ROWS)]
                status_msg   = "Cleared"
                status_timer = 1500
            elif event.key == pygame.K_n:
                push_undo()
                level_grid   = new_level()
                info         = _lm.get_level_info()
                status_msg   = f"New: Ch.{info.chapter} Pt.{info.part}" if info else "New level"
                status_timer = 2000
            elif event.key == pygame.K_PAGEUP:
                g = nav_level(-1)
                if g is not None:
                    push_undo()
                    level_grid = g
                    info = _lm.get_level_info()
                    status_msg   = f"Loaded Ch.{info.chapter} Pt.{info.part}" if info else "Loaded"
                    status_timer = 2000
                else:
                    status_msg = "Already at first level"
                    status_timer = 1200
            elif event.key == pygame.K_PAGEDOWN:
                g = nav_level(1)
                if g is not None:
                    push_undo()
                    level_grid = g
                    info = _lm.get_level_info()
                    status_msg   = f"Loaded Ch.{info.chapter} Pt.{info.part}" if info else "Loaded"
                    status_timer = 2000
                else:
                    status_msg = "Already at last level"
                    status_timer = 1200

        elif event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 4:   # scroll up
                if in_panel:
                    palette_scroll = max(0, palette_scroll - (PALETTE_TILE_SZ + PALETTE_PAD) * 2)
                else:
                    cam_y = max(0, cam_y - TILE_SIZE * 2)   # 🔥 vertical up

            elif event.button == 5:   # scroll down
                if in_panel:
                    palette_scroll = min(PALETTE_MAX_SCR, palette_scroll + (PALETTE_TILE_SZ + PALETTE_PAD) * 2)
                else:
                    cam_y = min(ROWS * TILE_SIZE - CANVAS_H, cam_y + TILE_SIZE * 2)   # 🔥 vertical down
            elif event.button == 1:
                # Nav buttons in panel header (Prev / Next / New)
                _btn_y = 84   # matches draw_panel btn_y (approx y after level info block)
                _prev_r = pygame.Rect(PANEL_X + 4,   _btn_y, 66, 18)
                _next_r = pygame.Rect(PANEL_X + 74,  _btn_y, 66, 18)
                _new_r  = pygame.Rect(PANEL_X + 148, _btn_y, 66, 18)
                if _prev_r.collidepoint(mx, my):
                    g = nav_level(-1)
                    if g is not None:
                        push_undo(); level_grid = g
                        i2 = _lm.get_level_info()
                        status_msg = f"Ch.{i2.chapter} Pt.{i2.part}" if i2 else "Loaded"
                        status_timer = 2000
                elif _next_r.collidepoint(mx, my):
                    g = nav_level(1)
                    if g is not None:
                        push_undo(); level_grid = g
                        i2 = _lm.get_level_info()
                        status_msg = f"Ch.{i2.chapter} Pt.{i2.part}" if i2 else "Loaded"
                        status_timer = 2000
                elif _new_r.collidepoint(mx, my):
                    push_undo(); level_grid = new_level()
                    i2 = _lm.get_level_info()
                    status_msg = f"New Ch.{i2.chapter} Pt.{i2.part}" if i2 else "New"
                    status_timer = 2000
                tid = palette_tile_at(mx, my)
                if tid is not None:
                    selected_tile = tid
                    erasing = False
                elif in_canvas:
                    push_undo()
                    painting = True
                    level_grid[hover_row][hover_col] = selected_tile
            elif event.button == 3:
                if in_canvas:
                    push_undo()
                    erasing  = True
                    level_grid[hover_row][hover_col] = 0

        elif event.type == pygame.MOUSEBUTTONUP:
            if event.button == 1:
                painting = False
            elif event.button == 3:
                erasing  = False

    # Drag-paint
    if in_canvas:
        if painting:
            level_grid[hover_row][hover_col] = selected_tile
        if erasing:
            level_grid[hover_row][hover_col] = 0

    # Keyboard pan
    keys = pygame.key.get_pressed()
    speed = 10
    if keys[pygame.K_LSHIFT]:
        speed = 25   # turbo

    if keys[pygame.K_LEFT]:
        cam_x = max(0, cam_x - speed)
    if keys[pygame.K_RIGHT]:
        cam_x = min(LEVEL_PX_W - CANVAS_W, cam_x + speed)

    if keys[pygame.K_UP]:
        cam_y = max(0, cam_y - speed)
    if keys[pygame.K_DOWN]:
        cam_y = min(ROWS * TILE_SIZE - CANVAS_H, cam_y + speed)

    draw_canvas(hover_col, hover_row, in_canvas)
    draw_scrollbar()
    draw_panel(hover_col, hover_row)
    pygame.display.flip()

pygame.quit()
sys.exit()
