// GET /api/auth/google/callback — state 검증 → 토큰 교환 → id_token(sub) 확인 → 서명된 HttpOnly 세션 쿠키 발급 → / 로 이동.
import { handleCallback } from "../../../_lib/auth.js";

export function onRequest({ request, env }) {
  return handleCallback(request, env, "google");
}
