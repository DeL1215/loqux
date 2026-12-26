"""Command line:
  loqux setup              enter API keys and pick a voice step by step (saved to .env)
  loqux setup --check      check whether the current settings work
  loqux chat [config.yaml] chat by typing, to test the LLM and commands; no audio devices needed
  loqux run  [config.yaml] voice conversation (needs a microphone and speaker; uses the camera if there is one)
  loqux devices            list microphones, speakers, and cameras

Without a config file, defaults and the keys in .env are used.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import threading
from pathlib import Path

from .agent import VoiceAgent
from .banner import show_banner
from .config import ConfigError
from .errors import ServiceError
from .peripherals import Peripherals


class _Transcript:
    """Prints the conversation: what the user said and the agent's reply as it streams."""

    def __init__(self, agent: VoiceAgent):
        self.replying = False

        @agent.on_text
        def text(t: str) -> None:
            if not self.replying:
                self.replying = True
                print("Assistant: ", end="", flush=True)
            print(t, end="", flush=True)

        @agent.on_command
        def command(cmd) -> None:
            self.end_reply()
            print(f"  -> command: {cmd.raw}")

        @agent.on_mcp
        def mcp(call) -> None:
            self.end_reply()
            print(f"  -> MCP: {call.server}.{call.tool}")

        @agent.on_metrics
        def metrics(m) -> None:   # called once at the end of each turn
            self.end_reply()

    def end_reply(self) -> None:
        if self.replying:
            print()
            self.replying = False


async def _chat(agent: VoiceAgent) -> None:
    agent.peripherals = None   # text only: no microphone, speaker, or camera
    view = _Transcript(agent)
    print("Type a message and press Enter. Ctrl+C to quit.\n")
    async with agent:          # starts the agent and opens connections up front
        while True:
            try:
                text = await asyncio.to_thread(input, "You: ")
            except EOFError:
                return
            if not text.strip():
                continue
            try:
                await agent.respond(text, speak=False)
            except Exception:  # already shown by the log
                pass
            view.end_reply()
            print()


def _device(value: str | None) -> str | int | None:
    """A device given on the command line: a number is an index, anything else a name or path."""
    if value is None:
        return None
    return int(value) if value.isdigit() else value


def _peripherals(args: argparse.Namespace) -> Peripherals:
    camera: dict = {}
    if args.camera is not None:
        camera["camera"] = None if args.camera.lower() == "none" else _device(args.camera)
    return Peripherals(microphone=_device(args.microphone), speaker=_device(args.speaker), **camera)


def _devices() -> None:
    found = Peripherals.list()
    for kind in ("microphones", "speakers", "cameras"):
        print(f"{kind.capitalize()}:")
        if not found[kind]:
            print("  (none found)")
        for d in found[kind]:
            detail = d["name"] if "name" in d else f'{d["width"]}x{d["height"]}'
            print(f'  {d["index"]:>3}  {detail}')
        print()
    print("Choose one by number or by part of its name, for example: loqux run --microphone USB --camera 1")


def _on_enter(agent: VoiceAgent) -> str:
    """Enter during `loqux run`: stop the answer if there is one, otherwise pause or resume listening."""
    if agent.speaking:
        agent.interrupt()
        return "Stopped. Listening..." if agent.is_open else "Stopped. Press Enter to resume listening."
    if agent.is_open:
        agent.close()
        return "Paused. Press Enter to resume."
    agent.open(keep_open=True)
    return "Listening..."


async def _run(agent: VoiceAgent) -> None:
    """Voice conversation. Listens continuously; Enter stops an answer, or pauses and resumes listening."""
    if agent.peripherals is None:
        agent.peripherals = Peripherals()
    view = _Transcript(agent)

    @agent.on_transcript
    def heard(text: str, is_final: bool) -> None:
        if is_final and text.strip():
            view.end_reply()
            print(f"You: {text}")

    def keyboard() -> None:   # reads the keyboard on another thread; open(), close() and interrupt() are thread-safe
        for _ in sys.stdin:
            print(_on_enter(agent))

    agent.open(keep_open=True)
    print("Listening. Just start talking. Ctrl+C to quit.")
    print("Press Enter to stop an answer, or to pause and resume listening.\n")
    threading.Thread(target=keyboard, daemon=True).start()
    await agent.run_async()


def _load_agent(config: str | None) -> VoiceAgent:
    if config:
        return VoiceAgent.from_config(config)
    if Path("config.yaml").is_file():
        return VoiceAgent.from_config("config.yaml")
    return VoiceAgent()


def _setup_logging(verbose: bool) -> None:
    if verbose:
        # Only Loqux's own logs go to DEBUG. Library loggers (websockets, httpx, anthropic) stay at WARNING:
        # at DEBUG they flood the terminal and print request headers, including API keys.
        logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        logging.getLogger("loqux").setLevel(logging.DEBUG)
        return
    # Default: only loqux's own messages, without timestamps
    logging.basicConfig(level=logging.WARNING, format="[%(levelname)s] %(message)s")
    logging.getLogger("loqux").setLevel(logging.INFO)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="loqux", description="The fast way to build voice agents")
    p.add_argument("-v", "--verbose", action="store_true", help="show detailed logs, including latency")
    sub = p.add_subparsers(dest="command", required=True)
    for name, help_text in (("run", "voice conversation"), ("chat", "chat by typing")):
        sp = sub.add_parser(name, help=help_text)
        sp.add_argument("config", nargs="?", help="config file (optional; defaults to ./config.yaml if present)")
        if name == "run":
            sp.add_argument("--microphone", help="microphone number or part of its name (default: system default)")
            sp.add_argument("--speaker", help="speaker number or part of its name (default: system default)")
            sp.add_argument("--camera", help='camera number or path, or "none" for no camera (default: the default camera)')
    sub.add_parser("devices", help="list microphones, speakers, and cameras")
    sp = sub.add_parser("setup", help="set up API keys and the voice")
    sp.add_argument("--env", default=".env", help="the .env file to write (default: ./.env)")
    sp.add_argument("--check", action="store_true", help="only check the current settings; change nothing")
    args = p.parse_args(argv)
    _setup_logging(args.verbose)

    if args.command == "setup":
        from .setup import run_check, run_setup
        try:
            if args.check:
                sys.exit(0 if run_check(Path(args.env)) else 1)
            run_setup(Path(args.env))
        except (KeyboardInterrupt, EOFError):
            sys.exit("\nCancelled. Nothing was saved.")
        return

    if args.command == "devices":
        try:
            _devices()
        except RuntimeError as e:
            sys.exit(str(e))
        return

    try:
        agent = _load_agent(args.config)
    except ConfigError as e:
        sys.exit(f"Configuration error: {e}")
    if args.command == "run":
        agent.peripherals = _peripherals(args)
    show_banner(sys.stdout)
    try:
        asyncio.run(_run(agent) if args.command == "run" else _chat(agent))
    except KeyboardInterrupt:
        pass
    except ConfigError as e:
        sys.exit(f"Configuration error: {e}\nRun loqux setup --check to check your settings.")
    except (ServiceError, RuntimeError) as e:
        sys.exit(f"Could not start: {e}")


if __name__ == "__main__":
    main()
