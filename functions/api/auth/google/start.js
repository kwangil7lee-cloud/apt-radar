// GET /api/auth/google/start — 구글 OAuth 2.0 인가 코드 요청(scope=openid email — 인증 이메일은 계정 통합 대조용, state CSRF 쿠키 발급).
import { handleStart } from "../../../_lib/auth.js";

export function onRequest({ request, env }) {
  return handleStart(request, env, "google");
}
