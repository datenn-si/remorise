import { act, cleanup, fireEvent, render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { ChatPage } from './ChatPage';
import { useCharacter } from '../hooks/useCharacter';
import { useChat } from '../hooks/useChat';
import { useFullscreen } from '../hooks/useFullscreen';
import { useInferenceStatus } from '../hooks/useInferenceStatus';
import { getPreferences, setPreferences } from '../lib/preferences';
import { DEFAULT_SPRITE } from '../lib/spriteLayers';
import { getServerSettings } from '../services/settings';
import { getDebugSummaries, listDebugJobs } from '../services/debug';
import type { InferenceStatus } from '../types/chat';
import { emptyTrace } from '../lib/chatState';

vi.mock('../hooks/useCharacter', () => ({ useCharacter: vi.fn() }));
vi.mock('../hooks/useChat', () => ({ useChat: vi.fn() }));
vi.mock('../hooks/useInferenceStatus', () => ({
  useInferenceStatus: vi.fn(() => ({ status: null, online: true })),
}));
vi.mock('../hooks/useFullscreen', () => ({
  useFullscreen: vi.fn(() => ({ supported: false, fullscreen: false, toggle: () => {} })),
}));
vi.mock('../hooks/useViewportShift', () => ({ useViewportShift: () => {} }));
vi.mock('../services/settings', () => ({
  getServerSettings: vi.fn().mockResolvedValue({}),
}));
vi.mock('../services/debug', () => ({
  getDebugSummaries: vi.fn().mockResolvedValue([]),
  listDebugJobs: vi.fn().mockResolvedValue([]),
}));
vi.mock('../components/character/CharacterSprite', async () => {
  const { createElement } = await import('react');
  return { CharacterSprite: () => createElement('div', { 'data-testid': 'sprite' }) };
});
vi.mock('../components/character/CharacterVrm', async () => {
  const { createElement } = await import('react');
  return {
    CharacterVrm: (props: { controlsOnMobile?: boolean }) =>
      createElement('div', {
        'data-testid': 'vrm',
        'data-controls-on-mobile': String(props.controlsOnMobile === true),
      }),
  };
});

beforeAll(() => {
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
    dispatchEvent: () => false,
  }));
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
    this.open = false;
  };
});

function mockHooks() {
  vi.mocked(getServerSettings).mockResolvedValue(
    {} as Awaited<ReturnType<typeof getServerSettings>>,
  );
  vi.mocked(useCharacter).mockReturnValue({
    profile: {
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
    },
    state: {
      emotion: 'neutral',
      intensity: 0,
      secondary_emotion: null,
      secondary_intensity: 0,
      mood: 'neutral',
      affinity: 50,
      last_emotion_update: '',
      updated_at: '',
    },
    layers: { ...DEFAULT_SPRITE, available: true },
    setState: vi.fn(),
    error: null,
    loading: false,
    reload: vi.fn(),
  } as unknown as ReturnType<typeof useCharacter>);
  vi.mocked(useChat).mockReturnValue({
    messages: [],
    phase: 'idle',
    toolName: null,
    banner: null,
    loadingHistory: false,
    hasMoreHistory: false,
    loadingOlderHistory: false,
    loadOlderHistory: vi.fn(),
    trace: null,
    send: vi.fn().mockResolvedValue('sent'),
    resend: vi.fn(),
    reloadHistory: vi.fn(),
    dismissBanner: vi.fn(),
  } as unknown as ReturnType<typeof useChat>);
}

function renderPage() {
  return render(
    <MemoryRouter>
      <ChatPage />
    </MemoryRouter>,
  );
}

function mainElement(container: HTMLElement) {
  return container.querySelector<HTMLElement>('[style*="--message-bg-opacity"]');
}

// jsdom reports every clientHeight as 0, which would leave the drag
// without a sprite box to measure; tests stub a box height in instead.
let clientHeightStubbed = false;
function stubClientHeight(px: number) {
  Object.defineProperty(HTMLElement.prototype, 'clientHeight', {
    configurable: true,
    get: () => px,
  });
  clientHeightStubbed = true;
}

beforeEach(() => {
  localStorage.clear();
  setPreferences({ debug: false, spriteOverlap: null, spriteFade: 50, foregroundOpacity: 100 });
  vi.mocked(useInferenceStatus).mockReturnValue({ status: null, online: true });
  vi.mocked(useFullscreen).mockReturnValue({
    supported: false,
    fullscreen: false,
    toggle: () => {},
  });
  mockHooks();
});

afterEach(() => {
  cleanup();
  if (clientHeightStubbed) {
    delete (HTMLElement.prototype as unknown as Record<string, unknown>).clientHeight;
    clientHeightStubbed = false;
  }
});

describe('ChatPage sprite/message overlap', () => {
  it('shows the VRM model instead of the sprite when the character has one', () => {
    const character = vi.mocked(useCharacter)();
    vi.mocked(useCharacter).mockReturnValue({
      ...character,
      layers: { ...DEFAULT_SPRITE, available: false, vrm_available: true },
    });
    const { getByTestId, queryByTestId } = renderPage();
    expect(getByTestId('vrm')).toBeTruthy();
    expect(queryByTestId('sprite')).toBeNull();
  });

  it('enables mobile camera controls only in the figure-only display', () => {
    const character = vi.mocked(useCharacter)();
    vi.mocked(useCharacter).mockReturnValue({
      ...character,
      layers: { ...DEFAULT_SPRITE, available: false, vrm_available: true },
    });
    const { getByTestId, getByRole } = renderPage();
    expect(getByTestId('vrm').getAttribute('data-controls-on-mobile')).toBe('false');
    fireEvent.click(getByRole('button', { name: 'モデルの表示切り替え' }));
    fireEvent.click(getByRole('menuitemradio', { name: '立ち絵のみ' }));
    expect(getByTestId('vrm').getAttribute('data-controls-on-mobile')).toBe('true');
    fireEvent.click(getByRole('button', { name: 'モデルの表示切り替え' }));
    fireEvent.click(getByRole('menuitemradio', { name: '立ち絵あり' }));
    expect(getByTestId('vrm').getAttribute('data-controls-on-mobile')).toBe('false');
  });

  it('hands the message background opacity to the layout as its own variable', () => {
    const { container } = renderPage();
    const main = mainElement(container);
    expect(main?.style.getPropertyValue('--message-bg-opacity')).toBe('75%');
    act(() => setPreferences({ messageBgOpacity: 70 }));
    expect(main?.style.getPropertyValue('--message-bg-opacity')).toBe('70%');
  });

  it('hands the gradient length to the layout as its own variable', () => {
    const { container } = renderPage();
    const main = mainElement(container);
    expect(main?.style.getPropertyValue('--sprite-fade')).toBe('50%');
    act(() => setPreferences({ spriteFade: 80 }));
    expect(main?.style.getPropertyValue('--sprite-fade')).toBe('80%');
  });

  it('applies the foreground opacity to the message content', () => {
    setPreferences({ foregroundOpacity: 60 });
    const { container } = renderPage();
    const wrappers = [...container.querySelectorAll<HTMLElement>('div')].filter(
      (el) => el.style.opacity !== '',
    );
    expect(wrappers).toHaveLength(1);
    expect(wrappers[0]?.style.opacity).toBe('0.6');
  });

  describe('ChatPage backend connection', () => {
    it('shows a retryable error when the backend is offline', () => {
      vi.mocked(useInferenceStatus).mockReturnValue({ status: null, online: false });
      const { getByRole } = renderPage();
      expect(getByRole('alert').textContent).toContain('バックエンドに接続できません。');
      expect(getByRole('button', { name: '再試行' })).toBeTruthy();
    });

    it('shows a reconnecting note while the offline retry is in flight', async () => {
      vi.mocked(useInferenceStatus).mockReturnValue({ status: null, online: false });
      let finishReload: () => void = () => {};
      const pendingReload = new Promise<void>((resolve) => {
        finishReload = resolve;
      });
      const character = vi.mocked(useCharacter)();
      vi.mocked(useCharacter).mockReturnValue({
        ...character,
        reload: vi.fn(() => pendingReload),
      });
      const { getByRole, queryByRole } = renderPage();
      fireEvent.click(getByRole('button', { name: '再試行' }));
      expect(getByRole('status').textContent).toContain('バックエンドに再接続しています…');
      expect(queryByRole('button', { name: '再試行' })).toBeNull();
      await act(async () => {
        finishReload();
        await new Promise((resolve) => setTimeout(resolve, 700));
      });
      expect(getByRole('alert').textContent).toContain('バックエンドに接続できません。');
      expect(getByRole('button', { name: '再試行' })).toBeTruthy();
    });
  });

  describe('ChatPage debug timeline refresh', () => {
    it('refetches the debug lists when background work settles', async () => {
      setPreferences({ debug: true });
      const chat = vi.mocked(useChat)(() => {});
      vi.mocked(useChat).mockReturnValue({ ...chat, trace: emptyTrace });
      vi.mocked(listDebugJobs).mockClear();
      vi.mocked(getDebugSummaries).mockClear();
      let status: InferenceStatus | null = null;
      vi.mocked(useInferenceStatus).mockImplementation(() => ({ status, online: true }));
      const page = () => (
        <MemoryRouter>
          <ChatPage />
        </MemoryRouter>
      );
      const { rerender } = render(page());
      await act(async () => {});
      expect(vi.mocked(listDebugJobs)).toHaveBeenCalledTimes(1);
      expect(vi.mocked(getDebugSummaries)).toHaveBeenCalledTimes(1);

      status = {
        active: 'background',
        background_kind: 'summary',
        foreground_waiting: false,
        foreground_phase: null,
        model_status: 'ready',
      };
      rerender(page());
      await act(async () => {});
      expect(vi.mocked(listDebugJobs)).toHaveBeenCalledTimes(1);

      status = {
        active: null,
        background_kind: null,
        foreground_waiting: false,
        foreground_phase: null,
        model_status: 'ready',
      };
      rerender(page());
      await act(async () => {});
      expect(vi.mocked(listDebugJobs)).toHaveBeenCalledTimes(2);
      expect(vi.mocked(getDebugSummaries)).toHaveBeenCalledTimes(2);
    });
  });

  describe('ChatPage message hiding', () => {
    const send = vi.fn().mockResolvedValue('sent');

    beforeEach(() => {
      send.mockClear();
      vi.mocked(useChat).mockReturnValue({
        messages: [{ id: '1', role: 'user', content: 'こんにちは' }],
        phase: 'idle',
        toolName: null,
        banner: null,
        loadingHistory: false,
        hasMoreHistory: false,
        loadingOlderHistory: false,
        loadOlderHistory: vi.fn(),
        trace: null,
        send,
        resend: vi.fn(),
        reloadHistory: vi.fn(),
        dismissBanner: vi.fn(),
      } as unknown as ReturnType<typeof useChat>);
    });

    it('picks sprite with messages, sprite only, and no sprite from a pulldown', () => {
      const { container, getByRole, getByText, queryByRole } = renderPage();
      const spriteSection = () =>
        container.querySelector('[data-testid="sprite"]')?.closest('section');
      const chatSection = () => container.querySelector('textarea')?.closest('section');
      const openMenu = () => fireEvent.click(getByRole('button', { name: '立ち絵の表示切り替え' }));
      expect(getByText('こんにちは').closest('.hidden')).toBeNull();
      expect(spriteSection()?.className).not.toContain('max-md:hidden');
      expect(chatSection()?.className).toContain('sprite-fg-fade');
      expect(queryByRole('menu')).toBeNull();

      openMenu();
      expect(getByRole('menuitemradio', { name: '立ち絵あり' }).getAttribute('aria-checked')).toBe(
        'true',
      );
      fireEvent.click(getByRole('menuitemradio', { name: '立ち絵のみ' }));
      expect(queryByRole('menu')).toBeNull();
      // Hidden with CSS, not unmounted, so the scroll position survives.
      expect(getByText('こんにちは').closest('.hidden')).toBeTruthy();
      expect(spriteSection()?.className).not.toContain('max-md:hidden');
      // No fade background over the sprite while messages are hidden.
      expect(chatSection()?.className).not.toContain('sprite-fg-fade');
      expect(container.querySelector('textarea')).toBeTruthy();
      expect(getByRole('button', { name: 'チャットの高さを調整' })).toBeTruthy();
      expect(getByRole('button', { name: '情報' })).toBeTruthy();
      expect(getByRole('link', { name: '設定' })).toBeTruthy();

      openMenu();
      fireEvent.click(getByRole('menuitemradio', { name: '立ち絵なし' }));
      expect(spriteSection()?.className).toContain('max-md:hidden');
      expect(getByText('こんにちは').closest('.hidden')).toBeNull();

      openMenu();
      fireEvent.click(getByRole('menuitemradio', { name: '立ち絵あり' }));
      expect(spriteSection()?.className).not.toContain('max-md:hidden');
      expect(getByText('こんにちは').closest('.hidden')).toBeNull();
      expect(chatSection()?.className).toContain('sprite-fg-fade');
    });

    it('closes the pulldown on an outside tap', () => {
      const { getByRole, queryByRole } = renderPage();
      fireEvent.click(getByRole('button', { name: '立ち絵の表示切り替え' }));
      expect(getByRole('menu')).toBeTruthy();
      fireEvent.pointerDown(document.body);
      expect(queryByRole('menu')).toBeNull();
    });

    it('brings the messages back when a message is sent', async () => {
      const { container, getByRole, getByText } = renderPage();
      fireEvent.click(getByRole('button', { name: '立ち絵の表示切り替え' }));
      fireEvent.click(getByRole('menuitemradio', { name: '立ち絵のみ' }));
      expect(getByText('こんにちは').closest('.hidden')).toBeTruthy();

      const textarea = container.querySelector('textarea');
      expect(textarea).toBeTruthy();
      fireEvent.change(textarea as HTMLTextAreaElement, { target: { value: 'やっほー' } });
      fireEvent.click(getByRole('button', { name: '送信' }));
      await act(async () => {});
      expect(send).toHaveBeenCalledWith('やっほー');
      expect(getByText('こんにちは').closest('.hidden')).toBeNull();
    });
  });

  it('shows the boundary handle only in adjust mode, toggled from the header', () => {
    const { container } = renderPage();
    expect(container.querySelector('[role="slider"]')).toBeNull();
    const toggle = container.querySelector('button[aria-label="チャットの高さを調整"]');
    expect(toggle).toBeTruthy();
    if (!toggle) return;
    fireEvent.click(toggle);
    expect(container.querySelector('[role="slider"]')).toBeTruthy();
    expect(toggle.getAttribute('aria-pressed')).toBe('true');
    const end = container.querySelector('button[aria-label="高さ調整を終わる"]');
    if (!end) throw new Error('end toggle missing');
    fireEvent.click(end);
    expect(container.querySelector('[role="slider"]')).toBeNull();
  });

  it('rests the handle at the default overlap without storing anything', () => {
    const { container } = renderPage();
    const toggle = container.querySelector('button[aria-label="チャットの高さを調整"]');
    if (!toggle) throw new Error('toggle missing');
    fireEvent.click(toggle);
    const handle = container.querySelector('[role="slider"]');
    if (!handle) throw new Error('handle missing');
    expect(handle.getAttribute('aria-valuenow')).toBe('40');
    expect(getPreferences().spriteOverlap).toBeNull();
    expect(mainElement(container)?.style.getPropertyValue('--sprite-overlap')).toBe('');
  });

  it('drags the boundary into a stored, clamped overlap without resizing the sprite', () => {
    stubClientHeight(500);
    vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(
      () =>
        ({
          top: 0,
          left: 0,
          right: 400,
          bottom: 1000,
          width: 400,
          height: 1000,
          x: 0,
          y: 0,
          toJSON: () => {},
        }) as DOMRect,
    );
    try {
      const { container } = renderPage();
      const toggle = container.querySelector('button[aria-label="チャットの高さを調整"]');
      if (!toggle) throw new Error('toggle missing');
      fireEvent.click(toggle);
      const handle = container.querySelector('[role="slider"]');
      if (!handle) throw new Error('handle missing');

      // Boundary 200px into a 500px sprite box: 60% is covered.
      fireEvent.pointerDown(handle, { clientY: 200 });
      fireEvent.pointerMove(window, { clientY: 200 });
      expect(getPreferences().spriteOverlap).toBe(60);
      expect(handle.getAttribute('aria-valuenow')).toBe('60');
      // The overlap variable moves; the sprite box size never does.
      expect(mainElement(container)?.style.getPropertyValue('--sprite-overlap')).toBe(
        'calc(var(--sprite-h) * 0.6)',
      );
      expect(mainElement(container)?.style.getPropertyValue('--sprite-h')).toBe('');
      // Dragging far past either end clamps instead of erasing a side.
      fireEvent.pointerMove(window, { clientY: 0 });
      expect(getPreferences().spriteOverlap).toBe(85);
      fireEvent.pointerMove(window, { clientY: 600 });
      expect(getPreferences().spriteOverlap).toBe(15);
      fireEvent.pointerUp(window);

      // The overlap stays stored (and applied) after the mode ends.
      const end = container.querySelector('button[aria-label="高さ調整を終わる"]');
      if (!end) throw new Error('end toggle missing');
      fireEvent.click(end);
      expect(container.querySelector('[role="slider"]')).toBeNull();
      expect(getPreferences().spriteOverlap).toBe(15);
      expect(mainElement(container)?.style.getPropertyValue('--sprite-overlap')).toBe(
        'calc(var(--sprite-h) * 0.15)',
      );
    } finally {
      vi.restoreAllMocks();
    }
  });

  it('adjusts the overlap with the arrow keys while the handle is focused', () => {
    setPreferences({ spriteOverlap: 50 });
    const { container } = renderPage();
    const toggle = container.querySelector('button[aria-label="チャットの高さを調整"]');
    if (!toggle) throw new Error('toggle missing');
    fireEvent.click(toggle);
    const handle = container.querySelector('[role="slider"]');
    if (!handle) throw new Error('handle missing');
    // Up moves the handle up on screen: the overlap deepens.
    fireEvent.keyDown(handle, { key: 'ArrowUp' });
    expect(getPreferences().spriteOverlap).toBe(52);
    fireEvent.keyDown(handle, { key: 'ArrowDown' });
    fireEvent.keyDown(handle, { key: 'ArrowDown' });
    expect(getPreferences().spriteOverlap).toBe(48);
  });

  it('starts the arrow keys from the default overlap when nothing is stored', () => {
    const { container } = renderPage();
    const toggle = container.querySelector('button[aria-label="チャットの高さを調整"]');
    if (!toggle) throw new Error('toggle missing');
    fireEvent.click(toggle);
    const handle = container.querySelector('[role="slider"]');
    if (!handle) throw new Error('handle missing');
    fireEvent.keyDown(handle, { key: 'ArrowUp' });
    expect(getPreferences().spriteOverlap).toBe(42);
  });
});
