// POST /api/auth/logout — 세션 쿠키 삭제(서버에 저장된 백업 데이터는 그대로 둔다).
import { handleLogout } from "../../_lib/auth.js";

export function onRequest({ request, env }) {
  return handleLogout(request, env);
}
