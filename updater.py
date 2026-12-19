# -*- coding: utf-8 -*-
"""Модуль фоновой проверки, скачивания и безопасной установки обновлений VOID SLING (только stdlib)."""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile

from config import (
    APP_VERSION,
    UPDATE_CHUNK_SIZE,
    UPDATE_HTTP_TIMEOUT,
    UPDATE_MANIFEST_URL,
    UPDATE_REPO,
    UPDATE_USER_AGENT,
)
from storage import app_dir

# Файлы пользовательского прогресса, которые ЗАПРЕЩЕНО перезаписывать или удалять при обновлении.
PROTECTED_USER_FILES = frozenset({
    "voidsling_record.json",
    "voidsling_settings.json",
})

_PRERELEASE_RANK = {
    "dev": 0,
    "alpha": 1,
    "a": 1,
    "beta": 2,
    "b": 2,
    "rc": 3,
    "pre": 3,
}

_VERSION_RE = re.compile(
    r"^\s*[vV]?\s*(\d+(?:\.\d+)*)(?:[-._+]?([A-Za-z]+)(\d*))?"
)


def format_version(version_str):
    """Нормализует отображение версии в формат vX.Y.Z."""
    raw = str(version_str or "").strip()
    if not raw:
        return "v0.0.0"
    if raw[0] in ("v", "V"):
        return "v" + raw[1:]
    return "v" + raw


def parse_version(version_str):
    """
    Парсит строку версии в сравнимый кортеж:
    ((major, minor, patch, ...), is_stable, prerelease_rank, prerelease_num).

    Примеры:
      parse_version("v0.0.10") > parse_version("v0.0.3")       -> True
      parse_version("v1.0.0")  > parse_version("v1.0.0-beta")  -> True
      parse_version("v1.0.0-rc2") > parse_version("v1.0.0-rc1") -> True
    """
    raw = str(version_str or "").strip()
    m = _VERSION_RE.match(raw)
    if not m:
        nums = tuple(int(x) for x in re.findall(r"\d+", raw)) or (0,)
        return (nums, 1, 99, 0)

    core = [int(part) for part in m.group(1).split(".")]
    while len(core) < 3:
        core.append(0)

    tag = (m.group(2) or "").lower()
    num = int(m.group(3)) if m.group(3) else 0
    if not tag:
        return (tuple(core), 1, 99, 0)

    rank = _PRERELEASE_RANK.get(tag, 1)
    return (tuple(core), 0, rank, num)


def is_newer_version(candidate, current=APP_VERSION):
    """Возвращает True, если candidate строго новее current."""
    return parse_version(candidate) > parse_version(current)


def format_bytes_mb(num_bytes):
    """Форматирует байты в читаемый вид (КБ / МБ)."""
    n = max(0, int(num_bytes or 0))
    if n < 1024 * 1024:
        return f"{max(1, n // 1024)} КБ"
    return f"{n / (1024 * 1024):.1f} МБ"


def _clean_changelog(raw_body, max_lines=6):
    """Извлекает первые 5-6 чистых строк списка изменений без markdown-шума."""
    if isinstance(raw_body, list):
        lines_in = [str(item) for item in raw_body]
    else:
        lines_in = str(raw_body or "").replace("\r\n", "\n").split("\n")

    cleaned = []
    for line in lines_in:
        s = line.strip()
        if not s:
            continue
        # Срезаем заголовки Markdown, жирный шрифт и бэктики
        s = re.sub(r"^#+\s*", "", s)
        s = re.sub(r"^[-*•]+\s*", "• ", s)
        s = s.replace("**", "").replace("__", "").replace("`", "")
        s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
        s = s.strip()
        if not s or set(s) <= {"-", "=", "_", "*"}:
            continue
        if len(s) > 84:
            s = s[:81].rstrip() + "..."
        cleaned.append(s)
        if len(cleaned) >= max_lines:
            break
    return cleaned


def _http_get_json(url, timeout=UPDATE_HTTP_TIMEOUT):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UPDATE_USER_AGENT,
            "Accept": "application/vnd.github+json, application/json",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        payload = resp.read().decode(charset, errors="replace")
    return json.loads(payload)


def _describe_network_error(exc):
    """Переводит сетевые и системные ошибки в понятный русский статус."""
    if isinstance(exc, urllib.error.HTTPError):
        code = exc.code
        if code == 404:
            return "Релиз не найден на сервере (HTTP 404). Проверьте UPDATE_REPO."
        if code in (403, 429):
            return f"Превышен лимит запросов к серверу обновлений (HTTP {code}). Попробуйте позже."
        if code >= 500:
            return f"Сервер обновлений временно недоступен (HTTP {code})."
        return f"Ошибка сервера обновлений (HTTP {code})."
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "Превышен таймаут ожидания сервера (8 с). Проверьте интернет."
    if isinstance(exc, urllib.error.URLError):
        reason = getattr(exc, "reason", None)
        if isinstance(reason, (TimeoutError, socket.timeout)):
            return "Превышен таймаут подключения к серверу (8 с)."
        return "Нет подключения к сети или сервер обновлений недоступен."
    if isinstance(exc, json.JSONDecodeError):
        return "Сервер вернул некорректный формат манифеста обновления."
    if isinstance(exc, zipfile.BadZipFile):
        return "Скачанный архив обновления повреждён."
    if isinstance(exc, PermissionError):
        return "Нет прав на запись в папку игры. Запустите от имени администратора или перенесите игру."
    if isinstance(exc, OSError):
        return f"Ошибка файловой системы при обновлении: {exc}"
    return f"Ошибка обновления: {exc}"


class UpdateManager:
    """
    Потокобезопасный менеджер автообновлений VOID SLING.
    Машина состояний: idle -> checking -> up_to_date / available / error
                                       -> downloading -> installing -> (restart_pending) / error
    """

    STATES = ("idle", "checking", "up_to_date", "available", "downloading", "installing", "error")

    def __init__(self, current_version=APP_VERSION, repo=UPDATE_REPO, manifest_url=UPDATE_MANIFEST_URL):
        self._lock = threading.Lock()
        self._cancel_event = threading.Event()
        self._worker = None

        self._current_version = format_version(current_version)
        self._repo = (repo or "").strip()
        self._manifest_url = (manifest_url or "").strip()

        self._state = "idle"
        self._latest_version = ""
        self._changelog_lines = []
        self._download_url = ""
        self._asset_name = ""
        self._file_size = 0
        self._release_url = ""

        self._progress = 0.0
        self._downloaded_bytes = 0
        self._total_bytes = 0

        self._status_text = "Проверка ещё не выполнялась"
        self._error_message = ""
        self._last_check_time = 0.0
        self._restart_pending = False

    # ---------------------------------------------------------------- чтение состояния (thread-safe)
    def snapshot(self):
        """Возвращает потокобезопасный снимок состояния для 165 FPS UI без блокировок рендера."""
        with self._lock:
            last_ts = self._last_check_time
            if last_ts > 0:
                last_label = time.strftime("%H:%M:%S", time.localtime(last_ts))
            else:
                last_label = "не выполнялась"
            return {
                "state": self._state,
                "current_version": self._current_version,
                "latest_version": self._latest_version,
                "changelog_lines": list(self._changelog_lines),
                "changelog": "\n".join(self._changelog_lines),
                "download_url": self._download_url,
                "asset_name": self._asset_name,
                "file_size": self._file_size,
                "release_url": self._release_url,
                "progress": self._progress,
                "downloaded_bytes": self._downloaded_bytes,
                "total_bytes": self._total_bytes,
                "status_text": self._status_text,
                "error_message": self._error_message,
                "last_check_time": last_ts,
                "last_check_label": last_label,
                "has_update": self._state == "available" and bool(self._latest_version),
                "is_busy": self._state in ("checking", "downloading", "installing"),
                "restart_pending": self._restart_pending,
            }

    @property
    def has_update(self):
        with self._lock:
            return self._state == "available" and bool(self._latest_version)

    @property
    def restart_pending(self):
        with self._lock:
            return self._restart_pending

    def is_configured(self):
        """Возвращает True, если задан реальный UPDATE_REPO или UPDATE_MANIFEST_URL."""
        if self._manifest_url:
            return True
        return bool(self._repo and self._repo.upper() != "OWNER/REPO" and "/" in self._repo)

    # ---------------------------------------------------------------- публичные действия
    def check_for_updates(self, force=False):
        """Запускает фоновую проверку обновлений, не блокируя главный цикл Pygame."""
        with self._lock:
            if self._state in ("checking", "downloading", "installing"):
                return False
            if not force and not self.is_configured():
                self._status_text = f"Автообновление не настроено ({self._current_version})"
                return False
            if not force and self._state in ("up_to_date", "available") and (time.time() - self._last_check_time) < 15.0:
                return False
            self._state = "checking"
            self._status_text = "Проверка обновлений..."
            self._error_message = ""
            self._progress = 0.0

        t = threading.Thread(target=self._check_worker, name="VoidSling-UpdateCheck", daemon=True)
        self._worker = t
        t.start()
        return True

    def start_download_and_install(self, on_before_restart=None):
        """Запускает фоновое скачивание и безопасную установку найденного обновления."""
        with self._lock:
            if self._state != "available" or not self._download_url:
                return False
            url = self._download_url
            asset_name = self._asset_name
            expected_size = self._file_size
            target_ver = self._latest_version
            self._cancel_event.clear()
            self._state = "downloading"
            self._progress = 0.0
            self._downloaded_bytes = 0
            self._total_bytes = expected_size
            self._error_message = ""
            self._status_text = f"Скачивание {target_ver}..."

        t = threading.Thread(
            target=self._download_and_install_worker,
            args=(url, asset_name, expected_size, target_ver, on_before_restart),
            name="VoidSling-UpdateDownload",
            daemon=True,
        )
        self._worker = t
        t.start()
        return True

    def cancel_download(self):
        """Мгновенно отменяет активную загрузку обновления."""
        with self._lock:
            if self._state != "downloading":
                return False
            self._cancel_event.set()
            self._status_text = "Отмена загрузки..."
        return True

    # ---------------------------------------------------------------- фоновая проверка
    def _check_worker(self):
        try:
            info = self._fetch_release_info()
            now_ts = time.time()
            remote_ver = format_version(info["version"])
            changelog_lines = _clean_changelog(info.get("changelog", ""), max_lines=6)
            download_url = info.get("download_url", "")
            asset_name = info.get("asset_name", "")
            file_size = int(info.get("file_size", 0) or 0)
            release_url = info.get("release_url", "")

            if is_newer_version(remote_ver, self._current_version):
                if not download_url:
                    mode_hint = ".exe / .zip" if getattr(sys, "frozen", False) else ".zip"
                    raise RuntimeError(
                        f"Найден релиз {remote_ver}, но в нём отсутствует подходящий файл ({mode_hint})."
                    )
                with self._lock:
                    self._state = "available"
                    self._latest_version = remote_ver
                    self._changelog_lines = changelog_lines or ["Улучшения стабильности и оптимизация."]
                    self._download_url = download_url
                    self._asset_name = asset_name
                    self._file_size = file_size
                    self._release_url = release_url
                    self._last_check_time = now_ts
                    self._error_message = ""
                    self._status_text = f"Доступно обновление {remote_ver}"
            else:
                with self._lock:
                    self._state = "up_to_date"
                    self._latest_version = remote_ver
                    self._changelog_lines = changelog_lines
                    self._download_url = ""
                    self._asset_name = ""
                    self._file_size = 0
                    self._release_url = release_url
                    self._last_check_time = now_ts
                    self._error_message = ""
                    self._status_text = f"Обновлений нет. Установлена актуальная версия ({self._current_version})"
        except Exception as exc:
            msg = str(exc) if isinstance(exc, RuntimeError) else _describe_network_error(exc)
            with self._lock:
                self._state = "error"
                self._last_check_time = time.time()
                self._error_message = msg
                self._status_text = msg

    def _fetch_release_info(self):
        is_frozen = bool(getattr(sys, "frozen", False))

        # 1) Прямой manifest URL (version.json)
        if self._manifest_url:
            data = _http_get_json(self._manifest_url, timeout=UPDATE_HTTP_TIMEOUT)
            if not isinstance(data, dict):
                raise RuntimeError("Некорректный JSON манифеста обновлений.")
            version = data.get("version") or data.get("tag_name") or ""
            if not version:
                raise RuntimeError("В манифесте обновления не указано поле version.")
            if is_frozen:
                dl_url = data.get("exe_url") or data.get("win_url") or data.get("zip_url") or data.get("download_url") or ""
            else:
                dl_url = data.get("zip_url") or data.get("py_url") or data.get("download_url") or ""
            asset_name = os.path.basename(dl_url.split("?")[0]) if dl_url else ""
            size_key = "exe_size" if (is_frozen and "exe_size" in data) else "zip_size"
            file_size = int(data.get(size_key) or data.get("size") or data.get("file_size") or 0)
            return {
                "version": version,
                "changelog": data.get("changelog") or data.get("notes") or data.get("body") or "",
                "download_url": dl_url,
                "asset_name": asset_name,
                "file_size": file_size,
                "release_url": data.get("release_url") or data.get("html_url") or "",
            }

        # 2) GitHub Releases API
        if not self._repo or self._repo.upper() == "OWNER/REPO" or "/" not in self._repo:
            raise RuntimeError(
                "Репозиторий обновлений не настроен: укажите UPDATE_REPO или UPDATE_MANIFEST_URL в config.py."
            )

        api_url = f"https://api.github.com/repos/{self._repo}/releases/latest"
        data = _http_get_json(api_url, timeout=UPDATE_HTTP_TIMEOUT)
        if not isinstance(data, dict):
            raise RuntimeError("Некорректный ответ GitHub Releases API.")

        version = data.get("tag_name") or data.get("name") or ""
        if not version:
            raise RuntimeError("В последнем релизе GitHub не указан тег версии.")

        assets = data.get("assets") or []
        dl_url, asset_name, file_size = self._select_github_asset(assets, data.get("zipball_url") or "", is_frozen)

        return {
            "version": version,
            "changelog": data.get("body") or "",
            "download_url": dl_url,
            "asset_name": asset_name,
            "file_size": file_size,
            "release_url": data.get("html_url") or "",
        }

    @staticmethod
    def _select_github_asset(assets, zipball_url, is_frozen):
        """Подбирает подходящий артефакт релиза для .exe или модульного Python."""
        parsed = []
        for a in assets:
            if not isinstance(a, dict):
                continue
            name = str(a.get("name") or "")
            url = str(a.get("browser_download_url") or "")
            size = int(a.get("size") or 0)
            if name and url:
                parsed.append((name, name.lower(), url, size))

        if is_frozen:
            # 1. Ищем прямой .exe
            exes = [item for item in parsed if item[1].endswith(".exe")]
            if exes:
                exes.sort(key=lambda it: ("voidsling" not in it[1], "setup" in it[1], -it[3]))
                name, _, url, size = exes[0]
                return url, name, size
            # 2. Иначе ищем .zip (в котором лежит .exe)
            zips = [item for item in parsed if item[1].endswith(".zip")]
            if zips:
                zips.sort(key=lambda it: ("voidsling" not in it[1], -it[3]))
                name, _, url, size = zips[0]
                return url, name, size
            return "", "", 0

        # Модульный запуск через Python: сначала приложенный .zip, затем zipball_url
        zips = [item for item in parsed if item[1].endswith(".zip")]
        if zips:
            zips.sort(key=lambda it: ("voidsling" not in it[1], "exe" in it[1], -it[3]))
            name, _, url, size = zips[0]
            return url, name, size
        if zipball_url:
            return zipball_url, "source_release.zip", 0
        return "", "", 0

    # ---------------------------------------------------------------- скачивание и установка
    def _download_and_install_worker(self, url, asset_name, expected_size, target_ver, on_before_restart):
        tmp_dir = tempfile.mkdtemp(prefix="voidsling_upd_")
        cleanup_tmp = True
        try:
            safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", asset_name or "update.bin")
            if not safe_name:
                safe_name = "update.bin"
            dl_path = os.path.join(tmp_dir, safe_name)

            # 1) Потоковое скачивание чанками по 16 КБ
            req = urllib.request.Request(
                url,
                headers={"User-Agent": UPDATE_USER_AGENT},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=UPDATE_HTTP_TIMEOUT) as resp:
                hdr_len = resp.headers.get("Content-Length")
                total = int(hdr_len) if (hdr_len and hdr_len.isdigit()) else int(expected_size or 0)
                with self._lock:
                    self._total_bytes = total
                    self._downloaded_bytes = 0
                    self._progress = 0.0

                downloaded = 0
                with open(dl_path, "wb") as out_fh:
                    while True:
                        if self._cancel_event.is_set():
                            with self._lock:
                                self._state = "available"
                                self._progress = 0.0
                                self._downloaded_bytes = 0
                                self._status_text = f"Загрузка отменена. Доступно обновление {target_ver}"
                                self._error_message = ""
                            return

                        chunk = resp.read(UPDATE_CHUNK_SIZE)
                        if not chunk:
                            break
                        out_fh.write(chunk)
                        downloaded += len(chunk)
                        prog = min(0.99, downloaded / total) if total > 0 else 0.0
                        with self._lock:
                            self._downloaded_bytes = downloaded
                            self._total_bytes = total
                            self._progress = prog
                            if total > 0:
                                pct = int(prog * 100)
                                self._status_text = (
                                    f"Скачивание {target_ver}... {pct}%  •  "
                                    f"{format_bytes_mb(downloaded)} / {format_bytes_mb(total)}"
                                )
                            else:
                                self._status_text = (
                                    f"Скачивание {target_ver}...  •  {format_bytes_mb(downloaded)}"
                                )

            if self._cancel_event.is_set():
                with self._lock:
                    self._state = "available"
                    self._progress = 0.0
                    self._status_text = f"Загрузка отменена. Доступно обновление {target_ver}"
                return

            # 2) Проверка целостности и применение
            with self._lock:
                self._state = "installing"
                self._progress = 1.0
                self._status_text = "Проверка целостности и установка обновления..."

            if getattr(sys, "frozen", False):
                self._apply_frozen_exe_update(dl_path, on_before_restart)
            else:
                self._apply_python_zip_update(dl_path, on_before_restart)

            with self._lock:
                self._status_text = f"Обновление {target_ver} установлено. Перезапуск..."
                self._restart_pending = True

        except Exception as exc:
            msg = str(exc) if isinstance(exc, RuntimeError) else _describe_network_error(exc)
            with self._lock:
                self._state = "error"
                self._error_message = msg
                self._status_text = msg
        finally:
            if cleanup_tmp:
                shutil.rmtree(tmp_dir, ignore_errors=True)

    # ---------------------------------------------------------------- Сценарий А: модульный Python
    def _apply_python_zip_update(self, zip_path, on_before_restart):
        if not zipfile.is_zipfile(zip_path):
            raise RuntimeError("Скачанный файл не является корректным ZIP-архивом.")

        target_dir = app_dir()
        with zipfile.ZipFile(zip_path, "r") as zf:
            bad_member = zf.testzip()
            if bad_member is not None:
                raise RuntimeError(f"Повреждённый файл в архиве обновления: {bad_member}")

            # Ищем корень исходников (там, где лежит main.py)
            source_prefix = self._locate_python_source_root(zf)
            if source_prefix is None:
                raise RuntimeError("В архиве обновления не найден файл main.py.")

            # Собираем все .py файлы из найденного корня и проверяем их синтаксис ДО замены
            py_entries = []
            for info in zf.infolist():
                if info.is_dir():
                    continue
                norm = info.filename.replace("\\", "/")
                if norm.startswith("/") or ".." in norm.split("/"):
                    raise RuntimeError("Обнаружен небезопасный путь внутри архива обновления.")
                if source_prefix and not norm.startswith(source_prefix):
                    continue
                rel_path = norm[len(source_prefix):] if source_prefix else norm
                if not rel_path or "/" in rel_path:
                    # Берём модули корневого пакета игры (config.py, world.py, main.py и т.д.)
                    continue
                base_lower = rel_path.lower()
                if base_lower in PROTECTED_USER_FILES or base_lower.endswith(".json"):
                    continue
                if not base_lower.endswith(".py"):
                    continue
                source_bytes = zf.read(info)
                try:
                    compile(source_bytes, rel_path, "exec")
                except SyntaxError as se:
                    raise RuntimeError(
                        f"Синтаксическая ошибка в {rel_path} (строка {se.lineno}): установка отменена."
                    ) from se
                py_entries.append((rel_path, source_bytes))

        if not py_entries or not any(name == "main.py" for name, _ in py_entries):
            raise RuntimeError("В архиве обновления не найдены корректные модули Python.")

        # Сохраняем текущие настройки и рекорд перед заменой и перезапуском
        if callable(on_before_restart):
            on_before_restart()

        # Резервное копирование старых .py в .backup_update/
        backup_dir = os.path.join(target_dir, ".backup_update")
        os.makedirs(backup_dir, exist_ok=True)
        for fname in os.listdir(target_dir):
            fl = fname.lower()
            if fl.endswith(".py") and fl not in PROTECTED_USER_FILES:
                src_file = os.path.join(target_dir, fname)
                if os.path.isfile(src_file):
                    shutil.copy2(src_file, os.path.join(backup_dir, fname))

        # Атомарная замена .py файлов (строго не трогая voidsling_record.json / voidsling_settings.json)
        for rel_name, data in py_entries:
            if rel_name.lower() in PROTECTED_USER_FILES or rel_name.lower().endswith(".json"):
                continue
            dst_path = os.path.join(target_dir, rel_name)
            tmp_path = os.path.join(target_dir, f".{rel_name}.upd_tmp")
            with open(tmp_path, "wb") as fh:
                fh.write(data)
            os.replace(tmp_path, dst_path)

        # Запускаем обновлённый процесс Python
        main_script = os.path.join(target_dir, "main.py")
        subprocess.Popen([sys.executable, main_script], cwd=target_dir)

    @staticmethod
    def _locate_python_source_root(zf):
        """Находит префикс каталога с main.py внутри архива (поддерживает вложенную папку GitHub zipball)."""
        candidates = []
        for info in zf.infolist():
            if info.is_dir():
                continue
            norm = info.filename.replace("\\", "/")
            if norm == "main.py":
                return ""
            if norm.endswith("/main.py"):
                candidates.append(norm[:-len("main.py")])
        if not candidates:
            return None
        # Предпочитаем самый короткий путь (ближе к корню архива)
        candidates.sort(key=lambda p: (p.count("/"), len(p)))
        return candidates[0]

    # ---------------------------------------------------------------- Сценарий Б: собранный .exe (Windows)
    def _apply_frozen_exe_update(self, downloaded_path, on_before_restart):
        exe_path = os.path.abspath(sys.executable)
        exe_dir = os.path.dirname(exe_path)
        exe_name_low = os.path.basename(exe_path).lower()
        staged_exe = os.path.join(exe_dir, "VoidSling_new.exe")

        if zipfile.is_zipfile(downloaded_path):
            with zipfile.ZipFile(downloaded_path, "r") as zf:
                bad_member = zf.testzip()
                if bad_member is not None:
                    raise RuntimeError(f"Повреждённый файл в архиве обновления: {bad_member}")
                exe_members = [
                    info for info in zf.infolist()
                    if not info.is_dir() and info.filename.lower().endswith(".exe")
                ]
                if not exe_members:
                    raise RuntimeError("В архиве обновления не найден исполняемый файл .exe.")
                exe_members.sort(
                    key=lambda inf: (
                        os.path.basename(inf.filename).lower() != exe_name_low,
                        "voidsling" not in os.path.basename(inf.filename).lower(),
                        -inf.file_size,
                    )
                )
                chosen = exe_members[0]
                with zf.open(chosen, "r") as src_fh, open(staged_exe, "wb") as dst_fh:
                    shutil.copyfileobj(src_fh, dst_fh, length=65536)
        else:
            shutil.copy2(downloaded_path, staged_exe)

        # Проверка размера > 1 МБ (защита от битых HTML-страниц и обрезанных файлов)
        if not os.path.isfile(staged_exe) or os.path.getsize(staged_exe) <= 1024 * 1024:
            try:
                if os.path.exists(staged_exe):
                    os.remove(staged_exe)
            except OSError:
                pass
            raise RuntimeError("Скачанный .exe файл повреждён или меньше 1 МБ. Установка отменена.")

        # Сохраняем текущие настройки и рекорд перед закрытием игры
        if callable(on_before_restart):
            on_before_restart()

        pid = os.getpid()
        backup_exe = exe_path + ".bak"
        bat_path = os.path.join(tempfile.gettempdir(), f"voidsling_apply_update_{pid}.bat")

        bat_script = (
            "@echo off\r\n"
            "setlocal\r\n"
            f"set \"PID={pid}\"\r\n"
            f"set \"CUR_EXE={exe_path}\"\r\n"
            f"set \"NEW_EXE={staged_exe}\"\r\n"
            f"set \"BAK_EXE={backup_exe}\"\r\n"
            "set /a TRIES=0\r\n"
            ":wait_loop\r\n"
            "tasklist /FI \"PID eq %PID%\" 2>NUL | find /I \"%PID%\" >NUL\r\n"
            "if not errorlevel 1 (\r\n"
            "    set /a TRIES+=1\r\n"
            "    if %TRIES% GEQ 30 goto apply_now\r\n"
            "    timeout /t 1 /nobreak >NUL\r\n"
            "    goto wait_loop\r\n"
            ")\r\n"
            ":apply_now\r\n"
            "if exist \"%BAK_EXE%\" del /F /Q \"%BAK_EXE%\" >NUL 2>&1\r\n"
            "if exist \"%CUR_EXE%\" move /Y \"%CUR_EXE%\" \"%BAK_EXE%\" >NUL 2>&1\r\n"
            "move /Y \"%NEW_EXE%\" \"%CUR_EXE%\" >NUL 2>&1\r\n"
            "if errorlevel 1 (\r\n"
            "    if exist \"%BAK_EXE%\" move /Y \"%BAK_EXE%\" \"%CUR_EXE%\" >NUL 2>&1\r\n"
            "    goto cleanup\r\n"
            ")\r\n"
            "start \"\" \"%CUR_EXE%\"\r\n"
            ":cleanup\r\n"
            "del /F /Q \"%~f0\" >NUL 2>&1\r\n"
        )
        with open(bat_path, "w", encoding="cp1251", errors="replace") as fh:
            fh.write(bat_script)

        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(
            ["cmd", "/c", bat_path],
            cwd=exe_dir,
            creationflags=creation_flags,
            close_fds=True,
        )