"""
level_manager.py — Multi-level system for Lost Realm.

Level files live in:
    levels/
        chapter1/
            part1.json
            part2.json
        chapter2/
            part1.json

Each JSON file:
    {
        "chapter": 1,
        "part": 1,
        "display_name": "The Forest Gate",
        "grid": [[0, 0, ...], ...]
    }

On first run, the legacy level_data.py is automatically migrated to
levels/chapter1/part1.json so nothing breaks.
"""

import os
import json
import importlib.util

LEVELS_DIR  = os.path.join(os.path.dirname(os.path.abspath(__file__)), "levels")
LEGACY_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "level_data.py")


class LevelInfo:
    def __init__(self, chapter, part, display_name, file_path):
        self.chapter      = chapter
        self.part         = part
        self.display_name = display_name
        self.file_path    = file_path

    def label(self):
        return f"Ch.{self.chapter} Pt.{self.part}  {self.display_name}"


class LevelManager:
    def __init__(self):
        self.levels        = []
        self.current_index = 0
        os.makedirs(LEVELS_DIR, exist_ok=True)
        self._scan()
        if not self.levels:
            self._migrate_legacy()
            self._scan()

    # ------------------------------------------------------------------ #
    #  Internal scanning                                                  #
    # ------------------------------------------------------------------ #
    def _scan(self):
        self.levels = []
        if not os.path.isdir(LEVELS_DIR):
            return
        for ch_dir in sorted(os.listdir(LEVELS_DIR)):
            ch_path = os.path.join(LEVELS_DIR, ch_dir)
            if not os.path.isdir(ch_path) or not ch_dir.startswith("chapter"):
                continue
            for pt_file in sorted(os.listdir(ch_path)):
                if not pt_file.endswith(".json"):
                    continue
                fpath = os.path.join(ch_path, pt_file)
                try:
                    with open(fpath, encoding="utf-8") as f:
                        d = json.load(f)
                    self.levels.append(LevelInfo(
                        d.get("chapter", 1),
                        d.get("part", 1),
                        d.get("display_name", pt_file[:-5]),
                        fpath,
                    ))
                except Exception as e:
                    print(f"[LevelManager] skip {fpath}: {e}")
        self.levels.sort(key=lambda l: (l.chapter, l.part))

    # ------------------------------------------------------------------ #
    #  Legacy migration                                                   #
    # ------------------------------------------------------------------ #
    def _migrate_legacy(self):
        grid = self._load_legacy_grid()
        self.save_level(grid, chapter=1, part=1, display_name="The Beginning")

    def _load_legacy_grid(self):
        if os.path.exists(LEGACY_PATH):
            try:
                spec = importlib.util.spec_from_file_location("level_data", LEGACY_PATH)
                mod  = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return [list(row) for row in mod.LEVEL]
            except Exception as e:
                print(f"[LevelManager] legacy load failed: {e}")
        return self._default_grid()

    def _default_grid(self):
        cols, rows = 150, 25
        g = [[0] * cols for _ in range(rows)]
        for c in range(cols):
            g[22][c] = 2
            g[23][c] = 5
            g[24][c] = 5
        g[21][10] = 27  # player spawner
        g[21][30] = 26  # enemy spawner
        return g

    # ------------------------------------------------------------------ #
    #  Public API                                                         #
    # ------------------------------------------------------------------ #
    def load_level(self, index=None):
        """Load and return the grid for levels[index]. Updates current_index."""
        if index is None:
            index = self.current_index
        if not self.levels:
            return self._default_grid()
        index = max(0, min(index, len(self.levels) - 1))
        self.current_index = index
        try:
            with open(self.levels[index].file_path, encoding="utf-8") as f:
                return [list(r) for r in json.load(f)["grid"]]
        except Exception as e:
            print(f"[LevelManager] load_level failed: {e}")
            return self._default_grid()

    def save_level(self, grid, chapter, part, display_name=""):
        """Write grid to levels/chapterN/partM.json and refresh the index."""
        ch_dir = os.path.join(LEVELS_DIR, f"chapter{chapter}")
        os.makedirs(ch_dir, exist_ok=True)
        fpath = os.path.join(ch_dir, f"part{part}.json")
        with open(fpath, "w", encoding="utf-8") as f:
            json.dump({
                "chapter":      chapter,
                "part":         part,
                "display_name": display_name or f"Part {part}",
                "grid":         grid,
            }, f)
        print(f"[LevelManager] saved: {fpath}")
        self._scan()

    def delete_level(self, chapter, part):
        fpath = os.path.join(LEVELS_DIR, f"chapter{chapter}", f"part{part}.json")
        if os.path.exists(fpath):
            os.remove(fpath)
            self._scan()

    def rename_level(self, chapter, part, new_name):
        for info in self.levels:
            if info.chapter == chapter and info.part == part:
                try:
                    with open(info.file_path, encoding="utf-8") as f:
                        d = json.load(f)
                    d["display_name"] = new_name
                    with open(info.file_path, "w", encoding="utf-8") as f:
                        json.dump(d, f)
                    info.display_name = new_name
                except Exception as e:
                    print(f"[LevelManager] rename failed: {e}")
                break

    def get_next(self):
        """Return (LevelInfo, index) of the level after current, or (None, None)."""
        nxt = self.current_index + 1
        if nxt < len(self.levels):
            return self.levels[nxt], nxt
        return None, None

    def get_level_info(self, index=None):
        if index is None:
            index = self.current_index
        if 0 <= index < len(self.levels):
            return self.levels[index]
        return None

    def chapters(self):
        return sorted(set(l.chapter for l in self.levels))

    def parts_for_chapter(self, chapter):
        return [l for l in self.levels if l.chapter == chapter]

    def index_of(self, chapter, part):
        for i, l in enumerate(self.levels):
            if l.chapter == chapter and l.part == part:
                return i
        return 0

    def refresh(self):
        self._scan()

    def next_available_slot(self):
        """Return (chapter, part) for the next empty slot after the last level."""
        if not self.levels:
            return 1, 1
        last = self.levels[-1]
        return last.chapter, last.part + 1
