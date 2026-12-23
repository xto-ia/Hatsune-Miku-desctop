"""Unit tests for the lightweight pure-Python BeatDetector."""

from __future__ import annotations

import math

from miku_desktop.audio.beat_detector import BeatDetector


def _make_kick_chunk(
    t_start: float,
    duration: float,
    sample_rate: int,
    beat_period: float,
    base_amp: float = 0.04,
    kick_amp: float = 0.35,
) -> list[float]:
    """Synthesize a lightweight 6 kHz mono PCM block with repeating 70 Hz kick pulses + background pad."""
    n = int(round(duration * sample_rate))
    out: list[float] = []
    for i in range(n):
        t = t_start + i / sample_rate
        phase_in_beat = t % beat_period
        # Short punchy 70 Hz kick decaying over 80 ms
        kick_env = math.exp(-phase_in_beat / 0.045) if phase_in_beat < 0.12 else 0.0
        pad = base_amp * math.sin(math.tau * 320.0 * t)
        kick = kick_amp * kick_env * math.sin(math.tau * 70.0 * t)
        out.append(pad + kick)
    return out


def _make_steady_pad_chunk(t_start: float, duration: float, sample_rate: int, amp: float = 0.12) -> list[float]:
    """Synthesize steady non-beating audio (e.g. vocal/synth breakdown at same loudness)."""
    n = int(round(duration * sample_rate))
    return [amp * math.sin(math.tau * 320.0 * (t_start + i / sample_rate)) for i in range(n)]


def test_repeating_beat_triggers_music_detection() -> None:
    det = BeatDetector()
    sr = 6000
    dt = 0.04
    t = 0.0
    # 135 BPM ("Miku" by Anamanaguchi) -> beat every 0.444s
    for _ in range(75):  # 3.0 seconds
        chunk = _make_kick_chunk(t, dt, sr, beat_period=60.0 / 135.0)
        det.feed_pcm_mono(chunk, sr, t)
        t += dt
    assert det.is_music_playing is True


def test_steady_hum_without_beats_does_not_trigger_music() -> None:
    det = BeatDetector()
    sr = 6000
    dt = 0.04
    t = 0.0
    for _ in range(100):  # 4.0 seconds of constant tone without beats
        chunk = _make_steady_pad_chunk(t, dt, sr, amp=0.15)
        det.feed_pcm_mono(chunk, sr, t)
        t += dt
    assert det.is_music_playing is False


def test_abrupt_silence_stops_music_immediately() -> None:
    det = BeatDetector()
    sr = 6000
    dt = 0.04
    t = 0.0
    # Confirm music first
    for _ in range(75):
        det.feed_pcm_mono(_make_kick_chunk(t, dt, sr, beat_period=0.45), sr, t)
        t += dt
    assert det.is_music_playing is True

    # Abrupt complete silence -> must stop within ~0.25s (NOT 5 seconds!)
    for _ in range(7):  # 0.28s of silence
        det.feed_silence(t)
        t += dt
    assert det.is_music_playing is False


def test_beat_pause_with_continued_sound_holds_for_5_seconds_then_stops() -> None:
    det = BeatDetector()
    sr = 6000
    dt = 0.04
    t = 0.0
    # Establish music
    for _ in range(75):
        det.feed_pcm_mono(_make_kick_chunk(t, dt, sr, beat_period=0.45), sr, t)
        t += dt
    assert det.is_music_playing is True

    # Beat stops, but steady sound continues at similar loudness for 4.2 seconds -> still dancing!
    for _ in range(105):  # 4.2s
        det.feed_pcm_mono(_make_steady_pad_chunk(t, dt, sr, amp=0.12), sr, t)
        t += dt
    assert det.is_music_playing is True

    # Continue without beat past the 5-second grace period -> must stop
    for _ in range(35):  # +1.4s (total > 5.5s without beat)
        det.feed_pcm_mono(_make_steady_pad_chunk(t, dt, sr, amp=0.12), sr, t)
        t += dt
    assert det.is_music_playing is False


def test_beat_returning_within_5_seconds_keeps_dancing() -> None:
    det = BeatDetector()
    sr = 6000
    dt = 0.04
    t = 0.0
    # Establish music
    for _ in range(75):
        det.feed_pcm_mono(_make_kick_chunk(t, dt, sr, beat_period=0.45), sr, t)
        t += dt
    assert det.is_music_playing is True

    # 3.0 seconds of beatless breakdown at similar volume -> still dancing
    for _ in range(75):
        det.feed_pcm_mono(_make_steady_pad_chunk(t, dt, sr, amp=0.12), sr, t)
        t += dt
    assert det.is_music_playing is True

    # Beat returns for 3.0 seconds -> continues dancing past the original 5s mark
    for _ in range(75):
        det.feed_pcm_mono(_make_kick_chunk(t, dt, sr, beat_period=0.45), sr, t)
        t += dt
    assert det.is_music_playing is True


def test_quiet_background_music_below_volume_threshold_is_ignored() -> None:
    det = BeatDetector()  # default threshold = 25%
    sr = 6000
    dt = 0.04
    t = 0.0
    # Quiet background beat from a video (kick_amp=0.035 -> bass RMS well below 25% threshold)
    for _ in range(90):
        chunk = _make_kick_chunk(t, dt, sr, beat_period=0.45, base_amp=0.008, kick_amp=0.035)
        det.feed_pcm_mono(chunk, sr, t)
        t += dt
    assert det.is_music_playing is False

    # Lowering threshold to 10% allows the same quiet beat to trigger
    det.set_volume_threshold_pct(10)
    for _ in range(90):
        chunk = _make_kick_chunk(t, dt, sr, beat_period=0.45, base_amp=0.008, kick_amp=0.035)
        det.feed_pcm_mono(chunk, sr, t)
        t += dt
    assert det.is_music_playing is True


def test_high_volume_threshold_filters_moderate_bass_beats() -> None:
    det = BeatDetector()
    det.set_volume_threshold_pct(85)
    sr = 6000
    dt = 0.04
    t = 0.0
    # Moderate beat that would trigger at 35%, but is below 85% threshold
    for _ in range(90):
        chunk = _make_kick_chunk(t, dt, sr, beat_period=0.45, base_amp=0.03, kick_amp=0.25)
        det.feed_pcm_mono(chunk, sr, t)
        t += dt
    assert det.is_music_playing is False


def test_irregular_speech_with_bass_voice_does_not_trigger_music() -> None:
    import random

    rng = random.Random(42)
    det = BeatDetector()
    sr = 6000
    dt = 0.04

    # Simulate 20 seconds of a deep bassy male voice speaking (irregular syllables + word/phrase pauses)
    # with strong 110 Hz vocal bursts well above the volume threshold.
    burst_times: list[float] = []
    cur = 0.2
    while cur < 20.0:
        # Speak 3..7 syllables with natural irregular durations (0.16..0.52s)
        for _ in range(rng.randint(3, 7)):
            burst_times.append(cur)
            cur += rng.uniform(0.17, 0.54)
        # Pause between phrases (0.45..1.1s)
        cur += rng.uniform(0.45, 1.10)

    t = 0.0
    triggered_any = False
    for _ in range(500):  # 20 seconds @ 25 Hz
        n = int(round(dt * sr))
        samples = [0.0] * n
        for i in range(n):
            ts = t + i / sr
            env = 0.0
            for bt in burst_times:
                d = ts - bt
                if 0.0 <= d < 0.14:
                    env = max(env, math.sin(math.pi * d / 0.14))
            samples[i] = 0.30 * env * math.sin(math.tau * 110.0 * ts) + 0.015 * math.sin(math.tau * 260.0 * ts)
        if det.feed_pcm_mono(samples, sr, t):
            triggered_any = True
        t += dt
    assert triggered_any is False


def test_tempogram_detects_multiple_musical_bpms() -> None:
    sr = 6000
    dt = 0.04
    for bpm in (85.0, 120.0, 128.0, 135.0, 174.0):
        det = BeatDetector()
        t = 0.0
        beat_period = 60.0 / bpm
        for _ in range(100):  # 4.0 seconds
            det.feed_pcm_mono(_make_kick_chunk(t, dt, sr, beat_period=beat_period), sr, t)
            t += dt
        assert det.is_music_playing is True, f"Failed to detect {bpm} BPM music"


def test_dense_mastered_pop_with_continuous_bassline_triggers_music() -> None:
    """Real mastered music has a continuous sub-bassline + 8th notes + kicks (non-zero flux baseline)."""
    det = BeatDetector()  # default 25% threshold
    sr = 6000
    dt = 0.04
    bp = 60.0 / 135.0
    t = 0.0
    for _ in range(110):  # 4.4s
        n = int(round(dt * sr))
        ch = [
            0.09 * math.sin(math.tau * 95.0 * (t + i / sr))
            + 0.06 * math.sin(math.tau * 440.0 * (t + i / sr))
            + 0.25 * (math.exp(-((t + i / sr) % bp) / 0.045) if ((t + i / sr) % bp) < 0.12 else 0.0) * math.sin(math.tau * 65.0 * (t + i / sr))
            + 0.08 * (math.exp(-((t + i / sr) % (bp / 2.0)) / 0.025) if ((t + i / sr) % (bp / 2.0)) < 0.06 else 0.0) * math.sin(math.tau * 150.0 * (t + i / sr))
            for i in range(n)
        ]
        det.feed_pcm_mono(ch, sr, t)
        t += dt
    assert det.is_music_playing is True


def test_youtube_speech_over_quiet_background_music_is_ignored() -> None:
    import random

    rng = random.Random(7)
    det = BeatDetector()
    sr = 8000
    dt = 0.04
    cn = int(sr * dt)
    bp = 60.0 / 135.0

    bursts: list[tuple[float, float]] = []
    cur = 0.2
    while cur < 12.0:
        for _ in range(rng.randint(3, 6)):
            bursts.append((cur, rng.uniform(0.11, 0.20)))
            cur += rng.uniform(0.20, 0.42)
        cur += rng.uniform(0.45, 0.95)

    for f in range(300):
        t0 = f * dt
        ch = []
        for i in range(cn):
            t = t0 + i / sr
            env = max((math.sin(math.pi * (t - b) / d) for b, d in bursts if 0.0 <= t - b < d), default=0.0)
            voice = env * (0.09 * math.sin(math.tau * 120.0 * t) + 0.22 * math.sin(math.tau * 480.0 * t) + 0.14 * math.sin(math.tau * 1250.0 * t))
            bgm = 0.015 * math.sin(math.tau * 75.0 * t) + 0.045 * (math.exp(-(t % bp) / 0.045) if (t % bp) < 0.12 else 0.0) * math.sin(math.tau * 65.0 * t)
            ch.append(voice + bgm + 0.002 * math.sin(math.tau * 60.0 * t))
        assert det.feed_pcm_mono(ch, sr, t0) is False


def test_fast_startup_latency_under_1_2_seconds() -> None:
    det = BeatDetector()
    sr = 6000
    dt = 0.04
    t = 0.0
    trig_t = None
    for _ in range(50):  # 2.0s max
        if det.feed_pcm_mono(_make_kick_chunk(t, dt, sr, beat_period=60.0 / 135.0), sr, t):
            trig_t = t
            break
        t += dt
    assert trig_t is not None
    assert trig_t <= 1.25


def _make_voice_over_bgm_chunks(
    duration_sec: float,
    sr: int,
    dt: float,
    bgm_gain: float,
    seed: int = 17,
    with_broll_pauses: bool = True,
) -> list[list[float]]:
    """Synthesize realistic YouTube voiceover (chesty voice + formants) over continuous pop BGM."""
    import random

    rng = random.Random(seed)
    cn = int(round(sr * dt))
    bp = 60.0 / 128.0
    bursts: list[tuple[float, float, float]] = []
    cur = 0.12
    while cur < duration_sec:
        for _ in range(rng.randint(3, 7)):
            bursts.append((cur, rng.uniform(0.09, 0.21), rng.uniform(0.75, 1.25)))
            cur += rng.uniform(0.16, 0.36)
        if with_broll_pauses and rng.random() < 0.35:
            cur += rng.uniform(1.3, 2.1)
        else:
            cur += rng.uniform(0.32, 0.85)

    out: list[list[float]] = []
    bi = 0
    nb = len(bursts)
    for f in range(int(duration_sec / dt)):
        t0 = f * dt
        while bi < nb and bursts[bi][0] + bursts[bi][1] < t0:
            bi += 1
        ch: list[float] = []
        for i in range(cn):
            t = t0 + i / sr
            env = 0.0
            j = bi
            while j < nb and bursts[j][0] <= t:
                b, d, a = bursts[j]
                if t < b + d:
                    e = a * math.sin(math.pi * (t - b) / d)
                    if e > env:
                        env = e
                j += 1
            voice = env * (
                0.15 * math.sin(math.tau * 118.0 * t)
                + 0.22 * math.sin(math.tau * 460.0 * t)
                + 0.15 * math.sin(math.tau * 1200.0 * t)
            )
            ph = t % bp
            kick = 0.28 * (math.exp(-ph / 0.045) if ph < 0.14 else 0.0) * math.sin(math.tau * 65.0 * t)
            sub = 0.10 * math.sin(math.tau * 85.0 * t)
            pad = 0.08 * math.sin(math.tau * 330.0 * t)
            ch.append(voice + bgm_gain * (kick + sub + pad))
        out.append(ch)
    return out


def test_video_voiceover_over_loud_continuous_bgm_and_pauses_is_ignored() -> None:
    sr = 6000
    dt = 0.04
    for bgm_gain in (0.25, 0.38):  # -12 dB and -8 dB continuous pop BGM under narrator + 2s pauses
        det = BeatDetector()  # default 25% threshold
        chunks = _make_voice_over_bgm_chunks(14.0, sr, dt, bgm_gain=bgm_gain, seed=21, with_broll_pauses=True)
        for idx, ch in enumerate(chunks):
            assert det.feed_pcm_mono(ch, sr, idx * dt) is False, f"False trigger on voice+BGM gain={bgm_gain}"


def test_slow_ambient_pad_bgm_without_beats_is_ignored() -> None:
    det = BeatDetector()
    sr = 6000
    dt = 0.04
    cn = int(round(sr * dt))
    for f in range(250):  # 10 seconds of smooth swelling cinematic pad
        t0 = f * dt
        ch = [
            (0.55 + 0.45 * math.sin(math.tau * 0.25 * (t0 + i / sr)))
            * (
                0.09 * math.sin(math.tau * 110.0 * (t0 + i / sr))
                + 0.08 * math.sin(math.tau * 220.0 * (t0 + i / sr))
                + 0.05 * math.sin(math.tau * 330.0 * (t0 + i / sr))
            )
            for i in range(cn)
        ]
        assert det.feed_pcm_mono(ch, sr, t0) is False


def test_vocal_heavy_foreground_pop_music_still_triggers() -> None:
    det = BeatDetector()
    sr = 6000
    dt = 0.04
    cn = int(round(sr * dt))
    bp = 60.0 / 135.0
    trig_t = None
    for f in range(125):  # 5.0 seconds
        t0 = f * dt
        ch = []
        for i in range(cn):
            t = t0 + i / sr
            ph = t % bp
            kick = 0.28 * (math.exp(-ph / 0.045) if ph < 0.14 else 0.0) * math.sin(math.tau * 65.0 * t)
            sub = 0.10 * math.sin(math.tau * 85.0 * t)
            sn_ph = (t + bp * 0.5) % bp
            snare = 0.16 * (math.exp(-sn_ph / 0.03) if sn_ph < 0.08 else 0.0) * math.sin(math.tau * 1800.0 * t)
            pad = 0.08 * math.sin(math.tau * 330.0 * t)
            vocal = 0.14 * (0.65 + 0.35 * math.sin(math.tau * 1.8 * t)) * (
                math.sin(math.tau * 520.0 * t) + 0.6 * math.sin(math.tau * 1040.0 * t)
            )
            ch.append(kick + sub + snare + pad + vocal)
        on = det.feed_pcm_mono(ch, sr, t0)
        if on and trig_t is None:
            trig_t = t0
    assert trig_t is not None and trig_t <= 1.25
    assert det.is_music_playing is True


def test_switching_from_music_to_video_with_bgm_stops_after_hold() -> None:
    det = BeatDetector()
    sr = 6000
    dt = 0.04
    t = 0.0
    # 3.0 seconds of real foreground music -> dancing
    for _ in range(75):
        det.feed_pcm_mono(_make_kick_chunk(t, dt, sr, beat_period=60.0 / 128.0), sr, t)
        t += dt
    assert det.is_music_playing is True

    # Instant cut (no silence) to 7.0 seconds of YouTube commentary over -10 dB BGM
    vid_chunks = _make_voice_over_bgm_chunks(7.0, sr, dt, bgm_gain=0.32, seed=77, with_broll_pauses=False)
    for ch in vid_chunks:
        det.feed_pcm_mono(ch, sr, t)
        t += dt
    assert det.is_music_playing is False


def test_4800hz_60ms_fused_block_api_matches_accuracy_and_idle_flag() -> None:
    """Verify 4.8 kHz 3-filter fast path + 60 ms cadence + zero-copy streaming block API."""
    det = BeatDetector()
    sr = 4800
    dt = 0.06
    t = 0.0
    assert det.is_idle_silent is True

    trig_t = None
    for _ in range(30):  # 1.8s
        mono = _make_kick_chunk(t, dt, sr, beat_period=60.0 / 135.0)
        # Feed scaled 2x (like stereo L+R) and recover via scale=0.5
        det.begin_block(sr)
        det.accumulate_iter((x * 2.0 for x in mono), track_peak=True)
        on = det.finish_block(t, scale=0.5)
        if on and trig_t is None:
            trig_t = t
        t += dt
    assert trig_t is not None and trig_t <= 1.2
    assert det.is_music_playing is True
    assert det.is_idle_silent is False

    # Abrupt silence stops immediately and re-arms is_idle_silent for kernel event sleep
    for _ in range(5):  # 0.30s silence
        det.feed_silence(t)
        t += dt
    assert det.is_music_playing is False
    assert det.is_idle_silent is True
