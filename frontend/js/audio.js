// Japanese audio (Phase 3B). VOICEVOX first, through /api/tts. When VOICEVOX is closed,
// the browser's own Japanese voice is used instead, and the page says so.
import * as api from "./api.js";
import { T } from "./strings.js";

const urls = new Map();   // text -> object URL of VOICEVOX audio already fetched on this page
let current = null;       // what is playing now: { button, audio }

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function setPlaying(button, on) {
  if (!button) return;
  button.classList.toggle("playing", on);
  button.setAttribute("aria-pressed", String(on));
  if (button.classList.contains("play-btn")) button.textContent = on ? "■" : "▶";
}

export function stop() {
  if (current?.audio) current.audio.pause();
  if (window.speechSynthesis) window.speechSynthesis.cancel();
  if (current) setPlaying(current.button, false);
  current = null;
}

async function voicevoxUrl(text) {
  if (!urls.has(text)) {
    const { blob } = await api.tts(text);
    urls.set(text, URL.createObjectURL(blob));
  }
  return urls.get(text);
}

function playUrl(url, mine) {
  return new Promise((resolve, reject) => {
    const audio = new Audio(url);
    mine.audio = audio;
    audio.onended = resolve;
    audio.onpause = resolve;              // stop() pauses it
    audio.onerror = () => reject(new Error("audio playback failed"));
    audio.play().catch(reject);
  });
}

function japaneseVoice() {
  const voices = window.speechSynthesis ? window.speechSynthesis.getVoices() : [];
  return voices.find((v) => (v.lang || "").toLowerCase().startsWith("ja"));
}

function speakWithBrowser(text) {
  return new Promise((resolve, reject) => {
    const voice = japaneseVoice();
    if (!voice) {
      reject(new Error("no Japanese browser voice"));
      return;
    }
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.rate = 0.9;
    utterance.onend = resolve;
    utterance.onerror = resolve;          // also fires when stop() cancels it
    window.speechSynthesis.speak(utterance);
  });
}

// Plays text and returns which engine was used: "voicevox", "browser", "none" or "stopped".
export async function speak(text, button) {
  stop();
  const mine = { button, audio: null };
  current = mine;
  setPlaying(button, true);
  try {
    try {
      const url = await voicevoxUrl(text);
      if (current !== mine) return "stopped";
      await playUrl(url, mine);
      showCredit();
      return "voicevox";
    } catch {
      if (current !== mine) return "stopped";
      try {
        await speakWithBrowser(text);
        return "browser";
      } catch {
        return "none";
      }
    }
  } finally {
    if (current === mine) {
      setPlaying(button, false);
      current = null;
    }
  }
}

function engineNote(node, engine) {
  node.textContent = engine === "browser" ? T.audio.browserVoice
    : engine === "none" ? T.audio.noVoice : "";
  node.hidden = !node.textContent;
}

// ▶ button for a whole sentence (the sentence card).
export function playButton(text) {
  const wrap = el("span", "audio");
  const button = el("button", "play-btn", "▶");
  button.type = "button";
  button.title = T.audio.play;
  button.setAttribute("aria-label", `${T.audio.play}: ${text}`);
  const note = el("small", "audio-note");
  note.hidden = true;
  button.addEventListener("click", async () => {
    if (button.classList.contains("playing")) {
      stop();
      return;
    }
    engineNote(note, await speak(text, button));
  });
  wrap.append(button, note);
  return wrap;
}

// Japanese text inside a hint: click to hear it and see its romaji.
export function japaneseRun(text) {
  const wrap = el("span", "ja-run-wrap");
  const button = el("button", "ja-run", text);
  button.type = "button";
  button.lang = "ja";
  button.title = T.audio.runTitle;
  const romaji = el("small", "ja-romaji");
  romaji.hidden = true;
  const note = el("small", "audio-note");
  note.hidden = true;
  button.addEventListener("click", async () => {
    if (button.classList.contains("playing")) {
      stop();
      return;
    }
    if (romaji.hidden) {
      romaji.hidden = false;
      romaji.textContent = "…";
      api.annotate([text])
        .then((data) => { romaji.textContent = `${data.items[0].romaji} (${T.audio.auto})`; })
        .catch(() => { romaji.hidden = true; });
    }
    engineNote(note, await speak(text, button));
  });
  wrap.append(button, romaji, note);
  return wrap;
}

// VOICEVOX terms ask for a credit line naming the voice ("VOICEVOX:<name>").
let creditShown = false;

export async function showCredit() {
  if (creditShown) return;
  try {
    const data = await api.ttsSpeakers();
    if (!data.credit) return;
    const node = document.getElementById("tts-credit");
    node.textContent = T.audio.credit(data.credit);
    node.hidden = false;
    creditShown = true;
  } catch {
    // VOICEVOX closed: no credit needed, because no VOICEVOX audio is played
  }
}
