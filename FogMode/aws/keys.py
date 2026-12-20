"""RailCore keys in order of preference, shared by the scheduled check and the web page.

Every RailCore request goes through KeyRing.opener, which puts the first key that is
not parked into the X-RailCore-Key header. If RailCore refuses that key because it is
used up (429 daily or rate limit, 402 monthly) or not allowed (401, 403), the key is
parked in DynamoDB and the same request is sent once more with the next key. RailCore
does not count refused requests, so a switch costs no extra quota.

Parked until:
  429  Retry-After seconds if RailCore sends them, otherwise the next midnight IST
  402  the first day of next month, IST
  401/403  one day (check the key and its scopes)
Key values are never stored, logged or returned; parking records only the SSM name.
"""
from contextlib import contextmanager
from datetime import datetime, timedelta
from urllib.error import HTTPError

import fog_keyless as f
import serve

SWITCH = (429, 402, 401, 403)


def parked_until(code, headers, clock):
    ist = clock.astimezone(f.IST)
    if code == 429:
        try:
            wait = int((headers or {}).get('Retry-After'))
            return int(clock.timestamp()) + max(60, wait)
        except (TypeError, ValueError):
            midnight = datetime(ist.year, ist.month, ist.day, tzinfo=f.IST) + timedelta(days=1)
            return int(midnight.timestamp())
    if code == 402:
        first = datetime(ist.year + (ist.month == 12), ist.month % 12 + 1, 1, tzinfo=f.IST)
        return int(first.timestamp())
    return int(clock.timestamp()) + 86400


class NoKey(HTTPError):
    """Raised without contacting RailCore: every key is parked or none is stored."""

    def __init__(self, url, why):
        super().__init__(url, 429, why, {}, None)


class KeyRing:
    def __init__(self, keys, store, clock):
        self.keys = [(name, value) for name, value in keys if value]   # [(ssm name, key)]
        self.store, self.clock = store, clock

    def _now(self):
        return int(self.clock.timestamp())

    def available(self):
        return [(n, v) for n, v in self.keys if self.store.parked_until(n) <= self._now()]

    def first(self):
        ready = self.available()
        return ready[0][1] if ready else None

    def status(self):
        """For messages: 'none' if no key is stored, 'used' if all are parked, else 'ok'."""
        return 'none' if not self.keys else ('ok' if self.available() else 'used')

    def opener(self, real):
        def send(req, timeout=None):
            url = getattr(req, 'full_url', '')
            ready = self.available()
            if not ready:
                raise NoKey(url, 'Every RailCore key is used up for now')
            for i, (name, value) in enumerate(ready):
                req.add_header('X-RailCore-Key', value)        # replaces the header from the caller
                try:
                    return real(req, timeout=timeout)
                except HTTPError as exc:
                    if exc.code not in SWITCH:
                        raise
                    self.store.park(name, parked_until(exc.code, exc.headers, self.clock), exc.code)
                    if i == len(ready) - 1:
                        raise                                   # last key: the caller sees RailCore's answer
        return send


@contextmanager
def routed(ring, real):
    """Send every RailCore request made by fog_keyless and serve through the key ring."""
    saved = f.urlopen, serve.urlopen
    f.urlopen = serve.urlopen = ring.opener(real)
    try:
        yield
    finally:
        f.urlopen, serve.urlopen = saved
