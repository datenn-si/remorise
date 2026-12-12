import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { VrmDebugPage } from './VrmDebugPage';
import { useCharacter } from '../hooks/useCharacter';
import { DEFAULT_SPRITE } from '../lib/spriteLayers';
import { updateServerSettings } from '../services/settings';

vi.mock('../hooks/useCharacter', () => ({ useCharacter: vi.fn() }));
vi.mock('../services/settings', () => ({
  getServerSettings: vi.fn().mockResolvedValue({
    sprite_motion_enabled: true,
    sprite_motion_amplitude: 1,
    sprite_motion_speed: 1,
    sprite_motion_overscan: 1.06,
  }),
  updateServerSettings: vi.fn().mockResolvedValue({
    sprite_motion_enabled: true,
    sprite_motion_amplitude: 1,
    sprite_motion_speed: 1,
    sprite_motion_overscan: 1.06,
  }),
}));
vi.mock('../components/character/CharacterVrm', async () => {
  const { createElement, useEffect } = await import('react');
  return {
    CharacterVrm: ({
      emotion,
      expressionOverride,
      onExpressionsLoaded,
    }: {
      emotion?: string | null;
      expressionOverride?: { name: string; weight: number } | null;
      onExpressionsLoaded?: (names: string[]) => void;
    }) => {
      useEffect(() => onExpressionsLoaded?.(['happy', 'blink', 'aa']), [onExpressionsLoaded]);
      return createElement('div', {
        'data-testid': 'vrm',
        'data-emotion': emotion ?? '',
        'data-expression': expressionOverride?.name ?? '',
      });
    },
  };
});

const mockUseCharacter = vi.mocked(useCharacter);

function setCharacter(vrmAvailable: boolean) {
  mockUseCharacter.mockReturnValue({
    profile: null,
    state: null,
    layers: { ...DEFAULT_SPRITE, available: false, vrm_available: vrmAvailable, vrm: {} },
    setState: vi.fn(),
    error: null,
    loading: false,
    reload: vi.fn(),
  } as ReturnType<typeof useCharacter>);
}

function renderPage() {
  return render(
    <MemoryRouter>
      <VrmDebugPage />
    </MemoryRouter>,
  );
}

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('VrmDebugPage', () => {
  it('switches the emotion preset sent to the model', () => {
    setCharacter(true);
    renderPage();
    fireEvent.change(screen.getByLabelText('感情'), { target: { value: 'happy' } });
    expect(screen.getByTestId('vrm').dataset.emotion).toBe('happy');
  });

  it('applies a model expression directly in expression mode', async () => {
    setCharacter(true);
    renderPage();
    fireEvent.click(screen.getByLabelText('モデルの表情を直接指定'));
    const select = await screen.findByLabelText('表情');
    fireEvent.change(select, { target: { value: 'blink' } });
    expect(screen.getByTestId('vrm').dataset.expression).toBe('blink');
  });

  it('saves motion settings without overscan', async () => {
    setCharacter(true);
    renderPage();
    const save = await screen.findByRole('button', { name: 'モーション設定を保存' });
    fireEvent.click(save);
    expect(updateServerSettings).toHaveBeenCalledWith({
      sprite_motion_enabled: true,
      sprite_motion_amplitude: 1,
      sprite_motion_speed: 1,
    });
  });

  it('says the page is unavailable without a model', () => {
    setCharacter(false);
    renderPage();
    expect(screen.getByText(/VRM モデルがないため/)).toBeTruthy();
  });
});
