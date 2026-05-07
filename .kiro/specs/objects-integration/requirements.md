# Requirements Document

## Introduction

Add all 78 decorative/prop objects from `assets/Objects/3 Objects` into both the main game (`main.py`) and the level editor (`level_editor.py`). Objects are PNG files organized in 8 sub-categories: Benches (4), Bushes (20), Fence (9), Fountain (2), Grass (15), Leaf (6), Other (16), Stones (6). They are purely visual/decorative — they do not affect collision or game logic. The level editor must allow placing and erasing them via the existing palette system, and the main game must render them at runtime when loading a level.

## Glossary

- **Object**: A decorative PNG asset from `assets/Objects/3 Objects/`, identified by a unique integer tile ID.
- **Object_ID**: An integer in the range 28–105 assigned to each object, extending the existing tile ID space (1–27).
- **TILE_SOURCES**: The dict in `main.py` that maps tile IDs to image file paths for runtime loading.
- **TILE_MAP**: The dict in `level_editor.py` that maps tile IDs to `(category, variant)` tuples for palette display.
- **TileMap**: The class in `main.py` responsible for loading and rendering tiles and objects.
- **Palette**: The scrollable tile-picker panel in `level_editor.py`.
- **Level_Grid**: The 2D integer array stored in JSON level files representing placed tile/object IDs per cell.
- **Decorative_Object**: An object that is rendered on the canvas but has no collision box and does not affect gameplay logic.
- **Category**: One of the 8 sub-folders under `assets/Objects/3 Objects/` (Benches, Bushes, Fence, Fountain, Grass, Leaf, Other, Stones).

---

## Requirements

### Requirement 1: Object ID Assignment

**User Story:** As a developer, I want every object in `assets/Objects/3 Objects` to have a unique tile ID, so that objects can be stored in level grids and referenced consistently between the editor and the game.

#### Acceptance Criteria

1. THE Object_ID system SHALL assign unique integer IDs starting at 28, continuing sequentially through all 78 objects across all 8 categories.
2. THE Object_ID system SHALL assign IDs in category order: Benches (28–31), Bushes (32–51), Fence (52–60), Fountain (61–62), Grass (63–77), Leaf (78–83), Other (84–99), Stones (100–105).
3. THE Object_ID system SHALL assign IDs within each category in ascending numeric/alphabetic filename order (e.g. `1.png` before `2.png`, `Box.png` before `Garbage_Can1.png`).
4. THE Object_ID system SHALL not reuse or overlap any existing tile IDs (1–27).

---

### Requirement 2: Object Loading in Main Game

**User Story:** As a player, I want objects placed in a level to appear on screen when I play, so that the game world looks as designed in the editor.

#### Acceptance Criteria

1. THE TILE_SOURCES dict SHALL include an entry for every Object_ID (28–105) mapping to the correct PNG path under `assets/Objects/3 Objects/`.
2. WHEN the TileMap is initialized, THE TileMap SHALL load and scale each object image to `TILE_SIZE × TILE_SIZE` pixels for standard objects.
3. WHEN the TileMap renders a frame, THE TileMap SHALL draw each object at its grid cell position offset by the camera, using the same rendering path as existing tiles.
4. THE TileMap SHALL treat all Object_IDs as non-solid, so objects do not block player or enemy movement.
5. IF an object image file is missing at runtime, THEN THE TileMap SHALL skip rendering that cell and print a warning to stdout rather than raising an exception.

---

### Requirement 3: Object Display in Level Editor Palette

**User Story:** As a level designer, I want to see all objects in the editor palette, so that I can select and place them in levels.

#### Acceptance Criteria

1. THE TILE_MAP dict in `level_editor.py` SHALL include an entry for every Object_ID (28–105) mapping to a `(category_folder, variant)` tuple that resolves to the correct PNG path.
2. WHEN the palette is rendered, THE Palette SHALL display object thumbnails scaled to `PALETTE_TILE_SZ × PALETTE_TILE_SZ` pixels alongside existing tile thumbnails.
3. THE Palette SHALL load object images using `pygame.image.load(...).convert_alpha()` to preserve PNG transparency.
4. WHEN a user scrolls the palette, THE Palette SHALL scroll smoothly to reveal all object entries beyond the visible area.
5. THE Palette SHALL display objects grouped after all existing tiles (IDs 1–27) in the scrollable list.

---

### Requirement 4: Placing and Erasing Objects in the Level Editor

**User Story:** As a level designer, I want to paint and erase objects on the canvas using the same controls as tiles, so that my workflow is unchanged.

#### Acceptance Criteria

1. WHEN a user selects an object from the palette and left-click-drags on the canvas, THE Level_Editor SHALL write the selected Object_ID into the Level_Grid cells under the cursor.
2. WHEN a user right-click-drags on a cell containing an Object_ID, THE Level_Editor SHALL set that cell to 0 (empty).
3. WHEN an object is selected, THE Level_Editor SHALL display the object thumbnail in the "Selected tile" preview area in the panel.
4. WHEN an object is selected, THE Level_Editor SHALL display the object's category and variant label (e.g. `Benches/1`) next to the preview.
5. THE Level_Editor SHALL include object placements in the undo stack so that Ctrl+Z / Z reverts object paint operations.

---

### Requirement 5: Object Rendering on Canvas in Level Editor

**User Story:** As a level designer, I want placed objects to appear on the canvas immediately after painting, so that I can see the level as it will look in the game.

#### Acceptance Criteria

1. WHEN an Object_ID is present in a Level_Grid cell, THE Level_Editor canvas SHALL render the corresponding object image at the correct screen position accounting for camera offset.
2. THE Level_Editor SHALL render objects using `convert_alpha()` surfaces so PNG transparency is respected on the canvas.
3. WHEN the user hovers over a canvas cell with an object selected, THE Level_Editor SHALL show the object thumbnail as a semi-transparent hover preview on that cell.

---

### Requirement 6: Level File Compatibility

**User Story:** As a developer, I want levels saved with objects to load correctly in both the editor and the game, so that no data is lost between sessions.

#### Acceptance Criteria

1. WHEN a level containing Object_IDs is saved, THE Level_Manager SHALL serialize Object_IDs as integers in the JSON grid array, identical to how tile IDs are stored.
2. WHEN a level JSON file containing Object_IDs is loaded by `main.py`, THE TileMap SHALL render all objects at their stored positions.
3. WHEN a level JSON file containing Object_IDs is loaded by `level_editor.py`, THE Level_Editor SHALL display all objects at their stored positions on the canvas.
4. THE Level_Grid format SHALL remain a flat 2D integer array so that existing level files without objects continue to load without modification.
