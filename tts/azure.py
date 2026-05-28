import os
import numpy as np
import azure.cognitiveservices.speech as speechsdk

from utils.logger import logger
from .base_tts import BaseTTS, State
from registry import register


@register("tts", "azuretts")
class AzureTTS(BaseTTS):
    CHUNK_SIZE = 640  # 16kHz, 20ms, 16-bit mono PCM size

    def __init__(self, opt, parent):
        super().__init__(opt, parent)
        self.audio_buffer = b""
        self._first_chunk = True
        self._current_text = ""
        self._current_textevent = {}

        voicename = self.opt.REF_FILE
        speech_key = os.getenv("AZURE_SPEECH_KEY")
        tts_region = os.getenv("AZURE_TTS_REGION")
        speech_endpoint = f"wss://{tts_region}.tts.speech.microsoft.com/cognitiveservices/websocket/v2"
        self.speech_config = speechsdk.SpeechConfig(subscription=speech_key, endpoint=speech_endpoint)
        self.speech_config.speech_synthesis_voice_name = voicename
        self.speech_config.set_speech_synthesis_output_format(
            speechsdk.SpeechSynthesisOutputFormat.Raw16Khz16BitMonoPcm
        )

        self.speech_synthesizer = speechsdk.SpeechSynthesizer(
            speech_config=self.speech_config,
            audio_config=None,
        )
        self.speech_synthesizer.synthesizing.connect(self._on_synthesizing)

    def txt_to_audio(self, msg: tuple[str, dict]):
        msg_text, textevent = msg
        ref_file = textevent.get("tts", {}).get("ref_file", self.opt.REF_FILE)
        self.speech_config.speech_synthesis_voice_name = ref_file
        self.audio_buffer = b""
        self._first_chunk = True
        self._current_text = msg_text
        self._current_textevent = textevent

        result = self.speech_synthesizer.speak_text(msg_text)

        fb_latency = int(
            result.properties.get_property(
                speechsdk.PropertyId.SpeechServiceResponse_SynthesisFirstByteLatencyMs
            )
        )
        fin_latency = int(
            result.properties.get_property(
                speechsdk.PropertyId.SpeechServiceResponse_SynthesisFinishLatencyMs
            )
        )
        logger.info(
            "azure闊抽鐢熸垚鐩稿叧锛氶瀛楄妭寤惰繜: %s ms, 瀹屾垚寤惰繜: %s ms, result_id: %s",
            fb_latency,
            fin_latency,
            result.result_id,
        )

        self._flush_audio_buffer(final=True)
        if self.state == State.RUNNING:
            eventpoint = {"status": "end", "text": self._current_text}
            eventpoint.update(**self._current_textevent)
            self.parent.put_audio_frame(np.zeros(self.chunk, np.float32), eventpoint)

    def _on_synthesizing(self, evt: speechsdk.SpeechSynthesisEventArgs):
        if evt.result.reason == speechsdk.ResultReason.SynthesizingAudioCompleted:
            logger.info("SynthesizingAudioCompleted")
        elif evt.result.reason == speechsdk.ResultReason.Canceled:
            cancellation_details = evt.result.cancellation_details
            logger.info(f"Speech synthesis canceled: {cancellation_details.reason}")
            if cancellation_details.reason == speechsdk.CancellationReason.Error:
                if cancellation_details.error_details:
                    logger.info(f"Error details: {cancellation_details.error_details}")

        if self.state != State.RUNNING:
            self.audio_buffer = b""
            return

        self.audio_buffer += evt.result.audio_data
        self._flush_audio_buffer(final=False)

    def _flush_audio_buffer(self, final: bool):
        while len(self.audio_buffer) >= self.CHUNK_SIZE:
            chunk = self.audio_buffer[:self.CHUNK_SIZE]
            self.audio_buffer = self.audio_buffer[self.CHUNK_SIZE:]
            self._push_chunk(chunk)

        if final and self.audio_buffer and self.state == State.RUNNING:
            chunk = self.audio_buffer.ljust(self.CHUNK_SIZE, b"\x00")
            self.audio_buffer = b""
            self._push_chunk(chunk)

    def _push_chunk(self, chunk: bytes):
        frame = np.frombuffer(chunk, dtype=np.int16).astype(np.float32) / 32767.0
        eventpoint = {}
        if self._first_chunk:
            eventpoint = {"status": "start", "text": self._current_text}
            self._first_chunk = False
        eventpoint.update(**self._current_textevent)
        self.parent.put_audio_frame(frame, eventpoint)
