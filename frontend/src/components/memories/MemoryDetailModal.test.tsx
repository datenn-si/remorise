import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { MemoryIdButton } from './MemoryDetailModal';
import { getMemory } from '../../services/memories';
import type { Memory } from '../../types/memory';

vi.mock('../../services/memories', () => ({ getMemory: vi.fn() }));

beforeAll(() => {
  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
    this.open = false;
  };
});

const mockedGet = vi.mocked(getMemory);

const MEMORY: Memory = {
  id: 7,
  content: 'ユーザーは京都旅行を計画している',
  category: 'state',
  importance: 3,
  status: 'active',
  is_active: true,
  provenance: 'explicit',
  keywords: [],
  specific_terms: [],
  period_start: '2026-01-01T00:00:00+00:00',
  period_end: null,
  event_at: null,
  provisional: false,
  source_type: 'conversation',
  source_date: null,
  created_at: '2026-01-01T00:00:00+00:00',
  content_updated_at: '2026-01-01T00:00:00+00:00',
  content_update_source_type: 'conversation',
  content_update_provenance: 'explicit',
  last_accessed_at: null,
  last_recalled_at: null,
  reactivation_count: 0,
  last_restored_at: null,
  restoration_count: 0,
  last_reinforced_at: '2026-01-01T00:00:00+00:00',
};

beforeEach(() => {
  mockedGet.mockResolvedValue(MEMORY);
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('MemoryIdButton', () => {
  it('opens the memory detail popup with its ID', async () => {
    render(<MemoryIdButton id={7} />);
    fireEvent.click(screen.getByRole('button', { name: '#7' }));

    expect(mockedGet).toHaveBeenCalledWith(7);
    expect(await screen.findByText('記憶の詳細')).toBeTruthy();
    expect(screen.getByText('ユーザーは京都旅行を計画している')).toBeTruthy();
    expect(screen.getAllByText('#7').length).toBeGreaterThan(1);
  });
});
