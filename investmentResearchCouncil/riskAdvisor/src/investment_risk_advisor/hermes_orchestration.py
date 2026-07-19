from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable, Iterable
from urllib.parse import urlsplit, urlunsplit

import httpx

from investment_risk_advisor.advisor.context_builder import (
    compact_debate_context,
    compact_registry_context,
    load_product_profiles,
)
from investment_risk_advisor.advisor.knowledge import PrincipleLibrary
from investment_risk_advisor.advisor.prompts import (
    REGISTRY_PROMPT,
    SYSTEM_INSTRUCTION as ADVISOR_SYSTEM,
)
from investment_risk_advisor.advisor.schemas import RegistryAdvice
from investment_risk_advisor.debate.prompts import (
    DEBATE_PROMPT,
    SYSTEM_INSTRUCTION as DEBATE_SYSTEM,
)
from investment_risk_advisor.debate.normalization import (
    normalize_debate_report,
)
from investment_risk_advisor.debate.schemas import DebateReport
from investment_risk_advisor.llm_budget import request_date
from investment_risk_advisor.provider_config import sync_council_profiles
from investment_risk_advisor.risk_engine.repository import Repository
from investment_risk_advisor.settings import Settings


CommandRunner = Callable[[list[str]], subprocess.CompletedProcess[Any]]
_TERMINAL_STATUSES = {'done', 'completed', 'blocked', 'failed', 'gave_up', 'crashed', 'timed_out'}
_SUCCESS_STATUSES = {'done', 'completed'}


def stable_hash(payload: dict) -> str:
    raw = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(',', ':'),
    ).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


def _json_from_text(text: str) -> Any:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    starts = [index for index, char in enumerate(text) if char in '[{']
    for start in starts:
        for end in range(len(text), start + 1, -1):
            try:
                return json.loads(text[start:end])
            except json.JSONDecodeError:
                continue
    raise ValueError(f'Hermes command did not return JSON: {text[:500]!r}')



_ANSI_ESCAPE = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
_THINK_BLOCK = re.compile(r'<(?:think|analysis)>.*?</(?:think|analysis)>', re.IGNORECASE | re.DOTALL)
_FENCE_BLOCK = re.compile(r'```(?:json)?\s*(.*?)```', re.IGNORECASE | re.DOTALL)


def _clean_model_text(text: str) -> str:
    text = _ANSI_ESCAPE.sub('', text or '')
    text = _THINK_BLOCK.sub('', text)
    return text.strip()


def _iter_json_values(text: str) -> Iterable[Any]:
    """Yield every JSON value embedded in model/CLI text.

    `json.JSONDecoder.raw_decode` lets us skip banners, prose, markdown and
    trailing usage text without the cubic substring scan used for Kanban CLI
    commands.
    """

    decoder = json.JSONDecoder()
    cleaned = _clean_model_text(text)
    regions = [match.group(1).strip() for match in _FENCE_BLOCK.finditer(cleaned)]
    regions.append(cleaned)

    for region in regions:
        index = 0
        while index < len(region):
            match = re.search(r'[\[{\"]', region[index:])
            if not match:
                break
            start = index + match.start()
            try:
                value, end = decoder.raw_decode(region, start)
            except json.JSONDecodeError:
                index = start + 1
                continue
            yield value
            index = max(end, start + 1)


def _nested_json_values(value: Any) -> Iterable[Any]:
    """Yield a value and JSON-like content nested in common wrappers."""

    yield value
    if isinstance(value, dict):
        preferred = (
            'response',
            'content',
            'text',
            'output',
            'output_text',
            'answer',
            'result',
            'final',
            'message',
            'data',
        )
        for key in preferred:
            if key in value:
                yield from _nested_json_values(value[key])
        for key, item in value.items():
            if key not in preferred and isinstance(item, (dict, list, str)):
                yield from _nested_json_values(item)
    elif isinstance(value, list):
        for item in value:
            yield from _nested_json_values(item)
    elif isinstance(value, str):
        candidate = value.strip()
        if candidate and candidate != value:
            yield candidate
        for parsed in _iter_json_values(candidate):
            if parsed != value:
                yield from _nested_json_values(parsed)


def _model_json_object(text: str, *, required_keys: set[str]) -> dict:
    """Select the embedded JSON object that matches the requested schema."""

    candidates: list[dict] = []
    seen: set[str] = set()
    for value in _iter_json_values(text):
        for nested in _nested_json_values(value):
            if not isinstance(nested, dict):
                continue
            signature = json.dumps(nested, sort_keys=True, default=str)
            if signature in seen:
                continue
            seen.add(signature)
            candidates.append(nested)

    matching = [
        item for item in candidates if required_keys.issubset(set(item))
    ]
    if matching:
        # Prefer the richest schema-shaped object over small diagnostic objects.
        return max(matching, key=lambda item: len(json.dumps(item, default=str)))

    discovered = [sorted(item.keys())[:20] for item in candidates[:8]]
    raise ValueError(
        'Hermes response did not contain the required JSON object. '
        f'Required keys={sorted(required_keys)}; discovered object keys={discovered}'
    )


def _ollama_native_root(base_url: str) -> str:
    parts = urlsplit(base_url.rstrip('/'))
    path = parts.path.rstrip('/')
    if path.endswith('/v1'):
        path = path[:-3]
    return urlunsplit((parts.scheme, parts.netloc, path, '', '')).rstrip('/')

def _extract_task_id(payload: Any, raw: str) -> str:
    candidates: list[Any] = []
    if isinstance(payload, dict):
        candidates.extend(
            [
                payload.get('id'),
                payload.get('task_id'),
                (payload.get('task') or {}).get('id')
                if isinstance(payload.get('task'), dict)
                else None,
            ]
        )
    for candidate in candidates:
        if isinstance(candidate, str) and candidate.startswith('t_'):
            return candidate
    match = re.search(r'\bt_[A-Za-z0-9_-]+\b', raw)
    if match:
        return match.group(0)
    raise ValueError(f'Could not determine Hermes Kanban task id: {raw[:500]}')


def _task_record(payload: Any) -> dict:
    if isinstance(payload, dict):
        if isinstance(payload.get('task'), dict):
            return payload['task']
        return payload
    raise ValueError('Unexpected Hermes Kanban task payload')


def _read_json_file(path: Path) -> dict:
    if not path.exists():
        raise FileNotFoundError(f'Expected Hermes agent output was not created: {path}')
    payload = _json_from_text(path.read_text(encoding='utf-8'))
    if not isinstance(payload, dict):
        raise ValueError(f'Expected JSON object in {path}')
    return payload


class HermesKanbanCouncil:
    """Run the two named Council agents through Hermes Kanban.

    Python prepares deterministic evidence and validates outputs. Hermes owns the
    agent execution, profile identity, model fallback and task handoff.
    """

    def __init__(
        self,
        settings: Settings,
        repository: Repository | None = None,
        runner: CommandRunner | None = None,
    ) -> None:
        self.settings = settings
        self.repository = repository or Repository(settings.db_path)
        self.runner = runner or self._default_runner
        self.library = PrincipleLibrary(settings.principles_path)
        self.product_profiles = load_product_profiles(
            settings.fund_research_profiles_path
        )

    @staticmethod
    def _decode_output(value: bytes | str | None) -> str:
        if value is None:
            return ''
        if isinstance(value, bytes):
            return value.decode('utf-8', errors='replace')
        return value

    def _default_runner(self, command: list[str]) -> subprocess.CompletedProcess[Any]:
        environment = os.environ.copy()
        environment.setdefault('PYTHONUTF8', '1')
        environment.setdefault('PYTHONIOENCODING', 'utf-8')
        return subprocess.run(
            command,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=False,
            env=environment,
            cwd=self.settings.project_root,
            timeout=self.settings.hermes_task_timeout_seconds,
        )

    def _run_profile_query(
        self,
        *,
        profile: str,
        skill: str,
        prompt: str,
        workspace: Path,
    ) -> str:
        # `hermes -z` is the documented scripted one-shot mode: it emits only
        # the final reply, unlike `chat -q`, which may include CLI/session
        # framing. The profile still supplies its identity and SOUL; the prompt
        # carries the full role instructions and output schema.
        command = [
            self.settings.hermes_executable,
            '-p',
            profile,
            '-z',
            prompt,
        ]
        environment = os.environ.copy()
        environment.setdefault('PYTHONUTF8', '1')
        environment.setdefault('PYTHONIOENCODING', 'utf-8')
        completed = subprocess.run(
            command,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=False,
            env=environment,
            cwd=workspace,
            timeout=self.settings.hermes_task_timeout_seconds,
        )
        output = '\n'.join(
            part
            for part in (
                self._decode_output(completed.stdout),
                self._decode_output(completed.stderr),
            )
            if part
        ).strip()
        if completed.returncode != 0:
            raise RuntimeError(
                f'Hermes profile query failed ({completed.returncode}): '
                f'{profile}\n{output[-3000:]}'
            )
        return output


    def _repair_local_json(
        self,
        *,
        input_payload: dict,
        raw_output: str,
        schema: dict,
        output_name: str,
    ) -> dict:
        """Use Ollama structured output once to repair formatting locally.

        This is never called in Gemini/OpenRouter mode. It is not a replacement
        Advisor or Debate agent; it only converts the named Hermes profile's
        already-produced answer into the required schema.
        """

        if not self.settings.use_local_model:
            raise ValueError(
                f'{output_name} was not valid structured JSON and local repair '
                'is disabled for the selected cloud provider'
            )

        endpoint = _ollama_native_root(self.settings.ollama_base_url) + '/api/generate'
        repair_prompt = (
            'Convert the candidate response into exactly one JSON object that '
            'satisfies OUTPUT_SCHEMA. Preserve the candidate\'s conclusions and '
            'use only facts present in ORIGINAL_INPUT. Do not add markdown, '
            'commentary, or facts. If the candidate omitted a required text '
            'field, use a short conservative uncertainty statement.\n\n'
            'OUTPUT_SCHEMA:\n'
            + json.dumps(schema, ensure_ascii=False, separators=(',', ':'))
            + '\n\nORIGINAL_INPUT:\n'
            + json.dumps(input_payload, ensure_ascii=False, separators=(',', ':'))
            + '\n\nCANDIDATE_RESPONSE:\n'
            + raw_output
        )
        payload = {
            'model': self.settings.ollama_model,
            'prompt': repair_prompt,
            'stream': False,
            'format': schema,
            'options': {'temperature': 0},
        }
        response = httpx.post(
            endpoint,
            json=payload,
            timeout=self.settings.hermes_task_timeout_seconds,
        )
        response.raise_for_status()
        body = response.json()
        repaired_text = body.get('response')
        if not isinstance(repaired_text, str):
            raise ValueError(
                f'Ollama JSON repair returned no response text for {output_name}'
            )
        return _model_json_object(
            repaired_text,
            required_keys=(
                {'decision_summary', 'recommendations'}
                if output_name == 'advisor_output.json'
                else {'overall_verdict', 'recommendation_challenges'}
            ),
        )

    def _parse_or_repair_model_output(
        self,
        *,
        output: str,
        input_payload: dict,
        schema: dict,
        output_name: str,
        workspace: Path,
    ) -> tuple[dict, bool]:
        raw_path = workspace / output_name.replace('.json', '.raw.txt')
        raw_path.write_text(output, encoding='utf-8')
        required_keys = (
            {'decision_summary', 'recommendations'}
            if output_name == 'advisor_output.json'
            else {'overall_verdict', 'recommendation_challenges'}
        )
        try:
            return _model_json_object(output, required_keys=required_keys), False
        except ValueError as first_error:
            if not self.settings.use_local_model:
                raise first_error
            repaired = self._repair_local_json(
                input_payload=input_payload,
                raw_output=output,
                schema=schema,
                output_name=output_name,
            )
            (workspace / output_name.replace('.json', '.repaired.json')).write_text(
                json.dumps(repaired, ensure_ascii=False, indent=2),
                encoding='utf-8',
            )
            return repaired, True

    def _run(self, args: list[str], *, allow_failure: bool = False) -> str:
        command = [self.settings.hermes_executable, *args]
        completed = self.runner(command)
        output = '\n'.join(
            part
            for part in (
                self._decode_output(completed.stdout),
                self._decode_output(completed.stderr),
            )
            if part
        ).strip()
        if completed.returncode != 0 and not allow_failure:
            raise RuntimeError(
                f'Hermes command failed ({completed.returncode}): '
                f'{" ".join(command)}\n{output[-2000:]}'
            )
        return output

    def validate_profiles(self) -> dict:
        output = self._run(['profile', 'list'])
        missing = [
            profile
            for profile in (
                self.settings.hermes_advisor_profile,
                self.settings.hermes_debate_profile,
            )
            if not re.search(rf'(^|\s){re.escape(profile)}(\s|$)', output, re.MULTILINE)
        ]
        if missing:
            raise RuntimeError(
                'Missing Hermes Council profiles: '
                + ', '.join(missing)
                + '. Run scripts/install_hermes_council_profiles.py.'
            )
        return {
            'advisor_profile': self.settings.hermes_advisor_profile,
            'debate_profile': self.settings.hermes_debate_profile,
            'board': self.settings.hermes_board,
            'active_backend': self.settings.active_model_backend,
            'active_model': self.settings.active_model_name,
            'fallbacks_enabled': False,
        }

    def sync_provider_configuration(self) -> dict:
        return sync_council_profiles(self.settings)

    def ensure_board(self) -> None:
        output = self._run(['kanban', 'boards', 'list'], allow_failure=True)
        if re.search(
            rf'(^|\s){re.escape(self.settings.hermes_board)}(\s|$)',
            output,
            re.MULTILINE,
        ):
            return
        create = self._run(
            [
                'kanban',
                'boards',
                'create',
                self.settings.hermes_board,
                '--name',
                'Investment Research Council',
                '--description',
                'Risk evidence to Advisor recommendation to anti-confirmation-bias review.',
            ],
            allow_failure=True,
        )
        if 'already' not in create.casefold():
            # Verify because some Hermes versions print creation to stderr.
            verify = self._run(['kanban', 'boards', 'list'], allow_failure=True)
            if self.settings.hermes_board not in verify:
                raise RuntimeError(f'Could not create Hermes Kanban board: {create}')

    def build_context(self, run_id: str | None = None) -> dict:
        reports = self.repository.fund_reports(run_id)
        if not reports:
            raise ValueError('No deterministic risk reports are available')
        comparison = self.repository.comparison(run_id)
        return compact_registry_context(
            reports,
            comparison,
            self.library,
            self.product_profiles,
            max_tokens=self.settings.effective_advisor_input_token_limit,
        )

    def _workspace(self, prefix: str) -> Path:
        path = self.settings.hermes_workspace_root / (
            f'{prefix}-{datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")}-{uuid.uuid4().hex[:8]}'
        )
        path.mkdir(parents=True, exist_ok=False)
        return path

    def _create_task(
        self,
        *,
        title: str,
        body: str,
        assignee: str,
        workspace: Path,
        idempotency_key: str,
        parent: str | None = None,
        skill: str | None = None,
    ) -> str:
        args = [
            'kanban',
            '--board',
            self.settings.hermes_board,
            'create',
            title,
            '--body',
            body,
            '--assignee',
            assignee,
            '--workspace',
            f'dir:{workspace.as_posix()}',
            '--max-runtime',
            f'{self.settings.hermes_task_timeout_seconds}s',
            '--max-retries',
            str(self.settings.hermes_kanban_max_retries),
            '--idempotency-key',
            idempotency_key,
            '--json',
        ]
        if parent:
            args.extend(['--parent', parent])
        if skill:
            args.extend(['--skill', skill])
        raw = self._run(args)
        payload = _json_from_text(raw)
        return _extract_task_id(payload, raw)

    def _show_task(self, task_id: str) -> dict:
        raw = self._run(
            [
                'kanban',
                '--board',
                self.settings.hermes_board,
                'show',
                task_id,
                '--json',
            ]
        )
        return _task_record(_json_from_text(raw))

    def _complete_task(self, task_id: str, summary: str) -> None:
        self._run(
            [
                'kanban',
                '--board',
                self.settings.hermes_board,
                'complete',
                task_id,
                '--summary',
                summary[:500],
            ],
            allow_failure=True,
        )

    def _block_task(self, task_id: str, reason: str) -> None:
        self._run(
            [
                'kanban',
                '--board',
                self.settings.hermes_board,
                'block',
                task_id,
                reason[:1000],
            ],
            allow_failure=True,
        )

    def _dispatch(self) -> None:
        self._run(
            [
                'kanban',
                '--board',
                self.settings.hermes_board,
                'dispatch',
                '--max',
                '1',
                '--failure-limit',
                '1',
                '--json',
            ],
            allow_failure=True,
        )

    def _wait(self, task_id: str) -> dict:
        deadline = time.monotonic() + self.settings.hermes_task_timeout_seconds
        last_status = ''
        next_dispatch = 0.0
        while time.monotonic() < deadline:
            task = self._show_task(task_id)
            status = str(task.get('status', '')).casefold()
            last_status = status
            if status in _SUCCESS_STATUSES:
                return task
            if status in _TERMINAL_STATUSES:
                reason = task.get('result') or task.get('blocked_reason') or task
                raise RuntimeError(
                    f'Hermes task {task_id} ended with status {status}: {reason}'
                )
            if status in {'ready', 'todo', ''} and time.monotonic() >= next_dispatch:
                self._dispatch()
                next_dispatch = time.monotonic() + 5.0
            time.sleep(self.settings.hermes_poll_interval_seconds)
        raise TimeoutError(
            f'Hermes task {task_id} did not finish within '
            f'{self.settings.hermes_task_timeout_seconds}s; last status={last_status!r}'
        )

    def _advisor_input(self, context: dict) -> dict:
        return {
            'system_instruction': ADVISOR_SYSTEM,
            'task_instruction': REGISTRY_PROMPT,
            'context': context,
            'output_schema': RegistryAdvice.model_json_schema(),
            'output_file': 'advisor_output.json',
        }

    def _debate_input(self, context: dict, advisor: dict) -> dict:
        return {
            'system_instruction': DEBATE_SYSTEM,
            'task_instruction': DEBATE_PROMPT,
            'context': compact_debate_context(
                advisor,
                context,
                max_tokens=self.settings.effective_debate_input_token_limit,
            ),
            'output_schema': DebateReport.model_json_schema(),
            'output_file': 'debate_output.json',
        }

    def _save_report(
        self,
        *,
        report_type: str,
        input_hash: str,
        profile: str,
        payload: dict,
    ) -> dict:
        payload['_generation'] = {
            'runtime': 'hermes-kanban',
            'profile': profile,
            'board': self.settings.hermes_board,
        }
        self.repository.save_advisor(
            report_type=report_type,
            subject_id='registry',
            input_hash=input_hash,
            model_id=f'hermes-profile:{profile}',
            report_json=json.dumps(payload, ensure_ascii=False),
            created_at=datetime.now(UTC).isoformat(),
        )
        return payload

    def _workspace_candidates(self, prefix: str) -> list[Path]:
        root = self.settings.hermes_workspace_root
        if not root.exists():
            return []
        return sorted(
            (path for path in root.glob(f'{prefix}-*') if path.is_dir()),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )

    def recover_advisor_output(self, context: dict) -> tuple[dict | None, Path | None]:
        input_hash = stable_hash(context)
        cached = self.repository.cached_advisor('registry', 'registry', input_hash)
        if cached:
            return cached, None

        for workspace in self._workspace_candidates('advisor'):
            input_path = workspace / 'advisor_input.json'
            output_path = workspace / 'advisor_output.json'
            if not input_path.exists() or not output_path.exists():
                continue
            try:
                input_payload = _read_json_file(input_path)
                if stable_hash(input_payload.get('context') or {}) != input_hash:
                    continue
                advice = RegistryAdvice.model_validate(
                    _read_json_file(output_path)
                ).model_dump(mode='json')
                return self._save_report(
                    report_type='registry',
                    input_hash=input_hash,
                    profile=self.settings.hermes_advisor_profile,
                    payload=advice,
                ), workspace
            except Exception:
                continue
        return None, None

    def recover_debate_output(
        self,
        context: dict,
        advisor: dict,
    ) -> tuple[dict | None, Path | None]:
        debate_context = compact_debate_context(
            advisor,
            context,
            max_tokens=self.settings.effective_debate_input_token_limit,
        )
        input_hash = stable_hash(debate_context)
        cached = self.repository.cached_advisor(
            'debate_registry',
            'registry',
            input_hash,
        )
        if cached:
            return cached, None

        for workspace in self._workspace_candidates('advisor') + self._workspace_candidates('debate'):
            input_path = workspace / 'debate_input.json'
            output_path = workspace / 'debate_output.json'
            if not input_path.exists() or not output_path.exists():
                continue
            try:
                input_payload = _read_json_file(input_path)
                if stable_hash(input_payload.get('context') or {}) != input_hash:
                    continue
                debate, normalization_notes = normalize_debate_report(
                    _read_json_file(output_path),
                    advisor,
                )
                normalized_payload = debate.model_dump(mode='json')
                (workspace / 'debate_output.normalized.json').write_text(
                    json.dumps(
                        {
                            'normalization_notes': normalization_notes,
                            'report': normalized_payload,
                        },
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding='utf-8',
                )
                (workspace / 'debate_output.json').write_text(
                    json.dumps(
                        normalized_payload,
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding='utf-8',
                )
                return self._save_report(
                    report_type='debate_registry',
                    input_hash=input_hash,
                    profile=self.settings.hermes_debate_profile,
                    payload=normalized_payload,
                ), workspace
            except Exception:
                continue
        return None, None

    def _reserve_agent_invocation(
        self,
        *,
        provider: str,
        profile: str,
        purpose: str,
        input_tokens: int,
        daily_budget: int,
    ) -> int:
        return self.repository.reserve_llm_request(
            request_date=request_date(self.settings),
            provider=provider,
            model_id=f'hermes-profile:{profile}',
            purpose=purpose,
            daily_budget=daily_budget,
            input_estimated_tokens=input_tokens,
            created_at=datetime.now(UTC).isoformat(),
        )

    def _complete_agent_invocation(
        self,
        usage_id: int,
        *,
        status: str,
        error: str | None = None,
    ) -> None:
        self.repository.complete_llm_request(
            usage_id,
            status=status,
            output_tokens=None,
            error=error,
            completed_at=datetime.now(UTC).isoformat(),
        )

    @staticmethod
    def _query_prompt(input_payload: dict, output_name: str) -> str:
        return (
            'You are running as a named Hermes profile. Follow the supplied '
            'system and task instructions. Do not call tools. Do not browse. '
            'Return exactly one JSON object matching output_schema, with no '
            'markdown fence or commentary.\n\nINPUT_JSON:\n'
            + json.dumps(input_payload, ensure_ascii=False, separators=(',', ':'))
            + f'\n\nReturn only the JSON object for {output_name}.'
        )

    def generate_advisor(
        self,
        context: dict,
        *,
        force: bool = False,
    ) -> tuple[dict, bool, Path | None, str | None]:
        input_hash = stable_hash(context)
        if not force:
            recovered, workspace = self.recover_advisor_output(context)
            if recovered:
                return recovered, True, workspace, None

        self.validate_profiles()
        self.sync_provider_configuration()
        self.ensure_board()
        workspace = self._workspace('advisor')
        input_payload = self._advisor_input(context)
        (workspace / 'advisor_input.json').write_text(
            json.dumps(input_payload, ensure_ascii=False, indent=2),
            encoding='utf-8',
        )
        body = (
            'Hermes query-mode Advisor run. The application supplies compact '
            'deterministic evidence, validates the JSON result and completes '
            'this Kanban card. No browsing or metric calculation.'
        )
        usage_id = self._reserve_agent_invocation(
            provider='advisor_agent',
            profile=self.settings.hermes_advisor_profile,
            purpose='registry_advice',
            input_tokens=int(context.get('estimated_input_tokens', 0)),
            daily_budget=self.settings.effective_hermes_advisor_daily_budget,
        )
        task_id: str | None = None
        try:
            task_id = self._create_task(
                title='Registry-level fund advice',
                body=body,
                assignee=self.settings.hermes_advisor_profile,
                workspace=workspace,
                idempotency_key=(
                    f'advisor-{input_hash}-{uuid.uuid4().hex[:8]}'
                    if force or self.settings.hermes_execution_mode == 'query'
                    else f'advisor-{input_hash}'
                ),
                skill='investment-advisor',
            )
            if self.settings.hermes_execution_mode == 'dispatcher':
                self._dispatch()
                self._wait(task_id)
                raw = _read_json_file(workspace / 'advisor_output.json')
            else:
                output = self._run_profile_query(
                    profile=self.settings.hermes_advisor_profile,
                    skill='investment-advisor',
                    prompt=self._query_prompt(input_payload, 'advisor_output.json'),
                    workspace=workspace,
                )
                raw, repair_used = self._parse_or_repair_model_output(
                    output=output,
                    input_payload=input_payload,
                    schema=RegistryAdvice.model_json_schema(),
                    output_name='advisor_output.json',
                    workspace=workspace,
                )
                (workspace / 'advisor_output.json').write_text(
                    json.dumps(raw, ensure_ascii=False, indent=2),
                    encoding='utf-8',
                )
            advice = RegistryAdvice.model_validate(raw).model_dump(mode='json')
            self._complete_task(
                task_id,
                f'Validated {len(advice["recommendations"])} recommendations.',
            )
        except Exception as exc:
            if task_id:
                self._block_task(task_id, str(exc))
            self._complete_agent_invocation(usage_id, status='error', error=str(exc))
            raise
        self._complete_agent_invocation(usage_id, status='success')
        advice = self._save_report(
            report_type='registry',
            input_hash=input_hash,
            profile=self.settings.hermes_advisor_profile,
            payload=advice,
        )
        return advice, False, workspace, task_id

    def generate_debate(
        self,
        context: dict,
        advisor: dict,
        *,
        force: bool = False,
        workspace: Path | None = None,
        parent_task_id: str | None = None,
    ) -> tuple[dict, bool, Path | None, str | None]:
        debate_context = compact_debate_context(
            advisor,
            context,
            max_tokens=self.settings.effective_debate_input_token_limit,
        )
        input_hash = stable_hash(debate_context)
        if not force:
            recovered, recovered_workspace = self.recover_debate_output(
                context,
                advisor,
            )
            if recovered:
                return recovered, True, recovered_workspace, None

        self.validate_profiles()
        self.sync_provider_configuration()
        self.ensure_board()
        workspace = workspace or self._workspace('debate')
        input_payload = self._debate_input(context, advisor)
        (workspace / 'debate_input.json').write_text(
            json.dumps(input_payload, ensure_ascii=False, indent=2),
            encoding='utf-8',
        )
        if not (workspace / 'advisor_output.json').exists():
            (workspace / 'advisor_output.json').write_text(
                json.dumps(advisor, ensure_ascii=False, indent=2),
                encoding='utf-8',
            )
        body = (
            'Hermes query-mode Bias Review run. The application supplies the '
            'Advisor recommendations and deterministic evidence, validates the '
            'JSON result and completes this Kanban card.'
        )
        usage_id = self._reserve_agent_invocation(
            provider='bias_review_agent',
            profile=self.settings.hermes_debate_profile,
            purpose='recommendation_challenge',
            input_tokens=int(debate_context.get('estimated_input_tokens', 0)),
            daily_budget=self.settings.effective_hermes_debate_daily_budget,
        )
        task_id: str | None = None
        try:
            task_id = self._create_task(
                title='Challenge the fund recommendations',
                body=body,
                assignee=self.settings.hermes_debate_profile,
                workspace=workspace,
                idempotency_key=(
                    f'debate-{input_hash}-{uuid.uuid4().hex[:8]}'
                    if force or self.settings.hermes_execution_mode == 'query'
                    else f'debate-{input_hash}'
                ),
                parent=parent_task_id,
                skill='anti-confirmation-bias',
            )
            if self.settings.hermes_execution_mode == 'dispatcher':
                self._dispatch()
                self._wait(task_id)
                raw = _read_json_file(workspace / 'debate_output.json')
            else:
                output = self._run_profile_query(
                    profile=self.settings.hermes_debate_profile,
                    skill='anti-confirmation-bias',
                    prompt=self._query_prompt(input_payload, 'debate_output.json'),
                    workspace=workspace,
                )
                raw, repair_used = self._parse_or_repair_model_output(
                    output=output,
                    input_payload=input_payload,
                    schema=DebateReport.model_json_schema(),
                    output_name='debate_output.json',
                    workspace=workspace,
                )
                (workspace / 'debate_output.json').write_text(
                    json.dumps(raw, ensure_ascii=False, indent=2),
                    encoding='utf-8',
                )
            debate, normalization_notes = normalize_debate_report(
                raw,
                advisor,
            )
            normalized_payload = debate.model_dump(mode='json')
            (workspace / 'debate_output.normalized.json').write_text(
                json.dumps(
                    {
                        'normalization_notes': normalization_notes,
                        'report': normalized_payload,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding='utf-8',
            )
            (workspace / 'debate_output.json').write_text(
                json.dumps(
                    normalized_payload,
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding='utf-8',
            )
            self._complete_task(
                task_id,
                (
                    'Validated challenges for '
                    f'{len(debate.recommendation_challenges)} '
                    'Advisor recommendations.'
                ),
            )
        except Exception as exc:
            if task_id:
                self._block_task(task_id, str(exc))
            self._complete_agent_invocation(usage_id, status='error', error=str(exc))
            raise
        self._complete_agent_invocation(usage_id, status='success')
        payload = self._save_report(
            report_type='debate_registry',
            input_hash=input_hash,
            profile=self.settings.hermes_debate_profile,
            payload=debate.model_dump(mode='json'),
        )
        return payload, False, workspace, task_id

