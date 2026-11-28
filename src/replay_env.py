"""Page access interface. Hidden truth is never loaded by this environment."""
from __future__ import annotations

import copy
import json
from pathlib import Path


class ActionNotAvailable(ValueError):
    pass


class BudgetExceeded(ValueError):
    pass


class ReplayEnvironment:
    """Expose only discovered metadata and explicitly read bodies.

    This is an API boundary, not an operating-system sandbox. A real tool-using
    agent must receive only this API, never shell access to the dataset root.
    Initial-page reading costs one page. Cached repeat reads cost zero and are
    logged. Invalid actions reveal no content and cost no page.
    """

    def __init__(self, public_dir: str | Path, budget: int):
        if budget < 0:
            raise ValueError('budget must be nonnegative')
        public_dir = Path(public_dir)
        entry = json.loads((public_dir / 'entry.json').read_text())
        pages = [json.loads(line) for line in (public_dir / 'pages.jsonl').read_text().splitlines() if line.strip()]
        self._pages = {p['page_id']: p for p in pages}
        if len(self._pages) != len(pages):
            raise ValueError('duplicate page ids')
        self.target_id = entry['target_id']
        self.start_page_id = entry['start_page_id']
        if self.start_page_id not in self._pages:
            raise ValueError('missing start page')
        self.budget = budget
        self.spent = 0
        self._discovered = {self.start_page_id}
        self._read: dict[str, dict] = {}
        self.audit_log: list[dict] = []

    def available_actions(self) -> list[dict]:
        return [self._metadata(i) for i in sorted(self._discovered - self._read.keys())]

    def _metadata(self, page_id: str) -> dict:
        p = self._pages[page_id]
        return {key: p[key] for key in ['page_id', 'author_id', 'title', 'page_kind']}

    def observation(self) -> dict:
        return {
            'target_id': self.target_id,
            'budget': self.budget,
            'spent_pages': self.spent,
            'remaining_pages': self.budget - self.spent,
            'available_actions': self.available_actions(),
            'observed_pages': copy.deepcopy(list(self._read.values()))
        }

    def read(self, page_id: str) -> dict:
        if page_id not in self._discovered:
            self.audit_log.append({'action': 'read', 'page_id': page_id, 'status': 'NOT_AVAILABLE', 'cost_pages': 0})
            raise ActionNotAvailable('Page was not discovered; no content was exposed.')
        if page_id in self._read:
            self.audit_log.append({'action': 'read', 'page_id': page_id, 'status': 'CACHE_HIT', 'cost_pages': 0})
            return copy.deepcopy(self._read[page_id])
        if self.spent >= self.budget:
            self.audit_log.append({'action': 'read', 'page_id': page_id, 'status': 'BUDGET_EXHAUSTED', 'cost_pages': 0})
            raise BudgetExceeded('Page budget exhausted; no content was exposed.')
        p = self._pages[page_id]
        for link in p['links']:
            if link not in self._pages:
                raise ValueError('Dataset contains a broken link')
        result = {key: copy.deepcopy(p[key]) for key in ['page_id', 'author_id', 'title', 'page_kind', 'text', 'comments', 'visible_time']}
        result['discovered_links'] = [self._metadata(link) for link in p['links']]
        self._discovered.update(p['links'])
        self._read[page_id] = result
        self.spent += 1
        self.audit_log.append({'action': 'read', 'page_id': page_id, 'status': 'READ', 'cost_pages': 1})
        return copy.deepcopy(result)
