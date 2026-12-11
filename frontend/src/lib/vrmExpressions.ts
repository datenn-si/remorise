/**
 * How a character's VRM model shows each emotion.
 *
 * The mapping is character data (`vrm.json` in the character
 * folder), not client policy: which expression reads as
 * "embarrassed" depends on the model, the same way the sprite's
 * `emotions` table in layers.json is the character author's.
 * Resolution order per emotion:
 *
 * 1. The `emotions` entry in vrm.json, when the character defines
 *    one. `null` (or an empty list) means the emotion deliberately
 *    keeps a neutral face. An entry whose expressions the model
 *    does not have at all falls through, so swapping the model
 *    does not leave a dead face behind.
 * 2. An expression named after the emotion itself, which is how a
 *    model authored for Remorise declares its faces. The standard
 *    VRM presets (happy, sad, angry, surprised) match this way
 *    without any configuration.
 * 3. Nothing: the face stays neutral for that emotion.
 *
 * Expression names are matched through the VRM 0.x / 1.0 preset
 * renames (joy/happy, fun/relaxed, sorrow/sad, the vowels), so a
 * definition can use the name the model was authored with even
 * though three-vrm exposes 0.x presets under their 1.0 names. A
 * capitalized spelling is also tried, since custom expressions in
 * the wild are often named that way ("Surprised").
 */
import type { VrmViewConfig } from './vrmView';

export type VrmExpressionRef = string | { expression: string; weight?: number };

export type VrmEmotionDef = VrmExpressionRef | VrmExpressionRef[] | null;

export type VrmThoughtCloudConfig = {
  scale?: number;
  offset_x?: number;
  offset_y?: number;
  offset_z?: number;
};

export type VrmConfig = {
  emotions?: Record<string, VrmEmotionDef>;
  blink?: string | null;
  lip_sync?: string[] | null;
  view?: VrmViewConfig;
  thought_cloud?: VrmThoughtCloudConfig;
};

const EXPRESSION_ALIASES: Record<string, string> = {
  joy: 'happy',
  happy: 'joy',
  fun: 'relaxed',
  relaxed: 'fun',
  sorrow: 'sad',
  sad: 'sorrow',
  a: 'aa',
  aa: 'a',
  i: 'ih',
  ih: 'i',
  u: 'ou',
  ou: 'u',
  e: 'ee',
  ee: 'e',
  o: 'oh',
  oh: 'o',
  blink_l: 'blinkLeft',
  blinkLeft: 'blink_l',
  blink_r: 'blinkRight',
  blinkRight: 'blink_r',
};

function capitalized(name: string): string {
  return name.charAt(0).toUpperCase() + name.slice(1);
}

/** The name the loaded model actually exposes for `name`, if any. */
export function resolveExpressionName(
  name: string,
  hasExpression: (name: string) => boolean,
): string | null {
  const base = [name, EXPRESSION_ALIASES[name]].filter(
    (candidate): candidate is string => candidate !== undefined,
  );
  const candidates = [...base, ...base.map(capitalized)];
  for (const candidate of candidates) {
    if (hasExpression(candidate)) return candidate;
  }
  return null;
}

export type ExpressionWeights = Map<string, number>;

/** The emotion keys the server state can carry. */
const KNOWN_EMOTIONS = new Set([
  'neutral',
  'happy',
  'sad',
  'angry',
  'embarrassed',
  'surprised',
  'anxious',
  'affectionate',
  'puzzled',
]);

function clamp01(value: number): number {
  return Math.min(1, Math.max(0, value));
}

type ResolvedRef = { name: string; weight: number };

function resolveEmotionDef(
  def: VrmEmotionDef,
  hasExpression: (name: string) => boolean,
): ResolvedRef[] {
  if (def === null) return [];
  const refs = Array.isArray(def) ? def : [def];
  const resolved: ResolvedRef[] = [];
  for (const ref of refs) {
    const expression = typeof ref === 'string' ? ref : ref?.expression;
    if (typeof expression !== 'string' || expression === '') continue;
    const name = resolveExpressionName(expression, hasExpression);
    if (!name) continue;
    const weight =
      typeof ref === 'object' && typeof ref.weight === 'number' && Number.isFinite(ref.weight)
        ? clamp01(ref.weight)
        : 1;
    if (weight > 0) resolved.push({ name, weight });
  }
  return resolved;
}

/**
 * Expression weights for the current state. The primary emotion is
 * shown at its intensity (with a floor, so a faint emotion still
 * reads on the face); the secondary emotion blends in weaker.
 * `hasExpression` reports which names the loaded model defines.
 */
export function expressionWeightsForState(
  state: {
    emotion?: string | null;
    intensity?: number | null;
    secondaryEmotion?: string | null;
    secondaryIntensity?: number | null;
  },
  hasExpression: (name: string) => boolean,
  config?: VrmConfig | null,
): ExpressionWeights {
  const weights: ExpressionWeights = new Map();
  const add = (name: string, weight: number) => {
    weights.set(name, Math.max(weights.get(name) ?? 0, clamp01(weight)));
  };
  const apply = (emotion: string | null | undefined, weight: number) => {
    if (!emotion || weight <= 0 || !KNOWN_EMOTIONS.has(emotion)) return;
    const emotions = config?.emotions;
    if (emotions && Object.hasOwn(emotions, emotion)) {
      const def = emotions[emotion];
      if (def === null || (Array.isArray(def) && def.length === 0)) return;
      const resolved = resolveEmotionDef(def, hasExpression);
      if (resolved.length > 0) {
        for (const ref of resolved) add(ref.name, weight * ref.weight);
        return;
      }
    }
    if (emotion === 'neutral') return;
    const name = resolveExpressionName(emotion, hasExpression);
    if (name) add(name, weight);
  };
  const intensity = state.intensity ?? 0;
  apply(state.emotion, intensity > 0 ? Math.max(0.35, intensity) : 0);
  apply(state.secondaryEmotion, (state.secondaryIntensity ?? 0) * 0.6);
  return weights;
}

/** The blink expression to drive, or null when blinking is off. */
export function blinkExpressionName(
  config: VrmConfig | null | undefined,
  hasExpression: (name: string) => boolean,
): string | null {
  if (config?.blink === null) return null;
  const name = typeof config?.blink === 'string' && config.blink !== '' ? config.blink : 'blink';
  return resolveExpressionName(name, hasExpression);
}

/** Mouth shapes cycled while the character is speaking. */
export const LIP_SYNC_EXPRESSIONS = ['aa', 'ih', 'ou', 'ee', 'oh'] as const;

/** The lip-sync shapes the model has, in cycle order. */
export function lipSyncExpressionNames(
  config: VrmConfig | null | undefined,
  hasExpression: (name: string) => boolean,
): string[] {
  if (config?.lip_sync === null) return [];
  const configured = Array.isArray(config?.lip_sync)
    ? config.lip_sync.filter((name) => typeof name === 'string' && name !== '')
    : [];
  const names = configured.length > 0 ? configured : [...LIP_SYNC_EXPRESSIONS];
  const resolved: string[] = [];
  for (const name of names) {
    const found = resolveExpressionName(name, hasExpression);
    if (found && !resolved.includes(found)) resolved.push(found);
  }
  return resolved;
}

/**
 * The mouth shape at a point in the speaking cycle. A fixed pattern
 * (not random) keeps the motion from looking like noise.
 */
const LIP_SYNC_PATTERN = [0, 3, 1, 4, 0, 2, 3, 1, 0, 4, 2, 3] as const;
export const LIP_SYNC_STEP_MS = 110;

export function lipSyncExpressionAt(
  elapsedMs: number,
  shapes: readonly string[] = LIP_SYNC_EXPRESSIONS,
): string | null {
  if (shapes.length === 0) return null;
  const step = Math.floor(elapsedMs / LIP_SYNC_STEP_MS);
  const index = LIP_SYNC_PATTERN[step % LIP_SYNC_PATTERN.length] % shapes.length;
  return shapes[index];
}
