import subprocess
from pathlib import Path

from app import app


BASE_DIR = Path(__file__).resolve().parent.parent.parent
APP_DIR = Path(__file__).resolve().parent
PYBABEL = BASE_DIR / 'venv' / 'Scripts' / 'pybabel.exe'


@app.cli.group()
def translate():
    """Translation and localization commands."""
    pass


@translate.command()
def update():
    """Update all languages."""

    subprocess.run([
        str(PYBABEL),
        'extract',
        '-F', 'babel.cfg',
        '-k', '_l',
        '-o', 'messages.pot',
        str(APP_DIR)
    ], cwd=BASE_DIR, check=True)

    subprocess.run([
        str(PYBABEL),
        'update',
        '-i', 'messages.pot',
        '-d', str(APP_DIR / 'translations')
    ], cwd=BASE_DIR, check=True)


@translate.command()
def compile():
    """Compile all languages."""

    subprocess.run([
        str(PYBABEL),
        'compile',
        '-d', str(APP_DIR / 'translations')
    ], cwd=BASE_DIR, check=True)


@translate.command()
def init():
    """Extract messages for new translations."""

    subprocess.run([
        str(PYBABEL),
        'extract',
        '-F', 'babel.cfg',
        '-k', '_l',
        '-o', 'messages.pot',
        str(APP_DIR)
    ], cwd=BASE_DIR, check=True)