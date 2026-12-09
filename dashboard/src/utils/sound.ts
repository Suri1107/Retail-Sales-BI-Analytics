export type SoundKind = 'click' | 'droplet' | 'toggle' | 'success';

class SubtleSoundEngine {
  private ctx: AudioContext | null = null;
  private lastPlayedAt = 0;
  private activeNodes: AudioNode[] = [];
  private readonly minIntervalMs = 75;

  private getOrResumeContext(): AudioContext | null {
    if (typeof window === 'undefined') return null;
    const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return null;

    if (!this.ctx) {
      this.ctx = new AudioCtx();
    }
    if (this.ctx.state === 'suspended') {
      // Must be invoked during a user gesture; ignore if browser blocks autoplay
      this.ctx.resume().catch(() => {});
    }
    return this.ctx.state === 'running' || this.ctx.state === 'suspended' ? this.ctx : null;
  }

  private stopActiveNodes(): void {
    for (const node of this.activeNodes) {
      try {
        if ('stop' in node && typeof (node as OscillatorNode).stop === 'function') {
          (node as OscillatorNode).stop();
        }
        node.disconnect();
      } catch {
        // Ignore already-stopped nodes
      }
    }
    this.activeNodes = [];
  }

  public play(kind: SoundKind = 'click', enabled = true): void {
    if (!enabled) return;

    const nowMs = typeof performance !== 'undefined' ? performance.now() : Date.now();
    if (nowMs - this.lastPlayedAt < this.minIntervalMs) {
      return; // Prevent rapid overlapping sounds
    }

    try {
      const ctx = this.getOrResumeContext();
      if (!ctx) return;

      this.lastPlayedAt = nowMs;
      this.stopActiveNodes();

      const t0 = ctx.currentTime;

      if (kind === 'droplet') {
        // Soft water-droplet upward pitch sweep
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(520, t0);
        osc.frequency.exponentialRampToValueAtTime(860, t0 + 0.055);

        gain.gain.setValueAtTime(0.001, t0);
        gain.gain.linearRampToValueAtTime(0.042, t0 + 0.008);
        gain.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.068);

        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(t0);
        osc.stop(t0 + 0.072);
        this.activeNodes.push(osc, gain);
        return;
      }

      if (kind === 'toggle') {
        // Crisp light micro-tap for toggles and switches
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(640, t0);
        osc.frequency.exponentialRampToValueAtTime(740, t0 + 0.032);

        gain.gain.setValueAtTime(0.001, t0);
        gain.gain.linearRampToValueAtTime(0.032, t0 + 0.006);
        gain.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.045);

        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(t0);
        osc.stop(t0 + 0.05);
        this.activeNodes.push(osc, gain);
        return;
      }

      if (kind === 'success') {
        // Soft two-note ascending confirmation chime
        const freqs = [523.25, 659.25];
        freqs.forEach((f, idx) => {
          const start = t0 + idx * 0.055;
          const osc = ctx.createOscillator();
          const gain = ctx.createGain();
          osc.type = 'sine';
          osc.frequency.setValueAtTime(f, start);

          gain.gain.setValueAtTime(0.001, start);
          gain.gain.linearRampToValueAtTime(0.04, start + 0.01);
          gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.14);

          osc.connect(gain);
          gain.connect(ctx.destination);
          osc.start(start);
          osc.stop(start + 0.15);
          this.activeNodes.push(osc, gain);
        });
        return;
      }

      // Default 'click': soft digital click
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'triangle';
      osc.frequency.setValueAtTime(420, t0);
      osc.frequency.exponentialRampToValueAtTime(590, t0 + 0.035);

      gain.gain.setValueAtTime(0.001, t0);
      gain.gain.linearRampToValueAtTime(0.036, t0 + 0.005);
      gain.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.045);

      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(t0);
      osc.stop(t0 + 0.05);
      this.activeNodes.push(osc, gain);
    } catch {
      // Safe no-op if browser blocks Web Audio
    }
  }
}

export const soundEngine = new SubtleSoundEngine();
