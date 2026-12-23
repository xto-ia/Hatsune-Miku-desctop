"""Ultra-lightweight event-driven Windows WASAPI Loopback background music monitor.

Uses pure Python `ctypes` + Windows Core Audio COM interfaces (zero external
dependencies: no numpy, pyaudio, or comtypes):
- Event-driven idle sleep via `AUDCLNT_STREAMFLAGS_EVENTCALLBACK` + Win32
  `WaitForMultipleObjects`: 0 wakeups and 0.0% CPU while no audio is playing,
  with <10 ms instant wakeup on the very first audio packet
- Pre-bound COM method wrappers & `byref` pointers cached once per capture
  session (eliminating ~350/sec `WINFUNCTYPE` allocations & GC spikes)
- Zero-copy `memoryview` PCM slicing fused directly into `BeatDetector`'s 3-band
  IIR accumulator at 4.8 kHz / ~16.7 Hz (60 ms blocks)
- Releases the WASAPI stream completely when paused (DND / hidden / disabled)
"""

from __future__ import annotations

import ctypes
import operator
import sys
import threading
import time
from ctypes import (
    POINTER,
    Structure,
    byref,
    c_float,
    c_int16,
    c_int32,
    c_uint16,
    c_uint32,
    c_uint64,
    c_void_p,
    c_wchar_p,
)
from typing import Any

from miku_desktop.audio.beat_detector import BeatDetector, BeatDetectorConfig

# Windows COM / WASAPI constants
COINIT_MULTITHREADED = 0x0
CLSCTX_ALL = 0x17
E_RENDER = 0
E_CONSOLE = 0
E_MULTIMEDIA = 1
AUDCLNT_SHAREMODE_SHARED = 0
AUDCLNT_STREAMFLAGS_LOOPBACK = 0x00020000
AUDCLNT_STREAMFLAGS_EVENTCALLBACK = 0x00040000
AUDCLNT_BUFFERFLAGS_SILENT = 0x2
AUDCLNT_E_DEVICE_INVALIDATED = -2004287484  # 0x88890004 as signed int32

WAIT_OBJECT_0 = 0x00000000
WAIT_TIMEOUT = 0x00000102

WAVE_FORMAT_PCM = 1
WAVE_FORMAT_IEEE_FLOAT = 3
WAVE_FORMAT_EXTENSIBLE = 0xFFFE

_ADD = operator.add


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


def _init_kernel32() -> Any:
    """Configure 64-bit-safe argtypes/restype for Win32 kernel32 event primitives."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateEventW.argtypes = [c_void_p, c_int32, c_int32, c_wchar_p]
    k32.CreateEventW.restype = c_void_p
    k32.SetEvent.argtypes = [c_void_p]
    k32.SetEvent.restype = c_int32
    k32.ResetEvent.argtypes = [c_void_p]
    k32.ResetEvent.restype = c_int32
    k32.CloseHandle.argtypes = [c_void_p]
    k32.CloseHandle.restype = c_int32
    k32.WaitForSingleObject.argtypes = [c_void_p, c_uint32]
    k32.WaitForSingleObject.restype = c_uint32
    k32.WaitForMultipleObjects.argtypes = [c_uint32, POINTER(c_void_p), c_int32, c_uint32]
    k32.WaitForMultipleObjects.restype = c_uint32
    return k32


_KERNEL32 = _init_kernel32() if sys.platform == "win32" else None


def _bind_com_method(obj_ptr: c_void_p, vtable_idx: int, restype: type, argtypes: list[type]) -> Any:
    """Bind a COM interface vtable method ONCE (avoids per-call WINFUNCTYPE allocations)."""
    vtable_ptr = ctypes.cast(obj_ptr, POINTER(c_void_p))[0]
    func_ptr = ctypes.cast(vtable_ptr, POINTER(c_void_p))[vtable_idx]
    proto = ctypes.WINFUNCTYPE(restype, c_void_p, *argtypes)
    return proto(func_ptr)


def _com_call(obj_ptr: c_void_p, vtable_idx: int, restype: type, argtypes: list[type], *args: object) -> object:
    """Invoke a one-off COM method (used only during setup/teardown, never in hot loops)."""
    return _bind_com_method(obj_ptr, vtable_idx, restype, argtypes)(obj_ptr, *args)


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
        subformat = ctypes.string_at(wfx_ptr.value + 24, 16)
        if subformat == KSDATAFORMAT_SUBTYPE_IEEE_FLOAT_BYTES and bits == 32:
            return "f32", channels, sample_rate, block_align
        if subformat == KSDATAFORMAT_SUBTYPE_PCM_BYTES and bits == 16:
            return "i16", channels, sample_rate, block_align
    return "unsupported", channels, sample_rate, block_align


class WasapiMusicMonitor:
    """Background daemon thread monitoring system audio via event-driven WASAPI Loopback."""

    POLL_INTERVAL_MS = 60          # ~16.7 Hz active block cadence (half the wakeups/GIL switches)
    MUTED_POLL_MS = 250            # 4 Hz low-power drain while Windows endpoint is muted
    IDLE_HEALTH_TIMEOUT_MS = 2000  # event-driven idle sleep (0 wakeups on silence, device-change check every 2s)
    IDLE_ENTER_SILENCE_SEC = 0.30  # switch to zero-CPU event sleep shortly after silence is confirmed
    PAUSED_SLEEP_SEC = 0.20
    RETRY_DELAY_SEC = 1.5
    TARGET_SAMPLE_RATE = 4800      # 4.8 kHz (stride 10 @ 48 kHz; Nyquist 2.4 kHz -> 3-filter fast path!)
    VOLUME_POLL_TICKS = 7          # query Windows master volume/mute every ~0.42s while active

    def __init__(self, config: BeatDetectorConfig | None = None, volume_threshold_pct: int | None = None) -> None:
        self._detector = BeatDetector(config=config)
        if volume_threshold_pct is not None:
            self._detector.set_volume_threshold_pct(volume_threshold_pct)
        self._stop_event = threading.Event()
        self._wake_lock = threading.Lock()
        self._h_wake_event: c_void_p | None = None
        self._paused: bool = False
        self._is_music_playing: bool = False
        self._thread: threading.Thread | None = None

    @property
    def is_music_playing(self) -> bool:
        return self._is_music_playing and not self._paused

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _signal_wake_event(self) -> None:
        if _KERNEL32 is None:
            return
        with self._wake_lock:
            if self._h_wake_event is not None:
                _KERNEL32.SetEvent(self._h_wake_event)

    def set_volume_threshold_pct(self, pct: int) -> None:
        """Update minimum bass volume threshold (0..100%) safely on the fly."""
        self._detector.set_volume_threshold_pct(pct)

    def set_paused(self, paused: bool) -> None:
        """Pause/resume loopback capture (e.g. when Do Not Disturb or hidden is active)."""
        new_paused = bool(paused)
        self._paused = new_paused
        if new_paused:
            self._is_music_playing = False
            self._signal_wake_event()

    def start(self) -> None:
        if sys.platform != "win32" or _KERNEL32 is None:
            return
        if self.is_running:
            return
        self._stop_event.clear()
        with self._wake_lock:
            if self._h_wake_event is None:
                handle = _KERNEL32.CreateEventW(None, 1, 0, None)  # manual-reset, initially unsignaled
                self._h_wake_event = c_void_p(handle) if handle else None
            else:
                _KERNEL32.ResetEvent(self._h_wake_event)
        self._thread = threading.Thread(
            target=self._run_loop,
            name="MikuWasapiMusicMonitor",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._is_music_playing = False
        self._signal_wake_event()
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

                if _KERNEL32 is not None:
                    with self._wake_lock:
                        if self._h_wake_event is not None and not self._stop_event.is_set() and not self._paused:
                            _KERNEL32.ResetEvent(self._h_wake_event)

                ok = self._capture_session(ole32)
                if not ok and not self._stop_event.is_set():
                    self._detector.reset()
                    self._is_music_playing = False
                    self._stop_event.wait(self.RETRY_DELAY_SEC)
        finally:
            self._is_music_playing = False
            if _KERNEL32 is not None:
                with self._wake_lock:
                    if self._h_wake_event is not None:
                        _KERNEL32.CloseHandle(self._h_wake_event)
                        self._h_wake_event = None
            if com_initialized:
                try:
                    ole32.CoUninitialize()
                except Exception:
                    pass

    def _capture_session(self, ole32: ctypes.WinDLL) -> bool:
        """Open default render endpoint in event-driven WASAPI loopback mode."""
        k32 = _KERNEL32
        if k32 is None:
            return False

        p_enum = c_void_p()
        p_device = c_void_p()
        p_client = c_void_p()
        p_capture = c_void_p()
        p_vol = c_void_p()
        p_meter = c_void_p()
        p_wfx = c_void_p()
        h_audio_event: c_void_p | None = None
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

            # IMMDevice::Activate (slot 3) -> IAudioClient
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

            fmt_kind, channels, sample_rate, _block_align = _detect_sample_format(p_wfx)
            if fmt_kind == "unsupported":
                return False

            # IAudioClient::Initialize (slot 3): 200ms shared loopback buffer.
            # Prefer EVENTCALLBACK for 0.0% CPU kernel sleep during silence; fall back cleanly if unsupported.
            hns_buffer_duration = 2_000_000
            use_event_callback = False
            hr = _com_call(
                p_client,
                3,
                c_int32,
                [c_uint32, c_uint32, c_uint64, c_uint64, c_void_p, c_void_p],
                AUDCLNT_SHAREMODE_SHARED,
                AUDCLNT_STREAMFLAGS_LOOPBACK | AUDCLNT_STREAMFLAGS_EVENTCALLBACK,
                hns_buffer_duration,
                0,
                p_wfx,
                None,
            )
            if hr == 0:
                raw_ev = k32.CreateEventW(None, 0, 0, None)  # auto-reset event
                if raw_ev:
                    h_audio_event = c_void_p(raw_ev)
                    # IAudioClient::SetEventHandle (slot 13)
                    hr_ev = _com_call(p_client, 13, c_int32, [c_void_p], h_audio_event)
                    if hr_ev == 0:
                        use_event_callback = True
            if not use_event_callback:
                if h_audio_event is not None:
                    k32.CloseHandle(h_audio_event)
                    h_audio_event = None
                if hr != 0:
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

            # Optional IAudioEndpointVolume + pre-volume IAudioMeterInformation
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

            # Pre-bind ALL hot-loop COM methods ONCE (eliminates ~350/sec WINFUNCTYPE allocations!)
            cap_get_next_packet = _bind_com_method(p_capture, 5, c_int32, [POINTER(c_uint32)])
            cap_get_buffer = _bind_com_method(
                p_capture,
                3,
                c_int32,
                [POINTER(c_void_p), POINTER(c_uint32), POINTER(c_uint32), c_void_p, c_void_p],
            )
            cap_release_buffer = _bind_com_method(p_capture, 4, c_int32, [c_uint32])

            vol_get_scalar = (
                _bind_com_method(p_vol, 9, c_int32, [POINTER(c_float)]) if p_vol.value else None
            )
            vol_get_db = (
                _bind_com_method(p_vol, 8, c_int32, [POINTER(c_float)]) if p_vol.value else None
            )
            vol_get_mute = (
                _bind_com_method(p_vol, 15, c_int32, [POINTER(c_int32)]) if p_vol.value else None
            )
            meter_get_peak = (
                _bind_com_method(p_meter, 3, c_int32, [POINTER(c_float)]) if p_meter.value else None
            )

            # IAudioClient::Start (slot 10)
            hr = _com_call(p_client, 10, c_int32, [])
            if hr != 0:
                return False
            started = True

            stride = max(1, sample_rate // self.TARGET_SAMPLE_RATE)
            eff_rate = max(1, sample_rate // stride)
            step = channels * stride
            is_f32 = fmt_kind == "f32"
            c_elem_type = c_float if is_f32 else c_int16
            mv_cast_fmt = "f" if is_f32 else "h"
            # Constant linear PCM scale applied ONCE per 60ms tick (instead of per sample!)
            if is_f32:
                base_pcm_scale = 0.5 if channels >= 2 else 1.0
            else:
                base_pcm_scale = (0.5 / 32768.0) if channels >= 2 else (1.0 / 32768.0)

            self._detector.reset()

            # Pre-allocate all ctypes output buffers & byref pointers ONCE outside the loop
            packet_len = c_uint32(0)
            data_ptr = c_void_p()
            frames_read = c_uint32(0)
            flags = c_uint32(0)
            master_scalar = c_float(1.0)
            master_db = c_float(0.0)
            master_muted = c_int32(0)
            ep_peak_val = c_float(0.0)

            p_packet_len = byref(packet_len)
            p_data_ptr = byref(data_ptr)
            p_frames_read = byref(frames_read)
            p_flags = byref(flags)
            p_master_scalar = byref(master_scalar)
            p_master_db = byref(master_db)
            p_master_muted = byref(master_muted)
            p_ep_peak = byref(ep_peak_val)

            h_wake = self._h_wake_event
            idle_handles = (
                (c_void_p * 2)(h_wake, h_audio_event)
                if (use_event_callback and h_wake is not None and h_audio_event is not None)
                else None
            )

            # Cache ctypes array types by packet sample count (typically just 1 entry: 480*2 = 960)
            arr_type_cache: dict[int, Any] = {}

            master_vol = 1.0
            master_linear = 1.0
            is_endpoint_muted = False
            pre_vol_votes = 0
            post_vol_votes = 0
            is_post_volume = False
            tick_count = 0
            is_idle = False
            empty_since: float | None = None

            detector = self._detector
            wait_single = k32.WaitForSingleObject
            wait_multi = k32.WaitForMultipleObjects
            reset_event = k32.ResetEvent

            while not self._stop_event.is_set() and not self._paused:
                # --- A. Event-driven zero-CPU kernel sleep while silent ---
                if is_idle and idle_handles is not None and h_audio_event is not None:
                    reset_event(h_audio_event)
                    # Guard against packet arriving just before ResetEvent
                    hr_chk = cap_get_next_packet(p_capture, p_packet_len)
                    if hr_chk == AUDCLNT_E_DEVICE_INVALIDATED or hr_chk < 0:
                        return False
                    if packet_len.value > 0:
                        is_idle = False
                        empty_since = None
                        tick_count = 0
                    else:
                        w_res = wait_multi(2, idle_handles, 0, self.IDLE_HEALTH_TIMEOUT_MS)
                        if self._stop_event.is_set() or self._paused or w_res == WAIT_OBJECT_0:
                            break
                        if w_res == WAIT_TIMEOUT:
                            # Still completely silent: check device validity (0.5 Hz) and keep sleeping
                            hr_chk = cap_get_next_packet(p_capture, p_packet_len)
                            if hr_chk == AUDCLNT_E_DEVICE_INVALIDATED or hr_chk < 0:
                                return False
                            if packet_len.value == 0:
                                continue
                        # Audio packet arrived (WAIT_OBJECT_0 + 1) -> wake immediately!
                        is_idle = False
                        empty_since = None
                        tick_count = 0
                else:
                    # --- B. Active capture cadence (~60ms blocks, or 250ms while muted) ---
                    sleep_ms = self.MUTED_POLL_MS if (is_endpoint_muted or master_vol < 0.005) else self.POLL_INTERVAL_MS
                    if h_wake is not None:
                        w_res = wait_single(h_wake, sleep_ms)
                        if w_res == WAIT_OBJECT_0:
                            break
                    else:
                        self._stop_event.wait(sleep_ms / 1000.0)
                    if self._stop_event.is_set() or self._paused:
                        break

                now = time.monotonic()

                # Refresh Windows master volume / mute every ~0.42s while active
                if vol_get_scalar is not None and (tick_count % self.VOLUME_POLL_TICKS == 0):
                    if vol_get_scalar(p_vol, p_master_scalar) == 0:
                        master_vol = max(0.0, min(1.0, float(master_scalar.value)))
                    if vol_get_db is not None and vol_get_db(p_vol, p_master_db) == 0:
                        db_val = max(-80.0, min(0.0, float(master_db.value)))
                        master_linear = 10.0 ** (db_val / 20.0)
                    else:
                        master_linear = master_vol
                    if vol_get_mute is not None and vol_get_mute(p_vol, p_master_muted) == 0:
                        is_endpoint_muted = bool(master_muted.value)
                tick_count += 1

                is_audible_endpoint = not is_endpoint_muted and master_vol >= 0.005
                need_peak = (
                    is_audible_endpoint
                    and meter_get_peak is not None
                    and pre_vol_votes < 2
                    and post_vol_votes < 8
                    and master_linear < 0.70
                )

                detector.begin_block(eff_rate)
                saw_any_packet = False

                while True:
                    hr = cap_get_next_packet(p_capture, p_packet_len)
                    if hr == AUDCLNT_E_DEVICE_INVALIDATED or hr < 0:
                        return False
                    if packet_len.value == 0:
                        break

                    hr = cap_get_buffer(p_capture, p_data_ptr, p_frames_read, p_flags, None, None)
                    if hr == AUDCLNT_E_DEVICE_INVALIDATED or hr < 0:
                        return False

                    saw_any_packet = True
                    n_frames = int(frames_read.value)
                    is_silent = bool(flags.value & AUDCLNT_BUFFERFLAGS_SILENT)
                    if is_audible_endpoint and n_frames > 0 and not is_silent and data_ptr.value:
                        n_vals = n_frames * channels
                        arr_type = arr_type_cache.get(n_vals)
                        if arr_type is None:
                            if len(arr_type_cache) >= 16:
                                arr_type_cache.clear()
                            arr_type = c_elem_type * n_vals
                            arr_type_cache[n_vals] = arr_type
                        # Zero-copy view directly over WASAPI's buffer (released BEFORE ReleaseBuffer)
                        mv = memoryview(arr_type.from_address(data_ptr.value)).cast("B").cast(mv_cast_fmt)
                        if channels >= 2:
                            detector.accumulate_iter(map(_ADD, mv[0::step], mv[1::step]), track_peak=need_peak)
                        else:
                            detector.accumulate_iter(mv[0::step], track_peak=need_peak)
                        mv.release()

                    cap_release_buffer(p_capture, n_frames)

                # Feed ONE combined block per tick
                if is_audible_endpoint and detector.accumulated_count > 0:
                    empty_since = None
                    if need_peak and meter_get_peak is not None:
                        if meter_get_peak(p_meter, p_ep_peak) == 0:
                            ep_peak = float(ep_peak_val.value)
                            if ep_peak >= 0.08:
                                block_peak = detector.accumulated_peak * base_pcm_scale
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

                    norm_gain = (
                        min(25.0, 1.0 / max(0.04, master_linear))
                        if (is_post_volume and master_linear < 0.98)
                        else 1.0
                    )
                    self._is_music_playing = detector.finish_block(now, scale=base_pcm_scale * norm_gain)
                else:
                    self._is_music_playing = detector.feed_silence(now)
                    # Enter zero-CPU event sleep once no packets are arriving and silence is confirmed
                    if not saw_any_packet and idle_handles is not None and is_audible_endpoint:
                        if empty_since is None:
                            empty_since = now
                        elif (now - empty_since) >= self.IDLE_ENTER_SILENCE_SEC and detector.is_idle_silent:
                            is_idle = True
                    else:
                        empty_since = None

            return True
        except Exception:
            return False
        finally:
            if started and p_client.value:
                try:
                    _com_call(p_client, 11, c_int32, [])  # IAudioClient::Stop
                except Exception:
                    pass
            if h_audio_event is not None:
                try:
                    k32.CloseHandle(h_audio_event)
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
