"""Peripherals: the microphone, speaker, and camera the agent hears, speaks, and sees through.

Each device is its own object, so you can replace one without touching the others:

    Peripherals()                                   # the system default microphone, speaker, and camera
    Peripherals(microphone="USB", camera=1)         # choose local devices by name or number
    Peripherals(camera=RobotCamera())               # your own camera, default microphone and speaker

Your own device needs no base class, only these methods (plain def or async def; "optional" ones may be left out):

    microphone  frames() -> async iterator of 16 kHz, 16-bit, mono PCM (any chunk size); open(), close() optional
                For audio pushed from callbacks or the network, use PushMicrophone and call push(pcm).
    speaker     play(pcm, sample_rate); open(sample_rate), drain(), clear(), close() optional
                drain() waits until the audio has been heard; the agent listens again only after it.
                clear() drops audio not yet heard; called when a reply is interrupted.
    camera      capture() -> Image, JPEG bytes, or None; open(), close() optional

The local devices need pip install "loqux[devices]" (on Linux also apt install libportaudio2).
"""
from __future__ import annotations

import asyncio
import glob
import inspect
import logging
import threading
import time
from collections.abc import AsyncIterator
from typing import Any

from .audio import FRAME_BYTES, FRAME_MS, SAMPLE_RATE, Resampler
from .types import Image

log = logging.getLogger(__name__)

ECHO_TAIL_S = 0.15       # extra wait after playback for room echo to die down
CAMERA_WARMUP_S = 1.0    # frames in the first second after opening are skipped (often black)
DEVICES_HINT = 'pip install "loqux[devices]"'


class _Default:
    def __repr__(self) -> str:
        return "DEFAULT"


DEFAULT: Any = _Default()   # camera not chosen: use the default camera if there is one


class NoCamera(RuntimeError):
    """The default camera could not be opened. The agent continues without vision."""


def _sd():
    try:
        import sounddevice
    except (ImportError, OSError) as e:
        raise RuntimeError(
            f"sounddevice is required: {DEVICES_HINT} (on Linux also: apt install libportaudio2)"
        ) from e
    except Exception as e:   # PortAudioError: installed, but the sound system does not respond
        raise RuntimeError(f"Cannot reach the system's audio service; is it running? ({e})") from e
    return sounddevice


def _cv2():
    try:
        import cv2
    except ImportError as e:
        raise RuntimeError(f"OpenCV is required for the camera: {DEVICES_HINT}") from e
    try:   # OpenCV prints a warning for every camera it cannot open; Loqux reports that itself
        cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
    except AttributeError:
        pass
    return cv2


async def _call(f, *args: Any) -> Any:
    """Call a device method that may be a plain def or an async def."""
    r = f(*args)
    return await r if inspect.isawaitable(r) else r


async def _maybe(obj: Any, method: str, *args: Any) -> None:
    """Call an optional method of a device, if it has one."""
    f = getattr(obj, method, None)
    if f is not None:
        await _call(f, *args)


def _rate(sd, device, kind: str, wanted: int) -> int:
    check = sd.check_input_settings if kind == "input" else sd.check_output_settings
    try:
        check(device=device, samplerate=wanted, channels=1, dtype="int16")
        return wanted
    except Exception:
        return int(sd.query_devices(device, kind)["default_samplerate"])


# --- microphones ------------------------------------------------------------------
class PushMicrophone:
    """A microphone you feed yourself: call push(pcm) whenever audio arrives (16 kHz, 16-bit, mono, any length).

    push() can be called from any thread, such as a network or audio callback. end() ends the audio.
    """

    def __init__(self) -> None:
        self._queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._loop: asyncio.AbstractEventLoop | None = None

    def push(self, pcm: bytes) -> None:
        self._put(pcm)

    def end(self) -> None:
        self._put(None)

    def _put(self, item: bytes | None) -> None:
        loop = self._loop
        if loop is not None and loop.is_running() and not _on_loop(loop):
            loop.call_soon_threadsafe(self._queue.put_nowait, item)
        else:
            self._queue.put_nowait(item)

    async def open(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue()   # start fresh: drop audio, and the end marker, from a previous run

    async def frames(self) -> AsyncIterator[bytes]:
        self._loop = asyncio.get_running_loop()
        while (pcm := await self._queue.get()) is not None:
            yield pcm

    async def close(self) -> None:
        self.end()


def _on_loop(loop: asyncio.AbstractEventLoop) -> bool:
    try:
        return asyncio.get_running_loop() is loop
    except RuntimeError:
        return False


class Microphone(PushMicrophone):
    """A local microphone. device: a name (a partial match is enough) or a number; None = system default.

    If the device does not support 16 kHz (many USB microphones only do 44.1 or 48 kHz), audio is resampled.
    """

    def __init__(self, device: str | int | None = None):
        super().__init__()
        self.device = device
        self._stream = None

    async def open(self) -> None:
        await super().open()
        if self._stream is not None:
            return
        sd = _sd()
        rate = _rate(sd, self.device, "input", SAMPLE_RATE)
        resample = Resampler(rate, SAMPLE_RATE)

        def callback(indata, frames, time, status):   # runs on the audio thread
            self.push(resample(bytes(indata)))

        self._stream = sd.RawInputStream(
            samplerate=rate, blocksize=rate * FRAME_MS // 1000, channels=1,
            dtype="int16", device=self.device, callback=callback,
        )
        self._stream.start()

    async def close(self) -> None:
        if self._stream is not None:
            self._stream.close()
            self._stream = None
        await super().close()


# --- speaker ----------------------------------------------------------------------
class Speaker:
    """A local speaker. device: a name (a partial match is enough) or a number; None = system default."""

    def __init__(self, device: str | int | None = None):
        self.device = device
        self._stream = None
        self._resampler: Resampler | None = None
        self._lock = threading.Lock()   # clear() waits for a write in progress

    async def open(self, sample_rate: int) -> None:
        if self._stream is not None and self._resampler.src == sample_rate:
            return
        sd = _sd()
        if self._stream is not None:
            self._stream.close()
        rate = _rate(sd, self.device, "output", sample_rate)
        self._resampler = Resampler(sample_rate, rate)
        self._stream = sd.RawOutputStream(samplerate=rate, channels=1, dtype="int16", device=self.device)
        self._stream.start()

    async def play(self, pcm: bytes, sample_rate: int) -> None:
        await self.open(sample_rate)   # already open since startup; reopened only if the sample rate differs
        pcm = self._resampler(pcm)
        step = self._resampler.dst * 2 * 40 // 1000   # write 40 ms at a time, so an interrupt is noticed quickly
        for i in range(0, len(pcm), step):
            await asyncio.to_thread(self._write, pcm[i : i + step])

    def _write(self, chunk: bytes) -> None:
        with self._lock:
            if self._stream is not None:
                self._stream.write(chunk)

    async def clear(self) -> None:
        """Stop at once: drop the audio still in the output buffer."""
        await asyncio.to_thread(self._clear)

    def _clear(self) -> None:
        with self._lock:
            if self._stream is not None:
                self._stream.abort()   # discards buffered audio
                self._stream.start()

    async def drain(self) -> None:
        """Wait for the audio still in the output buffer, plus a moment for room echo."""
        if self._stream is not None:
            await asyncio.sleep(float(getattr(self._stream, "latency", 0) or 0) + ECHO_TAIL_S)

    async def close(self) -> None:
        await asyncio.to_thread(self._close)

    def _close(self) -> None:
        with self._lock:
            if self._stream is not None:
                self._stream.close()
                self._stream = None


# --- camera -----------------------------------------------------------------------
class Camera:
    """A local camera. device: a number or a path such as "/dev/video2".

    width: pictures are scaled down to this width before they are sent (about a thousand tokens at 1024).
    """

    def __init__(self, device: str | int = 0, *, width: int = 1024, _optional: bool = False):
        self.device = device
        self.width = width
        self._optional = _optional   # the default camera: if there is none, the agent continues without vision
        self._cap = None
        self._thread: threading.Thread | None = None
        self._frame = None
        self._lock = threading.Lock()
        self._stop = threading.Event()

    async def open(self) -> None:
        if self._cap is not None:
            return
        try:
            cv2 = _cv2()
        except RuntimeError as e:
            if self._optional:
                raise NoCamera(str(e)) from e
            raise
        cap = await asyncio.to_thread(cv2.VideoCapture, self.device)
        if not cap.isOpened():
            cap.release()
            if self._optional:
                raise NoCamera("no camera found")
            raise RuntimeError(f"Cannot open camera {self.device!r}; see Peripherals.list()")
        self._cap = cap
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._read, args=(cap, self._stop), daemon=True)
        self._thread.start()

    def _read(self, cap, stop: threading.Event) -> None:
        """Keep reading frames so the latest one is always ready (and auto exposure has settled).

        This thread also releases the camera: releasing it from elsewhere during a slow read can crash OpenCV.
        """
        warmup_end = time.perf_counter() + CAMERA_WARMUP_S
        while not stop.is_set():
            ok, frame = cap.read()
            if not ok:
                stop.wait(0.05)
            elif time.perf_counter() >= warmup_end:   # the first frames are often black while exposure adjusts
                with self._lock:
                    self._frame = frame
        cap.release()

    async def capture(self) -> Image | None:
        if self._cap is None:
            return None
        for _ in range(int((CAMERA_WARMUP_S + 1) / 0.05)):   # just opened: wait for the first good frame
            with self._lock:
                frame = self._frame
            if frame is not None:
                return await asyncio.to_thread(self._encode, frame)
            await asyncio.sleep(0.05)
        return None

    def _encode(self, frame) -> Image:
        cv2 = _cv2()
        h, w = frame.shape[:2]
        if w > self.width:
            frame = cv2.resize(frame, (self.width, round(h * self.width / w)), interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ok:
            raise RuntimeError("Could not encode the camera picture")
        return Image(buf.tobytes())

    async def close(self) -> None:
        if self._cap is None:
            return
        self._stop.set()
        if self._thread is not None:
            await asyncio.to_thread(self._thread.join, 1)
        self._cap = None
        self._frame = None


def _camera_candidates() -> tuple[list[int], bool]:
    """Camera numbers worth trying, and whether they are guessed.

    On Linux: the /dev/video* devices that exist. Elsewhere there is no list, so 0 to 9 are guessed.
    """
    numbers = [n[len("/dev/video"):] for n in glob.glob("/dev/video*")]
    found = sorted(int(n) for n in numbers if n.isdigit())
    return (found, False) if found else (list(range(10)), True)


# --- all together -----------------------------------------------------------------
def _is_device(value: Any) -> bool:
    return value is not None and not isinstance(value, (str, int))


class Peripherals:
    """The microphone, speaker, and camera.

    microphone / speaker: a device name (a partial match is enough) or number, your own device, or None = system default.
    camera: a number or path such as "/dev/video2", your own camera, or None = no camera.
            Not given = the default camera if there is one.
    picture_width: local camera pictures are scaled down to this width before they are sent.
    Use Peripherals.list() to see the local devices.
    """

    def __init__(
        self,
        microphone: Any = None,
        speaker: Any = None,
        camera: Any = DEFAULT,
        *,
        picture_width: int = 1024,
    ):
        self.microphone = microphone if _is_device(microphone) else Microphone(microphone)
        self.speaker = speaker if _is_device(speaker) else Speaker(speaker)
        if camera is DEFAULT:
            self.camera = Camera(0, width=picture_width, _optional=True)
        elif camera is None or _is_device(camera):
            self.camera = camera
        else:
            self.camera = Camera(camera, width=picture_width)
        self._readers: set[asyncio.Queue] = set()
        self._pump: asyncio.Task | None = None
        self._camera_open = False

    @staticmethod
    def list() -> dict[str, list[dict]]:
        """List local microphones, speakers, and cameras."""
        result: dict[str, list[dict]] = {"microphones": [], "speakers": [], "cameras": []}
        sd = _sd()
        for i, d in enumerate(sd.query_devices()):
            entry = {"index": i, "name": d["name"], "default_samplerate": int(d["default_samplerate"])}
            if d["max_input_channels"] > 0:
                result["microphones"].append(entry)
            if d["max_output_channels"] > 0:
                result["speakers"].append(entry)
        try:
            cv2 = _cv2()
        except RuntimeError:
            return result
        candidates, guessed = _camera_candidates()
        misses = 0
        for i in candidates:
            cap = cv2.VideoCapture(i)
            if cap.isOpened():
                misses = 0
                result["cameras"].append({
                    "index": i,
                    "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                    "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
                })
            else:
                misses += 1
            cap.release()
            if guessed and misses >= 2:   # guessed numbers: stop after two misses, each can take a second on Windows
                break
        return result

    # --- microphone -------------------------------------------------------------
    async def frames(self) -> AsyncIterator[bytes]:
        """Read microphone audio: 20 ms frames, 16 kHz, 16-bit, mono (640 bytes).

        Each call gets its own copy, so VoiceAgent and your own trigger can read at the same time.
        """
        q: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._readers.add(q)
        try:
            await self._start_microphone()
            while (frame := await q.get()) is not None:
                yield frame
        finally:
            self._readers.discard(q)

    async def _start_microphone(self) -> None:
        if self._pump is None or self._pump.done():
            await _maybe(self.microphone, "open")
            self._pump = asyncio.create_task(self._read_microphone())

    async def _read_microphone(self) -> None:
        """Read the microphone once and give every reader its own copy, cut into 20 ms frames."""
        pending = b""
        try:
            async for pcm in self.microphone.frames():
                data = pending + pcm
                end = len(data) - len(data) % FRAME_BYTES
                pending = data[end:]
                for i in range(0, end, FRAME_BYTES):
                    for q in self._readers:
                        q.put_nowait(data[i : i + FRAME_BYTES])
        finally:
            for q in self._readers:
                q.put_nowait(None)

    # --- speaker ----------------------------------------------------------------
    async def play(self, pcm: bytes, sample_rate: int) -> None:
        await _call(self.speaker.play, pcm, sample_rate)

    async def drain(self) -> None:
        await _maybe(self.speaker, "drain")

    async def clear(self) -> None:
        await _maybe(self.speaker, "clear")

    # --- camera -----------------------------------------------------------------
    async def open_camera(self) -> None:
        """Open the camera ahead of time. Raises NoCamera if the default camera is not there."""
        if self.camera is not None and not self._camera_open:
            await _maybe(self.camera, "open")
            self._camera_open = True

    @property
    def has_camera(self) -> bool:
        return self.camera is not None and self._camera_open

    async def capture(self) -> Image | bytes | None:
        return await _call(self.camera.capture) if self.has_camera else None

    # --- lifecycle --------------------------------------------------------------
    async def open(self, output_sample_rate: int) -> None:
        """Called when VoiceAgent starts: start the microphone and open the speaker, so device errors show at startup."""
        await self._start_microphone()
        await _maybe(self.speaker, "open", output_sample_rate)

    async def close(self) -> None:
        """Release all devices. Every frames() reader ends."""
        for device in (self.microphone, self.speaker, self.camera if self._camera_open else None):
            if device is not None:
                try:
                    await _maybe(device, "close")
                except Exception:
                    log.exception("Could not close %s", type(device).__name__)
        self._camera_open = False
        if self._pump is not None:
            self._pump.cancel()
            await asyncio.gather(self._pump, return_exceptions=True)
            self._pump = None
        for q in self._readers:
            q.put_nowait(None)
