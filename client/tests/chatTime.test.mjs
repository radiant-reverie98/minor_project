import { test } from 'node:test';
import assert from 'node:assert/strict';
import { formatChatTime } from '../src/components/student/chatTime.mjs';

test('naive database UTC and explicit offsets display the same IST time', () => {
  const expected = '10:04 am IST';
  for (const value of ['2026-12-11T04:34:00', '2026-12-11T04:34:00Z',
    '2026-12-11 04:34:00.000001', '2026-12-11T10:04:00+05:30',
    '2026-12-10T20:34:00-08:00', new Date('2026-12-11T04:34:00Z')]) {
    assert.equal(formatChatTime(value), expected);
  }
});

test('IST midnight rollover and missing or invalid values', () => {
  assert.equal(formatChatTime('2026-12-11T18:30:00Z'), '12:00 am IST');
  assert.equal(formatChatTime(null), 'Just now');
  assert.equal(formatChatTime('invalid'), 'Time unavailable');
});
