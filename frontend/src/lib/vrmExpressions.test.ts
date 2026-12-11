import { describe, expect, it } from 'vitest';
import {
  blinkExpressionName,
  expressionWeightsForState,
  lipSyncExpressionAt,
  lipSyncExpressionNames,
} from './vrmExpressions';

const all = () => true;
const only =
  (...names: string[]) =>
  (name: string) =>
    names.includes(name);

describe('expressionWeightsForState', () => {
  it('uses the expression named after the emotion at its intensity', () => {
    const weights = expressionWeightsForState({ emotion: 'happy', intensity: 0.8 }, all);
    expect(weights.get('happy')).toBe(0.8);
  });

  it('keeps a faint emotion readable with a floor', () => {
    const weights = expressionWeightsForState({ emotion: 'sad', intensity: 0.1 }, all);
    expect(weights.get('sad')).toBe(0.35);
  });

  it('matches a capitalized custom expression named after the emotion', () => {
    const weights = expressionWeightsForState(
      { emotion: 'surprised', intensity: 0.9 },
      only('Surprised'),
    );
    expect(weights.get('Surprised')).toBe(0.9);
  });

  it('matches through the VRM 0.x preset renames', () => {
    const weights = expressionWeightsForState({ emotion: 'happy', intensity: 0.8 }, only('joy'));
    expect(weights.get('joy')).toBe(0.8);
  });

  it('shows nothing for an emotion the model has no face for', () => {
    const weights = expressionWeightsForState(
      { emotion: 'embarrassed', intensity: 1 },
      only('happy', 'relaxed', 'sad', 'angry', 'surprised'),
    );
    expect(weights.size).toBe(0);
  });

  it('follows the character definition when vrm.json maps the emotion', () => {
    const weights = expressionWeightsForState({ emotion: 'embarrassed', intensity: 0.8 }, all, {
      emotions: {
        embarrassed: [
          { expression: 'relaxed', weight: 0.7 },
          { expression: 'happy', weight: 0.3 },
        ],
      },
    });
    expect(weights.get('relaxed')).toBeCloseTo(0.56);
    expect(weights.get('happy')).toBeCloseTo(0.24);
  });

  it('accepts a bare expression name in the character definition', () => {
    const weights = expressionWeightsForState({ emotion: 'puzzled', intensity: 0.5 }, all, {
      emotions: { puzzled: 'Surprised' },
    });
    expect(weights.get('Surprised')).toBe(0.5);
  });

  it('keeps a neutral face for an emotion the definition disables', () => {
    const weights = expressionWeightsForState({ emotion: 'angry', intensity: 1 }, all, {
      emotions: { angry: null },
    });
    expect(weights.size).toBe(0);
  });

  it('falls back to the emotion-named expression when the definition names none the model has', () => {
    const weights = expressionWeightsForState({ emotion: 'happy', intensity: 0.8 }, only('happy'), {
      emotions: { happy: 'missing-expression' },
    });
    expect(weights.get('happy')).toBe(0.8);
  });

  it('blends the secondary emotion weaker', () => {
    const weights = expressionWeightsForState(
      {
        emotion: 'happy',
        intensity: 0.8,
        secondaryEmotion: 'embarrassed',
        secondaryIntensity: 0.5,
      },
      all,
      { emotions: { embarrassed: 'relaxed' } },
    );
    expect(weights.get('happy')).toBe(0.8);
    expect(weights.get('relaxed')).toBeCloseTo(0.3);
  });

  it('shows nothing for neutral or unknown emotions', () => {
    expect(expressionWeightsForState({ emotion: 'neutral', intensity: 0 }, all).size).toBe(0);
    expect(expressionWeightsForState({ emotion: 'mystery', intensity: 1 }, all).size).toBe(0);
    expect(expressionWeightsForState({}, all).size).toBe(0);
  });
});

describe('blinkExpressionName', () => {
  it('defaults to the blink preset', () => {
    expect(blinkExpressionName(undefined, only('blink'))).toBe('blink');
    expect(blinkExpressionName(undefined, only('happy'))).toBeNull();
  });

  it('follows the character definition, including disabling', () => {
    expect(blinkExpressionName({ blink: 'eye_close' }, only('eye_close'))).toBe('eye_close');
    expect(blinkExpressionName({ blink: null }, all)).toBeNull();
  });
});

describe('lipSyncExpressionNames', () => {
  it('defaults to the vowel presets the model has', () => {
    expect(lipSyncExpressionNames(undefined, only('aa', 'ih', 'oh'))).toEqual(['aa', 'ih', 'oh']);
  });

  it('matches 0.x vowel names through the renames', () => {
    expect(lipSyncExpressionNames(undefined, only('a', 'i', 'u', 'e', 'o'))).toEqual([
      'a',
      'i',
      'u',
      'e',
      'o',
    ]);
  });

  it('follows the character definition, including disabling', () => {
    expect(lipSyncExpressionNames({ lip_sync: ['mouth_open'] }, only('mouth_open'))).toEqual([
      'mouth_open',
    ]);
    expect(lipSyncExpressionNames({ lip_sync: null }, all)).toEqual([]);
  });
});

describe('lipSyncExpressionAt', () => {
  it('cycles through mouth shapes over time', () => {
    const shapes = new Set(Array.from({ length: 24 }, (_, i) => lipSyncExpressionAt(i * 110)));
    expect(shapes.size).toBeGreaterThan(3);
    expect(lipSyncExpressionAt(0)).toBe('aa');
  });

  it('returns null when the model has no mouth shapes', () => {
    expect(lipSyncExpressionAt(0, [])).toBeNull();
  });
});
