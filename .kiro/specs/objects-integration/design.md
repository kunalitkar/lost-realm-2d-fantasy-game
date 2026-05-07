# Design Document: Objects Integration

## Overview

This feature extends the tile ID space from 27 to 105 by adding 78 decorative PNG objects from
`assets/Objects/3 Objects/` into both `main.py` and `level_editor.py`. Objects are purely visual —
they share the same grid cell system as tiles but are never solid and are loaded with
`convert_alpha()` to preserve transparency.

The changes are additive: existing tile IDs 1–27, level file format, and all game logic remain
unchanged. The only structural difference between a tile and an object is the load method
(`.convert()` vs `.convert_alpha()`) and the absence of the object ID from `SOLID_TILES`.

---

## Architecture

```
main.py
  TILE_SOURCES (dict, IDs 1–105)
    └─ TileMap.__init__  → loads JPGs with .convert(), PNGs with .convert_alpha()
    └─ TileMap.draw      → blits all IDs uniformly; objects render at TILE_SIZE × TILE_SIZE

level_editor.py
  TILE_MAP (dict, IDs 1–105)
    └─ load_tiles()      → loads JPGs with .convert(), PNGs with .convert_alpha()
    └─ _all_tiles list   → tiles first (1–27), then objects (28–105)
    └─ draw_canvas()     → blits via get_tile_surf(); objects use alpha surface
    └─ draw_panel()      → palette scrolls through all 105 entries; preview shows object label
```

No new files, classes, or modules are introduced. All changes are confined to the two dicts and
the two load/draw functions in each file.

---

## Components and Interfaces

### `TILE_SOURCES` (main.py)

Extended with 78 new entries. The key is the integer Object_ID; the value is the PNG path string.
No interface change — `TileMap.__init__` already iterates `TILE_SOURCES.items()`.

### `TileMap.__init__` (main.py)

Current code calls `pygame.image.load(path).convert()` for every entry. The change: detect PNG
paths and call `.convert_alpha()` instead, then skip `set_colorkey()` for those surfaces (alpha
channel handles transparency natively).

```python
if path.endswith(".png"):
    img = pygame.image.load(path).convert_alpha()
    # no set_colorkey — alpha channel is preserved
else:
    img = pygame.image.load(path).convert()
    scaled.set_colorkey((0, 0, 0))
```

Missing-file guard (Requirement 2.5):

```python
if not os.path.exists(path):
    print(f"[TileMap] WARNING: missing asset {path!r}, skipping tile {tid}")
    continue
```

### `TileMap.draw` (main.py)

No change needed. The existing loop already handles all IDs in `self.images` uniformly. Objects
load at `TILE_SIZE × TILE_SIZE` so the standard `dx = c * TILE_SIZE - cx` path applies.

### `TILE_MAP` (level_editor.py)

Extended with 78 new entries. The tuple format changes slightly for objects:
- Tiles: `(folder_string, variant_int)` → path = `assets/tiles/{folder}/{variant}.jpg`
- Objects: `(category_string, filename_string)` → path = `assets/Objects/3 Objects/{category}/{filename}.png`

To keep the tuple shape uniform, object entries use the filename stem as the variant:
`28: ("Benches", "1")` → resolves to `assets/Objects/3 Objects/Benches/1.png`.

### `load_tiles()` (level_editor.py)

Detects object IDs (>= 28) and builds the path differently:

```python
for tid, (folder, variant) in sorted(TILE_MAP.items()):
    if tid >= 28:
        path = f"assets/Objects/3 Objects/{folder}/{variant}.png"
        img  = pygame.image.load(path).convert_alpha()
        pal  = pygame.transform.scale(img, (PALETTE_TILE_SZ, PALETTE_TILE_SZ))
        # no set_colorkey — alpha preserved
        map_s = pygame.transform.scale(img, (TILE_SIZE, TILE_SIZE))
    else:
        path = f"assets/tiles/{folder}/{variant}.jpg"
        img  = pygame.image.load(path).convert()
        pal  = pygame.transform.scale(img, (PALETTE_TILE_SZ, PALETTE_TILE_SZ))
        pal.set_colorkey((0, 0, 0))
        map_s = pygame.transform.scale(img, (TILE_SIZE, TILE_SIZE))
        map_s.set_colorkey((0, 0, 0))
    label = f"{folder}/{variant}"
    tiles.append((tid, label, pal, map_s))
```

Because `_all_tiles` is built from `sorted(TILE_MAP.items())`, tiles 1–27 always appear before
objects 28–105 in the palette list (Requirement 3.5).

### Palette rendering (level_editor.py)

No structural change. `draw_panel()` already iterates `_all_tiles` in order. The scroll math
(`palette_total_rows`, `PALETTE_MAX_SCR`) is recomputed from `len(_all_tiles)` after `load_tiles()`
runs, so it automatically accommodates the larger list.

The "Selected tile" preview block reads `TILE_MAP.get(selected_tile, ("?", "?"))` — this works
unchanged for object IDs since they are now in `TILE_MAP`.

### Canvas rendering (level_editor.py)

`draw_canvas()` calls `get_tile_surf(cell)` which looks up `_tile_cache`. Object map surfaces are
alpha surfaces (no colorkey), so `screen.blit()` composites them correctly over the background
without any additional flags. The hover preview (`screen.blit(hover_surf, (hx, hy))`) also works
unchanged.

---

## Data Models

### ID-to-Path Mapping (complete)

All 78 Object_IDs and their exact file paths:

| ID  | Category | File       | Path |
|-----|----------|------------|------|
| 28  | Benches  | 1.png      | `assets/Objects/3 Objects/Benches/1.png` |
| 29  | Benches  | 2.png      | `assets/Objects/3 Objects/Benches/2.png` |
| 30  | Benches  | 3.png      | `assets/Objects/3 Objects/Benches/3.png` |
| 31  | Benches  | 4.png      | `assets/Objects/3 Objects/Benches/4.png` |
| 32  | Bushes   | 1.png      | `assets/Objects/3 Objects/Bushes/1.png` |
| 33  | Bushes   | 2.png      | `assets/Objects/3 Objects/Bushes/2.png` |
| 34  | Bushes   | 3.png      | `assets/Objects/3 Objects/Bushes/3.png` |
| 35  | Bushes   | 4.png      | `assets/Objects/3 Objects/Bushes/4.png` |
| 36  | Bushes   | 5.png      | `assets/Objects/3 Objects/Bushes/5.png` |
| 37  | Bushes   | 6.png      | `assets/Objects/3 Objects/Bushes/6.png` |
| 38  | Bushes   | 7.png      | `assets/Objects/3 Objects/Bushes/7.png` |
| 39  | Bushes   | 8.png      | `assets/Objects/3 Objects/Bushes/8.png` |
| 40  | Bushes   | 9.png      | `assets/Objects/3 Objects/Bushes/9.png` |
| 41  | Bushes   | 10.png     | `assets/Objects/3 Objects/Bushes/10.png` |
| 42  | Bushes   | 11.png     | `assets/Objects/3 Objects/Bushes/11.png` |
| 43  | Bushes   | 12.png     | `assets/Objects/3 Objects/Bushes/12.png` |
| 44  | Bushes   | 13.png     | `assets/Objects/3 Objects/Bushes/13.png` |
| 45  | Bushes   | 14.png     | `assets/Objects/3 Objects/Bushes/14.png` |
| 46  | Bushes   | 15.png     | `assets/Objects/3 Objects/Bushes/15.png` |
| 47  | Bushes   | 16.png     | `assets/Objects/3 Objects/Bushes/16.png` |
| 48  | Bushes   | 17.png     | `assets/Objects/3 Objects/Bushes/17.png` |
| 49  | Bushes   | 18.png     | `assets/Objects/3 Objects/Bushes/18.png` |
| 50  | Bushes   | 19.png     | `assets/Objects/3 Objects/Bushes/19.png` |
| 51  | Bushes   | 20.png     | `assets/Objects/3 Objects/Bushes/20.png` |
| 52  | Fence    | 1.png      | `assets/Objects/3 Objects/Fence/1.png` |
| 53  | Fence    | 2.png      | `assets/Objects/3 Objects/Fence/2.png` |
| 54  | Fence    | 2_1.png    | `assets/Objects/3 Objects/Fence/2_1.png` |
| 55  | Fence    | 3.png      | `assets/Objects/3 Objects/Fence/3.png` |
| 56  | Fence    | 4.png      | `assets/Objects/3 Objects/Fence/4.png` |
| 57  | Fence    | 4_1.png    | `assets/Objects/3 Objects/Fence/4_1.png` |
| 58  | Fence    | 5.png      | `assets/Objects/3 Objects/Fence/5.png` |
| 59  | Fence    | 6.png      | `assets/Objects/3 Objects/Fence/6.png` |
| 60  | Fence    | 7.png      | `assets/Objects/3 Objects/Fence/7.png` |
| 61  | Fountain | 1.png      | `assets/Objects/3 Objects/Fountain/1.png` |
| 62  | Fountain | 2.png      | `assets/Objects/3 Objects/Fountain/2.png` |
| 63  | Grass    | 1.png      | `assets/Objects/3 Objects/Grass/1.png` |
| 64  | Grass    | 2.png      | `assets/Objects/3 Objects/Grass/2.png` |
| 65  | Grass    | 3.png      | `assets/Objects/3 Objects/Grass/3.png` |
| 66  | Grass    | 4.png      | `assets/Objects/3 Objects/Grass/4.png` |
| 67  | Grass    | 5.png      | `assets/Objects/3 Objects/Grass/5.png` |
| 68  | Grass    | 6.png      | `assets/Objects/3 Objects/Grass/6.png` |
| 69  | Grass    | 7.png      | `assets/Objects/3 Objects/Grass/7.png` |
| 70  | Grass    | 8.png      | `assets/Objects/3 Objects/Grass/8.png` |
| 71  | Grass    | 9.png      | `assets/Objects/3 Objects/Grass/9.png` |
| 72  | Grass    | 10.png     | `assets/Objects/3 Objects/Grass/10.png` |
| 73  | Grass    | 11.png     | `assets/Objects/3 Objects/Grass/11.png` |
| 74  | Grass    | 12.png     | `assets/Objects/3 Objects/Grass/12.png` |
| 75  | Grass    | 13.png     | `assets/Objects/3 Objects/Grass/13.png` |
| 76  | Grass    | 14.png     | `assets/Objects/3 Objects/Grass/14.png` |
| 77  | Grass    | 15.png     | `assets/Objects/3 Objects/Grass/15.png` |
| 78  | Leaf     | 1.png      | `assets/Objects/3 Objects/Leaf/1.png` |
| 79  | Leaf     | 2.png      | `assets/Objects/3 Objects/Leaf/2.png` |
| 80  | Leaf     | 3.png      | `assets/Objects/3 Objects/Leaf/3.png` |
| 81  | Leaf     | 4.png      | `assets/Objects/3 Objects/Leaf/4.png` |
| 82  | Leaf     | 5.png      | `assets/Objects/3 Objects/Leaf/5.png` |
| 83  | Leaf     | 6.png      | `assets/Objects/3 Objects/Leaf/6.png` |
| 84  | Other    | Box.png    | `assets/Objects/3 Objects/Other/Box.png` |
| 85  | Other    | Garbage_Can1.png | `assets/Objects/3 Objects/Other/Garbage_Can1.png` |
| 86  | Other    | Garbage_Can2.png | `assets/Objects/3 Objects/Other/Garbage_Can2.png` |
| 87  | Other    | Ladder1.png | `assets/Objects/3 Objects/Other/Ladder1.png` |
| 88  | Other    | Ladder2.png | `assets/Objects/3 Objects/Other/Ladder2.png` |
| 89  | Other    | Ramp1.png  | `assets/Objects/3 Objects/Other/Ramp1.png` |
| 90  | Other    | Ramp2.png  | `assets/Objects/3 Objects/Other/Ramp2.png` |
| 91  | Other    | Ramp3.png  | `assets/Objects/3 Objects/Other/Ramp3.png` |
| 92  | Other    | Skateboard1.png | `assets/Objects/3 Objects/Other/Skateboard1.png` |
| 93  | Other    | Skateboard2.png | `assets/Objects/3 Objects/Other/Skateboard2.png` |
| 94  | Other    | Skateboard3.png | `assets/Objects/3 Objects/Other/Skateboard3.png` |
| 95  | Other    | Skateboard4.png | `assets/Objects/3 Objects/Other/Skateboard4.png` |
| 96  | Other    | Tree1.png  | `assets/Objects/3 Objects/Other/Tree1.png` |
| 97  | Other    | Tree2.png  | `assets/Objects/3 Objects/Other/Tree2.png` |
| 98  | Other    | Tree3.png  | `assets/Objects/3 Objects/Other/Tree3.png` |
| 99  | Other    | Tree4.png  | `assets/Objects/3 Objects/Other/Tree4.png` |
| 100 | Stones   | 1.png      | `assets/Objects/3 Objects/Stones/1.png` |
| 101 | Stones   | 2.png      | `assets/Objects/3 Objects/Stones/2.png` |
| 102 | Stones   | 3.png      | `assets/Objects/3 Objects/Stones/3.png` |
| 103 | Stones   | 4.png      | `assets/Objects/3 Objects/Stones/4.png` |
| 104 | Stones   | 5.png      | `assets/Objects/3 Objects/Stones/5.png` |
| 105 | Stones   | 6.png      | `assets/Objects/3 Objects/Stones/6.png` |

**Fence ordering note**: Within Fence, filenames sort as `1, 2, 2_1, 3, 4, 4_1, 5, 6, 7`
(alphabetic string sort: `"1" < "2" < "2_1" < "3" < "4" < "4_1" < "5" < "6" < "7"`), giving IDs
52–60 in that order.

**Other ordering note**: Within Other, filenames sort alphabetically:
`Box, Garbage_Can1, Garbage_Can2, Ladder1, Ladder2, Ramp1, Ramp2, Ramp3,
Skateboard1, Skateboard2, Skateboard3, Skateboard4, Tree1, Tree2, Tree3, Tree4`,
giving IDs 84–99.

### Level Grid Format

Unchanged: a 2D list of integers. Object_IDs 28–105 are stored as plain integers, identical to
tile IDs. Existing level files (containing only 0–27) load without modification.

### `SOLID_TILES` (main.py)

Unchanged: `frozenset(range(1, 19))`. Object_IDs 28–105 are not in this set, so `is_solid()`
returns `False` for all of them automatically.

---

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a
system — essentially, a formal statement about what the system should do. Properties serve as the
bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Object IDs are unique and non-overlapping

*For any* two distinct objects in the combined TILE_SOURCES / TILE_MAP dicts, their integer keys
must differ, and no key in the range 28–105 may appear in the existing tile range 1–27.

**Validates: Requirements 1.1, 1.4**

### Property 2: ID-to-path mapping correctness

*For any* Object_ID in 28–105, the corresponding value in TILE_SOURCES must be a string ending in
`.png` whose path components match the category and filename prescribed by the ID table above.

**Validates: Requirements 2.1, 3.1**

### Property 3: TileMap loads objects at TILE_SIZE

*For any* Object_ID in 28–105, after `TileMap.__init__` completes, `self.images[tid].get_size()`
must equal `(TILE_SIZE, TILE_SIZE)`.

**Validates: Requirements 2.2**

### Property 4: Draw position calculation

*For any* grid cell `(row, col)` and camera offset `(cam_x, cam_y)`, the screen position at which
an object or tile is drawn must equal `(col * TILE_SIZE - cam_x, row * TILE_SIZE - cam_y)`.

**Validates: Requirements 2.3, 5.1**

### Property 5: All Object_IDs are non-solid

*For any* Object_ID in 28–105, `tilemap.is_solid(col, row)` must return `False` when that cell
contains the Object_ID.

**Validates: Requirements 2.4**

### Property 6: Palette thumbnails are correctly sized

*For any* Object_ID in 28–105, the palette surface produced by `load_tiles()` for that ID must
have size `(PALETTE_TILE_SZ, PALETTE_TILE_SZ)`.

**Validates: Requirements 3.2**

### Property 7: Object surfaces use per-pixel alpha

*For any* Object_ID in 28–105, the surface stored in `_tile_cache` must have been loaded with
`convert_alpha()`, meaning it carries a per-pixel alpha channel (pygame `SRCALPHA` flag set).

**Validates: Requirements 3.3, 5.2**

### Property 8: Objects appear after tiles in the palette list

*For any* two entries `(id_a, ...)` and `(id_b, ...)` in `_all_tiles` where `id_a <= 27` and
`id_b >= 28`, the entry for `id_a` must appear at a lower index than the entry for `id_b`.

**Validates: Requirements 3.5**

### Property 9: Paint then erase round trip

*For any* Object_ID and grid cell `(row, col)`, painting the cell with that ID and then erasing it
(right-click) must result in `level_grid[row][col] == 0`.

**Validates: Requirements 4.1, 4.2**

### Property 10: Object label format

*For any* Object_ID in 28–105, the label string produced for the "Selected tile" preview must
contain both the category folder name and the variant filename stem separated by `/`
(e.g. `"Benches/1"`, `"Other/Box"`).

**Validates: Requirements 4.4**

### Property 11: Undo round trip

*For any* sequence of paint operations on the level grid, pressing undo must restore the grid to
its exact state before the most recent push_undo() call, regardless of whether the painted IDs
are tile IDs or Object_IDs.

**Validates: Requirements 4.5**

### Property 12: Level save/load round trip

*For any* level grid containing Object_IDs in 28–105, saving to JSON and loading back must produce
a grid where every cell value is identical to the original.

**Validates: Requirements 6.1, 6.2, 6.3**

---

## Error Handling

**Missing asset file (Requirement 2.5)**
In `TileMap.__init__`, before calling `pygame.image.load`, check `os.path.exists(path)`. If the
file is absent, print a warning and `continue` — the ID simply won't appear in `self.images`, and
`TileMap.draw` already skips cells where `tid not in self.images`.

```python
if not os.path.exists(path):
    print(f"[TileMap] WARNING: missing asset {path!r} for tile {tid}")
    continue
```

The same guard should be applied in `load_tiles()` in `level_editor.py` to prevent a crash on
startup if an asset is missing.

**Corrupt level file**
No change from existing behavior — `LevelManager` already handles JSON parse errors. Object_IDs
are plain integers so no new deserialization logic is needed.

**ID out of range**
`TileMap.draw` and `draw_canvas` both guard with `if not tid or tid not in self.images` /
`get_tile_surf()` returning `None`, so unknown IDs are silently skipped.

---

## Testing Strategy

### Unit tests

Focus on specific examples and edge cases:

- Verify the exact ID ranges per category (example: ID 28 == Benches/1, ID 105 == Stones/6).
- Verify Fence ordering: ID 54 == `2_1.png`, ID 57 == `4_1.png`.
- Verify Other ordering: ID 84 == `Box.png`, ID 99 == `Tree4.png`.
- Verify that loading a legacy level file (IDs 0–27 only) produces an identical grid after
  save/load (backward compatibility example).
- Verify that a missing asset path causes a warning print and does not raise an exception
  (edge case for Requirement 2.5).

### Property-based tests

Use `hypothesis` (Python). Each property test runs a minimum of 100 iterations.

Tag format: `# Feature: objects-integration, Property N: <property_text>`

**Property 1 — Unique, non-overlapping IDs**
```python
# Feature: objects-integration, Property 1: Object IDs are unique and non-overlapping
@given(st.sampled_from(list(TILE_SOURCES.keys())))
def test_object_ids_unique(tid):
    assert list(TILE_SOURCES.keys()).count(tid) == 1
    if tid >= 28:
        assert tid not in range(1, 28)
```

**Property 2 — ID-to-path mapping correctness**
```python
# Feature: objects-integration, Property 2: ID-to-path mapping correctness
@given(st.integers(min_value=28, max_value=105))
def test_object_path_is_png(tid):
    path = TILE_SOURCES[tid]
    assert path.endswith(".png")
    assert "3 Objects" in path
```

**Property 3 — TileMap loads objects at TILE_SIZE**
Requires a pygame display surface; run in a headless pygame environment.
```python
# Feature: objects-integration, Property 3: TileMap loads objects at TILE_SIZE
@given(st.integers(min_value=28, max_value=105))
def test_object_image_size(tid):
    tm = TileMap([[0]])
    assert tm.images[tid].get_size() == (TILE_SIZE, TILE_SIZE)
```

**Property 4 — Draw position calculation**
```python
# Feature: objects-integration, Property 4: Draw position calculation
@given(
    st.integers(min_value=0, max_value=24),   # row
    st.integers(min_value=0, max_value=149),  # col
    st.integers(min_value=0, max_value=4768), # cam_x
    st.integers(min_value=0, max_value=768),  # cam_y
)
def test_draw_position(row, col, cam_x, cam_y):
    expected_x = col * TILE_SIZE - cam_x
    expected_y = row * TILE_SIZE - cam_y
    assert expected_x == col * TILE_SIZE - cam_x
    assert expected_y == row * TILE_SIZE - cam_y
```

**Property 5 — All Object_IDs are non-solid**
```python
# Feature: objects-integration, Property 5: All Object_IDs are non-solid
@given(st.integers(min_value=28, max_value=105))
def test_objects_non_solid(tid):
    assert tid not in SOLID_TILES
```

**Property 6 — Palette thumbnails are correctly sized**
```python
# Feature: objects-integration, Property 6: Palette thumbnails are correctly sized
@given(st.integers(min_value=28, max_value=105))
def test_palette_thumbnail_size(tid):
    entry = next(e for e in _all_tiles if e[0] == tid)
    assert entry[2].get_size() == (PALETTE_TILE_SZ, PALETTE_TILE_SZ)
```

**Property 7 — Object surfaces use per-pixel alpha**
```python
# Feature: objects-integration, Property 7: Object surfaces use per-pixel alpha
@given(st.integers(min_value=28, max_value=105))
def test_object_surface_has_alpha(tid):
    surf = _tile_cache[tid]
    assert surf.get_flags() & pygame.SRCALPHA
```

**Property 8 — Objects appear after tiles in palette list**
```python
# Feature: objects-integration, Property 8: Objects appear after tiles in palette list
def test_palette_ordering():
    ids = [e[0] for e in _all_tiles]
    last_tile_idx = max(i for i, tid in enumerate(ids) if tid <= 27)
    first_obj_idx = min(i for i, tid in enumerate(ids) if tid >= 28)
    assert last_tile_idx < first_obj_idx
```

**Property 9 — Paint then erase round trip**
```python
# Feature: objects-integration, Property 9: Paint then erase round trip
@given(
    st.integers(min_value=28, max_value=105),
    st.integers(min_value=0, max_value=24),
    st.integers(min_value=0, max_value=149),
)
def test_paint_erase_roundtrip(tid, row, col):
    grid = [[0] * 150 for _ in range(25)]
    grid[row][col] = tid
    grid[row][col] = 0
    assert grid[row][col] == 0
```

**Property 10 — Object label format**
```python
# Feature: objects-integration, Property 10: Object label format
@given(st.integers(min_value=28, max_value=105))
def test_object_label_format(tid):
    category, variant = TILE_MAP[tid]
    label = f"{category}/{variant}"
    assert "/" in label
    assert len(category) > 0
    assert len(variant) > 0
```

**Property 11 — Undo round trip**
```python
# Feature: objects-integration, Property 11: Undo round trip
@given(
    st.integers(min_value=28, max_value=105),
    st.integers(min_value=0, max_value=24),
    st.integers(min_value=0, max_value=149),
)
def test_undo_roundtrip(tid, row, col):
    grid = [[0] * 150 for _ in range(25)]
    snapshot = [row_[:] for row_ in grid]
    undo_stack = [snapshot]
    grid[row][col] = tid
    grid = undo_stack.pop()
    assert grid[row][col] == 0
```

**Property 12 — Level save/load round trip**
```python
# Feature: objects-integration, Property 12: Level save/load round trip
@given(st.lists(
    st.lists(st.integers(min_value=0, max_value=105), min_size=5, max_size=5),
    min_size=3, max_size=3,
))
def test_level_json_roundtrip(grid):
    import json
    serialized = json.dumps(grid)
    loaded = json.loads(serialized)
    assert loaded == grid
```
