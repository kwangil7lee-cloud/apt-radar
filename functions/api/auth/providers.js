// GET /api/auth/providers — 현재 환경 변수 기준으로 쓸 수 있는 로그인 제공자만 알려 준다(시크릿·클라이언트 ID 값은 절대 내보내지 않는다).
import { handleProviders } from "../../_lib/auth.js";

export function onRequest({ request, env }) {
  return handleProviders(request, env);
}
