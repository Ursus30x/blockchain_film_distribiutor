"""Prosty odtwarzacz wideo (OpenCV) uruchamiany po udanym REDEEM biletu."""
from __future__ import annotations

import os
import re
from pathlib import Path

from core import ROOT, CliError

FILMS_DIR = Path(os.getenv("FILMS_DIR", ROOT / "films"))
VIDEO_EXTS = (".mp4", ".mkv", ".avi", ".mov", ".webm")


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def find_film(title: str, explicit_path: str | None = None) -> Path:
    if explicit_path:
        path = Path(explicit_path)
        if not path.is_file():
            raise CliError(f"Nie znaleziono pliku wideo: {path}")
        return path
    target = _slug(title)
    if FILMS_DIR.is_dir():
        files = [p for p in sorted(FILMS_DIR.iterdir()) if p.is_file() and p.suffix.lower() in VIDEO_EXTS]
        for p in files:
            if _slug(p.stem) == target:
                return p
        for p in files:
            if p.stem.lower() == "demo":
                return p
    raise CliError(
        f"Brak pliku wideo dla '{title}' w {FILMS_DIR} "
        f"(dodaj np. films/{target or 'demo'}.mp4 albo podaj --video <plik>)"
    )


def play_film(title: str, explicit_path: str | None = None) -> None:
    try:
        import cv2
    except ImportError:
        raise CliError("Brak pakietu opencv-python - zainstaluj: pip install opencv-python") from None

    path = find_film(title, explicit_path)
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise CliError(f"Nie można otworzyć pliku wideo: {path}")

    fps = cap.get(cv2.CAP_PROP_FPS)
    delay = max(1, int(1000 / (fps if fps and fps > 0 else 25.0)))
    window = f"FilmAccess - {title}"
    paused = False
    print(f">>> ODTWARZANIE: {title} ({path.name})  [Spacja: pauza, Q/Esc: wyjście]")

    try:
        while True:
            if not paused:
                ok, frame = cap.read()
                if not ok:
                    break
                cv2.imshow(window, frame)
            key = cv2.waitKey(30 if paused else delay) & 0xFF
            if key in (ord("q"), 27):
                break
            if key == ord(" "):
                paused = not paused
            if cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()
