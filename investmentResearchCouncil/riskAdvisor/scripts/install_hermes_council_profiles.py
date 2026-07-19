from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

import yaml


def hermes_base() -> Path:
    explicit = os.environ.get('HERMES_HOME')
    if explicit:
        return Path(explicit).expanduser().resolve()
    if os.name == 'nt':
        local = os.environ.get('LOCALAPPDATA')
        if not local:
            raise RuntimeError('LOCALAPPDATA is not set')
        return Path(local) / 'hermes'
    return Path.home() / '.hermes'


def profile_root(name: str) -> Path:
    return hermes_base() / 'profiles' / name


def _decode_subprocess_output(value: bytes | None) -> str:
    if not value:
        return ""

    # Hermes emits UTF-8 output, including symbols that Windows cp1252 cannot
    # decode. Read raw bytes and decode explicitly so subprocess reader threads
    # never inherit the active Windows code page.
    return value.decode("utf-8", errors="replace")


def run(command: list[str], *, allow_failure: bool = False) -> str:
    environment = os.environ.copy()
    environment.setdefault("PYTHONUTF8", "1")
    environment.setdefault("PYTHONIOENCODING", "utf-8")

    completed = subprocess.run(
        command,
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=False,
        env=environment,
    )

    stdout = _decode_subprocess_output(completed.stdout)
    stderr = _decode_subprocess_output(completed.stderr)
    output = "\n".join(
        item for item in (stdout, stderr) if item
    ).strip()

    if completed.returncode != 0 and not allow_failure:
        raise RuntimeError(
            f'Command failed ({completed.returncode}): {command}\n{output}'
        )

    return output


def ensure_profile(name: str, source: str | None, description: str) -> None:
    if not profile_root(name).exists():
        command = ['hermes', 'profile', 'create', name]
        if source and profile_root(source).exists():
            command.extend(['--clone-from', source])
        else:
            command.append('--clone')
        command.extend(['--description', description])
        run(command)
    else:
        run(
            [
                'hermes',
                'profile',
                'describe',
                name,
                '--text',
                description,
            ]
        )


def install_role_files(project: Path, profile: str, skill: str) -> None:
    skill_source = project / 'hermes' / 'skills' / skill
    skill_target = profile_root(profile) / 'skills' / skill
    if skill_target.exists():
        shutil.rmtree(skill_target)
    skill_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(skill_source, skill_target)

    soul_source = project / 'hermes' / 'profiles' / profile / 'SOUL.md'
    shutil.copy2(soul_source, profile_root(profile) / 'SOUL.md')


def copy_project_keys(project: Path, profile: str) -> None:
    project_env = project / '.env'
    if not project_env.exists():
        return
    allowed = {'GEMINI_API_KEY', 'GOOGLE_API_KEY', 'OPENROUTER_API_KEY'}
    values: dict[str, str] = {}
    for raw in project_env.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        if key.strip() in allowed and value.strip():
            values[key.strip()] = value.strip()
    if not values:
        return

    target = profile_root(profile) / '.env'
    existing: list[str] = []
    if target.exists():
        existing = target.read_text(encoding='utf-8').splitlines()
    retained = [
        line
        for line in existing
        if not any(line.startswith(f'{key}=') for key in values)
    ]
    retained.extend(f'{key}={value}' for key, value in values.items())
    target.write_text('\n'.join(retained).rstrip() + '\n', encoding='utf-8')


def configure_profile(
    project: Path,
    profile: str,
    *,
    provider: str,
    model: str,
    fallbacks: list[dict[str, str]],
) -> None:
    config_path = profile_root(profile) / 'config.yaml'
    config = {}
    if config_path.exists():
        config = yaml.safe_load(config_path.read_text(encoding='utf-8')) or {}

    config['model'] = {
        'provider': provider,
        'default': model,
        'base_url': '',
        'api_mode': 'chat_completions',
    }
    config['fallback_providers'] = fallbacks
    config.setdefault('terminal', {})['backend'] = 'local'
    config['terminal']['cwd'] = project.as_posix()

    # Keep worker prompts lean. Kanban workers automatically receive the kanban
    # toolset; terminal is required by the role skills.
    config['toolsets'] = ['terminal', 'skills']
    config.setdefault('agent', {})['max_turns'] = 4
    config.setdefault('kanban', {})['dispatch_in_gateway'] = True
    config['kanban']['dispatch_interval_seconds'] = 10
    config['kanban']['auto_decompose'] = False

    auxiliary = config.setdefault('auxiliary', {})
    for task_name in (
        'compression',
        'title_generation',
        'approval',
        'skills_hub',
        'mcp',
        'web_extract',
    ):
        task = auxiliary.setdefault(task_name, {})
        task['provider'] = 'main'
        task['model'] = ''

    config_path.write_text(
        yaml.safe_dump(config, sort_keys=False, allow_unicode=True),
        encoding='utf-8',
    )


def ensure_board(board: str) -> None:
    listing = run(['hermes', 'kanban', 'boards', 'list'], allow_failure=True)
    if board in listing:
        return
    output = run(
        [
            'hermes',
            'kanban',
            'boards',
            'create',
            board,
            '--name',
            'Investment Research Council',
            '--description',
            'Deterministic risk evidence -> Advisor recommendation -> Bias Review challenge.',
        ],
        allow_failure=True,
    )
    verify = run(['hermes', 'kanban', 'boards', 'list'], allow_failure=True)
    if board not in verify and 'already' not in output.casefold():
        raise RuntimeError(f'Could not create Kanban board: {output}')


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--advisor-profile', default='investment-advisor')
    parser.add_argument('--debate-profile', default='anti-confirmation-bias')
    parser.add_argument('--board', default='investment-council')
    args = parser.parse_args()

    kanban_help = run(['hermes', 'kanban', '--help'], allow_failure=True)
    if 'kanban' not in kanban_help.casefold():
        raise SystemExit(
            'This Hermes installation does not expose Kanban. Run `hermes update`, '
            'restart Hermes Desktop, and run this installer again.'
        )

    project = Path(__file__).resolve().parents[1]
    ensure_profile(
        args.advisor_profile,
        None,
        'Turns deterministic fund evidence into conditional recommendations with simple scenarios.',
    )
    ensure_profile(
        args.debate_profile,
        args.advisor_profile,
        'Independently challenges each fund recommendation and supplies revised conditional advice.',
    )

    install_role_files(project, args.advisor_profile, 'investment-advisor')
    install_role_files(project, args.debate_profile, 'anti-confirmation-bias')

    # Remove the cloned conflicting role skill from the Debate profile.
    conflict = profile_root(args.debate_profile) / 'skills' / 'investment-advisor'
    if conflict.exists():
        shutil.rmtree(conflict)

    # The project .env is the single source of truth for inference. Exactly
    # one of USE_LOCAL_MODEL, USE_GEMINI, or USE_OPENROUTER must be true.
    sys.path.insert(0, str(project / 'src'))
    from investment_risk_advisor.provider_config import sync_profile_provider
    from investment_risk_advisor.settings import Settings

    settings = Settings.load()
    for profile in (args.advisor_profile, args.debate_profile):
        sync_profile_provider(settings, profile, project=project)

    ensure_board(args.board)

    print('Hermes Investment Council installed.')
    print(
        f'Inference backend: {settings.active_model_backend} / '
        f'{settings.active_model_name}'
    )
    print('Cross-provider fallbacks: disabled')
    print(f'Advisor profile: {profile_root(args.advisor_profile)}')
    print(f'Bias profile:    {profile_root(args.debate_profile)}')
    print(f'Kanban board:    {args.board}')
    print('\nVerify without a model request:')
    print('  hermes profile list')
    print('  council-hermes diagnose')
    print('\nIn Hermes Desktop use Ctrl+K -> Profiles to switch profiles, and open')
    print('Agents / Command Center to view the investment-council board.')
    print('Restart Hermes Desktop so the new profile roster is reloaded.')


if __name__ == '__main__':
    main()
