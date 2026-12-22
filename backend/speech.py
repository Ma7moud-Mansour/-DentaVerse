"""Speak narration through the laptop's own voices, independent of the browser.

Browsers differ: some embedded or privacy-hardened browsers expose no speech voices at all,
so read-aloud stayed silent. The coordinator runs on the laptop, so it speaks directly with
the Windows speech engine (System.Speech / SAPI) and the sound always comes out of its speakers.
"""
import asyncio
import logging
import re
import shutil
import subprocess
import sys

log = logging.getLogger("dentaverse.speech")
MAX_CHARS = 700
VOICE_PROBE_SCRIPT = (
    "Add-Type -AssemblyName System.Speech; "
    "(New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices() | "
    "Where-Object { $_.Enabled } | "
    "ForEach-Object { $_.VoiceInfo.Culture.TwoLetterISOLanguageName.ToLowerInvariant() }"
)


def script_for(lang: str = "en") -> str:
    """PowerShell script that reads UTF-8 text from stdin using a matching SAPI voice."""
    prefix = "ar-*" if lang == "ar" else "en-*"
    return (
        "[Console]::InputEncoding = [Text.Encoding]::UTF8; Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$v = $s.GetInstalledVoices() | Where-Object {{ $_.Enabled -and $_.VoiceInfo.Culture.Name -like '{prefix}' }} | "
        "Select-Object -First 1; if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }; "
        "$s.Rate = 0; $s.Speak([Console]::In.ReadToEnd())"
    )


# Text arrives on standard input, never on the command line, so it cannot inject PowerShell.
SCRIPT = script_for("en")


def clean_text(text) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]+", " ", str(text or ""))
    return re.sub(r"\s+", " ", text).strip()[:MAX_CHARS]


class Speaker:
    """One warm voice process waits with the speech engine loaded, so reading starts at once.

    Each utterance uses that process and a new one warms up behind it. Stopping kills the
    speaking process; its exit marks the end of the narration.
    """

    def __init__(self):
        self.shell = shutil.which("powershell") if sys.platform == "win32" else None
        self.process: asyncio.subprocess.Process | None = None
        self.spare: asyncio.subprocess.Process | None = None
        self._installed_langs: set[str] | None = None

    @property
    def available(self) -> bool:
        return self.shell is not None

    async def _spawn(self, lang: str = "en"):
        return await asyncio.create_subprocess_exec(
            self.shell, "-NoProfile", "-NonInteractive", "-Command", script_for(lang),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    async def _has_voice(self, lang: str) -> bool:
        if not self.shell:
            return False
        if lang != "ar":
            return True
        if self._installed_langs is None:
            try:
                proc = await asyncio.create_subprocess_exec(
                    self.shell, "-NoProfile", "-NonInteractive", "-Command", VOICE_PROBE_SCRIPT,
                    stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                out, _ = await asyncio.wait_for(proc.communicate(), timeout=5)
                self._installed_langs = {line.strip().lower() for line in out.decode("utf-8", "ignore").splitlines() if line.strip()}
            except (OSError, asyncio.TimeoutError):
                self._installed_langs = set()
        return "ar" in self._installed_langs

    async def warm(self):
        if self.shell and (self.spare is None or self.spare.returncode is not None):
            try:
                self.spare = await self._spawn("en")
            except OSError as exc:
                log.warning("Speech could not start: %s", type(exc).__name__)
                self.spare = None

    async def say(self, text, lang: str = "en") -> bool:
        """Stop anything still speaking, then start reading `text` in `lang`. Returns False when unavailable."""
        text = clean_text(text)
        lang = "ar" if lang == "ar" else "en"
        await self.stop()
        if not text or not self.shell:
            return False
        if lang == "ar":
            if not await self._has_voice("ar"):
                return False
            try:
                process = await self._spawn("ar")
            except OSError as exc:
                log.warning("Speech could not start: %s", type(exc).__name__)
                return False
        else:
            await self.warm()
            process, self.spare = self.spare, None
            if process is None:
                return False
        try:
            process.stdin.write(text.encode("utf-8"))
            await process.stdin.drain()
            process.stdin.close()
        except (OSError, ConnectionError) as exc:
            log.warning("Speech could not start: %s", type(exc).__name__)
            await self._kill(process)
            return False
        self.process = process
        if lang == "en":
            await self.warm()
        return True

    async def stop(self):
        process, self.process = self.process, None
        await self._kill(process)

    async def close(self):
        await self.stop()
        spare, self.spare = self.spare, None
        await self._kill(spare)

    @staticmethod
    async def _kill(process):
        if process is None or process.returncode is not None:
            return
        try:
            process.kill()
        except ProcessLookupError:
            return
        try:
            await asyncio.wait_for(process.wait(), 2)
        except asyncio.TimeoutError:
            pass
