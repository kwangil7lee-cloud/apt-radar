// POST /api/auth/nickname — 로그인 사용자가 표시용 닉네임(최대 7자)을 직접 정한다. 빈 문자열이면 기본값(카카오 닉네임)으로 되돌린다.
import { handleNickname } from "../../_lib/auth.js";

export function onRequest({ request, env }) {
  return handleNickname(request, env);
}
