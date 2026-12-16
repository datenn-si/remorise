import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { CharacterProfile } from '../../types/character';
import { CharacterStatus } from './CharacterStatus';

function profile(overrides: Partial<CharacterProfile> = {}): CharacterProfile {
  return {
    name: 'レモラ',
    name_reading: 'れもら',
    profile: 'みんなに人気のケモミミの生えた魚娘。',
    personality: ['元気ハツラツ', '好奇心旺盛', 'おっちょこちょい'],
    speech_style:
      '元気で勢いがある。伸ばし棒（ー）を多用する。ついついいらないことまで口走ってしまう。',
    sentence_endings: '～だよねー。～だよー。～じゃない？',
    first_person: 'あたし',
    second_person: 'あんた',
    relationship: 'ユーザーのことが気になっているらしい。',
    background: 'いつも海辺で遊んでいる。魚娘なくせに泳ぐのは苦手だとか。',
    gender: '女性',
    birthday: '8月30日',
    appearance:
      'ケモミミが生えている。金色を基調に、紫色とピンクがアクセントに入った髪。水色とピンクのグラデーションのかかったエラが顔の左右にある。青色のキラキラした目。紫色のリボンが胸についたマリンセーラー服を着ている。水色の尾びれが生えている。',
    theme_hue: 314,
    initial_state: { emotion: 'neutral', intensity: 0, mood: 'neutral', affinity: 50 },
    extra_settings: { 好きな食べ物: '焼き魚、スイカ', 苦手なこと: '泳ぐこと' },
    ...overrides,
  };
}

describe('CharacterStatus', () => {
  it('shows the split sentence endings and the basic attributes', () => {
    const { container } = render(<CharacterStatus profile={profile()} state={null} />);
    const text = container.textContent ?? '';
    expect(text).toContain('話し方');
    expect(text).toContain('元気で勢いがある');
    expect(text).toContain('語尾の例');
    expect(text).toContain('～だよねー。～だよー。～じゃない？');
    expect(text).toContain('性別');
    expect(text).toContain('女性');
    expect(text).toContain('誕生日');
    expect(text).toContain('8月30日');
    expect(text).toContain('容姿');
    expect(text).toContain('水色の尾びれが生えている');
  });

  it('omits the new rows when the fields are empty', () => {
    const { container } = render(
      <CharacterStatus
        profile={profile({ sentence_endings: '', gender: '', birthday: '', appearance: '' })}
        state={null}
      />,
    );
    const text = container.textContent ?? '';
    expect(text).not.toContain('語尾の例');
    expect(text).not.toContain('性別');
    expect(text).not.toContain('誕生日');
    expect(text).not.toContain('容姿');
  });
});
