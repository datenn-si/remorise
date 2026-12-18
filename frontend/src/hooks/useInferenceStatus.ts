import { useEffect, useRef, useState } from 'react';
import { getInferenceStatus } from '../services/chat';
import type { InferenceStatus } from '../types/chat';

export const INFERENCE_STATUS_POLL_MS = 4000;
const CONNECT_FAILURE_LIMIT = 3;
const CONNECT_TIMEOUT_MS = 5000;

export type InferenceStatusOptions = {
  /**
   * Called once each time the status settles back to idle after a
   * foreground turn was seen running. Background work observed in
   * between (for example the finished turn's extraction pass) does not
   * cancel the notification: the foreground turn is over either way.
   */
  onForegroundSettled?: () => void;
  /** Bump to poll again immediately instead of waiting out the interval. */
  version?: number;
};

/**
 * Polls the backend's inference activity while mounted, so the chat page
 * can show the character as thinking while background work is using
 * inference (or a send is queued behind it). The same poll is the
 * connection check: it times out after 5s, goes offline after three
 * failures in a row, and returns online on the next success. A failed
 * poll keeps the last known inference status; only `online` follows the
 * failure count.
 */
export function useInferenceStatus(options?: InferenceStatusOptions): {
  status: InferenceStatus | null;
  online: boolean | null;
} {
  const [status, setStatus] = useState<InferenceStatus | null>(null);
  const [online, setOnline] = useState<boolean | null>(null);
  const settledCallback = useRef(options?.onForegroundSettled);
  settledCallback.current = options?.onForegroundSettled;
  const sawForeground = useRef(false);
  const version = options?.version ?? 0;

  useEffect(() => {
    const abort = new AbortController();
    let failures = 0;
    let inFlight = false;
    let current: InferenceStatus | null = null;
    const poll = async () => {
      if (inFlight) return;
      inFlight = true;
      try {
        const next = await getInferenceStatus(
          AbortSignal.any([abort.signal, AbortSignal.timeout(CONNECT_TIMEOUT_MS)]),
        );
        if (abort.signal.aborted) return;
        failures = 0;
        setOnline(true);
        // Most polls report the same status; writing it back would
        // re-render the whole chat page every two seconds for
        // nothing, so only an actual change reaches the state.
        if (
          current === null ||
          current.active !== next.active ||
          current.background_kind !== next.background_kind ||
          current.foreground_waiting !== next.foreground_waiting ||
          current.foreground_phase !== next.foreground_phase ||
          current.model_status !== next.model_status
        ) {
          current = next;
          setStatus(next);
        }
        if (next.active === 'foreground') {
          sawForeground.current = true;
        } else if (next.active === null && sawForeground.current) {
          sawForeground.current = false;
          settledCallback.current?.();
        }
      } catch {
        // Inference status stays as last reported. The connection flag
        // is the only thing the failure count is allowed to move, and
        // an unmount abort is not a failure.
        if (!abort.signal.aborted && ++failures >= CONNECT_FAILURE_LIMIT) setOnline(false);
      } finally {
        inFlight = false;
      }
    };
    void poll();
    const timer = setInterval(() => void poll(), INFERENCE_STATUS_POLL_MS);
    return () => {
      abort.abort();
      clearInterval(timer);
    };
  }, [version]);

  return { status, online };
}
