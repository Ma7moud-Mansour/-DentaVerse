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
# Text arrives on standard input, never on the command line, so it cannot inject PowerShell.
SCRIPT = ("[Console]::InputEncoding = [Text.Encoding]::UTF8; Add-Type -AssemblyName System.Speech; "
          "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          "$v = $s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'en-*' } | "
          "Select-Object -First 1; if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }; "
          "$s.Rate = 0; $s.Speak([Console]::In.ReadToEnd())")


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

    @property
    def available(self) -> bool:
        return self.shell is not None

    async def _spawn(self):
        return await asyncio.create_subprocess_exec(
            self.shell, "-NoProfile", "-NonInteractive", "-Command", SCRIPT,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    async def warm(self):
        if self.shell and (self.spare is None or self.spare.returncode is not None):
            try:
                self.spare = await self._spawn()
            except OSError as exc:
                log.warning("Speech could not start: %s", type(exc).__name__)
                self.spare = None

    async def say(self, text) -> bool:
        """Stop anything still speaking, then start reading `text`. Returns False when unavailable."""
        text = clean_text(text)
        await self.stop()
        if not text or not self.shell:
            return False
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
