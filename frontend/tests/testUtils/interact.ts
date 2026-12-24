import { fireEvent } from "@testing-library/react";

/** Minimal stand-ins for user-event: set a field's value, or click a control. */
export const userEvent = {
  type: async (element: HTMLElement, text: string) => {
    fireEvent.change(element, { target: { value: text } });
  },
  click: async (element: HTMLElement) => {
    fireEvent.click(element);
  },
};
