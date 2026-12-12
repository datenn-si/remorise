import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CharacterVrm } from '../components/character/CharacterVrm';
import { RangeInput } from '../components/common/RangeInput';
import { useCharacter } from '../hooks/useCharacter';
import { emotionLabel } from '../lib/labels';
import { DEFAULT_MOTION, motionFromSettings, type SpriteMotionSettings } from '../lib/spriteMotion';
import { buttonClass, fieldClass } from '../lib/ui';
import { getServerSettings, updateServerSettings } from '../services/settings';

const EMOTIONS = [
  'neutral',
  'happy',
  'sad',
  'angry',
  'embarrassed',
  'surprised',
  'anxious',
  'affectionate',
  'puzzled',
];

/**
 * Debug screen for the character's VRM model: switch the emotion
 * preset the chat would send, or apply one of the model's own
 * expressions directly, and tune the motion settings against the
 * live model. The expression list comes from the loaded model, so
 * what a character's vrm.json can name is visible here first.
 */
export function VrmDebugPage() {
  const character = useCharacter();
  const layers = character.layers;
  const [mode, setMode] = useState<'emotion' | 'expression'>('emotion');
  const [emotion, setEmotion] = useState('neutral');
  const [intensity, setIntensity] = useState(1);
  const [expressionNames, setExpressionNames] = useState<string[]>([]);
  const [expression, setExpression] = useState('');
  const [weight, setWeight] = useState(1);
  const [blinking, setBlinking] = useState(true);
  const [talking, setTalking] = useState(false);
  const [thinking, setThinking] = useState(false);
  const [motion, setMotion] = useState<SpriteMotionSettings>(DEFAULT_MOTION);
  const [motionLoaded, setMotionLoaded] = useState(false);
  const [motionNotice, setMotionNotice] = useState<string | null>(null);
  const [glFailed, setGlFailed] = useState(false);

  useEffect(() => {
    document.title = 'VRMデバッグ — Remorise';
  }, []);

  useEffect(() => {
    let cancelled = false;
    getServerSettings()
      .then((settings) => {
        if (cancelled) return;
        setMotion(motionFromSettings(settings));
        setMotionLoaded(true);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  const saveMotion = async () => {
    try {
      const settings = await updateServerSettings({
        sprite_motion_enabled: motion.enabled,
        sprite_motion_amplitude: motion.amplitude,
        sprite_motion_speed: motion.speed,
      });
      setMotion(motionFromSettings(settings));
      setMotionNotice('モーション設定を保存しました。');
    } catch {
      setMotionNotice('モーション設定の保存に失敗しました。');
    }
  };

  const header = (
    <header className="flex items-center gap-3 border-b border-line px-4 py-3">
      <h1 className="min-w-0 flex-1 truncate text-lg">VRMデバッグ</h1>
      <Link to="/" className={buttonClass}>
        会話へ戻る
      </Link>
    </header>
  );

  if (layers !== null && layers.vrm_available !== true) {
    return (
      <div className="flex h-dvh flex-col overflow-hidden">
        {header}
        <p className="p-4 text-sm text-muted">
          このキャラクターには VRM モデルがないため、VRMデバッグは使えません。
        </p>
      </div>
    );
  }

  if (glFailed) {
    return (
      <div className="flex h-dvh flex-col overflow-hidden">
        {header}
        <p className="p-4 text-sm text-muted">WebGL が利用できないため、モデルを表示できません。</p>
      </div>
    );
  }

  const selectedExpression = expressionNames.includes(expression)
    ? expression
    : (expressionNames[0] ?? '');

  return (
    <div className="flex h-dvh flex-col overflow-hidden">
      {header}
      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        <section className="relative h-[55dvh] w-full shrink-0 border-line md:h-full md:w-[min(1024px,calc((100dvh-4rem)*1024/1536))] md:border-r">
          <CharacterVrm
            emotion={mode === 'emotion' ? emotion : 'neutral'}
            intensity={intensity}
            talking={talking}
            thinking={thinking}
            blinking={blinking}
            expressionOverride={
              mode === 'expression' && selectedExpression
                ? { name: selectedExpression, weight }
                : null
            }
            motion={motion}
            config={layers?.vrm}
            controlsOnMobile
            onExpressionsLoaded={setExpressionNames}
            onRenderUnavailable={() => setGlFailed(true)}
          />
        </section>
        <form
          className="flex min-h-0 min-w-0 flex-1 flex-col gap-4 overflow-y-auto p-4 md:bg-panel/35"
          onSubmit={(event) => event.preventDefault()}
        >
          <fieldset className="grid gap-3">
            <legend className="text-sm font-medium">表情</legend>
            <div className="flex flex-wrap gap-4 text-sm">
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="radio"
                  name="vrm-debug-mode"
                  checked={mode === 'emotion'}
                  onChange={() => setMode('emotion')}
                />
                感情プリセット
              </label>
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="radio"
                  name="vrm-debug-mode"
                  checked={mode === 'expression'}
                  onChange={() => setMode('expression')}
                />
                モデルの表情を直接指定
              </label>
            </div>
            {mode === 'emotion' ? (
              <>
                <label className="grid gap-1 text-sm">
                  感情
                  <select
                    className={fieldClass}
                    value={emotion}
                    onChange={(event) => setEmotion(event.target.value)}
                  >
                    {EMOTIONS.map((id) => (
                      <option key={id} value={id}>
                        {emotionLabel(id)}（{id}）
                      </option>
                    ))}
                  </select>
                </label>
                <label className="grid gap-1 text-sm">
                  強さ（{intensity.toFixed(2)}）
                  <RangeInput
                    min={0}
                    max={1}
                    step={0.05}
                    value={intensity}
                    onChange={(event) => setIntensity(Number(event.target.value))}
                  />
                </label>
                <p className="text-sm text-muted">
                  チャットと同じ解決順序（vrm.json の指定 → 感情名と同名の表情 →
                  無表情）で表示します。
                </p>
              </>
            ) : (
              <>
                <label className="grid gap-1 text-sm">
                  表情
                  <select
                    className={fieldClass}
                    value={selectedExpression}
                    disabled={expressionNames.length === 0}
                    onChange={(event) => setExpression(event.target.value)}
                  >
                    {expressionNames.length === 0 && <option value="">読み込み中</option>}
                    {expressionNames.map((name) => (
                      <option key={name} value={name}>
                        {name}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="grid gap-1 text-sm">
                  重み（{weight.toFixed(2)}）
                  <RangeInput
                    min={0}
                    max={1}
                    step={0.05}
                    value={weight}
                    onChange={(event) => setWeight(Number(event.target.value))}
                  />
                </label>
                <p className="text-sm text-muted">
                  モデルが定義している表情をそのまま適用します。vrm.json
                  に書ける名前はこの一覧のものです。
                </p>
              </>
            )}
            <div className="flex flex-wrap gap-4 text-sm">
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={blinking}
                  onChange={(event) => setBlinking(event.target.checked)}
                />
                瞬き
              </label>
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={talking}
                  onChange={(event) => setTalking(event.target.checked)}
                />
                口パク
              </label>
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={thinking}
                  onChange={(event) => setThinking(event.target.checked)}
                />
                考え中
              </label>
            </div>
          </fieldset>
          <fieldset className="grid gap-3 border-t border-line pt-4" disabled={!motionLoaded}>
            <legend className="text-sm font-medium">モーション</legend>
            <label className="flex cursor-pointer items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={motion.enabled}
                onChange={(event) =>
                  setMotion((current) => ({ ...current, enabled: event.target.checked }))
                }
              />
              モーションを有効にする
            </label>
            <label className="grid gap-1 text-sm">
              動きの大きさ（{motion.amplitude.toFixed(2)}）
              <RangeInput
                min={0}
                max={2}
                step={0.05}
                value={motion.amplitude}
                onChange={(event) =>
                  setMotion((current) => ({ ...current, amplitude: Number(event.target.value) }))
                }
              />
            </label>
            <label className="grid gap-1 text-sm">
              速さ（{motion.speed.toFixed(2)}）
              <RangeInput
                min={0.1}
                max={3}
                step={0.05}
                value={motion.speed}
                onChange={(event) =>
                  setMotion((current) => ({ ...current, speed: Number(event.target.value) }))
                }
              />
            </label>
            <div className="flex items-center gap-3">
              <button type="button" className={buttonClass} onClick={() => void saveMotion()}>
                モーション設定を保存
              </button>
              {motionNotice && <p className="text-sm text-muted">{motionNotice}</p>}
            </div>
            <p className="text-sm text-muted">
              プレビューはその場で変わります。保存するとサーバー設定（運用層）に反映され、チャット画面にも適用されます。
            </p>
          </fieldset>
          <details className="border-t border-line pt-4">
            <summary className="cursor-pointer text-sm font-medium">vrm.json の内容</summary>
            <pre className="mt-2 overflow-x-auto rounded border border-line p-3 text-xs">
              {JSON.stringify(layers?.vrm ?? {}, null, 2)}
            </pre>
          </details>
        </form>
      </div>
    </div>
  );
}
