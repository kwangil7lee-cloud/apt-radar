// GET /api/auth/me — 로그인 상태면 { loggedIn:true, provider, userKey(canonical), nickname, customNickname, linkedProviders }, 아니면 { loggedIn:false }.
// nickname 은 직접 설정한 닉네임(최대 7자)이 있으면 그것, 없으면 카카오 닉네임(둘 다 없으면 빈 문자열).
import { handleMe } from "../../_lib/auth.js";

export function onRequest({ request, env }) {
  return handleMe(request, env);
}
