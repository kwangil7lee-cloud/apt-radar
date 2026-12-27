// DELETE /api/auth/account — 회원 탈퇴: KV user:{provider}:{hashId} 삭제 + 세션 쿠키 삭제.
import { handleDeleteAccount } from "../../_lib/auth.js";

export function onRequest({ request, env }) {
  return handleDeleteAccount(request, env);
}
