import { act, renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { INFERENCE_STATUS_POLL_MS, useInferenceStatus } from './useInferenceStatus';
import { getInferenceStatus } from '../services/chat';
import type { InferenceStatus } from '../types/chat';

vi.mock('../services/chat', () => ({ getInferenceStatus: vi.fn() }));

const mockedGet = vi.mocked(getInferenceStatus);

const background: InferenceStatus = {
  active: 'background',
  background_kind: 'summary',
  foreground_waiting: false,
  foreground_phase: null,
  model_status: 'ready',
};
const foreground: InferenceStatus = {
  active: 'foreground',
  background_kind: null,
  foreground_waiting: false,
  foreground_phase: 'thinking',
  model_status: 'ready',
};
const idle: InferenceStatus = {
  active: null,
  background_kind: null,
  foreground_waiting: false,
  foreground_phase: null,
  model_status: 'ready',
};

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

describe('useInferenceStatus', () => {
  it('fetches immediately and then again on the poll interval', async () => {
    mockedGet.mockResolvedValueOnce(background).mockResolvedValue(idle);
    const { result } = renderHook(() => useInferenceStatus());
    await act(async () => {});
    expect(result.current.status).toEqual(background);
    expect(result.current.online).toBe(true);

    await act(async () => {
      vi.advanceTimersByTime(INFERENCE_STATUS_POLL_MS);
    });
    expect(mockedGet).toHaveBeenCalledTimes(2);
    expect(result.current.status).toEqual(idle);
  });

  it('keeps the last known status when a poll fails', async () => {
    mockedGet.mockResolvedValueOnce(background).mockRejectedValueOnce(new Error('down'));
    const { result } = renderHook(() => useInferenceStatus());
    await act(async () => {});
    expect(result.current.status).toEqual(background);
    expect(result.current.online).toBe(true);

    await act(async () => {
      vi.advanceTimersByTime(INFERENCE_STATUS_POLL_MS);
    });
    expect(result.current.status).toEqual(background);
    expect(result.current.online).toBe(true);
  });

  it('stays null when the first poll fails', async () => {
    mockedGet.mockRejectedValue(new Error('down'));
    const { result } = renderHook(() => useInferenceStatus());
    await act(async () => {});
    expect(result.current.status).toBeNull();
    expect(result.current.online).toBeNull();
  });

  it('reports offline after three failed polls and recovers on the next success', async () => {
    mockedGet.mockRejectedValue(new Error('offline'));
    const { result } = renderHook(() => useInferenceStatus());
    await act(async () => {});
    expect(result.current.online).toBeNull();
    expect(result.current.status).toBeNull();

    await act(async () => {
      vi.advanceTimersByTime(INFERENCE_STATUS_POLL_MS);
    });
    expect(result.current.online).toBeNull();

    await act(async () => {
      vi.advanceTimersByTime(INFERENCE_STATUS_POLL_MS);
    });
    expect(result.current.online).toBe(false);
    expect(result.current.status).toBeNull();

    mockedGet.mockResolvedValue(idle);
    await act(async () => {
      vi.advanceTimersByTime(INFERENCE_STATUS_POLL_MS);
    });
    expect(result.current.online).toBe(true);
    expect(result.current.status).toEqual(idle);
  });

  it('counts a poll that hits the 5s timeout as a connection failure', async () => {
    // Node's AbortSignal.timeout uses an internal timer that fake
    // timers do not advance, so drive the same 5s deadline ourselves.
    vi.spyOn(AbortSignal, 'timeout').mockImplementation((ms: number) => {
      const controller = new AbortController();
      setTimeout(() => {
        controller.abort(
          new DOMException('The operation was aborted due to timeout', 'TimeoutError'),
        );
      }, ms);
      return controller.signal;
    });
    let calls = 0;
    mockedGet.mockImplementation((signal?: AbortSignal) => {
      calls += 1;
      if (calls > 3) return Promise.resolve(idle);
      return new Promise((_resolve, reject) => {
        if (!signal) {
          reject(new Error('missing signal'));
          return;
        }
        if (signal.aborted) {
          reject(signal.reason);
          return;
        }
        signal.addEventListener('abort', () => reject(signal.reason), { once: true });
      });
    });
    const { result } = renderHook(() => useInferenceStatus());
    await act(async () => {});
    expect(result.current.online).toBeNull();

    const advance = async (ms: number) => {
      await act(async () => {
        await vi.advanceTimersByTimeAsync(ms);
      });
    };
    // Each hung poll is aborted by its own 5s timeout. The interval is
    // 4s, so the next attempt starts 3s after the previous one gives up.
    await advance(5_000);
    expect(result.current.online).toBeNull();
    await advance(3_000 + 5_000);
    expect(result.current.online).toBeNull();
    await advance(3_000 + 5_000);
    expect(result.current.online).toBe(false);
    expect(result.current.status).toBeNull();

    await advance(INFERENCE_STATUS_POLL_MS);
    expect(result.current.online).toBe(true);
    expect(result.current.status).toEqual(idle);
  });

  it('polls again as soon as version changes without clearing online first', async () => {
    let release: (value: InferenceStatus) => void = () => {};
    mockedGet.mockResolvedValueOnce(idle).mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          release = resolve;
        }),
    );
    const { result, rerender } = renderHook(
      ({ version }: { version: number }) => useInferenceStatus({ version }),
      { initialProps: { version: 0 } },
    );
    await act(async () => {});
    expect(mockedGet).toHaveBeenCalledTimes(1);
    expect(result.current.online).toBe(true);

    rerender({ version: 1 });
    await act(async () => {});
    expect(mockedGet).toHaveBeenCalledTimes(2);
    expect(result.current.online).toBe(true);
    expect(result.current.status).toEqual(idle);

    await act(async () => {
      release(background);
    });
    expect(result.current.status).toEqual(background);
    expect(result.current.online).toBe(true);
  });
});

describe('useInferenceStatus onForegroundSettled', () => {
  it('fires once when a foreground turn settles back to idle', async () => {
    const onForegroundSettled = vi.fn();
    mockedGet.mockResolvedValueOnce(foreground).mockResolvedValue(idle);
    renderHook(() => useInferenceStatus({ onForegroundSettled }));
    await act(async () => {});
    expect(onForegroundSettled).not.toHaveBeenCalled();

    await act(async () => {
      vi.advanceTimersByTime(INFERENCE_STATUS_POLL_MS);
    });
    expect(onForegroundSettled).toHaveBeenCalledTimes(1);

    await act(async () => {
      vi.advanceTimersByTime(INFERENCE_STATUS_POLL_MS);
    });
    expect(onForegroundSettled).toHaveBeenCalledTimes(1);
  });

  it('still fires when background work runs between the turn and idle', async () => {
    const onForegroundSettled = vi.fn();
    mockedGet
      .mockResolvedValueOnce(foreground)
      .mockResolvedValueOnce(background)
      .mockResolvedValue(idle);
    renderHook(() => useInferenceStatus({ onForegroundSettled }));
    await act(async () => {});
    await act(async () => {
      vi.advanceTimersByTime(INFERENCE_STATUS_POLL_MS);
    });
    expect(onForegroundSettled).not.toHaveBeenCalled();

    await act(async () => {
      vi.advanceTimersByTime(INFERENCE_STATUS_POLL_MS);
    });
    expect(onForegroundSettled).toHaveBeenCalledTimes(1);
  });

  it('does not fire for background-only activity', async () => {
    const onForegroundSettled = vi.fn();
    mockedGet.mockResolvedValueOnce(background).mockResolvedValue(idle);
    renderHook(() => useInferenceStatus({ onForegroundSettled }));
    await act(async () => {});
    await act(async () => {
      vi.advanceTimersByTime(INFERENCE_STATUS_POLL_MS);
    });
    expect(onForegroundSettled).not.toHaveBeenCalled();
  });

  it('fires again when a later foreground turn settles', async () => {
    const onForegroundSettled = vi.fn();
    mockedGet
      .mockResolvedValueOnce(foreground)
      .mockResolvedValueOnce(idle)
      .mockResolvedValueOnce(foreground)
      .mockResolvedValue(idle);
    renderHook(() => useInferenceStatus({ onForegroundSettled }));
    await act(async () => {});
    for (let i = 0; i < 3; i += 1) {
      await act(async () => {
        vi.advanceTimersByTime(INFERENCE_STATUS_POLL_MS);
      });
    }
    expect(onForegroundSettled).toHaveBeenCalledTimes(2);
  });
});
