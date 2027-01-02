/**
 * Unified Desktop Shell IPC bridge for GOOD-HERMES Overlay (`apps/desktop/src/overlay/`).
 * Works natively inside GOOD-HERMES's Electron host (`window.hermesDesktop.skydiveOverlay` or
 * allowlisted `window.__HERMES_OVERLAY__`) without requiring `@tauri-apps/api`.
 *
 * Security invariant: only explicitly allowlisted overlay commands may cross the renderer bridge.
 */
import type { Shell } from "./tauriTransport";

export const ALLOWED_OVERLAY_COMMANDS: ReadonlySet<string> = new Set([
  "get_state",
  "keep_mode",
  "set_private_app",
  "set_ring",
  "send_command",
  "list_history",
  "get_settings",
  "unread_settings",
  "permission_status",
  "voice_on_open",
  "voice_stop",
  "set_voice_busy",
  "list_shortcuts",
]);

interface ElectronOverlayBridge {
  invoke<T>(command: string, args?: Record<string, unknown>): Promise<T>;
  listen<T>(event: string, handler: (payload: T) => void): Promise<() => void>;
}

interface HermesDesktopOverlayApi {
  getState: () => Promise<unknown>;
  setMode: (mode: string, userConfirmed?: boolean) => Promise<unknown>;
  setPrivateApp: (app: string | null, userConfirmed?: boolean) => Promise<unknown>;
  setRing: (ring: string) => Promise<unknown>;
}

declare global {
  interface Window {
    hermesDesktop?: {
      skydiveOverlay?: HermesDesktopOverlayApi;
    };
    __HERMES_OVERLAY__?: ElectronOverlayBridge;
    __TAURI_INTERNALS__?: {
      invoke?: <T>(command: string, args?: Record<string, unknown>) => Promise<T>;
    };
  }
}

function desktopOverlayAdapter(api: HermesDesktopOverlayApi): ElectronOverlayBridge {
  return {
    async invoke<T>(command: string, args?: Record<string, unknown>): Promise<T> {
      if (command === "get_state") return (await api.getState()) as T;
      if (command === "keep_mode") {
        return (await api.setMode(String(args?.mode ?? ""), Boolean(args?.userConfirmed))) as T;
      }
      if (command === "set_private_app") {
        const appArg = args?.app === undefined ? null : (args.app as string | null);
        return (await api.setPrivateApp(appArg, Boolean(args?.userConfirmed))) as T;
      }
      if (command === "set_ring") {
        return (await api.setRing(String(args?.ring ?? ""))) as T;
      }
      throw new Error(`Unsupported Electron overlay command '${command}'`);
    },
    async listen() {
      return () => {};
    },
  };
}

function activeBridge(): ElectronOverlayBridge | null {
  if (typeof window === "undefined") return null;
  if (window.hermesDesktop?.skydiveOverlay) return desktopOverlayAdapter(window.hermesDesktop.skydiveOverlay);
  if (window.__HERMES_OVERLAY__) return window.__HERMES_OVERLAY__;
  if (window.__TAURI_INTERNALS__?.invoke) {
    const tauriInvoke = window.__TAURI_INTERNALS__.invoke;
    return {
      invoke: (command, args) => tauriInvoke(command, args),
      listen: async () => () => {},
    };
  }
  return null;
}

export const tauriShell: Shell = {
  invoke<T>(command: string, args?: Record<string, unknown>): Promise<T> {
    if (!ALLOWED_OVERLAY_COMMANDS.has(command)) {
      return Promise.reject(new Error(`Overlay IPC command '${command}' is not in ALLOWED_OVERLAY_COMMANDS`));
    }
    const bridge = activeBridge();
    if (!bridge) {
      return Promise.reject(new Error(`GOOD-HERMES overlay IPC bridge unavailable for command '${command}'`));
    }
    return bridge.invoke<T>(command, args);
  },
  listen(event, handler) {
    const bridge = activeBridge();
    if (!bridge) return () => {};
    const pending = bridge.listen<string>(event, (payload) => handler(payload));
    return () => {
      void pending.then((unlisten) => unlisten()).catch(() => {});
    };
  },
};

/** Listens for `event`; the promise settles once the listener is in place. */
export function listenJson<T>(event: string, handler: (payload: T) => void): Promise<void> {
  const bridge = activeBridge();
  if (!bridge) return Promise.resolve();
  return bridge.listen<T>(event, (payload) => handler(payload)).then(() => undefined);
}

export const inTauri = (): boolean =>
  typeof window !== "undefined" &&
  (Boolean(window.hermesDesktop?.skydiveOverlay) || "__HERMES_OVERLAY__" in window || "__TAURI_INTERNALS__" in window);
