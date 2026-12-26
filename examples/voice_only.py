"""Voice-only conversation from a config file: python examples/voice_only.py config.yaml

Trigger: press Enter to start talking; the utterance is sent when you finish.
"""
import sys
import threading

from loqux import Peripherals, VoiceAgent

agent = VoiceAgent.from_config(sys.argv[1] if len(sys.argv) > 1 else "config.yaml",
                               peripherals=Peripherals())


@agent.on_transcript
def heard(text: str, is_final: bool):
    if is_final:
        print("You:", text)


@agent.on_text
def said(text: str):
    print(text, end="", flush=True)


def keyboard():
    for _ in sys.stdin:         # each Enter starts listening (open() is safe to call from another thread)
        agent.open()


threading.Thread(target=keyboard, daemon=True).start()
agent.run()
