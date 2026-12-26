import type { Recorder, RecorderChange } from "./recorder";

// Shows the recorder on the bottom screen and carries out what is asked there or with a screen button.
export class RecorderBridge {
  private reported = "";
  private handled = 0;
  private error = "";

  constructor(private recorder: Recorder, private report: (state: Record<string, unknown>) => Promise<unknown>, private failed: (error: unknown) => string) {}

  update(changes: RecorderChange[] | undefined): void {
    this.recorder.applyDefaults();
    for (const change of changes ?? []) {
      const seq = change.seq ?? 0;
      this.recorder.apply(change)
        .then(() => { this.error = ""; }, (error) => { this.error = this.failed(error); })
        .finally(() => this.send());
      // A save takes seconds; the state shows its progress.
      this.handled = Math.max(this.handled, seq);
    }
    this.send();
  }

  private send(): void {
    const state = { available: this.recorder.available(), handled: this.handled, error: this.error, ...this.recorder.state() };
    const text = JSON.stringify(state);
    if (text === this.reported) return;
    this.reported = text;
    this.report(state).catch(() => { this.reported = ""; });
  }
}
