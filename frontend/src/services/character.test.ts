import { afterEach, describe, expect, it, vi } from 'vitest';
import { DEFAULT_SPRITE } from '../lib/spriteLayers';
import { apiUrl } from './api';
import { getCharacterLayers } from './character';

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('getCharacterLayers', () => {
  it('resolves layer URLs against the backend API origin', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify(DEFAULT_SPRITE), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    );

    const layers = await getCharacterLayers();

    expect(layers.root).toBe(apiUrl('/api/character/assets'));
  });

  it('fills defaults for a character without a sprite definition', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({ root: '/api/character/assets', available: false, vrm_available: true }),
          {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          },
        ),
      ),
    );

    const layers = await getCharacterLayers();

    expect(layers.vrm_available).toBe(true);
    expect(layers.emotions).toEqual({});
    expect(layers.blink).toEqual(DEFAULT_SPRITE.blink);
    expect(layers.eyes_left).toBeUndefined();
  });
});
