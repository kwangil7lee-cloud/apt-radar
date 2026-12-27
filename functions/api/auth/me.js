// GET /api/auth/me — 로그인 상태면 { loggedIn:true, provider, userKey, nickname }, 아니면 { loggedIn:false }.
import { handleMe } from "../../_lib/auth.js";

export function onRequest({ request, env }) {
  return handleMe(request, env);
}
