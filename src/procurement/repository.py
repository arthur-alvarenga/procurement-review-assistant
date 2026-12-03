import sqlite3
from decimal import Decimal
from pathlib import Path

from procurement.schemas import AnalysisResponse
from procurement.parts import initialize_parts


class Repository:
    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            initialize_parts(db)
            db.execute("CREATE TABLE IF NOT EXISTS part_reviews (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS review_events (id TEXT PRIMARY KEY, review_id TEXT NOT NULL, pn TEXT NOT NULL, payload TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS analyses (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL)")

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def save(self, result: AnalysisResponse):
        with self.connect() as db:
            db.execute("INSERT INTO analyses VALUES (?, ?, ?)", (result.id, result.created_at, result.model_dump_json()))

    def get(self, analysis_id: str):
        with self.connect() as db:
            row = db.execute("SELECT payload FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
        return AnalysisResponse.model_validate_json(row[0]) if row else None

    def save_part_review(self, result):
        import json
        with self.connect() as db:
            db.execute('INSERT INTO part_reviews VALUES (?, ?, ?)', (result['id'], result['created_at'], json.dumps(result)))

    def list_part_reviews(self):
        import json
        with self.connect() as db:
            rows = db.execute('SELECT payload FROM part_reviews ORDER BY created_at DESC LIMIT 100').fetchall()
        return [{'id':r['id'], 'created_at':r['created_at'], 'parts':list(dict.fromkeys(i['requested_pn'] for i in r['items'])), 'review_complete':r.get('review_complete', False)} for r in map(lambda row: json.loads(row[0]), rows)]

    def get_part_review(self, review_id):
        import json
        with self.connect() as db:
            row = db.execute('SELECT payload FROM part_reviews WHERE id = ?', (review_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def record_decision(self, review_id, pn, decision, *, by_response=False):
        import json
        from datetime import datetime, timezone
        from uuid import uuid4
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT payload FROM part_reviews WHERE id = ?', (review_id,)).fetchone()
            if not row:
                raise LookupError('Review not found')
            result = json.loads(row[0])
            item = next((i for i in result['items'] if (i.get('response_id') == pn if by_response else i['requested_pn'] == pn)), None)
            if item is None:
                raise LookupError('Item not found in this review')
            requested_pn = item['requested_pn']
            if decision.request_id and any(e.get('request_id') == decision.request_id for e in item.get('review_history', [])):
                return result
            if decision.decision == 'approved':
                q = item['extracted']
                if not q or q['pn'] != requested_pn or q['condition'] != 'NE' or q['currency'] != 'USD' or q['unit_price'] is None or Decimal(q['unit_price']) <= 0:
                    raise ValueError('Approval blocked: exact requested PN, NE condition and known USD unit price are mandatory.')
                if any(code in item['alert_codes'] for code in ['market_unavailable','market_incomparable','extraction_failed']):
                    raise ValueError('Resolve missing or incomparable required checks before approving.')
            event = {'id':str(uuid4()), 'requested_pn':requested_pn, 'response_id':item.get('response_id'), **decision.model_dump(), 'reviewed_at':datetime.now(timezone.utc).isoformat()}
            db.execute('INSERT INTO review_events VALUES (?, ?, ?, ?)', (event['id'], review_id, pn, json.dumps(event)))
            item['human_review'] = event
            item.setdefault('review_history', []).append(event)
            result['review_complete'] = bool(result['items']) and not result.get('awaiting_parts') and all(i.get('human_review') is not None for i in result['items'])
            result['all_approved'] = result['review_complete'] and all(i['human_review']['decision'] == 'approved' for i in result['items'])
            db.execute('UPDATE part_reviews SET payload = ? WHERE id = ?', (json.dumps(result), review_id))
        return result
