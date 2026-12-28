// 내집컷(apt-radar) 웹 푸시 설정 — GET /api/push/config (공개)
//
// 필요한 Cloudflare Pages 환경 변수 (프로젝트 apt-radar → 설정 → 환경 변수 · 바인딩):
//   - VAPID_PUBLIC_KEY  65바이트 P-256 공개키(base64url) — 공개 정보
//   - VAPID_PRIVATE_KEY 32바이트 P-256 비밀키(base64url) — 반드시 Secret. 응답·코드·로그에 절대 내보내지 않는다.
//   - VAPID_SUBJECT     mailto:... 또는 https://...
// KV 바인딩은 기존 RADAR_EVENTS 를 그대로 재사용한다.
//
// 응답: { enabled, publicKey }
//   - enabled: 세 환경 변수가 모두 올바른 형식으로 설정됐는지
//   - publicKey: enabled 일 때만 VAPID 공개키, 아니면 null
//   프런트는 enabled:false 이면 버튼 대신 '알림 준비 중' 안내 1줄만 보여 준다.
import { isValidVapidPublicKey, isValidVapidPrivateKey } from "../../_lib/webpush.js";

function json(obj, status) {
  return new Response(JSON.stringify(obj), {
    status: status || 200,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" },
  });
}

export function isWebPushEnabled(env) {
  const e = env || {};
  const pub = typeof e.VAPID_PUBLIC_KEY === "string" ? e.VAPID_PUBLIC_KEY.trim() : "";
  const priv = typeof e.VAPID_PRIVATE_KEY === "string" ? e.VAPID_PRIVATE_KEY.trim() : "";
  const subject = typeof e.VAPID_SUBJECT === "string" ? e.VAPID_SUBJECT.trim() : "";
  if (!isValidVapidPublicKey(pub) || !isValidVapidPrivateKey(priv)) return false;
  if (!/^(mailto:|https:\/\/)/i.test(subject)) return false;
  return true;
}

export async function onRequestGet({ env }) {
  const e = env || {};
  const pub = typeof e.VAPID_PUBLIC_KEY === "string" ? e.VAPID_PUBLIC_KEY.trim() : "";
  const enabled = isWebPushEnabled(e);
  return json({ enabled, publicKey: enabled ? pub : null }, 200);
}
