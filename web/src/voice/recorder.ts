// Records one spoken answer. It ends by itself after a short silence, and the microphone is released every time.

import { VoiceError } from './provider';

interface Options {
  signal: AbortSignal;
  done: AbortSignal;
  onLevel: (level: number) => void;
}

/** Louder than this counts as speech, as the mean deviation of the wave from 0 to 1. */
const SPEECH = 0.02;
const SILENCE_MS = 1300;
const WAIT_MS = 7000;
const LONGEST_MS = 25_000;

/** When an answer is over: after speech followed by silence, after waiting in vain, or when it gets too long. */
export function endOfSpeech(): (level: number, now: number) => 'go' | 'end' | 'nothing' {
  let start: number | null = null;
  let last: number | null = null;
  return (level, now) => {
    start ??= now;
    if (level > SPEECH) last = now;
    if (last === null) return now - start > WAIT_MS ? 'nothing' : 'go';
    return now - last > SILENCE_MS || now - start > LONGEST_MS ? 'end' : 'go';
  };
}

export async function record({ signal, done, onLevel }: Options): Promise<Blob | null> {
  if (!navigator.mediaDevices || typeof MediaRecorder === 'undefined') throw new VoiceError('no_microphone');
  let stream: MediaStream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } });
  } catch (error) {
    throw new VoiceError((error as Error).name === 'NotAllowedError' ? 'denied' : 'no_microphone');
  }
  const context = new AudioContext();
  try {
    const analyser = context.createAnalyser();
    context.createMediaStreamSource(stream).connect(analyser);
    const wave = new Uint8Array(analyser.fftSize);
    const recorder = new MediaRecorder(stream);
    const pieces: Blob[] = [];
    recorder.ondataavailable = ({ data }) => pieces.push(data);
    const stopped = new Promise<void>((resolve) => (recorder.onstop = () => resolve()));
    recorder.start();
    const over = endOfSpeech();
    let state = 'go';
    while (state === 'go' && !signal.aborted && !done.aborted) {
      await new Promise((resolve) => setTimeout(resolve, 60));
      analyser.getByteTimeDomainData(wave);
      const level = wave.reduce((sum, value) => sum + Math.abs(value - 128), 0) / wave.length / 128;
      onLevel(Math.min(1, level * 8));
      state = over(level, performance.now());
    }
    recorder.stop();
    await stopped;
    return signal.aborted || state === 'nothing' ? null : new Blob(pieces, { type: recorder.mimeType || 'audio/webm' });
  } finally {
    stream.getTracks().forEach((track) => track.stop());
    void context.close();
  }
}
