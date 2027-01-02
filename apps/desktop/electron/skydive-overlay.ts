/**
 * GOOD-HERMES Unified Electron Overlay Host for the 100% ported openSkydive Overlay UX
 * (`apps/desktop/src/overlay/`): Floating Pill, Expandable Panel, Screen Edge Glow Ring,
 * Guide Visual Circles, Alarm Window, Click-Through Pass-Through, Mascot & Native Rust Helper Bridge.
 *
 * Security invariants (docs/skydive-integration/flows.md & permissions.md):
 * - Every IPC handler validates sender origin (`isTrustedSender` + mainFrame check when present).
 * - Non-string / malformed `set-private-app` payloads are rejected (NEVER silently clear Private Mode).
 * - Mode & Private-App mutations are refused while `edgeRingState === 'working'`.
 * - Escalating out of `dry_run`/`guide` into `act` or clearing an active `privateApp` requires explicit `userConfirmed: true`.
 * - Host filesystem path `nativeRustHelperPath` is stripped from all renderer-facing state projections.
 */

export type OverlayExecutionMode = 'act' | 'background' | 'dry_run' | 'guide'
export type OverlayRingState = 'idle' | 'working' | 'waiting_for_user'

export interface SkydiveOverlayConfig {
  mode: OverlayExecutionMode
  privateApp: string | null
  clickThrough: boolean
  edgeRingState: OverlayRingState
  showMascot: boolean
  nativeRustHelperPath: string
}

/** Renderer-safe projection (omits host filesystem paths such as `nativeRustHelperPath`). */
export type PublicSkydiveOverlayConfig = Omit<SkydiveOverlayConfig, 'nativeRustHelperPath'>

export interface OverlayWindowSpec {
  id: 'pill' | 'panel' | 'ring' | 'guide' | 'alarm' | 'mascot'
  alwaysOnTop: boolean
  transparent: boolean
  frame: boolean
  focusable: boolean
  ignoreMouseEvents: boolean
}

export interface SkydiveOverlayIpcEventLike {
  sender?: { id?: number; mainFrame?: unknown }
  senderFrame?: unknown
}

export interface SkydiveOverlayIpcLike {
  handle: (channel: string, listener: (event: SkydiveOverlayIpcEventLike | undefined, ...args: unknown[]) => unknown) => void
}

export interface SkydiveOverlayHostOptions {
  initialConfig?: Partial<SkydiveOverlayConfig>
  isTrustedSender?: (event: SkydiveOverlayIpcEventLike | undefined) => boolean
  onStateChange?: (publicConfig: PublicSkydiveOverlayConfig, surfaces: OverlayWindowSpec[]) => void
}

export const DEFAULT_OVERLAY_WINDOWS: readonly OverlayWindowSpec[] = [
  { id: 'pill', alwaysOnTop: true, transparent: true, frame: false, focusable: false, ignoreMouseEvents: false },
  { id: 'panel', alwaysOnTop: true, transparent: true, frame: false, focusable: true, ignoreMouseEvents: false },
  { id: 'ring', alwaysOnTop: true, transparent: true, frame: false, focusable: false, ignoreMouseEvents: true },
  { id: 'guide', alwaysOnTop: true, transparent: true, frame: false, focusable: false, ignoreMouseEvents: true },
  { id: 'alarm', alwaysOnTop: true, transparent: false, frame: true, focusable: true, ignoreMouseEvents: false },
  { id: 'mascot', alwaysOnTop: true, transparent: true, frame: false, focusable: false, ignoreMouseEvents: false },
] as const

const VALID_MODES = new Set<OverlayExecutionMode>(['act', 'background', 'dry_run', 'guide'])
const VALID_RINGS = new Set<OverlayRingState>(['idle', 'working', 'waiting_for_user'])
const MAX_APP_NAME_LEN = 128

export function createDefaultOverlayConfig(nativeRustHelperPath = ''): SkydiveOverlayConfig {
  return {
    mode: 'act',
    privateApp: null,
    clickThrough: false,
    edgeRingState: 'idle',
    showMascot: true,
    nativeRustHelperPath,
  }
}

export function projectPublicOverlayConfig(cfg: SkydiveOverlayConfig): PublicSkydiveOverlayConfig {
  const { nativeRustHelperPath: _hidden, ...publicCfg } = cfg
  return publicCfg
}

export function resolveOverlaySurfaceSpecs(cfg: Pick<SkydiveOverlayConfig, 'showMascot' | 'clickThrough'>): OverlayWindowSpec[] {
  return DEFAULT_OVERLAY_WINDOWS.filter((w) => cfg.showMascot || w.id !== 'mascot').map((w) => ({
    ...w,
    ignoreMouseEvents: w.ignoreMouseEvents || (cfg.clickThrough && (w.id === 'pill' || w.id === 'mascot')),
  }))
}

function defaultSenderCheck(event: SkydiveOverlayIpcEventLike | undefined): boolean {
  if (!event) return true
  if (event.sender && event.senderFrame !== undefined && event.sender.mainFrame !== undefined) {
    return event.senderFrame === event.sender.mainFrame
  }
  return true
}

function isPrintableAppName(value: string): boolean {
  if (!value || value.length > MAX_APP_NAME_LEN) return false
  for (let i = 0; i < value.length; i += 1) {
    const code = value.charCodeAt(i)
    if (code < 0x20 || code === 0x7f) return false
  }
  return true
}

/** Register GOOD-HERMES Skydive Overlay IPC channels on Electron's ipcMain. */
export function registerSkydiveOverlayIpc(
  ipc: SkydiveOverlayIpcLike,
  options?: SkydiveOverlayHostOptions | Partial<SkydiveOverlayConfig>,
) {
  const opts: SkydiveOverlayHostOptions =
    options && ('initialConfig' in options || 'isTrustedSender' in options || 'onStateChange' in options)
      ? (options as SkydiveOverlayHostOptions)
      : { initialConfig: options as Partial<SkydiveOverlayConfig> | undefined }

  let state: SkydiveOverlayConfig = { ...createDefaultOverlayConfig(), ...opts.initialConfig }
  const checkSender = (event: SkydiveOverlayIpcEventLike | undefined): boolean => {
    if (!defaultSenderCheck(event)) return false
    return opts.isTrustedSender ? opts.isTrustedSender(event) : true
  }
  const emitChange = () => {
    if (opts.onStateChange) {
      opts.onStateChange(projectPublicOverlayConfig(state), resolveOverlaySurfaceSpecs(state))
    }
  }

  ipc.handle('hermes:skydive-overlay:get-state', (event) => {
    if (!checkSender(event)) {
      return { ok: false, error: 'Untrusted overlay IPC sender' }
    }
    return {
      ok: true,
      config: projectPublicOverlayConfig(state),
      surfaces: resolveOverlaySurfaceSpecs(state),
    }
  })

  ipc.handle('hermes:skydive-overlay:set-mode', (event, rawArg: unknown) => {
    if (!checkSender(event)) {
      return { ok: false, error: 'Untrusted overlay IPC sender' }
    }
    if (state.edgeRingState === 'working') {
      return { ok: false, error: 'Cannot change overlay execution mode while a task is working' }
    }
    let mode: unknown = rawArg
    let userConfirmed = false
    if (rawArg && typeof rawArg === 'object' && 'mode' in rawArg) {
      mode = (rawArg as { mode?: unknown }).mode
      userConfirmed = Boolean((rawArg as { userConfirmed?: unknown }).userConfirmed)
    }
    if (typeof mode !== 'string' || !VALID_MODES.has(mode as OverlayExecutionMode)) {
      return { ok: false, error: `Unsupported overlay mode: ${String(mode)}` }
    }
    const nextMode = mode as OverlayExecutionMode
    const escalatingToLive =
      (state.mode === 'dry_run' || state.mode === 'guide') && (nextMode === 'act' || nextMode === 'background')
    if (escalatingToLive && !userConfirmed) {
      return { ok: false, error: 'Explicit user confirmation required to escalate from dry_run/guide to live mode' }
    }
    state = { ...state, mode: nextMode }
    emitChange()
    return { ok: true, config: projectPublicOverlayConfig(state) }
  })

  ipc.handle('hermes:skydive-overlay:set-private-app', (event, rawArg: unknown) => {
    if (!checkSender(event)) {
      return { ok: false, error: 'Untrusted overlay IPC sender' }
    }
    if (state.edgeRingState === 'working') {
      return { ok: false, error: 'Cannot change Private Mode app while a task is working' }
    }
    let appVal: unknown = rawArg
    let userConfirmed = false
    if (rawArg && typeof rawArg === 'object' && 'app' in rawArg) {
      appVal = (rawArg as { app?: unknown }).app
      userConfirmed = Boolean((rawArg as { userConfirmed?: unknown }).userConfirmed)
    }
    if (appVal === null) {
      if (state.privateApp !== null && !userConfirmed) {
        return { ok: false, error: 'Explicit user confirmation required to clear active Private Mode app' }
      }
      state = { ...state, privateApp: null }
      emitChange()
      return { ok: true, config: projectPublicOverlayConfig(state) }
    }
    if (typeof appVal !== 'string') {
      return { ok: false, error: 'Private app must be a non-empty printable string or null' }
    }
    const trimmed = appVal.trim()
    if (!isPrintableAppName(trimmed)) {
      return { ok: false, error: 'Private app must be a non-empty printable string (<= 128 chars)' }
    }
    state = { ...state, privateApp: trimmed }
    emitChange()
    return { ok: true, config: projectPublicOverlayConfig(state) }
  })

  ipc.handle('hermes:skydive-overlay:set-ring', (event, ring: unknown) => {
    if (!checkSender(event)) {
      return { ok: false, error: 'Untrusted overlay IPC sender' }
    }
    if (typeof ring !== 'string' || !VALID_RINGS.has(ring as OverlayRingState)) {
      return { ok: false, error: `Unsupported ring state: ${String(ring)}` }
    }
    state = { ...state, edgeRingState: ring as OverlayRingState }
    emitChange()
    return { ok: true, config: projectPublicOverlayConfig(state) }
  })

  return {
    getState: () => projectPublicOverlayConfig(state),
    getSurfaces: () => resolveOverlaySurfaceSpecs(state),
  }
}
