"""Ultra-lightweight Windows WASAPI Loopback background music monitor.

Uses pure Python `ctypes` + Windows Core Audio COM interfaces (zero external
dependencies: no numpy, pyaudio, or comtypes) to capture system audio loopback
at ~25 Hz with strided 6 kHz downsampling (<0.2% CPU).

When paused (e.g. Do Not Disturb / hidden / disabled), the WASAPI stream is
released completely so background overhead drops to 0%.
"""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from ctypes import POINTER, Structure, byref, c_float, c_int32, c_uint16, c_uint32, c_uint64, c_void_p

from miku_desktop.audio.beat_detector import BeatDetector, BeatDetectorConfig

# Windows COM / WASAPI constants
COINIT_MULTITHREADED = 0x0
CLSCTX_ALL = 0x17
E_RENDER = 0
E_CONSOLE = 0
E_MULTIMEDIA = 1
AUDCLNT_SHAREMODE_SHARED = 0
AUDCLNT_STREAMFLAGS_LOOPBACK = 0x00020000
AUDCLNT_BUFFERFLAGS_SILENT = 0x2
AUDCLNT_E_DEVICE_INVALIDATED = -2004287484  # 0x88890004 as signed int32

WAVE_FORMAT_PCM = 1
WAVE_FORMAT_IEEE_FLOAT = 3
WAVE_FORMAT_EXTENSIBLE = 0xFFFE


class GUID(Structure):
    _fields_ = [
        ("Data1", c_uint32),
        ("Data2", c_uint16),
        ("Data3", c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_str(cls, text: str) -> GUID:
        clean = text.strip("{}").replace("-", "")
        d1 = int(clean[0:8], 16)
        d2 = int(clean[8:12], 16)
        d3 = int(clean[12:16], 16)
        d4 = (ctypes.c_ubyte * 8)(*[int(clean[16 + i * 2 : 18 + i * 2], 16) for i in range(8)])
        return cls(d1, d2, d3, d4)

    def to_bytes(self) -> bytes:
        return bytes(ctypes.string_at(byref(self), ctypes.sizeof(self)))


class WAVEFORMATEX(Structure):
    _fields_ = [
        ("wFormatTag", c_uint16),
        ("nChannels", c_uint16),
        ("nSamplesPerSec", c_uint32),
        ("nAvgBytesPerSec", c_uint32),
        ("nBlockAlign", c_uint16),
        ("wBitsPerSample", c_uint16),
        ("cbSize", c_uint16),
    ]


CLSID_MMDeviceEnumerator = GUID.from_str("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
IID_IMMDeviceEnumerator = GUID.from_str("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
IID_IAudioClient = GUID.from_str("{1CB9AD4C-DBFA-4C32-B178-C2F568A703B2}")
IID_IAudioCaptureClient = GUID.from_str("{C8ADBD64-E71E-48A0-A4DE-185C395CD317}")
IID_IAudioEndpointVolume = GUID.from_str("{5CDF2C82-841E-4546-9722-0CF74078229A}")
IID_IAudioMeterInformation = GUID.from_str("{C02216F6-8C67-4B5B-9D00-D008E73E0064}")
KSDATAFORMAT_SUBTYPE_IEEE_FLOAT_BYTES = GUID.from_str("{00000003-0000-0010-8000-00AA00389B71}").to_bytes()
KSDATAFORMAT_SUBTYPE_PCM_BYTES = GUID.from_str("{00000001-0000-0010-8000-00AA00389B71}").to_bytes()


def _com_call(obj_ptr: c_void_p, vtable_idx: int, restype: type, argtypes: list[type], *args: object) -> object:
    """Invoke a method on a COM interface pointer by vtable slot index."""
    vtable_ptr = ctypes.cast(obj_ptr, POINTER(c_void_p))[0]
    func_ptr = ctypes.cast(vtable_ptr, POINTER(c_void_p))[vtable_idx]
    proto = ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)
    return proto(func_ptr)(obj_ptr, *args)


def _com_release(obj_ptr: c_void_p | None) -> None:
    if obj_ptr and obj_ptr.value:
        try:
            _com_call(obj_ptr, 2, c_uint32, [])
        except Exception:
            pass


def _detect_sample_format(wfx_ptr: c_void_p) -> tuple[str, int, int, int]:
    """Return (fmt_kind, channels, sample_rate, block_align) from WAVEFORMATEX*."""
    wfx = ctypes.cast(wfx_ptr, POINTER(WAVEFORMATEX)).contents
    tag = int(wfx.wFormatTag)
    channels = max(1, int(wfx.nChannels))
    sample_rate = max(8000, int(wfx.nSamplesPerSec))
    bits = int(wfx.wBitsPerSample)
    block_align = max(1, int(wfx.nBlockAlign))

    if tag == WAVE_FORMAT_IEEE_FLOAT and bits == 32:
        return "f32", channels, sample_rate, block_align
    if tag == WAVE_FORMAT_PCM and bits == 16:
        return "i16", channels, sample_rate, block_align
    if tag == WAVE_FORMAT_EXTENSIBLE and wfx.cbSize >= 22:
        # SubFormat GUID starts at byte offset 24 in WAVEFORMATEXTENSIBLE
        subformat = ctypes.string_at(wfx_ptr.value + 24, 16)
        if subformat == KSDATAFORMAT_SUBTYPE_IEEE_FLOAT_BYTES and bits == 32:
            return "f32", channels, sample_rate, block_align
        if subformat == KSDATAFORMAT_SUBTYPE_PCM_BYTES and bits == 16:
            return "i16", channels, sample_rate, block_align
    return "unsupported", channels, sample_rate, block_align


def _decode_strided_mono(
    data_ptr: int,
    num_frames: int,
    fmt_kind: str,
    channels: int,
    block_align: int,
    stride: int,
) -> list[float]:
    """Extract strided mono float samples from raw WASAPI buffer with minimal overhead."""
    byte_count = num_frames * block_align
    if byte_count <= 0:
        return []
    raw = ctypes.string_at(data_ptr, byte_count)
    step = channels * stride
    if fmt_kind == "f32":
        mv = memoryview(raw).cast("f")
        if channels >= 2:
            left = mv[0::step]
            right = mv[1::step]
            return [(a + b) * 0.5 for a, b in zip(left, right)]
        return list(mv[0::step])
    if fmt_kind == "i16":
        mv = memoryview(raw).cast("h")
        inv = 1.0 / 32768.0
        if channels >= 2:
            left = mv[0::step]
            right = mv[1::step]
            return [(a + b) * (0.5 * inv) for a, b in zip(left, right)]
        return [s * inv for s in mv[0::step]]
    return []


class WasapiMusicMonitor:
    """Background daemon thread monitoring system audio via WASAPI Loopback."""

    POLL_INTERVAL_SEC = 0.04   # 25 Hz capture polling (very low CPU)
    PAUSED_SLEEP_SEC = 0.15
    RETRY_DELAY_SEC = 1.5
    TARGET_SAMPLE_RATE = 6000   # 6 kHz effective rate via strided slicing (sub-bass, bass, voice up to 3 kHz)
    VOLUME_POLL_TICKS = 10      # query Windows master volume/mute every ~0.4s

    def __init__(self, config: BeatDetectorConfig | None = None, volume_threshold_pct: int | None = None) -> None:
        self._detector = BeatDetector(config=config)
        if volume_threshold_pct is not None:
            self._detector.set_volume_threshold_pct(volume_threshold_pct)
        self._stop_event = threading.Event()
        self._paused: bool = False
        self._is_music_playing: bool = False
        self._thread: threading.Thread | None = None

    @property
    def is_music_playing(self) -> bool:
        return self._is_music_playing and not self._paused

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def set_volume_threshold_pct(self, pct: int) -> None:
        """Update minimum bass volume threshold (0..100%) safely on the fly."""
        self._detector.set_volume_threshold_pct(pct)

    def set_paused(self, paused: bool) -> None:
        """Pause/resume loopback capture (e.g. when Do Not Disturb or hidden is active)."""
        self._paused = bool(paused)
        if self._paused:
            self._is_music_playing = False

    def start(self) -> None:
        if sys.platform != "win32":
            return
        if self.is_running:
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="MikuWasapiMusicMonitor",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._is_music_playing = False
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None

    def _run_loop(self) -> None:
        ole32 = ctypes.windll.ole32
        hr_init = ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
        com_initialized = hr_init in (0, 1)  # S_OK or S_FALSE

        try:
            while not self._stop_event.is_set():
                if self._paused:
                    self._detector.reset()
                    self._is_music_playing = False
                    self._stop_event.wait(self.PAUSED_SLEEP_SEC)
                    continue

                ok = self._capture_session(ole32)
                if not ok and not self._stop_event.is_set():
                    self._detector.reset()
                    self._is_music_playing = False
                    self._stop_event.wait(self.RETRY_DELAY_SEC)
        finally:
            self._is_music_playing = False
            if com_initialized:
                try:
                    ole32.CoUninitialize()
                except Exception:
                    pass

    def _capture_session(self, ole32: ctypes.WinDLL) -> bool:
        """Open default render endpoint in WASAPI loopback mode and stream until paused/stopped/invalidated."""
        p_enum = c_void_p()
        p_device = c_void_p()
        p_client = c_void_p()
        p_capture = c_void_p()
        p_vol = c_void_p()
        p_meter = c_void_p()
        p_wfx = c_void_p()
        started = False

        try:
            hr = ole32.CoCreateInstance(
                byref(CLSID_MMDeviceEnumerator),
                None,
                CLSCTX_ALL,
                byref(IID_IMMDeviceEnumerator),
                byref(p_enum),
            )
            if hr != 0 or not p_enum.value:
                return False

            # IMMDeviceEnumerator::GetDefaultAudioEndpoint (slot 4): prefer eMultimedia (music/browsers)
            hr = _com_call(p_enum, 4, c_int32, [c_uint32, c_uint32, POINTER(c_void_p)], E_RENDER, E_MULTIMEDIA, byref(p_device))
            if hr != 0 or not p_device.value:
                hr = _com_call(p_enum, 4, c_int32, [c_uint32, c_uint32, POINTER(c_void_p)], E_RENDER, E_CONSOLE, byref(p_device))
            if hr != 0 or not p_device.value:
                return False

            # IMMDevice::Activate (slot 3)
            hr = _com_call(
                p_device,
                3,
                c_int32,
                [POINTER(GUID), c_uint32, c_void_p, POINTER(c_void_p)],
                byref(IID_IAudioClient),
                CLSCTX_ALL,
                None,
                byref(p_client),
            )
            if hr != 0 or not p_client.value:
                return False

            # IAudioClient::GetMixFormat (slot 8)
            hr = _com_call(p_client, 8, c_int32, [POINTER(c_void_p)], byref(p_wfx))
            if hr != 0 or not p_wfx.value:
                return False

            fmt_kind, channels, sample_rate, block_align = _detect_sample_format(p_wfx)
            if fmt_kind == "unsupported":
                return False

            # IAudioClient::Initialize (slot 3): 100ms shared loopback buffer
            hns_buffer_duration = 1_000_000
            hr = _com_call(
                p_client,
                3,
                c_int32,
                [c_uint32, c_uint32, c_uint64, c_uint64, c_void_p, c_void_p],
                AUDCLNT_SHAREMODE_SHARED,
                AUDCLNT_STREAMFLAGS_LOOPBACK,
                hns_buffer_duration,
                0,
                p_wfx,
                None,
            )
            if hr != 0:
                return False

            # IAudioClient::GetService (slot 14) -> IAudioCaptureClient
            hr = _com_call(
                p_client,
                14,
                c_int32,
                [POINTER(GUID), POINTER(c_void_p)],
                byref(IID_IAudioCaptureClient),
                byref(p_capture),
            )
            if hr != 0 or not p_capture.value:
                return False

            # Optional IAudioEndpointVolume + pre-volume IAudioMeterInformation on same render device:
            # detects mute state and distinguishes standard pre-volume loopback from rare post-volume APOs
            # without ever falsely amplifying quiet background audio.
            _com_call(
                p_device,
                3,
                c_int32,
                [POINTER(GUID), c_uint32, c_void_p, POINTER(c_void_p)],
                byref(IID_IAudioEndpointVolume),
                CLSCTX_ALL,
                None,
                byref(p_vol),
            )
            _com_call(
                p_device,
                3,
                c_int32,
                [POINTER(GUID), c_uint32, c_void_p, POINTER(c_void_p)],
                byref(IID_IAudioMeterInformation),
                CLSCTX_ALL,
                None,
                byref(p_meter),
            )

            # IAudioClient::Start (slot 10)
            hr = _com_call(p_client, 10, c_int32, [])
            if hr != 0:
                return False
            started = True

            stride = max(1, sample_rate // self.TARGET_SAMPLE_RATE)
            eff_rate = max(1, sample_rate // stride)
            self._detector.reset()

            packet_len = c_uint32(0)
            data_ptr = c_void_p()
            frames_read = c_uint32(0)
            flags = c_uint32(0)
            master_scalar = c_float(1.0)
            master_db = c_float(0.0)
            master_muted = c_int32(0)
            ep_peak_val = c_float(0.0)
            master_vol = 1.0
            master_linear = 1.0
            is_endpoint_muted = False
            pre_vol_votes = 0
            post_vol_votes = 0
            is_post_volume = False
            tick_count = 0

            while not self._stop_event.is_set() and not self._paused:
                self._stop_event.wait(self.POLL_INTERVAL_SEC)
                if self._stop_event.is_set() or self._paused:
                    break

                now = time.monotonic()

                # Refresh Windows master volume / mute every ~0.4s (zero overhead)
                if p_vol.value and (tick_count % self.VOLUME_POLL_TICKS == 0):
                    hr_v = _com_call(p_vol, 9, c_int32, [POINTER(c_float)], byref(master_scalar))
                    if hr_v == 0:
                        master_vol = max(0.0, min(1.0, float(master_scalar.value)))
                    hr_db = _com_call(p_vol, 8, c_int32, [POINTER(c_float)], byref(master_db))
                    if hr_db == 0:
                        db_val = max(-80.0, min(0.0, float(master_db.value)))
                        master_linear = 10.0 ** (db_val / 20.0)
                    else:
                        master_linear = master_vol
                    hr_m = _com_call(p_vol, 15, c_int32, [POINTER(c_int32)], byref(master_muted))
                    if hr_m == 0:
                        is_endpoint_muted = bool(master_muted.value)
                tick_count += 1

                combined_samples: list[float] = []

                while True:
                    # IAudioCaptureClient::GetNextPacketSize (slot 5)
                    hr = _com_call(p_capture, 5, c_int32, [POINTER(c_uint32)], byref(packet_len))
                    if hr == AUDCLNT_E_DEVICE_INVALIDATED or hr < 0:
                        return False
                    if packet_len.value == 0:
                        break

                    # IAudioCaptureClient::GetBuffer (slot 3)
                    hr = _com_call(
                        p_capture,
                        3,
                        c_int32,
                        [POINTER(c_void_p), POINTER(c_uint32), POINTER(c_uint32), c_void_p, c_void_p],
                        byref(data_ptr),
                        byref(frames_read),
                        byref(flags),
                        None,
                        None,
                    )
                    if hr == AUDCLNT_E_DEVICE_INVALIDATED or hr < 0:
                        return False

                    n_frames = int(frames_read.value)
                    is_silent = bool(flags.value & AUDCLNT_BUFFERFLAGS_SILENT)
                    if n_frames > 0 and not is_silent and data_ptr.value:
                        samples = _decode_strided_mono(
                            data_ptr.value, n_frames, fmt_kind, channels, block_align, stride
                        )
                        if samples:
                            combined_samples.extend(samples)

                    # IAudioCaptureClient::ReleaseBuffer (slot 4)
                    _com_call(p_capture, 4, c_int32, [c_uint32], n_frames)

                # Feed ONE combined ~40ms block per poll tick.
                # Standard Windows WASAPI loopback is pre-master-volume (gain=1.0). Only undo
                # master volume attenuation if the pre-volume IAudioMeterInformation peak proves
                # this specific driver/APO scales loopback post-volume.
                if combined_samples and not is_endpoint_muted and master_vol >= 0.005:
                    if p_meter.value and not (pre_vol_votes >= 2 or post_vol_votes >= 8) and master_linear < 0.70:
                        hr_pk = _com_call(p_meter, 3, c_int32, [POINTER(c_float)], byref(ep_peak_val))
                        ep_peak = float(ep_peak_val.value) if hr_pk == 0 else 0.0
                        if ep_peak >= 0.08:
                            block_peak = max(abs(x) for x in combined_samples)
                            if block_peak > 1e-6:
                                ratio = block_peak / ep_peak
                                if ratio >= 0.35:
                                    pre_vol_votes += 1
                                    post_vol_votes = max(0, post_vol_votes - 1)
                                    if pre_vol_votes >= 2:
                                        is_post_volume = False
                                elif ratio <= master_linear * 1.65 and ratio < 0.30:
                                    post_vol_votes += 1
                                    if post_vol_votes >= 8 and pre_vol_votes == 0:
                                        is_post_volume = True
                    if is_post_volume and master_linear < 0.98:
                        norm_gain = min(25.0, 1.0 / max(0.04, master_linear))
                        combined_samples = [x * norm_gain for x in combined_samples]
                    self._is_music_playing = self._detector.feed_pcm_mono(combined_samples, eff_rate, now)
                else:
                    self._is_music_playing = self._detector.feed_silence(now)

            return True
        except Exception:
            return False
        finally:
            if started and p_client.value:
                try:
                    _com_call(p_client, 11, c_int32, [])  # IAudioClient::Stop
                except Exception:
                    pass
            if p_wfx.value:
                try:
                    ole32.CoTaskMemFree(p_wfx)
                except Exception:
                    pass
            _com_release(p_meter)
            _com_release(p_vol)
            _com_release(p_capture)
            _com_release(p_client)
            _com_release(p_device)
            _com_release(p_enum)
