import assert from 'node:assert/strict'
import test from 'node:test'

import {
  DEFAULT_OVERLAY_WINDOWS,
  registerSkydiveOverlayIpc,
  resolveOverlaySurfaceSpecs,
  type SkydiveOverlayIpcEventLike,
  type SkydiveOverlayIpcLike,
} from './skydive-overlay.ts'

function createHarness(
  options?: Parameters<typeof registerSkydiveOverlayIpc>[1],
) {
  const handlers = new Map<string, (event: SkydiveOverlayIpcEventLike | undefined, ...args: unknown[]) => unknown>()
  const ipc: SkydiveOverlayIpcLike = {
    handle(channel, listener) {
      handlers.set(channel, listener)
    },
  }
  const api = registerSkydiveOverlayIpc(ipc, options)
  return { handlers, api }
}

test('resolveOverlaySurfaceSpecs handles mascot visibility and click-through', () => {
  assert.equal(DEFAULT_OVERLAY_WINDOWS.length, 6)
  const noMascot = resolveOverlaySurfaceSpecs({ showMascot: false, clickThrough: false })
  assert.equal(noMascot.length, 5)
  assert.equal(noMascot.some((w) => w.id === 'mascot'), false)

  const clickThrough = resolveOverlaySurfaceSpecs({ showMascot: true, clickThrough: true })
  assert.equal(clickThrough.find((w) => w.id === 'pill')?.ignoreMouseEvents, true)
  assert.equal(clickThrough.find((w) => w.id === 'mascot')?.ignoreMouseEvents, true)
  assert.equal(clickThrough.find((w) => w.id === 'panel')?.ignoreMouseEvents, false)
  assert.equal(clickThrough.find((w) => w.id === 'alarm')?.ignoreMouseEvents, false)
})

test('get-state strips nativeRustHelperPath and validates sender mainFrame', () => {
  const mainFrame = {}
  const subFrame = {}
  const { handlers } = createHarness({
    initialConfig: { nativeRustHelperPath: 'C:\\secret\\helper.exe' },
    isTrustedSender: (ev) => ev?.sender?.id === 42,
  })
  const getState = handlers.get('hermes:skydive-overlay:get-state')!

  const ok = getState({ sender: { id: 42, mainFrame }, senderFrame: mainFrame }) as Record<string, unknown>
  assert.equal(ok.ok, true)
  assert.equal('nativeRustHelperPath' in (ok.config as Record<string, unknown>), false)

  const badId = getState({ sender: { id: 99, mainFrame }, senderFrame: mainFrame }) as Record<string, unknown>
  assert.equal(badId.ok, false)

  const badFrame = getState({ sender: { id: 42, mainFrame }, senderFrame: subFrame }) as Record<string, unknown>
  assert.equal(badFrame.ok, false)
})

test('set-mode enforces enum allowlist, working lock, and explicit escalation confirmation', () => {
  const { handlers, api } = createHarness({ initialConfig: { mode: 'dry_run' } })
  const setMode = handlers.get('hermes:skydive-overlay:set-mode')!
  const setRing = handlers.get('hermes:skydive-overlay:set-ring')!

  // Invalid mode rejected without mutating state
  assert.equal((setMode(undefined, 'yolo') as { ok: boolean }).ok, false)
  assert.equal(api.getState().mode, 'dry_run')

  // Escalating dry_run -> act or background without userConfirmed refused
  assert.equal((setMode(undefined, 'act') as { ok: boolean }).ok, false)
  assert.equal((setMode(undefined, 'background') as { ok: boolean }).ok, false)
  assert.equal(api.getState().mode, 'dry_run')

  // Escalating dry_run -> act WITH userConfirmed allowed
  assert.equal((setMode(undefined, { mode: 'act', userConfirmed: true }) as { ok: boolean }).ok, true)
  assert.equal(api.getState().mode, 'act')

  // Working lock blocks mode change
  assert.equal((setRing(undefined, 'working') as { ok: boolean }).ok, true)
  assert.equal((setMode(undefined, 'guide') as { ok: boolean }).ok, false)
  assert.equal(api.getState().mode, 'act')

  // Invalid ring rejected without mutating state
  assert.equal((setRing(undefined, 'broken') as { ok: boolean }).ok, false)
  assert.equal(api.getState().edgeRingState, 'working')
})

test('set-private-app never silently clears Private Mode on invalid types and requires confirmation to clear', () => {
  const { handlers, api } = createHarness()
  const setPrivate = handlers.get('hermes:skydive-overlay:set-private-app')!
  const setRing = handlers.get('hermes:skydive-overlay:set-ring')!

  assert.equal((setPrivate(undefined, '  Mail  ') as { ok: boolean }).ok, true)
  assert.equal(api.getState().privateApp, 'Mail')

  // Malformed / non-string / control char inputs MUST reject and preserve 'Mail'
  assert.equal((setPrivate(undefined, 123) as { ok: boolean }).ok, false)
  assert.equal((setPrivate(undefined, undefined) as { ok: boolean }).ok, false)
  assert.equal((setPrivate(undefined, '   ') as { ok: boolean }).ok, false)
  assert.equal((setPrivate(undefined, 'Mail\x00Evil') as { ok: boolean }).ok, false)
  assert.equal(api.getState().privateApp, 'Mail')

  // Clearing without userConfirmed refused
  assert.equal((setPrivate(undefined, null) as { ok: boolean }).ok, false)
  assert.equal(api.getState().privateApp, 'Mail')

  // Working lock blocks clearing even with userConfirmed
  setRing(undefined, 'working')
  assert.equal((setPrivate(undefined, { app: null, userConfirmed: true }) as { ok: boolean }).ok, false)
  assert.equal(api.getState().privateApp, 'Mail')

  // Idle + userConfirmed clears cleanly
  setRing(undefined, 'idle')
  assert.equal((setPrivate(undefined, { app: null, userConfirmed: true }) as { ok: boolean }).ok, true)
  assert.equal(api.getState().privateApp, null)
})
