// Procedural WebAudio API FX for Palo Alto Networks PA-3410
// Strictly MUTED by default. Generates 1U 3-fan airflow hum + metallic hot-swap latch click.

export function createAudioController() {
  let muted = true;
  let ctx = null;
  let masterGain = null;
  let fanNoiseFilter = null;
  let fanNoiseGain = null;
  let fanToneOsc = null;
  let fanToneGain = null;
  let currentRpm = 5400;

  function ensureContext() {
    if (ctx) return true;
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return false;

    try {
      ctx = new AudioCtx();
      masterGain = ctx.createGain();
      masterGain.gain.value = muted ? 0.0 : 0.28;
      masterGain.connect(ctx.destination);

      // 1U airflow noise buffer (2s looping)
      const bufSize = ctx.sampleRate * 2;
      const noiseBuf = ctx.createBuffer(1, bufSize, ctx.sampleRate);
      const data = noiseBuf.getChannelData(0);
      let lastOut = 0;
      for (let i = 0; i < bufSize; i++) {
        const white = Math.random() * 2 - 1;
        // Soft pink-ish tilt for realistic 1U fan whoosh
        data[i] = (lastOut + 0.06 * white) / 1.06;
        lastOut = data[i];
      }

      const noiseSrc = ctx.createBufferSource();
      noiseSrc.buffer = noiseBuf;
      noiseSrc.loop = true;

      fanNoiseFilter = ctx.createBiquadFilter();
      fanNoiseFilter.type = "bandpass";
      fanNoiseFilter.frequency.value = 620;
      fanNoiseFilter.Q.value = 0.75;

      fanNoiseGain = ctx.createGain();
      fanNoiseGain.gain.value = 0.35;

      noiseSrc.connect(fanNoiseFilter);
      fanNoiseFilter.connect(fanNoiseGain);
      fanNoiseGain.connect(masterGain);
      noiseSrc.start();

      // Subtle blade-pass whine oscillator
      fanToneOsc = ctx.createOscillator();
      fanToneOsc.type = "triangle";
      fanToneOsc.frequency.value = 210;

      fanToneGain = ctx.createGain();
      fanToneGain.gain.value = 0.035;

      fanToneOsc.connect(fanToneGain);
      fanToneGain.connect(masterGain);
      fanToneOsc.start();

      applyRpmParams(currentRpm);
      return true;
    } catch {
      return false;
    }
  }

  function applyRpmParams(rpm) {
    currentRpm = rpm;
    if (!ctx || !fanNoiseFilter || !fanToneOsc || !fanNoiseGain || !fanToneGain) return;
    const norm = Math.max(0, Math.min(1, (rpm - 4500) / 10500));
    const now = ctx.currentTime;
    fanNoiseFilter.frequency.setTargetAtTime(520 + norm * 1150, now, 0.15);
    fanNoiseGain.gain.setTargetAtTime(0.24 + norm * 0.42, now, 0.15);
    fanToneOsc.frequency.setTargetAtTime(185 + norm * 290, now, 0.15);
    fanToneGain.gain.setTargetAtTime(0.02 + norm * 0.055, now, 0.15);
  }

  function setMuted(nextMuted) {
    muted = Boolean(nextMuted);
    if (!muted) {
      if (ensureContext() && ctx.state === "suspended") {
        ctx.resume().catch(() => {});
      }
    }
    if (ctx && masterGain) {
      masterGain.gain.setTargetAtTime(muted ? 0.0 : 0.28, ctx.currentTime, 0.08);
    }
    return muted;
  }

  function toggleMute() {
    return setMuted(!muted);
  }

  function playLatchClick() {
    if (muted || !ensureContext() || !ctx || !masterGain) return;
    if (ctx.state === "suspended") return;

    const now = ctx.currentTime;
    // Short metallic click transient
    const osc = ctx.createOscillator();
    const clickGain = ctx.createGain();
    osc.type = "square";
    osc.frequency.setValueAtTime(1450, now);
    osc.frequency.exponentialRampToValueAtTime(320, now + 0.032);

    clickGain.gain.setValueAtTime(0.18, now);
    clickGain.gain.exponentialRampToValueAtTime(0.001, now + 0.038);

    osc.connect(clickGain);
    clickGain.connect(masterGain);
    osc.start(now);
    osc.stop(now + 0.045);
  }

  return {
    isMuted: () => muted,
    setMuted,
    toggleMute,
    updateFanRpm: applyRpmParams,
    playLatchClick,
  };
}
