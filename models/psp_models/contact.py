"""Contact detector golden model (docs/ip/contact_detector/spec.md §6).

Event bitmask: bit0 CONTACT_ON, bit1 CONTACT_OFF, bit2 PRESSURE_RISE.
"""
from __future__ import annotations

from dataclasses import dataclass

EV_ON, EV_OFF, EV_RISE = 1, 2, 4


@dataclass
class Cfg:
    on_th: int = 2400
    off_th: int = 1600
    rise_th: int = 64
    debounce: int = 3


class Contact:
    def __init__(self, n_ch: int = 3):
        self.n_ch = n_ch
        self.reset()

    def reset(self):
        self.pressed = [False] * self.n_ch
        self.cnt = [0] * self.n_ch
        self.armed = [True] * self.n_ch

    def step(self, ch: int, p: int, d: int, cfg: Cfg) -> tuple[int, int]:
        """Returns (event bitmask, contact state after this sample)."""
        deb = max(cfg.debounce, 1)
        ev = 0
        if not self.pressed[ch]:
            self.cnt[ch] = self.cnt[ch] + 1 if p >= cfg.on_th else 0
            if self.cnt[ch] >= deb:
                self.pressed[ch], self.cnt[ch], ev = True, 0, ev | EV_ON
        else:
            self.cnt[ch] = self.cnt[ch] + 1 if p <= cfg.off_th else 0
            if self.cnt[ch] >= deb:
                self.pressed[ch], self.cnt[ch], ev = False, 0, ev | EV_OFF
        assert self.cnt[ch] < 16
        if self.armed[ch] and d >= cfg.rise_th:
            ev |= EV_RISE
            self.armed[ch] = False
        elif d < (cfg.rise_th >> 1):
            self.armed[ch] = True
        return ev, int(self.pressed[ch])


def contact_bitexact(samples, cfg: Cfg | None = None, *, n_ch: int = 3):
    """samples: iterable of (ch, pressure, dpdt). Returns list of (event, contact)."""
    cfg = cfg or Cfg()
    m = Contact(n_ch)
    return [m.step(c, p, d, cfg) for c, p, d in samples]
