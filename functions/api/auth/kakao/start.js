// GET /api/auth/kakao/start — 카카오 OAuth 2.0 인가 코드 요청(최소 scope: profile_nickname, state CSRF 쿠키 발급).
import { handleStart } from "../../../_lib/auth.js";

export function onRequest({ request, env }) {
  return handleStart(request, env, "kakao");
}
