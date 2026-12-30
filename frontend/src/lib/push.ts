/** Phone notifications (web push). On iPhone they work only in the app added to the
 *  Home Screen (iOS 16.4 or later), not in a Safari tab. */

import { apiBaseUrl, apiFetch } from "./api";

export type PushState =
  | "unsupported" // this browser can't do push
  | "install-first" // iPhone in Safari: add to Home Screen first
  | "blocked" // the person said no; change it in iPhone Settings
  | "off"
  | "on";

export function isIos(ua = navigator.userAgent): boolean {
  return /iPhone|iPad|iPod/.test(ua) || (ua.includes("Mac") && navigator.maxTouchPoints > 1);
}

export function isInstalled(): boolean {
  return (
    window.matchMedia?.("(display-mode: standalone)").matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true
  );
}

export async function pushState(): Promise<PushState> {
  const supported =
    "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  if (!supported) return isIos() && !isInstalled() ? "install-first" : "unsupported";
  if (Notification.permission === "denied") return "blocked";
  const reg = await navigator.serviceWorker.getRegistration("/");
  const sub = await reg?.pushManager.getSubscription();
  return sub ? "on" : "off";
}

function keyBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const pad = "=".repeat((4 - (base64url.length % 4)) % 4);
  const raw = atob((base64url + pad).replace(/-/g, "+").replace(/_/g, "/"));
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

export function deviceName(ua = navigator.userAgent): string {
  if (/iPhone/.test(ua)) return "iPhone";
  if (/iPad/.test(ua)) return "iPad";
  if (/Android/.test(ua)) return "Android phone";
  if (/Mac/.test(ua)) return "Mac";
  if (/Windows/.test(ua)) return "Windows computer";
  return "Browser";
}

/** Must be called from a tap (iPhone only asks for permission after a user action). */
export async function turnOnPush(token: string): Promise<void> {
  const permission = await Notification.requestPermission();
  if (permission !== "granted") {
    throw new Error(
      permission === "denied"
        ? "Notifications are blocked. Turn them on in iPhone Settings → Notifications → Career agent."
        : "Notifications weren't allowed.",
    );
  }
  const res = await fetch(`${apiBaseUrl()}/push/public-key`, { cache: "no-store" });
  if (!res.ok) throw new Error("Can't reach the server. Try again in a minute.");
  const { key } = (await res.json()) as { key: string };
  const reg = await navigator.serviceWorker.ready;
  const existing = await reg.pushManager.getSubscription();
  const sub =
    existing ??
    (await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: keyBytes(key),
    }));
  const json = sub.toJSON();
  await apiFetch("/me/push/subscribe", token, {
    json: { endpoint: json.endpoint, keys: json.keys, device: deviceName() },
  });
}

export async function turnOffPush(token: string): Promise<void> {
  const reg = await navigator.serviceWorker.getRegistration("/");
  const sub = await reg?.pushManager.getSubscription();
  if (!sub) return;
  await apiFetch("/me/push/unsubscribe", token, { json: { endpoint: sub.endpoint } });
  await sub.unsubscribe();
}
