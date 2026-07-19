from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .schemas import ComparisonReport, FundRiskReport, RiskRunSummary


class Repository:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._initialize()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys = ON')
        connection.execute('PRAGMA journal_mode = WAL')
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self.connect() as con:
            con.executescript(
                '''
                CREATE TABLE IF NOT EXISTS risk_runs (
                    run_id TEXT PRIMARY KEY,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    summary_json TEXT
                );

                CREATE TABLE IF NOT EXISTS fund_risk_reports (
                    run_id TEXT NOT NULL,
                    fund_id TEXT NOT NULL,
                    report_json TEXT NOT NULL,
                    PRIMARY KEY (run_id, fund_id)
                );

                CREATE TABLE IF NOT EXISTS comparison_reports (
                    run_id TEXT PRIMARY KEY,
                    report_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS advisor_reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_type TEXT NOT NULL,
                    subject_id TEXT,
                    input_hash TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    report_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(report_type, subject_id, input_hash)
                );

                CREATE TABLE IF NOT EXISTS llm_usage (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    request_date TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    input_estimated_tokens INTEGER NOT NULL,
                    output_tokens INTEGER,
                    status TEXT NOT NULL,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    completed_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_llm_usage_budget
                ON llm_usage(request_date, provider);

                CREATE TABLE IF NOT EXISTS council_runs (
                    workflow_run_id TEXT PRIMARY KEY,
                    risk_run_id TEXT,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                '''
            )

    def start_run(self, run_id: str, started_at: str) -> None:
        with self.connect() as con:
            con.execute(
                'INSERT INTO risk_runs (run_id, started_at) VALUES (?, ?)',
                (run_id, started_at),
            )

    def save_fund_report(self, report: FundRiskReport) -> None:
        with self.connect() as con:
            con.execute(
                '''
                INSERT OR REPLACE INTO fund_risk_reports
                (run_id, fund_id, report_json)
                VALUES (?, ?, ?)
                ''',
                (report.run_id, report.fund_id, report.model_dump_json()),
            )

    def save_comparison(self, report: ComparisonReport) -> None:
        with self.connect() as con:
            con.execute(
                '''
                INSERT OR REPLACE INTO comparison_reports
                (run_id, report_json) VALUES (?, ?)
                ''',
                (report.run_id, report.model_dump_json()),
            )

    def finish_run(self, summary: RiskRunSummary) -> None:
        with self.connect() as con:
            con.execute(
                '''
                UPDATE risk_runs
                SET finished_at = ?, summary_json = ?
                WHERE run_id = ?
                ''',
                (
                    summary.finished_at.isoformat(),
                    summary.model_dump_json(),
                    summary.run_id,
                ),
            )

    def latest_run_id(self) -> str | None:
        with self.connect() as con:
            row = con.execute(
                '''
                SELECT run_id FROM risk_runs
                WHERE summary_json IS NOT NULL
                ORDER BY finished_at DESC LIMIT 1
                '''
            ).fetchone()
        return row['run_id'] if row else None

    def latest_summary(self) -> dict | None:
        with self.connect() as con:
            row = con.execute(
                '''
                SELECT summary_json FROM risk_runs
                WHERE summary_json IS NOT NULL
                ORDER BY finished_at DESC LIMIT 1
                '''
            ).fetchone()
        return json.loads(row['summary_json']) if row else None

    def fund_report(self, fund_id: str, run_id: str | None = None) -> dict | None:
        run_id = run_id or self.latest_run_id()
        if not run_id:
            return None
        with self.connect() as con:
            row = con.execute(
                '''
                SELECT report_json FROM fund_risk_reports
                WHERE run_id = ? AND fund_id = ?
                ''',
                (run_id, fund_id),
            ).fetchone()
        return json.loads(row['report_json']) if row else None

    def fund_reports(self, run_id: str | None = None) -> list[dict]:
        run_id = run_id or self.latest_run_id()
        if not run_id:
            return []
        with self.connect() as con:
            rows = con.execute(
                '''
                SELECT report_json FROM fund_risk_reports
                WHERE run_id = ? ORDER BY fund_id
                ''',
                (run_id,),
            ).fetchall()
        return [json.loads(row['report_json']) for row in rows]

    def comparison(self, run_id: str | None = None) -> dict | None:
        run_id = run_id or self.latest_run_id()
        if not run_id:
            return None
        with self.connect() as con:
            row = con.execute(
                'SELECT report_json FROM comparison_reports WHERE run_id = ?',
                (run_id,),
            ).fetchone()
        return json.loads(row['report_json']) if row else None

    @staticmethod
    def _subject(subject_id: str | None) -> str:
        return subject_id or 'registry'

    def cached_advisor(
        self,
        report_type: str,
        subject_id: str | None,
        input_hash: str,
    ) -> dict | None:
        subject = self._subject(subject_id)
        with self.connect() as con:
            row = con.execute(
                '''
                SELECT report_json, model_id, created_at
                FROM advisor_reports
                WHERE report_type = ? AND subject_id = ? AND input_hash = ?
                ORDER BY id DESC LIMIT 1
                ''',
                (report_type, subject, input_hash),
            ).fetchone()
        if not row:
            return None
        payload = json.loads(row['report_json'])
        payload['_cache'] = {
            'model_id': row['model_id'],
            'created_at': row['created_at'],
        }
        return payload

    def save_advisor(
        self,
        report_type: str,
        subject_id: str | None,
        input_hash: str,
        model_id: str,
        report_json: str,
        created_at: str,
    ) -> None:
        with self.connect() as con:
            con.execute(
                '''
                INSERT OR REPLACE INTO advisor_reports
                (report_type, subject_id, input_hash, model_id, report_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ''',
                (
                    report_type,
                    self._subject(subject_id),
                    input_hash,
                    model_id,
                    report_json,
                    created_at,
                ),
            )

    def latest_generated_report(
        self,
        report_type: str,
        subject_id: str | None = None,
    ) -> dict | None:
        with self.connect() as con:
            row = con.execute(
                '''
                SELECT report_json, model_id, created_at
                FROM advisor_reports
                WHERE report_type = ? AND subject_id = ?
                ORDER BY id DESC LIMIT 1
                ''',
                (report_type, self._subject(subject_id)),
            ).fetchone()
        if not row:
            return None
        payload = json.loads(row['report_json'])
        payload['_stored'] = {
            'model_id': row['model_id'],
            'created_at': row['created_at'],
        }
        return payload

    def latest_advisor_reports(self, limit: int = 20) -> list[dict]:
        with self.connect() as con:
            rows = con.execute(
                '''
                SELECT report_type, subject_id, model_id, report_json, created_at
                FROM advisor_reports ORDER BY id DESC LIMIT ?
                ''',
                (limit,),
            ).fetchall()
        return [
            {
                'report_type': row['report_type'],
                'subject_id': row['subject_id'],
                'model_id': row['model_id'],
                'created_at': row['created_at'],
                'report': json.loads(row['report_json']),
            }
            for row in rows
        ]

    def reserve_llm_request(
        self,
        *,
        request_date: str,
        provider: str,
        model_id: str,
        purpose: str,
        daily_budget: int,
        input_estimated_tokens: int,
        created_at: str,
    ) -> int:
        connection = sqlite3.connect(self.path, timeout=30)
        try:
            connection.execute('BEGIN IMMEDIATE')
            used = connection.execute(
                '''
                SELECT COUNT(*) FROM llm_usage
                WHERE request_date = ? AND provider = ?
                ''',
                (request_date, provider),
            ).fetchone()[0]
            if used >= daily_budget:
                connection.rollback()
                raise RuntimeError(
                    f'Local {provider} daily request budget exhausted '
                    f'({used}/{daily_budget}). No API call was made.'
                )
            cursor = connection.execute(
                '''
                INSERT INTO llm_usage
                (request_date, provider, model_id, purpose,
                 input_estimated_tokens, status, created_at)
                VALUES (?, ?, ?, ?, ?, 'reserved', ?)
                ''',
                (
                    request_date,
                    provider,
                    model_id,
                    purpose,
                    input_estimated_tokens,
                    created_at,
                ),
            )
            connection.commit()
            return int(cursor.lastrowid)
        finally:
            connection.close()

    def complete_llm_request(
        self,
        usage_id: int,
        *,
        status: str,
        output_tokens: int | None,
        error: str | None,
        completed_at: str,
    ) -> None:
        with self.connect() as con:
            con.execute(
                '''
                UPDATE llm_usage
                SET status = ?, output_tokens = ?, error = ?, completed_at = ?
                WHERE id = ?
                ''',
                (status, output_tokens, error, completed_at, usage_id),
            )

    def budget_usage(self, request_date: str, budgets: dict[str, int]) -> dict:
        with self.connect() as con:
            rows = con.execute(
                '''
                SELECT provider, COUNT(*) AS requests,
                       COALESCE(SUM(input_estimated_tokens), 0) AS input_tokens,
                       COALESCE(SUM(output_tokens), 0) AS output_tokens
                FROM llm_usage
                WHERE request_date = ?
                GROUP BY provider
                ''',
                (request_date,),
            ).fetchall()
        by_provider = {
            row['provider']: {
                'used': int(row['requests']),
                'input_estimated_tokens': int(row['input_tokens']),
                'output_tokens': int(row['output_tokens']),
            }
            for row in rows
        }
        return {
            provider: {
                **by_provider.get(
                    provider,
                    {'used': 0, 'input_estimated_tokens': 0, 'output_tokens': 0},
                ),
                'budget': budget,
                'remaining': max(0, budget - by_provider.get(provider, {}).get('used', 0)),
            }
            for provider, budget in budgets.items()
        }

    def save_council_run(
        self,
        workflow_run_id: str,
        risk_run_id: str | None,
        result: dict,
        created_at: str,
    ) -> None:
        with self.connect() as con:
            con.execute(
                '''
                INSERT OR REPLACE INTO council_runs
                (workflow_run_id, risk_run_id, result_json, created_at)
                VALUES (?, ?, ?, ?)
                ''',
                (
                    workflow_run_id,
                    risk_run_id,
                    json.dumps(result, ensure_ascii=False),
                    created_at,
                ),
            )

    def latest_council_run(self) -> dict | None:
        with self.connect() as con:
            row = con.execute(
                '''
                SELECT result_json FROM council_runs
                ORDER BY created_at DESC LIMIT 1
                '''
            ).fetchone()
        return json.loads(row['result_json']) if row else None
