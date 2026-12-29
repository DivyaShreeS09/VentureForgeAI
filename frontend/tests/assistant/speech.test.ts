import { describe, expect, it } from "vitest";
import { languageOf, localVoices, speakable } from "../../src/components/assistant/speech";
import { blank, removeRow, setCell } from "../../src/components/execution/executionEdit";

const voice = (lang: string, localService: boolean) =>
  ({ lang, localService, name: lang }) as SpeechSynthesisVoice;

describe("spoken replies", () => {
  it("picks the language from the script", () => {
    expect(languageOf("Break-even is 40 cups")).toBe("en");
    expect(languageOf("नमस्ते")).toBe("hi");
    expect(languageOf("வணக்கம்")).toBe("ta");
  });

  it("never uses a voice that sends text to an online service", () => {
    expect(localVoices([voice("hi-IN", false), voice("en-US", true)], "hi")).toEqual([]);
    const usable = localVoices([voice("en-IN", false), voice("en-US", true)], "en");
    expect(usable.map((v) => v.lang)).toEqual(["en-US"]);
  });

  it("does not read markdown marks", () => {
    expect(speakable("**Bold** [link](http://x) `code`")).toBe("Bold link code");
  });
});

describe("execution record edits", () => {
  it("numbers new rows and drops links to a removed task", () => {
    let doc = blank();
    doc = { ...doc, tasks: [blank("tasks", doc)] };
    doc = { ...doc, tasks: [...doc.tasks, blank("tasks", doc)] };
    doc = setCell(doc, "tasks", 1, "depends_on", ["task-1"], "tasks");
    expect(doc.tasks.map((t) => t.id)).toEqual(["task-1", "task-2"]);
    expect(removeRow(doc, "tasks", 0).tasks[0].depends_on).toEqual([]);
  });
});
