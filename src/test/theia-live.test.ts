import { describe, expect, it } from "vitest";
import { toPcm16, toSocketUrl } from "@/lib/theia-live";

describe("Theia live demo helpers", () => {
  it("turns a server address into the WebSocket URL", () => {
    expect(toSocketUrl("abc.trycloudflare.com")).toBe("wss://abc.trycloudflare.com/ws");
    expect(toSocketUrl(" https://abc.trycloudflare.com/ ")).toBe("wss://abc.trycloudflare.com/ws");
    expect(toSocketUrl("http://localhost:8000")).toBe("ws://localhost:8000/ws");
  });

  it("converts microphone audio to 16 kHz 16-bit samples", () => {
    const second = new Float32Array(48000).fill(0.5); // one second at 48 kHz
    const pcm = toPcm16(second, 48000);
    expect(pcm.length).toBe(16000);
    expect(pcm[0]).toBe(Math.floor(0.5 * 0x7fff));
    expect(toPcm16(new Float32Array([2, -2, 2]), 16000)).toEqual(
      new Int16Array([0x7fff, -0x8000, 0x7fff]),
    );
  });
});
