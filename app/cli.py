import subprocess
from pathlib import Path

import click

import sys
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
APP_DIR = Path(__file__).resolve().parent
PYBABEL = Path(sys.executable).with_name(
    'pybabel.exe' if sys.platform == 'win32' else 'pybabel'
)


def register(app):
    app.cli.add_command(translate)


@click.group()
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
@click.argument('lang', required=False)
def init(lang):
    """Extract messages for new translations."""

    subprocess.run([
        str(PYBABEL),
        'extract',
        '-F', 'babel.cfg',
        '-k', '_l',
        '-o', 'messages.pot',
        str(APP_DIR)
    ], cwd=BASE_DIR, check=True)

    if lang:
        subprocess.run([
            str(PYBABEL),
            'init',
            '-i', 'messages.pot',
            '-d', str(APP_DIR / 'translations'),
            '-l', lang
        ], cwd=BASE_DIR, check=True)