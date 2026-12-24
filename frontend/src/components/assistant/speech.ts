/** Spoken replies use only voices installed on this computer. Browser voices that send the text
 * to an online service (`localService` false) are never used. */
export function languageOf(text: string): "hi" | "ta" | "en" {
  if (/[஀-௿]/.test(text)) return "ta";
  if (/[ऀ-ॿ]/.test(text)) return "hi";
  return "en";
}

export function localVoices(voices: SpeechSynthesisVoice[], language: string): SpeechSynthesisVoice[] {
  return voices.filter((v) => v.localService && v.lang.toLowerCase().startsWith(language));
}

/** Markdown marks are not read aloud. */
export function speakable(text: string): string {
  return text.replace(/```[\s\S]*?```/g, " ").replace(/[*_`#>|]/g, "").replace(/\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/\s+/g, " ").trim();
}

/** The part of the browser's own speech recognition used here; TypeScript has no types for it. */
export interface Recognition {
  lang: string;
  continuous: boolean;
  processLocally?: boolean;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}
interface RecognitionClass {
  new (): Recognition;
  available?(options: { langs: string[]; processLocally: boolean }): Promise<string>;
}
export function browserRecognition(): RecognitionClass | undefined {
  const w = window as { SpeechRecognition?: RecognitionClass; webkitSpeechRecognition?: RecognitionClass };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
}
