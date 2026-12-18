"""Atomic save/load in a dedicated, overlay-safe saves folder."""
from __future__ import annotations

import json
import os
from pathlib import Path
from .model import FractalRubik

DEFAULT_SAVE = Path(__file__).resolve().parent.parent / "saves" / "game_state.json"


def save(model: FractalRubik, path: Path = DEFAULT_SAVE) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    try:
        temporary.write_text(json.dumps(model.as_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def load(path: Path = DEFAULT_SAVE) -> FractalRubik:
    return FractalRubik.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


# P03 keeps game_state.json byte-format compatible with P01 and P02.
# History is separate, optional, and only trusted when its checksum matches
# the exact model loaded. Old saves load successfully with empty history.
DEFAULT_HISTORY = DEFAULT_SAVE.with_name('game_history.json')


def _model_hash(model: FractalRubik) -> str:
    import hashlib
    payload = json.dumps(model.as_dict(), ensure_ascii=False,
                         sort_keys=True, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(payload).hexdigest()


def save_game(model: FractalRubik, history, path: Path = DEFAULT_SAVE) -> None:
    from .history import MoveHistory
    if not isinstance(history, MoveHistory):
        raise TypeError('Expected MoveHistory')
    path = Path(path)
    save(model, path)
    meta = path.with_name('game_history.json')
    content = {'format': 'fractal-rubik-session-v1',
               'model_sha256': _model_hash(model),
               'history': history.as_dict()}
    temp = meta.with_name(meta.name + '.tmp')
    try:
        temp.write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(temp, meta)
    finally:
        temp.unlink(missing_ok=True)


def load_game(path: Path = DEFAULT_SAVE):
    """Return model, journal, optional warning; old P01/P02 saves still work."""
    from .history import MoveHistory
    path = Path(path)
    model = load(path)
    meta = path.with_name('game_history.json')
    if not meta.exists():
        return model, MoveHistory(), 'Legacy save: no previous Undo/Redo history.'
    try:
        value = json.loads(meta.read_text(encoding='utf-8'))
        if value['format'] != 'fractal-rubik-session-v1':
            raise ValueError('Unknown metadata format')
        if value['model_sha256'] != _model_hash(model):
            raise ValueError('History belongs to a different saved game')
        journal = MoveHistory.from_dict(value['history'])
    except (ValueError, TypeError, KeyError, OSError) as exc:
        return model, MoveHistory(), f'History was ignored safely: {exc}'
    return model, journal, None

# P04 gameplay sidecar: optional and SHA-linked. The legacy state and history
# formats remain untouched, ensuring P01/P02/P03 saves still load correctly.
DEFAULT_GAMEPLAY = DEFAULT_SAVE.with_name('game_session.json')


def save_session(model: FractalRubik, session, path: Path = DEFAULT_SAVE) -> None:
    from .gameplay import GameSession
    if not isinstance(session, GameSession):
        raise TypeError('Expected GameSession')
    path = Path(path)
    target = path.with_name('game_session.json')
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + '.tmp')
    payload = {'format': 'fractal-rubik-session-meta-v1',
               'model_sha256': _model_hash(model), 'gameplay': session.as_dict()}
    try:
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def load_session(model: FractalRubik, path: Path = DEFAULT_SAVE):
    """Return (session, warning), harmlessly treating old saves as free mode."""
    from .gameplay import GameSession
    target = Path(path).with_name('game_session.json')
    legacy = GameSession(mode='free', phase='paused', assisted=True)
    if not target.exists():
        return legacy, 'Old save: session was opened in free mode (paused).'
    try:
        payload = json.loads(target.read_text(encoding='utf-8'))
        if payload['format'] != 'fractal-rubik-session-meta-v1':
            raise ValueError('Unsupported session metadata')
        if payload['model_sha256'] != _model_hash(model):
            raise ValueError('Session metadata belongs to another save')
        session = GameSession.from_dict(payload['gameplay'])
        # Prevent clock save/load rollback from awarding a ranked record.
        session.assisted = True
        if session.mode == 'menu':
            session = legacy
        return session, None
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        return legacy, f'Session metadata ignored safely: {exc}'
