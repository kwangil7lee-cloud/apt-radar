// GET /api/auth/kakao/callback — state 검증 → 토큰 교환 → 카카오 고유 ID 해시 → (인증 이메일이면) 계정 통합 인덱스 등록·연결 → 서명된 HttpOnly 세션 쿠키 발급 → / 로 이동.
import { handleCallback } from "../../../_lib/auth.js";

export function onRequest({ request, env }) {
  return handleCallback(request, env, "kakao");
}
