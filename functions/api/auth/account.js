// DELETE /api/auth/account — 회원 탈퇴: canonical KV user:{provider}:{hashId} + 연결된 계정 레코드·별칭(auth:link:*)·이메일 인덱스(auth:email:*) 삭제 + 세션 쿠키 삭제.
import { handleDeleteAccount } from "../../_lib/auth.js";

export function onRequest({ request, env }) {
  return handleDeleteAccount(request, env);
}
