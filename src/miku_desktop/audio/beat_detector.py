"""Ultra-lightweight pure-Python real-time Music-vs-Video-BGM & Beat detector.

Uses fast time-based spectral IIR decomposition (3-filter fast path at <=5.2 kHz
or 4-filter path at higher rates) + bass-vs-voice onset flux ratio + voice-band
pause density + recent-speech cooldown (~0.85–1.0s startup from silence, zero
mid-song interruptions, zero external dependencies):
- Sub-bass (<100 Hz), Kick/Bass (<170 Hz), and Voice Formant Band (280..2200/2400 Hz)
- Bass-to-Voice Onset Flux Ratio (`bass_flux / vox_flux`) + Voice-Band Low-Energy
  Pause Ratio cleanly separate foreground music (pop, EDM, J-Pop, Vocaloid, rock,
  rap, lo-fi, DnB) from video commentary/voiceover even over loud continuous BGM
  (-16 dB to -6 dB under voice)
- Rate-independent time-based windows work identically at 16–25 Hz capture ticks
- Zero-copy streaming block accumulator (`begin_block` / `accumulate_iter` /
  `finish_block`) eliminates per-packet temporary Python lists and GC spikes
- Recent-speech cooldown prevents 1–2.5s narrator pauses in YouTube videos from
  falsely triggering dance while keeping ~0.9s startup when starting real music
- Cold-start transient guard + relative jump gate reject slow ambient BGM swells
- User-configurable PC volume threshold gate (0..100%)
- Immediate stop on abrupt silence (~0.18s)
- Smooth 5-second hold window when beats pause while sound continues at similar loudness
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class BeatDetectorConfig:
    """Tuning parameters for fast spectral music-vs-video-BGM and beat detection."""

    # Silence detection
    silence_rms_threshold: float = 0.0003  # ~-70 dBFS (true digital silence)
    silence_confirm_sec: float = 0.18      # short debounce to ignore 1-packet gaps

    # 1-pole IIR filter cutoffs (Hz)
    sub_cutoff_hz: float = 100.0
    bass_cutoff_hz: float = 170.0
    voice_low_hz: float = 280.0
    voice_high_hz: float = 2200.0

    # User volume threshold (0..100% of PC audio scale)
    volume_threshold_pct: int = 25

    # Rate-independent time-based analysis window (~0.85–1.0s startup at 16..25 Hz)
    window_sec: float = 1.12               # sliding analysis window duration (seconds)
    min_eval_sec: float = 0.72             # minimum audio history before evaluating
    min_eval_frames: int = 12              # minimum blocks before evaluating
    confirm_sec: float = 0.12              # consecutive confirmation duration (~0.85-0.95s total)

    # Recent-speech cooldown (prevents narrator pauses in videos with BGM from triggering)
    speech_cooldown_sec: float = 6.0
    speech_cooldown_confirm_sec: float = 2.55  # uninterrupted speech-free music after talking
    speech_keep_confirm_sec: float = 1.00      # speech-free music needed to refresh hold after voiceover

    # Music vs Speech / Video-BGM acoustic thresholds
    max_start_low_energy_ratio: float = 0.28   # overall pause ratio
    max_keep_low_energy_ratio: float = 0.40    # hysteresis while dancing
    max_start_vox_low_ratio: float = 0.28      # voice-band pause ratio (catches speech even over BGM!)
    max_keep_vox_low_ratio: float = 0.36
    low_energy_level_factor: float = 0.45      # frame counts as "quiet pause" if rms < 0.45 * mean

    min_bass_energy_ratio: float = 0.18        # bass (<170 Hz) share of total energy
    min_sub_energy_ratio: float = 0.10         # true sub-bass (<100 Hz) share
    min_start_bf_vf_ratio: float = 1.12        # bass_flux / vox_flux needed for foreground music
    min_keep_bf_vf_ratio: float = 0.92         # hysteresis while already dancing

    # Speech/voiceover identification (even with continuous BGM underneath)
    min_speech_vox_ratio: float = 0.24
    min_speech_vox_flux_ratio: float = 0.025   # distinguishes active syllables from steady synth pads
    max_speech_bf_vf_ratio: float = 0.95
    min_speech_low_vox_ratio: float = 0.30

    # Rhythmic bass transient flux (rejects static hum and smooth ambient pad swells)
    min_start_flux_ratio: float = 0.024        # mean_gated_bass_flux / mean_rms to start
    min_keep_flux_ratio: float = 0.016         # hysteresis while already dancing
    min_transient_jump_ratio: float = 0.14     # bass jump >= 14% above previous frame (not a slow swell)
    min_start_attacks: int = 2                 # at least 2 distinct beat punches in window to start
    attack_refractory_sec: float = 0.20

    # Hold behavior when beat stops while sound stays at similar level
    beat_hold_sec: float = 5.0
    level_keep_ratio: float = 0.25


class BeatDetector:
    """Stateful real-time fast spectral music, video-BGM rejection, and beat detector."""

    def __init__(self, config: BeatDetectorConfig | None = None) -> None:
        self.cfg = config or BeatDetectorConfig()
        self._volume_threshold_pct: float = float(max(0, min(100, self.cfg.volume_threshold_pct)))

        # Cached 1-pole IIR filter coefficients for the current sample rate
        self._cached_sr: int = 0
        self._a_sub: float = 0.0
        self._a_bass: float = 0.0
        self._a_vlo: float = 0.0
        self._a_vhi: float = 0.0
        self._use_3filter_fast_path: bool = False

        # 1-pole IIR filter states (persist seamlessly across ticks)
        self._lp_sub: float = 0.0
        self._lp_bass: float = 0.0
        self._lp_vlo: float = 0.0
        self._lp_vhi: float = 0.0

        # Streaming block accumulator (zero-allocation multi-packet fusion)
        self._acc_n: int = 0
        self._acc_tot: float = 0.0
        self._acc_sub: float = 0.0
        self._acc_bass: float = 0.0
        self._acc_vox: float = 0.0
        self._acc_peak: float = 0.0

        self._prev_bass_rms: float = 0.0
        self._prev_vox_rms: float = 0.0

        # Time-based ~1.12s sliding windows (works at 16..25 Hz without retuning)
        self._time_win: deque[float] = deque()
        self._rms_win: deque[float] = deque()
        self._sub_win: deque[float] = deque()
        self._bass_win: deque[float] = deque()
        self._vox_win: deque[float] = deque()
        self._bflux_win: deque[float] = deque()
        self._vflux_win: deque[float] = deque()
        self._gflux_win: deque[float] = deque()
        self._attack_times: deque[float] = deque(maxlen=16)

        # Music & speech playback state
        self._confirm_since: float | None = None
        self._keep_since: float | None = None
        self._is_music_playing: bool = False
        self._last_beat_time: float | None = None
        self._last_speech_time: float | None = None
        self._silence_since: float | None = None
        self._active_rms_ema: float = 0.0

    @property
    def is_music_playing(self) -> bool:
        return self._is_music_playing

    @property
    def is_idle_silent(self) -> bool:
        """True once silence has been confirmed and all active music/window state is clear."""
        return not self._is_music_playing and not self._rms_win

    @property
    def volume_threshold_pct(self) -> int:
        return int(round(self._volume_threshold_pct))

    def set_volume_threshold_pct(self, pct: int | float) -> None:
        """Update minimum bass volume threshold (0..100% of PC audio scale) on the fly."""
        self._volume_threshold_pct = max(0.0, min(100.0, float(pct)))

    def effective_bass_threshold(self) -> float:
        """Map 0..100% PC volume threshold perceptually to minimum bass RMS required to count beats."""
        u = self._volume_threshold_pct / 100.0
        return 0.0003 + 0.1800 * (u ** 1.70)

    def reset(self) -> None:
        """Reset all detector state (e.g. when capture restarts)."""
        self._lp_sub = 0.0
        self._lp_bass = 0.0
        self._lp_vlo = 0.0
        self._lp_vhi = 0.0
        self._acc_n = 0
        self._acc_tot = 0.0
        self._acc_sub = 0.0
        self._acc_bass = 0.0
        self._acc_vox = 0.0
        self._acc_peak = 0.0
        self._prev_bass_rms = 0.0
        self._prev_vox_rms = 0.0
        self._time_win.clear()
        self._rms_win.clear()
        self._sub_win.clear()
        self._bass_win.clear()
        self._vox_win.clear()
        self._bflux_win.clear()
        self._vflux_win.clear()
        self._gflux_win.clear()
        self._attack_times.clear()
        self._confirm_since = None
        self._keep_since = None
        self._is_music_playing = False
        self._last_beat_time = None
        self._last_speech_time = None
        self._silence_since = None
        self._active_rms_ema = 0.0

    def _ensure_coeffs(self, sample_rate: int) -> None:
        if sample_rate == self._cached_sr:
            return
        cfg = self.cfg
        dt = 1.0 / float(sample_rate)
        tau = math.tau
        self._a_sub = dt / (1.0 / (tau * cfg.sub_cutoff_hz) + dt)
        self._a_bass = dt / (1.0 / (tau * cfg.bass_cutoff_hz) + dt)
        self._a_vlo = dt / (1.0 / (tau * cfg.voice_low_hz) + dt)
        self._a_vhi = dt / (1.0 / (tau * cfg.voice_high_hz) + dt)
        # At <=5.2 kHz (Nyquist <=2.6 kHz), `s - lp_vlo` already spans 280..2400 Hz -> skip 4th filter!
        self._use_3filter_fast_path = sample_rate <= 5200
        self._cached_sr = sample_rate

    def begin_block(self, sample_rate: int) -> None:
        """Start a zero-copy multi-packet accumulation block for one capture tick."""
        self._ensure_coeffs(sample_rate)
        self._acc_n = 0
        self._acc_tot = 0.0
        self._acc_sub = 0.0
        self._acc_bass = 0.0
        self._acc_vox = 0.0
        self._acc_peak = 0.0

    def accumulate_iter(self, samples: Iterable[float], *, track_peak: bool = False) -> None:
        """Fuse strided PCM iteration directly into the 3/4-band IIR sums (zero temporary lists)."""
        a_sub = self._a_sub
        a_bass = self._a_bass
        a_vlo = self._a_vlo

        lp_sub = self._lp_sub
        lp_bass = self._lp_bass
        lp_vlo = self._lp_vlo

        sum_tot = self._acc_tot
        sum_sub = self._acc_sub
        sum_bass = self._acc_bass
        sum_vox = self._acc_vox
        n = self._acc_n

        if self._use_3filter_fast_path:
            if track_peak:
                pk = self._acc_peak
                for s in samples:
                    n += 1
                    ax = -s if s < 0.0 else s
                    if ax > pk:
                        pk = ax
                    sum_tot += s * s
                    lp_sub += a_sub * (s - lp_sub)
                    sum_sub += lp_sub * lp_sub
                    lp_bass += a_bass * (s - lp_bass)
                    sum_bass += lp_bass * lp_bass
                    lp_vlo += a_vlo * (s - lp_vlo)
                    v_sig = s - lp_vlo
                    sum_vox += v_sig * v_sig
                self._acc_peak = pk
            else:
                for s in samples:
                    n += 1
                    sum_tot += s * s
                    lp_sub += a_sub * (s - lp_sub)
                    sum_sub += lp_sub * lp_sub
                    lp_bass += a_bass * (s - lp_bass)
                    sum_bass += lp_bass * lp_bass
                    lp_vlo += a_vlo * (s - lp_vlo)
                    v_sig = s - lp_vlo
                    sum_vox += v_sig * v_sig
        else:
            a_vhi = self._a_vhi
            lp_vhi = self._lp_vhi
            if track_peak:
                pk = self._acc_peak
                for s in samples:
                    n += 1
                    ax = -s if s < 0.0 else s
                    if ax > pk:
                        pk = ax
                    sum_tot += s * s
                    lp_sub += a_sub * (s - lp_sub)
                    sum_sub += lp_sub * lp_sub
                    lp_bass += a_bass * (s - lp_bass)
                    sum_bass += lp_bass * lp_bass
                    lp_vlo += a_vlo * (s - lp_vlo)
                    lp_vhi += a_vhi * (s - lp_vhi)
                    v_sig = lp_vhi - lp_vlo
                    sum_vox += v_sig * v_sig
                self._acc_peak = pk
            else:
                for s in samples:
                    n += 1
                    sum_tot += s * s
                    lp_sub += a_sub * (s - lp_sub)
                    sum_sub += lp_sub * lp_sub
                    lp_bass += a_bass * (s - lp_bass)
                    sum_bass += lp_bass * lp_bass
                    lp_vlo += a_vlo * (s - lp_vlo)
                    lp_vhi += a_vhi * (s - lp_vhi)
                    v_sig = lp_vhi - lp_vlo
                    sum_vox += v_sig * v_sig
            self._lp_vhi = lp_vhi

        self._lp_sub = lp_sub
        self._lp_bass = lp_bass
        self._lp_vlo = lp_vlo
        self._acc_n = n
        self._acc_tot = sum_tot
        self._acc_sub = sum_sub
        self._acc_bass = sum_bass
        self._acc_vox = sum_vox

    @property
    def accumulated_count(self) -> int:
        return self._acc_n

    @property
    def accumulated_peak(self) -> float:
        return self._acc_peak

    def finish_block(self, now: float, scale: float = 1.0) -> bool:
        """Finalize accumulated block using linear RMS scaling and classify."""
        n = self._acc_n
        if n <= 0:
            return self.feed_silence(now)
        inv_n = 1.0 / float(n)
        sqrt = math.sqrt
        return self.feed_bands(
            total_rms=sqrt(self._acc_tot * inv_n) * scale,
            sub_rms=sqrt(self._acc_sub * inv_n) * scale,
            bass_rms=sqrt(self._acc_bass * inv_n) * scale,
            vox_rms=sqrt(self._acc_vox * inv_n) * scale,
            now=now,
        )

    def feed_pcm_mono(self, samples: list[float] | tuple[float, ...], sample_rate: int, now: float) -> bool:
        """Process a mono float32 sample block and return is_music_playing."""
        if not samples or sample_rate <= 0:
            return self.feed_silence(now)
        self.begin_block(sample_rate)
        self.accumulate_iter(samples, track_peak=False)
        return self.finish_block(now, scale=1.0)

    def feed_silence(self, now: float) -> bool:
        """Feed a silent frame (e.g. WASAPI AUDCLNT_BUFFERFLAGS_SILENT, muted, or no packets)."""
        self._lp_sub *= 0.5
        self._lp_bass *= 0.5
        self._lp_vlo *= 0.5
        self._lp_vhi *= 0.5
        return self.feed_bands(0.0, 0.0, 0.0, 0.0, now)

    def feed_bands(
        self,
        total_rms: float,
        sub_rms: float,
        bass_rms: float,
        vox_rms: float,
        now: float,
    ) -> bool:
        """Core low-overhead per-block (16..25 Hz) spectral music-vs-video-BGM classification."""
        cfg = self.cfg

        # 1. Abrupt complete silence check -> stop immediately once confirmed (~0.18s)
        if total_rms < cfg.silence_rms_threshold:
            if self._silence_since is None:
                self._silence_since = now
            self._prev_bass_rms = bass_rms
            self._prev_vox_rms = vox_rms
            if (now - self._silence_since) >= cfg.silence_confirm_sec:
                self._is_music_playing = False
                self._last_beat_time = None
                self._last_speech_time = None
                self._confirm_since = None
                self._keep_since = None
                self._time_win.clear()
                self._rms_win.clear()
                self._sub_win.clear()
                self._bass_win.clear()
                self._vox_win.clear()
                self._bflux_win.clear()
                self._vflux_win.clear()
                self._gflux_win.clear()
                self._attack_times.clear()
                self._active_rms_ema = 0.0
            return self._is_music_playing

        # Sound is present
        self._silence_since = None

        # 2. Compute positive pure-bass and voice-band onset flux (cold-start guarded)
        if not self._rms_win:
            prev_bass = bass_rms
            bass_flux = 0.0
            vox_flux = 0.0
        else:
            prev_bass = self._prev_bass_rms
            bass_flux = max(0.0, bass_rms - prev_bass)
            vox_flux = max(0.0, vox_rms - self._prev_vox_rms)
        self._prev_bass_rms = bass_rms
        self._prev_vox_rms = vox_rms

        min_bass_rms = self.effective_bass_threshold()
        # Require BOTH volume >= threshold AND a real percussive jump (rejects slow ambient swells)
        is_transient = bass_flux > max(
            0.0002,
            min_bass_rms * 0.14,
            prev_bass * cfg.min_transient_jump_ratio,
        )
        if bass_rms >= min_bass_rms and is_transient:
            gated_flux = bass_flux
            if not self._attack_times or (now - self._attack_times[-1]) >= cfg.attack_refractory_sec:
                self._attack_times.append(now)
        else:
            gated_flux = 0.0

        self._time_win.append(now)
        self._rms_win.append(total_rms)
        self._sub_win.append(sub_rms)
        self._bass_win.append(bass_rms)
        self._vox_win.append(vox_rms)
        self._bflux_win.append(bass_flux)
        self._vflux_win.append(vox_flux)
        self._gflux_win.append(gated_flux)

        # Prune sliding window by elapsed time (rate-independent across 16..25 Hz ticks)
        win_cutoff = now - cfg.window_sec
        while len(self._time_win) > cfg.min_eval_frames and self._time_win[0] < win_cutoff:
            self._time_win.popleft()
            self._rms_win.popleft()
            self._sub_win.popleft()
            self._bass_win.popleft()
            self._vox_win.popleft()
            self._bflux_win.popleft()
            self._vflux_win.popleft()
            self._gflux_win.popleft()

        # Keep attacks within recent ~1.6s window
        cutoff_t = now - 1.6
        while self._attack_times and self._attack_times[0] < cutoff_t:
            self._attack_times.popleft()

        # 3. Evaluate fast ~0.9-1.0s foreground-music vs video-BGM/speech classifier
        n = len(self._rms_win)
        span = (now - self._time_win[0]) if n >= 2 else 0.0
        if n >= cfg.min_eval_frames and span >= cfg.min_eval_sec:
            inv_n = 1.0 / n
            mean_rms = sum(self._rms_win) * inv_n
            mean_vox = sum(self._vox_win) * inv_n
            low_e_thresh = mean_rms * cfg.low_energy_level_factor
            low_e_ratio = sum(1 for v in self._rms_win if v < low_e_thresh) * inv_n
            low_vox_thresh = mean_vox * cfg.low_energy_level_factor
            low_vox_ratio = (
                sum(1 for v in self._vox_win if v < low_vox_thresh) * inv_n
                if mean_vox > 1e-9
                else 0.0
            )

            e_tot = sum(v * v for v in self._rms_win) + 1e-12
            sub_ratio = sum(v * v for v in self._sub_win) / e_tot
            bass_ratio = sum(v * v for v in self._bass_win) / e_tot
            vox_ratio = sum(v * v for v in self._vox_win) / e_tot

            # Upper-level bass check (~top 15% frames -> kick punches, rate-independent)
            top_k = max(2, min(4, (n + 5) // 7))
            bass_top = sum(sorted(self._bass_win, reverse=True)[:top_k]) / top_k
            mean_gflux = sum(self._gflux_win) * inv_n
            mean_bflux = sum(self._bflux_win) * inv_n
            mean_vflux = sum(self._vflux_win) * inv_n

            flux_ratio = mean_gflux / max(mean_rms, 1e-9)
            vox_flux_ratio = mean_vflux / max(mean_rms, 1e-9)
            bf_over_vf = mean_bflux / (mean_vflux + 1e-9)

            # Active spoken voiceover detection (catches narration even over loud -6 dB BGM!)
            is_speech_like = (
                vox_ratio >= cfg.min_speech_vox_ratio
                and vox_flux_ratio >= cfg.min_speech_vox_flux_ratio
                and (
                    (bf_over_vf < cfg.max_speech_bf_vf_ratio and bass_ratio < vox_ratio * 1.35)
                    or low_vox_ratio > cfg.min_speech_low_vox_ratio
                )
            )
            if is_speech_like:
                self._last_speech_time = now

            # Foreground music signatures:
            # (a) Standard foreground music (pop, EDM, J-Pop, Vocaloid, rock, bright pop, lo-fi, DnB)
            is_clean_fg_music = (
                bf_over_vf >= cfg.min_start_bf_vf_ratio
                and low_vox_ratio <= cfg.max_start_vox_low_ratio
                and bass_ratio >= cfg.min_bass_energy_ratio
                and (sub_ratio >= cfg.min_sub_energy_ratio or bass_ratio >= vox_ratio * 0.65)
            )
            # (b) Bass-heavy rap / hip-hop (staccato vocals over dominant foreground kick/sub-bass)
            is_bass_heavy_rap = (
                bf_over_vf >= 0.82
                and bass_ratio >= 0.38
                and sub_ratio >= 0.24
                and bass_ratio >= vox_ratio * 1.60
                and low_vox_ratio <= 0.20
            )
            is_musical_spectrum = is_clean_fg_music or is_bass_heavy_rap
            recent_speech = (
                self._last_speech_time is not None
                and (now - self._last_speech_time) < cfg.speech_cooldown_sec
            )

            if not self._is_music_playing:
                req_confirm_sec = (
                    cfg.speech_cooldown_confirm_sec if recent_speech else cfg.confirm_sec
                )
                is_music_now = (
                    bass_top >= min_bass_rms
                    and low_e_ratio <= cfg.max_start_low_energy_ratio
                    and is_musical_spectrum
                    and flux_ratio >= cfg.min_start_flux_ratio
                    and len(self._attack_times) >= cfg.min_start_attacks
                )
                if is_music_now:
                    if self._confirm_since is None:
                        self._confirm_since = now
                    if (now - self._confirm_since) >= req_confirm_sec:
                        self._is_music_playing = True
                        self._last_beat_time = self._attack_times[-1]
                        self._active_rms_ema = mean_rms
                        self._keep_since = None
                        return True
                else:
                    self._confirm_since = None
            else:
                # Smooth hysteresis while dancing -> never stutters on fills, choruses, or syncopation
                is_keep_spectrum = (
                    (
                        bf_over_vf >= cfg.min_keep_bf_vf_ratio
                        and low_vox_ratio <= cfg.max_keep_vox_low_ratio
                        and bass_ratio >= cfg.min_bass_energy_ratio * 0.88
                    )
                    or is_bass_heavy_rap
                )
                is_active_beat = (
                    bass_top >= min_bass_rms * 0.80
                    and low_e_ratio <= cfg.max_keep_low_energy_ratio
                    and is_keep_spectrum
                    and flux_ratio >= cfg.min_keep_flux_ratio
                    and len(self._attack_times) >= 1
                )
                if is_active_beat and not is_speech_like:
                    if recent_speech:
                        if self._keep_since is None:
                            self._keep_since = now
                        if (now - self._keep_since) >= cfg.speech_keep_confirm_sec:
                            self._last_beat_time = self._attack_times[-1]
                            self._active_rms_ema = self._active_rms_ema * 0.85 + mean_rms * 0.15
                            return True
                    else:
                        self._keep_since = None
                        self._last_beat_time = self._attack_times[-1]
                        self._active_rms_ema = self._active_rms_ema * 0.85 + mean_rms * 0.15
                        return True
                else:
                    self._keep_since = None

        # 4. Already dancing: beat paused while sound continues -> hold for 5 seconds
        if self._is_music_playing:
            if self._active_rms_ema <= 0.0:
                self._active_rms_ema = total_rms
            if self._last_beat_time is not None:
                if (
                    total_rms < self._active_rms_ema * cfg.level_keep_ratio
                    and total_rms < cfg.silence_rms_threshold * 2.0
                ):
                    self._is_music_playing = False
                    self._last_beat_time = None
                    self._confirm_since = None
                    self._keep_since = None
                    return False
                if (now - self._last_beat_time) >= cfg.beat_hold_sec:
                    self._is_music_playing = False
                    self._last_beat_time = None
                    self._confirm_since = None
                    self._keep_since = None
                    return False
                return True

        return self._is_music_playing
