"""File d'attente, lecture aléatoire et répétition (§4.2). Sans dépendance Qt."""
import random

REPEAT_MODES = ("off", "all", "one")


class PlayQueue:
    def __init__(self, rng: random.Random | None = None):
        self.rng = rng or random.Random()
        self.ids: list[int] = []
        self.order: list[int] = []     # indices de self.ids dans l'ordre de lecture
        self.cursor = -1
        self.shuffle = False
        self.repeat = "off"

    @property
    def current(self):
        if 0 <= self.cursor < len(self.order):
            return self.ids[self.order[self.cursor]]
        return None

    def upcoming(self) -> list[int]:
        return [self.ids[i] for i in self.order[self.cursor + 1:]]

    def set(self, ids: list[int], start_id: int):
        self.ids = list(ids)
        if start_id not in self.ids:
            self.ids.insert(0, start_id)
        self._reorder(self.ids.index(start_id))

    def _reorder(self, current_index: int):
        if self.shuffle:
            others = [i for i in range(len(self.ids)) if i != current_index]
            self.rng.shuffle(others)
            self.order = [current_index, *others]
            self.cursor = 0
        else:
            self.order = list(range(len(self.ids)))
            self.cursor = current_index

    def set_shuffle(self, enabled: bool):
        self.shuffle = enabled
        if self.cursor >= 0:
            self._reorder(self.order[self.cursor])

    def cycle_repeat(self) -> str:
        self.repeat = REPEAT_MODES[(REPEAT_MODES.index(self.repeat) + 1) % len(REPEAT_MODES)]
        return self.repeat

    def add(self, track_id: int, next_up: bool = False):
        self.ids.append(track_id)
        position = self.cursor + 1 if next_up else len(self.order)
        self.order.insert(position, len(self.ids) - 1)

    def remove_upcoming(self, offset: int):
        position = self.cursor + 1 + offset
        if not (self.cursor < position < len(self.order)):
            return
        index = self.order.pop(position)
        self.ids.pop(index)
        self.order = [i - 1 if i > index else i for i in self.order]

    def next(self, automatic: bool = False):
        """automatic=True en fin de morceau : « répéter un » s'applique."""
        if self.cursor < 0:
            return None
        if automatic and self.repeat == "one":
            return self.current
        if self.cursor + 1 < len(self.order):
            self.cursor += 1
        elif self.repeat == "all" or (self.repeat == "one" and not automatic):
            self.cursor = 0
        else:
            return None
        return self.current

    def previous(self):
        if self.cursor < 0:
            return None
        if self.cursor > 0:
            self.cursor -= 1
        elif self.repeat == "all":
            self.cursor = len(self.order) - 1
        return self.current

    # -- ajouts 1.1 ----------------------------------------------------------
    def peek_next(self):
        """Morceau qui suivra à la fin de celui-ci (pour le préchargement), sans avancer."""
        if self.cursor < 0 or self.repeat == "one":
            return None
        if self.cursor + 1 < len(self.order):
            return self.ids[self.order[self.cursor + 1]]
        if self.repeat == "all" and self.order:
            return self.ids[self.order[0]]
        return None

    def play_order(self) -> list[int]:
        return [self.ids[i] for i in self.order]

    def restore(self, play_order: list[int], cursor: int):
        """Recharge une file enregistrée (déjà dans l'ordre de lecture)."""
        self.ids = list(play_order)
        self.order = list(range(len(self.ids)))
        self.cursor = cursor if 0 <= cursor < len(self.ids) else -1

    def reorder_upcoming(self, new_offsets: list[int]):
        """new_offsets : positions (dans « à suivre ») dans leur nouvel ordre."""
        start = self.cursor + 1
        part = self.order[start:start + len(new_offsets)]
        if sorted(new_offsets) != list(range(len(part))):
            return
        self.order[start:start + len(part)] = [part[o] for o in new_offsets]

    def jump(self, offset: int):
        """Se place sur le morceau « à suivre » numéro offset ; renvoie son identifiant."""
        position = self.cursor + 1 + offset
        if not self.cursor < position < len(self.order):
            return None
        self.cursor = position
        return self.current

