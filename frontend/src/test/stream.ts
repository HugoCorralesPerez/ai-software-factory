import type { EventOut, RunLive } from "../api/types";

/** The part of `EventSource` that the interface uses. The test is the server. */
export class FakeStream extends EventTarget {
  static opened: FakeStream[] = [];
  closed = false;

  constructor(readonly url: string) {
    super();
    FakeStream.opened.push(this);
  }

  static of(path: string): FakeStream {
    const found = this.opened.findLast((stream) => !stream.closed && stream.url.includes(path));
    if (!found) throw new Error(`Nobody listens to ${path}`);
    return found;
  }

  send(name: "log" | "live", data: EventOut | RunLive) {
    this.dispatchEvent(new MessageEvent(name, { data: JSON.stringify(data) }));
  }

  close() {
    this.closed = true;
  }
}
