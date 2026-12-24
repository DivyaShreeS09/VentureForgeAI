/** Undo and redo over any document type. Edits are pure functions, so history is a list. */
export interface History<T> { past: T[]; present: T; future: T[] }
export const begin = <T,>(doc: T): History<T> => ({ past: [], present: doc, future: [] });
export const commit = <T,>(h: History<T>, doc: T): History<T> => ({ past: [...h.past.slice(-99), h.present], present: doc, future: [] });
export const undo = <T,>(h: History<T>): History<T> => (h.past.length ? { past: h.past.slice(0, -1), present: h.past[h.past.length - 1], future: [h.present, ...h.future] } : h);
export const redo = <T,>(h: History<T>): History<T> => (h.future.length ? { past: [...h.past, h.present], present: h.future[0], future: h.future.slice(1) } : h);
