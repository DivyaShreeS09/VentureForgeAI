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
