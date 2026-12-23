// Tests for the replay frame decisions: reserved size (R3), keeping the picture, the notice.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { DESKTOP_SHOT, MOBILE_SHOT, frameSize, noticeVisible, pictureKey } from '../src/media/replayFrame.ts'

test('R3: before anything has loaded, the frame takes the shape of the audit viewport', () => {
  assert.deepEqual(DESKTOP_SHOT, { width: 1280, height: 800 })
  assert.deepEqual(MOBILE_SHOT, { width: 390, height: 664 })
  assert.equal(frameSize(undefined, 'desktop'), DESKTOP_SHOT)
  assert.equal(frameSize(undefined, 'mobile'), MOBILE_SHOT)
  assert.equal(frameSize(undefined, undefined), DESKTOP_SHOT)
})

test('R3: a size seen in this report wins over the viewport guess', () => {
  const seen = { width: 800, height: 600 }
  assert.equal(frameSize(seen, 'mobile'), seen)
})

test('R4: a re-signed URL keeps the picture, another step or a refreshed item does not', () => {
  // The URL is not part of the identity, so there is nothing to pass for it.
  assert.equal(pictureKey.length, 2)
  assert.equal(pictureKey('a/step_1.png', undefined), pictureKey('a/step_1.png', 0))
  assert.notEqual(pictureKey('a/step_1.png', 0), pictureKey('a/step_2.png', 0))
  assert.notEqual(pictureKey('a/step_1.png', 0), pictureKey('b/step_1.png', 0))
  assert.notEqual(pictureKey('a/step_1.png', 0), pictureKey('a/step_1.png', 1))
})

test('R3: the notice shows only for a slow picture that has not loaded', () => {
  assert.equal(noticeVisible(true, false), true)
  assert.equal(noticeVisible(false, false), false)
  assert.equal(noticeVisible(true, true), false)
})
