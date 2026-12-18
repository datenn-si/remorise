import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { RawLogList } from './RawLogList';
import type { DebugRawLog } from '../../types/debug';

const logs: DebugRawLog[] = [
  {
    id: 2,
    kind: 'chat',
    request: '{"messages":[]}',
    response: 'こんにちは',
    error: null,
    message_id: 10,
    job_id: null,
    start_message_id: null,
    end_message_id: null,
    created_at: '2026-11-08T10:00:00Z',
  },
  {
    id: 1,
    kind: 'summary',
    request: '要約してください',
    response: null,
    error: 'llm_error',
    message_id: null,
    job_id: 3,
    start_message_id: 1,
    end_message_id: 9,
    created_at: '2026-11-08T09:00:00Z',
  },
];

describe('RawLogList', () => {
  it('shows the kind, links, request, response, and error', () => {
    const { container } = render(<RawLogList logs={logs} />);
    const text = container.textContent ?? '';
    expect(text).toContain('メイン生成');
    expect(text).toContain('メッセージ #10');
    expect(text).toContain('{"messages":[]}');
    expect(text).toContain('こんにちは');
    expect(text).toContain('要約');
    expect(text).toContain('ジョブ #3');
    expect(text).toContain('対象メッセージ #1 – #9');
    expect(text).toContain('llm_error');
  });

  it('handles an empty list', () => {
    const { container } = render(<RawLogList logs={[]} />);
    expect(container.textContent).toContain('生ログはまだありません');
  });
});
