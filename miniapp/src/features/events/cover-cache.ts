import { resource } from "../consultations/api/client";
import type { CareerEvent } from "./store";

const maxCount = 24;
const maxBytes = 12 * 1024 * 1024;
type Pending = { controller: AbortController; result: Promise<Blob>; readers: number };

// One instance per authenticated EventsProvider. Object URLs belong to mounted covers.
export class CoverCache {
  private entries = new Map<string, Blob>();
  private pending = new Map<string, Pending>();
  private bytes = 0;

  private remove(key: string) {
    const blob = this.entries.get(key);
    if (!blob) return;
    this.bytes -= blob.size;
    this.entries.delete(key);
  }

  retain(events: CareerEvent[]) {
    const valid = new Set(events.filter(e => e.hasPhoto).map(e => e.id + ":" + e.version));
    for (const key of this.entries.keys()) if (!valid.has(key)) this.remove(key);
    for (const [key, request] of this.pending) {
      if (!valid.has(key)) {
        this.pending.delete(key);
        request.controller.abort();
      }
    }
  }

  private async download(id: string, key: string, signal: AbortSignal) {
    const response = await resource("/api/events?id=" + encodeURIComponent(id), undefined, signal);
    const blob = await response.blob();
    if (blob.type !== "image/webp" || !blob.size) throw new Error("Не удалось загрузить афишу.");
    if (!signal.aborted && blob.size <= maxBytes) {
      while (this.entries.size >= maxCount || this.bytes + blob.size > maxBytes) {
        this.remove(this.entries.keys().next().value!);
      }
      this.entries.set(key, blob);
      this.bytes += blob.size;
    }
    return blob;
  }

  load = async (id: string, version: number, signal: AbortSignal, retry: boolean) => {
    if (signal.aborted) throw new DOMException("Cancelled", "AbortError");
    const key = id + ":" + version;
    const hit = this.entries.get(key);
    if (hit && !retry) {
      this.entries.delete(key);
      this.entries.set(key, hit);
      return hit;
    }
    if (retry) this.remove(key);
    let request = this.pending.get(key);
    if (!request) {
      const controller = new AbortController();
      const result = this.download(id, key, controller.signal).finally(() => {
        if (this.pending.get(key)?.controller === controller) this.pending.delete(key);
      });
      request = { controller, result, readers: 0 };
      this.pending.set(key, request);
    }
    const shared = request;
    shared.readers++;
    const release = () => {
      if (--shared.readers === 0 && this.pending.get(key) === shared) {
        this.pending.delete(key);
        shared.controller.abort();
      }
    };
    signal.addEventListener("abort", release, { once: true });
    try {
      return await shared.result;
    } finally {
      signal.removeEventListener("abort", release);
    }
  };
}
