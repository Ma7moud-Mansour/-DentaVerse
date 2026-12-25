import { useCallback, useEffect, useRef, useState } from "react";

const FRAME_MS = 40;
const PREROLL = 400 / FRAME_MS;
const HANGOVER = 900 / FRAME_MS;
const LONGEST = 20000 / FRAME_MS;

/**
 * Decides which microphone frames are speech, so a quiet room sends nothing at all. Follows the
 * room's own noise level, keeps a little audio from before the first word, and treats very long
 * "speech" (a fan, music) as the new noise level.
 */
export function createSpeechGate() {
  let noise = 0.004,
    open = false,
    loud = 0,
    quiet = 0,
    length = 0,
    before = [];
  function close() {
    open = false;
    loud = quiet = length = 0;
    before = [];
  }
  return {
    push(frame) {
      let sum = 0;
      for (const v of frame) sum += v * v;
      const level = Math.sqrt(sum / frame.length);
      if (!open) {
        const speech = level > Math.max(0.008, noise * 3);
        if (!speech) noise += (level - noise) * (level < noise ? 0.3 : 0.03);
        loud = speech ? loud + 1 : 0;
        before.push(frame);
        if (before.length > PREROLL) before.shift();
        if (loud < 2) return { frames: [], ended: false };
        open = true;
        quiet = length = 0;
        const frames = before;
        before = [];
        return { frames, ended: false };
      }
      length++;
      quiet = level > Math.max(0.006, noise * 2) ? 0 : quiet + 1;
      const stuck = length >= LONGEST;
      if (stuck) noise = level;
      const ended = stuck || quiet >= HANGOVER;
      if (ended) close();
      return { frames: [frame], ended };
    },
    /** Forget the current phrase. Returns whether one was being sent. */
    reset() {
      const wasOpen = open;
      close();
      return wasOpen;
    },
  };
}

export function toPcm16(frame) {
  const out = new Int16Array(frame.length);
  for (let i = 0; i < frame.length; i++)
    out[i] = Math.max(-1, Math.min(1, frame[i])) * 32767;
  return out;
}

/** Plays the assistant's 24 kHz PCM chunks back to back. */
function createPlayer() {
  const context = new AudioContext({ sampleRate: 24000 });
  const sources = new Set();
  let end = 0;
  return {
    context,
    play(data) {
      const pcm = new Int16Array(data);
      if (!pcm.length) return;
      const buffer = context.createBuffer(1, pcm.length, 24000);
      const channel = buffer.getChannelData(0);
      for (let i = 0; i < pcm.length; i++) channel[i] = pcm[i] / 32768;
      const source = context.createBufferSource();
      source.buffer = buffer;
      source.connect(context.destination);
      source.onended = () => sources.delete(source);
      sources.add(source);
      end = Math.max(end, context.currentTime + 0.05);
      source.start(end);
      end += buffer.duration;
    },
    stop() {
      for (const source of sources) source.stop();
      sources.clear();
      end = 0;
    },
    // Includes a short tail for the sound still in the room.
    speaking: () => end > 0 && context.currentTime < end + 0.3,
  };
}

const OFF_KEY = "dv-voice-off";

/**
 * Microphone and speaker for the voice assistant.
 * phase: off | asking | denied | tap | listening | speaking
 * link: idle | connecting | live | key | quota | offline | busy
 */
export function useVoiceAssistant(available, narrating) {
  const [on, setOn] = useState(() => sessionStorage.getItem(OFF_KEY) !== "1");
  const [phase, setPhase] = useState("off");
  const [link, setLink] = useState("idle");
  const [captions, setCaptions] = useState({ learner: "", assistant: "" });
  const [hearing, setHearing] = useState(false);
  const narration = useRef(narrating);
  narration.current = narrating;
  const turnOn = useCallback((value) => {
    sessionStorage.setItem(OFF_KEY, value ? "0" : "1");
    setOn(value);
  }, []);

  useEffect(() => {
    if (!available || !on) return undefined;
    let stopped = false,
      stream,
      capture,
      player,
      socket,
      retry,
      timer,
      fade,
      fresh = true;
    const gate = createSpeechGate();
    const ready = () => socket?.readyState === WebSocket.OPEN;
    const endPhrase = () => {
      setHearing(false);
      if (ready()) socket.send("speech_end");
    };

    function connect() {
      if (stopped) return;
      socket = new WebSocket(
        `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/assistant`,
      );
      socket.binaryType = "arraybuffer";
      socket.onmessage = ({ data }) => {
        if (stopped) return;
        if (typeof data !== "string") {
          player.play(data);
          return;
        }
        const message = JSON.parse(data);
        if (message.type === "link") setLink(message.status);
        else if (message.type === "interrupted") player.stop();
        else if (message.type === "stop_listening") turnOn(false);
        else if (message.type === "turn_end") {
          fresh = true;
          clearTimeout(fade);
          fade = setTimeout(
            () => setCaptions({ learner: "", assistant: "" }),
            9000,
          );
        } else if (message.type === "caption") {
          const start = fresh;
          fresh = false;
          clearTimeout(fade);
          setCaptions((old) => {
            const base = start ? { learner: "", assistant: "" } : old;
            return {
              ...base,
              [message.who]: (base[message.who] + message.text).slice(-300),
            };
          });
        }
      };
      socket.onclose = () => {
        if (!stopped) retry = setTimeout(connect, 3000);
      };
    }

    function onFrame({ data }) {
      // The assistant and the laptop's own narration must never hear themselves.
      if (player.speaking() || narration.current) {
        if (gate.reset()) endPhrase();
        return;
      }
      const { frames, ended } = gate.push(data);
      if (frames.length) setHearing(true);
      if (ready()) for (const frame of frames) socket.send(toPcm16(frame));
      if (ended) endPhrase();
    }

    const wake = () => {
      capture?.resume();
      player?.context.resume();
    };

    async function start() {
      setPhase("asking");
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            channelCount: 1,
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        });
      } catch {
        if (!stopped) setPhase("denied");
        return;
      }
      if (stopped) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      capture = new AudioContext({ sampleRate: 16000 });
      player = createPlayer();
      await capture.audioWorklet.addModule("/voice-capture.js");
      if (stopped) return;
      const node = new AudioWorkletNode(capture, "voice-capture");
      node.port.onmessage = onFrame;
      capture.createMediaStreamSource(stream).connect(node);
      connect();
      wake();
      timer = setInterval(() => {
        // Some browsers hold sound back until the page is touched once.
        const held =
          capture.state !== "running" || player.context.state !== "running";
        setPhase(held ? "tap" : player.speaking() ? "speaking" : "listening");
      }, 150);
    }
    start();
    window.addEventListener("pointerdown", wake);
    window.addEventListener("keydown", wake);
    return () => {
      stopped = true;
      clearTimeout(retry);
      clearTimeout(fade);
      clearInterval(timer);
      window.removeEventListener("pointerdown", wake);
      window.removeEventListener("keydown", wake);
      stream?.getTracks().forEach((track) => track.stop());
      capture?.close();
      player?.context.close();
      socket?.close();
      setPhase("off");
      setLink("idle");
      setHearing(false);
    };
  }, [available, on, turnOn]);

  return {
    available,
    on,
    phase,
    link,
    hearing,
    captions,
    active: available && on && ["listening", "speaking"].includes(phase),
    start: () => turnOn(true),
    stop: () => turnOn(false),
  };
}
