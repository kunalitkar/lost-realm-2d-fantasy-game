# Implementation Plan: Objects Integration

## Overview

Extend `main.py` and `level_editor.py` to support 78 decorative PNG objects (IDs 28–105) from
`assets/Objects/3 Objects/`. All changes are additive and confined to those two files.

## Tasks

- [x] 1. Extend TILE_SOURCES in main.py with 78 object entries
  - Add entries for IDs 28–105 to the `TILE_SOURCES` dict, mapping each Object_ID to its PNG
    path under `assets/Objects/3 Objects/` per the ID table in the design document
  - Follow category order: Benches (28–31), Bushes (32–51), Fence (52–60), Fountain (61–62),
    Grass (63–77), Leaf (78–83), Other (84–99), Stones (100–105)
  - Use exact filenames from the design table (including `2_1.png`, `4_1.png`, `Box.png`, etc.)
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 2.1_

- [-] 2. Update TileMap.__init__ in main.py
  - [-] 2.1 Add missing-file guard before pygame.image.load
    - Check `os.path.exists(path)` and print a warning then `continue` if absent
    - _Requirements: 2.5_
  - [-] 2.2 Add PNG branch to load objects with convert_alpha()
    - Detect `.png` paths and call `.convert_alpha()` instead of `.convert()`; skip
      `set_colorkey()` for those surfaces
    - _Requirements: 2.2_
  - [ ]* 2.3 Write property test for Property 3: TileMap loads objects at TILE_SIZE
    - **Property 3: TileMap loads objects at TILE_SIZE**
    - **Validates: Requirements 2.2**
  - [ ]* 2.4 Write property test for Property 5: All Object_IDs are non-solid
    - **Property 5: All Object_IDs are non-solid**
    - **Validates: Requirements 2.4**

- [~] 3. Checkpoint — Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [~] 4. Extend TILE_MAP in level_editor.py with 78 object entries
  - Add entries for IDs 28–105 to the `TILE_MAP` dict using `(category_string, filename_stem)`
    tuples (e.g. `28: ("Benches", "1")`)
  - Follow the same category/ID order and exact filenames as TILE_SOURCES
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 3.1_
  - [ ]* 4.1 Write property test for Property 1: Object IDs are unique and non-overlapping
    - **Property 1: Object IDs are unique and non-overlapping**
    - **Validates: Requirements 1.1, 1.4**
  - [ ]* 4.2 Write property test for Property 2: ID-to-path mapping correctness
    - **Property 2: ID-to-path mapping correctness**
    - **Validates: Requirements 2.1, 3.1**
  - [ ]* 4.3 Write property test for Property 10: Object label format
    - **Property 10: Object label format**
    - **Validates: Requirements 4.4**

- [~] 5. Update load_tiles() in level_editor.py to handle PNG objects
  - For `tid >= 28`: build path as `assets/Objects/3 Objects/{folder}/{variant}.png` and load
    with `.convert_alpha()`; omit `set_colorkey()` for palette and map surfaces
  - For `tid < 28`: keep existing `.jpg` / `.convert()` / `set_colorkey()` path unchanged
  - Add missing-file guard (print warning and skip) consistent with main.py
  - _Requirements: 2.2, 3.2, 3.3, 3.5, 5.2_
  - [ ]* 5.1 Write property test for Property 6: Palette thumbnails are correctly sized
    - **Property 6: Palette thumbnails are correctly sized**
    - **Validates: Requirements 3.2**
  - [ ]* 5.2 Write property test for Property 7: Object surfaces use per-pixel alpha
    - **Property 7: Object surfaces use per-pixel alpha**
    - **Validates: Requirements 3.3, 5.2**
  - [ ]* 5.3 Write property test for Property 8: Objects appear after tiles in palette list
    - **Property 8: Objects appear after tiles in palette list**
    - **Validates: Requirements 3.5**

- [~] 6. Checkpoint — Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 7. Write remaining property-based tests
  - [ ]* 7.1 Write property test for Property 4: Draw position calculation
    - **Property 4: Draw position calculation**
    - **Validates: Requirements 2.3, 5.1**
  - [ ]* 7.2 Write property test for Property 9: Paint then erase round trip
    - **Property 9: Paint then erase round trip**
    - **Validates: Requirements 4.1, 4.2**
  - [ ]* 7.3 Write property test for Property 11: Undo round trip
    - **Property 11: Undo round trip**
    - **Validates: Requirements 4.5**
  - [ ]* 7.4 Write property test for Property 12: Level save/load round trip
    - **Property 12: Level save/load round trip**
    - **Validates: Requirements 6.1, 6.2, 6.3**

- [~] 8. Final checkpoint — Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for a faster MVP
- Property tests use `hypothesis`; see design.md for the exact test stubs
- No new files, classes, or modules are needed — all changes are in `main.py` and `level_editor.py`
- `SOLID_TILES` in `main.py` requires no change; IDs 28–105 are outside `range(1, 19)` automatically
