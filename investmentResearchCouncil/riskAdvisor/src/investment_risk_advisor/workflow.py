from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime

from investment_risk_advisor.hermes_orchestration import HermesKanbanCouncil
from investment_risk_advisor.llm_budget import budget_status
from investment_risk_advisor.risk_engine.repository import Repository
from investment_risk_advisor.risk_engine.service import RiskEngineService
from investment_risk_advisor.settings import Settings


_WORKFLOW_LOCK = asyncio.Lock()


def _risk_rows(reports: list[dict]) -> list[dict]:
    rows = []
    for report in reports:
        rows.append(
            {
                'fund_id': report['fund_id'],
                'name': report['name'],
                'category': report['category'],
                'risk_score': report['risk_score']['score'],
                'risk_level': report['risk_score']['level'],
                'quality_score': report['risk_score']['quality_score'],
                'cagr': report['returns'].get('cagr'),
                'volatility': report['risk'].get('annualized_volatility'),
                'max_drawdown': report['risk'].get('max_drawdown'),
                'sharpe': report['risk_adjusted'].get('sharpe_ratio'),
                'history_years': report['data_quality'].get('history_years'),
            }
        )
    return sorted(rows, key=lambda item: item['risk_score'], reverse=True)


def _agent_step(report: dict, cached: bool, *, retry_only: bool = False) -> dict:
    generation = report.get('_generation') or {}
    step = {
        'status': 'success',
        'cached': cached,
        'runtime': generation.get('runtime', 'hermes-kanban'),
        'profile': generation.get('profile'),
        'board': generation.get('board'),
    }
    if retry_only:
        step['retry_only'] = True
    return step


def _risk_run_id(result: dict) -> str | None:
    return result.get('risk_run_id') or (
        result.get('steps', {}).get('risk', {}).get('summary', {}).get('run_id')
    )


class CouncilWorkflowService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.repository = Repository(settings.db_path)
        self.hermes = HermesKanbanCouncil(settings, self.repository)

    def _latest_advisor(self) -> dict | None:
        return self.repository.latest_generated_report('registry', 'registry')

    def _latest_debate(self) -> dict | None:
        return self.repository.latest_generated_report(
            'debate_registry',
            'registry',
        )

    def _resolve_risk_run_id(self, result: dict | None = None) -> str:
        candidate = _risk_run_id(result or {})
        if candidate and self.repository.fund_reports(candidate):
            return candidate

        latest = self.repository.latest_run_id()
        if latest and self.repository.fund_reports(latest):
            return latest

        raise ValueError(
            'No deterministic risk reports are available. Run the Risk Engine first.'
        )

    def _refresh_risk_snapshot_fields(self, result: dict, run_id: str) -> None:
        reports = self.repository.fund_reports(run_id)
        result['risk_run_id'] = run_id
        result['risk_rows'] = _risk_rows(reports)
        result['comparison'] = self.repository.comparison(run_id)

    def _hydrate_saved_fallbacks(self, result: dict) -> dict:
        steps = result.setdefault('steps', {})
        if not result.get('advisor'):
            stored = self._latest_advisor()
            if stored:
                result['advisor'] = stored
                steps['advisor'] = {
                    **steps.get('advisor', {}),
                    'status': 'fallback',
                    'cached': True,
                    'stale_fallback': True,
                    'reason': 'latest_successful_hermes_advisor_reused',
                }
        if not result.get('debate'):
            stored = self._latest_debate()
            if stored:
                result['debate'] = stored
                steps['debate'] = {
                    **steps.get('debate', {}),
                    'status': 'fallback',
                    'cached': True,
                    'stale_fallback': True,
                    'reason': 'latest_successful_hermes_bias_review_reused',
                }
        result['budget'] = budget_status(self.settings, self.repository)
        result['orchestration'] = {
            'runtime': 'hermes-kanban',
            'board': self.settings.hermes_board,
            'advisor_profile': self.settings.hermes_advisor_profile,
            'debate_profile': self.settings.hermes_debate_profile,
        }
        return result

    async def refresh(self, force_llm_refresh: bool = False) -> dict:
        if _WORKFLOW_LOCK.locked():
            raise RuntimeError('A council refresh is already running')

        async with _WORKFLOW_LOCK:
            workflow_id = str(uuid.uuid4())
            result: dict = {
                'workflow_run_id': workflow_id,
                'started_at': datetime.now(UTC).isoformat(),
                'force_llm_refresh': force_llm_refresh,
                'steps': {},
                'errors': [],
                'orchestration': {
                    'runtime': 'hermes-kanban',
                    'board': self.settings.hermes_board,
                    'advisor_profile': self.settings.hermes_advisor_profile,
                    'debate_profile': self.settings.hermes_debate_profile,
                },
            }

            risk_summary = await RiskEngineService(self.settings).run()
            risk_run_id = risk_summary.run_id
            result['risk_run_id'] = risk_run_id
            result['steps']['risk'] = {
                'status': 'success',
                'summary': risk_summary.model_dump(mode='json'),
            }
            context = self.hermes.build_context(risk_run_id)

            advisor_report: dict | None = None
            advisor_fresh = False
            advisor_workspace = None
            advisor_task_id = None
            try:
                (
                    advisor_report,
                    advisor_cached,
                    advisor_workspace,
                    advisor_task_id,
                ) = await asyncio.to_thread(
                    self.hermes.generate_advisor,
                    context,
                    force=force_llm_refresh,
                )
                advisor_fresh = not advisor_cached
                result['advisor'] = advisor_report
                result['steps']['advisor'] = _agent_step(
                    advisor_report,
                    advisor_cached,
                )
                if advisor_task_id:
                    result['steps']['advisor']['task_id'] = advisor_task_id
            except Exception as exc:
                result['errors'].append(f'Advisor: {type(exc).__name__}: {exc}')
                advisor_report = self._latest_advisor()
                if advisor_report:
                    result['advisor'] = advisor_report
                    result['steps']['advisor'] = {
                        'status': 'fallback',
                        'cached': True,
                        'stale_fallback': True,
                        'reason': 'hermes_advisor_failed_previous_report_reused',
                    }
                else:
                    result['steps']['advisor'] = {'status': 'error'}

            if advisor_report is not None and (advisor_fresh or not force_llm_refresh):
                try:
                    debate_report, debate_cached, _, debate_task_id = await asyncio.to_thread(
                        self.hermes.generate_debate,
                        context,
                        advisor_report,
                        force=force_llm_refresh,
                        workspace=advisor_workspace,
                        parent_task_id=advisor_task_id,
                    )
                    result['debate'] = debate_report
                    result['steps']['debate'] = _agent_step(
                        debate_report,
                        debate_cached,
                    )
                    if debate_task_id:
                        result['steps']['debate']['task_id'] = debate_task_id
                except Exception as exc:
                    result['errors'].append(f'Debate: {type(exc).__name__}: {exc}')
                    stored = self._latest_debate()
                    if stored:
                        result['debate'] = stored
                        result['steps']['debate'] = {
                            'status': 'fallback',
                            'cached': True,
                            'stale_fallback': True,
                            'reason': 'hermes_bias_review_failed_previous_report_reused',
                        }
                    else:
                        result['steps']['debate'] = {'status': 'error'}
            else:
                result['steps']['debate'] = {
                    'status': 'skipped',
                    'reason': 'advisor_unavailable',
                }

            reports = self.repository.fund_reports(risk_run_id)
            result['risk_rows'] = _risk_rows(reports)
            result['comparison'] = self.repository.comparison(risk_run_id)
            result['budget'] = budget_status(self.settings, self.repository)
            result['finished_at'] = datetime.now(UTC).isoformat()
            result['status'] = 'success' if not result['errors'] else 'partial'
            self.repository.save_council_run(
                workflow_id,
                risk_run_id,
                result,
                result['finished_at'],
            )
            return result

    async def retry_advisor(self, force_llm_refresh: bool = False) -> dict:
        if _WORKFLOW_LOCK.locked():
            raise RuntimeError('A council refresh is already running')
        async with _WORKFLOW_LOCK:
            result = self.repository.latest_council_run()
            if not result:
                raise ValueError('No council workflow exists to retry')
            run_id = self._resolve_risk_run_id(result)
            self._refresh_risk_snapshot_fields(result, run_id)
            context = self.hermes.build_context(run_id)
            advisor, cached, _, task_id = await asyncio.to_thread(
                self.hermes.generate_advisor,
                context,
                force=force_llm_refresh,
            )
            result['advisor'] = advisor
            result['steps']['advisor'] = _agent_step(advisor, cached, retry_only=True)
            if task_id:
                result['steps']['advisor']['task_id'] = task_id
            result.pop('debate', None)
            result['steps']['debate'] = {
                'status': 'skipped',
                'reason': 'advisor_updated_retry_bias_review_next',
            }
            result['errors'] = [
                item for item in result.get('errors', [])
                if not item.startswith(('Advisor:', 'Debate:'))
            ]
            return self._save_existing(result, run_id)

    async def retry_debate(self, force_llm_refresh: bool = False) -> dict:
        if _WORKFLOW_LOCK.locked():
            raise RuntimeError('A council refresh is already running')
        async with _WORKFLOW_LOCK:
            result = self.repository.latest_council_run()
            if not result:
                raise ValueError('No council workflow exists to retry')
            advisor = result.get('advisor') or self._latest_advisor()
            if not advisor:
                raise ValueError('No Advisor report exists for Bias Review retry')
            run_id = self._resolve_risk_run_id(result)
            self._refresh_risk_snapshot_fields(result, run_id)
            context = self.hermes.build_context(run_id)
            debate, cached, _, task_id = await asyncio.to_thread(
                self.hermes.generate_debate,
                context,
                advisor,
                force=force_llm_refresh,
            )
            result['debate'] = debate
            result['steps']['debate'] = _agent_step(debate, cached, retry_only=True)
            if task_id:
                result['steps']['debate']['task_id'] = task_id
            result['errors'] = [
                item for item in result.get('errors', [])
                if not item.startswith('Debate:')
            ]
            return self._save_existing(result, run_id)

    async def recover(self) -> dict:
        """Recover already-produced Hermes outputs without starting any agent."""
        if _WORKFLOW_LOCK.locked():
            raise RuntimeError('A council refresh is already running')
        async with _WORKFLOW_LOCK:
            result = self.repository.latest_council_run()
            if not result:
                raise ValueError('No council workflow exists to recover')

            run_id = self._resolve_risk_run_id(result)
            self._refresh_risk_snapshot_fields(result, run_id)
            context = self.hermes.build_context(run_id)

            advisor = result.get('advisor')
            recovered_advisor, _ = await asyncio.to_thread(
                self.hermes.recover_advisor_output,
                context,
            )
            if recovered_advisor:
                advisor = recovered_advisor
                result['advisor'] = advisor
                result['steps']['advisor'] = {
                    **_agent_step(advisor, True, retry_only=True),
                    'status': 'recovered',
                    'reason': 'valid_existing_workspace_output_recovered',
                }

            if advisor:
                recovered_debate, _ = await asyncio.to_thread(
                    self.hermes.recover_debate_output,
                    context,
                    advisor,
                )
                if recovered_debate:
                    result['debate'] = recovered_debate
                    result['steps']['debate'] = {
                        **_agent_step(recovered_debate, True, retry_only=True),
                        'status': 'recovered',
                        'reason': 'valid_existing_workspace_output_recovered',
                    }

            result['errors'] = [
                item
                for item in result.get('errors', [])
                if not (
                    result.get('advisor') and item.startswith('Advisor:')
                ) and not (
                    result.get('debate') and item.startswith('Debate:')
                )
            ]
            return self._save_existing(result, run_id)

    def _save_existing(self, result: dict, run_id: str | None) -> dict:
        result['budget'] = budget_status(self.settings, self.repository)
        result['finished_at'] = datetime.now(UTC).isoformat()
        result['status'] = 'success' if not result.get('errors') else 'partial'
        self.repository.save_council_run(
            result['workflow_run_id'],
            run_id,
            result,
            result['finished_at'],
        )
        return result

    def latest(self) -> dict | None:
        result = self.repository.latest_council_run()
        if result is None:
            return None
        return self._hydrate_saved_fallbacks(result)
