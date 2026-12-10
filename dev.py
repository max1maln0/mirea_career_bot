"""Run the isolated local Mini App and demo API together."""
import argparse
import asyncio
import shutil
from pathlib import Path

from aiohttp import web

from mirea_career.api.server import app_for
from mirea_career.consultations.repository import ConsultationRepository

ROOT = Path(__file__).resolve().parent
APP = ROOT / "miniapp"


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--staff", action="store_true", help="Use the local staff account instead of a student")
    args = parser.parse_args()
    node = shutil.which("node")
    next_cli = APP / "node_modules/next/dist/bin/next"
    if not node or not next_cli.exists():
        raise SystemExit("Установите Node.js и выполните npm.cmd ci в папке miniapp.")
    app = app_for(ConsultationRepository(ROOT / "data/demo.sqlite3"), "", set(), demo=True, demo_staff=args.staff)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, "127.0.0.1", 8011).start()
        frontend = await asyncio.create_subprocess_exec(
            node, next_cli, "dev", "--hostname", "127.0.0.1", "--port", "3210", cwd=APP,
        )
        try:
            return await frontend.wait()
        finally:
            if frontend.returncode is None:
                frontend.terminate()
                await frontend.wait()
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except KeyboardInterrupt:
        pass
    except OSError as exc:
        if getattr(exc, "winerror", None) == 10048 or exc.errno == 10048:
            raise SystemExit("Порт 8011 занят. Остановите предыдущий запуск через Ctrl+C.") from None
        raise SystemExit(f"Не удалось запустить приложение. {exc}") from None
