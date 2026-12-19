import { useState } from 'react';
import { Modal } from '../common/Modal';
import { errorText } from '../../lib/errors';
import { getMemory } from '../../services/memories';
import type { Memory } from '../../types/memory';
import { MemoryDetail } from './MemoryDetail';

/** A memory #ID that opens the same detail popup as the memories list. */
export function MemoryIdButton({ id }: { id: number }) {
  const [memory, setMemory] = useState<Memory | null>(null);
  const [error, setError] = useState<string | null>(null);
  const open = async () => {
    try {
      setMemory(await getMemory(id));
      setError(null);
    } catch (caught) {
      setError(errorText(caught) || '記憶を読み込めませんでした。');
    }
  };
  return (
    <>
      <button
        type="button"
        className="cursor-pointer underline decoration-dotted underline-offset-2 hover:text-gold"
        onClick={() => void open()}
      >
        #{id}
      </button>
      {(memory !== null || error !== null) && (
        <Modal
          open
          title="記憶の詳細"
          onClose={() => {
            setMemory(null);
            setError(null);
          }}
        >
          {memory && <MemoryDetail key={memory.id} memory={memory} />}
          {error && <p className="text-sm text-danger">{error}</p>}
        </Modal>
      )}
    </>
  );
}

export function MemoryIdList({ ids }: { ids: number[] }) {
  return (
    <>
      {ids.map((id, index) => (
        <span key={id}>
          {index > 0 ? ' ' : ''}
          <MemoryIdButton id={id} />
        </span>
      ))}
    </>
  );
}
