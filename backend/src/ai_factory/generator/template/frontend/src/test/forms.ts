import { fireEvent, waitFor, within } from "@testing-library/react";
import type { UserEvent } from "@testing-library/user-event";
import { expect } from "vitest";

/** Set the control labelled `label`, whatever its type. */
export async function setField(
  user: UserEvent,
  container: HTMLElement,
  label: string,
  value: string | boolean,
) {
  const control = within(container).getByLabelText<HTMLInputElement>(label);
  if (typeof value === "boolean") {
    if (control.checked !== value) await user.click(control);
  } else if (control.tagName === "SELECT") {
    // The options may still be on their way from the API.
    await waitFor(() => expect(control.querySelector(`option[value="${value}"]`)).not.toBeNull());
    await user.selectOptions(control, value);
  } else {
    fireEvent.change(control, { target: { value } });
  }
}
