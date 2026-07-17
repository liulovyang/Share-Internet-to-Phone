"""
Gnirehtet integration — reverse tethering via ADB tunnel.
Auto-detects OS, locates the binary, manages the gnirehtet process.

Gnirehtet: https://github.com/Genymobile/gnirehtet
"""

import os
import sys
import subprocess
import signal
import logging
import platform
import threading
from typing import Optional, List

logger = logging.getLogger(__name__)

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN_DIR = os.path.join(ROOT_DIR, "src", "gnirehtet")


BINARY_MAP = {
    "Windows": "gnirehtet.exe",
    "Linux":   "gnirehtet",
}


def _find_gnirehtet() -> Optional[str]:
    system = platform.system()
    name = BINARY_MAP.get(system)
    if not name:
        logger.error("Unsupported OS for Gnirehtet: %s", system)
        return None

    local = os.path.join(BIN_DIR, name)
    if os.path.isfile(local):
        return local

    import shutil
    found = shutil.which(name) or shutil.which("gnirehtet")
    if found:
        return found

    logger.error("gnirehtet not found in %s or PATH.", BIN_DIR)
    return None


def _find_adb() -> Optional[str]:
    from src.utils import find_adb_path
    return find_adb_path()


class GnirehtetRunner:
    """Manage the gnirehtet relay process."""

    def __init__(self):
        self._process: Optional[subprocess.Popen] = None
        self._binary: Optional[str] = None
        self._reader: Optional[threading.Thread] = None

    # ------------------------------------------------------------------
    #  Public
    # ------------------------------------------------------------------

    def is_available(self) -> bool:
        return bool(_find_adb() and self._get_binary())

    def start(self) -> bool:
        binary = self._get_binary()
        adb = _find_adb()
        if not binary or not adb:
            logger.error("Gnirehtet or ADB not available.")
            return False

        self.stop()

        # Must run from bin/ so gnirehtet finds gnirehtet.apk alongside it
        cwd = os.path.dirname(binary)

        logger.info("Starting gnirehtet...")
        logger.info("  Binary: %s", binary)
        logger.info("  Cwd:    %s", cwd)

        try:
            self._process = subprocess.Popen(
                [binary, "run"],
                cwd=cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8", errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )

            # Background reader to drain stdout (prevents buffer deadlock)
            self._reader = threading.Thread(target=self._drain, daemon=True)
            self._reader.start()

            # Wait up to 6 s for gnirehtet to boot
            import time
            deadline = time.time() + 6
            while time.time() < deadline:
                time.sleep(0.3)
                if self._process.poll() is not None:
                    break

            if self._process.poll() is not None:
                logger.error("gnirehtet exited too early (code %d).", self._process.returncode)
                self._process = None
                return False

            logger.info("[+] Gnirehtet relay started (PID %d)", self._process.pid)
            return True

        except FileNotFoundError:
            logger.error("Cannot execute: %s", binary)
            return False
        except Exception as e:
            logger.error("Gnirehtet start error: %s", e)
            return False

    def stop(self):
        """Stop gnirehtet — kill PC process + force-stop phone app via ADB."""
        # Kill local process
        if self._process and self._process.poll() is None:
            logger.info("Stopping gnirehtet (PID %d)...", self._process.pid)
            try:
                if sys.platform == "win32":
                    self._process.terminate()
                else:
                    self._process.send_signal(signal.SIGTERM)
                try:
                    self._process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self._process.kill()
                    self._process.wait()
            except Exception as e:
                logger.warning("Error killing gnirehtet process: %s", e)
        self._process = None

        # Force-stop phone-side app via ADB
        adb = _find_adb()
        if adb:
            try:
                subprocess.run(
                    [adb, "shell", "am", "force-stop", "com.genymobile.gnirehtet"],
                    capture_output=True, timeout=10,
                    creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
                )
                logger.info("Gnirehtet phone app stopped.")
            except Exception:
                pass

    def is_running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    # ------------------------------------------------------------------
    #  Internal
    # ------------------------------------------------------------------

    def _get_binary(self) -> Optional[str]:
        if not self._binary:
            self._binary = _find_gnirehtet()
        return self._binary

    def _drain(self):
        """Read gnirehtet stdout in background (prevents buffer deadlock)."""
        if not self._process or not self._process.stdout:
            return
        try:
            for line in self._process.stdout:
                logger.debug("gnirehtet: %s", line.rstrip())
        except Exception:
            pass
