import shutil
import subprocess
import asyncio
import platform
from typing import AsyncIterator, Optional

IS_WINDOWS = platform.system() == 'Windows'


def _which(cmd: str) -> Optional[str]:
    return shutil.which(cmd)


def detect_available_clis() -> dict:
    result = {}

    claude_path = _which("claude")
    if claude_path:
        try:
            out = subprocess.run(
                "claude --version" if IS_WINDOWS else ["claude", "--version"],
                capture_output=True, text=True, timeout=5,
                shell=IS_WINDOWS,
            )
            result["claude"] = {
                "available": out.returncode == 0,
                "path": claude_path,
                "version": out.stdout.strip(),
            }
        except Exception:
            result["claude"] = {"available": False, "path": claude_path}

    codex_path = _which("codex")
    if codex_path:
        try:
            out = subprocess.run(
                "codex --version" if IS_WINDOWS else ["codex", "--version"],
                capture_output=True, text=True, timeout=5,
                shell=IS_WINDOWS,
            )
            result["codex"] = {
                "available": out.returncode == 0,
                "path": codex_path,
                "version": out.stdout.strip(),
            }
        except Exception:
            result["codex"] = {"available": False, "path": codex_path}

    return result


async def stream_via_claude_cli(prompt: str) -> AsyncIterator[str]:
    if IS_WINDOWS:
        proc = await asyncio.create_subprocess_shell(
            "claude -p",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    else:
        proc = await asyncio.create_subprocess_exec(
            "claude", "-p",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

    proc.stdin.write(prompt.encode())
    await proc.stdin.drain()
    proc.stdin.close()

    while True:
        chunk = await proc.stdout.read(256)
        if not chunk:
            break
        yield chunk.decode(errors="replace")

    await proc.wait()
    if proc.returncode not in (0, None):
        stderr = await proc.stderr.read()
        raise RuntimeError(f"claude CLI exited {proc.returncode}: {stderr.decode()[:200]}")


async def stream_via_codex_cli(prompt: str) -> AsyncIterator[str]:
    if IS_WINDOWS:
        proc = await asyncio.create_subprocess_shell(
            "codex --stdin",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    else:
        proc = await asyncio.create_subprocess_exec(
            "codex", "--stdin",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )

    proc.stdin.write(prompt.encode())
    await proc.stdin.drain()
    proc.stdin.close()

    while True:
        chunk = await proc.stdout.read(256)
        if not chunk:
            break
        yield chunk.decode(errors="replace")

    await proc.wait()
    if proc.returncode not in (0, None):
        stderr = await proc.stderr.read()
        raise RuntimeError(f"codex CLI exited {proc.returncode}: {stderr.decode()[:200]}")
