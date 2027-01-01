import { act } from "@testing-library/react";
import { onTestFinished, vi } from "vitest";

let start = Date.now();

/**
 * The clock of the test until it ends, for what begins or rests after a time: real seconds decide
 * nothing. Each test begins an hour later than the one before, because the window keeps when
 * somebody last typed. `runs` lets it run on by itself as well, which a page needs to load.
 */
export function testClock({ runs = false } = {}) {
  vi.useFakeTimers({ now: start += 3_600_000, shouldAdvanceTime: runs });
  onTestFinished(() => { vi.useRealTimers(); });
}

export const later = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
