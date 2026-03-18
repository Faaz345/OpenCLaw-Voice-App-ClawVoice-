from __future__ import annotations

import logging
import math
import threading
import time
from typing import Callable

from pvrecorder import PvRecorder


logger = logging.getLogger(__name__)


class WakeWordListener:
    def __init__(
        self,
        access_key: str,
        keyword_path: str,
        on_wake_word: Callable[[], None],
        on_audio_level: Callable[[float], None] | None = None,
        device_index: int = -1,
    ) -> None:
        self._access_key = access_key
        self._keyword_path = keyword_path
        self._on_wake_word = on_wake_word
        self._on_audio_level = on_audio_level
        self._device_index = device_index

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name='wake-word-listener', daemon=True)
        self._thread.start()
        logger.info('Wake word listener started')

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=3)
        logger.info('Wake word listener stopped')

    def _run(self) -> None:
        while not self._stop_event.is_set():
            porcupine = None
            recorder = None

            try:
                import pvporcupine

                porcupine = pvporcupine.create(
                    access_key=self._access_key,
                    keyword_paths=[self._keyword_path],
                )
                recorder = PvRecorder(frame_length=porcupine.frame_length, device_index=self._device_index)
                recorder.start()
                logger.info('Porcupine initialized with keyword file: %s', self._keyword_path)

                while not self._stop_event.is_set():
                    pcm = recorder.read()
                    if self._on_audio_level is not None and pcm:
                        rms = math.sqrt(sum(sample * sample for sample in pcm) / len(pcm))
                        normalized = min(1.0, rms / 8000.0)
                        try:
                            self._on_audio_level(normalized)
                        except Exception:
                            logger.exception('Audio level callback failed')
                    keyword_index = porcupine.process(pcm)

                    if keyword_index >= 0:
                        logger.info('Wake word detected')
                        try:
                            self._on_wake_word()
                        except Exception:
                            logger.exception('Wake word handler failed')
                        time.sleep(0.25)
            except Exception:
                logger.exception('Wake word listener crashed; restarting in 2 seconds')
                time.sleep(2)
            finally:
                if recorder is not None:
                    recorder.stop()
                    recorder.delete()
                if porcupine is not None:
                    porcupine.delete()
