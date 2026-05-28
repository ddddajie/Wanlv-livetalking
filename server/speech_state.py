import copy
import threading
import time
import uuid
from typing import Any, Dict


def _is_cjk(char: str) -> bool:
    code = ord(char)
    return (
        0x4E00 <= code <= 0x9FFF
        or 0x3400 <= code <= 0x4DBF
        or 0xF900 <= code <= 0xFAFF
    )


class SessionSpeechState:
    FINISHED_HOLD_SECONDS = 1.5

    def __init__(self, sessionid: int, chunk_duration: float = 0.02):
        self.sessionid = sessionid
        self.chunk_duration = max(chunk_duration, 0.001)
        self._lock = threading.RLock()
        self._finished_deadline = None
        self._cancelled_utterance_id = None
        self._active_runtime: Dict[str, Any] = {}
        self._state = self._build_idle_state()

    def begin_utterance(self, full_text: str, datainfo: Dict[str, Any] | None = None) -> Dict[str, Any]:
        payload = copy.deepcopy(datainfo) if datainfo else {}
        utterance_id = uuid.uuid4().hex
        now = time.time()
        full_text = full_text or ""

        with self._lock:
            self._state = {
                "sessionid": self.sessionid,
                "utterance_id": utterance_id,
                "status": "queued",
                "is_speaking": False,
                "full_text": full_text,
                "visible_text": "",
                "char_index": 0,
                "started_at": None,
                "ended_at": None,
                "updated_at": now,
            }
            self._finished_deadline = None
            self._cancelled_utterance_id = None
            self._active_runtime = {
                "utterance_id": utterance_id,
                "played_chunks": 0,
                "chars_per_chunk": self._estimate_chars_per_chunk(full_text),
            }

        payload["_speech_meta"] = {
            "utterance_id": utterance_id,
            "full_text": full_text,
        }
        return payload

    def handle_playback_event(self, eventpoint: Dict[str, Any] | None):
        if not eventpoint:
            return

        meta = eventpoint.get("_speech_meta") or {}
        utterance_id = meta.get("utterance_id")
        if not utterance_id:
            return

        now = time.time()
        with self._lock:
            self._expire_finished_locked(now)
            if utterance_id != self._state.get("utterance_id"):
                return
            if utterance_id == self._cancelled_utterance_id:
                return

            status = eventpoint.get("status")
            if status == "start" or self._state["status"] == "queued":
                self._mark_speaking_locked(now)

            if self._state["status"] == "speaking":
                self._active_runtime["played_chunks"] += 1
                next_index = int(
                    self._active_runtime["played_chunks"] * self._active_runtime["chars_per_chunk"]
                )
                if self._state["full_text"] and next_index <= 0:
                    next_index = 1
                self._apply_char_index_locked(next_index, now)

            if status == "end":
                self._finish_locked(now, reveal_full_text=True)

    def interrupt(self):
        now = time.time()
        with self._lock:
            self._expire_finished_locked(now)
            utterance_id = self._state.get("utterance_id")
            if utterance_id:
                self._cancelled_utterance_id = utterance_id

            if self._state["status"] == "idle":
                return

            if self._state["status"] == "queued" and not self._state["visible_text"]:
                self._state = self._build_idle_state(now)
                self._active_runtime = {}
                self._finished_deadline = None
                return

            self._finish_locked(now, reveal_full_text=False)

    def snapshot(self) -> Dict[str, Any]:
        now = time.time()
        with self._lock:
            self._expire_finished_locked(now)
            return copy.deepcopy(self._state)

    def _estimate_chars_per_chunk(self, full_text: str) -> float:
        visible_chars = [char for char in full_text if not char.isspace()]
        if not visible_chars:
            return 0.1

        cjk_count = sum(1 for char in visible_chars if _is_cjk(char))
        cjk_ratio = cjk_count / len(visible_chars)
        chars_per_second = 8.0 if cjk_ratio >= 0.3 else 14.0
        return max(chars_per_second * self.chunk_duration, 0.05)

    def _mark_speaking_locked(self, now: float):
        if self._state["status"] == "speaking":
            return
        self._state["status"] = "speaking"
        self._state["is_speaking"] = True
        if self._state["started_at"] is None:
            self._state["started_at"] = now
        self._state["ended_at"] = None
        self._state["updated_at"] = now

    def _apply_char_index_locked(self, char_index: int, now: float):
        full_text = self._state["full_text"]
        char_index = max(self._state["char_index"], min(len(full_text), char_index))
        self._state["char_index"] = char_index
        self._state["visible_text"] = full_text[:char_index]
        self._state["updated_at"] = now

    def _finish_locked(self, now: float, reveal_full_text: bool):
        if reveal_full_text:
            full_len = len(self._state["full_text"])
            self._state["char_index"] = full_len
            self._state["visible_text"] = self._state["full_text"]

        self._state["status"] = "finished"
        self._state["is_speaking"] = False
        self._state["ended_at"] = now
        self._state["updated_at"] = now
        self._finished_deadline = now + self.FINISHED_HOLD_SECONDS

    def _expire_finished_locked(self, now: float):
        if self._state["status"] == "finished" and self._finished_deadline and now >= self._finished_deadline:
            self._state = self._build_idle_state(now)
            self._active_runtime = {}
            self._finished_deadline = None
            self._cancelled_utterance_id = None

    def _build_idle_state(self, now: float | None = None) -> Dict[str, Any]:
        now = now or time.time()
        return {
            "sessionid": self.sessionid,
            "utterance_id": None,
            "status": "idle",
            "is_speaking": False,
            "full_text": "",
            "visible_text": "",
            "char_index": 0,
            "started_at": None,
            "ended_at": None,
            "updated_at": now,
        }
