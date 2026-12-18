import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { RawLogList } from '../components/debug/RawLogList';
import { Banner } from '../components/common/Banner';
import { listDebugRawLogs } from '../services/debug';
import { errorText } from '../lib/errors';
import { buttonClass, fieldClass } from '../lib/ui';
import type { DebugRawLog } from '../types/debug';

const PAGE_SIZE = 50;
const MAX_LIMIT = 200;

const KIND_OPTIONS = [
  { value: '', label: 'すべて' },
  { value: 'memory_agent', label: '前段処理' },
  { value: 'emotion', label: '感情判定' },
  { value: 'chat', label: 'メイン生成' },
  { value: 'summary', label: '要約' },
];

export function RawLogsPage() {
  const [logs, setLogs] = useState<DebugRawLog[]>([]);
  const [kind, setKind] = useState('');
  const [limit, setLimit] = useState(PAGE_SIZE);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setLogs(await listDebugRawLogs(kind || undefined, limit));
      setError(null);
    } catch (caught) {
      setError(errorText(caught) || '生ログを読み込めませんでした。');
    } finally {
      setLoading(false);
    }
  }, [kind, limit]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    document.title = '生ログ — Remorise';
  }, []);

  return (
    <div className="mx-auto flex h-dvh max-w-3xl flex-col overflow-hidden px-4">
      <header className="flex flex-wrap items-center gap-3 py-4">
        <Link to="/" className={buttonClass}>
          会話へ戻る
        </Link>
        <h1 className="text-lg">生ログ</h1>
        <button
          type="button"
          className={`${buttonClass} ml-auto`}
          disabled={loading}
          onClick={() => void load()}
        >
          更新
        </button>
      </header>

      {error && <Banner tone="error" text={error} onDismiss={() => setError(null)} />}

      <label className="mb-4 block text-sm">
        <span className="mb-1 block text-muted">種別</span>
        <select
          className={`${fieldClass} cursor-pointer`}
          value={kind}
          onChange={(event) => {
            setKind(event.target.value);
            setLimit(PAGE_SIZE);
          }}
        >
          {KIND_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </label>

      <div className="min-h-0 flex-1 overflow-y-auto pb-6">
        {loading && logs.length === 0 ? (
          <p className="text-sm text-muted">生ログを読み込んでいます。</p>
        ) : (
          <RawLogList logs={logs} />
        )}
        {logs.length >= limit && limit < MAX_LIMIT ? (
          <button
            type="button"
            className={`${buttonClass} mt-4`}
            disabled={loading}
            onClick={() => setLimit((current) => Math.min(current + PAGE_SIZE, MAX_LIMIT))}
          >
            さらに表示
          </button>
        ) : null}
      </div>
    </div>
  );
}
