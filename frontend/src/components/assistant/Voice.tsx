import { useEffect, useRef, useState } from "react";
import * as api from "../../services/api";
import { useLanguage } from "../../context/LanguageContext";
import { browserRecognition, languageOf, localVoices, speakable, type Recognition } from "./speech";
import { quietButton } from "../planning/ui";

const plain = "min-h-[36px] hover:text-forge-text";
const select = "min-h-[44px] rounded-forge-sm border border-forge-text/[.12] bg-forge-surface-1 px-2 text-forge-2 text-forge-text";

/** Record, transcribe on this computer, and hand the text back to be checked and edited. The public
 * site has no speech model, so there the visitor's own browser may listen instead.
 * Nothing is sent to the assistant until the person presses Send. */
export function VoiceInput({ disabled, onText }: { disabled: boolean; onText: (text: string) => void }) {
  const { t, language: shown } = useLanguage();
  const [status, setStatus] = useState<api.VoiceStatus | null>(null);
  const [language, setLanguage] = useState("auto");
  const [state, setState] = useState<"idle" | "recording" | "working">("idle");
  const [message, setMessage] = useState<string | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const listener = useRef<Recognition | null>(null);
  const discard = useRef(false);

  useEffect(() => {
    void api.voiceStatus().then((s) => {
      setStatus(s);
      if (s.browser) setLanguage(`${shown}-IN`);
    }, () => setStatus(null));
    return () => {
      discard.current = true;
      if (recorder.current?.state === "recording") recorder.current.stop();
      listener.current?.abort();
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps -- the interface language is only the first choice

  const Browser = status?.browser ? browserRecognition() : undefined;
  const listen = async (Listener: NonNullable<typeof Browser>) => {
    setMessage(null);
    discard.current = false;
    setState("recording");
    const r = new Listener();
    r.lang = language;
    r.continuous = true;
    // Keep the audio on the device where the browser can already do that for this language.
    const local = await Listener.available?.({ langs: [language], processLocally: true }).catch(() => "unavailable");
    if (discard.current) return setState("idle"); // cancelled, or left the page, while checking
    if (local === "available") r.processLocally = true;
    let text = "";
    let failure = "";
    r.onresult = (e) => { text = Array.from(e.results, (x) => x[0].transcript.trim()).join(" ").trim(); };
    r.onerror = (e) => { failure = e.error; };
    r.onend = () => {
      listener.current = null;
      setState("idle");
      if (discard.current) return;
      if (text) {
        onText(text);
        setMessage(t("Check the text and correct it before sending."));
      } else if (failure === "not-allowed" || failure === "audio-capture") setMessage(t("The microphone was not allowed or was not found. Check the browser's site permissions."));
      else if (!failure || failure === "no-speech") setMessage(t("No speech was recognised. Try again."));
      else setMessage(t("This browser's speech service did not respond. Please type your message."));
    };
    listener.current = r;
    r.start();
  };

  const start = async () => {
    setMessage(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setMessage(t("This browser cannot record audio. Typing works as usual."));
      return;
    }
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setMessage(t("The microphone was not allowed or was not found. Check the browser's site permissions."));
      return;
    }
    const chunks: Blob[] = [];
    const r = new MediaRecorder(stream);
    r.ondataavailable = (e) => chunks.push(e.data);
    r.onstop = async () => {
      stream.getTracks().forEach((track) => track.stop());
      if (discard.current) return setState("idle");
      setState("working");
      try {
        const result = await api.transcribe(new Blob(chunks, { type: r.mimeType }), language);
        if (result.text) {
          onText(result.text);
          setMessage(t("Check the text and correct it before sending."));
        } else setMessage(t("No speech was recognised. Try again."));
      } catch (e) {
        setMessage(e instanceof api.ApiError && typeof e.detail === "string" ? e.detail : t("Could not transcribe the recording."));
      } finally {
        setState("idle");
      }
    };
    discard.current = false;
    recorder.current = r;
    r.start();
    setState("recording");
  };
  const stop = (cancel: boolean) => {
    discard.current = cancel;
    if (listener.current) return cancel ? listener.current.abort() : listener.current.stop();
    recorder.current?.stop();
  };

  if (!status) return null;
  const usable = status.available || Boolean(Browser);
  const note = Browser ? "Your browser turns speech into text and may send the audio to its own provider. Leave out confidential details." : status.available ? null : status.note;
  return (
    <div className="flex flex-wrap items-center gap-2">
      {state === "idle" && <button type="button" className={quietButton} disabled={disabled || !usable} onClick={() => void (Browser ? listen(Browser) : start())}>{t("Speak")}</button>}
      {state === "recording" && (
        <>
          <button type="button" className={`${quietButton} border-forge-risk`} onClick={() => stop(false)}>● {t("Stop recording")}</button>
          <button type="button" className={quietButton} onClick={() => stop(true)}>{t("Cancel")}</button>
        </>
      )}
      {state === "working" && <span role="status" className="text-forge-1 text-forge-text-secondary">{t("Transcribing on this computer…")}</span>}
      {usable && (
        <label className="text-forge-1 text-forge-text-secondary">
          <span className="sr-only">{t("Spoken language")}</span>
          <select className={`${select} max-w-[14rem]`} value={language} disabled={state !== "idle"} onChange={(e) => setLanguage(e.target.value)}>
            {Object.entries(status.languages).map(([k, v]) => <option key={k} value={k}>{t(v)}</option>)}
          </select>
        </label>
      )}
      {(message || note) && <span role="status" className="basis-full text-forge-1 text-forge-text-tertiary">{message ?? t(note!)}</span>}
    </div>
  );
}

/** Play, pause and stop one reply with a voice installed on this computer. */
export function SpeakControls({ text }: { text: string }) {
  const { t } = useLanguage();
  const synth = typeof window !== "undefined" ? window.speechSynthesis : undefined;
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [state, setState] = useState<"idle" | "playing" | "paused">("idle");
  const [rate, setRate] = useState(1);
  const [name, setName] = useState("");
  const [missing, setMissing] = useState(false);
  const current = useRef<SpeechSynthesisUtterance | null>(null);
  useEffect(() => {
    if (!synth) return;
    const load = () => setVoices(synth.getVoices());
    load();
    synth.addEventListener?.("voiceschanged", load);
    return () => {
      synth.removeEventListener?.("voiceschanged", load);
      if (current.current) synth.cancel();
    };
  }, [synth]);
  if (!synth) return null;
  const language = languageOf(text);
  const usable = localVoices(voices, language);
  const play = (pace = rate, voice = name) => {
    if (!usable.length) return setMissing(true);
    synth.cancel();
    const u = new SpeechSynthesisUtterance(speakable(text));
    u.voice = usable.find((v) => v.name === voice) ?? usable[0];
    u.lang = u.voice.lang;
    u.rate = pace;
    u.onend = u.onerror = () => {
      if (current.current === u) setState("idle");
    };
    current.current = u;
    synth.speak(u);
    setState("playing");
  };
  return (
    <div className="flex flex-wrap items-center gap-x-4">
      {state === "playing" ? (
        <button type="button" className={plain} onClick={() => { synth.pause(); setState("paused"); }}>{t("Pause")}</button>
      ) : (
        <button type="button" className={plain} onClick={() => (state === "paused" ? (synth.resume(), setState("playing")) : play())}>{state === "paused" ? t("Resume reading") : t("Read aloud")}</button>
      )}
      {missing && <span role="status">{t("No voice for this language is installed on this computer, so it is not read aloud.")}</span>}
      {/* The voice and speed appear only while something is being read; a change starts it again. */}
      {state !== "idle" && (
        <>
          <button type="button" className={plain} onClick={() => { current.current = null; synth.cancel(); setState("idle"); }}>{t("Stop reading")}</button>
          {usable.length > 1 && (
            <select aria-label={t("Voice")} className={select} value={name} onChange={(e) => { setName(e.target.value); play(rate, e.target.value); }}>
              {usable.map((v) => <option key={v.name} value={v.name}>{v.name}</option>)}
            </select>
          )}
          <select aria-label={t("Speaking speed")} className={select} value={rate} onChange={(e) => { setRate(Number(e.target.value)); play(Number(e.target.value)); }}>
            {[0.8, 1, 1.2, 1.5].map((r) => <option key={r} value={r}>{r}×</option>)}
          </select>
        </>
      )}
    </div>
  );
}
