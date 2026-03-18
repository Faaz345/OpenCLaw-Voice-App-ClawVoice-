from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable

import pyaudio


class MicrophoneLevelMonitor:
    def __init__(
        self,
        sample_rate: int,
        channels: int,
        input_device_index: int | None,
        on_level: Callable[[float], None],
    ) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self.input_device_index = input_device_index
        self.on_level = on_level
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name='mic-level-monitor', daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def _run(self) -> None:
        pa = pyaudio.PyAudio()
        stream = None
        try:
            stream = pa.open(
                format=pyaudio.paInt16,
                channels=self.channels,
                rate=self.sample_rate,
                input=True,
                input_device_index=self.input_device_index,
                frames_per_buffer=512,
            )
            while not self._stop_event.is_set():
                data = stream.read(512, exception_on_overflow=False)
                if not data:
                    continue
                count = len(data) // 2
                if count <= 0:
                    continue
                # Little-endian signed int16 samples.
                samples = memoryview(data).cast('h')
                mean_sq = 0.0
                for s in samples:
                    mean_sq += float(s) * float(s)
                mean_sq /= float(count)
                rms = math.sqrt(mean_sq)
                normalized = min(1.0, rms / 8000.0)
                self.on_level(normalized)
                time.sleep(0.03)
        except Exception:
            # Keep silent on monitor failures; voice flow must continue.
            pass
        finally:
            if stream is not None:
                try:
                    stream.stop_stream()
                    stream.close()
                except Exception:
                    pass
            pa.terminate()
