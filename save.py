"""Score and level store for Tiny Games."""

import json
from pathlib import Path

SAVE_PATH = Path.home() / ".local" / "share" / "tiny-arcade" / "save.json"

DEFAULTS = {
    "app": {"last": 0},
    "snake": {"best_score": 0, "best_level": 1},
    "2048": {"best_score": 0, "best_tile": 0},
    "pairs": {"best_level": 0},
    "hearts": {"wins": 0, "best_score": -1},
    "mines": {"best_time": -1, "level": 1, "cleared": 0},
    "bricks": {"best_score": 0, "wins": 0, "best_level": 0},
    "blocks": {"best_score": 0, "best_lines": 0},
    "hangman": {"wins": 0, "best_streak": 0},
    "sudoku": {"cleared": 0},
    "soccer": {
        "wins": 0, "goals": 0, "played": 0, "best": 0, "team": 0, "skin": 0,
        "cups": 0, "cup_on": 0, "cup_round": 0, "cup_foe": 1, "titles": 0, "league_on": 0,
        "lg_fix": 0, **{f"{key}{i}": 0 for key in ("lg_t", "lg_p", "lg_f", "lg_a") for i in range(6)},
    },
    "golf": {"best9": 0, "rounds": 0},
    "penalty": {"wins": 0, "played": 0, "team": 16},
    "pool": {
        "wins": 0, "cups": 0, "cup_on": 0, "cup_round": 0, "cup_you": 0, "cup_foe": 1,
        "coins": 0, "xp": 0, "up_power": 0, "up_aim": 0, "up_cap": 0, "ball": 0, "balls": 1,
        "best_run": 0, "m_day": 0, "m_0": 0, "m_1": 0, "m_2": 0, "m_claim": 0,
    },
    "eight": {"wins": 0, "played": 0, "streak": 0, "best_streak": 0},
    "slime": {"wins": 0, "cups": 0, "cup_on": 0, "cup_round": 0, "cup_you": 0, "cup_foe": 1, "best_streak": 0, "mouse": 0, "orbs": 1},
    "ragdoll": {
        "coins": 0, "best_smash": 0, "best_launch": 0, "kos": 0, "dmg": 0, "up_power": 0, "up_size": 0,
        "skin": 0, "skins": 1, "props": 1, "m_day": 0, "m_0": 0, "m_1": 0, "m_2": 0, "m_claim": 0,
    },
    "ludo": {"wins": 0},
    "uno": {"wins": 0},
    "connect": {"wins": 0},
    "petdoku": {"cleared": 0, "level": 1},
    "rift": {"best_room": 0, "runs": 0},
    "pointers": {"level": 1, "cleared": 0},
    "hook": {"level": 1, "cleared": 0},
}


def _coerce(game_id, raw):
    base = dict(DEFAULTS[game_id])
    if isinstance(raw, dict):
        for key in base:
            if key not in raw:
                continue
            try:
                base[key] = int(raw[key])
            except (TypeError, ValueError):
                pass
    return base


class Store:
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else SAVE_PATH
        self.data = {game_id: dict(values) for game_id, values in DEFAULTS.items()}
        self.load()

    def load(self):
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
            raw = {}
        if not isinstance(raw, dict):
            raw = {}
        for game_id in DEFAULTS:
            self.data[game_id] = _coerce(game_id, raw.get(game_id))

    def section(self, game_id):
        return self.data[game_id]

    def write(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(self.data, indent=2) + "\n"
        temporary = self.path.with_suffix(".json.tmp")
        temporary.write_text(payload, encoding="utf-8")
        temporary.replace(self.path)
