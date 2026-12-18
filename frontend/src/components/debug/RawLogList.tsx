import { formatDateTime } from '../../lib/format';
import { rawLogKindLabel } from '../../lib/labels';
import type { DebugRawLog } from '../../types/debug';

export function RawLogList({ logs }: { logs: DebugRawLog[] }) {
  if (logs.length === 0) {
    return <p className="text-sm text-muted">生ログはまだありません。</p>;
  }
  return (
    <ol className="space-y-2">
      {logs.map((log) => (
        <RawLogItem key={log.id} log={log} />
      ))}
    </ol>
  );
}

function RawLogItem({ log }: { log: DebugRawLog }) {
  const links = [
    log.message_id !== null ? `メッセージ #${log.message_id}` : null,
    log.job_id !== null ? `ジョブ #${log.job_id}` : null,
    log.start_message_id !== null && log.end_message_id !== null
      ? `対象メッセージ #${log.start_message_id} – #${log.end_message_id}`
      : null,
  ].filter((value) => value !== null);
  return (
    <li className="rounded-xl border border-line bg-panel/40 px-3 py-2 text-sm">
      <details>
        <summary className="cursor-pointer">
          <span className="text-ink">
            #{log.id} {rawLogKindLabel(log.kind)}
          </span>
          <span className="ml-2 text-xs text-muted">{formatDateTime(log.created_at)}</span>
          {log.error ? <span className="ml-2 text-xs text-danger">エラー</span> : null}
        </summary>
        {links.length > 0 ? <p className="mt-1 text-xs text-muted">{links.join(' ・ ')}</p> : null}
        <LogText title="リクエスト" text={log.request} />
        {log.response !== null ? <LogText title="応答" text={log.response} /> : null}
        {log.error ? <LogText title="エラー" text={log.error} /> : null}
      </details>
    </li>
  );
}

function LogText({ title, text }: { title: string; text: string }) {
  return (
    <div className="mt-3">
      <h3 className="mb-1 text-xs text-muted">{title}</h3>
      <pre className="overflow-x-auto whitespace-pre-wrap wrap-break-word rounded-lg bg-canvas px-3 py-2 font-mono text-xs text-ink">
        {text}
      </pre>
    </div>
  );
}
